"""Nearby variants of the waiting-list faults found by the independent checks (spec 002 FR-041 items 2, 4, research
R12). All sentences and numbers are made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from intake.b4_guidance_decisions import check_batch_guidance_decisions
from intake.b4_guidance_refs import article_of
from intake.structure import parse_document
from tests.test_spec002_t085b_chunks import (_CIRC, _GUIDE, _GUIDE_LINES, _LAW_A, _OTHER, _R1, _R2, _R3, _dec_rel,
                                             _guide_rel)
from tests.test_spec002_t093_guidance import _A_D1, _A_D2, _ALL, _CIRC_ALL, _CIRC_D1, _D, _G, _Case, _change

_GONE, _AFTER = "2098-02-28", "2098-03-01"
_2_D2 = _guide_rel("f" * 16, _GUIDE, "13_2095_QH21", "d2", "d54")
_END_A = _change("replaces", _LAW_A, None)


class _B4Case(_Case):
    def _items(self, own: dict, checked: list, stored: list, others: list, appendices=()) -> list[dict]:
        nodes = parse_document("\n".join(_GUIDE_LINES), "standard").nodes
        inputs = SimpleNamespace(intake={"doc_id": own["doc_id"]}, approved_relations=stored,
                                 structure={"nodes": nodes}, appendices=appendices)
        return b4_guidance_affected(inputs, checked, stored, others, own, self.folder)

    def _places(self, items: list[dict]) -> set[str]:
        said = [i["detail"].split("(tại ")[1].split(")")[0] for i in items if "(tại " in i["detail"]]
        return {article_of(place) for part in said for place in part.split(", ")}


class ExpiryDaySourceTests(_Case):
    def _changes(self, proof: dict, relations: list) -> set:
        law = self._law(valid_to="2097-02-28")
        law["provenance"]["valid_to"] = proof
        result, _ = self._report(law, self._doc(_GUIDE), relations=relations)
        return {(x["locator"], x["change"]) for x in result.guidance_pending}

    # A saved page or a person states the day: the law expires on it, whatever else acts on the law.
    def test_a_day_from_a_page_or_a_link_is_its_own_expiry(self):
        other = _change("amends", _LAW_A, "d55", _R2) | {"effective_from": "2096-07-01", "partial": True}
        page = {"method": "source_page", "evidence": "28/02/2097", "evidence_file": "trang_nguon.html"}
        link = {"method": "human", "evidence": "Hết hiệu lực từ 01/3/2097", "source_url": "https://vbpl.vn/x",
                "checked_at": "2097-01-05"}
        for method, proof in (("source_page", page), ("human", link)):
            with self.subTest(method):
                self.assertEqual(self._changes(proof, [_A_D1, other]), {(loc, None) for loc in _ALL})

    # A day copied from the relation that ends the law is that relation's change, not a second one.
    def test_a_day_copied_from_a_relation_gives_one_change(self):
        self.assertEqual(self._changes(dict(_END_A["provenance"]), [_A_D1, _END_A]), {(loc, _R1) for loc in _ALL})


class AlreadyAmendedTests(_B4Case):
    """The law ends on D; the guiding decree itself was changed before D."""

    def _both(self, loc: str, **more) -> tuple[set[str], set[str]]:
        law, guide = self._law(), self._doc(_GUIDE)
        earlier = _change("amends", _GUIDE, loc, _R2) | {"effective_from": "2096-01-01", "source_doc_id": _OTHER}
        earlier |= more
        found = self._places(self._items(law, [_END_A], [_A_D1, earlier], [guide]))
        result = self.build(law, guide, relations=[_A_D1, _END_A, earlier])
        return found, {article_of(x["locator"]) for x in result.guidance_pending if x["doc_id"] == _GUIDE}

    def test_only_a_whole_full_amendment_takes_the_article_out(self):
        self.assertEqual(self._both("d2"), ({"d1", "d3"}, {"d1", "d3"}))
        for loc, more in (("d2k1", {}), ("d2", {"partial": True})):
            with self.subTest(loc=loc, **more):
                self.setUp()
                self.assertEqual(self._both(loc, **more), (set(_ALL), set(_ALL)))


class OwnStartDateTests(_B4Case):
    # A part in force before D by its own date waits, even when the text in general starts after D.
    def test_an_article_or_a_clause_with_an_earlier_date(self):
        for loc in ("d2", "d2k1"):
            with self.subTest(loc):
                self.setUp()
                law = self._law()
                early = {"locators": [loc], "valid_from": "2096-01-01",
                         "provenance": self._doc(_OTHER)["provenance"]["valid_from"]}
                guide = self._doc(_GUIDE, valid_from="2098-01-01", effective_exceptions=[early])
                self.assertEqual(self._places(self._items(law, [_END_A], [_A_D1], [guide])), {"d2"})


class AppendixLineTests(_Case):
    def _pending(self, loc: str) -> dict:
        line = _guide_rel(_G[4], _GUIDE, f"{_LAW_A}__pl01")
        return self._run(self._law(), self._doc(_GUIDE), relations=[line, _A_D2, _change("amends", _LAW_A, loc)])

    # A line to an appendix of the law is not a line to the whole law.
    def test_a_change_of_an_article_of_the_law_does_not_reach_it(self):
        self.assertEqual(self._pending("d54"), {})
        self.assertEqual(self._pending("d55"), {_GUIDE: ["d2"]})


class UnlinedDetailTests(_B4Case):
    def test_detail_says_which_places_unaffected_by_cannot_clear(self):
        law, guide = self._law(), self._doc(_GUIDE)
        [entry] = self._items(law, [_END_A], [_A_D1], [guide])
        self.assertIn("unaffected_by cho d1", entry["detail"])
        self.assertIn("d2k1, d2k2, d3 chưa có dòng guides riêng", entry["detail"])

    def test_all_lined_places_need_no_such_note(self):
        law, guide = self._law(), self._doc(_GUIDE)
        [entry] = self._items(law, [_change("amends", _LAW_A, "d54")], [_A_D1], [guide])
        self.assertNotIn("chưa có dòng guides riêng", entry["detail"])


class OwnAppendixTests(_B4Case):
    def test_an_appendix_of_the_work_item_is_named_unless_it_is_stopped(self):
        law, guide = self._law(), self._doc(_GUIDE)
        for stopped, places in ((False, {*_ALL, "pl01"}), (True, set(_ALL))):
            appendices = [SimpleNamespace(place="pl01", entry={"stopped": True} if stopped else {})]
            with self.subTest(stopped=stopped):
                items = self._items(guide, [], [_A_D1, _END_A], [law], appendices)
                self.assertEqual(self._places(items), places)


class JoinedByExpiryTests(_Case):
    """The decree: d1 guides law A, d2 only guides another law that still lives, d3 has no line. A ends on D, so d1
    and d3 wait; once d2 is gone too, every Điều still in force waits and so does the whole decree."""

    def _circular_from(self, decree: dict, *extra) -> dict[str, tuple[str, str | None]]:
        records = (self._law(), self._law("13_2095_QH21"), decree, self._circular())
        result, _ = self._report(*records, relations=[_A_D1, _2_D2, _CIRC_D1, _END_A, *extra])
        return {c["chunk_id"].split("#")[1]: (c["guidance_pending"]["from"], c["guidance_pending"]["change"])
                for c in result.chunks if c["doc_id"] == _CIRC and "guidance_pending" in c}

    def _expiring(self) -> dict:
        gone = {"locators": ["d2"], "valid_from": "2095-06-01", "valid_to": _GONE,
                "provenance": self._doc(_OTHER)["provenance"]["valid_from"]}
        return self._doc(_GUIDE, effective_exceptions=[gone])

    def test_a_living_article_keeps_the_circular_to_its_line(self):
        self.assertEqual(self._circular_from(self._doc(_GUIDE)), {"d1": (_D, _R1)})

    def test_an_article_expiring_by_itself(self):
        self.assertEqual(self._circular_from(self._expiring()), {"d1": (_D, _R1), "d2": (_AFTER, None)})

    def test_an_article_repealed(self):
        repeal = _change("repeals", _GUIDE, "d2", _R2) | {"effective_from": _AFTER, "source_doc_id": _OTHER}
        self.assertEqual(self._circular_from(self._doc(_GUIDE), repeal), {"d1": (_D, _R1), "d2": (_AFTER, _R2)})

    # The day B4 then names has to be one a reviewer can record a decision on.
    def test_the_decision_on_that_day_is_accepted_and_clears(self):
        for change, extra in ((None, ()), (_R2, (_change("repeals", _GUIDE, "d2", _R2)
                                                 | {"effective_from": _AFTER, "source_doc_id": _OTHER},))):
            with self.subTest(change=change):
                self.setUp()
                decree = self._expiring() if change is None else self._doc(_GUIDE)
                kept = _dec_rel(_R3, "continues", _CIRC, {"change": change, "from": _AFTER}, target_loc="d2")
                self.assertEqual(self._circular_from(decree, *extra, kept), {"d1": (_D, _R1)})
                stored = [_A_D1, _2_D2, _CIRC_D1, _END_A, *extra]
                context = SimpleNamespace(manifest=[self._law(), decree], doc_id=_CIRC, meta=self._circular())
                items: list[dict] = []
                self.assertEqual(check_batch_guidance_decisions(context, [kept], stored, items), [kept], items)
                self.assertEqual(self._run(self._law(), self._law("13_2095_QH21"), decree, self._circular(),
                                           relations=[*stored, kept])[_CIRC], _CIRC_ALL[:1])


if __name__ == "__main__":
    unittest.main()
