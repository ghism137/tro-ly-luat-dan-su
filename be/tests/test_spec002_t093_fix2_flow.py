"""Nearby and reverse variants of the B4 and B5 faults of the second check (spec 002 FR-041 item 3, research R19).
Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import EXPIRED, IN_FORCE, PARTLY, MoveCase, effect
from tests.test_spec002_t085_check import LAW_A, LAW_A_ID, SCOPE, _guide_rel
from tests.test_spec002_t092a_resolves import _ends

_DAY, _EARLY, _LATE = "2099-05-15", "2099-05-18", "2099-09-01"  # the fixtures run on 2099-06-01
_AMENDER = "21/2099/QH15"
_BODY = "\n".join(["Điều 1. Phạm vi điều chỉnh", SCOPE, "Điều 2. Hiệu lực", b5.EFFECT])
_GUIDES = _guide_rel(b5.DOC, SCOPE, b5.NUM, "d1", "d1")
_VBHN_DOC = b5.doc_id_from_number(b5.VBHN)


class _Flow(MoveCase):
    def _store(self, consolidated: bool = False) -> None:
        """The law and the decree that guides its Điều 1, and with `consolidated` the consolidated text too."""
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.item("LD-01", b5.NUM, body=_BODY, lines=(_GUIDES,))
        self.approved("LD-01")
        if consolidated:  # a point added to it, so no stored relation names a changed place of the decree
            self.consolidated("LD-04", (b5.relation("supplements", b5.NEW, b5.NOTE, b5.VBHN, "d1k1"),))
            self.approved("LD-04")

    def _amend(self, day: str = _DAY, **changes) -> str:
        """LD-02 amends the guided law from `day`; the id of that change."""
        sentence = f"Sửa đổi Điều 1 của Luật số {LAW_A}."
        line = b5.relation("amends", _AMENDER, sentence, _AMENDER, "d1", effective=day, target_doc_id=LAW_A_ID)
        self.item("LD-02", _AMENDER, doc_type="luat", extra=(sentence,), effect=effect(day), day=day,
                  lines=(line,), **changes)
        return self.report("LD-02")["relations"][0]["relation_id"]

    def _decide(self, change: str, target: str = b5.DOC, number: str = b5.NUM, **changes) -> None:
        """`ends_guidance` on `target`, recorded while the amending law is approved."""
        decision = _ends(change) | {"source_doc_id": b5.doc_id_from_number(_AMENDER), "target_doc_id": target,
                                    "provenance": {**b5.human(), "evidence": f"Văn bản số {number} hết theo."}}
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[decision | changes])

    def _again(self, day: str, content: bytes) -> None:
        """The amending law is approved again with another first day; nothing reschedules it."""
        self._amend(day, content=content, row={"download_status": "da_duyet"})
        asks = [{"key": i["key"], "action": "accept"} for i in self.report("LD-02")["items"]
                if i["severity"] == "block" and i["key"] != "status"]
        self.approved("LD-02", [ACCEPT_STATUS, *asks])


class ConsolidatedDecisionTests(_Flow):
    # FR-041 ý 3: một quyết định ghi trên mã VBHN tính cho cả họ văn bản, cả ở `status`.
    def test_the_original_and_its_consolidated_text_are_concluded_alike(self):
        self._store(consolidated=True)
        self._decide(self._amend(), _VBHN_DOC, b5.VBHN)
        self.assertEqual((self.state(), self.state(_VBHN_DOC)), ((EXPIRED, "2099-05-14"), (EXPIRED, "2099-05-14")))
        self.assertEqual(self.catalog("LD-01")["status"], EXPIRED)
        [row] = [r for r in self.lines("relations.jsonl") if r["type"] == "ends_guidance"]
        self.assertEqual(row["target_doc_id"], _VBHN_DOC)  # stored as written

    def test_a_decision_on_one_place_of_the_consolidated_text_is_a_place_of_the_original(self):
        self._store(consolidated=True)
        self._decide(self._amend(), _VBHN_DOC, b5.VBHN, target_locator="d2")
        self.assertEqual(self.state()[0], PARTLY)
        self.item("LD-01", b5.NUM, body=_BODY, lines=(_GUIDES,), row={"download_status": "da_duyet"})
        codes = {i["code"] for i in self.report("LD-01")["items"]}
        self.assertNotIn("partial_repeal_without_relation", codes)


class ApprovedAgainTests(_Flow):
    def test_the_same_day_again_brings_the_decision_back(self):
        self._store()
        self._decide(self._amend())
        self._again(_LATE, b"v2")
        self.assertEqual((self.state(), self.catalog("LD-01")["status"]), ((IN_FORCE, None), IN_FORCE))
        self._again(_DAY, b"v3")
        self.assertEqual((self.state(), self.catalog("LD-01")["status"]), ((EXPIRED, "2099-05-14"), EXPIRED))

    def test_another_day_still_before_the_mark_lifts_the_label_too(self):
        self._store()
        self._decide(self._amend())
        self._again(_EARLY, b"v2")
        self.assertEqual(self.state(), (IN_FORCE, None))


class CatalogOnlyTests(_Flow):
    def test_b4_names_a_decree_only_listed_when_the_amending_law_is_approved_again(self):
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.row("LD-01", b5.NUM)
        self._decide(self._amend())
        self.assertEqual(self.catalog("LD-01")["status"], EXPIRED)
        self._amend(_LATE, content=b"v2", row={"download_status": "da_duyet"})
        self.assertIsNotNone(self.flag("LD-02", b5.DOC))


class ReviewerEndDayTests(_Flow):
    def test_a_decision_lapsed_before_the_mark_is_asked_about_too(self):
        self._store()
        self._decide(self._amend())
        rows = self.lines("manifest.jsonl")
        [row] = [r for r in rows if r["doc_id"] == b5.DOC]
        row["provenance"]["valid_to"] = {**b5.human(), "evidence": "Trang khác ghi ngày hết hiệu lực."}
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", rows)
        self._amend(_EARLY, content=b"v2", row={"download_status": "da_duyet"})
        self.assertIn("cần kiểm lại valid_to", (self.flag("LD-02", b5.DOC) or {"detail": ""})["detail"])
        self.assertEqual(self.state(), (EXPIRED, "2099-05-14"))


if __name__ == "__main__":
    unittest.main()
