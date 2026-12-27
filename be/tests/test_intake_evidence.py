"""Spec 002 T015, research R7: quote matching, dates and official numbers. All sentences are invented."""

import datetime as dt
import unicodedata
import unittest

from intake.evidence import contains_number, contains_quote, normalize, read_date


class NormalizeTests(unittest.TestCase):
    def test_spaces_footnote_marks_and_nfc(self):
        decomposed = unicodedata.normalize("NFD", "Quy định mẫu")
        self.assertEqual(normalize(f"  {decomposed}\xa0 có[^12]\n\nhiệu\tlực  "), "Quy định mẫu có hiệu lực")

    def test_case_is_kept(self):
        self.assertFalse(contains_quote("Quy định mẫu", "quy định mẫu"))


class QuoteTests(unittest.TestCase):
    SOURCE = "Điều 9. Hiệu lực\nQuy định này có hiệu lực[^1] từ ngày 11 tháng 7\nnăm 2099."

    def test_found_across_lines_and_marks(self):
        self.assertTrue(contains_quote(self.SOURCE, "có hiệu lực từ ngày 11 tháng 7 năm 2099."))
        self.assertTrue(contains_quote(self.SOURCE, "hiệu  lực[^7] từ\nngày 11"))

    def test_changed_or_empty_quote_is_not_found(self):
        self.assertFalse(contains_quote(self.SOURCE, "có hiệu lực kể từ ngày 11"))
        self.assertFalse(contains_quote(self.SOURCE, "  [^1] "))

    def test_quote_must_not_cut_a_number(self):
        self.assertFalse(contains_quote("Số: 15/2099/NĐ-CP", "5/2099/NĐ-CP"))
        self.assertFalse(contains_quote("từ ngày 1/7/20990", "1/7/2099"))
        self.assertTrue(contains_quote("Số 15/2099 và số 5/2099", "5/2099"))


class DateTests(unittest.TestCase):
    def test_both_forms(self):
        self.assertEqual(read_date("Ngày 01 tháng 07 năm 2099"), dt.date(2099, 7, 1))
        self.assertEqual(read_date("từ 1/7/2099."), dt.date(2099, 7, 1))
        self.assertEqual(read_date("ngày 1 tháng\n7[^2] năm 2099"), dt.date(2099, 7, 1))

    def test_date_that_does_not_exist(self):
        self.assertIsNone(read_date("ngày 31 tháng 2 năm 2099"))
        self.assertIsNone(read_date("29/2/2099"))
        self.assertIsNone(read_date("không có ngày, chỉ có số 5/2099/NĐ-CP"))
        self.assertIsNone(read_date("mã 1/2/3/2099"))

    def test_several_dates_take_the_one_after_hieu_luc(self):
        for lead in ("hiệu lực từ ngày", "hiệu lực thi hành kể từ ngày", "hiệu lực:", "Hiệu lực bắt đầu từ ngày"):
            with self.subTest(lead=lead):
                quote = f"Văn bản ký ngày 2/1/2098 có {lead} 1/7/2099"
                self.assertEqual(read_date(quote), dt.date(2099, 7, 1))

    def test_several_dates_without_one_clear_answer(self):
        self.assertIsNone(read_date("từ ngày 2/1/2098 đến ngày 1/7/2099"))
        self.assertIsNone(read_date("hiệu lực của văn bản ký ngày 2/1/2098 và ngày 1/7/2099"))
        self.assertIsNone(read_date("hết hiệu lực từ ngày 2/1/2098, có hiệu lực từ ngày 1/7/2099"))
        self.assertIsNone(read_date("ký ngày 2/1/2098, có hiệu lực từ ngày 30/2/2099"))

    def test_same_date_twice(self):
        self.assertEqual(read_date("1/7/2099 (ngày 01 tháng 7 năm 2099)"), dt.date(2099, 7, 1))


class NumberTests(unittest.TestCase):
    def test_d_and_stroked_d_are_the_same(self):
        self.assertTrue(contains_number("Nghị định số 05/2099/ND-CP.", "05/2099/NĐ-CP"))
        self.assertTrue(contains_number("(05/2099/NĐ-CP)", "05/2099/ND-CP"))

    def test_only_the_whole_number(self):
        for quote, number in [
            ("15/2099/NĐ-CP", "5/2099/NĐ-CP"),
            ("số 05/2099/QH14", "05/2099/QH1"),
            ("05/2099/TT-AAA-BBB", "05/2099/TT-AAA"),
            ("7/05/2099/TT-AAA", "05/2099/TT-AAA"),
            ("1.5/2099/TT-AAA", "5/2099/TT-AAA"),
            ("không có số", "05/2099/NĐ-CP"),
            ("05/2099/NĐ-CP", "  "),
        ]:
            with self.subTest(quote=quote, number=number):
                self.assertFalse(contains_number(quote, number))


if __name__ == "__main__":
    unittest.main()
