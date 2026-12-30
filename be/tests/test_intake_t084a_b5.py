"""T084a: B5 review, merge, and store tests for part expiry, VBHN original `valid_to`, `retroactive`, `reschedules`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NOTE as AMEND_NOTE, NUM, VBHN

PART_PERIOD = "Khoản 1 Điều 1 của Nghị định này có hiệu lực từ ngày 01/7/2099 đến hết ngày 31/12/2099."
PART_END = "Điều 1 của Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100."
RETRO = "Các chế độ quy định tại Nghị định này được thực hiện từ ngày 01 tháng 01 năm 2099."
RETRO_COND = "Các chế độ đối với người nghỉ việc trước ngày 01/5/2099 được áp dụng từ ngày 01/01/2099."
RESCHED = f"Kéo dài thời hạn áp dụng Nghị định số {NEW} đến hết ngày 31/12/2099."
ADMIN = "12/2099/QĐ-TTg"
ADMIN_DOC = doc_id_from_number(ADMIN)


class PartOwnExpiryB5Tests(b5.DataCase):
    def test_override_effective_exception_with_valid_to_keeps_existing_entries(self):
        existing_sent = "Điều 1 có hiệu lực từ ngày 01/6/2099."
        existing = [{"locators": ["d1"], "valid_from": "2099-06-01", "provenance": b5.quote(existing_sent, NUM)}]
        body = "\n".join(["Điều 1. Phạm vi", f"1. {PART_PERIOD}", existing_sent, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item(body=body, proposed={"effective_exceptions": {"value": existing}})
        key = "effective_exceptions|d1k1"
        self.assertIn((key, "own_expiry_missing"), [(i["key"], i["code"]) for i in self.report()["items"]])

        self.review(decisions=[ACCEPT_STATUS, {"key": key, "action": "accept", "note": "ok"}])
        self.refused(key)

        ov = {"key": key, "action": "override",
              "value": {"locators": ["d1k1"], "valid_from": "2099-07-01", "valid_to": "2099-12-31"},
              "provenance": b5.quote(PART_PERIOD, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS, ov])
        self.assertTrue(self.approve().changed)
        exc = self.meta()["effective_exceptions"]
        self.assertEqual(len(exc), 2)
        self.assertEqual(exc[1]["valid_to"], "2099-12-31")

    def test_part_expiry_without_start_date_uses_meta_valid_from(self):
        body = "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, PART_END])
        self.item(body=body)
        ov = {"key": "effective_exceptions|d1", "action": "override",
              "value": {"locators": ["d1"], "valid_from": "2099-05-01", "valid_to": "2100-02-28"},
              "provenance": b5.quote(PART_END, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS, ov])
        self.assertTrue(self.approve().changed)

    def test_event_based_expiry_without_date_allows_noted_drop(self):
        event = "Điều 1 của Nghị định này có hiệu lực cho đến khi có luật mới thay thế."
        body = "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, event])
        self.item(body=body)
        self.review(decisions=[ACCEPT_STATUS, {"key": "effective_exceptions|d1", "action": "drop",
                                               "note": "hết theo sự kiện, chưa có ngày"}])
        self.assertTrue(self.approve().changed)


class VbhnOriginalExpiryB5Tests(b5.DataCase):
    def test_vbhn_body_expiry_blocks_when_original_in_store_lacks_valid_to(self):
        self.item("LD-01", NUM)
        self.approved("LD-01")
        self.assertIsNone(self.meta(DOC)["valid_to"])

        self_exp = "Nghị định này có hiệu lực từ ngày 01/5/2099 đến hết ngày 31/12/2099."
        original = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."
        body = "\n".join([original, vbhn_text("", "", "[^1]"), "Điều 2. Hiệu lực", self_exp])
        foot = b5.relation("amends", NEW, AMEND_NOTE, VBHN, "d1k1")
        self.item("LD-03", VBHN, doc_type="vbhn", body=body, notes={"1": AMEND_NOTE}, lines=(foot,),
                  proposed={"consolidates": {"value": DOC, "provenance": b5.quote(original, VBHN)},
                            "consolidated_through": {"value": [NEW_DOC], "provenance": b5.quote(original, VBHN)},
                            "valid_from": {"value": "2099-05-01", "provenance": b5.quote(self_exp, VBHN)},
                            "valid_to": {"value": "2099-12-31", "provenance": b5.quote(self_exp, VBHN)}})
        blocks = [(i["code"], i["key"]) for i in self.report("LD-03")["items"] if i["severity"] == "block"]
        self.assertIn(("own_expiry_missing", f"valid_to|{DOC}"), blocks)
        self.review("LD-03", decisions=[ACCEPT_STATUS])
        self.refused(DOC, catalog_id="LD-03")

        # Re-approve original with valid_to, re-run B4 on VBHN -> passes.
        self.item("LD-01", NUM, extra=(self_exp,), content=b"updated docx",
                  proposed={"valid_to": {"value": "2099-12-31", "provenance": b5.quote(self_exp, NUM)}})
        self.approved("LD-01", decisions=[ACCEPT_STATUS, {"key": DOC, "action": "accept"}])
        self.b4("LD-03")
        self.assertNotIn(("own_expiry_missing", f"valid_to|{DOC}"),
                         [(i["code"], i["key"]) for i in self.report("LD-03")["items"]])
        self.assertTrue(self.approved("LD-03").changed)


class RetroactiveB5Tests(b5.DataCase):
    def test_override_and_drop_and_refusals(self):
        self.item(extra=(RETRO_COND,))
        self.assertIn(("retroactive_missing", "d2"),
                      [(i["code"], i["key"]) for i in self.report()["items"] if i["severity"] == "block"])
        self.review(decisions=[ACCEPT_STATUS, {"key": "d2", "action": "accept", "note": "x"}])
        self.refused("d2")

        # Same or later applies_from than valid_from -> refused; valid_from unchanged.
        bad_ov = {"key": "d2", "action": "override",
                  "value": {"locators": None, "applies_from": "2099-05-01", "condition": None},
                  "provenance": b5.quote(b5.EFFECT, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS, bad_ov])
        self.refused("applies_from")

        good_ov = {"key": "d2", "action": "override",
                   "value": {"locators": None, "applies_from": "2099-01-01",
                             "condition": "người nghỉ việc trước ngày 01/5/2099"},
                   "provenance": b5.quote(RETRO_COND, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS, good_ov])
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.meta()["valid_from"], "2099-05-01")
        self.assertEqual(self.meta()["retroactive"][0]["applies_from"], "2099-01-01")

    def test_noted_drop_settles_retroactive_missing(self):
        self.item(extra=(RETRO,))
        self.review(decisions=[ACCEPT_STATUS, {"key": "d2", "action": "drop", "note": "không áp dụng hồi tố"}])
        self.assertTrue(self.approve().changed)
        self.assertNotIn("retroactive", self.meta())


class ReschedulesB5Tests(b5.DataCase):
    def test_reschedule_missing_settles_by_add_relations_or_noted_drop_only(self):
        self.item("LD-02", NEW)
        self.approved("LD-02")
        self.item("LD-01", NUM, extra=(RESCHED,))
        key = f"d2|{NEW_DOC}"
        self.assertIn(("reschedule_missing", key),
                      [(i["code"], i["key"]) for i in self.report()["items"] if i["severity"] == "block"])
        for bad in ({"key": key, "action": "accept", "note": "ok"},
                    {"key": key, "action": "drop"},
                    {"key": key, "action": "override", "value": "x", "provenance": b5.human()}):
            self.review(decisions=[ACCEPT_STATUS, bad])
            self.refused(key)

        rel = {"type": "reschedules", "source_doc_id": DOC, "source_locator": "d2", "target_doc_id": NEW_DOC,
               "target_locator": None, "effective_from": "2099-05-01", "new_valid_from": None,
               "new_valid_to": "2099-12-31", "provenance": b5.quote(RESCHED, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS], add_relations=[rel])
        self.assertTrue(self.approve().changed)

    def test_reschedule_missing_noted_drop(self):
        self.item("LD-01", NUM, extra=(RESCHED,))
        self.review(decisions=[ACCEPT_STATUS, {"key": f"d2|{NEW_DOC}", "action": "drop", "note": "không đổi ngày"}])
        self.assertTrue(self.approve().changed)

    def test_link_recorded_reschedules_can_be_dropped_and_rejects_conflicting_dates(self):
        self.item("LD-01", NUM)
        link_quote = f"Quyết định số {ADMIN} kéo dài thời hạn áp dụng Nghị định số {NUM} đến hết ngày 31/12/2099."
        row = {"type": "reschedules", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": DOC,
               "target_locator": None, "effective_from": "2099-06-01", "new_valid_from": None,
               "new_valid_to": "2099-12-31", "provenance": {**b5.human(), "evidence": link_quote}}
        self.approved("LD-01", decisions=[ACCEPT_STATUS], add_relations=[row])
        [stored] = self.lines("relations.jsonl")
        self.assertEqual((stored["type"], stored["new_valid_to"]), ("reschedules", "2099-12-31"))

        # Re-approve LD-01 and drop the linked reschedules row.
        self.b4("LD-01")
        rel_key = f"reschedules|{ADMIN_DOC}#|{DOC}#"
        self.review("LD-01", decisions=[ACCEPT_STATUS, {"key": rel_key, "action": "drop", "note": "đính chính"}])
        self.assertTrue(self.approve("LD-01").changed)
        self.assertEqual(self.lines("relations.jsonl"), [])

    def test_b5_store_rejects_conflicting_reschedule_dates(self):
        from intake.b5_review import ApproveError
        from intake.b5_store import merge_relations

        q1 = f"Quyết định số {ADMIN} kéo dài Nghị định số {NUM} đến hết ngày 31/12/2099."
        q2 = f"Quyết định số {ADMIN} kéo dài Nghị định số {NUM} đến hết ngày 30/06/2100."
        r1 = {"relation_id": "c" * 16, "type": "reschedules", "source_doc_id": ADMIN_DOC, "source_locator": None,
              "target_doc_id": DOC, "target_locator": None, "effective_from": "2099-06-01", "new_valid_from": None,
              "new_valid_to": "2099-12-31", "provenance": {**b5.human(), "evidence": q1}}
        r2 = {**r1, "new_valid_to": "2100-06-30", "provenance": {**b5.human(), "evidence": q2}}
        with self.assertRaisesRegex(ApproveError, "c" * 16):
            merge_relations({"c" * 16: (r1, None)}, set(), [r2])


if __name__ == "__main__":
    unittest.main()
