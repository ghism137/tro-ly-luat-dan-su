"""T080: effective date from signing/issue date phrases (spec 002 FR-016 item 13, spec 001 FR-014, FR-015).

All sentences, numbers, and names are invented.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.evidence import from_signing_date
from intake.structure import parse_document
from tests.fixtures_b4 import DATE_LINE, ISSUER, NUMBER, NUMBER_LINE, SIGNER, TITLE, codes, intake, proposed, quote
from tests.fixtures_b4 import report, row, structure


def _doc(*body_lines: str, header: str = "NGHỊ ĐỊNH", doc_type: str = "nghi_dinh",
         issued: dict | None | bool = None, valid_from_prop: dict | None = None) -> dict:
    text = "\n".join([ISSUER, NUMBER_LINE, DATE_LINE, header, TITLE, *body_lines, SIGNER])
    parsed = parse_document(text, "standard")
    fields = structure()["fields"]
    if issued is False:
        fields.pop("issued_date", None)
    elif issued is not None:
        fields["issued_date"] = issued
    tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges)
    tree["fields"] = fields
    prop_fields = {"official_title": {"value": TITLE, "provenance": quote(TITLE)},
                   "short_name": {"value": "Văn bản thử 2099", "provenance": quote(TITLE)}}
    if valid_from_prop is not None:
        prop_fields["valid_from"] = valid_from_prop
    return report(
        intake=intake(doc_type=doc_type),
        structure=tree,
        text=text,
        proposed=proposed(prop_fields) | {"fields": prop_fields},
        catalog_row=row(status="chua_xac_dinh"),
    )


class SigningPhraseTests(unittest.TestCase):
    def test_three_valid_wordings_fill_valid_from_without_proposal(self):
        cases = (
            ("nghi_dinh", "NGHỊ ĐỊNH", "Nghị định này có hiệu lực kể từ ngày ký."),
            ("thong_tu", "THÔNG TƯ", "Thông tư này có hiệu lực thi hành kể từ ngày ký ban hành."),
            ("quyet_dinh_ttg", "QUYẾT ĐỊNH", "Quyết định này có hiệu lực kể từ ngày ban hành."),
            ("luat", "LUẬT", "Luật này có hiệu lực thi hành kể từ ngày ban hành."),
            ("bo_luat", "BỘ LUẬT", "Bộ luật này có hiệu lực kể từ ngày ký."),
            ("nghi_quyet_qh", "NGHỊ QUYẾT", "Nghị quyết này có hiệu lực kể từ ngày ký ban hành."),
            ("thong_tu_lien_tich", "THÔNG TƯ LIÊN TỊCH", "Thông tư liên tịch này có hiệu lực kể từ ngày ký."),
        )
        for doc_type, header, sentence in cases:
            with self.subTest(doc_type=doc_type, sentence=sentence):
                out = _doc("Điều 1. Hiệu lực thi hành", sentence, header=header, doc_type=doc_type)
                self.assertTrue(out["passed"], out["items"])
                self.assertEqual(out["merged_meta"]["valid_from"], "2099-03-02")
                self.assertEqual(out["merged_meta"]["provenance"]["valid_from"]["evidence"], sentence)
                self.assertNotIn(("missing_required", "block"), codes(out, "valid_from"))

    def test_empty_or_rejected_issued_date_keeps_valid_from_empty_and_blocks(self):
        sentence = "Nghị định này có hiệu lực kể từ ngày ký."
        text = "\n".join([ISSUER, NUMBER_LINE, TITLE, "Điều 1. Hiệu lực", sentence, SIGNER])
        parsed = parse_document(text, "standard")
        tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges)
        tree["fields"].pop("issued_date", None)
        prop = {"official_title": {"value": TITLE, "provenance": quote(TITLE)},
                "short_name": {"value": "Nghị định thử 2099", "provenance": quote(TITLE)}}
        out = report(structure=tree, text=text, proposed=proposed() | {"fields": prop},
                     catalog_row=row(status="chua_xac_dinh"))
        self.assertNotIn("valid_from", out["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(out, "valid_from"))
        self.assertFalse(out["passed"])

        bad_issued = {"value": "2099-03-09", "provenance": quote(DATE_LINE, "file_text")}
        out_bad = _doc("Điều 1. Hiệu lực", sentence, issued=bad_issued)
        self.assertNotIn("valid_from", out_bad["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(out_bad, "valid_from"))
        self.assertFalse(out_bad["passed"])

    def test_after_n_days_is_not_computed_and_still_blocks(self):
        for sentence in (
            "Nghị định này có hiệu lực thi hành sau 45 ngày kể từ ngày ký.",
            "Nghị định này có hiệu lực sau 15 ngày kể từ ngày ký ban hành.",
            "Nghị định này có hiệu lực sau 30 ngày kể từ ngày ban hành.",
        ):
            with self.subTest(sentence=sentence):
                out = _doc("Điều 1. Hiệu lực", sentence)
                self.assertNotIn("valid_from", out["merged_meta"])
                self.assertIn(("missing_required", "block"), codes(out, "valid_from"))
                self.assertFalse(out["passed"])

    def test_contracts_agreements_permits_are_not_matched(self):
        for subject in ("Hợp đồng lao động", "Thỏa ước lao động tập thể", "Giấy phép hoạt động"):
            sentence = f"{subject} có hiệu lực kể từ ngày ký."
            with self.subTest(subject=subject):
                out = _doc("Điều 1. Quy định chung", sentence)
                self.assertNotIn("valid_from", out["merged_meta"])
                self.assertIn(("missing_required", "block"), codes(out, "valid_from"))
                self.assertFalse(out["passed"])

    def test_appendix_template_and_wrong_doc_type_do_not_match(self):
        appendix_doc = _doc(
            "Điều 1. Ban hành kèm theo", "Ban hành kèm theo Nghị định này Mẫu quyết định.",
            "Phụ lục I", "MẪU QUYẾT ĐỊNH", "Điều 1. Quyết định này có hiệu lực kể từ ngày ký.",
        )
        self.assertNotIn("valid_from", appendix_doc["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(appendix_doc, "valid_from"))

        wrong_kind = _doc("Điều 1. Quy định", "Quyết định này có hiệu lực kể từ ngày ký.", doc_type="nghi_dinh")
        self.assertNotIn("valid_from", wrong_kind["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(wrong_kind, "valid_from"))

    def test_sentence_inside_quotation_marks_is_ignored(self):
        out = _doc("Điều 1. Sửa đổi", "1. Sửa đổi Điều 9 như sau:", "“Nghị định này có hiệu lực kể từ ngày ký.”")
        self.assertNotIn("valid_from", out["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(out, "valid_from"))

    def test_b3_proposal_different_from_issued_date_is_rejected(self):
        sentence = "Nghị định này có hiệu lực kể từ ngày ký."
        wrong = {"value": "2099-04-01", "provenance": quote(sentence)}
        out = _doc("Điều 1. Hiệu lực", sentence, valid_from_prop=wrong)
        self.assertIn(("value_mismatch", "block"), codes(out, "valid_from"))
        self.assertFalse(out["passed"])

    def test_b3_proposal_matching_issued_date_passes(self):
        sentence = "Nghị định này có hiệu lực kể từ ngày ký."
        good = {"value": "2099-03-02", "provenance": quote(sentence)}
        out = _doc("Điều 1. Hiệu lực", sentence, valid_from_prop=good)
        self.assertTrue(out["passed"], out["items"])
        self.assertEqual(out["merged_meta"]["valid_from"], "2099-03-02")

    def test_vbhn_never_uses_its_certification_date(self):
        sentence = "Nghị định này có hiệu lực kể từ ngày ký."
        out = _doc("Điều 1. Hiệu lực", sentence, doc_type="vbhn")
        self.assertNotIn("valid_from", out["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(out, "valid_from"))

    def test_evidence_helper_directly(self):
        self.assertTrue(from_signing_date("Nghị định này có hiệu lực kể từ ngày ký.", doc_type="nghi_dinh"))
        self.assertTrue(from_signing_date("Thông tư này có hiệu lực kể từ ngày ký ban hành.", doc_type="thong_tu"))
        self.assertTrue(from_signing_date("Luật này có hiệu lực kể từ ngày ban hành.", doc_type="luat"))
        self.assertFalse(from_signing_date("Nghị định này có hiệu lực sau 45 ngày kể từ ngày ký.",
                                           doc_type="nghi_dinh"))
        self.assertFalse(from_signing_date("Quyết định này có hiệu lực kể từ ngày ký.", doc_type="nghi_dinh"))
        self.assertFalse(from_signing_date("Hợp đồng có hiệu lực kể từ ngày ký.", doc_type="nghi_dinh"))
        self.assertFalse(from_signing_date(f"Nghị định số {NUMBER} hết hiệu lực kể từ ngày ký.",
                                           doc_type="nghi_dinh", official_number=NUMBER))

    def test_own_official_number_and_b5_override_and_ambiguous(self):
        from intake.b4_values import Files
        from intake.b5_fields import check_override
        from tests.fixtures_b4 import TODAY

        sentence = f"Nghị định số {NUMBER} có hiệu lực kể từ ngày ký."
        out = _doc("Điều 1. Hiệu lực", sentence)
        self.assertTrue(out["passed"], out["items"])
        self.assertEqual(out["merged_meta"]["valid_from"], "2099-03-02")

        files = Files(out["merged_meta"]["file_name"], sentence)
        check_override("valid_from", {"value": "2099-03-02", "provenance": quote(sentence)},
                       files, today=TODAY, issued_date="2099-03-02", doc_type="nghi_dinh",
                       official_number=NUMBER)

        ambiguous = _doc("Điều 1. Hiệu lực", "Nghị định này có hiệu lực kể từ ngày ký.",
                         "Nghị định này có hiệu lực từ ngày 01/05/2099.")
        self.assertNotIn("valid_from", ambiguous["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(ambiguous, "valid_from"))


if __name__ == "__main__":
    unittest.main()
