"""Independent checks of T085 chunks and IngestReport (spec 002 FR-041 items 2-5, research R12, data-model §6, §9)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import (
    _CIRC, _CIRC_LINES, _G1, _G2, _G3, _GUIDE, _LAW_A, _LAW_B, _LAW_LINES, _OTHER, _R1, _R2, _R3, _R4, _TXT,
    GuidanceChunkCase, _dec_rel, _guide_rel,
)

_D = "2097-03-01"
_POINTS = ("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Hướng dẫn chi tiết", f"1. {_TXT}", f"a) {_TXT}", f"b) {_TXT}",
           f"2. {_TXT}", "Điều 3. Nội dung khác", _TXT)
_DEC2 = "09_2099_ND-CP"
_CIRC2 = "10_2099_TT-BLDTBXH"
_PL = f"{_GUIDE}__pl01"


def _rel(rel_id: str, rtype: str, target: str, loc: str | None, day: str = _D, src: str = _LAW_B, **more) -> dict:
    return fm.relation(rel_id, type=rtype, source_doc_id=src, target_doc_id=target, target_locator=loc,
                       effective_from=day, **more)


def _continues(rel_id: str, target: str, loc: str | None) -> dict:
    return _dec_rel(rel_id, "continues", target, {"change": _R1, "from": _D}, target_loc=loc)


_AMEND = _rel(_R1, "amends", _LAW_A, "d54")
_GUIDES = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
_CIRC_GUIDES = _guide_rel(_G2, _CIRC, _GUIDE, "d1", "d2")


class _Case(GuidanceChunkCase):
    def _law(self, **changes) -> dict:
        return self._doc(_LAW_A, _LAW_LINES, doc_type="luat", **changes)

    def _circular(self, doc_id: str = _CIRC) -> dict:
        return self._doc(doc_id, _CIRC_LINES, doc_type="thong_tu")

    def _appendix(self) -> dict:
        return self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                        valid_from="2095-06-01", issued_date="2095-05-01")

    def _chunks(self, *records, relations, doc_id: str = _GUIDE) -> dict[str, dict]:
        return self._by_loc(self.build(*records, relations=relations), doc_id)


class PartialDecisionTests(_Case):
    # R12: ends_guidance closes "như repeals"; a point alone sets no valid_to on the rest of its Khoản.
    @unittest.expectedFailure
    def test_ending_one_point_does_not_close_the_whole_clause(self):
        law, guide = self._law(), self._doc(_GUIDE, _POINTS)
        repeal = _rel(_R2, "repeals", _GUIDE, "d2k1pa", src=_OTHER)
        self.assertIsNone(self._chunks(law, guide, relations=[_GUIDES, repeal])["d2k1"]["valid_to"])
        end = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k1pa",
                       effective_from=_D, src=_LAW_B)
        self.assertIsNone(self._chunks(law, guide, relations=[_GUIDES, _AMEND, end])["d2k1"]["valid_to"])

    # spec 001 FR-017, research R12: a relation with partial = true sets no valid_to.
    @unittest.expectedFailure
    def test_partial_ends_guidance_does_not_close_the_article(self):
        end = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2",
                       effective_from=_D, src=_LAW_B) | {"partial": True}
        chunks = self._chunks(self._law(), self._doc(_GUIDE), relations=[_GUIDES, _AMEND, end])
        self.assertIsNone(chunks["d2"]["valid_to"])

    # FR-041 ý 3: a decision clears only its part; Khoản 2 has none but shares the chunk with Khoản 1.
    @unittest.expectedFailure
    def test_continuing_one_clause_keeps_the_other_clause_pending(self):
        chunks = self._chunks(self._law(), self._doc(_GUIDE),
                              relations=[_GUIDES, _AMEND, _continues(_R2, _GUIDE, "d2k1")])
        self.assertTrue([c for loc, c in chunks.items() if loc.startswith("d2") and "guidance_pending" in c])

    # Same rule one level down: point b) has no decision.
    @unittest.expectedFailure
    def test_continuing_one_point_keeps_the_clause_pending(self):
        law, guide = self._law(), self._doc(_GUIDE, _POINTS)
        cut = _rel(_R3, "amends", _GUIDE, "d2k1", "2096-01-01", _OTHER, partial=True)
        self.assertIn("guidance_pending", self._chunks(law, guide, relations=[_GUIDES, _AMEND, cut])["d2k1"])
        relations = [_GUIDES, _AMEND, cut, _continues(_R2, _GUIDE, "d2k1pa")]
        self.assertIn("guidance_pending", self._chunks(law, guide, relations=relations)["d2k1"])

    # FR-041 ý 3: a decision on the appendix filed apart is about that appendix, not about the body.
    @unittest.expectedFailure
    def test_decision_on_a_separate_appendix_does_not_clear_the_body(self):
        chunks = self._chunks(self._law(), self._doc(_GUIDE), self._appendix(),
                              relations=[_GUIDES, _AMEND, _continues(_R2, _PL, None)])
        self.assertIn("guidance_pending", chunks["d2"])


class UnbuiltAndAppendixTests(_Case):
    def _blocked_chain(self, extra: list[dict]):
        guide = self._doc(_GUIDE) | {"file_sha256": "f" * 64}
        res = self.build(self._law(), guide, self._circular(), relations=[_GUIDES, _CIRC_GUIDES, _AMEND, *extra])
        self.assertEqual([b.doc_id for b in res.blocked], [_GUIDE])
        return res

    # FR-041 ý 2, ý 3: Điều 2 of the decree stays pending, so the circular guiding it does too.
    @unittest.expectedFailure
    def test_decision_on_another_article_of_a_blocked_decree_does_not_clear_the_circular(self):
        def pending(res):
            return [c for c in res.chunks if c["doc_id"] == _CIRC and "guidance_pending" in c]
        self.assertTrue(pending(self._blocked_chain([])))
        self.assertTrue(pending(self._blocked_chain([_continues(_R2, _GUIDE, "d3")])))

    # FR-041 ý 2, ý 4: every guiding part is listed in IngestReport on every run, whether or not it gave chunks.
    @unittest.expectedFailure
    def test_blocked_guiding_text_is_still_listed_in_the_report(self):
        guide = self._doc(_GUIDE) | {"file_sha256": "f" * 64}
        _, report = self._report(self._law(), guide, relations=[_GUIDES, _AMEND])
        self.assertIn(_GUIDE, [x["doc_id"] for x in report["guidance_pending"]])

    # FR-041 ý 2: a line to the whole law reaches every part of the guiding text, its appendix file included.
    @unittest.expectedFailure
    def test_separate_appendix_of_a_guiding_text_is_pending(self):
        whole = _guide_rel(_G1, _GUIDE, _LAW_A)
        res = self.build(self._law(), self._doc(_GUIDE), self._appendix(), relations=[whole, _AMEND])
        self.assertEqual(res.blocked, [])
        appendix = [c for c in res.chunks if c["chunk_id"].split("#")[1].startswith("pl")]
        self.assertTrue(appendix)
        for chunk in appendix:
            self.assertIn("guidance_pending", chunk)


class CountingTests(_Case):
    def test_end_written_by_the_repeal_itself_is_counted_once(self):
        law = self._law(valid_to="2097-02-28")
        repeal = _rel(_R1, "replaces", _LAW_A, None)
        _, report = self._report(law, self._doc(_GUIDE), relations=[_GUIDES, repeal])
        self.assertEqual([(x["locator"], x["change"]) for x in report["guidance_pending"]], [("d2", _R1)])

    def test_part_whose_last_day_is_d_is_listed_and_one_ending_before_d_is_not(self):
        law, guide = self._law(), self._doc(_GUIDE)
        for first_day_gone, listed in (("2097-03-02", True), (_D, False)):
            with self.subTest(first_day_gone=first_day_gone):
                end = _rel(_R4, "repeals", _GUIDE, "d2", first_day_gone, _OTHER)
                res, report = self._report(law, guide, relations=[_GUIDES, _AMEND, end])
                self.assertEqual("guidance_pending" in self._by_loc(res)["d2"], listed)
                self.assertEqual([x["locator"] for x in report["guidance_pending"]], ["d2"] if listed else [])

    def test_two_branches_are_decided_apart_and_nothing_gets_an_end_date(self):
        second = _guide_rel(_G3, _DEC2, _LAW_A, "d2", "d54")
        circ2 = _guide_rel("d" * 16, _CIRC2, _DEC2, "d1", "d2")
        relations = [_GUIDES, second, _CIRC_GUIDES, circ2, _AMEND, _continues(_R2, _GUIDE, "d2")]
        res, report = self._report(self._law(), self._doc(_GUIDE), self._doc(_DEC2), self._circular(),
                                   self._circular(_CIRC2), relations=relations, as_of=date(2097, 2, 1))
        self.assertEqual({x["doc_id"] for x in report["guidance_pending"]}, {_DEC2, _CIRC2})
        self.assertNotIn("guidance_pending", self._by_loc(res, _CIRC)["d1"])
        for chunk in res.chunks:
            if chunk["doc_id"] != _LAW_A:
                self.assertIsNone(chunk["valid_to"], chunk["chunk_id"])


if __name__ == "__main__":
    unittest.main()
