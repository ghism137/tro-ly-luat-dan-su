"""T093 item 2: a relation whose source position has a day of its own moves with a `reschedules` aimed at that
position, and only then (spec 002 research R12, FR-041)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from ingestion.v2_redate import movers, redate
from tests.test_spec002_t092b_redate import (
    _ACT, _GUIDES, _LAW, _OLD, _R1, _R2, _R3, _R4, _Case, _amend, _exception, _resched,
)

_OWN = "2099-07-15"  # the day of its own of Khoản 2 of the amender
_NEW, _LAST = "2099-09-01", "2099-08-31"
_KEPT = "2099-07-14"  # the last day of the old text when the relation keeps its own day


def _line(day: str = _OWN, src_loc: str = "d2k2") -> dict:
    return _amend(_R1, "d2k1", day, src_loc=src_loc)


class OwnDayTests(_Case):
    def _result(self, *relations, place: str = "d2k2", day: str = _OWN):
        actor = self._actor(effective_exceptions=[_exception(day, place)])
        return self._run(self._law(), actor, relations=list(relations))

    def _end(self, result) -> str | None:
        return self._dates(result, _LAW)["d2k1"][1]

    def _source(self, result, locator: str = "d2k2") -> str:
        """`valid_from` of the chunk of the amender that holds `locator`."""
        [day] = {c["valid_from"] for c in result.chunks
                 if c["doc_id"] == _ACT and c["chunk_id"].split("#")[1] == locator}
        return day

    def test_decision_aimed_at_that_position_moves_the_relation_with_the_chunk(self):
        for new, last in ((_NEW, _LAST), ("2099-07-01", "2099-06-30"), ("2099-05-01", "2099-04-30")):
            with self.subTest(new=new):
                result = self._result(_line(), _resched(new, locator="d2k2"))
                self.assertEqual((self._source(result), self._end(result)), (new, last))
                self.assertIn(_OWN.encode(), (self.folder / "relations.jsonl").read_bytes())

    def test_decision_for_the_whole_text_keeps_the_own_day(self):
        result = self._result(_line(), _resched(_NEW))
        self.assertEqual((self._source(result), self._end(result)), (_OWN, _KEPT))

    def test_decision_aimed_elsewhere_or_wider_keeps_it(self):
        for place in ("d1", "d2k3", "d2"):
            with self.subTest(place=place):
                result = self._result(_line(), _resched(_NEW, locator=place))
                self.assertEqual((self._source(result), self._end(result)), (_OWN, _KEPT))

    def test_decision_narrower_than_the_excepted_article_follows_its_chunk(self):
        result = self._result(_line(), _resched(_NEW, locator="d2k2"), place="d2")
        self.assertEqual((self._source(result), self._end(result)), (_NEW, _LAST))

    def test_quote_with_a_third_day_keeps_it(self):
        result = self._result(_line("2099-08-01"), _resched(_NEW, locator="d2k2"))
        self.assertEqual(self._end(result), "2099-07-31")
        # Also the general day is another day than the one of its own.
        result = self._result(_line(_OLD), _resched(_NEW, locator="d2k2"))
        self.assertEqual(self._end(result), "2099-05-31")

    def test_two_decisions_that_disagree_keep_the_day(self):
        moves = [_resched(_NEW, locator="d2k2"), _resched("2099-10-01", locator="d2k2", rel_id=_R4)]
        actor = self._actor(effective_exceptions=[_exception(_OWN, "d2k2")])
        result = self.build(self._law(), actor, relations=[_line(), *moves])
        self.assertEqual([b.doc_id for b in result.blocked], [_ACT])  # `reschedule_conflict`
        self.assertEqual(self._dates(result, _LAW)["d2k1"][1], _KEPT)

    def test_moved_twice_takes_the_later_decision(self):
        moves = [_resched("2099-11-01", "2099-02-15", "d2k2", _R4), _resched(_NEW, locator="d2k2")]
        for relations in ([_line(), *moves], [*moves[::-1], _line()]):
            result = self._result(*relations)
            self.assertEqual((self._source(result), self._end(result)), ("2099-11-01", "2099-10-31"))

    def test_running_it_twice_changes_nothing_more(self):
        actor = self._actor(effective_exceptions=[_exception(_OWN, "d2k2")])
        relations = [_line(), _resched(_NEW, locator="d2k2")]
        metas, once = redate({_ACT: actor}, relations)
        self.assertEqual(once[0]["effective_from"], _NEW)
        self.assertEqual(redate(metas, once)[1], once)
        self.assertEqual(list(movers(metas, relations)), [_R1])
        self.assertEqual(movers(metas, relations)[_R1]["relation_id"], _R3)
        self.assertEqual(movers(metas, [_line(), _resched(_NEW)]), {})


class DayOfGuidanceTests(_Case):
    def _records(self) -> tuple:
        actor = self._actor(effective_exceptions=[_exception(_OWN, "d2k2")])
        return self._law(), actor, self._guide()

    def test_day_d_follows_a_decision_on_that_position_only(self):
        records = self._records()
        for move, day in ((_resched(_NEW, locator="d2k2"), _NEW), (_resched(_NEW), _OWN),
                          (_resched(_NEW, locator="d1", rel_id=_R2), _OWN)):
            with self.subTest(target=move["target_locator"]):
                result = self._run(*records, relations=[_GUIDES, _line(), move])
                self.assertEqual([(x["change"], x["from"]) for x in result.guidance_pending], [(_R1, day)])
                self.assertEqual({c["guidance_pending"]["from"] for c in result.chunks if "guidance_pending" in c},
                                 {day})

    def test_b4_names_the_same_day(self):
        law, actor, guide = self._records()
        inputs = SimpleNamespace(intake={"doc_id": guide["doc_id"]}, approved_relations=[], structure={"nodes": []})
        stored = [_line(), _resched(_NEW, locator="d2k2")]
        items = b4_guidance_affected(inputs, [_GUIDES], stored, [law, actor], guide, None)
        self.assertEqual(len(items), 1)
        self.assertIn(f"từ {_NEW}", items[0]["detail"])


if __name__ == "__main__":
    unittest.main()
