"""Independent B4 -> B5 flow tests for T078: expiry exceptions, own expiry and suspension (spec 002 FR-016)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.ids import doc_id_from_number
from intake.schemas import validate
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NOTE as AMEND_NOTE, NUM, VBHN

EXC = "expiry_with_exception"
OWN = "own_expiry_missing"
SUSP = "suspension"
REPEAL = "repeal_without_relation"
OLD = "09/2098/NĐ-CP"
OLD_DOC = doc_id_from_number(OLD)
PAGE = "05_2099_ND-CP__thu__nguon.html"
NOTE = "Điều 5 vẫn áp dụng cho hồ sơ nộp trước ngày 01/3/2100"
SELF = "Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100."
BOTH = "Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100, trừ trường hợp quy định tại Điều 5."
REPEAL_EXC = f"Nghị định số {OLD} hết hiệu lực kể từ ngày 01 tháng 5 năm 2099, trừ trường hợp quy định tại Điều 5."
LAST_DAY = "2100-02-28"


def _quote(evidence: str = SELF) -> dict:
    return b5.quote(evidence, NUM, "file_text")


def _override(value: str = LAST_DAY, evidence: str = SELF) -> dict:
    return {"key": "valid_to", "action": "override", "value": value, "provenance": _quote(evidence)}


class ExpiryFlowCase(b5.DataCase):
    def blocks(self, catalog_id: str = "LD-01") -> set[tuple]:
        return {(i["code"], i["key"]) for i in self.report(catalog_id)["items"] if i["severity"] == "block"}

    def decide(self, *decisions: dict, added: list[dict] | None = None, catalog_id: str = "LD-01") -> None:
        self.review(catalog_id, decisions=[ACCEPT_STATUS, *decisions], add_relations=added or [])

    def set_conflicts(self, conflicts: list[dict], catalog_id: str = "LD-01") -> None:
        path = self.folder(catalog_id) / "proposed.meta.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["conflicts"] = conflicts
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        self.b4(catalog_id)


class ExceptionAndOwnExpiryFlowTests(ExpiryFlowCase):
    def test_exception_only_accept_with_non_empty_note_writes_nothing_on_refusal(self):
        sentence = f"Bãi bỏ Nghị định số {OLD}, trừ Điều 5."
        self.item(extra=(sentence,), lines=(b5.relation("repeals", NUM, sentence, NUM, target_doc_id=OLD_DOC),))
        self.assertEqual(self.blocks(), {(EXC, "d2"), ("status_unconfirmed", "status")})
        for bad in (
            {"key": "d2", "action": "accept"},
            {"key": "d2", "action": "accept", "note": ""},
            {"key": "d2", "action": "accept", "note": NOTE},
            {"key": "d2", "action": "drop"},
            {"key": "d2", "action": "override", "value": "x", "provenance": b5.human(), "note": NOTE},
        ):
            with self.subTest(bad=bad):
                self.decide(bad)
                self.refused("d2")

        self.decide({"key": "d2", "action": "drop", "note": NOTE})
        self.assertTrue(self.approve().changed)
        snap = self.files()
        self.assertFalse(self.approve().changed)
        self.assertEqual(self.files(), snap)

    def test_own_expiry_whitespace_note_and_bad_override_refused(self):
        self.item(extra=(SELF,))
        self.assertEqual(self.blocks(), {(OWN, "valid_to"), ("status_unconfirmed", "status")})
        for bad in (
            {"key": "valid_to", "action": "accept", "note": NOTE},
            {"key": "valid_to", "action": "drop", "note": ""},
            {"key": "valid_to", "action": "drop", "note": "  \t\n "},
            {"key": "valid_to", "action": "override", "value": "2100-02-28", "provenance": _quote("Không có.")},
            {"key": "valid_to", "action": "override", "value": "2100-03-01", "provenance": _quote()},
        ):
            with self.subTest(bad=bad):
                self.decide(bad)
                self.refused("valid_to|evidence_not_found|value_mismatch")

        self.decide(_override())
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.meta()["valid_to"], LAST_DAY)
        self.assertEqual(self.meta()["provenance"]["valid_to"], _quote())

    def test_own_expiry_and_missing_required_together_need_override(self):
        self.item(extra=(SELF,), row={"status": "het_hieu_luc_toan_bo"})
        found = [(i["code"], i["key"]) for i in self.report()["items"] if i["key"] == "valid_to"]
        self.assertEqual(sorted(found), [("missing_required", "valid_to"), (OWN, "valid_to")])
        self.decide({"key": "valid_to", "action": "drop", "note": "không phải văn bản này"})
        self.refused("missing_required")

        self.decide(_override())
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.meta()["valid_to"], LAST_DAY)

    def test_valid_to_already_set_by_source_page_or_relation_skips_own_expiry(self):
        html = ("<html><body><p>Tình trạng hiệu lực: Hết hiệu lực toàn bộ</p>"
                "<p>Ngày hết hiệu lực: 28/02/2100</p></body></html>")
        self.item(extra=(SELF,), snapshots={PAGE: html}, row={"status": "het_hieu_luc_toan_bo"})
        self.assertEqual(self.blocks(), set())
        self.assertTrue(self.approved(decisions=[]).changed)
        self.assertEqual(self.meta()["valid_to"], LAST_DAY)

        self.setUp()
        self.item("LD-01", NUM, extra=(SELF,))
        self.newer()
        self.approved("LD-02")
        self.b4("LD-01")
        self.assertNotIn((OWN, "valid_to"), self.blocks("LD-01"))
        self.assertTrue(self.approved("LD-01", decisions=[]).changed)
        self.assertEqual(self.meta()["valid_to"], "2099-05-14")


class CombinedCodesAndRepealFlowTests(ExpiryFlowCase):
    def test_document_with_all_three_new_codes_partial_refused_full_idempotent(self):
        self.item(extra=(BOTH,), check=False)
        self.set_conflicts([{"field": "suspends", "detail": "Ngưng hiệu lực Điều 1", "evidence": [f.quote(f.EFFECT)]}])
        self.assertEqual(validate("report.schema.json", self.report()), [])
        self.assertEqual(self.blocks(), {(SUSP, "suspends"), (EXC, "d2"), (OWN, "valid_to"),
                                         ("status_unconfirmed", "status")})
        drop_susp = {"key": "suspends", "action": "drop", "note": "chỉ nêu trình tự ngưng"}
        ov_exc = {"key": "d2", "action": "override",
                  "value": {"locators": None, "condition": "trừ trường hợp quy định tại Điều 5", "until": None},
                  "provenance": _quote(BOTH)}
        ov_own = _override(evidence=BOTH)

        for subset in ((drop_susp, ov_exc), (drop_susp, ov_own), (ov_exc, ov_own)):
            with self.subTest(subset=[d["key"] for d in subset]):
                self.decide(*subset)
                self.refused("block")

        self.decide(drop_susp, ov_exc, ov_own)
        self.assertTrue(self.approve().changed)
        after = self.files()
        self.assertFalse(self.approve().changed)
        self.assertEqual(self.files(), after)

        other = ExpiryFlowCase()
        other.setUp()
        try:
            other.item(extra=(BOTH,), check=False)
            other.set_conflicts([{"field": "suspends", "detail": "Ngưng hiệu lực Điều 1",
                                  "evidence": [f.quote(f.EFFECT)]}])
            other.decide(drop_susp, ov_exc, ov_own)
            self.assertTrue(other.approve().changed)
            for rel_path in (f"van_ban/lao_dong/nghi_dinh/{b5.file_name(NUM)}.meta.json", "van_ban/manifest.jsonl"):
                self.assertEqual(other.files()[rel_path], after[rel_path])
        finally:
            other.doCleanups()

    def test_saved_page_suspension_blocks_even_when_expiry_and_own_settled(self):
        html = "<html><body><p>Tình trạng hiệu lực: Tạm đình chỉ việc thi hành</p></body></html>"
        self.item(extra=(BOTH,), snapshots={PAGE: html})
        self.assertEqual(self.blocks(), {(SUSP, "status"), (EXC, "d2"), (OWN, "valid_to")})
        for action in ("accept", "drop", "override"):
            extra = ({"value": "con_hieu_luc", "provenance": b5.human(), "note": NOTE}
                     if action == "override" else {"note": NOTE})
            with self.subTest(action=action):
                self.review(decisions=[{"key": "status", "action": action, **extra},
                                       {"key": "d2", "action": "override", "value": {
                                           "locators": None, "condition": "trừ trường hợp quy định tại Điều 5",
                                           "until": None}, "provenance": _quote(BOTH)},
                                       _override(evidence=BOTH)])
                self.refused(SUSP)

    def test_same_sentence_repeal_without_relation_and_exception_flow(self):
        self.item("LD-02", OLD, effect="Nghị định này có hiệu lực kể từ ngày 01 tháng 01 năm 2090.", day="2090-01-01")
        self.approved("LD-02")

        self.item("LD-01", NUM, extra=(REPEAL_EXC,))
        self.assertEqual(self.blocks(), {(REPEAL, f"d2|{OLD_DOC}"), (EXC, "d2"), ("status_unconfirmed", "status")})
        rel = b5.relation("repeals", NUM, REPEAL_EXC, NUM, target_doc_id=OLD_DOC, source_locator="d2")

        self.decide({"key": "d2", "action": "accept", "note": NOTE})
        self.refused("d2")
        self.decide({"key": "d2", "action": "drop", "note": NOTE})
        self.refused(REPEAL)
        self.decide(added=[rel])
        self.refused("d2")

        rel_with_exc = {**rel, "exceptions": [{"locators": None, "condition": "trừ trường hợp quy định tại Điều 5",
                                               "until": None, "provenance": _quote(REPEAL_EXC)}]}
        self.decide(added=[rel_with_exc])
        self.assertTrue(self.approve().changed)
        [saved] = self.lines("relations.jsonl")
        self.assertEqual((saved["type"], saved["target_doc_id"], saved["effective_from"]),
                         ("repeals", OLD_DOC, "2099-05-01"))
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_toan_bo")

    def test_vbhn_with_exception_and_own_expiry_flow(self):
        original = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."
        body = "\n".join([original, vbhn_text("", "", "[^1]"), "Điều 2. Hiệu lực", BOTH])
        foot = b5.relation("amends", NEW, AMEND_NOTE, VBHN, "d1k1")
        self.item("LD-03", VBHN, doc_type="vbhn", body=body, notes={"1": AMEND_NOTE}, lines=(foot,),
                  proposed={"consolidates": {"value": DOC, "provenance": b5.quote(original, VBHN)},
                            "consolidated_through": {"value": [NEW_DOC], "provenance": b5.quote(original, VBHN)}})
        self.assertEqual(self.blocks("LD-03"), {(EXC, "d2"), (OWN, "valid_to"), ("status_unconfirmed", "status")})
        self.decide({"key": "d2", "action": "override",
                     "value": {"locators": None, "condition": "trừ trường hợp quy định tại Điều 5", "until": None},
                     "provenance": b5.quote(BOTH, VBHN, "file_text")},
                    {"key": "valid_to", "action": "override", "value": LAST_DAY,
                     "provenance": b5.quote(BOTH, VBHN, "file_text")},
                    catalog_id="LD-03")
        self.assertTrue(self.approve("LD-03").changed)
        self.assertEqual(self.meta(doc_id_from_number(VBHN))["valid_to"], LAST_DAY)
        snap = self.files()
        self.assertFalse(self.approve("LD-03").changed)
        self.assertEqual(self.files(), snap)


if __name__ == "__main__":
    unittest.main()
