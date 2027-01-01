"""Independent checks of T092 in B4 and B5 (spec 002 FR-016 items 2 and 12, FR-041 items 2, 3, 7).

All sentences and numbers are made up. `expectedFailure` marks what the code does not do yet.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_guidance import GUIDES_UNLISTED
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import MoveCase
from tests.test_spec002_t085_check import (
    BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _continues, _guide_rel, _override, two_changes,
)
from tests.test_spec002_t092a_expiry import DAY, _own
from tests.test_spec002_t092a_resolves import _ends

_MOVED = "2099-07-01"


class OwnExpiryTests(unittest.TestCase):
    # FR-016 ý 12: "Nghị định này được áp dụng (hoặc được thực hiện) đến hết ngày X" chặn khi thiếu ngày; câu có thêm
    # ngày bắt đầu, hoặc "cho đến hết ngày", vẫn là câu đó.
    @unittest.expectedFailure
    def test_applied_from_one_day_until_another_is_blocked(self):
        for sentence in (f"Nghị định này được áp dụng từ ngày 01/5/2099 đến hết ngày {DAY}.",
                         f"Nghị định này được thực hiện từ ngày 01/5/2099 đến hết ngày {DAY}.",
                         f"Nghị định này được áp dụng cho đến hết ngày {DAY}."):
            with self.subTest(sentence):
                self.assertEqual(_own(f"1. {sentence}"), ["valid_to"])

    # FR-016 ý 12 (spec 001 FR-031): cùng chỗ sót đó với một vị trí của chính văn bản.
    @unittest.expectedFailure
    def test_a_part_applied_from_one_day_until_another_is_blocked(self):
        sentence = f"Khoản 1 Điều 1 của Nghị định này được áp dụng từ ngày 01/5/2099 đến hết ngày {DAY}."
        self.assertEqual(_own(f"1. {sentence}"), ["effective_exceptions|d1k1"])

    # FR-016 ý 12: chỉ xét khi chủ ngữ là chính văn bản; ở đây là mức hỗ trợ.
    @unittest.expectedFailure
    def test_a_thing_the_text_regulates_is_not_the_text(self):
        self.assertEqual(_own(f"1. Nghị định này quy định mức hỗ trợ được áp dụng đến hết ngày {DAY}."), [])

    # FR-016 ý 12: câu nằm trong ví dụ thì không xét, kể cả khi "Ví dụ:" đứng sau số Khoản, dấu gạch, hay ở dòng trên.
    @unittest.expectedFailure
    def test_an_example_after_a_number_or_on_the_line_above_is_not_read(self):
        said = f"Nghị định này hết hiệu lực kể từ ngày {DAY}."
        for lines in ((f"1. Ví dụ: {said}",), ("1. Nội dung thử.", f"- Ví dụ: {said}"),
                      ("1. Nội dung thử.", "Ví dụ 1:", said)):
            with self.subTest(lines):
                self.assertEqual(_own(*lines), [])

    def test_effect_and_application_in_one_sentence_are_read_once(self):
        for join in (" và được", ","):
            said = f"Nghị định này có hiệu lực kể từ ngày 01/5/2099{join} áp dụng đến hết ngày {DAY}."
            with self.subTest(said):
                self.assertEqual(_own(f"1. {said}"), ["valid_to"])


class DecisionAfterMoveTests(MoveCase):
    """The law is changed by a text whose first day was then moved: day D of FR-041 is the new one (R12)."""

    def _change(self) -> str:
        two_changes(self)
        self.decide(_MOVED)
        [change] = [r["relation_id"] for r in self.lines("relations.jsonl") if r["type"] == "amends"]
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        return change

    def _reviews(self, change: str, day: str) -> dict:
        entry = {"resolves": {"change": change, "from": day}, "note": "không chạm", "checked_at": "2099-05-30"}
        ends = _ends(change) | {"effective_from": day, "resolves": entry["resolves"]}
        return {"continues": ([ACCEPT_STATUS], [_continues(change, day)]),
                "ends_guidance": ([ACCEPT_STATUS], [ends]),
                "unaffected_by": ([ACCEPT_STATUS, _override(entry)], [])}

    # FR-041 ý 3 và R12: `resolves.from` là ngày D đã dời, đúng như B4 hướng dẫn; B5 lại đòi ngày cũ.
    @unittest.expectedFailure
    def test_the_decision_b4_asks_for_is_accepted(self):
        for kind in ("continues", "ends_guidance", "unaffected_by"):
            with self.subTest(kind):
                self.setUp()
                change = self._change()
                [entry] = [i for i in self.report()["items"] if i["code"] == "guidance_affected"]
                self.assertIn(f"(resolves change={change}, from={_MOVED})", entry["detail"])
                decisions, added = self._reviews(change, _MOVED)[kind]
                self.approved("LD-01", decisions, add_relations=added)

    def test_the_old_day_is_refused(self):
        change = self._change()
        for kind, (decisions, added) in self._reviews(change, "2099-05-15").items():
            with self.subTest(kind):
                self.review("LD-01", decisions, add_relations=added)
                self.refused(f"khác ngày hiệu lực của thay đổi {change} .{_MOVED}")


class ListsTests(b5.DataCase):
    # FR-041 ý 2 và 7: dòng có Điều nguồn tới cả luật là dòng theo Điều, nên Điều đó không còn là "chưa có dòng".
    @unittest.expectedFailure
    def test_an_article_with_a_line_to_the_whole_law_is_not_unlisted(self):
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        two = f"Hướng dẫn chung về Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Nội dung mẫu", two, "Điều 3. Hiệu lực",
                          b5.EFFECT])
        self.item("LD-01", GUIDE_NUM, body=body, lines=(_guide_rel(GUIDE_ID, scope, GUIDE_NUM),
                                                        _guide_rel(GUIDE_ID, two, GUIDE_NUM, "d2")))
        [entry] = [i for i in self.report()["items"] if i["code"] == GUIDES_UNLISTED]
        self.assertEqual(entry["value"]["unlisted"], ["d1"])

    # Spec 001 FR-018: `ends_guidance` nhắm vào vị trí cụ thể cũng cho biết phần nào đã hết.
    @unittest.expectedFailure
    def test_a_part_ended_by_ends_guidance_is_known(self):
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-01")
        sentence = f"Sửa đổi Điều 1 của Luật số {LAW_A}."
        self.item("LD-09", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("amends", b5.NEW, sentence, b5.NEW, "d1", effective="2099-05-15",
                                     target_doc_id=LAW_A_ID),))
        change = self.report("LD-09")["relations"][0]["relation_id"]
        self.approved("LD-09", [ACCEPT_STATUS],
                      add_relations=[_ends(change) | {"source_doc_id": b5.NEW_DOC, "target_locator": "d1"}])
        self.assertEqual(self.meta(GUIDE_ID)["status"], "het_hieu_luc_mot_phan")
        self.assertNotIn("partial_repeal_without_relation", {i["code"] for i in self.b4("LD-01")["items"]})


if __name__ == "__main__":
    unittest.main()
