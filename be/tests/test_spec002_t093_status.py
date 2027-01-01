"""T093 item 3: `status` of a target follows the day its source was moved to (spec 002 research R19, FR-026,
FR-027)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import NEW, NEW_DOC
from tests.fixtures_t093 import (
    AMENDS, EXPIRED, IN_FORCE, PARTLY, MoveCase, day_before, link_move, moving,
)

_LATE = "2099-09-01"  # after the mark: the fixtures run on 2099-06-01
_ORDERS = ("ABC", "ACB", "BAC", "BCA", "CAB", "CBA")


class MovedPastTheMarkTests(MoveCase):
    def test_ending_moved_past_the_mark_lifts_the_label(self):
        self.old()
        self.act()
        self.assertEqual(self.state(), (EXPIRED, "2099-05-14"))
        self.decide(_LATE, approve=False)
        flag = self.flag()
        self.assertEqual((flag["value"], flag["evidence"]), (IN_FORCE, moving(_LATE)))
        result = self.approved("LD-03")
        self.assertEqual((self.state(), self.catalog()["status"]), ((IN_FORCE, None), IN_FORCE))
        provenance = self.meta()["provenance"]
        self.assertEqual(provenance["status"]["evidence"], moving(_LATE))
        self.assertNotIn("valid_to", provenance)
        self.assertIn("LD-01", result.status_changed)
        before = self.files()
        self.assertFalse(self.approve("LD-03").changed)
        self.assertEqual(self.files(), before)
        [row] = [r for r in self.lines("relations.jsonl") if r["type"] == "replaces"]
        self.assertEqual(row["effective_from"], "2099-05-15")  # the quote states that day
        self.assertEqual(self.chunk_ends(), {"2099-08-31"})

    def test_partial_change_moved_past_the_mark(self):
        self.old()
        self.act(sentence=AMENDS, rtype="amends", place="d1")
        self.assertEqual(self.state()[0], PARTLY)
        self.decide(_LATE)
        self.assertEqual((self.state(), self.catalog()["status"]), ((IN_FORCE, None), IN_FORCE))

    def test_end_the_text_states_itself_stays(self):  # a partial change never wrote over it
        stated = "Nghị định này có hiệu lực từ ngày 01/05/2099 đến hết ngày 31/12/2099."
        self.old(effect=stated, proposed={"valid_to": {"value": "2099-12-31",
                                                       "provenance": b5.quote(stated, b5.NUM)}})
        self.act(sentence=AMENDS, rtype="amends", place="d1")
        self.assertEqual(self.state(), (PARTLY, "2099-12-31"))
        self.decide(_LATE)
        self.assertEqual(self.state(), (IN_FORCE, "2099-12-31"))
        self.assertEqual(self.meta()["provenance"]["valid_to"]["evidence"], stated)

    def test_without_a_decision_nothing_is_lifted(self):
        self.old()
        self.act()
        self.decide("2099-05-18")  # moved, but still before the mark: expired with the new end
        self.assertEqual(self.state(), (EXPIRED, "2099-05-17"))


class MovedBeforeTheMarkTests(MoveCase):
    def test_ending_brought_before_the_mark_ends_the_target(self):
        self.old()
        self.act(day="2099-07-15")
        self.assertEqual(self.state()[0], IN_FORCE)
        self.decide("2099-05-25", approve=False)
        self.assertEqual(self.flag()["value"], EXPIRED)
        self.approved("LD-03")
        self.assertEqual((self.state(), self.catalog()["status"]), ((EXPIRED, "2099-05-24"), EXPIRED))
        self.assertEqual(self.meta()["provenance"]["valid_to"]["evidence"], b5.REPLACES)
        self.assertEqual(self.chunk_ends(), {"2099-05-24"})

    def test_ending_that_stays_before_the_mark_takes_the_new_day(self):
        for new in ("2099-05-25", "2099-05-10"):
            with self.subTest(new=new):
                self.setUp()
                self.old()
                self.act()
                self.decide(new, approve=False)
                self.assertIn(f"valid_to = {day_before(new)}", self.flag()["detail"])
                self.approved("LD-03")
                self.assertEqual(self.state(), (EXPIRED, day_before(new)))
                self.assertEqual(self.chunk_ends(), {day_before(new)})


class OrderTests(MoveCase):
    def _import(self, order: str, first_day: str, new: str) -> None:
        for name, number in (("LD-01", b5.NUM), ("LD-02", NEW)):  # both are listed before any of them is read
            self.row(name, number)
        for step in order:
            if step == "A":
                self.item(check=False)
                report = self.b4()
                # Only the catalog knew A when its status was changed: no proof to go back on, a person decides.
                asks = any(i["key"] == "status" and i["severity"] == "block" for i in report["items"])
                lifted = {"key": "status", "action": "override", "value": IN_FORCE, "provenance": b5.human()}
                self.approved("LD-01", [lifted] if asks and order == "BCA" and new > first_day else None)
            elif step == "B":
                self.act(day=first_day)
            else:
                self.decide(new)

    def test_every_order_ends_the_same_when_brought_before_the_mark(self):
        for order in _ORDERS:
            with self.subTest(order=order):
                self.setUp()
                self._import(order, "2099-07-15", "2099-05-25")
                self.assertEqual((self.state(), self.catalog()["status"]), ((EXPIRED, "2099-05-24"), EXPIRED))

    def test_every_order_ends_the_same_when_moved_past_the_mark(self):
        for order in _ORDERS:
            with self.subTest(order=order):
                self.setUp()
                self._import(order, "2099-05-15", _LATE)
                self.assertEqual((self.state()[0], self.catalog()["status"]), (IN_FORCE, IN_FORCE))
                if order != "BCA":  # the person's override writes no end either
                    self.assertIsNone(self.state()[1])


class DroppedDecisionTests(MoveCase):
    _KEY = f"reschedules|99_2099_QD-TTG#|{NEW_DOC}#"

    def _drop(self) -> None:
        self.reapprove("LD-02", [{"key": self._KEY, "action": "drop", "note": "đính chính"}])
        self.assertEqual([r for r in self.lines("relations.jsonl") if r["type"] == "reschedules"], [])

    def test_dropping_brings_the_label_back(self):
        self.old()
        self.act()
        self.reapprove("LD-02", add_relations=[link_move(_LATE)])
        self.assertEqual((self.state(), self.catalog()["status"]), ((IN_FORCE, None), IN_FORCE))
        self._drop()
        self.assertEqual((self.state(), self.catalog()["status"]), ((EXPIRED, "2099-05-14"), EXPIRED))

    def test_dropping_an_earlier_day_lifts_the_label_it_gave(self):
        self.old()
        self.act(day="2099-07-15")
        self.reapprove("LD-02", add_relations=[link_move("2099-05-25")])
        self.assertEqual(self.state(), (EXPIRED, "2099-05-24"))
        self._drop()
        self.assertEqual((self.state(), self.catalog()["status"]), ((IN_FORCE, None), IN_FORCE))
        self.assertEqual(self.meta()["provenance"]["status"]["evidence"], b5.REPLACES)

    def test_approving_the_decision_text_without_the_line_brings_it_back(self):
        self.old()
        self.act()
        self.decide(_LATE)
        self.item("LD-03", "12/2099/NĐ-CP", effect="Nghị định này có hiệu lực kể từ ngày 20 tháng 5 năm 2099.",
                  day="2099-05-20", content=b"second file", row={"download_status": "da_duyet"}, check=False)
        self.b4("LD-03")
        self.assertEqual(self.flag()["value"], EXPIRED)
        duplicate = {"key": "12_2099_ND-CP", "action": "accept"}
        self.approved("LD-03", [b5.ACCEPT_STATUS, duplicate])
        self.assertEqual(self.state(), (EXPIRED, "2099-05-14"))


class StoppedApprovalTests(MoveCase):
    STEPS = ("write_bytes_atomic", "write_json", "record_status", "update_row")

    def _ready(self) -> None:
        self.setUp()
        self.old()
        self.act()
        self.decide(_LATE, approve=False)
        self.review("LD-03")

    def test_run_again_after_a_stop_gives_the_same_bytes(self):
        self._ready()
        self.approve("LD-03")
        expected = self.files()
        self.assertEqual(self.state()[0], IN_FORCE)
        real = {name: getattr(b5_approve, name) for name in self.STEPS}
        for stop_at in range(1, 50):
            self._ready()
            calls: list[str] = []

            def failing(name):
                def call(*args, **kwargs):
                    calls.append(name)
                    if len(calls) == stop_at:
                        raise OSError("disk full")
                    return real[name](*args, **kwargs)
                return call

            with mock.patch.multiple(b5_approve, **{name: failing(name) for name in self.STEPS}):
                try:
                    self.approve("LD-03")
                except OSError:
                    pass
                else:
                    break
            with self.subTest(stop_at=stop_at, step=calls[-1]):
                self.approve("LD-03")
                self.assertEqual(self.files(), expected)
        self.assertGreater(stop_at, 5)


if __name__ == "__main__":
    unittest.main()
