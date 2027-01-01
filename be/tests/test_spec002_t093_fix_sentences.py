"""Nearby variants of the expiry-sentence faults found by the independent checks (spec 002 FR-016 ý 12).

All sentences and numbers are made up.
"""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry_dates import scan_effect_dates
from tests.test_spec002_t092a_expiry import DAY, _own

_FROM, _TO = dt.date(2099, 5, 1), dt.date(2100, 12, 31)


class PeriodSentenceTests(unittest.TestCase):
    def test_a_period_with_both_days_is_blocked_however_it_is_worded(self):
        for sentence in (f"Nghị định này được thực hiện kể từ ngày 01/5/2099, đến hết ngày {DAY}.",
                         f"Nghị định này được áp dụng trong từ ngày 01/5/2099 cho đến hết ngày {DAY}.",
                         f"Nghị định này áp dụng bắt đầu từ ngày 01/5/2099 đến hết ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])

    def test_the_end_day_is_the_one_after_until_not_the_one_after_from(self):
        for verb in ("được áp dụng từ", "được thực hiện từ", "được thực hiện kể từ"):
            with self.subTest(verb):
                starts, ends, bad = scan_effect_dates(f"Nghị định này {verb} ngày 01/5/2099 đến hết ngày {DAY}.")
                self.assertEqual((starts, ends, bad), ({_FROM}, {_TO}, False))

    def test_a_khoan_applied_until_a_day_and_a_thing_applied_from_a_day(self):
        khoan = f"Khoản 1 Điều 1 của Nghị định này được áp dụng cho đến hết ngày {DAY}."
        self.assertEqual(_own(f"1. {khoan}"), ["effective_exceptions|d1k1"])
        files = f"Mức mẫu áp dụng đối với hồ sơ nộp từ ngày 01/5/2099 đến hết ngày {DAY}."
        self.assertEqual(_own(f"1. {files}"), [])


class RegulatedThingTests(unittest.TestCase):
    def test_what_the_text_regulates_or_guides_is_what_is_applied(self):
        for sentence in (f"Thông tư này hướng dẫn mức mẫu được thực hiện đến hết ngày {DAY}.",
                         f"Nghị định này quy định về chế độ mẫu được áp dụng đến hết ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), [])

    def test_the_text_going_on_about_itself_or_regulating_in_detail_is_still_read(self):
        for sentence in (f"Nghị định này quy định mức mẫu và được áp dụng đến hết ngày {DAY}.",
                         f"Nghị định này quy định chi tiết và được thực hiện đến hết ngày {DAY}.",
                         f"Nghị định này quy định mức mẫu, hết hiệu lực kể từ ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])


class ExampleTests(unittest.TestCase):
    said = f"Nghị định này hết hiệu lực kể từ ngày {DAY}."

    def test_a_label_behind_a_letter_or_alone_on_its_line(self):
        for lines in ((f"a) Ví dụ: {self.said}",), ("1. Nội dung thử.", "a) Thí dụ 2:", self.said),
                      ("1. Nội dung thử.", "Ví dụ:", "", self.said)):
            with self.subTest(lines):
                self.assertEqual(_own(*lines), [])

    def test_a_numbered_or_lettered_line_after_an_example_is_read_again(self):
        for lines in (("1. Nội dung thử.", "Ví dụ 1:", f"2. {self.said}"),
                      ("1. Nội dung thử.", "Ví dụ 1:", "Câu mẫu trong ví dụ.", f"b) {self.said}"),
                      ("1. Nội dung thử.", "- Ví dụ: câu mẫu.", f"- {self.said}"),
                      ("1. Nội dung thử.", "Ví dụ: câu mẫu.", self.said)):
            with self.subTest(lines):
                self.assertEqual(_own(*lines), ["valid_to"])


if __name__ == "__main__":
    unittest.main()
