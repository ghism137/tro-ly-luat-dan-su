"""Spec 002 T014, research R6: visible text, `saved from url` and effect labels. All pages are invented."""

import unittest

from intake.evidence import contains_quote
from intake.html_text import read_snapshot
from tests.fixtures_docx import source_page_html


def page(body: str, head: str = "") -> str:
    return f"<!DOCTYPE html>\n<html><head>{head}</head><body>{body}</body></html>"


class TextTests(unittest.TestCase):
    def test_sample_page(self):
        got = read_snapshot(source_page_html(), "vbpl")
        self.assertEqual(got.saved_from_url, "https://vbpl.vn/trang-mau")
        self.assertEqual((got.status, got.valid_from, got.valid_to), ("Còn hiệu lực", "01/07/2020", None))
        self.assertIn("Văn bản mẫu 01/2099/NĐ-CP", got.text)
        for hidden in ("var x", "color: black", "Trang mẫu", "saved from"):
            self.assertNotIn(hidden, got.text)

    def test_normalized_like_r7(self):
        got = read_snapshot(page("<p>Quy&nbsp;định\nmẫu <b>có</b><i> hiệu</i>\n lực</p><p>ngay</p>"), "vbpl")
        self.assertEqual(got.text, "Quy định mẫu có hiệu lực ngay")
        self.assertTrue(contains_quote(got.text, "mẫu có hiệu lực"))

    def test_saved_from_only_before_the_page(self):
        spoof = "<!-- saved from url=(0020)https://example.test/x -->"
        self.assertIsNone(read_snapshot(page(spoof), "vbpl").saved_from_url)
        self.assertEqual(read_snapshot(spoof + page(""), "vbpl").saved_from_url, "https://example.test/x")


class LabelTests(unittest.TestCase):
    def read(self, body: str, site: str = "vbpl"):
        got = read_snapshot(page(body), site)
        return got.status, got.valid_from, got.valid_to

    def test_table_cells_and_source_line_breaks(self):
        rows = (
            "<table><tr>\n<th>Tình trạng\n hiệu lực:</th>\n<td> Hết hiệu lực <span>một phần</span></td></tr>"
            "<tr><td>Ngày có hiệu lực</td><td>ngày 1 tháng 7 năm 2098</td></tr>"
            "<tr><td>Ngày hết hiệu lực:</td><td>2/1/2099</td></tr></table>"
        )
        self.assertEqual(self.read(rows), ("Hết hiệu lực một phần", "ngày 1 tháng 7 năm 2098", "2/1/2099"))

    def test_empty_cell_does_not_borrow_the_next_value(self):
        rows = "<table><tr><td>Ngày hết hiệu lực:</td><td></td><td>2/1/2099</td></tr></table>"
        self.assertEqual(self.read(rows), (None, None, None))

    def test_unknown_labels_or_values_stay_missing(self):
        body = (
            "<p>Hiệu lực: Còn hiệu lực</p><p>Tình trạng hiệu lực: đang cập nhật</p>"
            "<p>Ngày có hiệu lực: 31/2/2099</p><p>Ngày hết hiệu lực: sau 2/1/2099</p>"
            "<p>Xem Ngày có hiệu lực: 1/1/2099</p>"
        )
        self.assertEqual(self.read(body), (None, None, None))

    def test_repeated_label_must_agree(self):
        same = "<p>Tình trạng hiệu lực: Còn hiệu lực</p>"
        self.assertEqual(self.read(same + same)[0], "Còn hiệu lực")
        for other in ("Hết hiệu lực toàn bộ", "?"):
            with self.subTest(other=other):
                self.assertIsNone(self.read(f"{same}<p>Tình trạng hiệu lực: {other}</p>")[0])

    def test_site_without_a_label_table(self):
        got = read_snapshot(source_page_html(), "toaan")
        self.assertEqual((got.status, got.valid_from), (None, None))
        self.assertIn("Còn hiệu lực", got.text)


if __name__ == "__main__":
    unittest.main()
