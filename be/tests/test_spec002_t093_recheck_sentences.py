"""Second independent check of T092 and T093: sentences by which a text ends itself (spec 002 FR-016 ý 11, 12).
`expectedFailure` marks what the code does not do yet. All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import EXCEPTION
from tests.test_spec002_t092a_expiry import DAY, _items, _own

_UNTIL = f"đến hết ngày {DAY}"


class _Case(unittest.TestCase):
    def _each(self, sentences: tuple[str, ...], expected: list[str]) -> None:
        for sentence in sentences:
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), expected)


class MissedTests(_Case):
    def test_a_text_with_several_subjects(self):
        self._each((f"Nghị định này và Nghị định số 09/2098/NĐ-CP hết hiệu lực kể từ ngày {DAY}.",
                    f"Nghị định này cùng các văn bản hướng dẫn thi hành hết hiệu lực kể từ ngày {DAY}.",
                    f"Từ ngày {DAY}, Nghị định này và các văn bản hướng dẫn hết hiệu lực."), ["valid_to"])

    # FR-016 ý 12: "Nghị định này được áp dụng đến hết ngày X"; chữ "chỉ" đứng trước động từ làm câu bị bỏ sót.
    @unittest.expectedFailure
    def test_only_applied_until_after_what_the_text_regulates(self):
        self._each((f"Nghị định này quy định một số chính sách mẫu, chỉ được áp dụng {_UNTIL}.",), ["valid_to"])

    # FR-016 ý 12: như trên, sau "và"; "hướng dẫn" cũng vậy.
    @unittest.expectedFailure
    def test_only_applied_until_after_and(self):
        self._each((f"Nghị định này hướng dẫn Luật mẫu và chỉ được thực hiện {_UNTIL}.",), ["valid_to"])

    # FR-016 ý 12: vế sau dấu ";" không có chủ ngữ thì vẫn nói về văn bản, như đã làm với "hết hiệu lực".
    @unittest.expectedFailure
    def test_applied_until_after_a_semicolon(self):
        self._each((f"Nghị định này có hiệu lực từ ngày 01/5/2099; được áp dụng {_UNTIL}.",), ["valid_to"])

    @unittest.expectedFailure
    def test_applied_until_as_an_item_under_the_text(self):  # FR-016 ý 12
        lines = ("1. Nghị định này:", "a) Có hiệu lực từ ngày 01/5/2099;", f"b) Được áp dụng {_UNTIL}.")
        self.assertEqual(_own(*lines), ["valid_to"])

    # FR-016 ý 12: có hiệu lực (được áp dụng) từ ngày … đến hết ngày …, có thêm thời hạn hoặc trạng từ ở giữa.
    @unittest.expectedFailure
    def test_a_length_of_time_before_the_two_days(self):
        self._each((f"Nghị định này có hiệu lực thi hành 05 năm, kể từ ngày 01/5/2099 {_UNTIL}.",), ["valid_to"])

    @unittest.expectedFailure
    def test_applied_as_a_trial_or_further(self):  # FR-016 ý 12
        self._each((f"Nghị định này được áp dụng thí điểm từ ngày 01/5/2099 {_UNTIL}.",
                    f"Nghị định này được tiếp tục áp dụng {_UNTIL}."), ["valid_to"])


class ExceptionFirstTests(_Case):
    def test_exception_between_the_text_and_the_verb(self):
        self._each((f"Nghị định này, trừ Điều 1, hết hiệu lực kể từ ngày {DAY}.",
                    f"Nghị định này hết hiệu lực kể từ ngày {DAY}, trừ Điều 1."), ["valid_to"])

    # FR-016 ý 11, 12: cả văn bản hết, Điều 1 là ngoại lệ; code lại đòi ngày hết của Điều 1, không đòi của văn bản.
    @unittest.expectedFailure
    def test_exception_before_the_text(self):
        self._each((f"Trừ Điều 1, Nghị định này hết hiệu lực kể từ ngày {DAY}.",), ["valid_to"])

    # FR-016 ý 12: như trên với mọi vị trí chỉ được dẫn tới ở đầu câu.
    @unittest.expectedFailure
    def test_a_place_only_referred_to_before_the_text(self):
        self._each((f"Sau thời hạn quy định tại Điều 1, Nghị định này hết hiệu lực kể từ ngày {DAY}.",), ["valid_to"])

    # FR-016 ý 11: "được áp dụng (có hiệu lực) đến hết ngày X" cũng là câu làm hết hiệu lực, nên phần "trừ" phải ghi.
    @unittest.expectedFailure
    def test_exception_of_a_text_applied_until_a_day(self):
        said = f"1. Nghị định này có hiệu lực từ ngày 01/5/2099 {_UNTIL}, trừ Điều 1."
        self.assertIn(EXCEPTION, [i["code"] for i in _items(said)])


class AskedForNothingTests(_Case):
    # FR-016 ý 12: chỉ xét khi chủ ngữ là chính văn bản; cả văn bản đã xử lý ("Nghị định này quy định mức …").
    @unittest.expectedFailure
    def test_a_thing_regulated_by_one_article(self):
        self._each((f"Điều 1 Nghị định này quy định mức hỗ trợ được áp dụng {_UNTIL}.",
                    f"Hồ sơ theo Điều 1 Nghị định này được thực hiện {_UNTIL}."), [])

    @unittest.expectedFailure
    def test_an_example_after_another_sentence(self):  # FR-016 ý 12: câu nằm trong ví dụ thì không xét
        self._each((f"Nội dung chung. Ví dụ: Nghị định này hết hiệu lực kể từ ngày {DAY}.",), [])


if __name__ == "__main__":
    unittest.main()
