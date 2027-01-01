"""T084a: B4 detection and schema tests for `effective_exceptions.valid_to`, `retroactive`, and `reschedules`."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import OWN, expiry_items
from intake.b4_reschedule import RESCHEDULE
from intake.b4_retro_resched import RETROACTIVE, retroactive_items
from intake.ids import doc_id_from_number
from intake.schemas import validate
from intake.structure import parse_document
from tests import fixtures_b4 as f
from tests import fixtures_manifest as fm
from tests.fixtures_repeal import A, A_ID, B, B_ID, OWN as OWN_DOC, article, ready

PART_PERIOD = "Khoản 2 Điều 1 của Nghị định này có hiệu lực từ ngày 01/7/2099 đến hết ngày 31/12/2099."
WHOLE_PERIOD = "Nghị định này có hiệu lực từ ngày 01/7/2099 đến hết ngày 31/12/2099."
RETRO_SENT = "Các chế độ quy định tại Nghị định này được thực hiện từ ngày 01 tháng 01 năm 2099."
RESCHED_START = f"Điều chỉnh thời điểm có hiệu lực của {A} từ ngày 01/5/2099 sang ngày 01/8/2099."
RESCHED_END = f"Kéo dài thời hạn áp dụng {A} đến hết ngày 31/12/2099."


def _b4_doc(*articles: str, valid_from: str = "2099-05-01", valid_to: str | None = None,
            proposed_extra: dict | None = None, relations: tuple = ()) -> dict:
    body = "\n".join(articles)
    text = "\n".join([f.ISSUER, f.NUMBER_LINE, f.DATE_LINE, f.TITLE, body, f.SIGNER])
    parsed = parse_document(text, "standard")
    tree = f.structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges)
    prop = f.proposed({"valid_from": {"value": valid_from, "provenance": f.quote(f.EFFECT)}, **(proposed_extra or {})})
    if valid_to is not None:
        prop["fields"]["valid_to"] = valid_to
    prop["fields"]["valid_from"] = {"value": valid_from, "provenance": f.quote(f.EFFECT)}
    inputs = f.inputs(text=text, structure=tree, proposed=prop)
    from intake.b4_check import check_fields
    from intake.b4_relations import check_relations
    import json

    check = check_fields(inputs)
    rel_items, checked = check_relations(inputs, [json.dumps(r, ensure_ascii=False) for r in relations],
                                         merged_meta=check.merged_meta)
    return f.build_report(inputs, relation_items=rel_items, relations=checked, check=check)


class SchemaTests(unittest.TestCase):
    def test_new_schema_fields_and_backwards_compatibility(self):
        proof = {"method": "file_text", "evidence": PART_PERIOD, "evidence_file": "05_2099_ND-CP__thu.docx"}
        old_meta = fm.document_meta(effective_exceptions=[{"locators": ["d1"], "valid_from": "2099-07-01",
                                                           "provenance": proof}])
        self.assertEqual(validate("document-meta.schema.json", old_meta), [])

        new_meta = fm.document_meta(
            effective_exceptions=[{"locators": ["d1k2"], "valid_from": "2099-07-01", "valid_to": "2099-12-31",
                                   "provenance": proof}],
            retroactive=[{"locators": None, "applies_from": "2099-01-01", "condition": None, "provenance": proof}],
        )
        self.assertEqual(validate("document-meta.schema.json", new_meta), [])
        base_chunk = {
            "chunk_id": f"{OWN_DOC}#d1", "doc_id": OWN_DOC, "content": "Nội dung thử.", "char_start": 0,
            "char_end": 13, "valid_from": "2099-05-01", "valid_to": None, "has_table": False, "groups": ["LD1"],
            "domain": "lao_dong", "content_hash": "a" * 64, "text_source": "docx",
            "parser_version": "structure-1", "chunk_method": "structure",
        }
        self.assertEqual(validate("chunk.schema.json", base_chunk | {"applies_from": "2099-01-01"}), [])
        self.assertEqual(validate("chunk.schema.json", base_chunk), [])

    def test_reschedules_relation_schema_rules(self):
        human = {"method": "human", "evidence": RESCHED_END, "source_url": "https://vbpl.vn/x",
                 "checked_at": "2099-06-01"}
        base = {"relation_id": "a" * 16, "type": "reschedules", "source_doc_id": "12_2099_QD-TTG",
                "source_locator": None, "target_doc_id": OWN_DOC, "target_locator": None,
                "effective_from": "2099-06-01", "new_valid_from": None, "new_valid_to": "2099-12-31",
                "provenance": human}
        self.assertEqual(validate("relation.schema.json", base), [])
        prop = {k: v for k, v in base.items() if k != "relation_id"}
        self.assertEqual(validate("proposed-relation.schema.json", prop), [])
        self.assertTrue(validate("relation.schema.json", base | {"new_valid_to": None}))
        self.assertTrue(validate("relation.schema.json", base | {"type": "amends"}))


class OwnExpiryPartAndPeriodTests(unittest.TestCase):
    def test_part_period_blocks_until_effective_exception_has_valid_to(self):
        inputs = ready(article(f"1. {f.EFFECT}", f"2. {PART_PERIOD}"))
        found = [i for i in expiry_items(inputs.text, inputs.structure["nodes"], {"doc_id": OWN_DOC})
                 if i["code"] == OWN]
        self.assertEqual([(i["kind"], i["key"], i["severity"]) for i in found],
                         [("field", "effective_exceptions|d1k2", "block")])

        settled = {"doc_id": OWN_DOC, "effective_exceptions": [
            {"locators": ["d1k2"], "valid_from": "2099-07-01", "valid_to": "2099-12-31"}]}
        self.assertEqual([i for i in expiry_items(inputs.text, inputs.structure["nodes"], settled)
                          if i["code"] == OWN], [])

    def test_whole_period_blocks_and_matches_exact_days(self):
        inputs = ready(article(f"1. {WHOLE_PERIOD}"))
        found = [i for i in expiry_items(inputs.text, inputs.structure["nodes"], {"doc_id": OWN_DOC})
                 if i["code"] == OWN]
        self.assertEqual([i["key"] for i in found], ["valid_to"])

        out = _b4_doc(article(f"1. {f.EFFECT}", f"2. {WHOLE_PERIOD}"),
                      valid_to={"value": "2099-12-31", "provenance": f.quote(WHOLE_PERIOD)})
        self.assertNotIn(OWN, {i["code"] for i in out["items"]})
        self.assertEqual(out["merged_meta"]["valid_to"], "2099-12-31")

        bad = _b4_doc(article(f"1. {f.EFFECT}", f"2. {WHOLE_PERIOD}"),
                      valid_to={"value": "2099-12-30", "provenance": f.quote(WHOLE_PERIOD)})
        self.assertIn(("value_mismatch", "block"), f.codes(bad, "valid_to"))

    def test_permits_certificates_contracts_with_period_not_reported(self):
        for paper in ("Giấy phép lao động", "Chứng chỉ hành nghề", "Hợp đồng lao động",
                      "Giấy phép cấp theo Điều 1 của Nghị định này",
                      "Chứng chỉ quy định tại khoản 2 Điều 1 của Nghị định này"):
            sent = f"{paper} có hiệu lực từ ngày 01/7/2099 đến hết ngày 31/12/2099."
            with self.subTest(paper=paper):
                inputs = ready(article(f"1. {sent}"))
                self.assertEqual([i for i in expiry_items(inputs.text, inputs.structure["nodes"],
                                                          {"doc_id": OWN_DOC}) if i["code"] == OWN], [])


class RetroactiveDetectionTests(unittest.TestCase):
    def test_only_hieu_luc_chuyen_tiep_or_last_three_articles_scanned(self):
        arts = [article(f"1. {RETRO_SENT}", title="Phạm vi", number=1),
                article("1. Nội dung hai.", title="Quy định hai", number=2),
                article("1. Nội dung ba.", title="Quy định ba", number=3),
                article("1. Nội dung bốn.", title="Quy định bốn", number=4),
                article(f"1. {f.EFFECT}", title="Hiệu lực thi hành", number=5)]
        inputs = ready(*arts)
        self.assertEqual(retroactive_items(inputs.text, inputs.structure["nodes"],
                                           {"doc_id": OWN_DOC, "valid_from": "2099-05-01"}), [])

        arts_role = [article(f"1. {RETRO_SENT}", title="Quy định chuyển tiếp", number=1), *arts[1:]]
        inputs2 = ready(*arts_role)
        found = retroactive_items(inputs2.text, inputs2.structure["nodes"],
                                  {"doc_id": OWN_DOC, "valid_from": "2099-05-01"})
        self.assertEqual([(i["kind"], i["key"], i["severity"]) for i in found], [("document", "d1k1", "block")])

    def test_examples_quotes_footnotes_and_non_retro_dates_not_reported(self):
        body = article(
            f"1. {f.EFFECT}",
            f"2. Ví dụ: {RETRO_SENT}",
            f"3. Sửa đổi Điều 2 như sau: “{RETRO_SENT}”",
            "4. Hợp đồng giao kết từ ngày 01/01/2098 được tiếp tục thực hiện.[^1]",
            "5. Các chế độ tại Điều 3 được thực hiện từ ngày 01/06/2099.",
        )
        inputs = ready(body, footnotes=(RETRO_SENT,))
        self.assertEqual(retroactive_items(inputs.text, inputs.structure["nodes"],
                                           {"doc_id": OWN_DOC, "valid_from": "2099-05-01"}), [])

    def test_applies_from_not_earlier_than_valid_from_rejected_and_valid_from_unchanged(self):
        bad = {"value": [{"locators": None, "applies_from": "2099-05-01", "condition": None,
                          "provenance": f.quote(f.EFFECT)}]}
        out = _b4_doc(article(f"1. {f.EFFECT}", f"2. {RETRO_SENT}"),
                      proposed_extra={"retroactive": bad})
        self.assertNotIn("retroactive", out["merged_meta"])
        self.assertEqual(out["merged_meta"]["valid_from"], "2099-05-01")
        self.assertIn(("value_mismatch", "block"), f.codes(out, "retroactive[0]"))


class RescheduleDetectionTests(unittest.TestCase):
    def _resched(self, text: str, relations: tuple = ()) -> list[dict]:
        out = _b4_doc(article(f"1. {f.EFFECT}", f"2. {text}"), relations=relations)
        return [i for i in out["items"] if i["code"] == RESCHEDULE]

    def test_missing_reschedules_blocks_and_two_sentences_need_two_relations(self):
        self.assertEqual([(i["kind"], i["key"], i["severity"]) for i in self._resched(RESCHED_START)],
                         [("document", f"d1k2|{A_ID}", "block")])
        two = article(f"1. {f.EFFECT}", f"2. {RESCHED_START}",
                      f"3. Kéo dài thời hạn áp dụng {B} đến hết ngày 31/12/2099.")
        rel_a = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d1k2", "target_doc_id": A_ID,
                 "target_locator": None, "effective_from": "2099-05-01", "new_valid_from": "2099-08-01",
                 "new_valid_to": None, "provenance": f.quote(RESCHED_START)}
        out = _b4_doc(two, relations=(rel_a,))
        self.assertEqual([(i["code"], i["key"]) for i in out["items"] if i["code"] == RESCHEDULE],
                         [(RESCHEDULE, f"d1k3|{B_ID}")])

    def test_amending_effective_article_quote_requires_reschedules(self):
        sent = f"Sửa đổi khoản 1 Điều 5 của {A} như sau: “1. Nghị định này có hiệu lực thi hành từ ngày 01/8/2099.”"
        self.assertEqual([i["key"] for i in self._resched(sent)], [f"d1k2|{A_ID}"])

    def test_authority_grant_examples_quotes_footnotes_papers_not_reported(self):
        for safe in (
            f"Trường hợp Quốc hội quyết định kéo dài thời hạn áp dụng {A} thì báo cáo Ủy ban.",
            f"Chính phủ quy định việc kéo dài thời hạn áp dụng {A}.",
            f"Ví dụ: Kéo dài thời hạn áp dụng {A} đến hết ngày 31/12/2099.",
            f"Trong đó nêu: “{RESCHED_END}”",
            f"Giấy phép cấp theo {A} có hiệu lực đến hết ngày 31/12/2099.",
            f"Hợp đồng theo {A} được kéo dài đến hết ngày 31/12/2099.",
        ):
            with self.subTest(safe=safe):
                self.assertEqual(self._resched(safe), [])

    def test_reschedules_effective_from_must_be_decision_date_and_before_day_minus_one(self):
        wrong_eff = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d1k2", "target_doc_id": A_ID,
                     "target_locator": None, "effective_from": "2099-08-01", "new_valid_from": "2099-08-01",
                     "new_valid_to": None, "provenance": f.quote(RESCHED_START)}
        out = _b4_doc(article(f"1. {f.EFFECT}", f"2. {RESCHED_START}"), relations=(wrong_eff,))
        self.assertIn(("value_mismatch", "block"), f.codes(out))
        self.assertEqual(out["relations"], [])

        before_sent = f"Rút ngắn thời hạn áp dụng {A} đến trước ngày 01 tháng 7 năm 2099."
        good_before = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d1k2",
                       "target_doc_id": A_ID, "target_locator": None, "effective_from": "2099-05-01",
                       "new_valid_from": None, "new_valid_to": "2099-06-30", "provenance": f.quote(before_sent)}
        out_ok = _b4_doc(article(f"1. {f.EFFECT}", f"2. {before_sent}"), relations=(good_before,))
        self.assertEqual([i for i in out_ok["items"] if i["severity"] == "block" and i["code"] != "status_unconfirmed"],
                         [])
        self.assertEqual(len(out_ok["relations"]), 1)

    def test_t079_traps_other_target_and_missing_locator(self):
        from intake.report_md import render_report

        other_rel = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d1k2",
                     "target_doc_id": B_ID, "target_locator": None, "effective_from": "2099-05-01",
                     "new_valid_from": "2099-08-01", "new_valid_to": None, "provenance": f.quote(RESCHED_START)}
        out = _b4_doc(article(f"1. {f.EFFECT}", f"2. {RESCHED_START}"), relations=(other_rel,))
        self.assertIn((RESCHEDULE, f"d1k2|{A_ID}"), [(i["code"], i["key"]) for i in out["items"]])
        self.assertIn(RESCHED_START, render_report(out))

        bad_loc = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d9",
                   "target_doc_id": A_ID, "target_locator": None, "effective_from": "2099-05-01",
                   "new_valid_from": "2099-08-01", "new_valid_to": None, "provenance": f.quote(RESCHED_START)}
        out_loc = _b4_doc(article(f"1. {f.EFFECT}", f"2. {RESCHED_START}"), relations=(bad_loc,))
        self.assertIn(("value_mismatch", "block"), f.codes(out_loc))
        self.assertEqual(out_loc["relations"], [])


if __name__ == "__main__":
    unittest.main()
