"""T093 item 3, the edges: saved pages, documents only in the catalog, consolidated texts, a store written before
the decision was looked at, and an end recorded from a link (spec 002 research R19)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_redate import movers, redate
from intake.status_affected import judge
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW_DOC
from tests.fixtures_t093 import EXPIRED, IN_FORCE, PARTLY, MoveCase, link_move

_LATE = "2099-09-01"
_VBHN = "10_2099_VBHN-BXX"


class SavedPageTests(MoveCase):
    def test_page_against_the_moved_day_stays_a_conflict(self):
        page = b5.file_name(b5.NUM).removesuffix(".docx") + "__nguon.html"
        html = ("<html><body><p>Tình trạng hiệu lực: Hết hiệu lực toàn bộ</p>"
                "<p>Ngày hết hiệu lực: 15/05/2099</p></body></html>")
        self.old(snapshots={page: html})
        self.act()
        before = self.state()
        self.assertEqual(before[0], EXPIRED)
        self.decide(_LATE, approve=False)
        flag = self.flag()
        self.assertNotIn("value", flag)
        self.assertIn("giữ nguyên, cần người xem", flag["detail"])
        result = self.approved("LD-03")
        self.assertEqual(self.state(), before)
        self.assertEqual([x.split(":")[0] for x in result.unconcluded], [DOC])


class CatalogOnlyTests(MoveCase):
    def test_lifted_ending_is_named_for_a_person_and_nothing_is_written(self):
        self.row("LD-01", b5.NUM)
        self.act()
        self.assertEqual(self.catalog()["status"], EXPIRED)
        self.decide(_LATE, approve=False)
        flag = self.flag()
        self.assertEqual((flag["code"], flag["severity"], flag["catalog_value"]), ("status_conflict", "warn", EXPIRED))
        self.assertNotIn("value", flag)
        self.assertIn("sau mốc xét", flag["detail"])
        result = self.approved("LD-03")
        self.assertEqual(self.catalog()["status"], EXPIRED)
        self.assertEqual([x.split(":")[0] for x in result.unconcluded], [DOC])

    def test_dropping_the_decision_names_it_too(self):
        self.row("LD-01", b5.NUM)
        self.act(day="2099-07-15")
        self.reapprove("LD-02", add_relations=[link_move("2099-05-25")])
        self.assertEqual(self.catalog()["status"], EXPIRED)
        key = f"reschedules|99_2099_QD-TTG#|{NEW_DOC}#"
        result = self.reapprove("LD-02", [{"key": key, "action": "drop", "note": "đính chính"}])
        self.assertEqual(self.catalog()["status"], EXPIRED)
        self.assertEqual([x.split(":")[0] for x in result.unconcluded], [DOC])

    def test_ending_still_ahead_says_nothing(self):
        self.row("LD-01", b5.NUM)
        self.act(day="2099-07-15")
        self.decide(_LATE, approve=False)
        self.assertIsNone(self.flag())


class ConsolidatedTests(MoveCase):
    def test_consolidated_text_of_the_target_is_concluded_again(self):
        self.consolidated("LD-04", lines=())
        self.old()
        amends = b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1")
        self.b4("LD-04")
        self.approved("LD-04", [ACCEPT_STATUS, {"key": f"amends|{NEW_DOC}#|{DOC}#d1k1", "action": "accept"}],
                      add_relations=[amends])
        self.act()
        self.assertEqual((self.state()[0], self.state(_VBHN)[0]), (EXPIRED, EXPIRED))
        self.decide(_LATE, approve=False)
        flags = {key: self.flag(doc_id=key)["value"] for key in (DOC, _VBHN)}
        # The change at one place took effect on a day its quote states; the merged text already holds it.
        self.assertEqual(flags, {DOC: PARTLY, _VBHN: IN_FORCE})
        self.approved("LD-03")
        self.assertEqual((self.state(), self.state(_VBHN)), ((PARTLY, None), (IN_FORCE, None)))


class EarlierStoreTests(MoveCase):
    def test_text_under_review_is_concluded_alike_by_b4_and_b5(self):
        self.old()
        self.act()
        # A decision that reached the store without the target being looked at again.
        path = self.root / "van_ban" / "relations.jsonl"
        fm.write_jsonl(path, [*self.lines("relations.jsonl"), {"relation_id": "d" * 16, **link_move(_LATE)}])
        report = self.b4("LD-01")
        [entry] = [i for i in report["items"] if i["key"] == "status"]
        self.assertEqual((entry["value"], entry["severity"]), (IN_FORCE, "warn"))
        self.assertEqual(report["merged_meta"]["status"], IN_FORCE)
        self.approved("LD-01", [])
        self.assertEqual((self.state(), self.catalog()["status"]), ((IN_FORCE, None), IN_FORCE))


class LinkRecordedEndTests(unittest.TestCase):
    _DOC, _ACT = "01_2099_ND-CP", "02_2099_ND-CP"

    def _judged(self, proof_of_end: dict | None = None):
        ends = fm.relation("1" * 16, type="ends_guidance", source_doc_id=self._ACT, target_doc_id=self._DOC,
                           target_locator=None, effective_from="2099-05-15",
                           provenance={**b5.human(), "evidence": "Công bố mẫu hết hiệu lực."})
        move = {**link_move(_LATE), "relation_id": "2" * 16, "target_doc_id": self._ACT}
        metas = {self._ACT: {"doc_id": self._ACT, "valid_from": "2099-05-15"}}
        meta = fm.document_meta(self._DOC)
        proof = ends["provenance"]
        row = {**meta, "status": EXPIRED, "valid_to": "2099-05-14",
               "provenance": {**meta["provenance"], "status": proof, "valid_to": proof_of_end or proof}}
        relations = [ends, move]
        days, moved_by = redate(metas, relations)[1], movers(metas, relations)
        return judge(self._DOC, row, [], days, dict, "2099-06-01", moved_by=moved_by)

    def test_end_taken_from_the_relation_goes_with_it(self):
        found = self._judged()
        self.assertEqual((found.result.status, found.row_differs), (IN_FORCE, True))
        self.assertEqual(found.result.basis[0].quote, link_move(_LATE)["provenance"]["evidence"])
        self.assertIsNone(found.base["valid_to"])
        self.assertNotIn("valid_to", found.base["provenance"])

    def test_end_a_person_took_from_elsewhere_stays_and_ends_the_text(self):
        found = self._judged({**b5.human(), "evidence": "Trang khác ghi ngày hết hiệu lực."})
        self.assertEqual((found.result.status, found.row_differs), (EXPIRED, False))


if __name__ == "__main__":
    unittest.main()
