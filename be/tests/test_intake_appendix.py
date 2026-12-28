"""Separate appendix files from the inbox to the chunks (spec 002 T064; FR-034, FR-008, data-model §2, §4, §5)."""

import os
import unittest
from unittest import mock

from intake import b5_approve
from intake.jsonio import write_bytes_atomic
from intake.schemas import validate
from tests import fixtures_e2e as e
from tests.fixtures_appendix import ENTRY, PL, AppendixCase, a_docx, appendix_docx, attached

PDF_DOC = "903_2021_ND-CP"


class ReceiveTests(AppendixCase):
    def entry(self) -> dict:
        [entry] = self.work(e.PDF, "intake.json")["appendices"]
        return entry

    def test_number_is_padded_and_the_copy_named_after_the_parent(self):
        self.put(f"{e.PDF}_pl1.docx", appendix_docx())
        self.put(f"{e.PDF}_mau02.docx", appendix_docx(entry="Mẫu thử."))
        _, out, _ = self.cli("run", e.PDF)
        entry = self.entry()
        self.assertEqual((entry["doc_id"], entry["stopped"]), (PL, None))
        self.assertTrue(entry["file_name"].startswith(f"{PDF_DOC}__") and entry["file_name"].endswith("__pl01.docx"))
        folder = self.root / "xu_ly" / e.PDF
        self.assertIn(ENTRY, (folder / "text__pl01.md").read_text(encoding="utf-8"))
        structure = self.work(e.PDF, "structure__pl01.json")
        self.assertEqual((structure["id"], structure["doc_id"], structure["fields"]), (e.PDF, PL, {}))
        roles = {r["inbox_name"]: r["role"] for r in self.work(e.PDF, "intake.json")["received"]}
        self.assertEqual(roles[f"LD/{e.PDF}_pl1.docx"], "appendix")
        self.assertEqual(roles[f"LD/{e.PDF}_mau02.docx"], "ignored")
        self.assertIn(f"bỏ qua LD/{e.PDF}_mau02.docx", out)

    def test_unusable_appendix_does_not_stop_the_parent(self):
        scan = b"%PDF-1.4 scan"
        self.put(f"{e.PDF}_pl01.pdf", scan)
        self.check(scan, "scan")
        _, out, _ = self.cli("run", e.PDF)
        self.assertIsNone(self.work(e.PDF, "intake.json")["stopped"])
        stop = self.entry()["stopped"]
        self.assertEqual(stop["code"], "ocr")
        self.assertIn(f"{e.PDF}_pl01.pdf", stop["detail"])
        self.assertIn("phụ lục pl01 KHÔNG dùng được", out)

    def test_two_different_files_of_one_rank_are_not_chosen(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        other = "Bản khác hẳn, cũng do nhóm tự đặt ra để thử việc chọn file trong trường hợp có hai bản khác nhau."
        self.put(f"{e.PDF}_pl1 (2).docx", appendix_docx(entry=other))
        self.cli("run", e.PDF)
        self.assertEqual(self.entry()["stopped"]["code"], "duplicate_document")

    def test_changed_appendix_makes_later_steps_stale_and_removed_one_leaves_nothing(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        report = self.work(e.PDF, "report.json")["inputs_sha256"]
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(entry="Bản đã sửa."))
        self.assertIn("| b1", self.cli("status")[1])
        self.cli("b1", e.PDF)
        self.assertIn("| b2", self.cli("status")[1])
        self.cli("b2", e.PDF)
        self.cli("b4", e.PDF)
        self.assertNotEqual(self.work(e.PDF, "report.json")["inputs_sha256"], report)
        (self.root / "nhap" / "quy_pham" / "LD" / f"{e.PDF}_pl01.docx").unlink()
        self.cli("run", e.PDF)
        self.assertNotIn("appendices", self.work(e.PDF, "intake.json"))
        self.assertEqual([p.name for p in (self.root / "xu_ly" / e.PDF).glob("*pl01*")], [])


class CheckTests(AppendixCase):
    def codes(self, catalog_id: str = e.PDF) -> list[str]:
        items = self.work(catalog_id, "report.json")["items"]
        return [i["key"].split("|")[1] for i in items if i["key"].startswith("pl")]

    def test_other_number_is_blocked_and_the_consolidated_original_passes(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(attached("999/2021/NĐ-CP")))
        self.put(f"{e.VBHN}_pl01.docx", appendix_docx(attached(e.NUMBERS[e.B]), entry="Mục của văn bản gốc."))
        self.prepare(e.PDF, e.VBHN)
        self.assertEqual(self.codes(), ["appendix_parent_mismatch"])
        self.assertEqual(self.codes(e.VBHN), [])

    def test_errors_accept_cannot_settle_are_refused(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(heading="PHỤ LỤC II"))
        self.prepare(e.PDF)
        self.assertEqual(self.codes(), ["appendix_number_mismatch"])
        code, _, err = self.decide(e.PDF, note="Đã xem")
        self.assertEqual(code, 1)
        self.assertIn("không cho qua được bằng accept", err)
        self.assertFalse((self.root / "van_ban" / "manifest.jsonl").exists())

    def test_appendix_already_inside_the_main_file_is_blocked(self):
        self.put(f"{e.DECREE}_pl01.docx", appendix_docx())
        self.prepare(e.DECREE)
        self.assertEqual(self.codes(e.DECREE), ["appendix_duplicate_locator"])

    def test_explained_error_goes_to_the_appendix_meta(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx("BẢNG MỨC MẪU"))
        self.prepare(e.PDF)
        self.assertEqual(self.decide(e.PDF)[0], 1)  # no note
        self.assertEqual(self.decide(e.PDF, note="Tên bảng")[0], 0)
        rows = self.manifest()
        self.assertEqual([a["code"] for a in rows[PL]["accepted_issues"]], ["appendix_preface"])
        self.assertNotIn("accepted_issues", rows[PDF_DOC])
        chunks, report = self.ingest()
        self.assertEqual(report["blocked_documents"], [])
        self.assertIn(f"{PDF_DOC}#pl01", [c["chunk_id"] for c in chunks])


class StoreTests(AppendixCase):
    def test_from_inbox_to_chunk_of_the_parent(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(attached(e.NUMBERS[e.PDF])))
        self.prepare(e.PDF)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        rows = self.manifest()
        parent, child = rows[PDF_DOC], rows[PL]
        self.assertEqual(validate("document-meta.schema.json", child), [])
        self.assertEqual((child["doc_type"], child["parent_doc_id"]), ("phu_luc", PDF_DOC))
        for name in ("official_number", "issued_date", "valid_from", "status", "domain", "groups", "verified_by"):
            self.assertEqual(child[name], parent[name], name)
        for name in ("signers", "consolidates", "file_parts"):
            self.assertNotIn(name, child)
        self.assertTrue((self.root / "van_ban" / "lao_dong" / "phu_luc" / child["file_name"]).is_file())
        chunks, report = self.ingest()
        [chunk] = [c for c in chunks if c["chunk_id"] == f"{PDF_DOC}#pl01"]
        self.assertEqual(chunk["doc_id"], PDF_DOC)
        self.assertIn(ENTRY, chunk["content"])
        self.assertEqual(report["blocked_documents"], [])

    def test_scanned_appendix_needs_a_note_and_is_reported_at_ingestion(self):
        scan = b"%PDF-1.4 scan"
        self.put(f"{e.PDF}_pl01.pdf", scan)
        self.check(scan, "scan")
        self.prepare(e.PDF)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 1)
        self.assertIn("appendix_unusable", err)
        self.assertEqual(self.decide(e.PDF, note="Nhập trước, phụ lục chờ OCR")[0], 0)
        rows = self.manifest()
        self.assertEqual(sorted(rows), [PDF_DOC])
        [issue] = rows[PDF_DOC]["accepted_issues"]
        self.assertTrue(issue["code"] == "appendix_unusable" and issue["detail"].startswith("pl01: "))
        _, report = self.ingest()
        self.assertEqual([(w["code"], w["detail"]) for w in report["warnings"] if w["code"].startswith("a")
                          and w["code"] != "amender_not_ingested"], [("appendix_blocked", PL)])

    def test_status_of_the_parent_carries_to_the_appendix(self):
        self.reopen(e.A)
        self.put(f"{e.A}.docx", a_docx())
        self.put(f"{e.A}_pl01.docx", appendix_docx())
        self.prepare(e.A)
        self.assertEqual(self.decide(e.A)[0], 0)
        key = "905_2018_ND-CP"
        self.assertNotEqual(self.manifest()[key + "__pl01"]["status"], "het_hieu_luc_toan_bo")
        self.prepare(e.PDF)  # it repeals A
        self.assertFalse([i for i in self.work(e.PDF, "report.json")["items"] if "__pl" in i["key"]])
        self.assertEqual(self.decide(e.PDF)[0], 0)
        rows = self.manifest()
        for name in ("status", "valid_to", "status_checked_at"):
            self.assertEqual(rows[key + "__pl01"][name], rows[key][name], name)
        self.assertEqual(rows[key]["status"], "het_hieu_luc_toan_bo")
        meta = self.root / "van_ban" / "lao_dong" / "phu_luc" / f"{rows[key + '__pl01']['file_name']}.meta.json"
        self.assertIn("het_hieu_luc_toan_bo", meta.read_text(encoding="utf-8"))

    def test_stopped_write_then_again_gives_the_same_bytes(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        real = write_bytes_atomic

        def failing(path, data):
            if path.name == "manifest.jsonl":
                raise OSError("disk")
            real(path, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", failing):
            self.assertEqual(self.decide(e.PDF)[0], 1)
        self.assertEqual(self.cli("approve", e.PDF, "--by", "m2")[0], 0)
        first = self.files()
        code, out, _ = self.cli("approve", e.PDF, "--by", "m2")
        self.assertEqual((code, self.files()), (0, first))
        self.assertIn("không ghi gì", out)
        clean = type(self)("test_stopped_write_then_again_gives_the_same_bytes")
        clean.setUp()
        self.addCleanup(clean.doCleanups)
        for name in (f"{e.PDF}.pdf", f"{e.PDF}_pl01.docx"):  # the same bytes and dates: docx zips carry the time
            source = self.root / "nhap" / "quy_pham" / "LD" / name
            clean.put(name, source.read_bytes())
            os.utime(clean.root / "nhap" / "quy_pham" / "LD" / name, ns=(0, source.stat().st_mtime_ns))
        pdf = (self.root / "nhap" / "quy_pham" / "LD" / f"{e.PDF}.pdf").read_bytes()
        clean.check(pdf, "chu")
        clean.prepare(e.PDF)
        clean.decide(e.PDF)
        self.assertEqual(sorted(clean.files()), sorted(first))
        self.assertEqual(clean.files()["manifest.jsonl"], first["manifest.jsonl"])

    def test_approving_again_without_the_appendix_drops_its_row(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        self.assertEqual(self.decide(e.PDF)[0], 0)
        stored = self.manifest()[PL]["file_name"]
        (self.root / "nhap" / "quy_pham" / "LD" / f"{e.PDF}_pl01.docx").unlink()
        self.reopen(e.PDF)
        self.prepare(e.PDF)
        code, out, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        self.assertNotIn(PL, self.manifest())
        self.assertIn(f"van_ban/lao_dong/phu_luc/{stored}", out)
        self.assertIn(f"van_ban/lao_dong/phu_luc/{stored}.meta.json", out)


if __name__ == "__main__":
    unittest.main()
