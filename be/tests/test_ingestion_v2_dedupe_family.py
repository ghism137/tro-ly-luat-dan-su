"""T077: family-scoped deduplication and cross-family report counts (FR-007, SC-001, data-model §6, §9, §12)."""

import copy
import itertools
import json
import unittest
from datetime import date

from ingestion import v2_report
from ingestion.v2_dedupe import dedupe
from ingestion.v2_split import Options
from tests.test_ingestion_v2_build import BuildCase, docx
from tests.test_ingestion_v2_dedupe import chunk, ids, meta, pairs

ORIG = "01_2099_ND-CP"
VBHN_1 = "01_2099_VBHN-ABC"
VBHN_2 = "02_2099_VBHN-ABC"
OTHER = "02_2099_ND-CP"
OTHER_VBHN = "03_2099_VBHN-XYZ"
TODAY = date(2099, 4, 1)


class FamilyDedupeTests(unittest.TestCase):
    def test_original_and_consolidated_dedupe(self):
        metas = [meta(ORIG, "2099-01-01"), meta(VBHN_1, "2099-02-01", consolidates=ORIG)]
        chunks = [chunk(ORIG, "d1", tags=["hd_a"]), chunk(VBHN_1, "d1", tags=["hd_b"])]
        result = dedupe(chunks, metas)
        self.assertEqual(ids(result.chunks), [f"{VBHN_1}#d1"])
        self.assertEqual(pairs(result), [(f"{ORIG}#d1", f"{VBHN_1}#d1")])
        self.assertEqual(result.chunks[0]["contract_types"], ["hd_a", "hd_b"])
        self.assertEqual(result.cross_family_groups, 0)

    def test_two_consolidated_with_and_without_original(self):
        chunks_no_orig = [chunk(VBHN_1, "d1", tags=["hd_a"]), chunk(VBHN_2, "d1", tags=["hd_b"])]
        metas_no_orig = [meta(VBHN_1, "2099-02-01", consolidates=ORIG),
                         meta(VBHN_2, "2099-03-01", consolidates=ORIG)]
        without = dedupe(chunks_no_orig, metas_no_orig)
        self.assertEqual(ids(without.chunks), [f"{VBHN_2}#d1"])
        self.assertEqual(pairs(without), [(f"{VBHN_1}#d1", f"{VBHN_2}#d1")])
        self.assertEqual(without.chunks[0]["contract_types"], ["hd_a", "hd_b"])
        self.assertEqual(without.cross_family_groups, 0)

        chunks_with_orig = [chunk(ORIG, "d1", tags=["hd_o"]), *chunks_no_orig]
        metas_with_orig = [meta(ORIG, "2099-01-01"), *metas_no_orig]
        with_orig = dedupe(chunks_with_orig, metas_with_orig)
        self.assertEqual(ids(with_orig.chunks), [f"{VBHN_2}#d1"])
        self.assertEqual(pairs(with_orig), [(f"{ORIG}#d1", f"{VBHN_2}#d1"), (f"{VBHN_1}#d1", f"{VBHN_2}#d1")])
        self.assertEqual(with_orig.chunks[0]["contract_types"], ["hd_a", "hd_b", "hd_o"])
        self.assertEqual(with_orig.cross_family_groups, 0)

    def test_unrelated_documents_keep_both_and_count_one_group(self):
        for metas in (
            [meta(ORIG), meta(OTHER, consolidates="")],
            [meta(ORIG) | {"consolidates": None}, meta(OTHER) | {"consolidates": None}],
            [meta(VBHN_1, consolidates=ORIG), meta(OTHER)],
            [meta(VBHN_1, consolidates=ORIG), meta(OTHER_VBHN, consolidates=OTHER)],
        ):
            with self.subTest(metas=metas):
                chunks = [chunk(metas[0]["doc_id"], "d1"), chunk(metas[1]["doc_id"], "d1")]
                result = dedupe(chunks, metas)
                self.assertEqual(result.chunks, chunks)
                self.assertEqual((result.dropped, result.cross_family_groups), ([], 1))

    def test_group_with_both_same_family_and_unrelated(self):
        metas = [meta(ORIG, "2099-01-01"), meta(VBHN_1, "2099-02-01", consolidates=ORIG), meta(OTHER, "2099-03-01")]
        chunks = [chunk(ORIG, "d1", tags=["hd_a"]), chunk(VBHN_1, "d1"), chunk(OTHER, "d1", tags=["hd_b"])]
        result = dedupe(chunks, metas)
        self.assertEqual(ids(result.chunks), [f"{VBHN_1}#d1", f"{OTHER}#d1"])
        self.assertEqual(pairs(result), [(f"{ORIG}#d1", f"{VBHN_1}#d1")])
        self.assertEqual(result.chunks[0]["contract_types"], ["hd_a"])
        self.assertEqual(result.chunks[1]["contract_types"], ["hd_b"])
        self.assertEqual(result.cross_family_groups, 1)

    def test_same_family_different_periods_both_stay(self):
        metas = [meta(ORIG, "2099-01-01"), meta(VBHN_1, "2099-02-01", consolidates=ORIG)]
        for first, second in ((("2099-01-01", "2099-06-30"), ("2099-07-01", None)),
                              (("2099-01-01", "2099-06-30"), ("2099-03-01", None))):
            chunks = [chunk(ORIG, "d1", *first), chunk(VBHN_1, "d1", *second)]
            result = dedupe(chunks, metas)
            self.assertEqual(result.chunks, chunks)
            self.assertEqual((result.dropped, result.cross_family_groups), ([], 0))

    def test_independent_of_manifest_order_and_repeatable(self):
        metas = [meta(ORIG, "2099-01-01"), meta(VBHN_1, "2099-02-01", consolidates=ORIG),
                 meta(OTHER, "2099-03-01"), meta(OTHER_VBHN, "2099-04-01", consolidates=OTHER)]
        chunks = [
            chunk(ORIG, "d1", tags=["hd_a"]), chunk(VBHN_1, "d1"), chunk(OTHER, "d1"),
            chunk(ORIG, "d2", text="Điều khoản riêng thứ hai dùng kiểm thử."),
            chunk(OTHER_VBHN, "d2", text="Điều khoản riêng thứ hai dùng kiểm thử."),
        ]
        snapshot = copy.deepcopy(chunks)
        first = dedupe(chunks, metas)
        second = dedupe(chunks, metas)
        self.assertEqual(chunks, snapshot)
        self.assertEqual(first, second)
        self.assertEqual((first.cross_family_groups, pairs(first)), (2, [(f"{ORIG}#d1", f"{VBHN_1}#d1")]))
        for order in itertools.permutations(metas):
            ordered = dedupe(chunks, list(order))
            self.assertEqual(ordered, first)


class BuildAndReportFamilyTests(BuildCase):
    real_dedupe = True

    def test_unrelated_decrees_keep_chunks_and_report_counts_groups(self):
        result = self.build(self.add(ORIG), self.add(OTHER, issued_date="2099-02-01"))
        self.assertEqual([c["chunk_id"] for c in result.chunks],
                         [f"{ORIG}#d1", f"{ORIG}#d2", f"{OTHER}#d1", f"{OTHER}#d2"])
        self.assertEqual((result.dropped, result.cross_family_groups), ([], 2))
        report = v2_report.build_report(result, catalog=[], as_of=TODAY, chunks_sha256="0", options=Options())
        self.assertEqual(report["duplicates"]["dropped_count"], 0)
        self.assertEqual(report["duplicates"]["cross_family_group_count"], 2)

    def test_mixed_family_and_appendix_in_build_and_repeatable_report(self):
        vbhn = self.add(VBHN_1, issued_date="2099-02-01", is_consolidated=True, consolidates=ORIG,
                        consolidated_through=["09_2099_ND-CP"], doc_type="vbhn")
        appendix_lines = ("PHỤ LỤC I", "DANH MỤC MẪU", "Mục thử chung cho hai văn bản kiểm thử.")
        app_orig = self.add(f"{ORIG}__pl01", docx(*appendix_lines), doc_type="phu_luc", parent_doc_id=ORIG)
        app_other = self.add(f"{OTHER}__pl01", docx(*appendix_lines), doc_type="phu_luc", parent_doc_id=OTHER)
        records = (self.add(ORIG), vbhn, self.add(OTHER, issued_date="2099-03-01"), app_orig, app_other)

        first = self.build(*records)
        second = self.build(*records)
        self.assertEqual(first.chunks, second.chunks)
        self.assertEqual((first.dropped, first.cross_family_groups), (second.dropped, second.cross_family_groups))
        self.assertEqual(pairs(first), [(f"{ORIG}#d1", f"{VBHN_1}#d1"), (f"{ORIG}#d2", f"{VBHN_1}#d2")])
        self.assertEqual(first.cross_family_groups, 3)  # d1, d2, and the matching appendix across ORIG and OTHER
        self.assertIn(f"{ORIG}#pl01", ids(first.chunks))
        self.assertIn(f"{OTHER}#pl01", ids(first.chunks))

        rep_a = json.dumps(
            v2_report.build_report(first, catalog=[], as_of=TODAY, chunks_sha256="0", options=Options()),
            sort_keys=True, ensure_ascii=False,
        )
        rep_b = json.dumps(
            v2_report.build_report(second, catalog=[], as_of=TODAY, chunks_sha256="0", options=Options()),
            sort_keys=True, ensure_ascii=False,
        )
        self.assertEqual(rep_a, rep_b)
        self.assertEqual(json.loads(rep_a)["duplicates"]["cross_family_group_count"], 3)


if __name__ == "__main__":
    unittest.main()
