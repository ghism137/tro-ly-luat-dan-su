"""T092 part A, point 3: sentences that say the text is applied until a day (spec 002 FR-016 ý 12).

All sentences and numbers are made up.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import OWN as OWN_CODE
from intake.b4_expiry import expiry_items, has_self_expiry
from intake.b4_expiry_dates import end_date_matches
from tests.fixtures_repeal import OWN as OWN_DOC
from tests.fixtures_repeal import article, ready

DAY = "31/12/2100"
META = {"doc_id": OWN_DOC}


def _items(*lines: str, meta: dict | None = None) -> list[dict]:
    inputs = ready(article(*lines))
    return expiry_items(inputs.text, inputs.structure["nodes"], meta or META)


def _own(*lines: str, meta: dict | None = None) -> list[str]:
    return [i["key"] for i in _items(*lines, meta=meta) if i["code"] == OWN_CODE]


class Point3AppliedUntilTests(unittest.TestCase):
    def test_p3_text_applied_or_carried_out_until_a_day_is_blocked_without_valid_to(self):
        for sentence in (f"Nghị định này được áp dụng đến hết ngày {DAY}.",
                         f"Nghị định này được thực hiện đến hết ngày {DAY}.",
                         f"Nghị định này áp dụng đến hết ngày {DAY}.",
                         f"Nghị định này thực hiện đến hết ngày {DAY}.",
                         f"Văn bản này được áp dụng đến hết ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])
                self.assertEqual(_own(f"1. {sentence}", meta={**META, "valid_to": "2100-12-31"}), [])

    def test_p3_the_day_of_the_sentence_is_the_last_day_in_force(self):
        for sentence in (f"Nghị định này được áp dụng đến hết ngày {DAY}.",
                         f"Nghị định này được thực hiện đến hết ngày {DAY}.",
                         f"Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết ngày {DAY}.",
                         f"Nghị định này có hiệu lực từ ngày 01/5/2099 đến ngày {DAY}.",
                         f"Nghị định này có hiệu lực đến ngày {DAY}."):
            with self.subTest(sentence):
                self.assertTrue(end_date_matches("2100-12-31", sentence))
                self.assertFalse(end_date_matches("2100-12-30", sentence))

    def test_p3_has_effect_until_a_day_without_the_word_hết_is_blocked(self):
        for sentence in (f"Nghị định này có hiệu lực từ ngày 01/5/2099 đến ngày {DAY}.",
                         f"Nghị định này có hiệu lực đến ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])
                self.assertEqual(_own(f"1. {sentence}", meta={**META, "valid_to": "2100-12-31"}), [])

    def test_p3_another_subject_is_not_the_text_itself(self):
        for sentence in (f"Mức hỗ trợ này được áp dụng đến hết ngày {DAY}.",
                         f"Hợp đồng lao động được thực hiện đến hết ngày {DAY}.",
                         f"Hợp đồng lao động theo Nghị định này được thực hiện đến hết ngày {DAY}.",
                         f"Giấy phép được áp dụng đến hết ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), [])

    def test_p3_a_sentence_in_an_example_is_not_read_but_the_next_paragraph_is(self):
        said = f"Nghị định này được áp dụng đến hết ngày {DAY}."
        for lead in ("Ví dụ:", "Ví dụ 1:", "Thí dụ:"):
            with self.subTest(lead):
                self.assertEqual(_own("1. Quy định chung", f"{lead} {said}"), [])
                self.assertEqual(_own("1. Quy định chung", f"{lead} {said}", said), ["valid_to"])
        hết = f"Ví dụ: Nghị định này hết hiệu lực kể từ ngày {DAY}."
        self.assertEqual(_own("1. Quy định chung", hết), [])

    def test_p3_has_self_expiry_follows_the_same_reading(self):
        said = f"Nghị định này được áp dụng đến hết ngày {DAY}."
        for lines, expected in (((f"1. {said}",), True), (("1. Quy định chung", f"Ví dụ: {said}"), False)):
            inputs = ready(article(*lines))
            self.assertEqual(has_self_expiry(inputs.text, inputs.structure["nodes"], META), expected)

    def test_p3_a_numbered_or_lettered_line_after_an_example_is_still_read(self):
        said = f"Nghị định này hết hiệu lực từ ngày {DAY}."
        example = "Ví dụ: cách tính như sau:"
        for lines in (("1. Nội dung thử.", example, f"2. {said}"),
                      ("1. Nội dung thử.", example, "- Bước một.", f"2. {said}"),
                      ("1. Nội dung thử:", "a) Nội dung a.", example, f"b) {said}")):
            with self.subTest(lines):
                self.assertEqual(_own(*lines), ["valid_to"])
                inputs = ready(article(*lines))
                self.assertTrue(has_self_expiry(inputs.text, inputs.structure["nodes"], META))

    def test_p3_the_bullets_of_a_real_example_are_not_read(self):
        said = f"Nghị định này hết hiệu lực từ ngày {DAY}."
        for lines in (("1. Nội dung thử.", "Ví dụ: các câu sau:", f"- {said}", f"+ {said}"),
                      ("1. Nội dung thử.", f"Ví dụ 2: {said}", "2. Nội dung khác.")):
            with self.subTest(lines):
                self.assertEqual(_own(*lines), [])


if __name__ == "__main__":
    unittest.main()
