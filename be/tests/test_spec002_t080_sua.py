"""Regression and reverse tests for T080-sua fixes (FR-014, FR-015, FR-016 items 7, 13, 14, 17).

All sentences, numbers, and names are invented.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_body_amend import body_amendment_items
from intake.b4_dates import signing_valid_from
from intake.b4_relations import check_relations
from intake.evidence import contains_quote, from_signing_date
from intake.structure import parse_document
from tests.fixtures_b4 import codes
from tests.fixtures_b4_relations import LAW_A, LAW_B, NUM_A, NUM_B, ORIGIN, line
from tests.test_spec002_t080_check import OTHER_ID, OTHER_NUM, THIRD_ID, THIRD_NUM, _rep, _rj, _std, _vbhn
from tests.test_spec002_t080_vbhn import _checklists, _vbhn as _vbhn_rel


class Item1PartialSubjectTests(unittest.TestCase):
    def test_partial_and_list_subjects_never_set_doc_valid_from(self):
        negatives = (
            "Điều 3, 4 Nghị định này có hiệu lực kể từ ngày ký.",
            "Các Điều 3, 4 và 5 của Nghị định này có hiệu lực kể từ ngày ký.",
            "Các Điều 3, 4 và 5 Nghị định này có hiệu lực kể từ ngày ký.",
            "Khoản 1, khoản 2 Điều 5 Nghị định này có hiệu lực kể từ ngày ký.",
            "Điều 3 đến Điều 6 Nghị định này có hiệu lực kể từ ngày ký.",
            "Chương II, Chương III của Nghị định này có hiệu lực kể từ ngày ký.",
            "Chương II, Chương III Nghị định này có hiệu lực kể từ ngày ký.",
            "Các quy định tại Điều 3 Nghị định này có hiệu lực kể từ ngày ký.",
            "Điểm a, điểm b khoản 1 Điều 4 Nghị định này có hiệu lực kể từ ngày ký.",
            "Một phần Nghị định này có hiệu lực kể từ ngày ký.",
            "Một số quy định Nghị định này có hiệu lực kể từ ngày ký.",
            "Phụ lục I, II Nghị định này có hiệu lực kể từ ngày ký.",
            "Nghị định này có hiệu lực thi hành sau 45 ngày kể từ ngày ký.",
            "Các quy định tại Nghị định này có hiệu lực kể từ ngày ký.",
        )
        for sentence in negatives:
            with self.subTest(sentence=sentence):
                self.assertFalse(from_signing_date(sentence, doc_type="nghi_dinh"))
                out = _rep(_std("Điều 1. Hiệu lực thi hành", sentence))
                self.assertNotIn("valid_from", out["merged_meta"])
                self.assertIn(("missing_required", "block"), codes(out, "valid_from"))


class Item2WrappedLineTests(unittest.TestCase):
    def test_wrapped_signing_sentence_keeps_newline_and_passes_quote_check(self):
        for body in (
            ("Điều 1. Hiệu lực", "Nghị định này có hiệu lực thi hành\nkể từ ngày ký."),
            ("Điều 1. Hiệu lực", "1. Nghị định này có hiệu lực\nkể từ ngày ký ban hành."),
            ("Điều 1. Hiệu lực", "Nghị định này có hiệu lực kể từ ngày\nban hành."),
        ):
            with self.subTest(body=body):
                inp = _std(*body)
                out = _rep(inp)
                self.assertEqual(out["merged_meta"].get("valid_from"), "2099-03-02")
                ev = out["merged_meta"]["provenance"]["valid_from"]["evidence"]
                self.assertIn("\n", ev)
                self.assertFalse(ev.startswith("Hiệu lực"))
                self.assertTrue(contains_quote(inp.text, ev))

    def test_reverse_cases_do_not_join_or_misread_wrapped_lines(self):
        negatives = (
            ("Điều 1. Hiệu lực", "Nghị định này có hiệu lực thi hành.\n1. Kể từ ngày ký."),
            ("Điều 1. Hiệu lực", "Nghị định này có hiệu lực\n\nkể từ ngày ký."),
            ("Điều 1. Hiệu lực", "1. Thực hiện theo Điều 3\nNghị định này có hiệu lực kể từ ngày ký."),
            ("Điều 1. Hiệu lực", "1. Điều 3, 4\nNghị định này có hiệu lực kể từ ngày ký."),
            ("Điều 1. Hiệu lực", "Khoản 1 Điều 2 của\nNghị định này có hiệu lực kể từ ngày ký."),
            ("Điều 1. Hiệu lực", "Nghị định này có hiệu lực thi hành sau 45 ngày\nkể từ ngày ký."),
            ("Điều 1. Sửa đổi", "1. Sửa đổi quy định:\n“Nghị định này có hiệu lực\nkể từ ngày ký.”"),
            ("Điều 1. Hiệu lực",
             "Nghị định này có hiệu lực từ ngày 01/05/2099\n- Điều 3 Nghị định này có hiệu lực kể từ ngày ký."),
            ("Điều 1. Hiệu lực",
             "Nghị định này có hiệu lực từ ngày 01/05/2099\na) Điều 3 Nghị định này có hiệu lực kể từ ngày ký."),
            ("Điều 1. Hiệu lực",
             "Nghị định này có hiệu lực từ ngày 01/05/2099\nĐiều 2. Điều 3 Nghị định này có hiệu lực kể từ ngày ký."),
        )
        for body in negatives:
            with self.subTest(body=body):
                out = _rep(_std(*body))
                self.assertNotIn("valid_from", out["merged_meta"])


class Item3ArticleLabelTests(unittest.TestCase):
    def test_article_label_with_dot_or_colon_is_accepted_uppercase_and_lowercase(self):
        for line_str in (
            "Điều 1. Nghị định này có hiệu lực kể từ ngày ký.",
            "ĐIỀU 1. Nghị định này có hiệu lực kể từ ngày ký.",
            "Điều 10a. Nghị định này có hiệu lực kể từ ngày ký.",
            "ĐIỀU 12đ: Nghị định này có hiệu lực kể từ ngày ký.",
        ):
            with self.subTest(line=line_str):
                self.assertTrue(from_signing_date(line_str, doc_type="nghi_dinh"))
                node = [{"level": "dieu", "char_start": 0, "char_end": len(line_str)}]
                self.assertEqual(signing_valid_from(line_str, node, "nghi_dinh"),
                                 "Nghị định này có hiệu lực kể từ ngày ký.")
                out = _rep(_std("Điều 1. Hiệu lực", line_str,
                                extra={"valid_from": {"value": "2099-03-02",
                                                      "provenance": {"method": "agent", "evidence": line_str,
                                                                     "evidence_file": _std().intake["file_name"]}}}))
                self.assertEqual(out["merged_meta"].get("valid_from"), "2099-03-02")
                self.assertNotIn(("value_mismatch", "block"), codes(out, "valid_from"))

    def test_article_without_dot_remains_partial_subject(self):
        for line_str in (
            "Điều 1 Nghị định này có hiệu lực kể từ ngày ký.",
            "ĐIỀU 1 Nghị định này có hiệu lực kể từ ngày ký.",
            "Điều 1. Điều 1 Nghị định này có hiệu lực kể từ ngày ký.",
            "Điều 1. Khoản 2 Điều 1 Nghị định này có hiệu lực kể từ ngày ký.",
        ):
            with self.subTest(line=line_str):
                self.assertFalse(from_signing_date(line_str, doc_type="nghi_dinh"))
                out = _rep(_std(line_str))
                self.assertNotIn("valid_from", out["merged_meta"])


class Item4ExceptionDateTests(unittest.TestCase):
    def test_partial_exception_dates_keep_signing_date_while_whole_numeric_dates_cancel_it(self):
        kept = (
            "2. Khoản 1 Điều 1 của Nghị định này có hiệu lực từ ngày 01/07/2099.",
            "2. Điều 3, 4 Nghị định này có hiệu lực từ ngày 01/07/2099.",
            "2. Các Điều 3, 4 và 5 của Nghị định này áp dụng từ ngày 01/07/2099.",
            "2. Nghị định này hết hiệu lực kể từ ngày 01/07/2099.",
        )
        for clause2 in kept:
            with self.subTest(kept=clause2):
                out = _rep(_std("Điều 1. Quy định", "Điều 2. Hiệu lực",
                                "1. Nghị định này có hiệu lực kể từ ngày ký.", clause2))
                self.assertEqual(out["merged_meta"].get("valid_from"), "2099-03-02")

        cancelled = (
            "2. Nghị định này có hiệu lực từ ngày 01/05/2099.",
            "2. Nghị định số 05/2099/NĐ-CP có hiệu lực thi hành từ ngày 01/05/2099.",
            "2. Nghị định này có hiệu lực từ ngày 01/05/2099 đến hết ngày 31/12/2099.",
        )
        for clause2 in cancelled:
            with self.subTest(cancelled=clause2):
                out = _rep(_std("Điều 1. Quy định", "Điều 2. Hiệu lực",
                                "1. Nghị định này có hiệu lực kể từ ngày ký.", clause2))
                self.assertNotIn("valid_from", out["merged_meta"])


class Item5VbhnFootnoteTests(unittest.TestCase):
    def test_only_led_quote_is_unwrapped_not_other_quotes(self):
        fn_mixed = (
            f"Khoản này thay cụm từ “Bãi bỏ Nghị định số {OTHER_NUM}” bằng cụm từ “mới”.\n"
            f"Điều 4 Luật số {NUM_A}\n"
            f"quy định như sau: “Điều 4. Bãi bỏ Thông tư số {THIRD_NUM}.” "
            f"Cụm từ “Bãi bỏ Nghị định số {OTHER_NUM}” không liên quan."
        )
        r_items, _ = check_relations(_vbhn("Điều 1. Quy định[^1]", "Nội dung.", notes={"1": fn_mixed}), (),
                                     merged_meta={"valid_from": "2090-05-01", "consolidates": ORIGIN})
        keys = [i["key"] for i in r_items if i["key"].startswith("repeal|")]
        self.assertEqual(keys, [f"repeal|[^1]|{THIRD_ID}"])

        fn_self = f"Khoản này quy định như sau: “Bãi bỏ Nghị định số {OTHER_NUM}.”"
        r_items2, _ = check_relations(_vbhn("Điều 1. Quy định[^1]", "Nội dung.", notes={"1": fn_self}), (),
                                      merged_meta={"valid_from": "2090-05-01", "consolidates": ORIGIN})
        self.assertEqual([i for i in r_items2 if i["key"].startswith("repeal|")], [])


class Item6MixedAmendRepealTests(unittest.TestCase):
    def test_mixed_amend_and_repeal_two_docs_and_phrase_repeal(self):
        c1 = f"1. Sửa đổi khoản 1 Điều 3 của Luật số {NUM_A} và bãi bỏ khoản 2 Điều 8 của Luật số {NUM_B}."
        items, _ = _vbhn_rel("Điều 1. Sửa đổi và bãi bỏ", c1)
        self.assertEqual([i["key"] for i in _checklists(items)], [f"amends|d1k1|{LAW_A}"])
        self.assertEqual([i["key"] for i in items if i["code"] == "repeal_without_relation"], [f"d1k1|{LAW_B}"])

        r_lines = (_rj("amends", ORIGIN, "d1k1", LAW_A, "d3k1", "2090-05-01", c1),
                   _rj("repeals", ORIGIN, "d1k1", LAW_B, "d8k2", "2090-05-01", c1))
        out = _rep(_vbhn("Điều 1. Sửa đổi và bãi bỏ", c1), r_lines)
        non_agent = [i for i in out["items"] if i["code"] != "agent_value"]
        self.assertEqual([i for i in non_agent if i["key"].startswith("amends|")], [])
        self.assertEqual([i for i in non_agent if i["code"] == "repeal_without_relation"], [])

        c_phrase = (f"1. Sửa đổi khoản 1 Điều 3 của Luật số {NUM_A} và "
                    f"bãi bỏ cụm từ “cũ” tại Điều 5 của Luật số {NUM_B}.")
        items_p, _ = _vbhn_rel("Điều 1. Sửa đổi", c_phrase)
        self.assertEqual(sorted(i["key"] for i in _checklists(items_p)),
                         sorted([f"amends|d1k1|{LAW_A}", f"amends|d1k1|{LAW_B}"]))
        self.assertEqual([i for i in items_p if i["code"] == "repeal_without_relation"], [])

        c_only_phrase = f"1. Bãi bỏ cụm từ “cũ” tại Điều 5 của Luật số {NUM_B}."
        items_op, _ = _vbhn_rel("Điều 1. Sửa đổi", c_only_phrase)
        self.assertEqual([i["key"] for i in _checklists(items_op)], [f"amends|d1k1|{LAW_B}"])
        self.assertEqual([i for i in items_op if i["code"] == "repeal_without_relation"], [])

        c_rev = f"1. Bãi bỏ khoản 2 Điều 8 của Luật số {NUM_B} và sửa đổi khoản 1 Điều 3 của Luật số {NUM_A}."
        items_r, _ = _vbhn_rel("Điều 1. Sửa đổi và bãi bỏ", c_rev)
        self.assertEqual([i["key"] for i in _checklists(items_r)], [f"amends|d1k1|{LAW_A}"])
        self.assertEqual([i["key"] for i in items_r if i["code"] == "repeal_without_relation"], [f"d1k1|{LAW_B}"])

        c_same = f"1. Sửa đổi khoản 1 Điều 3 và bãi bỏ khoản 2 Điều 5 của Luật số {NUM_A}."
        parsed = parse_document(f"Điều 1. Sửa đổi\n{c_same}", "consolidated")
        body_items = body_amendment_items(
            f"Điều 1. Sửa đổi\n{c_same}", parsed.nodes, "x.docx", (), doc_id="10_2099_VBHN-BXX",
            original=ORIGIN, catalog_rows=({"official_number": NUM_A, "doc_id": LAW_A},),
        )
        self.assertEqual([i["key"] for i in body_items], [f"amends|d1k1|{LAW_A}"])
        r_a = line("amends", ORIGIN, LAW_A, "d3k1", "2090-05-01", c_same, source_locator="d1k1")
        self.assertIsNotNone(r_a)


if __name__ == "__main__":
    unittest.main()
