"""Nearby and reverse variants of the date faults of the second check in chunks and B4 (spec 002 FR-041 items 2
to 4, research R12). Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import test_spec002_t093_recheck as recheck  # its classes are not imported, or they would run twice
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import _CIRC, _GUIDE, _GUIDE_LINES, _GUIDE_VBHN, _LAW_B, _OTHER, _R1, _R2
from tests.test_spec002_t093_guidance import _A_D1, _CIRC_ALL, _CIRC_D1, _D, _END_A, _PL, _change
from tests.test_spec002_t093_recheck import _LAST, _NEW, _move, _Recheck

_NEWER_VBHN = "17_VBHN-VPQH"


class WholeByTheConsolidatedTextTests(_Recheck):
    def _waits(self, *decrees, rewritten: bool) -> set[str]:
        change = _change("amends", _GUIDE, "d2", _R2) | {"source_doc_id": _OTHER}
        relations = [_A_D1, _CIRC_D1, _END_A, *([change] if rewritten else [])]
        found = self._state(_CIRC, self._law(), self._circular(), *decrees, relations=relations)
        return {loc for loc, (_, day) in found.items() if day}

    def test_nothing_rewritten_waits_whole_with_both_texts_stored(self):
        merged = self._merged(_GUIDE_VBHN, _GUIDE, _GUIDE_LINES)
        self.assertEqual(self._waits(self._doc(_GUIDE), merged, rewritten=False), set(_CIRC_ALL))

    def test_two_consolidated_texts_are_read_as_one(self):
        older = self._merged(_GUIDE_VBHN, _GUIDE, _GUIDE_LINES)
        newer = self._merged(_NEWER_VBHN, _GUIDE, _GUIDE_LINES, issued_date="2097-06-01")
        self.assertEqual(self._waits(self._doc(_GUIDE), older, newer, rewritten=True), {"d1"})


class OutlivingPositionTests(_Recheck):
    _both = recheck.PositionLastsLongerTests._both
    _longer = recheck.PositionLastsLongerTests._longer
    _far = recheck.PositionLastsLongerTests._far

    def test_one_article_outlives_the_text_and_another_ends_before_it(self):
        exceptions = [self._longer("d2", valid_to="2096-01-01"), self._longer("d3")]
        guide = self._doc(_GUIDE, valid_to=_LAST, effective_exceptions=exceptions)
        self.assertEqual(self._both(guide), ({"d3"}, {"d3"}))

    def test_an_article_of_a_law_closed_by_another_text_adds_no_later_change(self):
        law = self._law(effective_exceptions=[self._longer("d54")])
        done = [{"resolves": {"change": _R1, "from": _D}, "note": "Điều 54 còn", "checked_at": "2096-05-30"}]
        found = self._state(_GUIDE, law, self._doc(_GUIDE), relations=[{**_A_D1, "unaffected_by": done}, _END_A])
        self.assertEqual(found["d1"], (None, None))


class CopiedEndOfAnAppendixAloneTests(_Recheck):
    def test_an_end_of_the_appendix_alone_leaves_the_parent(self):
        ends = _change("replaces", _PL, None)
        guide = self._doc(_GUIDE, valid_to=_LAST)
        appendix = self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                            valid_from="2095-06-01", issued_date="2095-05-01")
        appendix["valid_to"] = _LAST
        appendix["provenance"]["valid_to"] = ends["provenance"]
        result = self.build(self._law(_LAW_B, valid_from=_D), guide, appendix,
                            relations=[ends, _move(_LAW_B, new_valid_from=_NEW)])
        self.assertEqual({loc: c["valid_to"] for loc, c in self._by_loc(result).items()},
                         {"d1": _LAST, "d2": _LAST, "d3": _LAST, "pl01": "2097-04-30"})


if __name__ == "__main__":
    unittest.main()
