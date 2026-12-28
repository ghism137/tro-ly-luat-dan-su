"""Spec 002 T008: read the catalog and change `download_status` / `status` without touching any other byte."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake.catalog import COLUMNS, read_catalog, row_doc_id, update_row
from tests import fixtures_docx as fx

HEADER = ",".join(COLUMNS)


def line(catalog_id: str, **cells: str) -> str:
    """One CSV row; a value in `cells` is raw CSV, quotes included."""
    base = {"id": catalog_id, "status": "chua_xac_dinh", "download_status": "da_tai"} | cells
    return ",".join(base.get(column, "") for column in COLUMNS)


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "catalog.csv"

    def write(self, text: str, bom: str = "\ufeff") -> bytes:
        data = (bom + text).encode("utf-8")
        self.path.write_bytes(data)
        return data


class ReadTests(Base):
    def test_fixture_tree(self):
        root = fx.make_data_tree(self.path.parent, [fx.catalog_row(), fx.catalog_row("LD-02", title="Khác")])
        rows = read_catalog(root / "danh_muc" / "catalog.csv")
        self.assertEqual([(r["id"], r["title"]) for r in rows], [("LD-01", "Nghị định mẫu"), ("LD-02", "Khác")])

    def test_empty_rows_are_skipped_and_extra_columns_kept(self):
        blank = "," * len(COLUMNS)
        self.write(f"{HEADER},them\r\n{line('LD-01')},x\r\n{blank}\r\n\r\n")
        rows = read_catalog(self.path)
        self.assertEqual([(r["id"], r["them"]) for r in rows], [("LD-01", "x")])

    def test_doc_id_of_a_row(self):
        number = "05/2099/NĐ-CP"
        self.assertEqual(row_doc_id({"doc_id": "", "official_number": number}), "05_2099_ND-CP")  # as people leave it
        self.assertEqual(row_doc_id({"doc_id": " 05_2099_ND-CP ", "official_number": "khác"}), "05_2099_ND-CP")
        self.assertEqual(row_doc_id({"doc_id": "", "official_number": "chưa rõ"}), "")
        self.assertEqual(row_doc_id({}), "")

    def test_untrustworthy_files_raise(self):
        cases = {
            "thiếu cột": "id,title\nLD-01,a\n",
            "trùng cột": f"{HEADER},id\n",
            "thiếu ô": f"{HEADER}\nLD-01,a\n",
            "ngoặc hở": f'{HEADER}\n{line("LD-01", notes=chr(34) + "a")}\n',
            "chữ sau ngoặc": f'{HEADER}\n{line("LD-01", notes=chr(34) + "a" + chr(34) + "b")}\n',
            "rỗng": "",
            "ô quá lớn": f'{HEADER}\n{line("LD-01", notes="a" * 200_000)}\n',
        }
        for name, text in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                self.write(text)
                read_catalog(self.path)


class UpdateTests(Base):
    NOTES = '"ghi chú, có phẩy\nvà ""ngoặc""\r\nhai dòng"'

    def text(self, status: str, download: str, eol: str, last: str) -> str:
        rows = [
            HEADER,
            line("LD-01", title='"Tên, một"', notes=self.NOTES, status='"chua_xac_dinh"'),
            line("LD-02", title='"Tên hai"', official_number='5" lẻ', notes=self.NOTES, status=status,
                 download_status=download),
            "",
            line("LD-03", title='""'),
        ]
        return eol.join(rows) + last

    def test_only_the_changed_cells_differ(self):
        for bom, eol, last in [("\ufeff", "\r\n", "\r\n"), ("", "\n", ""), ("\ufeff", "\r", "\r")]:
            for quote in ("", '"'):
                with self.subTest(bom=bom, eol=eol, quote=quote):
                    self.write(self.text(f"{quote}chua_xac_dinh{quote}", f"{quote}da_tai{quote}", eol, last), bom)
                    before = update_row(self.path, "LD-02", download_status="da_duyet", status="con_hieu_luc")
                    self.assertEqual((before["download_status"], before["status"]), ("da_tai", "chua_xac_dinh"))
                    want = self.text(f"{quote}con_hieu_luc{quote}", f"{quote}da_duyet{quote}", eol, last)
                    self.assertEqual(self.path.read_bytes(), (bom + want).encode("utf-8"))

    def test_one_cell_and_quoted_original(self):
        data = self.write(self.text("chua_xac_dinh", "da_tai", "\r\n", "\r\n"))
        update_row(self.path, "LD-01", status="het_hieu_luc_mot_phan")
        self.assertEqual(self.path.read_bytes(), data.replace(b'"chua_xac_dinh"', b'"het_hieu_luc_mot_phan"'))

    def test_nothing_to_change_is_not_written(self):
        self.write(self.text("chua_xac_dinh", "da_tai", "\n", "\n"))
        with mock.patch("intake.catalog.write_bytes_atomic") as write:
            update_row(self.path, "LD-02", download_status="da_tai")
            update_row(self.path, "LD-02")
        write.assert_not_called()

    def test_refused_updates_write_nothing(self):
        data = self.write(f"{HEADER}\n{line('LD-01')}\n{line('LD-02')}\n{line('LD-02')}\n")
        cases = [
            ("LD-09", {"download_status": "da_duyet"}),
            ("ld-01", {"download_status": "da_duyet"}),
            ("LD-02", {"download_status": "da_duyet"}),
            ("LD-01", {"download_status": "duyet"}),
            ("LD-01", {"download_status": "da_duyet", "status": ""}),
            ("LD-01", {"status": "con_hieu_luc,x"}),
        ]
        for catalog_id, changes in cases:
            with self.subTest(catalog_id=catalog_id, changes=changes), self.assertRaises(ValueError):
                update_row(self.path, catalog_id, **changes)
        self.assertEqual(self.path.read_bytes(), data)

    def test_other_encodings_and_failed_writes_leave_the_file(self):
        self.path.write_bytes(HEADER.encode() + b"\nLD-01\xe9\n")
        with self.assertRaises(ValueError):
            update_row(self.path, "LD-01", download_status="da_duyet")
        data = self.write(f"{HEADER}\n{line('LD-01')}\n")
        with mock.patch("intake.jsonio.os.replace", side_effect=PermissionError("x")):
            with self.assertRaises(PermissionError):
                update_row(self.path, "LD-01", download_status="da_duyet")
        self.assertEqual(self.path.read_bytes(), data)
        self.assertEqual([p.name for p in self.path.parent.iterdir()], ["catalog.csv"])


if __name__ == "__main__":
    unittest.main()
