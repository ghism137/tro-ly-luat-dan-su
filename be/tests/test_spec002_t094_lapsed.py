"""T094 items 4 and 5: a `change` null decision whose day no guided text expires on any more, and the
`decision_lapsed` warning (spec 002 FR-041 ý 3, ý 4, data-model §4, §9).

All numbers and sentences are made up.
"""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_redate import lapse_notes, lapsed_ids
from intake.b4_relations import line_key
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import EXPIRED, IN_FORCE, words
from tests.test_spec002_t085_check import BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _guide_rel
from tests.test_spec002_t085b_chunks import _GUIDE, _dec_rel
from tests.test_spec002_t092a_resolves import _ends
from tests.test_spec002_t093_guidance import _A_D1, _ALL, _D
from tests.test_spec002_t093_recheck import _LAST, _Recheck
from tests.test_spec002_t093_recheck_flow import _Flow

CODE = "decision_lapsed"
_A, _B, _DEC, _CIR, _ADM, _VB = "a_LAW", "b_LAW", "c_DECREE", "d_CIRCULAR", "e_ADMIN", "f_VBHN"
_DAY, _MOVED = "2099-01-01", "2099-03-01"


def _meta(doc_id: str, valid_to: str | None = None, **changes) -> dict:
    return {"doc_id": doc_id, "doc_type": "luat", "valid_from": "2090-01-01", "valid_to": valid_to, **changes}


def _guides(source: str, target: str) -> dict:
    return {"type": "guides", "source_doc_id": source, "source_locator": None, "target_doc_id": target,
            "target_locator": None, "relation_id": f"g-{source}-{target}"}


def _ended(target: str = _DEC, day: str = _DAY) -> dict:
    return {"type": "ends_guidance", "source_doc_id": _ADM, "source_locator": None, "target_doc_id": target,
            "target_locator": None, "effective_from": day,
            "resolves": {"change": None, "from": day}, "relation_id": "ends"}


class SelfExpiryDayTests(unittest.TestCase):
    """The decree guides two laws; the decision resolved the day law A expired by itself."""

    def _read(self, *records: dict, extra: tuple = (), decision: dict | None = None):
        metas = {m["doc_id"]: m for m in (*records, _meta(_DEC))}
        relations = [_guides(_DEC, _A), _guides(_DEC, _B), decision or _ended(), *extra]
        return lapse_notes(metas, relations).get("ends"), "ends" in lapsed_ids(metas, relations)

    def test_the_day_still_matches_and_a_record_is_missing(self):
        self.assertEqual(self._read(_meta(_A, "2098-12-31")), (None, False))

    def test_the_day_does_not_match_and_a_record_is_missing(self):
        note, lapsed = self._read(_meta(_A, "2099-02-28"))
        self.assertEqual((note, lapsed), ((_DAY, _MOVED, [_B]), False))

    def test_the_day_does_not_match_and_every_record_is_there(self):
        note, lapsed = self._read(_meta(_A, "2099-02-28"), _meta(_B))
        self.assertEqual((note, lapsed), ((_DAY, _MOVED, []), True))

    def test_the_day_still_matches_another_guided_text(self):
        self.assertEqual(self._read(_meta(_A, "2099-02-28"), _meta(_B, "2098-12-31")), (None, False))

    def test_the_text_expires_on_no_day_any_more(self):
        self.assertEqual(self._read(_meta(_A), _meta(_B)), ((_DAY, "", []), True))

    def test_the_consolidated_text_is_a_record_of_its_original(self):
        consolidated = _meta(_VB, "2099-02-28", consolidates=_B, is_consolidated=True)
        self.assertEqual(self._read(_meta(_A), consolidated), ((_DAY, _MOVED, []), True))

    def test_a_part_of_a_guided_text_that_expires_that_day_still_matches(self):
        part = {"locators": ["d2"], "valid_to": "2098-12-31"}
        self.assertEqual(self._read(_meta(_A), _meta(_B, effective_exceptions=[part])), (None, False))

    def test_a_guided_text_reached_through_the_upper_text(self):
        metas = {m["doc_id"]: m for m in (_meta(_A, "2099-02-28"), _meta(_DEC), _meta(_CIR))}
        relations = [_guides(_CIR, _DEC), _guides(_DEC, _A), _ended(_CIR)]
        self.assertEqual(lapse_notes(metas, relations), {"ends": (_DAY, _MOVED, [])})
        del metas[_A]
        self.assertEqual(lapse_notes(metas, relations), {"ends": (_DAY, "", [_A])})
        self.assertEqual(lapsed_ids(metas, relations), set())

    def test_a_change_moved_to_another_day_is_reported_with_the_new_one(self):
        change = {"type": "amends", "source_doc_id": _B, "source_locator": None, "target_doc_id": _A,
                  "target_locator": "d1", "effective_from": _MOVED, "relation_id": "amends"}
        decision = _ended() | {"resolves": {"change": "amends", "from": _DAY}}
        metas = {m["doc_id"]: m for m in (_meta(_A), _meta(_B), _meta(_DEC))}
        relations = [_guides(_DEC, _A), change, decision]
        self.assertEqual(lapse_notes(metas, relations), {"ends": (_DAY, _MOVED, [])})
        self.assertEqual(lapse_notes(metas, [*relations[:1], change | {"effective_from": _DAY}, decision]), {})


class CorrectedRecordChunkTests(_Recheck):
    """The day is corrected on the record itself, with no `reschedules`."""

    _ends = _dec_rel("e" * 16, "ends_guidance", _GUIDE, {"change": None, "from": _D}, effective_from=_D)

    def _run(self, law: dict):
        result = self.build(law, self._doc(_GUIDE), relations=[_A_D1, self._ends])
        chunks = self._by_loc(result, _GUIDE)
        state = {loc: (c["valid_to"], c.get("guidance_pending", {}).get("from")) for loc, c in chunks.items()}
        return state, [w for w in result.warnings if w["code"] == CODE]

    def test_the_decision_stops_acting_and_is_reported(self):
        state, warned = self._run(self._law(valid_to="2097-04-30"))
        self.assertEqual(state, dict.fromkeys(_ALL, (None, "2097-05-01")))
        [warning] = warned
        self.assertEqual((warning["relation_id"], warning["old_date"], warning["new_date"], warning["doc_id"]),
                         ("e" * 16, _D, "2097-05-01", _GUIDE))

    def test_the_day_still_matches(self):
        state, warned = self._run(self._law(valid_to=_LAST))
        self.assertEqual((set(state.values()), warned), ({(_LAST, None)}, []))

    def test_a_guided_text_without_a_record_keeps_the_decision_and_asks(self):
        other = {"type": "guides", "source_doc_id": _GUIDE, "source_locator": "d2", "target_doc_id": "09_2090_QH99",
                 "target_locator": None, "effective_from": None, "relation_id": "f" * 16,
                 "provenance": _A_D1["provenance"]}
        law = self._law(valid_to="2097-04-30")
        result = self.build(law, self._doc(_GUIDE), relations=[_A_D1, other, self._ends])
        self.assertEqual({c["valid_to"] for c in self._by_loc(result, _GUIDE).values()}, {_LAST})
        [warning] = [w for w in result.warnings if w["code"] == CODE]
        self.assertIn("chưa đối chiếu được", warning["detail"])
        self.assertIn("09_2090_QH99", warning["detail"])


def _next(day: str) -> str:
    return (dt.date.fromisoformat(day) + dt.timedelta(days=1)).isoformat()


class ReportTests(_Flow):
    def _lapsed(self, catalog_id: str) -> list[dict]:
        return [i for i in self.b4(catalog_id)["items"] if i["code"] == CODE]

    def _other(self) -> None:
        self.item("LD-07", "07/2099/NĐ-CP")

    def test_b4_of_the_text_that_causes_it_and_of_the_text_it_is_in(self):
        change = self._ended()
        self._other()
        for catalog_id in ("LD-01", "LD-02", "LD-07"):
            self.assertEqual(self._lapsed(catalog_id), [], catalog_id)
        self._amend("2099-09-01", content=b"v2", row={"download_status": "da_duyet"})
        [row] = [r for r in self.lines("relations.jsonl") if r["type"] == "ends_guidance"]
        [entry] = self._lapsed("LD-02")
        self.assertEqual((entry["severity"], entry["kind"], entry["key"]), ("warn", "relation", line_key(row)))
        self.assertEqual(row["resolves"]["change"], change)
        for part in (row["relation_id"], "2099-05-15", "2099-09-01"):
            self.assertIn(part, entry["detail"])
        self.assertEqual(self._lapsed("LD-07"), [])

    def test_the_report_of_the_guiding_text_and_not_of_an_unrelated_one(self):
        self._ended()
        self.decide("2099-09-01")
        self._other()
        self.assertEqual(len(self._lapsed("LD-01")), 1)
        self.assertEqual(self._lapsed("LD-07"), [])

    def _law(self, last: str, **changes) -> None:
        """LD-08: a law that says itself its last day `last`."""
        sentence = f"Luật này hết hiệu lực kể từ {words(_next(last))}."
        self.item("LD-08", LAW_A, doc_type="luat", extra=(sentence,),
                  proposed={"valid_to": {"value": last, "provenance": b5.quote(sentence, LAW_A)}}, **changes)

    def _asks(self, catalog_id: str) -> list[dict]:
        """`accept` for what B4 asks when a law is approved again."""
        keys = {i["key"] for i in self.b4(catalog_id)["items"] if i["key"] in ("status", LAW_A_ID)}
        return [ACCEPT_STATUS if key == "status" else {"key": key, "action": "accept"} for key in sorted(keys)]

    def test_the_law_corrected_to_expire_on_another_day(self):
        self._law("2099-05-14")
        self.approved("LD-08", self._asks("LD-08"))
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        ends = _ends(None) | {"resolves": {"change": None, "from": "2099-05-15"}, "source_doc_id": "12_2099_QD-TTG"}
        self.approved("LD-01", add_relations=[ends])
        self.assertEqual((self.state(GUIDE_ID), self._lapsed("LD-01")), ((EXPIRED, "2099-05-14"), []))
        self._law("2099-10-31", content=b"v2", row={"download_status": "da_duyet"})
        [entry] = self._lapsed("LD-08")
        for part in ("2099-05-15", "2099-11-01"):
            self.assertIn(part, entry["detail"])
        self.approved("LD-08", self._asks("LD-08"))
        self.assertEqual(self.state(GUIDE_ID), (IN_FORCE, None))


if __name__ == "__main__":
    unittest.main()
