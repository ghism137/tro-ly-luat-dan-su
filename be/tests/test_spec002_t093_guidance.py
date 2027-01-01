"""T093 item 1: a law that ends whole reaches every Điều of the texts guiding it, except a Điều that guides only
another text (spec 002 FR-041 item 2)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import (
    _CIRC, _CIRC_LINES, _GUIDE, _GUIDE_LINES, _GUIDE_VBHN, _LAW_A, _LAW_B, _LAW_LINES, _OTHER, _R1,
    GuidanceChunkCase, _guide_rel, _quote,
)

_D = "2097-03-01"
_LAW_2 = "13_2095_QH21"
_PL = f"{_GUIDE}__pl01"
_ALL, _CIRC_ALL = ["d1", "d2", "d3"], ["d1", "d2"]
_G = [str(n) * 16 for n in (5, 6, 7, 8, 9)]


def _change(rtype: str, target: str, loc: str | None, rel_id: str = _R1) -> dict:
    return fm.relation(rel_id, type=rtype, source_doc_id=_LAW_B, target_doc_id=target, target_locator=loc,
                       effective_from=_D)


_END_A = _change("replaces", _LAW_A, None)
_A_D1 = _guide_rel(_G[0], _GUIDE, _LAW_A, "d1", "d54")
_A_D2 = _guide_rel(_G[1], _GUIDE, _LAW_A, "d2", "d55")
_2_D2 = _guide_rel(_G[2], _GUIDE, _LAW_2, "d2", "d54")
_CIRC_D1 = _guide_rel(_G[3], _CIRC, _GUIDE, "d1", "d1")


class _Case(GuidanceChunkCase):
    def _law(self, doc_id: str = _LAW_A, **changes) -> dict:
        return self._doc(doc_id, _LAW_LINES, doc_type="luat", **changes)

    def _circular(self) -> dict:
        return self._doc(_CIRC, _CIRC_LINES, doc_type="thong_tu")

    def _run(self, *records, relations) -> dict[str, list[str]]:
        """Places with `guidance_pending` of each document; the report lists the same places."""
        result, report = self._report(*records, relations=relations)
        self._by_loc(result)
        labelled: dict[str, list[str]] = {}
        for chunk in result.chunks:
            if "guidance_pending" in chunk:
                labelled.setdefault(chunk["doc_id"], []).append(chunk["chunk_id"].split("#")[1])
        listed = {(x["doc_id"], x["locator"]) for x in report["guidance_pending"]}
        self.assertEqual(listed, {(d, loc) for d, locs in labelled.items() for loc in locs})
        return labelled


class ArticleLinesOnlyTests(_Case):
    def test_law_that_ends_whole_lists_every_article(self):
        self.assertEqual(self._run(self._law(), self._doc(_GUIDE), relations=[_A_D1, _A_D2, _END_A]),
                         {_GUIDE: _ALL})

    def test_law_that_expires_by_itself_lists_every_article(self):
        law = self._law(valid_to="2097-02-28")
        self.assertEqual(self._run(law, self._doc(_GUIDE), relations=[_A_D2]), {_GUIDE: _ALL})

    def test_change_of_one_article_lists_only_the_article_guiding_it(self):
        for rtype, loc in (("amends", "d55"), ("repeals", "d55")):
            with self.subTest(rtype=rtype):
                relations = [_A_D1, _A_D2, _change(rtype, _LAW_A, loc)]
                self.assertEqual(self._run(self._law(), self._doc(_GUIDE), relations=relations), {_GUIDE: ["d2"]})

    def test_article_guiding_only_the_other_law_is_left_out(self):
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE))
        first = self._run(*records, relations=[_A_D1, _2_D2, _END_A])
        self.assertEqual(first, {_GUIDE: ["d1", "d3"]})
        other = self._run(*records, relations=[_A_D1, _2_D2, _change("replaces", _LAW_2, None)])
        self.assertEqual(other, {_GUIDE: ["d2", "d3"]})

    def test_article_with_a_line_to_both_laws_waits_for_either(self):
        both = _guide_rel(_G[4], _GUIDE, _LAW_A, "d2", "d55")
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE))
        self.assertEqual(self._run(*records, relations=[_2_D2, both, _A_D1, _END_A]), {_GUIDE: _ALL})
        self.assertEqual(self._run(*records, relations=[_2_D2, both, _A_D1, _change("replaces", _LAW_2, None)]),
                         {_GUIDE: ["d2", "d3"]})

    def test_clause_line_to_the_other_law_leaves_out_its_whole_article(self):
        line = _guide_rel(_G[2], _GUIDE, _LAW_2, "d2k1", "d54")
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE))
        self.assertEqual(self._run(*records, relations=[_A_D1, line, _END_A]), {_GUIDE: ["d1", "d3"]})

    def test_b4_lists_the_same_articles(self):
        law, other, guide = self._law(), self._law(_LAW_2), self._doc(_GUIDE)
        nodes = [{"locator": loc, "level": "dieu"} for loc in _ALL]
        inputs = SimpleNamespace(intake={"doc_id": _GUIDE}, approved_relations=[], structure={"nodes": nodes})
        items = b4_guidance_affected(inputs, [_A_D1, _2_D2], [_END_A], [law, other], guide, None)
        self.assertEqual(len(items), 1)
        self.assertIn("tại d1, d3)", items[0]["detail"])


class LowerLevelTests(_Case):
    def _chain(self, *relations) -> dict[str, list[str]]:
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE), self._circular())
        return self._run(*records, relations=list(relations))

    def test_decree_waiting_as_a_whole_passes_that_on(self):
        self.assertEqual(self._chain(_A_D1, _CIRC_D1, _END_A), {_GUIDE: _ALL, _CIRC: _CIRC_ALL})

    def test_decree_with_an_article_left_out_passes_on_by_article(self):
        # d2 of the decree guides the other law only, so the decree is not waiting as a whole.
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A), {_GUIDE: ["d1", "d3"], _CIRC: ["d1"]})

    def test_circular_article_guiding_only_another_decree_is_left_out(self):
        elsewhere = _guide_rel(_G[4], _CIRC, _OTHER, "d2", "d1")
        self.assertEqual(self._chain(_A_D1, _CIRC_D1, elsewhere, _END_A), {_GUIDE: _ALL, _CIRC: ["d1"]})

    def test_circular_with_article_lines_under_a_repealed_decree(self):
        repeal = _change("replaces", _GUIDE, None)
        self.assertEqual(self._run(self._doc(_GUIDE), self._circular(), relations=[_CIRC_D1, repeal]),
                         {_CIRC: _CIRC_ALL})


class AppendixAndMergedTests(_Case):
    def _appendix(self) -> dict:
        return self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                        valid_from="2095-06-01", issued_date="2095-05-01")

    def _pending(self, *records, relations) -> set[str]:
        result = self.build(*records, relations=relations)
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        return {c["chunk_id"].split("#")[1].split("-")[0] for c in result.chunks
                if c["doc_id"] == _GUIDE and "guidance_pending" in c}

    def test_separate_appendix_waits_with_the_body(self):
        records = (self._law(), self._doc(_GUIDE), self._appendix())
        self.assertEqual(self._pending(*records, relations=[_A_D1, _END_A]), {*_ALL, "pl01"})

    def test_separate_appendix_guiding_only_the_other_law_does_not(self):
        line = _guide_rel(_G[2], _PL, _LAW_2)
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE), self._appendix())
        self.assertEqual(self._pending(*records, relations=[_A_D1, line, _END_A]), set(_ALL))

    def test_consolidated_text_of_the_guiding_decree(self):
        merged = self._doc(_GUIDE_VBHN, _GUIDE_LINES, doc_type="vbhn", is_consolidated=True, consolidates=_GUIDE,
                           consolidated_through=[_OTHER],
                           provenance={**fm.document_meta(_GUIDE_VBHN)["provenance"],
                                       "consolidates": _quote(_GUIDE), "consolidated_through": _quote(_OTHER)})
        records = (self._law(), self._law(_LAW_2), merged)
        self.assertEqual(self._run(*records, relations=[_A_D1, _2_D2, _END_A]), {_GUIDE_VBHN: ["d1", "d3"]})


if __name__ == "__main__":
    unittest.main()
