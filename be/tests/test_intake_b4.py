import json
import tempfile
import unittest
from pathlib import Path

from intake.b4_check import build_report, check_fields
from intake.b4_run import run_b4
from tests.fixtures_b4 import (DATE_LINE, EFFECT, EXCEPTION, NAME, NUMBER, TEXT, TITLE, TODAY, URL, codes, inputs,
                               intake, node, proposed, quote, report, row, structure)

BLOCK, WARN = "block", "warn"


class MergeTests(unittest.TestCase):
    def test_clean_item_waits_only_for_the_status(self):
        out = report()
        self.assertEqual({(i["key"], i["code"]) for i in out["items"] if i["severity"] == BLOCK},
                         {("status", "status_unconfirmed")})
        meta = out["merged_meta"]
        self.assertEqual((meta["valid_from"], meta["source_site"], meta["source_tier"], meta["groups"]),
                         ("2099-05-01", "vbpl", 1, ["LD1", "LD2"]))
        self.assertEqual((meta["is_consolidated"], meta["parent_doc_id"], meta["valid_to"]), (False, None, None))
        self.assertNotIn("verified_by", meta)
        self.assertNotIn("status", meta["provenance"])
        self.assertIn(("agent_value", WARN), codes(out, "valid_from"))

    def test_missing_snapshot_blocks_with_the_link_to_open(self):
        out = report()
        [entry] = [i for i in out["items"] if i["code"] == "status_unconfirmed"]
        self.assertEqual((entry["severity"], entry["source_url"]), (BLOCK, URL))
        self.assertFalse(out["passed"])

    def test_unknown_status_does_not_block(self):
        for value in ("chua_xac_dinh", ""):
            out = report(catalog_row=row(status=value))
            self.assertTrue(out["passed"], out["items"])
            self.assertEqual(out["merged_meta"]["status"], "chua_xac_dinh")

    def assert_dropped(self, out, key, code):
        self.assertNotIn(key, out["merged_meta"])
        self.assertNotIn(key, out["merged_meta"]["provenance"])
        self.assertIn((code, BLOCK), codes(out, key))
        self.assertIn(("missing_required", BLOCK), codes(out, key))
        self.assertFalse(out["passed"])

    def test_scenario_3_quote_not_in_the_file_drops_the_value(self):
        bad = {"value": "2099-05-01", "provenance": quote("Nghị định này có hiệu lực từ ngày 01/5/2099.")}
        out = report(proposed=proposed({"valid_from": bad}), catalog_row=row(status="chua_xac_dinh"))
        self.assert_dropped(out, "valid_from", "evidence_not_found")

    def test_quote_naming_another_file_drops_the_value(self):
        bad = {"value": "2099-05-01", "provenance": quote(EFFECT, file="khac.docx")}
        self.assert_dropped(report(proposed=proposed({"valid_from": bad})), "valid_from", "evidence_not_found")

    def test_value_not_read_from_the_quote_is_dropped(self):
        for value, evidence in (("2099-05-02", EFFECT), ("2099-03-02", DATE_LINE)):
            bad = {"value": value, "provenance": quote(evidence)}
            self.assert_dropped(report(proposed=proposed({"valid_from": bad})), "valid_from", "value_mismatch")

    def test_effect_from_the_signing_date_takes_the_issued_date(self):  # FR-016 item 13
        line = "Nghị định này có hiệu lực kể từ ngày ký."
        entry = {"value": "2099-03-02", "provenance": quote(line)}
        out = report(text=TEXT + "\n" + line, proposed=proposed({"valid_from": entry}))
        self.assertEqual(out["merged_meta"]["valid_from"], "2099-03-02")
        self.assertEqual(out["merged_meta"]["provenance"]["valid_from"]["evidence"], line)
        self.assertNotIn(("value_mismatch", BLOCK), codes(out, "valid_from"))
        self.assertNotIn(("missing_required", BLOCK), codes(out, "valid_from"))

    def test_issued_date_uses_any_date_of_the_line(self):
        bad = {"value": "2099-03-03", "provenance": quote(DATE_LINE, "file_text")}
        self.assert_dropped(report(structure=structure({"issued_date": bad})), "issued_date", "value_mismatch")

    def test_agent_cannot_claim_another_method(self):
        for proof in (quote(EFFECT, "file_text"),
                      {"method": "human", "source_url": URL, "checked_at": "2099-05-01"}, None):
            entry = {"value": "2099-05-01", **({"provenance": proof} if proof else {})}
            out = report(proposed=proposed({"valid_from": entry}))
            self.assertNotIn("valid_from", out["merged_meta"])
            self.assertFalse(out["passed"])

    def test_outer_space_is_refused(self):
        entry = {"value": TITLE + "\n", "provenance": quote(TITLE)}
        self.assert_dropped(report(proposed=proposed({"official_title": entry})), "official_title", "schema")
        out = report(catalog_row=row(source_url=URL + " "))
        self.assertNotIn("source_url", out["merged_meta"])
        self.assertIn(("schema", BLOCK), codes(out, "source_url"))

    def test_invalid_proposal_is_not_used(self):
        out = report(proposed=proposed(extra="x"))
        self.assertNotIn("official_title", out["merged_meta"])
        self.assertIn("schema", {i["code"] for i in out["items"]})
        self.assertIn(("missing_required", BLOCK), codes(out, "official_title"))

    def test_proposal_of_another_document_is_stale(self):
        out = report(proposed=proposed(doc_id="06_2099_ND-CP"))
        self.assertIn(("stale_input", BLOCK), codes(out, "proposed.meta.json"))
        self.assertNotIn("valid_from", out["merged_meta"])

    def test_stopped_step_is_not_checked(self):
        with self.assertRaises(ValueError):
            report(intake=intake(stopped={"code": "ocr", "detail": "x"}))

    def test_scenario_4_number_differs_from_catalog(self):
        out = report(catalog_row=row(official_number="06/2099/NĐ-CP"))
        [entry] = [i for i in out["items"] if i["code"] == "catalog_mismatch"]
        self.assertEqual((entry["severity"], entry["value"], entry["catalog_value"]),
                         (BLOCK, NUMBER, "06/2099/NĐ-CP"))
        self.assertIn("Lệch danh mục", entry["detail"])

    def test_agent_doc_type_and_conflicts_warn(self):
        entry = {"value": "thong_tu", "provenance": quote(TITLE)}
        out = report(proposed=proposed({"doc_type": entry}, conflicts=[{"field": "valid_from", "detail": "lệch"}]))
        self.assertEqual(out["merged_meta"]["doc_type"], "nghi_dinh")
        self.assertIn(("doc_type_mismatch", WARN), codes(out, "doc_type"))
        self.assertIn(("agent_conflict", WARN), codes(out, "valid_from"))

    def test_consolidated_numbers_must_stand_in_the_quote(self):
        good = {"value": "01_2099_ND-CP", "provenance": quote("hợp nhất Nghị định số 01/2099/NĐ-CP")}
        bad = {"value": ["02_2099_ND-CP"], "provenance": quote("hợp nhất Nghị định số 01/2099/NĐ-CP")}
        out = report(intake=intake(doc_type="vbhn"), text=TEXT + "\nhợp nhất Nghị định số 01/2099/NĐ-CP",
                     proposed=proposed({"consolidates": good, "consolidated_through": bad}))
        self.assertEqual(out["merged_meta"]["consolidates"], "01_2099_ND-CP")
        self.assert_dropped(out, "consolidated_through", "value_mismatch")

    def test_signers_missing_warns_only(self):
        fields = structure()["fields"]
        del fields["signers"]
        out = report(structure=structure(fields=None) | {"fields": fields}, catalog_row=row(status="chua_xac_dinh"))
        self.assertIn(("signer_missing", WARN), codes(out, "signers"))
        self.assertTrue(out["passed"])

    def test_files_b1_did_not_use_are_shown(self):
        received = [{"inbox_name": "LD/LD-01.docx", "sha256": "0" * 64, "role": "text"},
                    {"inbox_name": "LD/LD-01_pl01.pdf", "sha256": "1" * 64, "role": "ignored"},
                    {"inbox_name": "LD/LD-01 (1).docx", "sha256": "0" * 64, "role": "ignored",
                     "duplicate_of": "LD/LD-01.docx"}]
        out = report(intake=intake(received=received), catalog_row=row(status="chua_xac_dinh"))
        [entry] = [i for i in out["items"] if i["code"] == "checklist"]
        self.assertEqual((entry["kind"], entry["key"], entry["severity"]), ("document", "file|LD/LD-01_pl01.pdf", WARN))
        self.assertTrue(out["passed"])

    def test_structure_errors_block_with_a_matchable_key(self):
        error = {"code": "image_not_read", "detail": "d1"}
        out = report(structure=structure(errors=[error], issues=[{"code": "pdf_table_raw", "detail": "d2"}]),
                     catalog_row=row(status="chua_xac_dinh"))
        [entry] = [i for i in out["items"] if i["code"] == "structure_error"]
        self.assertEqual((entry["kind"], entry["key"], entry["severity"]), ("document", "image_not_read|d1", BLOCK))
        self.assertIn(("checklist", WARN), codes(out))
        self.assertFalse(out["passed"])

    def test_b2_notes_on_fields_reach_the_report_in_its_words(self):
        codes_of_b2 = ("field_blank_in_text", "field_ambiguous", "number_unreadable", "field_unproven")
        issues = [{"code": code, "detail": f"issued_date: ghi chú mẫu {code}"} for code in codes_of_b2]
        out = report(structure=structure(issues=[*issues, {"code": "appendix_order", "detail": "khác"}]),
                     catalog_row=row(status="chua_xac_dinh"))
        found = [i for i in out["items"] if i["code"] == "checklist"]
        self.assertEqual({(i["detail"], i["severity"], i["kind"]) for i in found},
                         {(issue["detail"], WARN, "document") for issue in issues})
        self.assertEqual(len({i["key"] for i in found}), len(issues))
        self.assertTrue(out["passed"])

    def test_approved_document_is_a_duplicate(self):
        out = report(catalog_rows=(row(id="LD-02", download_status="da_duyet"),))
        self.assertIn(("duplicate_document", WARN), codes(out))


class ExceptionTests(unittest.TestCase):
    def entry(self, locators=("d1",), day="2099-07-01", evidence=EXCEPTION):
        return {"value": [{"locators": list(locators), "valid_from": day, "provenance": quote(evidence)}]}

    def test_proven_exception_is_kept(self):
        out = report(proposed=proposed({"effective_exceptions": self.entry()}))
        self.assertEqual(out["merged_meta"]["effective_exceptions"][0]["locators"], ["d1"])
        self.assertIn(("agent_value", WARN), codes(out, "effective_exceptions[0]"))

    def test_bad_locator_date_or_quote_is_dropped(self):
        for entry, code in ((self.entry(locators=("d9",)), "value_mismatch"),
                            (self.entry(day="2099-08-01"), "value_mismatch"),
                            (self.entry(evidence="Điều 1 có hiệu lực ngày khác."), "evidence_not_found")):
            out = report(proposed=proposed({"effective_exceptions": entry}))
            self.assertNotIn("effective_exceptions", out["merged_meta"])
            self.assertIn((code, BLOCK), codes(out, "effective_exceptions[0]"))


class PrecedentTests(unittest.TestCase):
    def test_holding_quote_must_stand_in_its_sections(self):
        text = TEXT + "\nKhái quát: tình tiết mẫu quyết định"
        start = text.index("Khái quát")
        nodes = [node("al-khai-quat", "muc", start, len(text))]
        entries = [{"yeu_to": "a", "evidence": "tình tiết mẫu quyết định"}, {"yeu_to": "b", "evidence": EFFECT}]
        out = report(text=text, intake=intake(doc_type="an_le"), structure=structure(nodes=nodes),
                     proposed=proposed({"yeu_to_quyet_dinh": {"value": entries}}))
        self.assertEqual(out["merged_meta"]["precedent"]["yeu_to_quyet_dinh"], entries[:1])
        self.assertIn(("evidence_not_found", BLOCK), codes(out, "yeu_to_quyet_dinh[1]"))


class ReportTests(unittest.TestCase):
    def test_relation_items_count_in_passed(self):
        ready = inputs(catalog_row=row(status="chua_xac_dinh"))
        extra = {"kind": "relation", "key": "amends|a|b", "code": "unknown_target", "severity": BLOCK, "detail": "x"}
        self.assertTrue(build_report(ready)["passed"])
        out = build_report(ready, relation_items=[extra], check=check_fields(ready))
        self.assertFalse(out["passed"])
        self.assertIn(extra, out["items"])

    def test_files_in_report_out_same_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "LD-01"
            folder.mkdir()
            for name, value in (("intake.json", intake()), ("structure.json", structure()),
                                ("proposed.meta.json", proposed())):
                (folder / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
            (folder / "text.md").write_bytes(TEXT.encode("utf-8"))
            catalog, relations = Path(tmp) / "catalog.csv", Path(tmp) / "relations.jsonl"
            cells = row()
            catalog.write_text("\ufeff" + ",".join(cells) + "\n" + ",".join(cells.values()) + "\n", encoding="utf-8")
            first = run_b4(folder, catalog, relations, today=TODAY)
            written = (folder / "report.json").read_bytes()
            run_b4(folder, catalog, relations, today=TODAY)
            self.assertEqual((folder / "report.json").read_bytes(), written)
            (folder / "text.md").write_bytes((TEXT + "\nthêm").encode("utf-8"))
            self.assertNotEqual(run_b4(folder, catalog, relations, today=TODAY)["inputs_sha256"],
                                first["inputs_sha256"])
            self.assertEqual(first["merged_meta"]["file_name"], NAME)


if __name__ == "__main__":
    unittest.main()
