"""Independent tests for receiving an approved document again (spec 002 T068; FR-012, FR-017, data-model §12)."""

import hashlib
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake import b5_approve
from intake.catalog import read_catalog
from intake.jsonio import write_bytes_atomic
from tests import fixtures_b5 as fb5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import PL, TODAY, AppendixCase, appendix_docx, no_soffice
from tests.fixtures_cli import run_cli

PDF_DOC, DECREE_DOC = e.doc_id(e.NUMBERS[e.PDF]), e.doc_id(e.NUMBERS[e.DECREE])
SEE_34, CONT_12 = "(Xem tiếp Công báo số 3 + 4)", "(Tiếp theo Công báo số 1 + 2)"
SEE_56, CONT_34 = "(Xem tiếp Công báo số 5 + 6)", "(Tiếp theo Công báo số 3 + 4)"
DAY = "2027-01-10"  # the day the CLI tests approve on
FILL = "Đoạn văn bản giả định do nhóm kiểm thử tự đặt ra để đủ độ dài chữ tiếng Việt cho một phần."


def _docx(lines: list[str]) -> bytes:
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


def _pdf_docx(extra: str = "Nội dung bản chữ mới đủ dài cho bộ kiểm.", closing: str = e.REPEAL) -> bytes:
    head = e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021")
    return _docx([*head, "Điều 1. Phạm vi", extra, "Điều 2. Hiệu lực", e.PDF_EFFECT, closing, *e.SIGNATURE])


class Spec002ReplaceTests(AppendixCase):
    def setUp(self):
        super().setUp()
        self.cli("b1", "--all")

    def inbox(self, name: str) -> Path:
        return self.root / "nhap" / "quy_pham" / "LD" / name

    def approve_row(self, catalog_id: str = e.PDF) -> None:
        self.prepare(catalog_id)
        self.assertEqual(self.decide(catalog_id)[0], 0)

    def store_snapshot(self) -> tuple[dict[str, bytes], dict[str, bytes]]:
        return self.files("van_ban"), self.files("danh_muc")

    def write_review(self, catalog_id: str, decisions: list[dict]) -> None:
        folder = self.root / "xu_ly" / catalog_id
        sha = hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()
        text = json.dumps({"id": catalog_id, "report_sha256": sha, "decisions": decisions}, ensure_ascii=False)
        (folder / "review.json").write_text(text, encoding="utf-8")

    def test_add_and_remove_parts_with_appendix_keep_store_until_accepted(self):
        self.approve_row(e.PDF)
        kept = self.store_snapshot()
        self.inbox(f"{e.PDF}.pdf").unlink()
        p1 = _docx([*e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi", FILL, SEE_34])
        p2_end = _docx(["CÔNG BÁO/Số 3 + 4", CONT_12, FILL, "Điều 2. Hiệu lực", e.PDF_EFFECT, e.REPEAL, *e.SIGNATURE])
        p2_mid = _docx(["CÔNG BÁO/Số 3 + 4", CONT_12, FILL, "Khoản nối tiếp của điều một.", SEE_56])
        p3_end = _docx(["CÔNG BÁO/Số 5 + 6", CONT_34, FILL, "Điều 2. Hiệu lực", e.PDF_EFFECT, e.REPEAL, *e.SIGNATURE])
        self.put(f"{e.PDF}_p1.docx", p1)
        self.put(f"{e.PDF}_p2.docx", p2_end)
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        [dup] = [i for i in self.work(e.PDF, "report.json")["items"] if i["code"] == "duplicate_document"]
        self.assertEqual((dup["severity"], dup["key"], self.store_snapshot()), ("block", PDF_DOC, kept))
        self.assertTrue("__p2.docx" in dup["detail"] and "__pl01.docx" in dup["detail"])
        self.assertEqual(self.decide(e.PDF)[0], 0)
        self.assertEqual((len(self.manifest()[PDF_DOC]["file_parts"]), PL in self.manifest()), (1, True))
        self.put(f"{e.PDF}_p2.docx", p2_mid)
        self.put(f"{e.PDF}_p3.docx", p3_end)
        self.approve_row(e.PDF)
        self.assertEqual(len(self.manifest()[PDF_DOC]["file_parts"]), 2)
        self.inbox(f"{e.PDF}_p3.docx").unlink()
        self.inbox(f"{e.PDF}_pl01.docx").unlink()
        self.put(f"{e.PDF}_p2.docx", p2_end)
        self.prepare(e.PDF)
        code, out, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        self.assertEqual((len(self.manifest()[PDF_DOC]["file_parts"]), PL in self.manifest()), (1, False))
        self.assertTrue("__p3.docx" in out and "__pl01.docx" in out)

    def test_two_new_tied_files_on_approved_doc_need_both_accepts(self):
        self.approve_row(e.PDF)
        kept = self.store_snapshot()
        self.put(f"{e.PDF}.docx", _pdf_docx("Bản chữ ứng viên thứ nhất của văn bản."))
        self.put(f"{e.PDF}_2.docx", _pdf_docx("Bản chữ ứng viên thứ hai khác nội dung."))
        self.prepare(e.PDF)
        dups = {i["key"]: i for i in self.work(e.PDF, "report.json")["items"] if i["code"] == "duplicate_document"}
        self.assertEqual(set(dups), {PDF_DOC, f"{PDF_DOC}|tied_files"})
        self.assertTrue(all(i["severity"] == "block" for i in dups.values()))
        rest = [i["key"] for i in self.work(e.PDF, "report.json")["items"]
                if i["severity"] == "block" and i["key"] not in dups]
        for only_one in (PDF_DOC, f"{PDF_DOC}|tied_files"):
            self.write_review(e.PDF, [e.accept_decision(k, DAY) for k in (*rest, only_one)])
            self.assertEqual((self.cli("approve", e.PDF, "--by", "m2")[0], self.store_snapshot()), (1, kept))
        self.assertEqual(self.decide(e.PDF)[0], 0)

    # FR-012, data-model §12: thêm file chữ thứ hai ngang hạng khác nội dung vào nhap/ không được tự chọn im lặng.
    def test_adding_second_tied_docx_beside_approved_docx_is_not_ignored(self):
        self.approve_row(e.DECREE)
        extra = _docx([*e.head(e.NUMBERS[e.DECREE], "10 tháng 01 năm 2020"), "Điều 1. Phạm vi",
                       "Nội dung bản docx thứ hai mới thêm.", "Điều 2. Hiệu lực", e.DECREE_EFFECT, *e.SIGNATURE])
        self.put(f"{e.DECREE}_2.docx", extra)
        _, out, _ = self.cli("run", e.DECREE)
        self.assertNotIn("không có file mới", out)
        self.assertIn("tied_files", self.work(e.DECREE, "intake.json"))
        self.assertIn(f"{e.DECREE} |", self.cli("status")[1])

    # FR-034, data-model §4, §12: thêm phụ lục riêng cần OCR vào văn bản đã duyệt phải được B1 ghi nhận và B4 chặn.
    def test_adding_unusable_appendix_to_approved_doc_is_flagged(self):
        self.approve_row(e.PDF)
        scan_pl = b"%PDF-1.4 phu luc quet thu"
        self.put(f"{e.PDF}_pl01.pdf", scan_pl)
        self.check(scan_pl, "scan")
        _, out, _ = self.cli("run", e.PDF)
        self.assertNotIn("không có file mới", out)
        self.assertTrue(self.work(e.PDF, "intake.json").get("appendices"))
        self.assertIn("phụ lục", self.cli("status")[1])

    # FR-012, data-model §12: bỏ hết file khỏi nhap/ khi xu_ly/ đang giữ file mới thì B1 phải dừng, không giữ file mới.
    def test_emptying_inbox_while_work_holds_new_file_stops_b1(self):
        self.approve_row(e.PDF)
        self.inbox(f"{e.PDF}.pdf").unlink()
        self.put(f"{e.PDF}.docx", _pdf_docx())
        self.cli("run", e.PDF)
        self.assertEqual(self.work(e.PDF, "intake.json")["file_format"], "docx")
        self.inbox(f"{e.PDF}.docx").unlink()
        code, out, _ = self.cli("run", e.PDF)
        self.assertNotIn("không có file mới", out)
        self.assertEqual(code, 1)
        self.assertIsNotNone(self.work(e.PDF, "intake.json")["stopped"])

    def test_b1_all_matches_bytes_without_approved_rows_and_blocks_rival_at_b4(self):
        copy_pdf = e.pdf_bytes([*e.head(e.NUMBERS[e.COPY], "10 tháng 01 năm 2020"), "Điều 1. Phạm vi",
                                "Bản PDF khác của cùng số hiệu.", "Điều 2. Hiệu lực", e.DECREE_EFFECT, *e.SIGNATURE])
        self.inbox(f"{e.COPY}.docx").unlink()
        self.put(f"{e.COPY}.pdf", copy_pdf)
        self.check(copy_pdf, "chu")
        self.approve_row(e.DECREE)
        self.approve_row(e.PDF)
        self.put(f"{e.PDF}.docx", _pdf_docx("File mới trên dòng đã duyệt."))
        with tempfile.TemporaryDirectory() as tmp:
            clean = Path(tmp)
            rows = [r for r in read_catalog(self.root / "danh_muc" / "catalog.csv")
                    if r["download_status"] != "da_duyet"]
            fx.make_data_tree(clean, rows)
            shutil.copy2(self.root / "xu_ly" / "kiem_dang_file.csv", clean / "xu_ly" / "kiem_dang_file.csv")
            for item in (self.root / "nhap" / "quy_pham" / "LD").iterdir():
                if not item.name.startswith((e.DECREE, e.PDF)):
                    shutil.copy2(item, clean / "nhap" / "quy_pham" / "LD" / item.name)
            due_ids = [r["id"] for r in rows if r["download_status"] == "da_tai"]
            for cid in due_ids:
                shutil.rmtree(self.root / "xu_ly" / cid, ignore_errors=True)
            self.cli("b1", "--all")
            run_cli(clean, "b1", "--all", today=TODAY, convert=no_soffice)
            for cid in due_ids:
                theirs = {p.relative_to(clean / "xu_ly" / cid).as_posix(): p.read_bytes()
                          for p in sorted((clean / "xu_ly" / cid).rglob("*")) if p.is_file()}
                self.assertEqual(self.files(f"xu_ly/{cid}"), theirs, cid)
        self.prepare(e.COPY)
        [dup] = [i for i in self.work(e.COPY, "report.json")["items"] if i["code"] == "duplicate_document"]
        self.assertEqual((dup["severity"], dup["key"]), ("block", DECREE_DOC))

    # data-model §12: file mới chưa từng được nhận ở dòng da_duyet không được làm đổi kết quả b1 --all của dòng da_tai.
    def test_unreceived_file_on_approved_row_does_not_alter_b1_all(self):
        self.approve_row(e.PDF)
        shutil.rmtree(self.root / "xu_ly" / e.VBHN)
        self.put(f"{e.PDF}_nham.docx", self.inbox(f"{e.VBHN}.docx").read_bytes())
        self.cli("b1", "--all")
        self.assertIsNone(self.work(e.VBHN, "intake.json")["stopped"])

    # data-model §12: dòng da_tai khác cùng số hiệu nộp đúng file đã duyệt phải bị dừng ở B1 hoặc bị B4 chặn duyệt.
    def test_other_da_tai_row_with_same_approved_file_is_blocked(self):
        self.approve_row(e.DECREE)
        self.inbox(f"{e.DECREE}.docx").unlink()
        self.cli("b1", e.COPY)
        if self.work(e.COPY, "intake.json")["stopped"] is None:
            self.prepare(e.COPY)
            blocks = [i for i in self.work(e.COPY, "report.json")["items"]
                      if i["code"] == "duplicate_document" and i["severity"] == "block"]
            self.assertTrue(blocks)

    def test_two_consecutive_replacements_and_stale_report_or_override_refused(self):
        self.approve_row(e.PDF)
        v2, v3 = _pdf_docx("Nội dung bản thay thế lần một."), _pdf_docx("Nội dung bản thay thế lần hai.")
        self.put(f"{e.PDF}.docx", v2)
        self.prepare(e.PDF)
        kept_v1 = self.store_snapshot()
        rest = [i["key"] for i in self.work(e.PDF, "report.json")["items"]
                if i["severity"] == "block" and i["key"] != PDF_DOC]
        proof = fb5.human(checked_at="2027-01-10")
        self.write_review(e.PDF, [*(e.accept_decision(k, DAY) for k in rest),
                                  {"key": PDF_DOC, "action": "override", "value": "x", "provenance": proof}])
        self.assertEqual((self.cli("approve", e.PDF, "--by", "m2")[0], self.store_snapshot()), (1, kept_v1))
        self.write_review(e.PDF, [e.accept_decision(k, DAY) for k in (*rest, PDF_DOC)])
        self.put(f"{e.PDF}.docx", v3)
        self.cli("b1", e.PDF)
        self.cli("b2", e.PDF)
        self.assertIn("report.json đã cũ", self.cli("approve", e.PDF, "--by", "m2")[2])
        e.propose(self.root, e.PDF)
        self.cli("b4", e.PDF)
        self.assertIn("report_sha256", self.cli("approve", e.PDF, "--by", "m2")[2])
        self.assertEqual(self.store_snapshot(), kept_v1)
        for cur, prev_sha in ((v2, None), (v3, hashlib.sha256(v2).hexdigest())):
            self.put(f"{e.PDF}.docx", cur)
            self.prepare(e.PDF)
            if prev_sha:
                [dup] = [i for i in self.work(e.PDF, "report.json")["items"] if i["code"] == "duplicate_document"]
                self.assertIn(prev_sha[:12], dup["detail"])
            self.assertEqual(self.decide(e.PDF)[0], 0)
            self.assertEqual(self.manifest()[PDF_DOC]["file_sha256"], hashlib.sha256(cur).hexdigest())
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])

    def test_interrupted_after_manifest_write_blocks_other_approvals_and_resumes(self):
        self.approve_row(e.PDF)
        self.prepare(e.DECREE)
        self.write_review(e.DECREE, [e.accept_decision(i["key"], DAY)
                                     for i in self.work(e.DECREE, "report.json")["items"] if i["severity"] == "block"])
        # The new version no longer repeals anything, so B3 writes no relation for it.
        self.put(f"{e.PDF}.docx", _pdf_docx("Bản mới dừng sau khi ghi manifest.", closing="Điều khoản thử."))
        self.cli("run", e.PDF)
        e.propose(self.root, e.PDF)
        (self.root / "xu_ly" / e.PDF / "proposed.relations.jsonl").write_bytes(b"")
        self.cli("b4", e.PDF)
        def fail_on_relations(path, data):
            if path.name == "relations.jsonl":
                raise OSError("ngắt giữa chừng sau manifest")
            write_bytes_atomic(path, data)
        with mock.patch.object(b5_approve, "write_bytes_atomic", fail_on_relations):
            self.assertEqual(self.decide(e.PDF)[0], 1)
        self.assertEqual(self.manifest()[PDF_DOC]["file_format"], "docx")
        self.assertIn("duyệt ghi dở", self.cli("status")[1])
        self.assertEqual(self.cli("b4", e.PDF)[0], 1)
        self.assertIn("đang ghi dở", self.cli("approve", e.DECREE, "--by", "m2")[2])
        self.assertEqual(self.cli("approve", e.PDF, "--by", "m2")[0], 0)
        self.assertEqual((self.root / "van_ban" / "relations.jsonl").read_text(encoding="utf-8").strip(), "")
        self.approve_row(e.DECREE)

    def test_missing_or_empty_manifest_allows_reapproval(self):
        self.approve_row(e.PDF)
        manifest_path = self.root / "van_ban" / "manifest.jsonl"
        for empty in (False, True):
            manifest_path.write_bytes(b"") if empty else manifest_path.unlink()
            self.cli("b1", "--all")
            self.put(f"{e.PDF}.docx", _pdf_docx(f"Bản khôi phục kho ({empty})."))
            self.approve_row(e.PDF)
            self.assertEqual(self.manifest()[PDF_DOC]["file_format"], "docx")

    # cli.md, data-model §2: dòng da_duyet đã nhận lại mà manifest thiếu hoặc rỗng thì status phải hiện lượt đang dở.
    def test_status_shows_retake_when_manifest_missing_or_empty(self):
        self.approve_row(e.PDF)
        (self.root / "van_ban" / "manifest.jsonl").write_bytes(b"")
        self.put(f"{e.PDF}.docx", _pdf_docx())
        self.cli("b1", e.PDF)
        self.assertIn(f"{e.PDF} |", self.cli("status")[1])


class ForeignRelationsOnReplaceTests(fb5.DataCase):
    def test_other_documents_relations_survive_file_replacement(self):
        self.item("LD-01")
        self.approved("LD-01")
        self.newer()
        self.approved("LD-02")
        self.consolidated("LD-03")
        self.approved("LD-03")
        g_num, g_txt = "12/2099/NĐ-CP", f"Nghị định này hướng dẫn thi hành Nghị định số {fb5.NEW}."
        g_rel = fb5.relation("guides", g_num, g_txt, g_num, target_doc_id=fb5.NEW_DOC, effective=None)
        self.item("LD-04", g_num, extra=(g_txt,), lines=(g_rel,), effect=fb5.LATER, day="2099-05-15")
        unlisted = {"key": f"guides|{fb5.NEW_DOC}", "action": "accept",
                    "note": "Hướng dẫn cả văn bản, không theo Điều."}
        self.approved("LD-04", [fb5.ACCEPT_STATUS, unlisted])
        kept_ids = {r["relation_id"] for r in self.lines("relations.jsonl") if r["type"] != "replaces"}
        self.item("LD-02", fb5.NEW, content=b"ban docx moi thay the", lines=(),
                  row={"download_status": "da_duyet"}, effect=fb5.LATER, day="2099-05-15")
        [dup] = [i for i in self.report("LD-02")["items"] if i["code"] == "duplicate_document"]
        self.assertEqual((dup["severity"], dup["key"]), ("block", fb5.NEW_DOC))
        self.review("LD-02", [fb5.ACCEPT_STATUS])
        self.refused("duplicate_document", "LD-02")
        done = self.approved("LD-02", [fb5.ACCEPT_STATUS, {"key": fb5.NEW_DOC, "action": "accept"}])
        self.assertEqual(({r["relation_id"] for r in self.lines("relations.jsonl")}, len(done.kept_foreign)),
                         (kept_ids, 1))
        self.assertEqual((self.meta(fb5.NEW_DOC).get("amends"), self.meta(fb5.NEW_DOC).get("replaces")),
                         ([fb5.DOC], None))
        self.assertEqual((self.meta(fb5.DOC).get("amended_by"), self.meta("12_2099_ND-CP").get("guides")),
                         ([fb5.NEW_DOC], [fb5.NEW_DOC]))


if __name__ == "__main__":
    unittest.main()
