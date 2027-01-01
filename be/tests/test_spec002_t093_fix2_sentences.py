"""Nearby and reverse variants of the sentence faults of the second check (spec 002 FR-016 ý 11, 12).
All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import EXCEPTION
from tests.test_spec002_t092a_expiry import DAY, _items, _own

_UNTIL = f"đến hết ngày {DAY}"
_GONE = f"hết hiệu lực kể từ ngày {DAY}"


class _Case(unittest.TestCase):
    def _each(self, sentences: tuple[str, ...], expected: list[str]) -> None:
        for sentence in sentences:
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), expected)


class AppliedUntilTests(_Case):
    def test_the_text_is_the_subject(self):
        self._each((f"Nghị định này quy định một số chính sách mẫu, và cũng chỉ được áp dụng {_UNTIL}.",
                    f"Nghị định này quy định một số chính sách mẫu, nhưng chỉ có hiệu lực {_UNTIL}.",
                    f"Nghị định này quy định về hợp đồng mẫu, chỉ được áp dụng {_UNTIL}.",
                    f"Nghị định này chỉ được thí điểm áp dụng {_UNTIL}.",
                    f"Nghị định này vẫn được tiếp tục thực hiện cho {_UNTIL}.",
                    f"Nghị định này có hiệu lực trong thời hạn 05 (năm) năm, kể từ ngày 01/5/2099 {_UNTIL}.",
                    f"Nghị định này có hiệu lực từ ngày 01/5/2099; chỉ được áp dụng {_UNTIL}.",
                    f"Nghị định này có hiệu lực từ ngày 01/5/2099; và có hiệu lực {_UNTIL}."), ["valid_to"])

    def test_something_else_is_the_subject(self):
        self._each((f"Nghị định này quy định mức mẫu chỉ được áp dụng {_UNTIL}.",
                    f"Hợp đồng theo Nghị định này được tiếp tục thực hiện {_UNTIL}.",
                    f"Các dự án được duyệt trước ngày Nghị định này có hiệu lực được tiếp tục thực hiện {_UNTIL}.",
                    f"Mức đóng quy định tại Nghị định này được tiếp tục áp dụng {_UNTIL}."), [])

    def test_an_item_under_what_the_text_regulates_says_nothing_of_the_text(self):
        lines = ("1. Nghị định này quy định:", "a) Mức mẫu;", f"b) Mức mẫu được áp dụng {_UNTIL}.")
        self.assertEqual(_own(*lines), [])

    def test_the_exception_of_such_a_sentence_is_asked_for(self):
        for lines in ((f"1. Nghị định này được áp dụng {_UNTIL}, trừ Điều 1.",),
                      (f"1. Nghị định này được thực hiện {_UNTIL}, trừ trường hợp mẫu.",),
                      ("1. Nghị định này:", "a) Có hiệu lực từ ngày 01/5/2099;",
                       f"b) Được áp dụng {_UNTIL}, trừ Điều 1.")):
            with self.subTest(lines=lines):
                self.assertIn(EXCEPTION, [i["code"] for i in _items(*lines)])
        other = f"1. Hợp đồng được thực hiện {_UNTIL}, trừ trường hợp các bên thỏa thuận khác."
        self.assertEqual(_items(other), [])


class PlacesBeforeTheTextTests(_Case):
    def test_places_left_out_or_referred_to_leave_the_whole_text(self):
        self._each((f"Theo quy định tại khoản 2, Điều 3, Nghị định này {_GONE}.",
                    f"Sau thời hạn quy định tại Điều 1 Nghị định này, Nghị định này {_GONE}."), ["valid_to"])

    def test_a_leading_exception_is_asked_for_like_a_trailing_one(self):
        for sentence in (f"Trừ khoản 2, Điều 3, Nghị định này {_GONE}.",
                         f"Trừ Điều 1 và Điều 2, Nghị định này {_GONE}.",
                         f"Kể từ ngày 01/5/2099, trừ Điều 1, Nghị định này {_GONE}.",
                         f"Trừ Điều 1 Nghị định này, các quy định còn lại {_GONE}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])
                self.assertIn(EXCEPTION, [i["code"] for i in _items(f"1. {sentence}")])

    def test_places_that_end_are_still_asked_for_one_by_one(self):
        self._each((f"Điều 1, Điều 2 Nghị định này {_GONE}.", f"Điều 1, Điều 2, Nghị định này {_GONE}."),
                   ["effective_exceptions|d1", "effective_exceptions|d2"])
        self._each((f"Trừ Điều 1 Nghị định này, Điều 2 Nghị định này {_GONE}.",), ["effective_exceptions|d2"])
        self._each((f"Khoản 2, Điều 3, Nghị định này {_GONE}.",), ["effective_exceptions|d3k2"])
        self._each((f"Quy định tại Điều 1, Nghị định này {_GONE}.",
                    f"Sau ngày 01/5/2099, Điều 1, Nghị định này {_GONE}.",
                    f"Quy định tại Điều 1 Nghị định này được áp dụng {_UNTIL}.",
                    f"Điều 1 Nghị định này chỉ được áp dụng {_UNTIL}.",
                    f"Điều 1 Nghị định này quy định chi tiết và được áp dụng {_UNTIL}.",
                    f"Điều 1 Nghị định này quy định mức mẫu, {_GONE}.",
                    f"Mẫu ban hành kèm theo Điều 1 Nghị định này được áp dụng {_UNTIL}."),
                   ["effective_exceptions|d1"])


class ExampleTests(_Case):
    def test_only_the_example_itself_is_left_out(self):
        self._each((f"Nội dung chung. Ví dụ 2: Nghị định này {_GONE}.",), [])
        self._each((f"Nội dung chung. Ví dụ: một trường hợp mẫu. Nghị định này {_GONE}.",), ["valid_to"])

    def test_a_sentence_on_the_line_after_an_example_in_mid_line(self):
        lines = ("1. Nội dung thử. Ví dụ: câu mẫu.", f"Nghị định này {_GONE}.")
        self.assertEqual(_own(*lines), ["valid_to"])


if __name__ == "__main__":
    unittest.main()
