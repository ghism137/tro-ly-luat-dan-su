"""B2 on the work items B1 wrote (spec 002 T017; FR-008, FR-018, FR-033). Invented documents."""

import datetime as dt
import hashlib
import json
import os
import unittest
from unittest import mock

from intake import b2_extract
from intake.b4_run import run_b4
from intake.schemas import validate
from intake.textdoc import TextDoc
from tests import fixtures_docx as fx
from tests.intake_b1_helpers import BODY, InboxCase, docx

HEADER = fx.table([["CHÍNH PHỦ", "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc"],
                   ["Số: 01/2099/NĐ-CP", "Hà Nội, ngày 5 tháng 3 năm 2099"]])


def lines(*items: str) -> str:
    return "".join(fx.paragraph(item) for item in items)


def decree(*extra: str, footnotes=None, mark: str = "") -> bytes:
    body = HEADER + lines("NGHỊ ĐỊNH", "Căn cứ văn bản mẫu;") + fx.paragraph("Điều 1. Phạm vi thử nghiệm", mark)
    body += lines(BODY, *extra, "TM. CHÍNH PHỦ", "THỦ TƯỚNG", "Nguyễn Văn Mẫu")
    return fx.make_docx(body, footnotes=footnotes)


class B2Case(InboxCase):
    def receive(self, data: bytes, **row):
        self.tree(fx.catalog_row(**row))
        self.put("LD-01.docx", data)
        self.run_b1()
        self.assertIsNone(self.stopped())
        self.out = self.root / "xu_ly" / "LD-01"

    def extract(self):
        return b2_extract.extract(root=self.root).results[0]

    def structure(self) -> dict:
        return json.loads((self.out / "structure.json").read_text(encoding="utf-8"))

    def text(self) -> str:
        return (self.out / "text.md").read_bytes().decode("utf-8")

    def replace_copy(self, data: bytes) -> None:
        """Change the named copy and make intake.json agree with it."""
        item = self.item()
        (self.out / item["file_name"]).write_bytes(data)
        item["file_sha256"] = hashlib.sha256(data).hexdigest()
        (self.out / "intake.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")


class ExtractTests(B2Case):
    def test_writes_text_and_a_valid_structure_that_b4_reads(self):
        self.receive(decree(footnotes={2: "Chú thích mẫu."}, mark=fx.footnote_ref(2)))
        self.assertEqual(self.extract().status, "written")
        out, text = self.structure(), self.text()
        self.assertEqual(validate("structure.schema.json", out), [])
        self.assertNotIn("\r", text)
        article = next(n for n in out["nodes"] if n["level"] == "dieu")
        self.assertTrue(text[article["char_start"]:].startswith("Điều 1. Phạm vi"))
        self.assertEqual(out["footnotes"], [{"marker": "[^1]", "text": "Chú thích mẫu.", "anchor": "d1"}])
        self.assertEqual({k: v["value"] for k, v in out["fields"].items()},
                         {"official_number": "01/2099/NĐ-CP", "issued_date": "2099-03-05", "issuer": "CHÍNH PHỦ",
                          "signers": ["Nguyễn Văn Mẫu"]})
        report = run_b4(self.out, self.root / "danh_muc" / "catalog.csv", self.root / "van_ban" / "relations.jsonl",
                        today=dt.date(2099, 6, 1))
        self.assertEqual({k: report["merged_meta"].get(k) for k in out["fields"]},
                         {k: v["value"] for k, v in out["fields"].items()})

    def test_second_run_writes_nothing_and_a_new_parser_version_rewrites(self):
        self.receive(decree())
        self.extract()
        for file in self.out.iterdir():
            os.utime(file, (1_000, 1_000))
        first = self.snapshot("xu_ly")
        self.assertEqual(self.extract().status, "unchanged")
        self.assertEqual(self.snapshot("xu_ly"), first)
        with mock.patch.object(b2_extract, "PARSER_VERSION", "structure-next"):
            self.assertEqual(self.extract().status, "written")
        self.assertEqual(self.structure()["parser_version"], "structure-next")

    def test_a_missing_text_is_written_again_with_the_same_bytes(self):
        self.receive(decree())
        self.extract()
        first = (self.out / "text.md").read_bytes(), (self.out / "structure.json").read_bytes()
        (self.out / "text.md").unlink()
        self.assertEqual(self.extract().status, "written")
        self.assertEqual(((self.out / "text.md").read_bytes(), (self.out / "structure.json").read_bytes()), first)

    def test_a_copy_changed_after_b1_stops_and_drops_the_old_text(self):
        self.receive(decree())
        self.extract()
        (self.out / self.item()["file_name"]).write_bytes(docx(extra="khac"))
        self.assertEqual(self.extract().status, "stopped")
        out = self.structure()
        self.assertEqual((out["stopped"]["code"], out["nodes"], out["fields"]), ("file_changed", [], {}))
        self.assertFalse((self.out / "text.md").exists())
        self.assertEqual(self.extract().status, "unchanged")

    def test_an_unreadable_file_stops(self):
        self.receive(decree())
        self.replace_copy(b"khong phai docx")
        self.assertEqual(self.extract().status, "stopped")
        self.assertEqual(self.structure()["stopped"]["code"], "unreadable_file")

    def test_no_article_stops_but_keeps_the_text(self):
        self.receive(decree())
        self.replace_copy(fx.make_docx(HEADER + lines("Mục 1", BODY)))
        self.assertEqual(self.extract().status, "stopped")
        self.assertEqual(self.structure()["stopped"]["code"], "no_article")
        self.assertIn("Số: 01/2099/NĐ-CP", self.text())

    def test_structure_errors_do_not_stop(self):
        self.receive(decree("Điều 5. Nhảy số", BODY))
        self.assertEqual(self.extract().status, "written")
        self.assertIn("article_order", {e["code"] for e in self.structure()["errors"]})

    def test_b1_stop_and_ocr_are_not_run(self):
        self.receive(decree())
        for change, reason in (({"stopped": {"code": "duplicate", "detail": "x"}}, "duplicate"),
                               ({"text_source": "ocr"}, "OCR")):
            with self.subTest(reason=reason):
                item = self.item() | change
                (self.out / "intake.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
                result = self.extract()
                self.assertEqual(result.status, "not_run")
                self.assertIn(reason, result.reason)
                self.assertFalse((self.out / "structure.json").exists())
                self.run_b1()

    def test_an_unknown_id_is_an_error(self):
        self.receive(decree())
        with self.assertRaises(ValueError):
            b2_extract.extract(["LD-09"], root=self.root)

    def test_pdf_lines_removed_and_lost_content(self):
        self.receive(decree())
        item = self.item() | {"file_format": "pdf", "text_source": "pdf_text"}
        (self.out / "intake.json").write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
        doc = TextDoc(text="Điều 1. A\nx.", removed_lines=[{"page": 1, "text": "1", "reason": "so_trang"}],
                      warnings=["pdf_table_raw", "formula_not_read:2"])
        with mock.patch.object(b2_extract, "read_pdf", return_value=doc):
            self.extract()
        out = self.structure()
        self.assertEqual(out["removed_lines"], doc.removed_lines)
        self.assertEqual([e["code"] for e in out["errors"]], ["formula_not_read"])
        self.assertIn({"code": "pdf_table_raw", "detail": ""}, out["issues"])


class GenreTests(B2Case):
    def codes(self, key: str) -> set[str]:
        return {e["code"] for e in self.structure()[key]}

    def test_a_lone_quote_blocks_only_where_the_text_may_amend(self):
        lone = "Cụm từ “chưa đóng ngoặc."
        for title, extra, where in (("Nghị định mẫu", lone, "issues"),
                                    ("Nghị định sửa đổi mẫu", lone, "errors"),
                                    ("Nghị định mẫu", "Khoản 1 được sửa đổi như sau: " + lone, "errors")):
            with self.subTest(title=title, extra=extra):
                self.receive(decree(extra), title=title)
                self.extract()
                self.assertIn("quote_unbalanced", self.codes(where))

    def test_genre_of_the_catalog_row_and_of_a_consolidated_text(self):
        genre = b2_extract.genre_of
        self.assertEqual(genre({"doc_type": "nghi_dinh", "catalog_row": {"role": "Sửa đổi"}}, ""), "amending")
        self.assertEqual(genre({"doc_type": "vbhn", "catalog_row": {"role": "Sửa đổi"}}, ""), "consolidated")
        self.assertEqual(genre({"doc_type": "nghi_dinh"}, "Điều 1."), "standard")


if __name__ == "__main__":
    unittest.main()
