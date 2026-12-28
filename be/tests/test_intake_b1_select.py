"""Choosing between files: kinds, duplicates, `.doc` conversion (spec 002 data-model §12, FR-013)."""

import hashlib
import shutil
import unittest
from unittest import mock

from intake.b1_doc import SofficeMissing, heading_type, soffice_convert
from tests import fixtures_docx as fx
from tests import fixtures_manifest as fm
from tests.intake_b1_helpers import InboxCase, docx, pdf

BASE = "01_2099_ND-CP__nghi-dinh-mau"


class FileCheckTests(InboxCase):
    def test_pdf_with_text_is_read_by_code(self):
        self.tree()
        self.put("LD-01.pdf", pdf())
        self.checks((pdf(), "chu", "chu"))
        self.run_b1()
        item = self.item()
        self.assertEqual((item["text_source"], item["file_format"], item["original_pdf"]), ("pdf_text", "pdf", None))
        self.assertEqual(self.roles(), {"LD/LD-01.pdf": "text"})

    def test_pdf_that_needs_ocr_stops(self):
        for kind in ("scan", "scan_co_chu", "lan_lon"):
            self.tree()
            self.put("LD-01.pdf", pdf())
            self.checks((pdf(), kind, kind))
            self.run_b1()
            self.assertEqual((self.stopped(), self.item()["text_source"]), ("ocr", "ocr"), kind)

    def test_pdf_without_an_agreed_check_stops(self):
        for rows, code in (([], "file_check"), ([(pdf(), "chu", "")], "file_check"),
                           ([(pdf(), "chu", "scan")], "file_check"), ([(pdf("khac"), "chu", "chu")], "file_check"),
                           ([(pdf(), "loi_font", "loi_font")], "unusable_file"),
                           ([(pdf(), "hong", "hong")], "unusable_file")):
            self.tree()
            self.put("LD-01.pdf", pdf())
            self.checks(*rows)
            self.run_b1()
            self.assertEqual(self.stopped(), code, rows)

    def test_model_disagreeing_with_a_docx_stops(self):
        self.tree()
        self.put("LD-01.docx", docx())
        self.checks((docx(), "chu", "hong"))
        self.run_b1()
        self.assertEqual(self.stopped(), "file_check")


class ChoiceTests(InboxCase):
    def test_docx_goes_before_pdf_and_the_pdf_is_kept(self):
        self.tree()
        self.put("LD-01.docx", docx())
        self.put("LD-01.pdf", pdf())  # no check needed: it is not the text
        self.run_b1()
        item = self.item()
        self.assertEqual(item["original_pdf"], f"{BASE}.pdf")
        self.assertEqual((self.root / "xu_ly" / "LD-01" / f"{BASE}.pdf").read_bytes(), pdf())
        self.assertEqual(self.roles(), {"LD/LD-01.docx": "text", "LD/LD-01.pdf": "original_pdf"})

    def test_pdf_with_text_goes_before_a_broken_docx(self):
        self.tree()
        self.put("LD-01.docx", b"hong")
        self.put("LD-01.pdf", pdf())
        self.checks((pdf(), "chu", "chu"))
        self.run_b1()
        self.assertEqual(self.item()["file_format"], "pdf")
        self.assertEqual(self.roles()["LD/LD-01.docx"], "ignored")

    def test_tie_takes_the_first_name_and_says_so(self):
        self.tree()
        self.put("LD-01_2.docx", docx(extra="hai"))
        self.put("LD-01.docx", docx(extra="mot"))
        result = self.run_b1().results[0]
        self.assertEqual(self.roles(), {"LD/LD-01.docx": "text", "LD/LD-01_2.docx": "ignored"})
        self.assertIn("duplicate_document", result.notices[0])

    def test_same_bytes_twice_in_a_row(self):
        self.tree()
        self.put("LD-01.docx", docx())
        self.put("LD-01_2.docx", docx())
        result = self.run_b1().results[0]
        second = self.item()["received"][1]
        self.assertEqual((second["role"], second["duplicate_of"]), ("ignored", "LD/LD-01.docx"))
        self.assertNotIn("duplicate_document:", " ".join(result.notices))

    def test_same_file_under_two_codes_goes_to_the_row_received_first(self):
        self.tree(fx.catalog_row("LD-01"), fx.catalog_row("LD-02", official_number="02/2099/NĐ-CP"))
        self.put("LD-01.docx", docx())
        self.put("LD-02.docx", docx())
        self.run_b1(["LD-02"])  # the answer does not depend on what ran before
        self.assertEqual(self.stopped("LD-02"), "duplicate_file")
        self.assertEqual(self.item("LD-02")["received"][0]["duplicate_of"], "LD/LD-01.docx")
        self.run_b1()
        self.assertIsNone(self.stopped("LD-01"))
        self.assertEqual([p.name for p in (self.root / "xu_ly" / "LD-02").iterdir()], ["intake.json"])

    def test_an_approved_row_was_received_first(self):
        self.tree(fx.catalog_row("LD-01"),
                  fx.catalog_row("LD-02", download_status="da_duyet", official_number="02/2099/NĐ-CP"))
        self.put("LD-01.docx", docx())
        self.put("LD-02.docx", docx())
        stored = fm.document_meta("02_2099_ND-CP", file_sha256=hashlib.sha256(docx()).hexdigest())
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", [stored])
        self.run_b1()
        self.assertEqual(self.stopped("LD-01"), "duplicate_file")

    def test_two_rows_of_one_document_keep_the_better_format(self):
        self.tree(fx.catalog_row("LD-01"), fx.catalog_row("LD-02"))
        self.put("LD-01.pdf", pdf())
        self.put("LD-02.docx", docx())
        self.checks((pdf(), "chu", "chu"))
        self.run_b1()
        self.assertEqual((self.stopped("LD-01"), self.stopped("LD-02")), ("duplicate_document", None))


class DocTests(InboxCase):
    def setUp(self):
        super().setUp()
        self.calls = 0

    def convert(self, source, out_dir):
        self.calls += 1
        target = out_dir / "ra.docx"
        target.write_bytes(docx(extra=str(self.calls)))  # like soffice, not the same bytes every time
        return target

    def test_doc_is_converted_once_and_kept(self):
        self.tree()
        self.put("LD-01.doc", b"doc cu")
        self.run_b1(convert=self.convert)
        first = self.snapshot("xu_ly")
        self.run_b1(convert=self.convert)
        self.assertEqual((self.calls, self.snapshot("xu_ly")), (1, first))
        item = self.item()
        self.assertEqual((item["file_name"], item["text_source"]), (f"{BASE}.docx", "docx"))
        self.assertEqual(self.roles(), {"LD/LD-01.doc": "original_doc"})
        self.assertEqual((self.root / "nhap/quy_pham/LD/LD-01.doc").read_bytes(), b"doc cu")

    def test_a_changed_copy_is_converted_again(self):
        self.tree()
        self.put("LD-01.doc", b"doc cu")
        self.run_b1(convert=self.convert)
        (self.root / self.item()["file_path"]).write_bytes(b"sua tay")
        self.run_b1(convert=self.convert)
        self.assertEqual(self.calls, 2)

    def test_a_real_docx_goes_before_the_doc(self):
        self.tree()
        self.put("LD-01.doc", b"doc cu")
        self.put("LD-01.docx", docx())
        self.run_b1(convert=self.convert)
        self.assertEqual(self.calls, 0)
        self.assertEqual(self.roles(), {"LD/LD-01.doc": "original_doc", "LD/LD-01.docx": "text"})

    def test_no_soffice_stops_with_the_way_out(self):
        self.tree()
        self.put("LD-01.doc", b"doc cu")
        with mock.patch.object(shutil, "which", return_value=None):
            with self.assertRaises(SofficeMissing):
                soffice_convert(self.root / "nhap/quy_pham/LD/LD-01.doc", self.root)
            self.run_b1()
        self.assertEqual(self.stopped(), "soffice_missing")
        self.assertIn(".docx", self.item()["stopped"]["detail"])

    def test_a_conversion_without_text_stops(self):
        def empty(source, out_dir):
            (out_dir / "ra.docx").write_bytes(fx.make_docx(fx.paragraph("x")))
            return out_dir / "ra.docx"

        self.tree()
        self.put("LD-01.doc", b"doc cu")
        self.run_b1(convert=empty)
        self.assertEqual(self.stopped(), "unusable_file")


class HeadingTypeTests(unittest.TestCase):
    """A gazette prints the order that promulgates a law before the law itself (invented text)."""

    NUMBER = "45/2099/QH14"
    ORDER = "\n".join(["20-11-2099 - Luật số 45/2099/QH14 Bộ luật Mẫu.", "Số: 08/2099/L-CTN", "LỆNH",
                       "Căn cứ Điều 88 của văn bản mẫu;", "Nguyễn Văn Mẫu", "QUỐC HỘI"])

    def law(self, number_line: str) -> str:
        return "\n".join([self.ORDER, number_line, "BỘ LUẬT", "MẪU", "Căn cứ văn bản mẫu;", "Điều 1. A"])

    def test_the_type_line_is_searched_after_the_own_number_line(self):
        for line in ("Bộ luật số: 45/2099/QH14", "| Bộ luật số: 45/2099/QH14 | Hà Nội |", "Luật số:45/2099/QH14"):
            with self.subTest(line=line):
                self.assertEqual(heading_type(self.law(line), self.NUMBER), "bo_luat")

    def test_without_that_number_line_the_search_stops_at_the_first_grounds(self):
        for line in ("Bộ luật số: 45/2099/QH145", "Số 45/2099/QH14"):
            with self.subTest(line=line):
                self.assertIsNone(heading_type(self.law(line), self.NUMBER))
        self.assertEqual(heading_type("QUỐC HỘI\nLUẬT\nCăn cứ văn bản mẫu;", self.NUMBER), "luat")


if __name__ == "__main__":
    unittest.main()
