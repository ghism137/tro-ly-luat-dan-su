"""Independent B4 -> B5 flow tests for T073: `repeal_without_relation` (spec 002 FR-016, data-model §4, §5)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests import fixtures_e2e as e
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NOTE, NUM, VBHN
from tests.fixtures_cli import run_cli
from tests.fixtures_repeal import stored

CODE = "repeal_without_relation"
OLD = "01/2090/NĐ-CP"
OLD_DOC = doc_id_from_number(OLD)
OLD2 = "02/2090/NĐ-CP"
OLD2_DOC = doc_id_from_number(OLD2)
EARLIER = "Nghị định này có hiệu lực kể từ ngày 01 tháng 01 năm 2090."
WHOLE = f"Nghị định số {OLD} hết hiệu lực."
PART = f"Bãi bỏ Điều 1 của Nghị định số {OLD}."
TWO = f"Bãi bỏ Nghị định số {OLD} và Nghị định số {OLD2}."
ORIGINAL = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."


def _rel(target: str = OLD_DOC, source: str = NUM, evidence: str = WHOLE, file_of: str = NUM,
         locator: str | None = None, type_: str = "repeals", source_locator: str = "d2", **changes) -> dict:
    row = b5.relation(type_, source, evidence, file_of, locator=locator, source_locator=source_locator)
    row.update({"target_doc_id": target, **changes})
    return row


class FlowCase(b5.DataCase):
    def old(self, catalog_id: str = "LD-02", number: str = OLD) -> None:
        self.item(catalog_id, number, effect=EARLIER, day="2090-01-01")
        self.approved(catalog_id)

    def keys(self, catalog_id: str = "LD-01") -> list[str]:
        return sorted(i["key"] for i in self.report(catalog_id)["items"] if i["code"] == CODE)

    def decide(self, decisions: list[dict], added: list[dict] | None = None, catalog_id: str = "LD-01") -> None:
        self.review(catalog_id, decisions=[ACCEPT_STATUS, *decisions], add_relations=added or [])


class PositionAndTypeFlowTests(FlowCase):
    def setUp(self):
        super().setUp()
        self.old()

    def test_unplaced_relation_blocked_for_article_repeal_and_fixed_by_add_relations(self):
        self.item(extra=(PART,), lines=(_rel(evidence=PART, locator=None),))
        self.assertEqual(self.keys(), [f"d2|{OLD_DOC}"])
        self.review()
        self.refused(CODE)

        self.decide([{"key": f"repeals|{DOC}#d2|{OLD_DOC}#", "action": "drop"}], [_rel(evidence=PART, locator="d1")])
        self.assertTrue(self.approve().changed)
        [row] = self.lines("relations.jsonl")
        self.assertEqual((row["type"], row["target_locator"]), ("repeals", "d1"))
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_mot_phan")

    def test_placed_relation_blocked_for_whole_doc_repeal(self):
        self.item(extra=(WHOLE,), lines=(_rel(locator="d1"),))
        self.assertEqual(self.keys(), [f"d2|{OLD_DOC}"])
        self.review()
        self.refused(CODE)

    def test_amends_instead_of_repeals_blocked_in_b3_and_in_add_relations(self):
        self.item(extra=(PART,), lines=(_rel(evidence=PART, locator="d1", type_="amends"),))
        self.assertEqual(self.keys(), [f"d2|{OLD_DOC}"])
        self.decide([], [_rel(evidence=PART, locator="d1", type_="amends")])
        self.refused(CODE)


class ReviewAndRejectedLineTests(FlowCase):
    def setUp(self):
        super().setUp()
        self.old()

    def test_b4_rejected_relation_still_blocks_as_repeal_without_relation(self):
        self.item(extra=(WHOLE,), lines=(_rel(evidence="Câu trích không có trong file."),))
        self.assertEqual(self.keys(), [f"d2|{OLD_DOC}"])
        self.decide([{"key": f"repeals|{DOC}#d2|{OLD_DOC}#", "action": "drop"}])
        self.refused(CODE)

    def test_drop_missing_or_empty_note_accept_override_refused(self):
        self.item(extra=(WHOLE,))
        [key] = self.keys()
        proof = b5.human()
        for decision in (
            {"key": key, "action": "drop"},
            {"key": key, "action": "drop", "note": ""},
            {"key": key, "action": "drop", "note": "   \n "},
            {"key": key, "action": "accept"},
            {"key": key, "action": "accept", "note": "lý do"},
            {"key": key, "action": "override", "value": "x", "provenance": proof, "note": "sửa"},
        ):
            with self.subTest(decision=decision):
                self.decide([decision])
                self.refused(CODE)

    def test_bad_add_relations_refused_and_good_mixed_review_passes(self):
        self.old("LD-04", OLD2)
        self.item(extra=(TWO,))
        self.assertEqual(self.keys(), [f"d2|{OLD_DOC}", f"d2|{OLD2_DOC}"])
        self.decide([], [_rel(evidence="Không có trong văn bản.")])
        self.refused("evidence_not_found")
        self.decide([], [_rel(evidence=TWO, locator="d1")])
        self.refused(CODE)

        rel_one = _rel(OLD_DOC, evidence=TWO, provenance=b5.quote(TWO, NUM, method="file_text"))
        self.decide([{"key": f"d2|{OLD2_DOC}", "action": "drop", "note": "chỉ nhắc nhở"}], [rel_one])
        self.assertTrue(self.approve().changed)
        self.assertEqual([(r["target_doc_id"], r["provenance"]["method"]) for r in self.lines("relations.jsonl")],
                         [(OLD_DOC, "file_text")])
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_toan_bo")
        self.assertEqual(self.catalog("LD-04")["status"], "con_hieu_luc")


class VbhnAndReapprovalTests(FlowCase):
    def setUp(self):
        super().setUp()
        self.old()

    def _vbhn_body(self) -> str:
        from tests.fixtures_b4_relations import vbhn_text
        return "\n".join([ORIGINAL, vbhn_text("", "", "[^1]"), "Điều 3. Hiệu lực", WHOLE])

    def _vbhn(self, lines: tuple = (), **changes) -> None:
        foot = b5.relation("amends", NEW, NOTE, VBHN, "d1k1")
        self.item("LD-03", VBHN, doc_type="vbhn", body=self._vbhn_body(), notes={"1": NOTE}, lines=(foot, *lines),
                  proposed={"consolidates": {"value": DOC, "provenance": b5.quote(ORIGINAL, VBHN)},
                            "consolidated_through": {"value": [NEW_DOC], "provenance": b5.quote(ORIGINAL, VBHN)}},
                  **changes)

    def test_vbhn_wrong_source_blocked_even_in_add_relations(self):
        self._vbhn((_rel(source=VBHN, file_of=VBHN, source_locator="d3"),))
        self.assertEqual(self.keys("LD-03"), [f"d3|{OLD_DOC}"])
        self.decide([], [_rel(source=VBHN, file_of=VBHN, source_locator="d3")], catalog_id="LD-03")
        self.refused(CODE, catalog_id="LD-03")

    def test_reapprove_with_new_file_checks_repeal_again_and_drop_removes_old_relation(self):
        self.item(extra=(WHOLE,))
        self.decide([], [_rel()])
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_toan_bo")

        self.item(extra=(WHOLE,), content=b"made-up docx v2")
        self.assertIn(f"d2|{OLD_DOC}", self.keys())
        self.decide([{"key": DOC, "action": "accept"}])
        self.refused(CODE)

        self.decide([{"key": DOC, "action": "accept"}, {"key": f"d2|{OLD_DOC}", "action": "drop", "note": "nhầm"}])
        result = self.approve()
        self.assertTrue(result.changed)
        self.assertEqual(self.lines("relations.jsonl"), [])
        self.assertIn(OLD_DOC, " ".join(result.unconcluded))

    def test_original_and_vbhn_both_stating_repeal_conflict_on_partial_or_date(self):
        self.item(extra=(WHOLE,), lines=(_rel(),))
        self.approved()

        self._vbhn((_rel(file_of=VBHN, source_locator="d3"),))
        self.assertEqual(self.keys("LD-03"), [])
        self.approved("LD-03")
        self.assertEqual(len([r for r in self.lines("relations.jsonl") if r["type"] == "repeals"]), 2)

        self._vbhn((_rel(file_of=VBHN, source_locator="d2", partial=True),))
        self.review("LD-03")
        self.refused("partial khác", catalog_id="LD-03")


class E2eBatchRepealTests(unittest.TestCase):
    def test_e2e_pdf_without_repeal_relation_blocks_until_added(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            e.make_inbox(root)
            today = dt.date(2027, 1, 10)
            for argv in (("b1", e.PDF), ("b2", e.PDF)):
                code, _, err = run_cli(root, *argv, today=today)
                self.assertEqual(code, 0, err)
            e.propose(root, e.PDF)
            (root / "xu_ly" / e.PDF / "proposed.relations.jsonl").write_bytes(b"")
            code, _, err = run_cli(root, "b4", e.PDF, today=today)
            self.assertEqual(code, 1, err)
            report = json.loads((root / "xu_ly" / e.PDF / "report.json").read_text(encoding="utf-8"))
            target_id = e.doc_id(e.NUMBERS[e.A])
            self.assertIn((CODE, "block", f"d2|{target_id}"),
                          [(i["code"], i["severity"], i["key"]) for i in report["items"]])

            review = {
                "id": e.PDF,
                "report_sha256": hashlib.sha256((root / "xu_ly" / e.PDF / "report.json").read_bytes()).hexdigest(),
                "decisions": [e.accept_decision(i["key"], today.isoformat())
                              for i in report["items"] if i["code"] != CODE],
            }
            review_path = root / "xu_ly" / e.PDF / "review.json"
            review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            code, out, err = run_cli(root, "approve", e.PDF, "--by", "m2", today=today)
            self.assertNotEqual(code, 0)
            self.assertIn(CODE, out + err)

            intake = json.loads((root / "xu_ly" / e.PDF / "intake.json").read_text(encoding="utf-8"))
            review["add_relations"] = [{
                "type": "repeals", "source_doc_id": e.doc_id(e.NUMBERS[e.PDF]), "source_locator": "d2",
                "target_doc_id": target_id, "target_locator": None, "effective_from": "2021-06-01",
                "provenance": {"method": "file_text", "evidence": e.REPEAL, "evidence_file": intake["file_name"]},
            }]
            review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
            code, _, err = run_cli(root, "approve", e.PDF, "--by", "m2", today=today)
            self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()
