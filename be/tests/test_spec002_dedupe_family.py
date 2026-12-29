"""T077, independent check written from spec 002: FR-007, SC-001, US3 case 5, data-model §6, §9, §12. Made-up data."""

import itertools
import json
import unittest
from datetime import date

from ingestion import v2_build, v2_report
from ingestion.v2_dedupe import dedupe
from ingestion.v2_split import Options
from tests.test_ingestion_v2_build import BuildCase, docx
from tests.test_ingestion_v2_dedupe import chunk, ids, meta, pairs

ORIG = "01_2099_ND-CP"
OTHER = "02_2099_ND-CP"
AMENDER = "09_2099_ND-CP"
VBHN_1 = "01_2099_VBHN-ABC"
VBHN_2 = "02_2099_VBHN-ABC"
APPENDIX = ("PHỤ LỤC I", "DANH MỤC MẪU", "Mục thử dùng chung trong phụ lục giả lập của nhóm kiểm thử.")


class SpecFamilyBuildTests(BuildCase):
    real_dedupe = True

    def vbhn(self, doc_id=VBHN_1, issued="2099-02-01", base=ORIG, **changes):
        return self.add(doc_id, issued_date=issued, doc_type="vbhn", is_consolidated=True, consolidates=base,
                        consolidated_through=[AMENDER], **changes)

    def report(self, result):
        return v2_report.build_report(result, catalog=[], as_of=date(2099, 4, 1), chunks_sha256="0",
                                      options=Options())["duplicates"]

    def assert_sc001(self, result, families):
        """SC-001: no two documents of one family share text and period."""
        keys = [(families.get(c["doc_id"], c["doc_id"]), c["content_hash"], c["valid_from"], c["valid_to"], c["doc_id"])
                for c in result.chunks]
        for first, second in itertools.combinations(keys, 2):
            self.assertFalse(first[:4] == second[:4] and first[4] != second[4], (first, second))

    def test_contract_types_stay_inside_their_family(self):
        records = [self.add(), self.vbhn(), self.add(OTHER, issued_date="2099-03-01")]
        self.manifest(*records)
        base = {"locator": "d1", "loai": "noi_dung", "muc_do": "bat_buoc",
                "evidence": "Quy tắc mẫu dùng cho kiểm thử", "verified_by": "thanh-vien-gia"}
        rows = [base | {"contract_type": "hd_goc", "doc_id": ORIG},
                base | {"contract_type": "hd_khac", "doc_id": OTHER}]
        (self.folder / "contract_requirements.json").write_text(json.dumps(rows), encoding="utf-8")
        result = v2_build.build(Options.from_env())
        tags = {c["chunk_id"]: c.get("contract_types") or [] for c in result.chunks}
        self.assertEqual(tags, {f"{VBHN_1}#d1": ["hd_goc"], f"{VBHN_1}#d2": [],
                                f"{OTHER}#d1": ["hd_khac"], f"{OTHER}#d2": []})
        self.assertEqual(result.cross_family_groups, 2)
        self.assert_sc001(result, {VBHN_1: ORIG})

    def test_wider_period_of_another_family_removes_nothing(self):
        result = self.build(self.add(), self.add(OTHER, valid_from="2099-01-01", issued_date="2099-04-01"))
        self.assertEqual(len(result.chunks), 4)
        self.assertEqual({c["valid_from"] for c in result.chunks if c["doc_id"] == OTHER}, {"2099-01-01"})
        self.assertEqual((result.dropped, self.report(result)["cross_family_group_count"]), ([], 2))

    def test_amender_named_in_consolidated_through_is_not_family(self):
        result = self.build(self.vbhn(), self.add(AMENDER, issued_date="2099-01-15"))
        self.assertEqual(ids(result.chunks), [f"{VBHN_1}#d1", f"{VBHN_1}#d2", f"{AMENDER}#d1", f"{AMENDER}#d2"])
        self.assertEqual((result.dropped, result.cross_family_groups), ([], 2))

    def test_two_consolidated_texts_whose_original_is_not_in_the_store(self):
        result = self.build(self.vbhn(), self.vbhn(VBHN_2, "2099-03-01"))
        self.assertEqual(ids(result.chunks), [f"{VBHN_2}#d1", f"{VBHN_2}#d2"])
        self.assertEqual(pairs(result), [(f"{VBHN_1}#d{n}", f"{VBHN_2}#d{n}") for n in (1, 2)])
        self.assertEqual(self.report(result)["cross_family_group_count"], 0)
        self.assert_sc001(result, {VBHN_1: ORIG, VBHN_2: ORIG})

    def test_appendix_files_of_original_and_consolidated(self):
        records = [self.add(), self.vbhn()]
        records += [self.add(f"{parent}__pl01", docx(*APPENDIX), doc_type="phu_luc", parent_doc_id=parent)
                    for parent in (ORIG, VBHN_1)]
        result = self.build(*records)
        self.assertEqual(result.blocked, [])
        self.assertEqual(ids(result.chunks), [f"{VBHN_1}#d1", f"{VBHN_1}#d2", f"{VBHN_1}#pl01"])
        self.assertIn((f"{ORIG}#pl01", f"{VBHN_1}#pl01"), pairs(result))
        self.assertEqual(self.report(result)["dropped_count"], 3)
        self.assert_sc001(result, {VBHN_1: ORIG})

    def test_manifest_order_does_not_change_what_stays(self):
        records = [self.add(), self.vbhn(), self.vbhn(VBHN_2, "2099-03-01"), self.add(OTHER)]
        seen = []
        for order in (records, records[::-1], records[2:] + records[:2]):
            result = self.build(*order)
            self.assert_sc001(result, {VBHN_1: ORIG, VBHN_2: ORIG})
            seen.append((sorted(ids(result.chunks)), pairs(result), result.cross_family_groups))
        self.assertEqual(seen[0], (sorted(f"{d}#d{n}" for d in (VBHN_2, OTHER) for n in (1, 2)),
                                   sorted((f"{d}#d{n}", f"{VBHN_2}#d{n}") for d in (ORIG, VBHN_1) for n in (1, 2)), 2))
        self.assertEqual(seen[1:], seen[:1] * 2)


class SpecGroupCountTests(unittest.TestCase):
    def test_repeats_inside_documents_of_two_families_count_one_group(self):
        chunks = [chunk(ORIG, "d1"), chunk(ORIG, "d2"), chunk(OTHER, "d1"), chunk(OTHER, "d2")]
        result = dedupe(chunks, [meta(ORIG), meta(OTHER)])
        self.assertEqual(result.chunks, chunks)
        self.assertEqual((result.cross_family_groups, len(result.repeated)), (1, 2))


if __name__ == "__main__":
    unittest.main()
