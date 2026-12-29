"""Independent tests for T070: unplaced `amends`/`supplements` (spec 001 FR-017, spec 002 FR-016, R12, R19)."""

from __future__ import annotations

import csv
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_build import build
from ingestion.v2_manifest import load_manifest
from ingestion.v2_report import build_report
from ingestion.v2_split import Options
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM, VBHN
from tests.test_intake_e2e import BatchCase

CODE = "amendment_without_position"
PARTLY = "het_hieu_luc_mot_phan"
SUPP_QUOTE = f"Bổ sung quy định của Nghị định số {NUM}."
AMEND_QUOTE = f"Sửa đổi, bổ sung một số điều của Nghị định số {NUM}."
AMEND_D1 = f"Sửa đổi Điều 1 của Nghị định số {NUM}."


def _docx_bytes(number: str, extra: tuple = (), body: str | None = None, effect: str = b5.EFFECT) -> bytes:
    articles = body or "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", effect, *extra])
    lines = [b5.f.ISSUER, f"Số: {number}", b5.f.DATE_LINE, b5.f.TITLE,
             *([effect] if body else []), articles, b5.f.SIGNER]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


def _read_csv(path: Path) -> list[dict]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


class UnplacedFlowTests(b5.DataCase):
    """B4 -> B5 -> `v2_build` flows not already covered by `test_intake_unplaced.py`."""

    def doc_item(self, catalog_id: str = "LD-01", number: str = NUM, **kw) -> None:
        raw = _docx_bytes(number, kw.get("extra", ()), kw.get("body"), kw.get("effect", b5.EFFECT))
        self.item(catalog_id, number, content=raw, **kw)

    def approve_base(self) -> None:
        self.doc_item()
        self.approved()

    def test_accept_supplements_keeps_target_in_force_and_reports_gap(self):
        self.approve_base()
        row = b5.relation("supplements", NEW, SUPP_QUOTE, NEW, None)
        self.doc_item("LD-02", NEW, extra=(SUPP_QUOTE,), lines=(row,))
        report = self.report("LD-02")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertFalse(any(i["key"] == f"status|{DOC}" for i in report["items"]))
        key = f"supplements|{NEW_DOC}#d1|{DOC}#"
        self.approved("LD-02", [ACCEPT_STATUS, {"key": key, "action": "accept"}])
        self.assertEqual((self.meta()["status"], self.catalog()["status"]), ("con_hieu_luc", "con_hieu_luc"))
        self.assertEqual((self.meta(NEW_DOC)["amends"], self.meta()["amended_by"]), ([DOC], [NEW_DOC]))
        self.assertFalse((self.root / "xu_ly" / "bao_cao_hieu_luc.csv").exists())
        built = build(Options.from_env(), self.root / "van_ban")
        base_chunks = [c for c in built.chunks if c["doc_id"] == DOC]
        self.assertTrue(base_chunks)
        self.assertTrue(all(c["valid_to"] is None and "amended_by_ref" not in c for c in base_chunks))
        ingest = build_report(built, catalog=[], as_of=b5.TODAY, chunks_sha256="0" * 64, options=Options.from_env())
        self.assertEqual(len(ingest["amendment_position_unknown"]), 1)
        self.assertEqual(ingest["amendment_position_unknown"][0]["doc_id"], DOC)

    def test_amends_writes_effect_report_and_updates_catalog_only_target(self):
        self.row("LD-01", NUM)
        row = b5.relation("amends", NEW, AMEND_QUOTE, NEW, None)
        self.item("LD-02", NEW, extra=(AMEND_QUOTE,), lines=(row,))
        report = self.report("LD-02")
        self.assertEqual(validate("report.schema.json", report), [])
        status_items = [i for i in report["items"] if i["key"] == f"status|{DOC}"]
        self.assertEqual(len(status_items), 1)
        self.assertEqual((status_items[0]["severity"], status_items[0]["value"]), ("warn", PARTLY))
        key = f"amends|{NEW_DOC}#d1|{DOC}#"
        self.approved("LD-02", [ACCEPT_STATUS, {"key": key, "action": "accept"}])
        self.assertEqual(self.catalog("LD-01")["status"], PARTLY)
        csv_rows = _read_csv(self.root / "xu_ly" / "bao_cao_hieu_luc.csv")
        self.assertEqual(len(csv_rows), 1)
        self.assertEqual((csv_rows[0]["id"], csv_rows[0]["old_status"], csv_rows[0]["new_status"]),
                         ("LD-01", "con_hieu_luc", PARTLY))
        self.assertFalse(self.approve("LD-02").changed)
        self.assertEqual(len(_read_csv(self.root / "xu_ly" / "bao_cao_hieu_luc.csv")), 1)

    def test_mixed_placed_and_unplaced_relations_on_same_target(self):
        self.approve_base()
        placed = b5.relation("amends", NEW, AMEND_D1, NEW, "d1", effective="2099-05-15", source_locator="d1")
        unplaced = b5.relation("supplements", NEW, SUPP_QUOTE, NEW, None, effective="2099-05-15", source_locator="d2")
        body = "\n".join(["Điều 1. Sửa đổi", AMEND_D1, "Điều 2. Hiệu lực", b5.LATER, SUPP_QUOTE])
        self.doc_item("LD-02", NEW, body=body, lines=(placed, unplaced), effect=b5.LATER, day="2099-05-15")
        report = self.report("LD-02")
        self.assertEqual(validate("report.schema.json", report), [])
        blocked = [i for i in report["items"] if i["code"] == CODE]
        self.assertEqual([i["key"] for i in blocked], [f"supplements|{NEW_DOC}#d2|{DOC}#"])
        self.approved("LD-02", [ACCEPT_STATUS, {"key": blocked[0]["key"], "action": "accept"}])
        built = build(Options.from_env(), self.root / "van_ban")
        by_cid = {c["chunk_id"]: c for c in built.chunks if c["doc_id"] == DOC}
        self.assertEqual(by_cid[f"{DOC}#d1"]["valid_to"], "2099-05-14")
        self.assertEqual(by_cid[f"{DOC}#d1"]["amended_by_ref"], [report["relations"][0]["relation_id"]
                         if report["relations"][0]["target_locator"] == "d1" else report["relations"][1]["relation_id"]])
        self.assertIsNone(by_cid[f"{DOC}#d2"]["valid_to"])
        self.assertNotIn("amended_by_ref", by_cid[f"{DOC}#d2"])
        ingest = build_report(built, catalog=[], as_of=b5.TODAY, chunks_sha256="0" * 64, options=Options.from_env())
        self.assertEqual(ingest["warning_counts"]["amendment_position_unknown"], 1)

    def test_whole_replaces_and_repeals_not_blocked_and_date_all_chunks(self):
        self.approve_base()
        self.newer()
        report = self.report("LD-02")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertFalse(any(i["code"] == CODE for i in report["items"]))
        self.approved("LD-02")
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), ("het_hieu_luc_toan_bo", "2099-05-14"))
        built = build(Options.from_env(), self.root / "van_ban")
        base_chunks = [c for c in built.chunks if c["doc_id"] == DOC]
        self.assertTrue(all(c["valid_to"] == "2099-05-14" and c.get("amended_by_ref") for c in base_chunks))
        ingest = build_report(built, catalog=[], as_of=b5.TODAY, chunks_sha256="0" * 64, options=Options.from_env())
        self.assertEqual(ingest["amendment_position_unknown"], [])

    def test_empty_or_whitespace_locator_rejected_in_b4_b5_and_manifest(self):
        self.approve_base()
        for bad in ("", "   "):
            with self.subTest(bad=repr(bad)):
                rel = b5.relation("amends", NEW, AMEND_QUOTE, NEW, bad)
                self.item("LD-02", NEW, extra=(AMEND_QUOTE,), lines=(rel,))
                report = self.report("LD-02")
                self.assertEqual(validate("report.schema.json", report), [])
                self.assertTrue(any(i["code"] == "schema" and i["severity"] == "block" for i in report["items"]))
                self.assertEqual(report["relations"], [])
        good = b5.relation("amends", NEW, AMEND_QUOTE, NEW, None)
        self.item("LD-02", NEW, extra=(AMEND_QUOTE,), lines=(good,))
        key = f"amends|{NEW_DOC}#d1|{DOC}#"
        for bad in ("", "   "):
            self.review("LD-02", [ACCEPT_STATUS, {"key": key, "action": "override",
                                  "value": {"target_locator": bad}, "provenance": b5.quote(AMEND_QUOTE, NEW)}])
            self.refused("schema", catalog_id="LD-02")
        bad_rel = fm.relation(target_locator="   ")
        fm.write_jsonl(self.root / "van_ban" / "relations.jsonl", [bad_rel])
        loaded = load_manifest(self.root / "van_ban")
        self.assertEqual(len(loaded.blocked), 1)
        self.assertEqual(loaded.relations, [])

    def test_nonexistent_locator_in_vbhn_blocks_and_in_other_doc_warns_at_ingest(self):
        self.approve_base()
        bad_note = b5.relation("amends", NEW, b5.NOTE, VBHN, "d99k1")
        self.consolidated(lines=(bad_note,))
        report = self.report("LD-03")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertTrue(any(i["code"] == "value_mismatch" and "d99k1" in i["detail"] for i in report["items"]))
        unplaced = b5.relation("amends", NEW, AMEND_QUOTE, NEW, None)
        self.doc_item("LD-02", NEW, extra=(AMEND_QUOTE,), lines=(unplaced,))
        key = f"amends|{NEW_DOC}#d1|{DOC}#"
        self.approved("LD-02", [ACCEPT_STATUS, {
            "key": key, "action": "override", "value": {"target_locator": "d99k1"},
            "provenance": b5.quote(AMEND_QUOTE, NEW, "file_text")}])
        built = build(Options.from_env(), self.root / "van_ban")
        self.assertIn("relation_target_not_found", [w["code"] for w in built.warnings])
        self.assertTrue(all(c["valid_to"] is None for c in built.chunks if c["doc_id"] == DOC))

    def test_override_with_valid_locator_dates_target_chunk(self):
        self.approve_base()
        unplaced = b5.relation("amends", NEW, AMEND_D1, NEW, None, effective="2099-05-15")
        self.doc_item("LD-02", NEW, extra=(AMEND_D1,), lines=(unplaced,), effect=b5.LATER, day="2099-05-15")
        key = f"amends|{NEW_DOC}#d1|{DOC}#"
        self.approved("LD-02", [ACCEPT_STATUS, {
            "key": key, "action": "override", "value": {"target_locator": "d1"},
            "provenance": b5.quote(AMEND_D1, NEW, "file_text")}])
        built = build(Options.from_env(), self.root / "van_ban")
        by_cid = {c["chunk_id"]: c for c in built.chunks if c["doc_id"] == DOC}
        self.assertEqual(by_cid[f"{DOC}#d1"]["valid_to"], "2099-05-14")
        self.assertTrue(by_cid[f"{DOC}#d1"]["amended_by_ref"])
        self.assertIsNone(by_cid[f"{DOC}#d2"]["valid_to"])
        ingest = build_report(built, catalog=[], as_of=b5.TODAY, chunks_sha256="0" * 64, options=Options.from_env())
        self.assertEqual(ingest["amendment_position_unknown"], [])


class UnplacedCliIdempotencyTests(BatchCase):
    """End-to-end CLI & byte-identical rerun using `fixtures_e2e` and `fixtures_cli`."""

    def test_cli_rerun_same_bytes_and_normal_batch_unchanged(self):
        self.b3()
        self.cli("b4", "--all")
        normal_chunks_a = self.work(e.DECREE, "report.json")
        self.cli("b4", e.DECREE)
        self.assertEqual(self.work(e.DECREE, "report.json"), normal_chunks_a)
        rel_path = self.root / "xu_ly" / e.PDF / "proposed.relations.jsonl"
        extra = json.dumps({
            "type": "amends", "source_doc_id": e.doc_id(e.NUMBERS[e.PDF]), "source_locator": "d2",
            "target_doc_id": e.doc_id(e.NUMBERS[e.A]), "target_locator": None, "effective_from": "2021-06-01",
            "provenance": {"method": "agent", "evidence": e.REPEAL,
                           "evidence_file": self.work(e.PDF, "intake.json")["file_name"], "agent": "sonnet"},
        }, ensure_ascii=False)
        rel_path.write_text(rel_path.read_text(encoding="utf-8") + extra + "\n", encoding="utf-8")
        self.cli("b4", e.PDF)
        first_bytes = (self.root / "xu_ly" / e.PDF / "report.json").read_bytes()
        self.assertEqual(validate("report.schema.json", json.loads(first_bytes.decode("utf-8"))), [])
        self.cli("b4", e.PDF)
        self.assertEqual((self.root / "xu_ly" / e.PDF / "report.json").read_bytes(), first_bytes)
        self.assertEqual(self.decide(e.PDF)[0], 0)
        after_first = self.files("van_ban")
        self.assertEqual(self.cli("approve", e.PDF, "--by", "m2")[0], 0)
        self.assertEqual(self.files("van_ban"), after_first)


if __name__ == "__main__":
    unittest.main()
