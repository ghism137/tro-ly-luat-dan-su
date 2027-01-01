"""A new file for an approved document, from the inbox to the store (spec 002 T068; FR-012, data-model §2, §4, §12)."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake import b5_approve
from intake.b1_receive import receive
from intake.jsonio import write_bytes_atomic
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import PL, TODAY, AppendixCase, appendix_docx

PDF_DOC = e.doc_id(e.NUMBERS[e.PDF])
NEW_ENTRY = "Mục thử đã được sửa lại, vẫn do nhóm tự đặt ra cho bản phụ lục mới."


def same_text_docx() -> bytes:
    """The made-up decree of the PDF, as a docx."""
    lines = [*e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi", "Nội dung bản PDF thử.",
             "Điều 2. Hiệu lực thi hành", e.PDF_EFFECT, e.REPEAL, *e.SIGNATURE]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


class ReplaceCase(AppendixCase):
    def setUp(self):
        super().setUp()
        self.cli("b1", "--all")

    def approve(self, catalog_id: str = e.PDF) -> None:
        self.prepare(catalog_id)
        code, _, err = self.decide(catalog_id)
        self.assertEqual(code, 0, err)

    def inbox(self, name: str) -> Path:
        return self.root / "nhap" / "quy_pham" / "LD" / name

    def stamps(self) -> dict:
        """Every file of the data folder with its bytes and time: nothing at all was written."""
        return {p.relative_to(self.root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(self.root.rglob("*")) if p.is_file()}

    def kept(self) -> tuple:
        return self.files("van_ban"), self.files("danh_muc")

    def duplicate(self, catalog_id: str = e.PDF) -> dict:
        [entry] = [i for i in self.work(catalog_id, "report.json")["items"] if i["code"] == "duplicate_document"]
        return entry

    def review_without(self, catalog_id: str, action: str | None = None):
        """Accept every `block` entry except `duplicate_document`, which gets `action` or no decision."""
        folder = self.root / "xu_ly" / catalog_id
        keys = dict.fromkeys(i["key"] for i in self.work(catalog_id, "report.json")["items"]
                             if i["severity"] == "block")
        decisions = [e.accept_decision(k, TODAY.isoformat()) for k in keys if k != PDF_DOC]
        if action:
            decisions.append({"key": PDF_DOC, "action": action})
        (folder / "review.json").write_text(json.dumps({
            "id": catalog_id, "report_sha256": hashlib.sha256((folder / "report.json").read_bytes()).hexdigest(),
            "decisions": decisions}, ensure_ascii=False), encoding="utf-8")
        return self.cli("approve", catalog_id, "--by", "m2")

    def interrupt(self, catalog_id: str) -> None:
        """`approve` stops while writing `manifest.jsonl`."""
        def stop_at_manifest(path, data):
            if path.name == "manifest.jsonl":
                raise OSError("mất điện")
            write_bytes_atomic(path, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", stop_at_manifest):
            code, _, err = self.decide(catalog_id)
        self.assertEqual(code, 1, err)
        self.assertIn("Lần ghi còn dở", err)


class ReceiveAgainTests(ReplaceCase):
    def test_only_a_named_id_receives_an_approved_row(self):
        self.approve()
        self.put(f"{e.PDF}.docx", same_text_docx())
        before = self.files("xu_ly")
        _, out, _ = self.cli("b1", "--all")
        self.assertNotIn(f"{e.PDF}: ", out)
        self.assertEqual(self.files("xu_ly"), before)
        _, out, _ = self.cli("b1", e.PDF)
        self.assertIn(f"{e.PDF}: B1 đã nhận", out)
        self.assertEqual(self.work(e.PDF, "intake.json")["file_format"], "docx")

    def test_without_a_new_file_not_a_byte_is_written(self):
        self.approve()
        for command in ("b1", "run"):
            before = self.stamps()
            code, out, _ = self.cli(command, e.PDF)
            self.assertEqual((code, self.stamps()), (0, before))
            self.assertIn("không có file mới", out)
            self.assertNotIn("B2", out)
        self.put(f"{e.PDF}.html", "<html><body>trang mẫu</body></html>".encode())  # not a text file of the document
        before = self.stamps()
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])
        self.assertEqual(self.stamps(), before)
        for name in (f"{e.PDF}.pdf", f"{e.PDF}.html"):  # an emptied inbox
            self.inbox(name).unlink()
        before = self.stamps()
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])
        self.assertEqual(self.stamps(), before)

    def test_new_file_blocks_until_accepted_and_the_store_waits(self):
        self.approve()
        kept = self.kept()
        old_name = self.manifest()[PDF_DOC]["file_name"]
        self.put(f"{e.PDF}.docx", same_text_docx())
        self.cli("b1", e.PDF)
        [line] = [x for x in self.cli("status")[1].splitlines() if x.startswith(f"{e.PDF} |")]
        self.assertTrue(line.endswith("| b2"), line)
        self.cli("b2", e.PDF)
        e.propose(self.root, e.PDF)
        code, out, _ = self.cli("b4", e.PDF)
        self.assertEqual(code, 1, out)
        entry = self.duplicate()
        self.assertEqual((entry["severity"], entry["key"]), ("block", PDF_DOC))
        self.assertIn(old_name, entry["detail"])
        self.assertIn(self.work(e.PDF, "intake.json")["file_name"], entry["detail"])
        self.assertIn(f"{e.PDF} | needs_review", self.cli("status")[1])
        self.assertEqual(self.kept(), kept)
        self.cli("review", e.PDF)
        for action in (None, "drop"):
            before = self.files("")
            code, _, err = self.review_without(e.PDF, action)
            self.assertEqual(code, 1)
            self.assertIn("không duyệt, chưa ghi gì", err)
            before.pop(f"xu_ly/{e.PDF}/review.json", None)
            after = self.files("")
            after.pop(f"xu_ly/{e.PDF}/review.json")
            self.assertEqual(after, before)
            self.assertEqual(self.kept(), kept)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        row = self.manifest()[PDF_DOC]
        self.assertEqual((row["file_format"], row["original_pdf"] is not None), ("docx", True))
        self.assertNotIn(f"{e.PDF} |", self.cli("status")[1])
        before = self.stamps()
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])
        self.assertEqual(self.stamps(), before)

    def test_dropping_the_new_file_brings_the_old_one_back(self):
        self.approve()
        kept, approved = self.kept(), self.work(e.PDF, "intake.json")
        self.put(f"{e.PDF}.docx", same_text_docx())
        self.cli("run", e.PDF)
        self.assertIn(f"{e.PDF} |", self.cli("status")[1])
        self.inbox(f"{e.PDF}.docx").unlink()
        _, out, _ = self.cli("run", e.PDF)
        self.assertIn(f"{e.PDF}: B1 đã nhận", out)
        self.assertNotIn("B2", out)
        work = self.work(e.PDF, "intake.json")
        self.assertEqual((work["file_name"], work["file_sha256"]), (approved["file_name"], approved["file_sha256"]))
        self.assertEqual([p.suffix for p in (self.root / "xu_ly" / e.PDF).glob(f"{PDF_DOC}__*")], [".pdf"])
        self.assertNotIn(f"{e.PDF} |", self.cli("status")[1])
        self.assertEqual(self.kept(), kept)

    def test_emptied_inbox_with_another_attempt_in_xu_ly_stops(self):
        self.approve()
        approved, pdf = self.work(e.PDF, "intake.json")["file_sha256"], self.inbox(f"{e.PDF}.pdf").read_bytes()
        self.inbox(f"{e.PDF}.pdf").unlink()
        self.put(f"{e.PDF}.docx", same_text_docx())
        self.cli("b1", e.PDF)
        self.inbox(f"{e.PDF}.docx").unlink()
        code, out, _ = self.cli("run", e.PDF)
        self.assertEqual((code, self.work(e.PDF, "intake.json")["stopped"]["code"]), (1, "missing_file"))
        self.assertNotIn("không có file mới", out)
        self.assertNotIn("B2 đã", out)
        self.assertNotIn("B4 ", out)
        self.assertIn(f"đặt lại file đã duyệt vào nhap/ rồi chạy b1 {e.PDF}", out)
        before = self.stamps()
        self.assertEqual(self.cli("b1", e.PDF)[0], 1)
        self.assertEqual(self.stamps(), before)
        self.put(f"{e.PDF}.pdf", pdf)
        self.cli("b1", e.PDF)
        self.assertEqual(self.work(e.PDF, "intake.json")["file_sha256"], approved)

    def test_new_file_that_stops_at_b1_leaves_the_approved_one(self):
        self.approve()
        kept = self.kept()
        scan = b"%PDF-1.4 ban quet thu"
        self.put(f"{e.PDF}.pdf", scan)
        self.check(scan, "scan")
        code, out, _ = self.cli("run", e.PDF)
        self.assertEqual(code, 1)
        self.assertIn("B1 DỪNG ocr", out)
        self.assertEqual(self.kept(), kept)
        self.assertIn(f"{e.PDF} | dừng B1 | B1 ocr", self.cli("status")[1])

    def test_run_goes_on_to_b4_when_proposed_exists(self):
        self.approve()
        self.put(f"{e.PDF}.docx", same_text_docx())
        _, out, _ = self.cli("run", e.PDF)  # `proposed.*` of the first round is still there
        self.assertIn(f"{e.PDF}: B2 đã ghi", out)
        self.assertIn(f"{e.PDF}: B4", out)
        self.assertEqual(self.duplicate()["severity"], "block")

    def test_another_row_does_not_take_the_approved_rows_place(self):
        """`COPY` has the number of `DECREE` and a docx, which outranks a new PDF of the approved row."""
        self.approve(e.DECREE)
        self.put(f"{e.COPY}.docx", same_text_docx())
        self.cli("b1", "--all")
        other = self.files(f"xu_ly/{e.COPY}")
        pdf = e.decree_pdf()
        self.inbox(f"{e.DECREE}.docx").unlink()
        self.put(f"{e.DECREE}.pdf", pdf)
        self.cli("b1", e.DECREE)
        self.assertIsNone(self.work(e.DECREE, "intake.json")["stopped"])
        self.cli("b1", "--all")
        self.assertEqual(self.files(f"xu_ly/{e.COPY}"), other)


class AppendixOnlyTests(ReplaceCase):
    def blocked(self) -> str:
        self.cli("run", e.PDF)
        self.assertEqual(self.duplicate()["severity"], "block")
        return self.duplicate()["detail"]

    def test_added_replaced_and_removed_appendix_each_need_accept(self):
        self.approve()
        kept = self.kept()
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.assertIn("__pl01.docx", self.blocked())
        self.assertEqual(self.kept(), kept)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        self.assertIn(PL, self.manifest())

        self.put(f"{e.PDF}_pl01.docx", appendix_docx(entry=NEW_ENTRY))
        self.blocked()
        self.assertEqual(self.review_without(e.PDF)[0], 1)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)

        self.inbox(f"{e.PDF}_pl01.docx").unlink()
        self.blocked()
        self.assertEqual(self.decide(e.PDF)[0], 0)
        self.assertNotIn(PL, self.manifest())


class PendingApprovalTests(ReplaceCase):
    def test_b1_leaves_a_half_written_first_approval_alone(self):
        self.prepare(e.PDF)
        self.interrupt(e.PDF)
        self.put(f"{e.PDF}.docx", same_text_docx())
        before = self.files(f"xu_ly/{e.PDF}")
        code, out, _ = self.cli("b1", "--all")
        self.assertIn(f"{e.PDF}: B1 không chạy", out)
        self.assertEqual(code, 1)
        self.assertEqual(receive([e.PDF], root=self.root).pending, [e.PDF])
        self.cli("run", e.PDF)
        self.assertEqual(self.files(f"xu_ly/{e.PDF}"), before)

    def test_half_written_replacement_resumes_to_the_same_bytes(self):
        self.approve()
        self.put(f"{e.PDF}.docx", same_text_docx())
        self.prepare(e.PDF)
        with tempfile.TemporaryDirectory() as tmp:
            twin = Path(tmp) / "data"
            shutil.copytree(self.root, twin)
            original, self.root = self.root, twin
            code, _, err = self.decide(e.PDF)
            self.assertEqual(code, 0, err)
            expected = self.kept()
            self.root = original
            self.interrupt(e.PDF)
        self.assertIn("duyệt ghi dở", self.cli("status")[1])
        before = self.stamps()
        self.assertIn("B1 không chạy", self.cli("b1", e.PDF)[1])
        run = receive([e.PDF], root=self.root)
        self.assertEqual((run.pending, run.results), ([e.PDF], []))
        self.assertEqual(self.stamps(), before)
        code, _, err = self.cli("approve", e.PDF, "--by", "m2")
        self.assertEqual(code, 0, err)
        self.assertEqual(self.kept(), expected)


if __name__ == "__main__":
    unittest.main()
