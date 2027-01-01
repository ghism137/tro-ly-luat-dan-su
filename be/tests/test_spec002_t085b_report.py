"""T085b threshold, valid_from, VBHN rewrite, byte stability, and IngestReport tests."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_chunker, v2_report
from intake.status_rules import EXPIRED, IN_FORCE, PARTLY, conclude_status
from tests import fixtures_manifest as fm
from tests.test_spec002_t085b_chunks import (
    _G1, _G2, _GUIDE, _GUIDE_LINES, _GUIDE_VBHN, _LAW_A, _LAW_B, _LAW_C, _LAW_LINES, _OTHER,
    _R1, _R2, _R3, GuidanceChunkCase, _guide_rel, _quote,
)


class ThresholdValidFromAndPurityTests(GuidanceChunkCase):
    def test_2025_07_01_boundary_and_day_before_and_earliest_on_chunk(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat", valid_from="2020-01-01", issued_date="2019-12-01")
        guide = self._doc(_GUIDE, valid_from="2021-01-01", issued_date="2020-12-01")
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g_rel2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d3", "d55")
        before = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                             target_locator="d54", effective_from="2025-06-30")
        on_day = fm.relation(_R2, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                             target_locator="d55", effective_from="2025-07-01")
        later = fm.relation(_R3, type="amends", source_doc_id=_LAW_C, target_doc_id=_LAW_A,
                            target_locator="d54", effective_from="2026-01-01")

        res, rep = self._report(law_a, guide, relations=[g_rel, g_rel2, before, on_day, later],
                                as_of=date(2025, 6, 1))
        chunks = self._by_loc(res)
        self.assertEqual(chunks["d2"]["guidance_pending"], {"from": "2026-01-01", "guides": _G1, "change": _R3})
        self.assertEqual(chunks["d3"]["guidance_pending"], {"from": "2025-07-01", "guides": _G2, "change": _R2})
        self.assertEqual([x["from"] for x in rep["guidance_pending"]], ["2025-06-30", "2025-07-01", "2026-01-01"])

        res2, rep2 = self._report(law_a, guide, relations=[g_rel, before], as_of=date(2025, 6, 1))
        self.assertNotIn("guidance_pending", self._by_loc(res2)["d2"])
        self.assertEqual(len(rep2["guidance_pending"]), 1)

    def test_valid_from_before_equal_after_d_and_vbhn_rewrites_vs_partial(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat", valid_from="2020-01-01", issued_date="2019-12-01")
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        amd_law = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                              target_locator="d54", effective_from="2027-03-01")

        for v_from, expected in (("2027-02-28", True), ("2027-03-01", False), ("2027-03-02", False)):
            with self.subTest(valid_from=v_from):
                guide = self._doc(_GUIDE, valid_from=v_from, issued_date="2027-01-01")
                res, rep = self._report(law_a, guide, relations=[g_rel, amd_law])
                self.assertEqual("guidance_pending" in self._by_loc(res)["d2"], expected)
                self.assertEqual(bool(rep["guidance_pending"]), expected)

        vbhn = self._doc(_GUIDE_VBHN, _GUIDE_LINES, doc_type="vbhn", valid_from="2021-01-01",
                         issued_date="2027-03-01", is_consolidated=True, consolidates=_GUIDE,
                         consolidated_through=[_OTHER],
                         provenance={**fm.document_meta(_GUIDE_VBHN)["provenance"],
                                     "consolidates": _quote(_GUIDE), "consolidated_through": _quote(_OTHER)})
        rewrite_k1 = fm.relation(_R2, type="amends", source_doc_id=_OTHER, target_doc_id=_GUIDE,
                                 target_locator="d2k1", effective_from="2027-03-01")
        res_v, rep_v = self._report(law_a, vbhn, relations=[g_rel, amd_law, rewrite_k1])
        chunks_v = self._by_loc(res_v, _GUIDE_VBHN)
        self.assertNotIn("guidance_pending", chunks_v["d2k1"])
        self.assertEqual(chunks_v["d2k2"]["guidance_pending"], {"from": "2027-03-01", "guides": _G1, "change": _R1})
        self.assertEqual([x["locator"] for x in rep_v["guidance_pending"]], ["d2k2"])

        for minor_rel in (
            fm.relation(_R2, type="amends", source_doc_id=_OTHER, target_doc_id=_GUIDE,
                        target_locator="d2k1", effective_from="2027-03-01", partial=True),
            fm.relation(_R2, type="supplements", source_doc_id=_OTHER, target_doc_id=_GUIDE,
                        target_locator="d2k1", effective_from="2027-03-01"),
        ):
            with self.subTest(minor=minor_rel["type"], partial=minor_rel.get("partial")):
                res_m, _ = self._report(law_a, vbhn, relations=[g_rel, amd_law, minor_rel])
                chunks_m = self._by_loc(res_m, _GUIDE_VBHN)
                self.assertEqual(chunks_m["d2k1"]["valid_from"], "2027-03-01")
                self.assertEqual(chunks_m["d2k1"]["guidance_pending"]["from"], "2027-03-01")

    def test_unrelated_document_chunks_stay_byte_identical(self):
        unrelated = self._doc(_OTHER)
        self.manifest(unrelated)
        with contextlib.redirect_stderr(io.StringIO()):
            v2_chunker.main(["--out", str(self.out), "--as-of", "2099-01-01"])
        baseline = self.out.read_bytes()

        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        amd = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                          target_locator="d54", effective_from="2097-03-01")
        res, _ = self._report(unrelated, law_a, guide, relations=[g_rel, amd])
        only_other = [c for c in res.chunks if c["doc_id"] == _OTHER]
        after = (json.dumps(only_other, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
        self.assertEqual(after, baseline)

    def test_report_sorted_by_d_and_days_remaining_uses_as_of_only(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g1 = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d3", "d55")
        later = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                            target_locator="d54", effective_from="2098-05-01")
        sooner = fm.relation(_R2, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                             target_locator="d55", effective_from="2097-03-01")
        self.manifest(law_a, guide, relations=[g1, g2, later, sooner])
        with contextlib.redirect_stderr(io.StringIO()):
            v2_chunker.main(["--out", str(self.out), "--as-of", "2097-02-01"])
        chunks_a = self.out.read_bytes()
        rep_a = json.loads(self.out.with_name(v2_report.REPORT_NAME).read_bytes())

        with contextlib.redirect_stderr(io.StringIO()):
            v2_chunker.main(["--out", str(self.out), "--as-of", "2097-03-11"])
        chunks_b = self.out.read_bytes()
        rep_b = json.loads(self.out.with_name(v2_report.REPORT_NAME).read_bytes())

        self.assertEqual(chunks_a, chunks_b)
        self.assertEqual([x["from"] for x in rep_a["guidance_pending"]], ["2097-03-01", "2098-05-01"])
        self.assertEqual([x["days_remaining"] for x in rep_a["guidance_pending"]], [28, 454])
        self.assertEqual([x["days_remaining"] for x in rep_b["guidance_pending"]], [-10, 416])


class StatusRulesContinuesTests(unittest.TestCase):
    def test_continues_effective_to_before_and_after_mark(self):
        cont_past = {"relation_id": "1" * 16, "type": "continues", "source_doc_id": _OTHER, "source_locator": None,
                     "target_doc_id": _GUIDE, "target_locator": None, "effective_from": None,
                     "effective_to": "2099-05-31", "resolves": {"change": "0" * 16, "from": "2099-03-01"},
                     "provenance": {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-30",
                                    "evidence": "Văn bản số 06/2099/NĐ-CP"}}
        res_past = conclude_status(status_as_of="2099-06-01", catalog_status=IN_FORCE, valid_from="2095-01-01",
                                   relations=[cont_past])
        self.assertEqual((res_past.status, res_past.valid_to), (EXPIRED, "2099-05-31"))

        cont_part = {**cont_past, "target_locator": "d4"}
        res_part = conclude_status(status_as_of="2099-06-01", catalog_status=IN_FORCE, valid_from="2095-01-01",
                                   relations=[cont_part])
        self.assertEqual(res_part.status, PARTLY)

        cont_future = {**cont_past, "effective_to": "2099-12-31"}
        res_fut = conclude_status(status_as_of="2099-06-01", catalog_status=IN_FORCE, valid_from="2095-01-01",
                                  relations=[cont_future])
        self.assertIsNone(res_fut.status)


if __name__ == "__main__":
    unittest.main()
