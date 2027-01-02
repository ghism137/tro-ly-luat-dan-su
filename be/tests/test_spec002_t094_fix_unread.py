"""The warning for a sentence with the signs of an end that nothing answers, and the wordings of a place after "riêng",
"trong đó" and of "Điểm này" (spec 002 FR-016 ý 12, data-model §4). All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_check import build_report
from intake.b4_expiry_unread import unread_items, unread_sentences
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_repeal import OWN, article, ready
from tests.test_spec002_t094_sentences import DAY, _at, _own, _second

_ENDS = f"hết hiệu lực kể từ ngày {DAY}"
_LATER = "được áp dụng đến hết năm 2101"
_OTHER = "Nghị định số 09/2098/NĐ-CP"
_MISSED = f"Khoản này và Điều 3 {_OTHER} {_ENDS}."  # a sentence the reading of subjects asks nothing about
_OWN_MISSED = "Đoạn mẫu của khoản này chấm dứt hiệu lực vào tháng 6 năm 2100."  # nor a check of relations


def _warned(*lines: str) -> list[str]:
    """Positions of the `expiry_unread` entries of the report; `lines` are the Khoản of Điều 5."""
    inputs = ready(article("1. Nội dung chung.", title="Phạm vi"), article(*lines, number=5))
    return sorted(i["key"].split("|")[1] for i in build_report(inputs)["items"]
                  if i["key"].startswith("expiry_unread|"))


def _unread(*lines: str, meta: dict | None = None, relations: tuple = ()) -> list[str]:
    """The same without any other entry of B4."""
    inputs = ready(article(*lines, number=5))
    return [i["key"].split("|")[1] for i in
            unread_items(inputs.text, inputs.structure["nodes"], meta or {}, [], relations, {OWN})]


def _quote(evidence: str) -> dict:
    return {"method": "agent", "evidence": evidence, "evidence_file": "a"}


def _relation(evidence: str, source: str = OWN, **changes) -> dict:
    return {"source_doc_id": source, "target_doc_id": "09_2098_ND-CP", "provenance": _quote(evidence), **changes}


class UnansweredSentenceTests(unittest.TestCase):
    def test_sentences_the_reading_of_subjects_misses_are_warned(self):
        for sentence in (_MISSED,
                         f"Khoản 2 Điều này và Điều 3 Luật số 05/2090/QH15 {_ENDS}.",
                         f"{_OTHER} và khoản này {_ENDS}.",
                         _OWN_MISSED,
                         f"Phần mẫu nêu tại Điều 3 không còn hiệu lực sau ngày {DAY}.",
                         "Mẫu này được thực hiện đến trước tháng 7 năm 2100."):
            with self.subTest(sentence):
                self.assertEqual(_warned("1. Nội dung thử.", f"2. {sentence}"), ["d5k2"])

    def test_a_sentence_an_entry_shows_is_not_repeated(self):
        for sentence in (f"Khoản này {_ENDS}.", f"Trừ khoản 1, Điều này {_ENDS}.",
                         f"Không kể Điều 1, Nghị định này {_ENDS}.",
                         f"Khoản 1 Điều này có hiệu lực đến hết ngày {DAY}, khoản 3 Điều này {_LATER}."):
            with self.subTest(sentence):
                self.assertEqual(_warned("1. Nội dung thử.", f"2. {sentence}"), [])

    def test_no_sign_no_warning(self):
        for sentence in ("Hợp đồng lao động này hết hiệu lực khi hết hạn.",
                         "Nghị định này có hiệu lực từ ngày 01/5/2099.",
                         f"Hợp đồng lao động {_ENDS}.",
                         "Khoản này được áp dụng đến khi có quy định mới trong 05 năm.",
                         f"Mẫu ghi “Khoản này và Điều 3 {_ENDS}”.",
                         f"Nội dung mẫu (ví dụ: Khoản này và Điều 3 {_OTHER} {_ENDS}).",
                         f"Ví dụ: Khoản này và Điều 3 {_OTHER} {_ENDS}."):
            with self.subTest(sentence):
                self.assertEqual(_unread(f"1. {sentence}"), [])

    def test_a_footnote_is_not_read(self):
        inputs = ready(article('1. Nội dung thử.[^1]', number=5), footnotes=(_MISSED,))
        self.assertEqual(unread_items(inputs.text, inputs.structure['nodes'], {}, [], (), {OWN}), [])

    def test_a_line_of_a_list_is_read_with_its_lead(self):
        lines = ("a) Có hiệu lực từ ngày 01/5/2099;", "b) Được áp dụng đến hết năm 2100.")
        self.assertEqual(_warned("1. Khoản này:", *lines), ["d5k1pb"])
        self.assertEqual(_warned("1. Nghị định này:", *lines), [])  # B4 asks for `valid_to` with that line
        self.assertEqual(_warned(f"1. Các khoản sau đây {_ENDS}:", "a) Khoản 3 Điều này;", "b) Khoản 4 Điều này."),
                         ["d5k1"])
        [(_, sentence, led)] = unread_sentences(article("1. Khoản này:", *lines, number=5))
        self.assertEqual(sentence, "Được áp dụng đến hết năm 2100.")
        self.assertIn("Khoản này:", led)

    def test_the_words_of_an_end_are_not_put_together_from_two_lines(self):
        spans = ("a) Tham gia từ ngày 01/3/2099 đến ngày 31/8/2099 thì tính nửa năm;",
                 "b) Tham gia từ ngày 01/9/2099 đến ngày 31/12/2099 thì tính một năm;",
                 "c) Tham gia từ tháng 01 năm 2100 đến tháng 6 năm 2100 thì không tính.")
        for lead in ("1. Thời gian tham gia theo khoản này được thực hiện như sau:",
                     "1. Mức đóng theo Điều này được áp dụng như sau:"):
            with self.subTest(lead):
                self.assertEqual(_unread(lead, *spans), [])

    def test_words_of_an_end_in_the_lead_take_the_day_of_the_line(self):
        self.assertEqual(_warned("1. Các khoản sau đây hết hiệu lực:", "a) Khoản 3 Điều này từ ngày 01/01/2100."),
                         ["d5k1pa"])

    def test_only_one_sentence_under_a_label_is_the_example(self):
        self.assertEqual(_warned("1. Ví dụ:", f"Ông A nộp hồ sơ. Nghị định này {_ENDS}."), ["d5k1"])
        self.assertEqual(_unread("1. Ví dụ:", f"Khoản này {_ENDS}. Ông A nộp hồ sơ."), [])

    def test_a_plain_text_is_scanned(self):
        sentence = f"Khoản này {_ENDS}."
        self.assertEqual(unread_sentences(f"Câu mở đầu.\n{sentence}"), [("van-ban", sentence, sentence)])


class AnsweredByARecordTests(unittest.TestCase):
    _lines = (f"1. {_MISSED}",)

    def test_a_relation_that_quotes_it(self):
        for evidence in (_MISSED, f"1. {_MISSED}", _MISSED.replace(" và ", "\n  và   "), f"Khoản này và Điều 3 {_OTHER}"
                         " hết hiệu lực", f"Câu trước. {_MISSED} Câu sau."):
            with self.subTest(evidence):
                self.assertEqual(_unread(*self._lines, relations=(_relation(evidence),)), [])
        nested = _relation("x", exceptions=[{"provenance": _quote(_MISSED)}])
        self.assertEqual(_unread(*self._lines, relations=(nested,)), [])

    def test_a_relation_that_does_not(self):
        for relation in (_relation("Một câu khác."), _relation(f"{_OTHER}"),
                         _relation(_MISSED, source="07_2099_ND-CP")):
            with self.subTest(relation):
                self.assertEqual(_unread(*self._lines, relations=(relation,)), ["d5k1"])

    def test_the_dates_of_the_record_that_quote_it(self):
        for meta in ({"provenance": {"valid_to": _quote(_MISSED)}},
                     {"effective_exceptions": [{"provenance": _quote(_MISSED)}]},
                     {"expiry_exceptions": [{"provenance": _quote(_MISSED)}]}):
            with self.subTest(meta):
                self.assertEqual(_unread(*self._lines, meta=meta), [])
        other = {"provenance": {"valid_from": _quote(_MISSED)}}
        self.assertEqual(_unread(*self._lines, meta=other), ["d5k1"])

    def test_another_sentence_of_the_same_clause_is_not_covered(self):
        second = f"Điều 7 {_LATER}."
        meta = {"provenance": {"valid_to": _quote(_MISSED)}}
        inputs = ready(article(f"1. {_MISSED} {second}", number=5))
        [entry] = unread_items(inputs.text, inputs.structure["nodes"], meta, [], (), {OWN})
        self.assertIn(f"“{second}”", entry["detail"])
        self.assertNotIn(_MISSED, entry["detail"])
        self.assertEqual((entry["code"], entry["severity"], entry["kind"]), ("checklist", "warn", "document"))


class ReviewTests(b5.DataCase):
    def _item(self) -> str:
        self.item(body="\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, "Điều 5. Mẫu",
                                  f"1. {_OWN_MISSED}"]))
        [entry] = [i for i in self.report()["items"] if i["key"].startswith("expiry_unread|")]
        return entry["key"]

    def test_b4_writes_the_same_bytes_again(self):
        self._item()
        path = self.folder("LD-01") / "report.json"
        first = path.read_bytes()
        self.b4()
        self.assertEqual(path.read_bytes(), first)

    def test_accept_and_drop_are_both_taken(self):
        for action in ("accept", "drop", None):
            with self.subTest(action=action):
                self.setUp()
                key = self._item()
                decisions = [ACCEPT_STATUS, *([{"key": key, "action": action}] if action else [])]
                self.assertTrue(self.approved("LD-01", decisions).changed)


class PlaceWordingTests(unittest.TestCase):
    def test_only_what_follows_rieng_or_trong_do_is_added(self):
        for words in ("riêng", "trong đó", "trong đó,"):
            with self.subTest(words):
                sentence = f"Nghị định này có hiệu lực từ ngày 01/5/2099, {words} khoản 1 Điều này {_LATER}."
                self.assertEqual(_second(sentence), _at("d5k1"))
        for sentence in (f"Hợp đồng ký từ ngày 01/5/2099, riêng hợp đồng theo khoản 1 Điều này {_ENDS}.",
                         f"Mức hỗ trợ được giữ, trong đó mức quy định tại khoản này {_LATER}.",
                         f"Nghị định này có hiệu lực từ ngày 01/5/2099, riêng hồ sơ theo khoản 1 Điều này {_LATER}."):
            with self.subTest(sentence):
                self.assertEqual(_second(sentence), [])

    def test_this_point(self):
        self.assertEqual(_warned("1. Nội dung.", f"a) Điểm này {_ENDS}."), ["d5k1pa"])  # alone it is only warned
        self.assertEqual(_own("1. Nội dung.", "a) Nội dung.", f"b) Điểm này khoản này {_ENDS}."), _at("d5k1pb"))
        # No điểm holds the sentence: only the Khoản is asked, never the whole Điều.
        self.assertEqual(_own(f"1. Điểm này và khoản này {_ENDS}."), _at("d5k1"))


if __name__ == "__main__":
    unittest.main()
