"""Independent tests for T078: expiry exceptions, own expiry and suspension wordings (spec 002 FR-016)."""

from __future__ import annotations

import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_check import build_report, check_fields
from intake.b4_expiry import EXCEPTION, OWN, expiry_items
from intake.b4_relations import check_relations
from intake.schemas import validate
from intake.structure import parse_document
from tests import fixtures_b4 as f
from tests.fixtures_repeal import A, A_ID, B, B_ID, OWN as OWN_DOC, article, ready

SUSP_VERBS = ("ngưng", "ngừng", "đình chỉ", "tạm ngưng", "tạm ngừng", "tạm đình chỉ")
SUSP_NOUNS = ("hiệu lực", "thi hành", "áp dụng")
PAGE = "05_2099_ND-CP__thu__nguon.html"


def _items(text: str, *, meta: dict | None = None, **changes) -> list[dict]:
    inputs = ready(text, **changes)
    return expiry_items(inputs.text, inputs.structure["nodes"], meta or {"doc_id": OWN_DOC})


def _keys(code: str, *articles: str, meta: dict | None = None, **changes) -> list[str]:
    inputs = ready(*articles, **changes)
    found = expiry_items(inputs.text, inputs.structure["nodes"], meta or {"doc_id": OWN_DOC})
    return [i["key"] for i in found if i["code"] == code]


def _b4_report(*lines: str, conflicts: list | None = None, snapshots: dict | None = None,
               relations: tuple = (), row: dict | None = None) -> dict:
    articles = "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", f.EFFECT, *lines])
    text = "\n".join([f.ISSUER, f.NUMBER_LINE, f.DATE_LINE, f.TITLE, articles, f.SIGNER])
    parsed = parse_document(text, "standard")
    tree = f.structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges)
    proposed = f.proposed(conflicts=conflicts or [])
    inputs = f.inputs(text=text, structure=tree, proposed=proposed, snapshots=snapshots or {},
                      approved_relations=relations, catalog_row=f.row(**(row or {})))
    check = check_fields(inputs)
    rel_items, checked = check_relations(inputs, [], merged_meta=check.merged_meta)
    return build_report(inputs, relation_items=rel_items, relations=checked, check=check)


class ExceptionDetectionTests(unittest.TestCase):
    def test_tru_at_start_middle_end_and_no_comma(self):
        cases = (
            f"Trừ trường hợp quy định tại khoản 2, {A} hết hiệu lực từ ngày 01/5/2099.",
            f"{A} hết hiệu lực, trừ trường hợp quy định tại khoản 2, kể từ ngày 01/5/2099.",
            "Nghị định này hết hiệu lực kể từ ngày 01/3/2100, trừ trường hợp quy định tại Điều 5.",
            "Nghị định này hết hiệu lực kể từ ngày 01/3/2100 trừ các trường hợp sau:",
        )
        for sentence in cases:
            with self.subTest(sentence=sentence):
                self.assertEqual(_keys(EXCEPTION, article("1. " + sentence)), ["d1k1"])

    def test_tru_in_list_lead_and_sub_items(self):
        lead = article(
            "1. Trừ trường hợp quy định tại Điều 5, các văn bản sau đây hết hiệu lực:",
            f"a) {A};",
            f"b) {B}.",
        )
        self.assertEqual(_keys(EXCEPTION, lead), ["d1k1"])

        self_list = article(
            "1. Nghị định này hết hiệu lực kể từ ngày 01/3/2100:",
            "a) Trường hợp thông thường;",
            "b) Trừ trường hợp hồ sơ nộp trước ngày 01/3/2100.",
        )
        self.assertEqual(_keys(EXCEPTION, self_list), ["d1k1pb"])

        other_list = article(
            "1. Bãi bỏ các văn bản sau đây:",
            f"a) {A};",
            f"b) {B}, trừ Điều 4.",
        )
        self.assertEqual(_keys(EXCEPTION, other_list), ["d1k1pb"])

    def test_line_wrap_before_lowercase_exception(self):
        text = article("1. Nghị định này hết hiệu lực kể từ ngày 01/3/2100", "trừ trường hợp quy định tại Điều 5.")
        self.assertEqual(_keys(EXCEPTION, text), ["d1k1"])

    @unittest.expectedFailure  # b4_repeal._lines không nối dòng khi dòng sau mở bằng số ngày sau "ngày"
    def test_line_wrap_after_ngay_before_digit_date(self):
        text = article(f"1. {A} hết hiệu lực từ ngày", "01/3/2100, trừ trường hợp đang giải quyết.")
        self.assertEqual(_keys(EXCEPTION, text), ["d1k1"])

    def test_vbhn_and_two_exception_sentences_in_same_clause(self):
        body = article(
            f"1. {A} hết hiệu lực, trừ Điều 5. Nghị định này hết hiệu lực từ 01/3/2100, trừ khoản 2.",
            f"2. {B} hết hiệu lực, trừ Điều 6.",
        )
        inputs = ready(body, genre="consolidated", intake=f.intake(doc_type="vbhn"))
        found = expiry_items(inputs.text, inputs.structure["nodes"],
                             {"doc_id": "10_2099_VBHN-BXX", "consolidates": OWN_DOC})
        exc = [i for i in found if i["code"] == EXCEPTION]
        self.assertEqual([i["key"] for i in exc], ["d1k1", "d1k2"])
        self.assertIn("trừ Điều 5", exc[0]["detail"])
        self.assertIn("trừ khoản 2", exc[0]["detail"])


class ExceptionFalsePositiveTests(unittest.TestCase):
    def test_deduction_words_and_other_sentence_in_paragraph(self):
        for sentence in (
            f"Bãi bỏ {A} về việc khấu trừ, giảm trừ, loại trừ và bù trừ.",
            f"{A} hết hiệu lực. Trừ ngày lễ, cơ quan làm việc bình thường.",
            "Nghị định này hết hiệu lực từ ngày 01/3/2100. Trừ trường hợp bất khả kháng, lao động nghỉ đúng giờ.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(_keys(EXCEPTION, article("1. " + sentence)), [])

    @unittest.expectedFailure  # b4_expiry._flat không gộp khoảng trắng kép khi thay \n nên EXCEPT sót "khấu  trừ"
    def test_deduction_words_across_line_wrap_or_double_space(self):
        text = article(f"1. Bãi bỏ {A} về việc khấu\n  trừ thuế.")
        self.assertEqual(_keys(EXCEPTION, text), [])

    def test_quotes_and_footnotes_excluded(self):
        text = article(
            f"1. Sửa đổi Điều 2 như sau: “Điều 2. {A} hết hiệu lực,\ntrừ Điều 5.”",
            f'2. Bãi bỏ đoạn "{B} hết hiệu lực, trừ Điều 6." tại Điều 3.',
            "3. Nội dung tham chiếu.[^1]",
        )
        self.assertEqual(_keys(EXCEPTION, text, footnotes=(f"{A} hết hiệu lực, trừ Điều 5.",)), [])

    def test_contract_and_license_at_start_of_segment(self):
        for sentence in (
            "Hợp đồng lao động hết hiệu lực, trừ trường hợp hai bên thỏa thuận tại Điều 5.",
            "Giấy phép lao động hết hiệu lực khi hết hạn, trừ trường hợp được gia hạn theo Điều 5.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(_keys(EXCEPTION, article("1. " + sentence)), [])

    @unittest.expectedFailure  # b4_expiry._ends chỉ dùng _PAPER.match ở đầu đoạn nên sót khi có mệnh đề dẫn
    def test_contract_and_license_after_introductory_clause(self):
        for sentence in (
            "Trong trường hợp đó, hợp đồng lao động hết hiệu lực, trừ trường hợp quy định tại Điều 5.",
            "Trừ trường hợp quy định tại Điều 5, giấy phép lao động hết hiệu lực.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(_keys(EXCEPTION, article("1. " + sentence)), [])


class OwnExpiryTests(unittest.TestCase):
    def test_own_expiry_at_multiple_positions_and_doc_types(self):
        mid = article("1. Phạm vi điều chỉnh.", title="Phạm vi", number=1)
        end = article("1. Nghị định này hết hiệu lực kể từ ngày 01/3/2100.", title="Tổ chức thực hiện", number=3)
        self.assertEqual(_keys(OWN, mid, end), ["valid_to"])

        outside = "Nghị định này hết hiệu lực kể từ ngày 01/3/2100.\n" + article("1. Nội dung thử.")
        inputs = ready(outside)
        found = [i for i in expiry_items(inputs.text, inputs.structure["nodes"], {"doc_id": OWN_DOC})
                 if i["code"] == OWN]
        self.assertEqual([i["key"] for i in found], ["valid_to"])

        for opener in ("Luật này", "Thông tư này", "Thông tư liên tịch này", "Quyết định này", "Nghị quyết này"):
            with self.subTest(opener=opener):
                self.assertEqual(_keys(OWN, article(f"1. {opener} hết hiệu lực từ ngày 01/3/2100.")), ["valid_to"])

        self.assertEqual(_keys(OWN, article("1. Nghị định số 05/2099/ND-CP hết hiệu lực từ ngày 01/3/2100.")),
                         ["valid_to"])

    @unittest.expectedFailure  # b4_repeal._lines không nối dòng khi dòng sau mở bằng số ngày sau "ngày"
    def test_own_expiry_line_wrap_after_ngay_before_digit_date(self):
        text = article("1. Nghị định này từ ngày", "01/3/2100 hết hiệu lực.")
        self.assertEqual(_keys(OWN, text), ["valid_to"])

    def test_own_expiry_false_positives_and_existing_valid_to(self):
        for sentence in (
            "Điều này hết hiệu lực từ ngày 01/3/2100.",
            "Khoản này hết hiệu lực từ ngày 01/3/2100.",
            "Hợp đồng này hết hiệu lực từ ngày 01/3/2100.",
            "Giấy phép này hết hiệu lực sau 12 tháng.",
            "Hợp đồng lao động hết hiệu lực khi Nghị định này có hiệu lực.",
            "Giấy phép cấp theo Nghị định này hết hiệu lực từ ngày 01/3/2100.",
            "Nội dung “Nghị định này hết hiệu lực\ntừ ngày 01/3/2100.” bị bãi bỏ.",
            'Nội dung "Nghị định này hết hiệu lực từ ngày 01/3/2100." bị bãi bỏ.',
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(_keys(OWN, article("1. " + sentence)), [])
        self.assertEqual(_keys(OWN, article("1. Tham chiếu.[^1]"),
                               footnotes=("Nghị định này hết hiệu lực từ 01/3/2100.",)), [])
        self.assertEqual(_keys(OWN, article("1. Nghị định này hết hiệu lực từ ngày 01/3/2100."),
                               meta={"doc_id": OWN_DOC, "valid_to": "2100-02-28"}), [])

    @unittest.expectedFailure  # b4_expiry._subject chỉ loại _PAPER, báo nhầm "quyết định xử phạt"
    def test_own_expiry_false_positive_for_regulated_decision(self):
        sentence = "Nghị định này quy định trường hợp quyết định xử phạt hết hiệu lực."
        self.assertEqual(_keys(OWN, article("1. " + sentence)), [])


class SuspensionAndCooccurrenceB4Tests(unittest.TestCase):
    def test_all_suspension_variants_with_breaks_and_nfd(self):
        for verb in SUSP_VERBS:
            for link in ("\n", "\xa0việc\n"):
                for noun in SUSP_NOUNS:
                    phrase = unicodedata.normalize("NFD", f"{verb.upper()}{link}{noun}")
                    report = _b4_report(f"1. {phrase} quy định tại Điều 5.", row={"status": "chua_xac_dinh"})
                    with self.subTest(verb=verb, link=link, noun=noun):
                        self.assertEqual(validate("report.schema.json", report), [])
                        self.assertTrue(report["passed"])
                        self.assertEqual([(i["code"], i["severity"]) for i in report["items"]
                                          if i["key"] == "suspends"], [("checklist", "warn")])

    def test_saved_page_suspension_variants(self):
        for printed in ("Ngưng hiệu lực", "Ngừng việc thi hành một phần", "Đình chỉ áp dụng toàn bộ",
                        "Tạm ngưng hiệu lực", "Tạm ngừng áp dụng", "Tạm đình chỉ việc thi hành"):
            html = (f"<html><body><table><tr><td>Tình trạng hiệu lực</td><td>{printed}</td></tr>"
                    "</table></body></html>")
            report = _b4_report(snapshots={PAGE: html})
            with self.subTest(printed=printed):
                self.assertEqual(validate("report.schema.json", report), [])
                self.assertFalse(report["passed"])
                self.assertIn(("suspension", "status", "block"),
                              [(i["code"], i["key"], i["severity"]) for i in report["items"]])

    def test_suspension_false_positives_in_text_and_page(self):
        safe = (
            "Tòa án đình chỉ thi hành án dân sự.",
            "Cơ quan thi hành án đình chỉ việc thi hành bản án.",
            "Tòa án đình chỉ vụ án lao động.",
            "Tòa án đình chỉ giải quyết vụ án.",
            "Người sử dụng lao động tạm đình chỉ công việc của người lao động.",
            "Người lao động ngừng việc do sự cố.",
            "Tạm đình chỉ áp dụng biện pháp xử lý hành chính.",
        )
        report = _b4_report(*safe)
        self.assertEqual([i for i in report["items"] if i["key"] == "suspends" or i["code"] == "suspension"], [])
        for printed in ("Đình chỉ thi hành án", "Đình chỉ vụ án", "Tạm đình chỉ công việc"):
            html = f"<html><body><p>Tình trạng hiệu lực: {printed}</p></body></html>"
            page_report = _b4_report(snapshots={PAGE: html})
            self.assertEqual([i for i in page_report["items"] if i["code"] == "suspension"], [])

    def test_new_codes_preserve_repeal_without_relation_on_same_sentence(self):
        s1 = f"1. {A} hết hiệu lực kể từ ngày 01 tháng 5 năm 2099, trừ trường hợp quy định tại Điều 5."
        r1 = _b4_report(s1)
        self.assertEqual(validate("report.schema.json", r1), [])
        pairs1 = {(i["code"], i["key"], i["severity"]) for i in r1["items"]}
        self.assertIn(("repeal_without_relation", f"d2k1|{A_ID}", "block"), pairs1)
        self.assertIn((EXCEPTION, "d2k1", "block"), pairs1)

        s2 = f"1. Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100 và bãi bỏ {B}, trừ Điều 5."
        conflict = [{"field": "suspends", "detail": "Ngưng hiệu lực Điều 1", "evidence": [f.quote(f.EFFECT)]}]
        r2 = _b4_report(s2, conflicts=conflict)
        self.assertEqual(validate("report.schema.json", r2), [])
        pairs2 = {(i["code"], i["key"], i["severity"]) for i in r2["items"]}
        self.assertTrue({
            ("suspension", "suspends", "block"),
            (EXCEPTION, "d2k1", "block"),
            (OWN, "valid_to", "block"),
            ("repeal_without_relation", f"d2k1|{B_ID}", "block"),
        } <= pairs2)


if __name__ == "__main__":
    unittest.main()
