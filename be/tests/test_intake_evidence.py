"""Spec 002 T015, research R7: quote matching, dates and official numbers. All sentences are invented."""

import datetime as dt
import unicodedata
import unittest

from intake.evidence import contains_number, contains_quote, normalize, read_date, read_effective_date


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


class EffectiveDateTests(unittest.TestCase):
    DATE = dt.date(2099, 7, 1)

    def test_leads_of_an_effect_clause(self):
        for lead in (
            "có hiệu lực từ ngày", "có hiệu lực thi hành kể từ ngày", "thi hành từ ngày", "được áp dụng kể từ ngày",
            "hết hiệu lực kể từ ngày", "hết hiệu lực một phần các quy định tại Điều 5 kể từ ngày",
            "hết hiệu lực các quy định tại Nghị định số 7/2098/NĐ-CP kể từ ngày",
        ):
            for date in ("1/7/2099", "01 tháng 7 năm 2099"):
                with self.subTest(lead=lead, date=date):
                    quote = f"Quy định này {lead} {date}."
                    self.assertEqual(read_effective_date(quote), self.DATE)

    def test_issue_date_after_a_number_is_not_an_effective_date(self):
        for date in ("ngày 25 tháng 6 năm 2099", "ngày 25/6/2099"):
            quote = (
                "Khoản này được sửa đổi, bổ sung theo quy định tại điểm a khoản 1 Điều 43 của Nghị định số "
                f"158/2099/NĐ-CP {date} của Chính phủ quy định chi tiết thi hành"
            )
            with self.subTest(date=date):
                self.assertIsNone(read_effective_date(quote))
                self.assertIsNone(read_effective_date(quote, "158/2099/NĐ-CP"))
                self.assertEqual(read_date(quote), dt.date(2099, 6, 25))
                self.assertEqual(read_effective_date(f"{quote}, có hiệu lực từ ngày 1/7/2099", None), self.DATE)

    def test_a_date_not_tied_to_effect(self):
        for quote in (
            "Ký ngày 1/7/2099", "Hợp đồng giao kết từ ngày 1/7/2099",
            "Quy định cũ hết hiệu lực, trừ hợp đồng ký kể từ ngày 1/7/2099",
            "Quy định cũ hết hiệu lực. Hợp đồng ký kể từ ngày 1/7/2099",
            "có hiệu lực từ ngày 30/2/2099",
        ):
            with self.subTest(quote=quote):
                self.assertIsNone(read_effective_date(quote))

    def test_period_or_two_effect_dates(self):
        self.assertIsNone(read_effective_date("có hiệu lực từ ngày 1/7/2099 đến ngày 31/12/2099"))
        self.assertIsNone(read_effective_date("áp dụng từ ngày 1/7/2099 đến hết ngày 31 tháng 12 năm 2099"))
        self.assertIsNone(read_effective_date("có hiệu lực từ ngày 1/7/2099; thi hành từ ngày 1/8/2099"))
        self.assertEqual(read_effective_date("có hiệu lực từ ngày 1/7/2099, áp dụng từ ngày 1/7/2099"), self.DATE)

    def test_date_of_one_document(self):
        quote = (
            "Khoản này được sửa đổi theo Luật số 01/2098/QH99 ngày 2/1/2098, có hiệu lực kể từ ngày 1/7/2098; "
            "được sửa đổi theo Nghị định số 02/2099/NĐ-CP ngày 3/1/2099, có hiệu lực kể từ ngày 1/7/2099"
        )
        self.assertIsNone(read_effective_date(quote))
        self.assertEqual(read_effective_date(quote, "01/2098/QH99"), dt.date(2098, 7, 1))
        self.assertEqual(read_effective_date(quote, "02/2099/ND-CP"), self.DATE)
        for other in ("03/2099/NĐ-CP", "2/2099/NĐ-CP", "  "):
            with self.subTest(other=other):
                self.assertIsNone(read_effective_date(quote, other))

    def test_date_stops_at_the_next_number(self):
        quote = "Luật số 01/2098/QH99 và Luật số 02/2098/QH99, có hiệu lực từ ngày 1/7/2099"
        self.assertIsNone(read_effective_date(quote, "01/2098/QH99"))
        self.assertEqual(read_effective_date(quote, "02/2098/QH99"), self.DATE)

    def test_number_named_twice(self):
        named = "Luật số 01/2098/QH99 có hiệu lực từ ngày {}; "
        first, second = named.format("1/7/2099"), named.format("1/8/2099")
        self.assertEqual(read_effective_date(first + "xem 01/2098/QH99", "01/2098/QH99"), self.DATE)
        self.assertIsNone(read_effective_date(first + second, "01/2098/QH99"))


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
