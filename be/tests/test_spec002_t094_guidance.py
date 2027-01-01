"""T094 items 7 and 8: when the text below a guided text does not wait as a whole (spec 002 FR-041 ý 2, ý 4).

All numbers and sentences are made up. The decree is unread in B4 (`store` is None) or blocked when chunks are made.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from tests.test_spec002_t085b_chunks import _CIRC, _GUIDE, _LAW_A, _LAW_B, _TXT, _guide_rel, _quote
from tests.test_spec002_t093_guidance import _D, _END_A, _G, _Case, _change
from tests.test_spec002_t093_recheck import _move

_LATER = "2097-06-01"  # after _D
_DECREE_WHOLE = _guide_rel(_G[0], _GUIDE, _LAW_A)
_DECREE_D1 = _guide_rel(_G[1], _GUIDE, _LAW_A, "d1", "d54")
_CIRC_ON_D1 = _guide_rel(_G[2], _CIRC, _GUIDE, "d1", "d1")
_CIRC_ON_D2 = _guide_rel(_G[3], _CIRC, _GUIDE, "d2", "d2")
_CIRC_WHOLE = _guide_rel(_G[4], _CIRC, _GUIDE)
_AMENDS_D54 = _change("amends", _LAW_A, "d54")


def _later(*places: str, day: str = _LATER) -> dict:
    return {"effective_exceptions": [{"locators": list(places), "valid_from": day, "provenance": _quote()}]}


class _Unread(_Case):
    def _listed(self, decree: dict, *relations: dict) -> set[tuple[str, str]]:
        """(guiding text, its place in the line; "" for the whole) that B4 of the changing law names."""
        records = [self._law(), decree, self._circular()]
        law = self._law(_LAW_B, valid_from=_D)
        inputs = SimpleNamespace(intake={"doc_id": _LAW_B}, approved_relations=[], structure={"nodes": []})
        checked = [r for r in relations if r["source_doc_id"] == _LAW_B]
        stored = [r for r in relations if r not in checked]
        items = b4_guidance_affected(inputs, checked, stored, records, law, None)
        return {tuple(i["key"].split("|")[1].split("#")) for i in items}


class UnreadDecreeTests(_Unread):
    def test_law_that_ends_whole_and_a_record_with_a_later_article(self):
        for name, decree_line in (("whole", _DECREE_WHOLE), ("article", _DECREE_D1)):
            with self.subTest(name):
                listed = self._listed(self._doc(_GUIDE, **_later("d2")), decree_line, _CIRC_ON_D1, _CIRC_ON_D2,
                                      _END_A)
                self.assertIn((_CIRC, "d1"), listed)
                self.assertNotIn((_CIRC, "d2"), listed)
                self.assertEqual({doc for doc, _ in listed}, {_GUIDE, _CIRC})

    def test_the_later_day_comes_from_reschedules(self):
        move = _move(_GUIDE, new_valid_from=_LATER, target_locator="d2")
        listed = self._listed(self._doc(_GUIDE), _DECREE_WHOLE, _CIRC_ON_D1, _CIRC_ON_D2, _END_A, move)
        self.assertEqual({place for doc, place in listed if doc == _CIRC}, {"d1"})

    def test_only_a_part_of_an_article_is_later_so_it_still_waits(self):
        listed = self._listed(self._doc(_GUIDE, **_later("d2k2")), _DECREE_WHOLE, _CIRC_ON_D1, _CIRC_ON_D2, _END_A)
        self.assertEqual({place for doc, place in listed if doc == _CIRC}, {"d1", "d2"})

    def test_a_circular_with_one_line_for_the_whole_decree_is_still_named(self):
        listed = self._listed(self._doc(_GUIDE, **_later("d2")), _DECREE_WHOLE, _CIRC_WHOLE, _END_A)
        self.assertIn((_CIRC, ""), listed)

    def test_no_later_day_or_one_before_the_change(self):
        for name, changes in (("none", {}), ("before", _later("d2", day="2096-01-01"))):
            with self.subTest(name):
                listed = self._listed(self._doc(_GUIDE, **changes), _DECREE_WHOLE, _CIRC_ON_D1, _CIRC_ON_D2, _END_A)
                self.assertEqual({place for doc, place in listed if doc == _CIRC}, {"d1", "d2"})

    def test_change_of_one_position_with_a_line_for_the_whole_decree(self):
        listed = self._listed(self._doc(_GUIDE), _DECREE_WHOLE, _CIRC_ON_D1, _CIRC_ON_D2, _AMENDS_D54)
        self.assertEqual({place for doc, place in listed if doc == _CIRC}, {"d1", "d2"})

    def test_change_of_one_position_with_a_line_of_one_article(self):
        listed = self._listed(self._doc(_GUIDE), _DECREE_D1, _CIRC_ON_D1, _CIRC_ON_D2, _AMENDS_D54)
        self.assertEqual({place for doc, place in listed if doc == _CIRC}, {"d1"})


class BlockedDecreeChunkTests(_Case):
    def _places(self, decree_line: dict, change: dict, **decree) -> set[str]:
        """Điều of the circular that wait, when the decree is listed but gives no chunk."""
        record = self._doc(_GUIDE, **decree) | {"file_sha256": "0" * 64}
        result = self.build(self._law(), record, self._circular(),
                            relations=[decree_line, _CIRC_ON_D1, change])
        self.assertEqual([b.doc_id for b in result.blocked], [_GUIDE])
        return {c["chunk_id"].split("#")[1] for c in result.chunks if c["doc_id"] == _CIRC and "guidance_pending" in c}

    def test_change_of_one_position(self):
        self.assertEqual(self._places(_DECREE_WHOLE, _AMENDS_D54), {"d1", "d2"})
        self.assertEqual(self._places(_DECREE_D1, _AMENDS_D54), {"d1"})

    def test_law_that_ends_whole_and_a_record_with_a_later_article(self):
        self.assertEqual(self._places(_DECREE_WHOLE, _END_A), {"d1", "d2"})
        self.assertEqual(self._places(_DECREE_WHOLE, _END_A, **_later("d2")), {"d1"})


_POINTS = ("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Hướng dẫn chi tiết", f"1. {_TXT}", f"a) {_TXT}", f"b) {_TXT}",
           f"2. {_TXT}")


class ReadDecreeTests(_Unread):
    """A decree that is read: one place of it newer than the day D keeps it from waiting as a whole."""

    def _places(self, **decree) -> set[str]:
        record = self._doc(_GUIDE, _POINTS, **decree)
        found = self._run(self._law(), record, self._circular(), relations=[_DECREE_WHOLE, _CIRC_ON_D1, _END_A])
        return set(found.get(_CIRC, ()))

    def _in_b4(self, **decree) -> set[str]:
        """The same in B4 of the changing law, which reads the stored decree."""
        records = [self._law(), self._doc(_GUIDE, _POINTS, **decree), self._circular()]
        inputs = SimpleNamespace(intake={"doc_id": _LAW_B}, approved_relations=[], structure={"nodes": []})
        items = b4_guidance_affected(inputs, [_END_A], [_DECREE_WHOLE, _CIRC_ON_D1], records,
                                     self._law(_LAW_B, valid_from=_D), self.folder)
        keys = [i["key"].split("|")[1].split("#") for i in items]
        found = {i["detail"].split("(tại ")[1].split(")")[0] for i in items
                 if i["key"].split("|")[1].startswith(_CIRC)}
        self.assertTrue(keys)
        return {loc for places in found for loc in places.split(", ")}

    def test_an_article_a_clause_or_a_point_that_is_newer(self):
        # The circular has a line to Điều 1 only: its Điều 2 is listed only when the decree waits as a whole.
        self.assertEqual((self._places(), self._in_b4()), ({"d1", "d2"}, {"d1", "d2"}))
        for place in ("d2", "d2k2", "d2k1pb"):
            with self.subTest(place):
                self.assertEqual(self._places(**_later(place)), {"d1"})
                self.assertEqual(self._in_b4(**_later(place)), {"d1"})


if __name__ == "__main__":
    unittest.main()
