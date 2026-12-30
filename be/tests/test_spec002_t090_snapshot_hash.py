"""T090: missing, empty, or altered source snapshots refuse every reviewer (spec 002 FR-017, data-model §2)."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b1_receive import receive
from intake.b5_approve import ApproveError, approve
from intake.schemas import validate
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_cli import run_cli

PAGE = b5.file_name(b5.NUM).removesuffix(".docx") + "__nguon.html"
PAGE_2 = b5.file_name(b5.NUM).removesuffix(".docx") + "__nguon-2.html"
HTML = fx.source_page_html(url=b5.f.URL, status="Còn hiệu lực", valid_from="01/05/2099")
OTHER_HTML = fx.source_page_html(url=b5.f.URL, status="Còn hiệu lực", valid_from="01/05/2099") + "<!-- changed -->"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class IntakeSchemaAndB1Tests(unittest.TestCase):
    def test_schema_accepts_valid_and_old_and_rejects_bad_snapshot_hashes(self):
        valid = f.intake(source_snapshot=[PAGE], source_snapshot_sha256={PAGE: "a" * 64})
        self.assertEqual(validate("intake.schema.json", valid), [])
        old = f.intake(source_snapshot=[PAGE])
        self.assertEqual(validate("intake.schema.json", old), [])
        for bad in (
            f.intake(source_snapshot=[PAGE], source_snapshot_sha256={}),
            f.intake(source_snapshot=[PAGE], source_snapshot_sha256={"bad.html": "a" * 64}),
            f.intake(source_snapshot=[PAGE], source_snapshot_sha256={PAGE: "z" * 64}),
        ):
            self.assertTrue(validate("intake.schema.json", bad), bad)

    def test_b1_records_raw_byte_hashes_for_multiple_snapshots_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = fx.catalog_row("LD-01", official_number="01/2099/NĐ-CP")
            fx.make_data_tree(root, [row])
            inbox = root / "nhap" / "quy_pham" / "LD"
            body = "Đây là đoạn chữ thử nghiệm do nhóm tự đặt để kiểm tra nhận tệp của hệ thống. " * 4
            doc_bytes = fx.make_docx(fx.paragraph("NGHỊ ĐỊNH") + fx.paragraph("Điều 1. Nội dung") + fx.paragraph(body))
            # Non-UTF-8 byte + CRLF: hashes must be over raw bytes, not decoded text.
            page1 = b"<!-- saved from url=(0019)https://vbpl.vn/x -->\r\n<p>A\xff</p>\r\n"
            page2 = b"<!-- saved from url=(0019)https://vbpl.vn/x -->\n<p>B\xfe</p>\n"
            (inbox / "LD-01.docx").write_bytes(doc_bytes)
            (inbox / "LD-01.html").write_bytes(page1)
            (inbox / "LD-01_2.html").write_bytes(page2)

            receive(["LD-01"], root=root)
            work = root / "xu_ly" / "LD-01"
            intake_path = work / "intake.json"
            first_bytes = intake_path.read_bytes()
            intake = json.loads(first_bytes.decode("utf-8"))
            self.assertEqual(validate("intake.schema.json", intake), [])
            names = intake["source_snapshot"]
            self.assertEqual(len(names), 2)
            self.assertEqual(intake["source_snapshot_sha256"], {names[0]: _sha(page1), names[1]: _sha(page2)})

            receive(["LD-01"], root=root)
            self.assertEqual(intake_path.read_bytes(), first_bytes)
            intake_path.unlink()
            receive(["LD-01"], root=root)
            self.assertEqual(intake_path.read_bytes(), first_bytes)


class SnapshotIntegrityMatrixTests(b5.DataCase):
    def setup_item(self, *, priority: str = "P0", snapshots: dict[str, bytes] | None = None,
                   with_hashes: bool = True) -> None:
        text_snaps = (
            None if snapshots is None
            else {k: v.decode("utf-8", errors="replace") for k, v in snapshots.items()}
        )
        intake_extra = {}
        if snapshots and with_hashes:
            intake_extra["source_snapshot_sha256"] = {k: _sha(v) for k, v in snapshots.items()}
        self.item(row={"priority": priority, "assignee": "m1"}, snapshots=text_snaps,
                  intake={"crawler": "m1", **intake_extra}, check=False)
        if snapshots:
            for name, raw in snapshots.items():
                (self.folder("LD-01") / name).write_bytes(raw)
        self.b4("LD-01")
        keys = dict.fromkeys(i["key"] for i in self.report()["items"] if i["severity"] == "block")
        self.review(decisions=[{"key": k, "action": "accept"} for k in keys])

    def assert_refused_untouched(self, name: str, issue: str, *, by: str, self_approve: bool) -> None:
        before = self.files()
        with self.assertRaises(ApproveError) as caught:
            approve("LD-01", by, root=self.root, today=b5.TODAY, self_approve=self_approve)
        self.assertEqual(self.files(), before)
        msg = str(caught.exception)
        self.assertIn(name, msg)
        self.assertIn(issue, msg)
        self.assertIn("đặt lại đúng file cũ", msg)
        self.assertIn("chạy lại từ B1", msg)
        self.assertNotIn("nhờ người khác duyệt", msg)

    def test_all_combinations_missing_empty_altered_and_restored(self):
        raw = HTML.encode("utf-8")
        other = OTHER_HTML.encode("utf-8")
        cases = (
            ("missing", None, "bị mất"),
            ("empty", b"", "rỗng"),
            ("whitespace", b"   \n\t ", "rỗng"),
            ("altered", other, "khác mã băm"),
        )
        for priority in ("P0", "P1"):
            for by, self_approve in (("m1", True), ("m2", False)):
                for label, replacement, expected_issue in cases:
                    with self.subTest(priority=priority, self_approve=self_approve, case=label):
                        self.setUp()
                        self.setup_item(priority=priority, snapshots={PAGE: raw})
                        target = self.folder("LD-01") / PAGE
                        if replacement is None:
                            target.unlink()
                        else:
                            target.write_bytes(replacement)
                        self.assert_refused_untouched(PAGE, expected_issue, by=by, self_approve=self_approve)
                        target.write_bytes(raw)
                        res = approve("LD-01", by, root=self.root, today=b5.TODAY, self_approve=self_approve)
                        self.assertTrue(res.changed)

    def test_multiple_snapshots_one_broken_refuses_and_restores(self):
        raw1 = HTML.encode("utf-8")
        raw2 = (HTML + "<!-- 2 -->").encode("utf-8")
        for label, replacement, expected_issue in (
            ("missing", None, "bị mất"),
            ("empty", b"", "rỗng"),
            ("altered", OTHER_HTML.encode("utf-8"), "khác mã băm"),
        ):
            with self.subTest(case=label):
                self.setUp()
                self.setup_item(priority="P1", snapshots={PAGE: raw1, PAGE_2: raw2})
                target = self.folder("LD-01") / PAGE_2
                if replacement is None:
                    target.unlink()
                else:
                    target.write_bytes(replacement)
                self.assert_refused_untouched(PAGE_2, expected_issue, by="m2", self_approve=False)
                target.write_bytes(raw2)
                self.assertTrue(approve("LD-01", "m2", root=self.root, today=b5.TODAY, self_approve=False).changed)

    def test_hash_is_computed_on_raw_bytes_not_decoded_text(self):
        # \xff and \xfe both decode to U+FFFD under utf-8 replace, and CRLF decodes to LF in read_text.
        raw = b"<!-- saved from url=(0019)https://vbpl.vn/x -->\r\n<p>mau \xff</p>\r\n"
        same_decoded_crlf = b"<!-- saved from url=(0019)https://vbpl.vn/x -->\r\n<p>mau \xfe</p>\r\n"
        same_decoded_lf = b"<!-- saved from url=(0019)https://vbpl.vn/x -->\n<p>mau \xff</p>\n"
        for altered in (same_decoded_crlf, same_decoded_lf):
            with self.subTest(altered=altered):
                self.setUp()
                self.setup_item(priority="P1", snapshots={PAGE: raw})
                target = self.folder("LD-01") / PAGE
                target.write_bytes(altered)
                self.assert_refused_untouched(PAGE, "khác mã băm", by="m2", self_approve=False)
                target.write_bytes(raw)
                self.assertTrue(approve("LD-01", "m2", root=self.root, today=b5.TODAY, self_approve=False).changed)

    def test_reb4_after_swapping_snapshot_still_refuses_against_b1_hash(self):
        raw = HTML.encode("utf-8")
        self.setup_item(priority="P1", snapshots={PAGE: raw})
        (self.folder("LD-01") / PAGE).write_bytes(OTHER_HTML.encode("utf-8"))
        self.b4("LD-01")
        keys = dict.fromkeys(i["key"] for i in self.report()["items"] if i["severity"] == "block")
        self.review(decisions=[{"key": k, "action": "accept"} for k in keys])
        self.assert_refused_untouched(PAGE, "khác mã băm", by="m2", self_approve=False)

    def test_old_intake_without_hashes_allows_nonempty_and_refuses_missing_or_empty(self):
        raw = HTML.encode("utf-8")
        for by, self_approve in (("m1", True), ("m2", False)):
            with self.subTest(self_approve=self_approve, mode="valid"):
                self.setUp()
                self.setup_item(priority="P0", snapshots={PAGE: raw}, with_hashes=False)
                self.assertNotIn("source_snapshot_sha256",
                                 json.loads((self.folder("LD-01") / "intake.json").read_text("utf-8")))
                self.assertTrue(approve("LD-01", by, root=self.root, today=b5.TODAY, self_approve=self_approve).changed)
            with self.subTest(self_approve=self_approve, mode="missing"):
                self.setUp()
                self.setup_item(priority="P0", snapshots={PAGE: raw}, with_hashes=False)
                (self.folder("LD-01") / PAGE).unlink()
                self.assert_refused_untouched(PAGE, "bị mất", by=by, self_approve=self_approve)
            with self.subTest(self_approve=self_approve, mode="empty"):
                self.setUp()
                self.setup_item(priority="P0", snapshots={PAGE: raw}, with_hashes=False)
                (self.folder("LD-01") / PAGE).write_bytes(b"")
                self.assert_refused_untouched(PAGE, "rỗng", by=by, self_approve=self_approve)

    def test_no_snapshot_rules_for_p0_and_non_p0_unchanged(self):
        self.setup_item(priority="P0", snapshots=None)
        with self.assertRaisesRegex(ApproveError, "nhờ người khác duyệt"):
            approve("LD-01", "m1", root=self.root, today=b5.TODAY, self_approve=True)
        self.assertTrue(approve("LD-01", "m2", root=self.root, today=b5.TODAY, self_approve=False).changed)

        for by, self_approve in (("m1", True), ("m2", False)):
            with self.subTest(self_approve=self_approve):
                self.setUp()
                self.setup_item(priority="P1", snapshots=None)
                self.assertTrue(approve("LD-01", by, root=self.root, today=b5.TODAY, self_approve=self_approve).changed)


class CliEndToEndSnapshotTests(unittest.TestCase):
    def test_cli_b1_records_hash_and_b5_refuses_until_restored(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            e.make_inbox(root)
            html = fx.source_page_html(url=f"https://vbpl.vn/trang-mau-{e.DECREE}", status="Chưa xác định",
                                       valid_from="01/03/2020").encode("utf-8")
            (root / "nhap" / "quy_pham" / "LD" / f"{e.DECREE}.html").write_bytes(html)
            for argv in (("b1", e.DECREE), ("b2", e.DECREE)):
                self.assertEqual(run_cli(root, *argv, today=b5.TODAY)[0], 0)
            e.propose(root, e.DECREE)
            self.assertEqual(run_cli(root, "b4", e.DECREE, today=b5.TODAY)[0], 0)
            folder = root / "xu_ly" / e.DECREE
            intake = json.loads((folder / "intake.json").read_text("utf-8"))
            [snap_name] = intake["source_snapshot"]
            self.assertEqual(intake["source_snapshot_sha256"], {snap_name: _sha(html)})

            sha = _sha((folder / "report.json").read_bytes())
            decisions = [{"key": i["key"], "action": "accept"}
                         for i in json.loads((folder / "report.json").read_text("utf-8"))["items"]
                         if i["severity"] == "block"]
            (folder / "review.json").write_text(json.dumps(
                {"id": e.DECREE, "report_sha256": sha, "decisions": decisions}, ensure_ascii=False), encoding="utf-8")

            snap_path = folder / snap_name
            snap_path.write_bytes(b"<html><body>khac</body></html>")
            before = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
            code, _, err = run_cli(root, "approve", e.DECREE, "--by", "m2", today=b5.TODAY)
            self.assertEqual(code, 1)
            self.assertIn(snap_name, err)
            self.assertIn("khác mã băm", err)
            self.assertEqual({p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()},
                             before)

            snap_path.write_bytes(html)
            code, _, err = run_cli(root, "approve", e.DECREE, "--by", "m2", today=b5.TODAY)
            self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()
