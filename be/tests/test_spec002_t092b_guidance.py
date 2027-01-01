"""T092 part B, items 3 to 5: lines of one Điều to a whole law, a law that ends whole, and a change at an unknown
place (spec 002 FR-041 items 2, 3, 5, data-model §6 and §9)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from tests import fixtures_manifest as fm
from tests.test_spec002_t085b_chunks import (
    _CIRC, _CIRC_LINES, _G1, _G2, _G3, _GUIDE, _LAW_A, _LAW_B, _LAW_LINES, _OTHER, _R1, _R2, _R3,
    GuidanceChunkCase, _dec_rel, _guide_rel,
)

_D = "2097-03-01"
_CIRC2 = "10_2099_TT-BLDTBXH"
_G4, _G5 = "d" * 16, "e" * 16
_ALL, _CIRC_ALL = ["d1", "d2", "d3"], ["d1", "d2"]
_EVERY_ARTICLE = tuple(_guide_rel(str(n + 6) * 16, _GUIDE, _LAW_A, f"d{n}", "d54") for n in (1, 2, 3))


def _rel(rel_id: str, rtype: str, target: str, loc: str | None, day: str = _D, src: str = _LAW_B, **more) -> dict:
    return fm.relation(rel_id, type=rtype, source_doc_id=src, target_doc_id=target, target_locator=loc,
                       effective_from=day, **more)


_REPLACED = _rel(_R1, "replaces", _LAW_A, None)
_UNPLACED = _rel(_R1, "amends", _LAW_A, None)
_PLACED = _rel(_R2, "amends", _LAW_A, "d54")
_DECREE_WHOLE = _guide_rel(_G1, _GUIDE, _LAW_A)
_DECREE_D2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d2", "d54")
_CIRC_WHOLE = _guide_rel(_G3, _CIRC, _GUIDE)
_CIRC_D1 = _guide_rel(_G4, _CIRC, _GUIDE, "d1", "d2")
_CIRC_D2 = _guide_rel(_G5, _CIRC, _GUIDE, "d2", "d3")


class _Case(GuidanceChunkCase):
    def _law(self, **changes) -> dict:
        return self._doc(_LAW_A, _LAW_LINES, doc_type="luat", **changes)

    def _circular(self, doc_id: str = _CIRC) -> dict:
        return self._doc(doc_id, _CIRC_LINES, doc_type="thong_tu")

    def _run(self, *records, relations) -> tuple[dict[str, list[str]], list[dict]]:
        """(articles with `guidance_pending` of each document, lines of the report)."""
        result, report = self._report(*records, relations=relations)
        self._by_loc(result)
        labelled: dict[str, list[str]] = {}
        for chunk in result.chunks:
            if "guidance_pending" in chunk:
                labelled.setdefault(chunk["doc_id"], []).append(chunk["chunk_id"].split("#")[1])
        return labelled, report["guidance_pending"]

    def _listed(self, lines: list[dict], doc_id: str) -> list[str]:
        return sorted({x["locator"] for x in lines if x["doc_id"] == doc_id})


class ArticleLineToWholeLawTests(_Case):
    _LINE = _guide_rel(_G1, _GUIDE, _LAW_A, "d2")

    def test_change_anywhere_in_the_law_lists_that_article_only(self):
        for loc in ("d54k1", "d55", None):
            with self.subTest(loc=loc):
                change = _rel(_R1, "replaces" if loc is None else "amends", _LAW_A, loc)
                labelled, lines = self._run(self._law(), self._doc(_GUIDE), relations=[self._LINE, change])
                expected = _ALL if loc is None else ["d2"]  # the law ends whole: every Điều (FR-041 item 2)
                self.assertEqual(labelled, {_GUIDE: expected})
                self.assertEqual(self._listed(lines, _GUIDE), expected)

    def test_partial_change_is_only_counted_and_another_article_of_the_law_does_not_match_a_placed_line(self):
        part = _rel(_R1, "amends", _LAW_A, "d55", partial=True)
        labelled, lines = self._run(self._law(), self._doc(_GUIDE), relations=[self._LINE, part])
        self.assertEqual((labelled, lines), ({}, []))
        _, report = self._report(self._law(), self._doc(_GUIDE), relations=[self._LINE, part])
        self.assertEqual(report["guidance_minor_changes_count"], 1)
        other = _rel(_R1, "amends", _LAW_A, "d55")
        labelled, lines = self._run(self._law(), self._doc(_GUIDE), relations=[_DECREE_D2, _DECREE_WHOLE, other])
        self.assertEqual((labelled, lines), ({}, []))


class LawEndsWholeTests(_Case):
    def _chain(self, *relations):
        return self._run(self._law(), self._doc(_GUIDE), self._circular(), relations=list(relations))

    def test_every_article_of_both_levels_waits_however_the_lines_are_written(self):
        for decree in ((_DECREE_WHOLE,), (_DECREE_WHOLE, _DECREE_D2), _EVERY_ARTICLE):
            for circular in ((_CIRC_WHOLE,), (_CIRC_D1,), (_CIRC_WHOLE, _CIRC_D1)):
                with self.subTest(decree=[c["relation_id"][0] for c in decree],
                                  circular=[c["relation_id"][0] for c in circular]):
                    labelled, lines = self._chain(*decree, *circular, _REPLACED)
                    self.assertEqual(labelled, {_GUIDE: _ALL, _CIRC: _CIRC_ALL})
                    self.assertEqual(self._listed(lines, _GUIDE), _ALL)
                    self.assertEqual(self._listed(lines, _CIRC), _CIRC_ALL)

    def test_law_that_expires_by_itself_does_the_same(self):
        law = self._law(valid_to="2097-02-28")
        labelled, _ = self._run(law, self._doc(_GUIDE), self._circular(), relations=[*_EVERY_ARTICLE, _CIRC_D1])
        self.assertEqual(labelled, {_GUIDE: _ALL, _CIRC: _CIRC_ALL})

    def test_decree_with_lines_for_some_articles_only_waits_as_a_whole_when_the_law_ends(self):
        # FR-041 item 2: the law ends whole, so every Điều of the decree is listed, with or without a line; the
        # decree then waits as a whole and so does the circular.
        labelled, _ = self._chain(_DECREE_D2, _CIRC_D1, _REPLACED)
        self.assertEqual(labelled, {_GUIDE: _ALL, _CIRC: _CIRC_ALL})

    def test_decree_waiting_for_one_article_only_passes_on_that_article(self):
        amend = _rel(_R1, "amends", _LAW_A, "d54")
        labelled, lines = self._chain(_DECREE_WHOLE, _DECREE_D2, _CIRC_D1, _CIRC_D2, amend)
        self.assertEqual(labelled, {_GUIDE: ["d2"], _CIRC: ["d1"]})
        self.assertEqual(self._listed(lines, _CIRC), ["d1"])

    def test_decree_with_a_continued_article_passes_on_by_article(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d3")
        labelled, _ = self._chain(_DECREE_WHOLE, _DECREE_D2, _CIRC_D1, kept, _REPLACED)
        self.assertEqual(labelled, {_GUIDE: ["d1", "d2"], _CIRC: ["d1"]})

    def test_decision_on_a_circular_line_does_not_clear_the_articles_without_a_line(self):
        line = _guide_rel(_G4, _CIRC, _GUIDE, "d1", "d2", unaffected_by=[
            {"resolves": {"change": _R1, "from": _D}, "note": "không chạm", "checked_at": "2097-02-01"}])
        labelled, _ = self._chain(_DECREE_WHOLE, line, _REPLACED)
        self.assertEqual(labelled, {_GUIDE: _ALL, _CIRC: ["d2"]})

    def test_article_gone_before_the_day_does_not_keep_the_circular_to_lines(self):
        gone = _rel(_R2, "repeals", _GUIDE, "d3", "2096-01-01", _OTHER)
        labelled, _ = self._chain(_DECREE_WHOLE, _CIRC_D1, gone, _REPLACED)
        self.assertEqual(labelled, {_GUIDE: ["d1", "d2"], _CIRC: _CIRC_ALL})

    def test_chain_that_goes_round_ends_and_does_not_depend_on_line_order(self):
        back = _guide_rel("f" * 16, _GUIDE, _CIRC, "d3", "d1")
        relations = [_DECREE_WHOLE, _CIRC_D1, _guide_rel(_G5, _CIRC2, _CIRC, "d1", "d2"), back, _REPLACED]
        records = (self._law(), self._doc(_GUIDE), self._circular(), self._circular(_CIRC2))
        first, second = self._report(*records, relations=relations), self._report(*records, relations=relations[::-1])
        self.assertEqual(first[0].chunks, second[0].chunks)
        self.assertEqual(first[1]["guidance_pending"], second[1]["guidance_pending"])
        waiting = {c["doc_id"] for c in first[0].chunks if "guidance_pending" in c}
        self.assertEqual(waiting, {_GUIDE, _CIRC, _CIRC2})
        self.assertEqual(sum("guidance_pending" in c for c in first[0].chunks), 7)


class UnknownPlaceTests(_Case):
    def _chain(self, *relations):
        return self._run(self._law(), self._doc(_GUIDE), self._circular(), relations=list(relations))

    def test_article_lines_are_listed_as_unplaced_and_no_chunk_is_marked(self):
        for line in (_DECREE_D2, _guide_rel(_G2, _GUIDE, _LAW_A, "d2")):
            with self.subTest(target=line["target_locator"]):
                labelled, lines = self._chain(_DECREE_WHOLE, line, _CIRC_D1, _CIRC_D2, _UNPLACED)
                self.assertEqual(labelled, {})
                self.assertEqual([(x["doc_id"], x["locator"], x["change"], x["position_unknown"]) for x in lines],
                                 [(_GUIDE, "d2", _R1, True), (_CIRC, "d1", _R1, True)])

    def test_guiding_text_with_one_line_for_all_is_listed_and_not_marked(self):
        labelled, lines = self._chain(_DECREE_WHOLE, _UNPLACED)
        self.assertEqual(labelled, {})
        self.assertEqual(self._listed(lines, _GUIDE), _ALL)
        self.assertTrue(all(x["position_unknown"] for x in lines))

    def test_another_change_with_a_place_still_marks_the_same_part(self):
        labelled, lines = self._chain(_DECREE_D2, _CIRC_D1, _UNPLACED, _PLACED)
        self.assertEqual(labelled, {_GUIDE: ["d2"], _CIRC: ["d1"]})
        self.assertEqual({(x["doc_id"], x["change"], x.get("position_unknown", False)) for x in lines},
                         {(_GUIDE, _R1, True), (_GUIDE, _R2, False), (_CIRC, _R1, True), (_CIRC, _R2, False)})
        result, _ = self._report(self._law(), self._doc(_GUIDE), relations=[_DECREE_D2, _UNPLACED, _PLACED])
        self.assertEqual(self._by_loc(result)["d2"]["guidance_pending"]["change"], _R2)

    def test_decision_clears_the_unplaced_line(self):
        kept = _dec_rel(_R3, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2")
        _, lines = self._chain(_DECREE_D2, _UNPLACED, kept)
        self.assertEqual(lines, [])

    def test_b4_lists_the_same_part_and_says_the_place_is_unknown(self):
        law, guide = self._law(), self._doc(_GUIDE)
        inputs = SimpleNamespace(intake={"doc_id": _GUIDE}, approved_relations=[], structure={"nodes": []})
        for change, unplaced in ((_UNPLACED, True), (_PLACED, False)):
            with self.subTest(unplaced=unplaced):
                items = b4_guidance_affected(inputs, [_DECREE_D2], [change], [law], guide, None)
                self.assertEqual(len(items), 1)
                self.assertEqual("chưa rõ vị trí" in items[0]["detail"], unplaced)


if __name__ == "__main__":
    unittest.main()
