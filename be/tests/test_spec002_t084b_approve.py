"""T084b: `status` in B4 and B5 follows the text's own last day and `reschedules` (R19), and the stored meta keeps the
day the text states (spec 001 FR-036)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM

EXPIRED, PARTLY, IN_FORCE = "het_hieu_luc_toan_bo", "het_hieu_luc_mot_phan", "con_hieu_luc"
ENDED = "Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết ngày 20/5/2099."
OPEN = "Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết ngày 31/12/2099."
PART = "Khoản 1 Điều 1 của Nghị định này có hiệu lực đến hết ngày 20/5/2099."
ADMIN = "12/2099/QĐ-TTg"
BARE_ACCEPT = {"key": "status", "action": "accept"}  # redundant here: the text gives the status


def moved(to: str, shown: str) -> dict:
    said = f"Quyết định số {ADMIN} điều chỉnh thời hạn áp dụng Nghị định số {NUM} đến hết ngày {shown}."
    return {"type": "reschedules", "source_doc_id": doc_id_from_number(ADMIN), "source_locator": None,
            "target_doc_id": DOC, "target_locator": None, "effective_from": "2099-05-10", "new_valid_from": None,
            "new_valid_to": to, "provenance": {**b5.human(), "evidence": said}}


class EndCase(b5.DataCase):
    def own(self, sentence: str, day: str) -> None:
        self.item(effect=sentence, proposed={"valid_to": {"value": day, "provenance": b5.quote(sentence, NUM)}})


class OwnEndTests(EndCase):
    def test_a_text_past_its_own_last_day_has_expired(self):
        self.own(ENDED, "2099-05-20")
        self.approved()
        meta = self.meta()
        self.assertEqual((meta["status"], meta["valid_to"]), (EXPIRED, "2099-05-20"))
        self.assertEqual((meta["provenance"]["status"], self.catalog()["status"]),
                         (b5.quote(ENDED, NUM), EXPIRED))

    def test_a_day_the_reviewer_fills_in_counts_as_well(self):
        self.item(effect=ENDED)
        self.approved(decisions=[ACCEPT_STATUS, {"key": "valid_to", "action": "override", "value": "2099-05-20",
                                                 "provenance": b5.quote(ENDED, NUM, "file_text")}])
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), (EXPIRED, "2099-05-20"))

    def test_the_day_the_link_was_opened_is_kept(self):
        self.item(effect=ENDED)
        self.approved(decisions=[BARE_ACCEPT, {"key": "valid_to", "action": "override", "value": "2099-05-20",
                                               "provenance": b5.human(checked_at="2099-05-28")}])
        meta = self.meta()
        self.assertEqual((meta["status"], meta["status_checked_at"]), (EXPIRED, "2099-05-28"))
        self.assertEqual(meta["provenance"]["status"], b5.human(checked_at="2099-05-28"))

    def test_a_part_past_its_last_day_leaves_the_text_partly_in_force(self):
        body = "\n".join(["Điều 1. Phạm vi", "1. Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, PART])
        self.item(body=body, proposed={"effective_exceptions": {"value": [
            {"locators": ["d1k1"], "valid_from": "2099-05-01", "valid_to": "2099-05-20",
             "provenance": b5.quote(PART, NUM)}]}})
        self.approved()
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), (PARTLY, None))


class RescheduledTests(EndCase):
    def test_a_shortened_text_expires_and_keeps_the_day_it_states(self):
        self.own(OPEN, "2099-12-31")
        row = moved("2099-05-20", "20/5/2099")
        self.approved(decisions=[BARE_ACCEPT], add_relations=[row])
        meta = self.meta()
        self.assertEqual((meta["status"], meta["valid_to"]), (EXPIRED, "2099-12-31"))
        self.assertEqual((meta["provenance"]["status"], meta["provenance"]["valid_to"]),
                         (row["provenance"], b5.quote(OPEN, NUM)))
        before = self.files()
        self.b4()
        self.approved(decisions=[])
        after = self.files()
        for name in ("van_ban/manifest.jsonl", "van_ban/relations.jsonl"):
            self.assertEqual(after[name], before[name])

    def test_a_text_without_a_last_day_takes_the_new_one(self):
        self.item()
        row = moved("2099-05-20", "20/5/2099")
        self.approved(add_relations=[row])
        meta = self.meta()
        self.assertEqual((meta["status"], meta["valid_to"], meta["provenance"]["valid_to"]),
                         (EXPIRED, "2099-05-20", row["provenance"]))

    def test_an_extended_text_does_not_lose_the_day_it_states(self):
        self.own(ENDED, "2099-05-20")
        self.approved(add_relations=[moved("2099-12-31", "31/12/2099")])
        meta = self.meta()
        self.assertEqual((meta["status"], meta["valid_to"]), (IN_FORCE, "2099-05-20"))


class DerivedEndTests(b5.DataCase):
    def test_a_day_taken_from_a_repeal_goes_with_the_repeal(self):
        self.item()
        self.approved()
        self.newer()
        self.approved("LD-02")
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), (EXPIRED, "2099-05-14"))
        from intake.status_affected import judge
        found = judge(DOC, self.meta(), [], [], dict, "2099-06-01", dropped=True)
        self.assertIsNone(found.result)


if __name__ == "__main__":
    unittest.main()
