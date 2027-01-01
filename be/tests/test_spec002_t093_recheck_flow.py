"""Second independent check of T092 and T093 through B4 and B5: a decision on a guiding decree whose change then
falls on another day (spec 002 FR-041 item 3, research R19). `expectedFailure` marks what the code does not do yet.
Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_redate import redate
from intake import b5_approve
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import EXPIRED, IN_FORCE, MoveCase, effect
from tests.test_spec002_t085_check import BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _guide_rel
from tests.test_spec002_t092a_resolves import _ends
from tests import test_spec002_t093_status as status_cases

_DAY, _LATE = "2099-05-15", "2099-09-01"  # before and after the mark 2099-06-01


class _Flow(MoveCase):
    def _amend(self, day: str = _DAY, **changes) -> str:
        """LD-02 amends the guided law from `day`; the id of that change."""
        sentence = f"Sửa đổi Điều 1 của Luật số {LAW_A}."
        line = b5.relation("amends", b5.NEW, sentence, b5.NEW, "d1", effective=day, target_doc_id=LAW_A_ID)
        self.item("LD-02", b5.NEW, doc_type="luat", extra=(sentence,), effect=effect(day), day=day, lines=(line,),
                  **changes)
        return self.report("LD-02")["relations"][0]["relation_id"]

    def _ended(self, stored: bool = True) -> str:
        """`ends_guidance` ended the decree with that change. `stored`: the decree is in the store, not only listed."""
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        if stored:
            self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
            self.approved("LD-01")
        else:
            self.row("LD-01", GUIDE_NUM)
        change = self._amend()
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[_ends(change) | {"source_doc_id": b5.NEW_DOC}])
        self.assertEqual(self.catalog()["status"], EXPIRED)
        return change


class ReviewerEndDayTests(_Flow):
    # R19: `valid_to` do người duyệt ghi theo link, quan hệ làm văn bản hết hiệu lực (ở đây `ends_guidance`) bị dời
    # sang sau mốc: B4 và B5 phải nêu. Cả hai im lặng.
    @unittest.expectedFailure
    def test_b4_and_b5_ask_when_the_ending_was_a_decision(self):
        self._ended()
        rows = self.lines("manifest.jsonl")
        [row] = [r for r in rows if r["doc_id"] == GUIDE_ID]
        row["provenance"]["valid_to"] = {**b5.human(), "evidence": "Trang khác ghi ngày hết hiệu lực."}
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", rows)
        self.decide(_LATE, approve=False)
        flag = self.flag(doc_id=GUIDE_ID) or {"detail": ""}
        result = self.approved("LD-03")
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))
        self.assertEqual(("cần kiểm lại valid_to" in flag["detail"], any(GUIDE_ID in x for x in result.unconcluded)),
                         (True, True))


class CatalogOnlyTests(_Flow):
    # R19: B4 và B5 cùng nêu; văn bản hướng dẫn chỉ có trong danh mục thì nay chỉ B5 nêu (trước `f29c6ba` cả hai).
    @unittest.expectedFailure
    def test_b4_names_the_decree_as_b5_does(self):
        self._ended(stored=False)
        self.decide(_LATE, approve=False)
        flag = self.flag(doc_id=GUIDE_ID)
        self.assertTrue(any(GUIDE_ID in x for x in self.approved("LD-03").unconcluded))
        self.assertIsNotNone(flag)


class CorrectedDayTests(_Flow):
    # FR-041 ý 3, data-model §5 bước 6: duyệt lại luật sửa đổi với ngày khác thì quyết định cũ mất tác dụng khi chia
    # chunk, nhưng `status`, `valid_to` trong kho vẫn là hết hiệu lực và không ai được báo.
    @unittest.expectedFailure
    def test_store_and_chunk_dates_agree_after_the_amending_law_is_corrected(self):
        self._ended()
        self._amend(_LATE, content=b"v2", row={"download_status": "da_duyet"})
        asks = [{"key": i["key"], "action": "accept"} for i in self.report("LD-02")["items"]
                if i["severity"] == "block" and i["key"] != "status"]
        self.approved("LD-02", [ACCEPT_STATUS, *asks])
        metas = {row["doc_id"]: row for row in self.lines("manifest.jsonl")}
        read = redate(metas, self.lines("relations.jsonl"))[0][GUIDE_ID]["valid_to"]
        self.assertIsNone(read)
        self.assertEqual(self.state(GUIDE_ID), (IN_FORCE, None))


class DecideAgainTests(_Flow):
    def _waits(self) -> bool:
        return "guidance_affected" in {i["code"] for i in self.b4("LD-01")["items"]}

    def test_a_new_decision_on_the_moved_day_is_accepted_and_clears(self):
        change = self._ended()
        self.decide(_LATE)
        self.assertEqual((self.state(GUIDE_ID), self._waits()), ((IN_FORCE, None), True))
        again = _ends(change) | {"resolves": {"change": change, "from": _LATE}, "effective_from": _LATE}
        self.reapprove("LD-01", add_relations=[again])
        self.assertEqual((self.state(GUIDE_ID), self._waits()), ((IN_FORCE, None), False))

    def test_a_stopped_approval_ends_in_the_same_bytes(self):
        def ready() -> None:
            self.setUp()
            self._ended()
            self.decide(_LATE, approve=False)
            self.review("LD-03")

        ready()
        self.approve("LD-03")
        expected = self.files()
        for name in status_cases.StoppedApprovalTests.STEPS:
            with self.subTest(step=name):
                ready()
                with mock.patch.object(b5_approve, name, side_effect=OSError("disk full")):
                    self.assertRaises(OSError, self.approve, "LD-03")
                self.approve("LD-03")
                self.assertEqual(self.files(), expected)


if __name__ == "__main__":
    unittest.main()
