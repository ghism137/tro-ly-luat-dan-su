"""T093: an Điều that guides only another text is never listed for this one, and a text whose every Điều waits, each
for a different ended law, passes that on as a whole (spec 002 FR-041 item 2)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import fixtures_manifest as fm
from tests.test_spec002_t085b_chunks import (_CIRC, _GUIDE, _LAW_A, _LAW_B, _OTHER, _R1, _R2, _R3, _dec_rel,
                                             _guide_rel)
from tests.test_spec002_t093_guidance import _2_D2, _A_D1, _ALL, _CIRC_ALL, _CIRC_D1, _D, _LAW_2, _Case, _change

_LATER = "2098-03-01"
_A_WHOLE = _guide_rel("a" * 16, _GUIDE, _LAW_A)
_2_D3 = _guide_rel("b" * 16, _GUIDE, _LAW_2, "d3", "d54")
_END_A = _change("replaces", _LAW_A, None)


def _end_2(day: str = _D, rel_id: str = _R2) -> dict:
    return fm.relation(rel_id, type="replaces", source_doc_id=_LAW_B, target_doc_id=_LAW_2, target_locator=None,
                       effective_from=day)


class ArticleGuidingOnlyAnotherTextTests(_Case):
    def _decree(self, *relations):
        return self._run(self._law(), self._law(_LAW_2), self._doc(_GUIDE), relations=list(relations))

    def test_line_for_the_whole_decree_does_not_reach_it(self):
        for change in (_END_A, _change("amends", _LAW_A, "d54")):
            with self.subTest(change["type"]):
                self.assertEqual(self._decree(_A_WHOLE, _2_D3, change), {_GUIDE: ["d1", "d2"]})

    def test_it_waits_for_its_own_law_and_when_it_also_guides_this_one(self):
        self.assertEqual(self._decree(_A_WHOLE, _2_D3, _change("amends", _LAW_2, "d54")), {_GUIDE: ["d3"]})
        both = _guide_rel("c" * 16, _GUIDE, _LAW_A, "d3", "d55")
        self.assertEqual(self._decree(_A_WHOLE, _2_D3, both, _END_A), {_GUIDE: _ALL})


class TwoLawsEndTests(_Case):
    """The decree: d1, d3 guide law A (d3 without a line of its own), d2 guides the other law."""

    def _chain(self, *relations):
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE), self._circular())
        return self._run(*records, relations=list(relations))

    def _from(self, *relations) -> dict[str, tuple[str, str]]:
        records = (self._law(), self._law(_LAW_2), self._doc(_GUIDE), self._circular())
        result, _ = self._report(*records, relations=list(relations))
        return {c["chunk_id"].split("#")[1]: (c["guidance_pending"]["from"], c["guidance_pending"]["change"])
                for c in result.chunks if c["doc_id"] == _CIRC and "guidance_pending" in c}

    def test_one_law_alone_does_not_make_the_circular_wait_whole(self):
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A), {_GUIDE: ["d1", "d3"], _CIRC: ["d1"]})
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A, _change("amends", _LAW_2, "d54", _R2)),
                         {_GUIDE: _ALL, _CIRC: ["d1"]})

    def test_both_laws_make_it_wait_whole_from_the_later_day(self):
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A, _end_2(_LATER)),
                         {_GUIDE: _ALL, _CIRC: _CIRC_ALL})
        self.assertEqual(self._from(_A_D1, _2_D2, _CIRC_D1, _END_A, _end_2(_LATER)),
                         {"d1": (_D, _R1), "d2": (_LATER, _R2)})

    def test_same_day_does_not_depend_on_line_order(self):
        lines = (_A_D1, _2_D2, _CIRC_D1, _END_A, _end_2())
        found = [self._from(*order) for order in (lines, lines[::-1], lines[2:] + lines[:2], lines[3:] + lines[:3])]
        self.assertEqual(found[0], {"d1": (_D, _R1), "d2": (_D, _R1)})
        self.assertTrue(all(each == found[0] for each in found))

    def test_an_article_declared_still_in_force_keeps_the_circular_to_its_lines(self):
        kept = _dec_rel(_R3, "continues", _GUIDE, {"change": _R2, "from": _LATER}, target_loc="d2")
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A, _end_2(_LATER), kept),
                         {_GUIDE: ["d1", "d3"], _CIRC: ["d1"]})

    def test_a_decision_on_the_circular_clears_what_the_later_law_added(self):
        kept = _dec_rel(_R3, "continues", _CIRC, {"change": _R2, "from": _LATER}, target_loc="d2")
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, _END_A, _end_2(_LATER), kept),
                         {_GUIDE: _ALL, _CIRC: ["d1"]})

    def test_article_of_the_circular_guiding_only_another_text_is_left_out(self):
        elsewhere = _guide_rel("e" * 16, _CIRC, _OTHER, "d2", "d1")
        self.assertEqual(self._chain(_A_D1, _2_D2, _CIRC_D1, elsewhere, _END_A, _end_2()),
                         {_GUIDE: _ALL, _CIRC: ["d1"]})


if __name__ == "__main__":
    unittest.main()
