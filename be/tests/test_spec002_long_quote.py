"""Independent tests for T072: 2000-char `consolidated_through` quote (spec 001 FR-014, spec 002 FR-016)."""

from __future__ import annotations

import json
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_values import unlisted_numbers
from intake.report_md import render_report
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM, VBHN
from tests.test_intake_consolidated_quote import HEAD, ITEM, KEY, Case, sentence

OTHER_1 = "11/2099/NĐ-CP"
OTHER_2 = "12/2099/TT-BTC"


class LengthBoundaryTests(Case):
    """Exact 500/501/2000/2001 boundaries across schemas, B4, B5 and `report.md`."""

    def test_exact_500_char_quote_passes_for_both_consolidated_and_other_fields(self):
        quote = sentence(500, f"{HEAD} {b5.f.TITLE}")
        self.assertEqual(len(quote), 500)
        self.vbhn(quote, title=quote)
        report = self.report(ITEM)
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertEqual(self.entries(KEY), [("agent_value", "warn")])
        self.assertEqual(self.entries("official_title"), [("agent_value", "warn")])
        self.approved(ITEM)
        self.assertEqual(self.stored(), [quote, quote])

    def test_501_chars_fail_for_other_fields_in_schema_b4_and_review(self):
        base = fm.document_meta(
            "10_2099_VBHN-BXX", doc_type="vbhn", is_consolidated=True, consolidates=DOC,
            consolidated_through=[NEW_DOC],
            provenance={"official_number": b5.quote(VBHN, VBHN, "file_text"),
                        "issued_date": b5.quote("2099-03-02", VBHN, "file_text"),
                        "valid_from": b5.quote(sentence(500), VBHN),
                        "status": b5.human(),
                        "consolidated_through": b5.quote(sentence(2000), VBHN)})
        self.assertEqual(validate("document-meta.schema.json", base), [])
        for field in ("valid_from", "official_number", "issued_date"):
            bad_prov = {**base["provenance"], field: b5.quote(sentence(501), VBHN)}
            errors = validate("document-meta.schema.json", {**base, "provenance": bad_prov})
            self.assertTrue(errors, field)
        q501 = sentence(501)
        self.vbhn(q501, title=q501)
        report = self.report(ITEM)
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertTrue(any(i["code"] == "schema" and "official_title" in i["key"] for i in report["items"]))
        self.vbhn(q501)
        self.review(ITEM, [ACCEPT_STATUS, {"key": "consolidates", "action": "override",
                                           "value": DOC, "provenance": b5.quote(q501, VBHN)}])
        self.refused("review.json không đạt schema", ITEM)

    def test_review_override_500_for_other_field_and_501_for_consolidated_through(self):
        q501 = sentence(501, f"{HEAD} {b5.f.TITLE}")
        q500 = q501[:-1]
        self.assertEqual((len(q500), len(q501)), (500, 501))
        self.vbhn(q501, title=q500)
        self.approved(ITEM, [
            ACCEPT_STATUS,
            {"key": "official_title", "action": "override", "value": b5.f.TITLE, "provenance": b5.quote(q500, VBHN)},
            {"key": KEY, "action": "override", "value": [NEW_DOC], "provenance": b5.quote(q501, VBHN)},
        ])
        self.assertEqual(self.stored(), [q501, q501])
        self.assertEqual(self.meta("10_2099_VBHN-BXX")["provenance"]["official_title"]["evidence"], q500)


class NumberAndReportTests(Case):
    """Quoted numbers, case/whitespace variants, `report.md` non-truncation, idempotency."""

    def test_no_warning_when_all_numbers_covered_and_dates_ignored(self):
        quote = f"{HEAD} ngày 01/05/2099 (VBHN số {VBHN} ngày 15/12/2099)."
        self.vbhn(quote)
        report = self.report(ITEM)
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertEqual([i for i in report["items"] if i["key"] == f"{KEY}|quote"], [])

    def test_long_quote_with_multiple_missing_numbers_not_truncated_in_report_md(self):
        head = f"{HEAD}, {OTHER_1} và {OTHER_2}"
        quote = sentence(1950, head)
        self.vbhn(quote)
        report = self.report(ITEM)
        self.assertEqual(validate("report.schema.json", report), [])
        [warn] = [i for i in report["items"] if i["key"] == f"{KEY}|quote"]
        self.assertEqual((warn["code"], warn["severity"]), ("checklist", "warn"))
        self.assertTrue(OTHER_1 in warn["detail"] and OTHER_2 in warn["detail"])
        md = render_report(report)
        self.assertIn(quote, md)
        self.assertNotIn("đã cắt", md.split(quote, 1)[1][:80])

    def test_whitespace_nfd_in_quote_matches_and_case_diff_against_text_is_rejected(self):
        raw_head = f"Văn bản này hợp nhất Nghị\nđịnh\xa0  số   {NUM} và Nghị định số {NEW} cùng {OTHER_1}"
        text_nfd = unicodedata.normalize("NFD", raw_head)
        quote_nfc = unicodedata.normalize(
            "NFC", f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW} cùng {OTHER_1}")
        self.vbhn(quote_nfc)
        path = self.folder(ITEM) / "text.md"
        path.write_text(path.read_text(encoding="utf-8").replace(quote_nfc, text_nfd), encoding="utf-8")
        report = self.b4(ITEM)
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertIn(KEY, report["merged_meta"])
        [warn] = [i for i in report["items"] if i["key"] == f"{KEY}|quote"]
        self.assertIn(OTHER_1, warn["detail"])

        bad_case = quote_nfc.replace("Nghị định", "nghị định", 1)
        prop_path = self.folder(ITEM) / "proposed.meta.json"
        prop = json.loads(prop_path.read_text(encoding="utf-8"))
        prop["fields"][KEY]["provenance"]["evidence"] = bad_case
        prop_path.write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
        self.b4(ITEM)
        self.assertIn(("evidence_not_found", "block"), self.entries(KEY))

    @unittest.expectedFailure  # R7: số hiệu chỉ khác Đ/D (11/2099/ND-CP) chưa được _quoted_doc_ids nhận ra
    def test_d_without_stroke_matches_listed_doc_id(self):
        meta = {"doc_id": "10_2099_VBHN-BXX", "official_number": VBHN, "consolidates": DOC,
                KEY: [NEW_DOC, "11_2099_ND-CP"]}
        proof = {KEY: {"evidence": f"Văn bản {VBHN} hợp nhất {NUM}, {NEW} và 11/2099/ND-CP."}}
        self.assertEqual(unlisted_numbers(meta, proof), [])

    def test_lowercase_omitted_number_still_triggers_warning(self):
        meta = {"doc_id": "10_2099_VBHN-BXX", "official_number": VBHN, "consolidates": DOC, KEY: [NEW_DOC]}
        proof = {KEY: {"evidence": f"Văn bản {VBHN} hợp nhất {NUM}, {NEW} và 11/2099/nđ-cp."}}
        [entry] = unlisted_numbers(meta, proof)
        self.assertIn("11/2099/nđ-cp", entry["detail"])

    def test_rerun_b4_and_b5_same_bytes_and_normal_decree_unchanged(self):
        quote = sentence(1500)
        self.vbhn(quote)
        first_report = (self.folder(ITEM) / "report.json").read_bytes()
        self.b4(ITEM)
        self.assertEqual((self.folder(ITEM) / "report.json").read_bytes(), first_report)
        self.approved(ITEM)
        after_first = self.files()
        self.assertFalse(self.approve(ITEM).changed)
        self.assertEqual(self.files(), after_first)
        self.item("LD-04", "07/2099/NĐ-CP")
        self.approved("LD-04")
        self.assertEqual(self.meta("07_2099_ND-CP")["status"], "con_hieu_luc")


if __name__ == "__main__":
    unittest.main()
