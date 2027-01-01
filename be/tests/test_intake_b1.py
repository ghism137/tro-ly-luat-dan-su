import hashlib
import os
import unittest

from intake.schemas import validate
from tests import fixtures_docx as fx
from tests.intake_b1_helpers import MTIME, InboxCase, docx

BASE = "01_2099_ND-CP__nghi-dinh-mau"


class ReceiveTests(InboxCase):
    def test_docx_is_named_and_described_without_touching_the_inbox(self):
        self.tree()
        source = docx()
        self.put("LD-01.docx", source)
        raw_page = fx.source_page_html().encode()
        self.put("LD-01.html", raw_page)
        before = self.snapshot("nhap")
        result = self.run_b1()
        item = self.item()
        self.assertEqual(validate("intake.schema.json", item), [])
        self.assertIsNone(item["stopped"])
        self.assertEqual(
            {k: item[k] for k in ("doc_id", "domain", "doc_type", "doc_type_basis", "text_source", "crawler",
                                  "file_name", "file_path", "file_format", "saved_from_url", "original_pdf")},
            {"doc_id": "01_2099_ND-CP", "domain": "lao_dong", "doc_type": "nghi_dinh", "doc_type_basis": "suffix",
             "text_source": "docx", "crawler": "m1", "file_name": f"{BASE}.docx",
             "file_path": f"xu_ly/LD-01/{BASE}.docx", "file_format": "docx",
             "saved_from_url": "https://vbpl.vn/trang-mau", "original_pdf": None})
        self.assertEqual(item["retrieved_at"], "2030-03-18T00:46:40+07:00")
        self.assertEqual(item["source_snapshot"], [f"{BASE}__nguon.html"])
        self.assertEqual(item["source_snapshot_sha256"], {f"{BASE}__nguon.html": hashlib.sha256(raw_page).hexdigest()})
        self.assertEqual((self.root / item["file_path"]).read_bytes(), source)
        self.assertEqual(self.roles(), {"LD/LD-01.docx": "text", "LD/LD-01.html": "source_snapshot"})
        self.assertEqual(before, self.snapshot("nhap"))
        self.assertEqual(list((self.root / "van_ban").iterdir()), [])  # only B5 writes there
        self.assertEqual([r.id for r in result.results], ["LD-01"])

    def test_second_run_writes_nothing_and_a_new_mtime_does(self):
        self.tree()
        path = self.put("LD-01.docx", docx())
        self.put("LD-01.html", fx.source_page_html().encode())
        self.run_b1()
        out = self.root / "xu_ly" / "LD-01"
        for file in out.iterdir():
            os.utime(file, (1_000, 1_000))
        first = self.snapshot("xu_ly")
        self.run_b1()
        self.assertEqual(first, self.snapshot("xu_ly"))
        os.utime(path, (MTIME + 60, MTIME + 60))
        old = self.item()["inputs_sha256"]
        self.run_b1()
        self.assertNotEqual(self.item()["inputs_sha256"], old)

    def test_missing_snapshot_does_not_stop(self):
        self.tree()
        self.put("LD-01.docx", docx())
        self.run_b1()
        self.assertIsNone(self.stopped())
        self.assertEqual(self.item()["source_snapshot"], [])
        self.assertNotIn("source_snapshot_sha256", self.item())

    def test_missing_source_url_stops_and_removes_the_earlier_copy(self):
        self.tree()
        self.put("LD-01.docx", docx())
        self.run_b1()
        self.tree(fx.catalog_row(source_url=" "))
        self.run_b1()
        self.assertEqual(self.stopped(), "missing_source_url")
        self.assertNotIn("file_name", self.item())
        self.assertEqual([p.name for p in (self.root / "xu_ly" / "LD-01").iterdir()], ["intake.json"])

    def test_other_reasons_to_stop(self):
        cases = {
            "missing_file": fx.catalog_row("LD-01"),
            "assignee": fx.catalog_row("LD-02", assignee="", official_number="02/2099/NĐ-CP"),
            "doc_id": fx.catalog_row("LD-03", official_number="99/QĐ-MAU"),
            "doc_type": fx.catalog_row("LD-04", official_number="04/2099/QĐ-MAU"),
            "domain": fx.catalog_row("LD-05", domain="", official_number="05/2099/NĐ-CP"),
        }
        self.tree(*cases.values())
        for i in range(2, 6):
            self.put(f"LD-0{i}.docx", docx(extra=str(i)))
        self.run_b1()
        for code, row in cases.items():
            self.assertEqual(self.stopped(row["id"]), code, code)
            self.assertEqual(validate("intake.schema.json", self.item(row["id"])), [])

    def test_type_of_a_national_assembly_document_comes_from_its_heading(self):
        numbers = {"LD-01": "01/2099/QH15", "LD-02": "02/2099/QH15", "LD-03": "03/2099/UBTVQH15", "LD-04": "04/2099/QH15"}
        self.tree(*[fx.catalog_row(i, official_number=n) for i, n in numbers.items()])
        self.put("LD-01.docx", docx("QUỐC HỘI", "BỘ LUẬT", "THỬ NGHIỆM"))
        self.put("LD-02.docx", docx("LUẬT THỬ NGHIỆM"))
        self.put("LD-03.docx", docx("NGHỊ QUYẾT", "Về việc thử"))
        self.put("LD-04.docx", docx("Căn cứ Luật thử nghiệm;", "LUẬT"))
        self.run_b1()
        self.assertEqual([self.item(i).get("doc_type") for i in numbers],
                         ["bo_luat", "luat", "nghi_quyet_ubtvqh", None])
        self.assertEqual(self.item("LD-01")["doc_type_basis"], "heading")
        self.assertEqual(self.stopped("LD-04"), "doc_type")

    def test_skipped_rows_and_unknown_files_are_only_reported(self):
        self.tree(fx.catalog_row("LD-01", download_status="bo_qua"),
                  fx.catalog_row("LD-02", download_status="chua_tim", official_number="02/2099/NĐ-CP"))
        self.put("LD-01.docx", docx())
        self.put("LD-02.docx", docx(extra="2"))
        self.put("tai-ve.docx", docx())
        run = self.run_b1()
        self.assertEqual((run.skipped, run.extra_files, run.unmatched, run.results),
                         (1, ["LD/LD-01.docx"], ["LD/tai-ve.docx"], []))
        self.assertEqual(list((self.root / "xu_ly").iterdir()), [])
        self.assertEqual(self.run_b1(["LD-01"]).not_due, ["LD-01"])
        with self.assertRaises(ValueError):
            self.run_b1(["LD-99"])

    def test_only_the_asked_rows_run(self):
        self.tree(fx.catalog_row("LD-01"), fx.catalog_row("LD-02", official_number="02/2099/NĐ-CP"))
        self.put("LD-01.docx", docx())
        self.put("LD-02.docx", docx(extra="2"))
        self.run_b1(["LD-02"])
        self.assertEqual([p.name for p in (self.root / "xu_ly").iterdir()], ["LD-02"])


class MatchTests(InboxCase):
    def test_a_code_never_takes_the_file_of_a_longer_code(self):
        ids = ["LD-11", "LD-15", "LD-15b"]
        self.tree(*[fx.catalog_row(i, official_number=f"{n}/2099/NĐ-CP") for n, i in enumerate(ids, 1)])
        self.put("LD-11.docx", docx(extra="11"))
        self.put("LD-15.docx", docx(extra="15"))
        self.put("LD-15b.docx", docx(extra="15b"))
        self.put("LD-1.docx", docx(extra="1"))
        self.put("LD-111.docx", docx(extra="111"))
        run = self.run_b1()
        self.assertEqual(run.unmatched, ["LD/LD-1.docx", "LD/LD-111.docx"])
        for catalog_id in ids:
            self.assertEqual(list(self.roles(catalog_id)), [f"LD/{catalog_id}.docx"])

    def test_suffixes_belong_to_the_row_and_an_appendix_is_never_the_text(self):
        self.tree()
        self.put("LD-01_pl01.docx", docx(extra="pl"))
        self.put("LD-01_2.html", fx.source_page_html().encode())
        self.put("LD-01.png", b"x")
        result = self.run_b1().results[0]
        self.assertEqual(self.stopped(), "missing_file")
        self.assertEqual(self.roles(), {"LD/LD-01_pl01.docx": "ignored", "LD/LD-01_2.html": "source_snapshot",
                                        "LD/LD-01.png": "ignored"})
        self.assertIn("phụ lục", " ".join(result.notices))


if __name__ == "__main__":
    unittest.main()
