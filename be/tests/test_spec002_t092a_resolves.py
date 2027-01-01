"""T092a items 4 and 5: `relation_id` of a resolution and `resolves.change` in B5 (data-model §5, FR-041 ý 3)."""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve, cli_review
from intake.b4_relations import line_key
from intake.ids import relation_id
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_cli import run_cli
from tests.test_spec002_t085_check import (
    ADMIN_ID, BODY, GUIDE_ID, GUIDE_NUM, KEY, LAW_A_ID, SCOPE, _continues, _guide_rel, _human, _override,
    two_changes,
)

UNKNOWN = "9" * 16
GUIDES = _guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1")
ACCEPT_DOC = {"key": GUIDE_ID, "action": "accept"}
DAY = "2099-05-15"


def _entry(change: str | None) -> dict:
    return {"resolves": {"change": change, "from": DAY}, "note": "không chạm", "checked_at": "2099-05-30"}


def _ends(change: str | None) -> dict:
    return {"type": "ends_guidance", "source_doc_id": ADMIN_ID, "source_locator": None, "target_doc_id": GUIDE_ID,
            "target_locator": None, "effective_from": DAY, "resolves": {"change": change, "from": DAY},
            "provenance": _human(f"Nghị định số {GUIDE_NUM} hết hiệu lực theo.")}


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class RelationIdTests(unittest.TestCase):
    ENDS = ("12_2099_QD-TTG", None, "06_2099_ND-CP", "d1")
    KEY = "12_2099_QD-TTG#|06_2099_ND-CP#d1"

    def test_only_continues_and_ends_guidance_add_resolves(self):
        res = {"change": "a" * 16, "from": DAY}
        for kind in ("continues", "ends_guidance"):
            with self.subTest(kind):
                self.assertEqual(relation_id(kind, *self.ENDS, res), _hash(f"{kind}|{self.KEY}|{'a' * 16}|{DAY}"))
                self.assertEqual(relation_id(kind, *self.ENDS, res | {"change": None}),
                                 _hash(f"{kind}|{self.KEY}||{DAY}"))
                self.assertNotEqual(relation_id(kind, *self.ENDS, res),
                                    relation_id(kind, *self.ENDS, res | {"from": "2099-05-16"}))
        for kind in ("amends", "supplements", "repeals", "replaces", "guides", "consolidates", "suspends",
                     "reschedules"):
            with self.subTest(kind):
                self.assertEqual(relation_id(kind, *self.ENDS, res), _hash(f"{kind}|{self.KEY}"))
                self.assertEqual(relation_id(kind, *self.ENDS), _hash(f"{kind}|{self.KEY}"))

    def test_line_key_tells_the_two_lines_apart_and_keeps_other_types(self):
        first, second = _continues("a" * 16), _continues("b" * 16)
        self.assertNotEqual(line_key(first), line_key(second))
        self.assertEqual(line_key(first), f"continues|{self.KEY}|{'a' * 16}|{DAY}")
        self.assertEqual(line_key(GUIDES), KEY)


class TwoLinesTests(b5.DataCase):
    def _guide(self, **changes) -> None:
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(GUIDES,), **changes)

    def _continued(self) -> list[dict]:
        return [r for r in self.lines("relations.jsonl") if r["type"] == "continues"]

    def test_drop_removes_exactly_one_of_two_lines(self):
        first, second = two_changes(self)
        self._guide()
        self.approved("LD-01", [ACCEPT_STATUS], add_relations=[_continues(first), _continues(second)])
        [gone] = [r for r in self._continued() if r["resolves"]["change"] == first]
        self._guide(content=b"v2", row={"download_status": "da_duyet"})
        self.approved("LD-01", [ACCEPT_STATUS, ACCEPT_DOC, {"key": line_key(gone), "action": "drop"}])
        self.assertEqual([r["resolves"]["change"] for r in self._continued()], [second])

    def test_the_same_line_twice_is_still_merged_or_refused(self):
        change = two_changes(self)[0]
        self._guide()
        later = _continues(change) | {"effective_from": "2099-05-20"}
        self.review("LD-01", [ACCEPT_STATUS], add_relations=[_continues(change), later])
        self.refused("khác ngày")
        self.approved("LD-01", [ACCEPT_STATUS], add_relations=[_continues(change), _continues(change)])
        self.assertEqual(len(self._continued()), 1)


class UnknownChangeTests(b5.DataCase):
    def _guide(self, **changes) -> None:
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(GUIDES,), **changes)

    def _decisions(self, change: str | None) -> dict:
        return {"ends_guidance": {"decisions": [ACCEPT_STATUS], "add_relations": [_ends(change)]},
                "continues": {"decisions": [ACCEPT_STATUS], "add_relations": [_continues(change)]},
                "unaffected_by": {"decisions": [ACCEPT_STATUS, _override(_entry(change))]}}

    def test_a_change_that_is_no_relation_is_refused_and_named(self):
        two_changes(self)
        self._guide()
        for kind, review in self._decisions(UNKNOWN).items():
            with self.subTest(kind):
                self.review("LD-01", **review)
                message = self.refused(f"resolves.change {UNKNOWN} không phải")
                self.assertIn("guides|" if kind == "unaffected_by" else f"{kind}|", message)

    def test_a_stored_change_or_null_is_accepted(self):
        for null in (False, True):
            for kind in self._decisions(None):
                with self.subTest(kind, null=null):
                    self.setUp()
                    changes = two_changes(self)
                    change = None if null else changes[0]
                    self._guide()
                    done = self.approved("LD-01", **self._decisions(change)[kind])
                    self.assertEqual(done.warnings, [])
                    rows = self.lines("relations.jsonl")
                    saved = [r["resolves"] for r in rows if "resolves" in r]
                    saved += [e["resolves"] for r in rows for e in r.get("unaffected_by") or ()]
                    self.assertEqual(saved, [{"change": change, "from": DAY}])

    def test_a_change_of_the_same_approval_is_accepted(self):
        self.item("LD-01", b5.NEW.replace("09/", "08/"), doc_type="luat")  # unrelated text in the store
        self.approved("LD-01")
        self.item("LD-02", "10/2095/QH21", doc_type="luat")
        self.approved("LD-02")
        self.item("LD-03", GUIDE_NUM, body=BODY, lines=(GUIDES,))
        self.approved("LD-03")
        sentence = f"Luật số {b5.NEW} thay thế Luật số 10/2095/QH21."
        self.item("LD-04", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day=DAY,
                  lines=(b5.relation("replaces", b5.NEW, sentence, b5.NEW, target_doc_id=LAW_A_ID, effective=DAY),))
        change = _hash(f"replaces|{b5.NEW_DOC}#d1|{LAW_A_ID}#")
        self.assertNotIn(change, [r["relation_id"] for r in self.lines("relations.jsonl")])
        done = self.approved("LD-04", [ACCEPT_STATUS],
                             add_relations=[_ends(change) | {"source_doc_id": b5.NEW_DOC}])
        self.assertEqual(done.warnings, [])
        self.assertEqual({r["type"] for r in self.lines("relations.jsonl")}, {"guides", "replaces", "ends_guidance"})

    def test_a_stored_decision_whose_change_is_gone_only_warns(self):
        first, second = two_changes(self)
        changes = {r["relation_id"]: r["type"] for r in self.lines("relations.jsonl")}
        gone = next(rid for rid in (first, second) if changes[rid] == "repeals")
        self._guide()
        self.approved("LD-01", [ACCEPT_STATUS, _override(_entry(gone))], add_relations=[_continues(gone)])

        # The changing law is approved again without that line: the decisions elsewhere lose their change.
        sentence = "Sửa đổi Điều 1 của Luật số 10/2095/QH21."
        self.item("LD-09", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day=DAY, content=b"v2",
                  row={"download_status": "da_duyet"},
                  lines=(b5.relation("amends", b5.NEW, sentence, b5.NEW, "d1", effective=DAY,
                                     target_doc_id=LAW_A_ID),))
        done = self.approved("LD-09", [ACCEPT_STATUS, {"key": b5.NEW_DOC, "action": "accept"}])
        self.assertEqual(len([w for w in done.warnings if gone in w]), 2)
        self.assertNotIn(gone, [r["relation_id"] for r in self.lines("relations.jsonl")])

        # The guiding text is approved again, writing one of the stored decisions anew: still only a warning.
        self._guide(content=b"v2", row={"download_status": "da_duyet"})
        done = self.approved("LD-01", [ACCEPT_STATUS, ACCEPT_DOC], add_relations=[_continues(gone)])
        self.assertEqual(len([w for w in done.warnings if gone in w]), 2)
        rows = self.lines("relations.jsonl")
        self.assertIn([_entry(gone)], [r.get("unaffected_by") for r in rows])
        self.assertIn(gone, [r["resolves"]["change"] for r in rows if "resolves" in r])

        # A new decision on the same text is still held to the store.
        self._guide(content=b"v3", row={"download_status": "da_duyet"})
        self.review("LD-01", [ACCEPT_STATUS, ACCEPT_DOC], add_relations=[_ends(gone)])
        self.refused(f"resolves.change {gone} không phải")


class WarningPrintedTests(b5.DataCase):
    def test_the_command_prints_the_warnings(self):
        self.item()
        done = b5_approve.Approved("LD-01", "05_2099_ND-CP", True, warnings=["cảnh báo thử"])
        with mock.patch.object(cli_review, "approve", return_value=done):
            code, out, _ = run_cli(self.root, "approve", "LD-01", "--by", "m2", today=b5.TODAY)
        self.assertEqual(code, 0)
        self.assertIn("cảnh báo thử", out)


if __name__ == "__main__":
    unittest.main()
