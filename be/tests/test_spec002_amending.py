"""Independent tests for T075 (FR-037): clauses that only change expired laws (spec 002, research R12, R24)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_report
from ingestion.v2_split import Options
from tests import fixtures_docx as fx
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _NEW = "05_2099_ND-CP", "09_2099_ND-CP"
_A, _B, _C = "11_2098_ND-CP", "12_2098_ND-CP", "13_2098_ND-CP"
_NA, _NB, _NC = "11/2098/NĐ-CP", "12/2098/NĐ-CP", "13/2098/NĐ-CP"
_BASE = "2099-03-01"
_LEAD = "Điều 1. Sửa đổi, bổ sung một số quy định có liên quan"
_TAIL = ("Điều 2. Điều khoản mẫu", "Nội dung mẫu dùng cho kiểm thử độc lập, không lấy từ văn bản thật.")
_SAFE = ("1. Sửa đổi Điều 5 của Nghị định số 11/2098/NĐ-CP.", "2. Quy định mẫu cho khoản hai.")


def link(source_locator="d1k1", target=_A, relation_id="1" * 16, **changes):
    defaults = {"source_doc_id": _DOC, "target_locator": "d5", "effective_from": _BASE, **changes}
    return fm.relation(relation_id, source_locator=source_locator, target_doc_id=target, **defaults)


def end(target=_A, day="2099-07-01", relation_id="a" * 16, **changes):
    defaults = {"type": "replaces", "source_doc_id": _NEW, "target_locator": None, "effective_from": day, **changes}
    return fm.relation(relation_id, target_doc_id=target, **defaults)


class BaseCase(BuildCase):
    def doc(self, *lines, doc_id=_DOC, **changes):
        return self.add(doc_id, docx(*lines), **changes)

    def run_doc(self, *lines, relations=(), extra=(), **changes):
        return self.build(self.doc(*lines, **changes), *extra, relations=list(relations))

    def ends(self, result, doc_id=_DOC):
        return {c["chunk_id"].split("#")[1]: c["valid_to"] for c in result.chunks if c["doc_id"] == doc_id}

    def assert_not_expired(self, result, locator="d1k1"):
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        self.assertEqual(set(self.ends(result).values()), {None})
        self.assertEqual(result.amending_expired, [])
        reasons = {(e["doc_id"], e["locator"]): e["reason"] for e in result.amending_unresolved}
        self.assertIn((_DOC, locator), reasons)


class FalsePositiveWordingTests(BaseCase):
    """Critical: clauses that contain any separate rule must NEVER receive valid_to."""

    @unittest.expectedFailure  # v2_amending._judge: sau dấu phẩy không có từ khóa _OTHER vẫn trả "act"
    def test_comma_with_separate_rule_without_keyword(self):
        clause = f"1. Bãi bỏ Điều 5 của Nghị định số {_NA}, mức phụ cấp mới bằng 15% lương tối thiểu."
        self.assert_not_expired(self.run_doc(_LEAD, clause, *_TAIL, relations=[link(), end()]))

    @unittest.expectedFailure  # v2_amending._judge: sau chữ "và" không có từ khóa _OTHER vẫn trả "act"
    def test_va_with_separate_rule_without_keyword(self):
        clause = f"1. Sửa đổi Điều 5 của Nghị định số {_NA} và thời hạn nộp hồ sơ là 15 ngày."
        self.assert_not_expired(self.run_doc(_LEAD, clause, *_TAIL, relations=[link(), end()]))

    @unittest.expectedFailure  # v2_amending._TITLE: nuốt quy định riêng có từ khóa _OTHER sau dấu phẩy
    def test_title_does_not_swallow_separate_rule_after_comma(self):
        clause = (f"1. Bãi bỏ Điều 5 của Nghị định số {_NA} quy định về tiền lương, "
                  "giao Chính phủ quy định chi tiết.")
        self.assert_not_expired(self.run_doc(_LEAD, clause, *_TAIL, relations=[link(), end()]))

    def test_last_point_with_separate_rule(self):
        plain = (f"1. Sửa đổi, bổ sung một số điều của Nghị định số {_NA}:",
                 "a) Sửa đổi Điều 5 như sau: “Điều 5. Nội dung mẫu.”;",
                 "b) Thời hạn báo cáo định kỳ là 10 ngày.")
        self.assert_not_expired(self.run_doc(_LEAD, *plain, *_TAIL, relations=[link(), end()]))

    @unittest.expectedFailure  # v2_amending._ITEM: phần ".*" sau tên văn bản nuốt "giữ nguyên mức đóng cũ"
    def test_last_point_starting_with_article_and_rule(self):
        kept_item = (f"1. Bãi bỏ các quy định sau đây của Nghị định số {_NA}:",
                     "a) Điều 5;",
                     f"b) Điều 6 của Nghị định số {_NA} giữ nguyên mức đóng cũ.")
        self.assert_not_expired(self.run_doc(_LEAD, *kept_item, *_TAIL, relations=[link(), end()]))

    def test_unnumbered_paragraph_with_separate_rule(self):
        plain = (f"1. Bãi bỏ Điều 5 của Nghị định số {_NA}.", "Mức hỗ trợ hằng tháng là 500.000 đồng.")
        self.assert_not_expired(self.run_doc(_LEAD, *plain, *_TAIL, relations=[link(), end()]))

    @unittest.expectedFailure  # v2_amending._ITEM: "Nghị định số ..." khớp đầu dòng nên coi đoạn là "item"
    def test_unnumbered_paragraph_starting_with_law_number_and_rule(self):
        kept = (f"1. Bãi bỏ Điều 5 của Nghị định số {_NA}.", f"Nghị định số {_NA} giữ nguyên mức đóng cũ.")
        self.assert_not_expired(self.run_doc(_LEAD, *kept, *_TAIL, relations=[link(), end()]))

    def test_table_outside_quote_vs_inside_quote(self):
        body_out = (fx.paragraph(_LEAD) + fx.paragraph(f"1. Sửa đổi Điều 5 của Nghị định số {_NA}.")
                    + fx.table([["Nhóm", "Mức"], ["I", "100"]])
                    + fx.paragraph(_TAIL[0]) + fx.paragraph(_TAIL[1]))
        self.assert_not_expired(self.build(self.add(_DOC, fx.make_docx(body_out)), relations=[link(), end()]))

        body_in = (fx.paragraph(_LEAD) + fx.paragraph(f"1. Sửa đổi Điều 5 của Nghị định số {_NA} như sau:")
                   + fx.paragraph("“Điều 5. Bảng mẫu:") + fx.table([["Nhóm", "Mức"], ["I", "100"]])
                   + fx.paragraph("”") + fx.paragraph("2. Quy định mẫu của khoản hai.")
                   + fx.paragraph(_TAIL[0]) + fx.paragraph(_TAIL[1]))
        res_in = self.build(self.add(_DOC, fx.make_docx(body_in)), relations=[link(), end()])
        self.assertEqual(self.ends(res_in), {"d1k1": "2099-06-30", "d1k2": None, "d2": None})

    @unittest.expectedFailure  # b4_repeal._mask/quote_spans: ngoặc lệch ghép cặp ngoài cùng, nuốt câu quy định
    def test_mismatched_nested_quotes_swallowing_separate_rule(self):
        nested = (f"1. Sửa đổi Điều 5 của Nghị định số {_NA} như sau: "
                  "“Điều 5. Nội dung “mẫu.” Người thử phải nộp hồ sơ.”")
        self.assert_not_expired(self.run_doc(_LEAD, nested, *_TAIL, relations=[link(), end()]))

    @unittest.expectedFailure  # b4_repeal._mask/quote_spans: ngoặc mở ở Khoản 1 ghép ngoặc đóng dư ở Khoản 2
    def test_unclosed_quote_paired_with_stray_quote_in_next_clause(self):
        cross_k1 = f"1. Sửa đổi Điều 5 của Nghị định số {_NA} như sau: “Điều 5. Nội dung mẫu."
        cross_rule = "Người thử phải nộp hồ sơ."
        cross_k2 = f"2. Bãi bỏ cụm từ “mẫu cũ” của Nghị định số {_NB}.”"
        rels = [link(), link("d1k2", _B, "2" * 16), end(), end(_B, "2099-08-01", "b" * 16)]
        res_cross = self.run_doc(_LEAD, cross_k1, cross_rule, cross_k2, *_TAIL, relations=rels)
        self.assert_not_expired(res_cross)


class FalsePositiveTargetAndRelationTests(BaseCase):
    """Critical: incomplete relations, partial targets, catalog/meta-only expiry must NOT expire."""

    def test_two_laws_only_one_ended_or_only_one_linked(self):
        lines = (_LEAD, f"1. Sửa đổi Điều 5 của Nghị định số {_NA} và bãi bỏ Điều 7 của Nghị định số {_NB}.", *_TAIL)
        both_links = [link(), link("d1k1", _B, "2" * 16)]
        self.assert_not_expired(self.run_doc(*lines, relations=[*both_links, end()]))
        self.assert_not_expired(self.run_doc(*lines, relations=[link(), end()]))

    def test_target_partially_ended_or_amended_or_partial_flag(self):
        for rel_changes in ({"target_locator": "d5k1"}, {"type": "amends"}, {"type": "supplements"}, {"partial": True}):
            with self.subTest(rel_changes=rel_changes):
                res = self.run_doc(_LEAD, *_SAFE, *_TAIL, relations=[link(), end(**rel_changes)])
                self.assert_not_expired(res)

    def test_relation_missing_source_locator_or_belongs_to_sibling(self):
        for src_loc in (None, "d1", "d1k1-k2"):
            with self.subTest(src_loc=src_loc):
                res = self.run_doc(_LEAD, *_SAFE, *_TAIL, relations=[link(source_locator=src_loc), end()])
                self.assert_not_expired(res)

        lines = (_LEAD, "1. Nội dung mẫu của khoản một.", f"2. Bãi bỏ Điều 5 của Nghị định số {_NA}.", *_TAIL)
        res = self.run_doc(*lines, relations=[link("d1k2"), end()])
        self.assertEqual(self.ends(res), {"d1k1": None, "d1k2": "2099-06-30", "d2": None})

    def test_catalog_and_meta_expired_without_relation_are_ignored(self):
        old_meta = self.doc(_TAIL[0], _TAIL[1], doc_id=_A, official_number=_NA,
                            status="het_hieu_luc_toan_bo", valid_from="2098-01-01", valid_to="2099-04-01")
        old_meta["provenance"]["valid_to"] = old_meta["provenance"]["valid_from"]
        old_meta["provenance"]["status"] = old_meta["provenance"]["valid_from"]
        res = self.build(self.doc(_LEAD, *_SAFE, *_TAIL), old_meta, relations=[link()])
        self.assert_not_expired(res)
        catalog = [fx.catalog_row("LD-99", official_number=_NA, doc_id=_A,
                                  status="het_hieu_luc_toan_bo", download_status="da_duyet")]
        report = v2_report.build_report(res, catalog=catalog, as_of=date(2099, 10, 1),
                                        chunks_sha256="0", options=Options())
        self.assertEqual(report["amending_clause_expired"], [])
        self.assertEqual(len(report["amending_clause_unresolved"]), 1)

    def test_target_replaced_twice_on_different_dates_uses_earlier(self):
        rels = [link(), end(day="2099-08-01", relation_id="a" * 16),
                end(day="2099-05-01", relation_id="b" * 16, type="repeals")]
        res = self.run_doc(_LEAD, *_SAFE, *_TAIL, relations=rels)
        self.assertEqual(res.blocked_lines, [])
        self.assertEqual(self.ends(res), {"d1k1": "2099-04-30", "d1k2": None, "d2": None})


class TruePositiveAndReportTests(BaseCase):
    """Avoid false negatives and ensure IngestReport does not spam normal clauses."""

    def test_article_without_clauses_and_with_direct_points(self):
        art_plain = (f"Điều 1. Sửa đổi Nghị định số {_NA}", f"Bãi bỏ Điều 5 của Nghị định số {_NA}.", *_TAIL)
        res_plain = self.run_doc(*art_plain, relations=[link("d1"), end()])
        self.assertEqual(self.ends(res_plain), {"d1": "2099-06-30", "d2": None})

        art_pts = (f"Điều 1. Bãi bỏ một số điều của Nghị định số {_NA}:",
                   f"a) Khoản 1 Điều 5 của Nghị định số {_NA};",
                   f"b) Khoản 2 Điều 6 của Nghị định số {_NA}.", *_TAIL)
        rels = [link("d1pa", relation_id="1" * 16), link("d1pb", relation_id="2" * 16, target_locator="d6k2"), end()]
        res_pts = self.run_doc(*art_pts, relations=rels)
        self.assertEqual(res_pts.amending_unresolved, [])
        self.assertEqual(self.ends(res_pts), {"d1": "2099-06-30", "d2": None})

    @unittest.expectedFailure  # v2_amending._ITEM: mục cuối kết thúc bằng dấu "." không lặp tên luật bị coi là "other"
    def test_list_item_ending_with_period_without_repeating_law_name(self):
        lines = (_LEAD, f"1. Bãi bỏ một số điều của Nghị định số {_NA}:", "a) Điều 5;", "b) Điều 6.", *_TAIL)
        res = self.run_doc(*lines, relations=[link(), end()])
        self.assertEqual(self.ends(res), {"d1k1": "2099-06-30", "d2": None})

    @unittest.expectedFailure  # v2_amending._IMPERATIVE: không khớp "quy định của" nên bỏ sót Khoản/Điều sửa
    def test_mot_so_quy_dinh_cua_is_recognized(self):
        lines = (_LEAD, f"1. Bãi bỏ một số quy định của Nghị định số {_NA}:", "a) Điều 5;", "b) Điều 6.", *_TAIL)
        res = self.run_doc(*lines, relations=[link(), end()])
        self.assertEqual(self.ends(res), {"d1k1": "2099-06-30", "d2": None})

    def test_multiple_points_in_one_clause_amending_same_ended_law(self):
        clause = (f"1. Sửa đổi, bổ sung một số điều của Nghị định số {_NA}:",
                  "a) Sửa đổi Điều 5 như sau: “Điều 5. Mẫu một.”;",
                  "b) Bổ sung khoản 2a vào sau khoản 2 Điều 6 như sau: “2a. Mẫu hai.”;",
                  "c) Bãi bỏ Điều 7.",
                  "2. Khoản hai giữ nguyên.")
        rels = [link("d1k1pa", relation_id="1" * 16),
                link("d1k1pb", relation_id="2" * 16, type="supplements", target_locator="d6k2a"),
                link("d1k1pc", relation_id="3" * 16, type="repeals", target_locator="d7"),
                end()]
        res = self.run_doc(_LEAD, *clause, *_TAIL, relations=rels)
        self.assertEqual(self.ends(res), {"d1k1": "2099-06-30", "d1k2": None, "d2": None})
        self.assertEqual(res.amending_expired[0]["relation_ids"], ["1" * 16, "2" * 16, "3" * 16, "a" * 16])

    def test_report_does_not_list_normal_clauses_citing_laws(self):
        normal = ("Điều 1. Quy định chung về mẫu thử",
                  f"1. Thực hiện theo quy định tại Nghị định số {_NA}.",
                  f"2. Sửa đổi hợp đồng lao động theo Nghị định số {_NB} và căn cứ Nghị định số {_NC}.",
                  f"3. Áp dụng bảng lương ban hành kèm theo Nghị định số {_NA}.")
        res = self.run_doc(*normal, *_TAIL)
        report = v2_report.build_report(res, catalog=[], as_of=date(2099, 4, 1), chunks_sha256="0", options=Options())
        self.assertEqual(report["amending_clause_expired"], [])
        self.assertEqual(report["amending_clause_unresolved"], [])
        self.assertNotIn("amending_clause_expired", report["warning_counts"])
        self.assertNotIn("amending_clause_unresolved", report["warning_counts"])


if __name__ == "__main__":
    unittest.main()
