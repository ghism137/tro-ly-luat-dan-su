"""Moved days: a source stored only as consolidated texts, and reviewer decisions whose change moved again (spec 002
research R12, FR-041 item 3). All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_redate import movers, redate
from intake.b4_guidance_decisions import check_batch_guidance_decisions
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import DOC, NEW_DOC
from tests.fixtures_t093 import link_move
from tests.test_spec002_t085b_chunks import (_GUIDE, _LAW_A, _LAW_B, _R1, _R2, _R3, _dec_rel)
from tests.test_spec002_t093_guidance import _A_D1, _ALL, _D, _G, _Case, _change

_OLD_DAY, _NEW_DAY, _LATE = "2099-05-15", "2097-05-01", "2099-09-01"
_ONE, _TWO = "10_VBHN-ABC", "11_VBHN-ABC"
_MOVE = {**link_move(_LATE), "relation_id": _R3}


def _merged(doc_id: str, valid_from: str) -> dict:
    return {"doc_id": doc_id, "is_consolidated": True, "consolidates": NEW_DOC, "valid_from": valid_from}


class SourceStoredAsConsolidatedTests(unittest.TestCase):
    ends = fm.relation(_R1, type="replaces", source_doc_id=NEW_DOC, target_doc_id=DOC, target_locator=None,
                       effective_from=_OLD_DAY)

    def _day(self, *metas: dict) -> str:
        days = redate({m["doc_id"]: m for m in metas}, [self.ends, _MOVE])[1]
        return next(r["effective_from"] for r in days if r["relation_id"] == _R1)

    def test_one_of_two_consolidated_texts_states_the_day_in_any_order(self):
        records = (_merged(_ONE, "2099-07-01"), _merged(_TWO, _OLD_DAY))
        self.assertEqual({self._day(*records), self._day(*records[::-1])}, {_LATE})

    def test_the_original_is_used_when_it_is_stored(self):
        original = {"doc_id": NEW_DOC, "valid_from": "2099-07-01"}
        self.assertEqual(self._day(original, _merged(_ONE, _OLD_DAY)), _OLD_DAY)

    def test_movers_names_the_decision_too(self):
        self.assertEqual(movers({_ONE: _merged(_ONE, _OLD_DAY)}, [self.ends, _MOVE]), {_R1: _MOVE})


class LapsedDecisionTests(_Case):
    """`ends_guidance` recorded on the change of D, then a decision moves the first day of the amending law."""

    def _relations(self, moved_to: str | None, change: str = _R1) -> list[dict]:
        ends = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": change, "from": _D}, effective_from=_D)
        out = [_A_D1, _change("amends", _LAW_A, "d54"), ends]
        if moved_to:
            move = {**link_move(moved_to), "relation_id": _R3, "target_doc_id": _LAW_B, "effective_from": "2097-01-01"}
            out.append(move)
        return out

    def _chunks(self, moved_to: str | None):
        records = (self._law(), self._law(_LAW_B, valid_from=_D), self._doc(_GUIDE))
        result, _ = self._report(*records, relations=self._relations(moved_to))
        guide = self._by_loc(result)
        pending = {loc: c["guidance_pending"]["from"] for loc, c in guide.items() if "guidance_pending" in c}
        return {c["valid_to"] for c in guide.values()}, pending

    def test_the_end_is_kept_while_the_change_keeps_its_day(self):
        for moved_to in (None, _D):
            with self.subTest(moved_to=moved_to):
                self.setUp()
                self.assertEqual(self._chunks(moved_to), ({"2097-02-28"}, {}))

    def test_the_end_lapses_and_the_part_waits_from_the_new_day(self):
        self.assertEqual(self._chunks(_NEW_DAY), ({None}, {"d1": _NEW_DAY}))


class ResolvedChangeTests(_Case):
    def _checked(self, change: str) -> list[str]:
        decision = _dec_rel(_R3, "continues", _GUIDE, {"change": change, "from": _D})
        context = SimpleNamespace(manifest=[self._law()], doc_id=_GUIDE, meta=self._doc(_GUIDE))
        stored = [_A_D1, _change("amends", _LAW_A, "d54")]
        items: list[dict] = []
        check_batch_guidance_decisions(context, [decision], stored, items)
        return [i["detail"] for i in items]

    # A `guides` line is a relation, but not a change of the guided text.
    def test_a_guides_line_is_not_a_change(self):
        [detail] = self._checked(_G[0])
        self.assertIn("không phải một thay đổi", detail)

    def test_a_real_change_is_accepted(self):
        self.assertEqual(self._checked(_R1), [])

    def test_all_articles_wait_again_when_the_decision_lapses_on_a_whole_end(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D})
        move = {**link_move(_NEW_DAY), "relation_id": _R3, "target_doc_id": _LAW_B, "effective_from": "2097-01-01"}
        records = (self._law(), self._law(_LAW_B, valid_from=_D), self._doc(_GUIDE))
        end = _change("replaces", _LAW_A, None)
        self.assertEqual(self._run(*records, relations=[_A_D1, end, kept]), {})
        self.assertEqual(self._run(*records, relations=[_A_D1, end, kept, move]), {_GUIDE: _ALL})


if __name__ == "__main__":
    unittest.main()
