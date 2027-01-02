"""T094 points 1 to 3: "Khoản này", "Điều này", five more wordings of an end with the day B4 takes from each, and an
example that is one sentence (spec 002 FR-016 ý 12, research R7). All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import EXCEPTION, OWN as OWN_CODE, expiry_items, has_self_expiry
from tests import fixtures_b5 as b5
from tests.fixtures_repeal import OWN as OWN_DOC
from tests.fixtures_repeal import article, ready

DAY, ISO, DAY_BEFORE = "31/12/2100", "2100-12-31", "2100-12-30"
META = {"doc_id": OWN_DOC}


def _items(*lines: str, meta: dict | None = None) -> list[dict]:
    """`lines` are the Khoản of Điều 5."""
    inputs = ready(article("1. Nội dung chung.", title="Phạm vi"), article(*lines, number=5))
    return expiry_items(inputs.text, inputs.structure["nodes"], meta or META)


def _own(*lines: str, meta: dict | None = None) -> list[str]:
    return sorted(i["key"] for i in _items(*lines, meta=meta) if i["code"] == OWN_CODE)


def _second(sentence: str) -> list[str]:
    """`sentence` is Khoản 2 of Điều 5."""
    return _own("1. Nội dung thử.", f"2. {sentence}")


def _at(*places: str) -> list[str]:
    return [f"effective_exceptions|{place}" for place in places]


class PositionTests(unittest.TestCase):
    def test_this_khoan_and_this_dieu_are_places_of_the_text(self):
        for sentence, places in (
                (f"Khoản 1 Điều này có hiệu lực đến hết ngày {DAY}.", ("d5k1",)),
                (f"Khoản này được áp dụng đến ngày {DAY}.", ("d5k2",)),
                (f"Khoản này hết hiệu lực kể từ ngày {DAY}.", ("d5k2",)),
                (f"Điều này hết hiệu lực kể từ ngày {DAY}.", ("d5",)),
                (f"Điểm a khoản 1 Điều này không còn hiệu lực từ ngày {DAY}.", ("d5k1pa",)),
                (f"Điểm b khoản này có giá trị đến hết ngày {DAY}.", ("d5k2pb",)),
                ("Khoản 1 và khoản 2 Điều này được áp dụng đến hết năm 2100.", ("d5k1", "d5k2")),
                (f"Quy định tại khoản này chấm dứt hiệu lực kể từ ngày {DAY}.", ("d5k2",)),
                (f"Các quy định tại khoản 1 Điều này được thực hiện đến hết ngày {DAY}.", ("d5k1",)),
                ("Kể từ ngày 01/5/2099, khoản 1 Điều này hết hiệu lực.", ("d5k1",)),
                (f"Khoản này có hiệu lực từ ngày 01/5/2099 đến hết ngày {DAY}.", ("d5k2",)),
                (f"Khoản này có hiệu lực từ ngày 01/5/2099; hết hiệu lực kể từ ngày {DAY}.", ("d5k2",)),
                (f"Khoản 1 Điều này của Nghị định này hết hiệu lực kể từ ngày {DAY}.", ("d5k1",)),
                (f"Nội dung quy định tại điểm a và điểm b khoản này được thực hiện đến hết ngày {DAY}.",
                 ("d5k2pa", "d5k2pb")),
                (f"Đối với hợp đồng đã giao kết, khoản này được áp dụng đến ngày {DAY}.", ("d5k2",))):
            with self.subTest(sentence):
                self.assertEqual(_second(sentence), _at(*places))

    def test_the_entry_of_the_place_settles_it_and_another_place_does_not(self):
        sentence = f"2. Khoản 1 Điều này có hiệu lực đến hết ngày {DAY}."
        entry = {"locators": ["d5k1"], "valid_to": ISO}
        meta = {**META, "effective_exceptions": [entry]}
        self.assertEqual(_own("1. Nội dung thử.", sentence, meta=meta), [])
        other = {**META, "effective_exceptions": [{**entry, "locators": ["d5k2"]}]}
        self.assertEqual(_own("1. Nội dung thử.", sentence, meta=other), _at("d5k1"))
        whole = {**META, "valid_to": ISO}  # the day of the text says nothing of one place
        self.assertEqual(_own("1. Nội dung thử.", sentence, meta=whole), _at("d5k1"))

    def test_something_made_under_the_place_is_not_the_place(self):
        for sentence in (f"Hợp đồng quy định tại khoản này hết hiệu lực kể từ ngày {DAY}.",
                         f"Giấy phép cấp theo Điều này có giá trị đến hết ngày {DAY}.",
                         f"Hồ sơ nộp theo khoản này được áp dụng đến ngày {DAY}.",
                         f"Hồ sơ theo khoản 1 Điều này không còn hiệu lực từ ngày {DAY}.",
                         f"Mức hỗ trợ quy định tại khoản này được áp dụng đến ngày {DAY}.",
                         f"Mức hỗ trợ, quy định tại khoản này, được áp dụng đến ngày {DAY}.",
                         f"Khoản này quy định mức hỗ trợ được áp dụng đến ngày {DAY}.",
                         f"Khoản này quy định hồ sơ không còn hiệu lực từ ngày {DAY}.",
                         f"Khoản này quy định thẻ có giá trị đến hết ngày {DAY}.",
                         f"Trường hợp quy định tại khoản này, hợp đồng lao động hết hiệu lực từ ngày {DAY}.",
                         f"Sau thời hạn quy định tại khoản này, giấy phép chấm dứt hiệu lực từ ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_second(sentence), [])

    def test_a_place_of_another_text_or_in_an_example_or_a_quote_is_not_read(self):
        for sentence in (f"Khoản 1 Điều này của Luật số 05/2090/QH15 hết hiệu lực kể từ ngày {DAY}.",
                         f"Ví dụ: Khoản này hết hiệu lực kể từ ngày {DAY}.",
                         f"Bổ sung câu “Khoản này hết hiệu lực kể từ ngày {DAY}” vào cuối."):
            with self.subTest(sentence):
                self.assertEqual(_second(sentence), [])

    def test_an_exception_of_such_a_place_is_asked_for(self):
        for sentence in (f"Khoản 1 Điều này được áp dụng đến ngày {DAY}, trừ trường hợp mẫu.",
                         f"Khoản này không còn hiệu lực từ ngày {DAY}, trừ điểm a."):
            with self.subTest(sentence):
                self.assertIn(EXCEPTION, [i["code"] for i in _items("1. Nội dung thử.", f"2. {sentence}")])

    def test_a_place_is_not_the_whole_text(self):
        inputs = ready(article(f"1. Khoản này được áp dụng đến ngày {DAY}."))
        self.assertFalse(has_self_expiry(inputs.text, inputs.structure["nodes"], META))


class NewWordingTests(unittest.TestCase):
    def test_the_text_itself_with_each_wording(self):
        for sentence in ("Nghị định này được áp dụng đến hết năm 2100.",
                         "Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết năm 2100.",
                         "Nghị định này có giá trị đến hết năm 2100.",
                         f"Nghị định này chấm dứt hiệu lực từ ngày {DAY}.",
                         f"Nghị định này chấm dứt hiệu lực kể từ ngày {DAY}.",
                         f"Nghị định này không còn hiệu lực từ ngày {DAY}.",
                         f"Nghị định số 05/2099/NĐ-CP không còn hiệu lực kể từ ngày {DAY}.",
                         f"Nghị định này có giá trị đến hết ngày {DAY}.",
                         f"Nghị định này được áp dụng đến ngày {DAY}.",
                         f"Nghị định này được tiếp tục áp dụng đến ngày {DAY}.",
                         f"Nghị định này có hiệu lực từ ngày 01/5/2099; chấm dứt hiệu lực từ ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])
                self.assertEqual(_own(f"1. {sentence}", meta={**META, "valid_to": ISO}), [])

    def test_another_subject_or_another_meaning_is_not_asked_for(self):
        for sentence in (f"Hợp đồng lao động chấm dứt hiệu lực từ ngày {DAY}.",
                         f"Giấy phép không còn hiệu lực kể từ ngày {DAY}.",
                         f"Hồ sơ theo Nghị định này có giá trị đến hết ngày {DAY}.",
                         f"Mức hỗ trợ này được áp dụng đến ngày {DAY}.",
                         f"Nghị định này quy định mức hỗ trợ được áp dụng đến ngày {DAY}.",
                         f"Nghị định này quy định thẻ có giá trị đến hết ngày {DAY}.",
                         f"Nghị định này quy định mức mẫu không còn hiệu lực từ ngày {DAY}.",
                         f"Nghị định này quy định giấy chứng nhận chấm dứt hiệu lực từ ngày {DAY}.",
                         f"Nghị định này chấm dứt hiệu lực của Thông tư số 01/2090/TT-BXX kể từ ngày {DAY}.",
                         f"Nghị định này được thực hiện đến ngày {DAY}.",
                         f"Nghị định này áp dụng đến ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), [])

    def test_the_exception_of_a_new_wording_is_asked_for(self):
        sentence = f"Nghị định này không còn hiệu lực từ ngày {DAY}, trừ Điều 1."
        self.assertIn(EXCEPTION, [i["code"] for i in _items(f"1. {sentence}")])


class ExampleTests(unittest.TestCase):
    SAID = f"Nghị định này hết hiệu lực kể từ ngày {DAY}."

    def test_the_sentence_after_an_example_on_its_line_is_read(self):
        for line in (f"Ví dụ: Ông A nộp hồ sơ. {self.SAID}", f"Ví dụ 2: {self.SAID} {self.SAID}",
                     f"2. Thí dụ: Ông A nộp hồ sơ. {self.SAID}"):
            with self.subTest(line):
                self.assertEqual(_own("1. Quy định chung.", line), ["valid_to"])
                inputs = ready(article("1. Quy định chung.", line))
                self.assertTrue(has_self_expiry(inputs.text, inputs.structure["nodes"], META))

    def test_one_sentence_a_label_alone_and_a_colon_with_bullets_stay(self):
        for lines in ((f"Ví dụ: {self.SAID}",), ("Ví dụ:", self.SAID), ("Ví dụ: các câu sau:", f"- {self.SAID}"),
                      (f"Ví dụ: Ông A hỏi. Ví dụ: {self.SAID}",)):
            with self.subTest(lines):
                self.assertEqual(_own("1. Quy định chung.", *lines), [])


class DayTests(b5.DataCase):
    """B4 takes the day of each wording for `valid_to`, and refuses another day."""

    def _codes(self, sentence: str, value: str) -> set[tuple[str, str]]:
        self.setUp()
        self.item(extra=(sentence,), proposed={"valid_to": {"value": value, "provenance": b5.quote(sentence, b5.NUM)}})
        return {(i["key"], i["code"]) for i in self.report()["items"] if i["severity"] == "block"
                and i["key"] == "valid_to"}

    def test_the_day_of_each_wording(self):
        for sentence, right, wrong in (
                ("Nghị định này được áp dụng đến hết năm 2100.", ISO, DAY_BEFORE),
                ("Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết năm 2100.", ISO, "2099-12-31"),
                (f"Nghị định này chấm dứt hiệu lực từ ngày {DAY}.", DAY_BEFORE, ISO),
                (f"Nghị định này chấm dứt hiệu lực kể từ ngày {DAY}.", DAY_BEFORE, ISO),
                (f"Nghị định này không còn hiệu lực từ ngày {DAY}.", DAY_BEFORE, ISO),
                (f"Nghị định này có giá trị đến hết ngày {DAY}.", ISO, DAY_BEFORE),
                (f"Nghị định này được áp dụng đến ngày {DAY}.", ISO, DAY_BEFORE)):
            with self.subTest(sentence):
                self.assertEqual(self._codes(sentence, right), set())
                self.assertEqual(self._codes(sentence, wrong),  # the refused day leaves `valid_to` empty
                                 {("valid_to", "value_mismatch"), ("valid_to", "own_expiry_missing")})

    def _entry(self, sentence: str, **changes) -> tuple[list, list]:
        """`(entries B4 keeps, blocking keys)` for an `effective_exceptions` item of Điều 5 Khoản 1."""
        self.setUp()
        body = "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, "Điều 5. Mẫu",
                          f"1. {sentence}", "2. Nội dung khác."])
        entry = {"locators": ["d5k1"], "valid_from": "2099-05-01", "valid_to": ISO,
                 "provenance": b5.quote(sentence, b5.NUM), **changes}
        self.item(body=body, proposed={"effective_exceptions": {"value": [entry]}})
        report = self.report()
        return (report["merged_meta"].get("effective_exceptions", []),
                sorted(i["key"] for i in report["items"] if i["severity"] == "block" and "effective" in i["key"]))

    def test_this_khoan_until_the_end_of_a_year(self):
        sentence = "Khoản 1 Điều này được áp dụng đến hết năm 2100."
        kept, blocked = self._entry(sentence)
        self.assertEqual(([e["valid_to"] for e in kept], blocked), ([ISO], []))
        kept, blocked = self._entry(sentence, valid_to=DAY_BEFORE)
        self.assertEqual((kept, blocked), ([], ["effective_exceptions[0]", "effective_exceptions|d5k1"]))

    def test_an_entry_of_a_place_that_ends_from_a_day(self):
        sentence = f"Khoản 1 Điều này chấm dứt hiệu lực từ ngày {DAY}."
        kept, blocked = self._entry(sentence, valid_to=DAY_BEFORE)
        self.assertEqual(([e["valid_to"] for e in kept], blocked), ([DAY_BEFORE], []))
        self.assertEqual(self._entry(sentence)[0], [])


if __name__ == "__main__":
    unittest.main()
