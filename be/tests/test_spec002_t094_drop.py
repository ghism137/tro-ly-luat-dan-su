"""T094 item 6: where the row of a lapsed decision can be dropped, and what the store says afterwards (spec 002
data-model §4).

All numbers and sentences are made up.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.b4_relations import line_key
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests import test_spec002_t093_status as status_cases
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import EXPIRED, IN_FORCE, effect
from tests.test_spec002_t085_check import BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _guide_rel
from tests.test_spec002_t092a_resolves import _ends
from tests.test_spec002_t093_recheck_flow import _Flow

CODE = "decision_lapsed"


class DropTests(_Flow):
    """data-model §4: where the old row can be dropped, and what the store says afterwards."""

    def _entry(self, catalog_id: str) -> dict:
        [entry] = [i for i in self.b4(catalog_id)["items"] if i["code"] == CODE]
        return entry

    def _drop(self, catalog_id: str) -> dict:
        return {"key": self._entry(catalog_id)["key"], "action": "drop", "note": "quyết định cũ"}

    def _review_drop(self, catalog_id: str) -> list[dict]:
        """The decisions of a review that drops the flagged row."""
        return [self._drop(catalog_id), *([ACCEPT_STATUS] if self._asks(catalog_id) else [])]

    def _decisions(self) -> list[dict]:
        return [r for r in self.lines("relations.jsonl") if r["type"] == "ends_guidance"]

    def _resolution(self) -> None:
        """LD-03 moves the amending law; its report is ready, not approved."""
        self._ended()
        self.decide("2099-09-01", approve=False)

    def test_a_link_row_is_dropped_in_the_review_that_moves_the_change(self):
        self._resolution()
        self.assertIn("ngay trong review này", self._entry("LD-03")["detail"])
        self.approved("LD-03", self._review_drop("LD-03"))
        self.assertEqual((self._decisions(), self.state(GUIDE_ID)), ([], (IN_FORCE, None)))
        self.assertEqual(self.catalog()["status"], IN_FORCE)
        for catalog_id in ("LD-01", "LD-02", "LD-03"):
            self.assertNotIn(CODE, {i["code"] for i in self.b4(catalog_id)["items"]}, catalog_id)

    def test_the_status_left_on_the_record_is_concluded_again_when_the_row_goes(self):
        self._resolution()
        self.approved("LD-03")
        rows = self.lines("manifest.jsonl")  # as if nothing had concluded the decree again
        [row] = [r for r in rows if r["doc_id"] == GUIDE_ID]
        [ends] = self._decisions()
        row |= {"status": EXPIRED, "valid_to": "2099-05-14"}
        row["provenance"] |= {"status": ends["provenance"], "valid_to": ends["provenance"]}
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", rows)
        self.approved("LD-03", self._review_drop("LD-03"))
        self.assertEqual((self._decisions(), self.state(GUIDE_ID)), ([], (IN_FORCE, None)))

    def _asks(self, catalog_id: str) -> bool:
        return any(i["key"] == "status" for i in self.b4(catalog_id)["items"])

    def test_a_stopped_drop_ends_in_the_same_bytes(self):
        def ready() -> None:
            self.setUp()
            self._resolution()
            self.review("LD-03", self._review_drop("LD-03"))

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

    def _ended_by_a_quote(self) -> None:
        """The decision quotes the file of LD-02, the law that amends."""
        self.item("LD-08", LAW_A, doc_type="luat")
        self.approved("LD-08")
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-01")
        sentences = (f"Sửa đổi Điều 1 của Luật số {LAW_A}.", f"Xem thêm Nghị định số {GUIDE_NUM}.")
        line = b5.relation("amends", b5.NEW, sentences[0], b5.NEW, "d1", effective="2099-05-15",
                           target_doc_id=LAW_A_ID)
        self.item("LD-02", b5.NEW, doc_type="luat", extra=sentences, effect=effect("2099-05-15"), day="2099-05-15",
                  lines=(line,))
        change = self.report("LD-02")["relations"][0]["relation_id"]
        proof = b5.quote(sentences[1], b5.NEW, "file_text")
        quoted = _ends(change) | {"source_doc_id": b5.NEW_DOC, "provenance": proof}
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[quoted])
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))
        self.decide("2099-09-01", approve=False)

    def test_a_row_quoted_from_another_file_is_not_dropped_elsewhere(self):
        self._ended_by_a_quote()
        entry = self._entry("LD-03")
        self.assertIn("duyệt lại văn bản đó", entry["detail"])
        self.assertIn(b5.NEW_DOC, entry["detail"])
        self.review("LD-03", self._review_drop("LD-03"))
        message = self.refused("duyệt lại", "LD-03")
        self.assertIn(b5.NEW_DOC, message)
        self.assertEqual(len(self._decisions()), 1)

    def test_that_row_is_dropped_in_the_review_of_its_own_file(self):
        self._ended_by_a_quote()
        self.approved("LD-03")
        self.assertIn("ngay trong review này", self._entry("LD-02")["detail"])
        self.approved("LD-02", self._review_drop("LD-02"))
        self.assertEqual((self._decisions(), self.state(GUIDE_ID)), ([], (IN_FORCE, None)))

    def test_a_decision_without_the_warning_is_not_dropped_from_another_review(self):
        self._ended()
        self.decide("2099-05-20", approve=False)  # moved, but not yet in the store
        [ends] = self._decisions()
        self.item("LD-07", "07/2099/NĐ-CP")
        self.review("LD-07", [{"key": line_key(ends), "action": "drop", "note": "thử"}])
        self.refused("không có trong report.json", "LD-07")


if __name__ == "__main__":
    unittest.main()
