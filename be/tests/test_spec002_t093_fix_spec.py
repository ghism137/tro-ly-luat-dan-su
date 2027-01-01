"""The five points settled after the independent checks, and two B5 flows (spec 002 FR-016 ý 2, FR-041 ý 3, 4,
research R19). All sentences, names and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_law_names import resolve_named_laws
from intake.b4_relations import _names_a_place
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC
from tests.fixtures_t093 import EXPIRED, IN_FORCE, MoveCase
from tests.test_spec002_t085_check import (BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _continues, _guide_rel,
                                           _override)
from tests.test_spec002_t085b_chunks import _GUIDE, _LAW_A, _guide_rel as _line
from tests.test_spec002_t092a_resolves import _ends
from tests.test_spec002_t093_guidance import _PL, _Case, _change
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx

_LATE = "2099-09-01"


class SameNameLawTests(unittest.TestCase):
    TEXT = "Căn cứ Luật Quy tắc mẫu ngày 15 tháng 6 năm 2095;\nĐiều 1. Phạm vi"

    def _found(self, *numbers: str) -> dict:
        rows = [{"doc_id": n.replace("/", "_"), "official_number": n, "title": "Luật Quy tắc mẫu", "role": ""}
                for n in numbers]
        return {key: law.official_number for key, law in resolve_named_laws(self.TEXT, [], rows).items()}

    def test_the_year_of_the_preamble_chooses(self):
        self.assertEqual(self._found("10/2095/QH21", "20/2096/QH21"), {"luật quy tắc mẫu": "10/2095/QH21"})

    def test_two_laws_of_one_year_are_not_guessed(self):
        self.assertEqual(self._found("10/2095/QH21", "20/2095/QH21"), {})


class AppendixLineToTheWholeLawTests(_Case):
    def _pending(self, law_place: str | None) -> dict:
        appendix = self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                            valid_from="2095-06-01", issued_date="2095-05-01")
        line = _line("d" * 16, _PL, _LAW_A, None, law_place)
        result = self.build(self._law(), self._doc(_GUIDE), appendix,
                            relations=[line, _change("amends", _LAW_A, "d54")])
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        return {x["locator"] for x in result.guidance_pending}

    def test_a_change_anywhere_in_the_law_reaches_the_appendix(self):
        self.assertEqual(self._pending(None), {"pl01"})

    def test_an_appendix_guiding_another_article_is_not_reached(self):
        self.assertEqual(self._pending("d55"), set())


class EndedAppendixTests(unittest.TestCase):
    def test_ends_guidance_on_an_appendix_filed_apart_names_a_place(self):
        row = {"type": "ends_guidance", "target_doc_id": "06_2099_ND-CP__pl01", "target_locator": None}
        self.assertTrue(_names_a_place(row, {"06_2099_ND-CP"}))
        self.assertFalse(_names_a_place(row | {"target_doc_id": "06_2099_ND-CP"}, {"06_2099_ND-CP"}))


class DecisionStatusAfterMoveTests(MoveCase):
    """`ends_guidance` ended the guiding decree on the day the amending law took effect."""

    def _ended(self) -> None:
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-01")
        sentence = f"Sửa đổi Điều 1 của Luật số {LAW_A}."
        self.item("LD-02", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("amends", b5.NEW, sentence, b5.NEW, "d1", effective="2099-05-15",
                                     target_doc_id=LAW_A_ID),))
        change = self.report("LD-02")["relations"][0]["relation_id"]
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[_ends(change) | {"source_doc_id": b5.NEW_DOC}])
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))

    def test_the_decree_is_in_force_again_when_the_change_moves(self):
        self._ended()
        self.decide(_LATE)
        self.assertEqual(self.state(GUIDE_ID), (IN_FORCE, None))
        self.assertNotIn("valid_to", self.meta(GUIDE_ID)["provenance"])

    def test_it_stays_ended_without_a_move(self):
        self._ended()
        self.decide("2099-05-15", approve=False)
        self.assertIsNone(self.flag(doc_id=GUIDE_ID))


class ReviewerEndDayTests(MoveCase):
    """The reviewer wrote the last day from a link; the relation that ends the text is then moved."""

    def _ended(self) -> None:
        self.old()
        self.act()
        rows = self.lines("manifest.jsonl")
        [row] = [r for r in rows if r["doc_id"] == DOC]
        row["provenance"]["valid_to"] = {**b5.human(), "evidence": "Trang khác ghi ngày hết hiệu lực."}
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", rows)
        self.assertEqual(self.state(), (EXPIRED, "2099-05-14"))

    def test_b4_and_b5_ask_and_change_nothing(self):
        self._ended()
        self.decide(_LATE, approve=False)
        flag = self.flag()
        self.assertEqual(flag["severity"], "warn")
        self.assertIn("cần kiểm lại valid_to", flag["detail"])
        result = self.approved("LD-03")
        self.assertEqual(self.state(), (EXPIRED, "2099-05-14"))
        self.assertTrue(any(DOC in str(each) for each in result.unconcluded), result.unconcluded)
        again = self.b4("LD-01")["items"]  # the ended text itself under review
        self.assertTrue([i for i in again if "cần kiểm lại valid_to" in i["detail"]], again)

    def test_a_move_that_stays_before_the_mark_asks_nothing(self):
        self._ended()
        self.decide("2099-05-18", approve=False)
        flag = self.flag()
        self.assertNotIn("cần kiểm lại valid_to", flag["detail"] if flag else "")


class LawApprovalWaysTests(b5.DataCase):
    """Approving the law that changes the guided one: the ways `guidance_affected` names are the ones that work."""

    def _law_review(self) -> tuple[str, str]:
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-01")
        sentence = f"Sửa đổi Điều 1 của Luật số {LAW_A}."
        self.item("LD-09", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("amends", b5.NEW, sentence, b5.NEW, "d1", effective="2099-05-15",
                                     target_doc_id=LAW_A_ID),))
        [entry] = [i for i in self.report("LD-09")["items"] if i["code"] == "guidance_affected"]
        return self.report("LD-09")["relations"][0]["relation_id"], entry["detail"]

    def test_detail_says_where_each_decision_is_recorded(self):
        _, detail = self._law_review()
        self.assertIn("khi duyệt văn bản này chỉ thêm được ends_guidance", detail)
        self.assertIn(f"continues ghi khi duyệt {GUIDE_ID}", detail)
        self.assertIn(f"unaffected_by ghi khi duyệt {GUIDE_ID}", detail)

    def test_those_ways_work_when_the_guiding_decree_is_approved_again(self):
        for kind in ("continues", "unaffected_by"):
            with self.subTest(kind):
                self.setUp()
                change, _ = self._law_review()
                self.approved("LD-09", [ACCEPT_STATUS])
                entry = {"resolves": {"change": change, "from": "2099-05-15"}, "note": "không chạm",
                         "checked_at": "2099-05-30"}
                decisions, added = ([ACCEPT_STATUS], [_continues(change)]) if kind == "continues" \
                    else ([ACCEPT_STATUS, _override(entry)], [])
                self.item("LD-01", GUIDE_NUM, body=BODY, content=b"v2", row={"download_status": "da_duyet"},
                          lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
                asks = [{"key": i["key"], "action": "accept"} for i in self.report()["items"] if i["key"] == GUIDE_ID]
                self.approved("LD-01", [*decisions, *asks], add_relations=added)


if __name__ == "__main__":
    unittest.main()
