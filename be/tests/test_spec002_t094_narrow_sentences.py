"""Narrow check of the fix of T094 in the reading of sentences: the `expiry_unread` warning, "riêng", "Điểm này" and the
exception to the end of one place (spec 002 FR-016 ý 11, 12, data-model §4). `expectedFailure` marks what the code does
not do yet. Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_check import build_report
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, NEW, NEW_DOC, NUM
from tests.fixtures_repeal import article, ready
from tests.test_spec002_t094_sentences import DAY, _at, _own, _second

_ENDS = f"hết hiệu lực kể từ ngày {DAY}"


def _shown(*lines: str) -> str:
    """The words of every entry of the report; `lines` are the Khoản of Điều 5."""
    inputs = ready(article("1. Nội dung chung.", title="Phạm vi"), article(*lines, number=5))
    return " ".join(i["detail"] for i in build_report(inputs)["items"])


class ListTests(unittest.TestCase):
    _lines = ("a) Khoản 2 Điều 6 Nghị định này;", "b) Khoản 3 Điều này.")

    def test_a_lead_with_no_place_leaves_each_line_to_be_warned(self):
        self.assertIn("Khoản 3 Điều này.", _shown(f"1. Các nội dung sau đây {_ENDS}:", *self._lines))

    # FR-016 ý 12: dòng dẫn đủ dấu hiệu đã nằm trong mục của dòng a thì dòng b không có mục nào, cũng không có cảnh báo.
    @unittest.expectedFailure
    def test_a_lead_shown_with_one_line_does_not_answer_the_other(self):
        self.assertIn("Khoản 3 Điều này.", _shown(f"1. Các khoản sau đây {_ENDS}:", *self._lines))


class ApprovedAgainTests(b5.DataCase):
    _sentence = f"Điều 1 của Nghị định số {NUM} không còn hiệu lực từ ngày 15 tháng 5 năm 2099."

    def _newer(self, lines: tuple, **changes) -> list[str]:
        self.item("LD-02", NEW, extra=(self._sentence,), lines=lines, effect=b5.LATER, day="2099-05-15", **changes)
        return [i["key"] for i in self.report("LD-02")["items"] if i["key"].startswith("expiry_unread|")]

    # FR-016 ý 12: duyệt lại mà B3 không còn đề xuất quan hệ: dòng cũ của chính văn bản này sẽ bị bỏ, không được tính là
    # đã trả lời câu; nay B4 im lặng, duyệt xong thì mất quan hệ.
    @unittest.expectedFailure
    def test_its_own_old_relation_does_not_answer_the_sentence(self):
        self.item()
        self.approved()
        line = b5.relation("repeals", NEW, self._sentence, NEW, "d1", effective="2099-05-15", source_locator="d2")
        self.assertEqual(self._newer((line,)), [])
        self.approved("LD-02")
        warned = self._newer((), content=b"v2", row={"download_status": "da_duyet"})
        self.approved("LD-02", [ACCEPT_STATUS, {"key": NEW_DOC, "action": "accept"}])
        self.assertEqual(self.lines("relations.jsonl"), [])  # the relation is gone with this approval
        self.assertEqual(warned, ["expiry_unread|d2"])


class PlaceTests(unittest.TestCase):
    def test_several_clauses_after_rieng(self):
        for places, keys in (("khoản 1 và khoản 3", ("d5k1", "d5k3")),
                             ("các khoản 1, 3 và 4", ("d5k1", "d5k3", "d5k4"))):
            with self.subTest(places):
                sentence = (f"Nghị định này có hiệu lực từ ngày 01/5/2099, riêng {places} Điều này được áp dụng đến "
                            "hết năm 2101.")
                self.assertEqual(_second(sentence), _at(*keys))

    # FR-016 ý 12: "Điểm này" là điểm chứa câu (d5k1pb); nay bị gán vào khoản của vị trí đứng sau (d5k3pb).
    @unittest.expectedFailure
    def test_this_point_before_a_point_of_another_clause(self):
        self.assertEqual(_own("1. Nội dung.", "a) Nội dung.", f"b) Điểm này và điểm a khoản 3 Điều này {_ENDS}."),
                         _at("d5k1pb", "d5k3pa"))


class RecordedExceptionTests(b5.DataCase):
    # FR-016 ý 11, data-model §4: ngoại lệ đã có trong `expiry_exceptions` thì mục hết; nay chỉ đúng khi câu nói cả văn
    # bản, câu nói một vị trí vẫn bị chặn.
    @unittest.expectedFailure
    def test_an_exception_b3_recorded_for_one_place_settles_the_entry(self):
        sentence = "Khoản này không còn hiệu lực từ ngày 31/12/2100, trừ trường hợp mẫu."
        proof = b5.quote(sentence, NUM)
        ends = {"locators": ["d5k2"], "valid_from": "2099-05-01", "valid_to": "2100-12-30", "provenance": proof}
        kept = {"locators": None, "condition": "trường hợp mẫu", "until": None, "provenance": proof}
        self.item(body="\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, "Điều 5. Mẫu",
                                  "1. Nội dung khác.", f"2. {sentence}"]),
                  proposed={"effective_exceptions": {"value": [ends]}, "expiry_exceptions": {"value": [kept]}})
        self.assertNotIn("expiry_with_exception", {i["code"] for i in self.report()["items"]})


if __name__ == "__main__":
    unittest.main()
