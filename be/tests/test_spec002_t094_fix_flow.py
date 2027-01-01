"""Fix of T094 after its independent check: a change that is gone or on a blocked line, a `change` null with no
`guides` line, an exception to the end of one place, and the last possible day (spec 002 FR-041 ý 3, FR-016 ý 11).

All numbers and sentences are made up.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_build
from ingestion.v2_lapsed import flag_blocked
from ingestion.v2_manifest import BlockedLine
from ingestion.v2_redate import lapse_notes, lapsed_ids
from ingestion.v2_split import Options
from ingestion.v2_validity_dates import day_after
from intake.b5_approve import ApproveError
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests import test_spec002_t094_check_guidance as check
from tests.fixtures_b5 import ACCEPT_STATUS, NUM
from tests.fixtures_t093 import IN_FORCE, effect
from tests.test_spec002_t085_check import GUIDE_ID, LAW_A, LAW_A_ID
from tests.test_spec002_t085b_chunks import _GUIDE, _LAW_A, _LAW_B, _R1, _R2, _R3, _dec_rel
from tests.test_spec002_t093_guidance import _A_D1, _D, _END_A
from tests.test_spec002_t093_recheck import _LAST, _Recheck
from tests.test_spec002_t093_recheck_flow import _Flow

CODE = "decision_lapsed"
_GONE = "9" * 16  # a `change` that no row of the store holds
_BAD = {"relation_id": _R1, "type": "replaces", "target_doc_id": _LAW_A}  # a line that fails the schema


class MissingChangeChunkTests(_Recheck):
    _ends = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": _R1, "from": _D}, effective_from=_D)

    def _run(self, *relations):
        """(`valid_to` of the decree, the warnings); a `str` relation is a line that cannot be read."""
        records = (self._law(), self._law(_LAW_B, valid_from=_D), self._doc(_GUIDE))
        self.manifest(*records, relations=relations)
        result = v2_build.build(Options.from_env())
        ends = {c["valid_to"] for c in result.chunks if c["doc_id"] == _GUIDE}
        return ends, [w for w in result.warnings if w["code"] == CODE]

    def test_the_change_is_gone(self):
        ends, [warning] = self._run(_A_D1, self._ends)
        self.assertEqual((ends, warning["relation_id"], warning["old_date"], warning["new_date"]),
                         ({None}, _R2, _D, ""))
        self.assertNotIn("chưa đối chiếu", warning["detail"])

    def test_the_change_is_there(self):
        self.assertEqual(self._run(_A_D1, _END_A, self._ends), ({_LAST}, []))

    def test_the_line_of_the_change_is_blocked(self):
        ends, [warning] = self._run(_A_D1, self._ends, _BAD)
        self.assertEqual(ends, {_LAST})
        for part in ("chưa đối chiếu được", "dòng 3"):
            self.assertIn(part, warning["detail"])

    def test_a_blocked_line_with_no_readable_id_may_be_the_change(self):
        ends, [warning] = self._run(_A_D1, self._ends, "{hỏng")
        self.assertEqual(ends, {_LAST})
        for part in ("chưa đối chiếu được", "dòng 3"):
            self.assertIn(part, warning["detail"])

    def test_another_blocked_line_with_an_id_does_not_keep_it(self):
        ends, [warning] = self._run(_A_D1, self._ends, _BAD | {"relation_id": _R3})
        self.assertEqual(ends, {None})
        self.assertNotIn("chưa đối chiếu", warning["detail"])

    def test_a_chain_on_a_gone_change(self):
        second = _dec_rel(_R3, "continues", _GUIDE, {"change": _R2, "from": _D}, effective_to="2098-01-01")
        ends, warned = self._run(_A_D1, self._ends, second)
        self.assertEqual((ends, sorted(w["relation_id"] for w in warned)), ({None}, [_R2, _R3]))


class NoGuidesLineTests(unittest.TestCase):
    _ends = {"relation_id": "ends", "type": "ends_guidance", "source_doc_id": "e_ADMIN", "source_locator": None,
             "target_doc_id": "c_DECREE", "target_locator": None, "effective_from": _D,
             "resolves": {"change": None, "from": _D}}

    def test_the_decision_stays_and_says_why(self):
        metas = {"c_DECREE": {"doc_id": "c_DECREE", "doc_type": "nghi_dinh"}}
        note = lapse_notes(metas, [self._ends])["ends"]
        self.assertEqual(note[:2], (_D, ""))
        self.assertIn("guides", note[2])
        self.assertEqual(lapsed_ids(metas, [self._ends]), set())


class BlockedRowTests(unittest.TestCase):
    """B4 and B5 still hold the row of a blocked line: it must not show its change as moved, as the chunks do not."""

    def test_a_blocked_row_does_not_say_its_change_moved(self):
        metas = {"c_DECREE": {"doc_id": "c_DECREE", "doc_type": "nghi_dinh"}}
        change = {"relation_id": "change", "type": "amends", "source_doc_id": "b_LAW", "target_doc_id": "a_LAW",
                  "target_locator": "d1", "effective_from": "2099-09-01"}  # not the day the decision resolved
        ends = NoGuidesLineTests._ends | {"resolves": {"change": "change", "from": _D}}
        self.assertEqual(lapsed_ids(metas, [change, ends]), {"ends"})
        marked = flag_blocked([change, ends], [BlockedLine("relations.jsonl", 1, "hỏng", relation_id="change")])
        self.assertEqual(lapsed_ids(metas, marked), set())
        self.assertIn("dòng 1", lapse_notes(metas, marked)["ends"][2])


class BlockedLineInB4Tests(_Flow):
    """B4 and B5 read the store without the schema: they must conclude as the chunks do."""

    def _break(self, relation_id: str) -> None:
        rows = self.lines("relations.jsonl")
        for row in rows:
            if row["relation_id"] == relation_id:
                row["unknown_field"] = 1
        fm.write_jsonl(self.root / "van_ban" / "relations.jsonl", rows)

    def _entries(self, catalog_id: str) -> list[dict]:
        return [i for i in self.b4(catalog_id)["items"] if i["code"] == CODE]

    def test_a_blocked_change_keeps_the_decision_and_asks(self):
        change = self._ended()
        self._break(change)
        [entry] = self._entries("LD-01")
        for part in ("chưa đối chiếu được", "relations.jsonl dòng"):
            self.assertIn(part, entry["detail"])

    def test_a_change_that_gets_another_id_lapses_in_the_review_that_causes_it(self):
        change = self._ended()
        rows = [r for r in self.lines("relations.jsonl") if r["relation_id"] != change]
        fm.write_jsonl(self.root / "van_ban" / "relations.jsonl", rows)
        [entry] = self._entries("LD-01")
        self.assertNotIn("chưa đối chiếu", entry["detail"])

    def test_approving_the_law_again_with_another_place_ends_the_decision(self):
        self._ended()
        sentence = f"Sửa đổi Điều 2 của Luật số {LAW_A}."
        line = b5.relation("amends", b5.NEW, sentence, b5.NEW, "d2", effective="2099-05-15", target_doc_id=LAW_A_ID)
        self.item("LD-02", b5.NEW, doc_type="luat", extra=(sentence,), effect=effect("2099-05-15"), day="2099-05-15",
                  lines=(line,), content=b"v2", row={"download_status": "da_duyet"})
        [entry] = self._entries("LD-02")
        self.assertIn("ngày mới (trống", entry["detail"])
        asks = [{"key": i["key"], "action": "accept"} for i in self.report("LD-02")["items"]
                if i["severity"] == "block" and i["key"] != "status"]
        result = self.approved("LD-02", [ACCEPT_STATUS, *asks])
        self.assertIn("không còn hiệu lực", " ".join(result.warnings))
        self.assertEqual(self.state(GUIDE_ID), (IN_FORCE, None))


class PlaceExceptionTests(b5.DataCase):
    def _approve(self, *sentences: str, exceptions: tuple = (), days: tuple = (), extra: tuple = ()):
        """Khoản 2, 3, … of Điều 5 are `sentences`; `days`: numbers of the Khoản given a `valid_to`; `exceptions`:
        numbers of the Khoản given an `expiry_exceptions` item."""
        self.item(body="\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, "Điều 5. Mẫu",
                                  "1. Nội dung khác.", *(f"{n}. {s}" for n, s in enumerate(sentences, 2))]))
        proof = lambda n: {"action": "override", "provenance": b5.quote(sentences[n - 2], NUM, "file_text")}
        ends = [{"key": f"effective_exceptions|d5k{n}", **proof(n),
                 "value": {"locators": [f"d5k{n}"], "valid_from": "2099-05-01", "valid_to": "2100-12-30"}}
                for n in days]
        kept = [{"key": f"d5k{n}", **proof(n),
                 "value": {"locators": None, "condition": "trường hợp", "until": None}} for n in exceptions]
        self.approved("LD-01", [ACCEPT_STATUS, *ends, *kept, *extra])

    _END = "Khoản này không còn hiệu lực từ ngày 31/12/2100, trừ trường hợp {}."

    def test_the_exception_of_one_place_does_not_settle_another(self):
        with self.assertRaisesRegex(ApproveError, "d5k3.*expiry_with_exception"):
            self._approve(self._END.format("mẫu"), self._END.format("khác"), exceptions=(2,), days=(2, 3))

    def test_each_place_with_its_own_exception(self):
        self._approve(self._END.format("mẫu"), self._END.format("khác"), exceptions=(2, 3), days=(2, 3))
        self.assertEqual(len(self.meta()["expiry_exceptions"]), 2)

    def test_a_sentence_that_ends_no_place_of_the_text_still_refuses(self):
        sentence = "Nghị định số 12/2090/NĐ-CP hết hiệu lực kể từ ngày 31/12/2100, trừ trường hợp mẫu."
        with self.assertRaisesRegex(ApproveError, "không nói chính văn bản này"):
            self._approve(sentence, exceptions=(2,))


class UnreadDecreeOtherWayTests(_Recheck):
    """The other side of the unread decree: what is cleared, or starts later as a whole, does not make others wait."""

    _circular_waits = check.UnreadDecreeTests._circular_waits

    def _both(self, *relations, **decree) -> list[tuple[bool, bool]]:
        found = []
        for readable in (True, False):
            self.setUp()
            found.append(self._circular_waits(*relations, readable=readable, **decree))
        return found

    def test_the_article_the_circular_guides_is_cleared(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, check._RESOLVES, target_loc="d2")
        self.assertEqual(self._both(_A_D1, check._circular_to("d2"), kept), [(False, False)] * 2)

    def test_the_whole_decree_is_cleared(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, check._RESOLVES)
        self.assertEqual(self._both(_A_D1, check._circular_to("d2"), kept), [(False, False)] * 2)

    def test_a_new_article_as_a_whole_does_not_carry_the_circular(self):
        line = check._circular_to("d2k2")
        self.assertEqual(self._circular_waits(check._WHOLE, line, readable=False, **check._later("d2")),
                         (False, False))


class LastDayTests(_Recheck):
    def test_no_day_follows_the_last_one(self):
        self.assertEqual((day_after("9999-12-30"), day_after("9999-12-31")), ("9999-12-31", None))

    def test_a_law_and_a_part_that_end_on_it_change_nothing(self):
        part = {"locators": ["d54"], "valid_from": "2095-06-01", "valid_to": "9999-12-31",
                "provenance": _A_D1["provenance"]}
        for changes in ({"valid_to": "9999-12-31"}, {"effective_exceptions": [part]}):
            with self.subTest(changes=changes):
                result = self.build(self._law(**changes), self._doc(_GUIDE), relations=[_A_D1])
                self.assertEqual(result.blocked, [])
                self.assertEqual([c for c in result.chunks if "guidance_pending" in c], [])

    def test_a_decision_on_a_text_that_ends_on_it(self):
        ends = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": None, "from": _D}, effective_from=_D)
        result = self.build(self._law(valid_to="9999-12-31"), self._doc(_GUIDE), relations=[_A_D1, ends])
        self.assertEqual(result.blocked, [])

    def test_a_page_that_says_expired_against_it(self):
        from intake.html_text import SourcePage
        from intake.status_rules import conclude_status

        page = SourcePage("trang mẫu", status="Hết hiệu lực toàn bộ", valid_to="1/1/2099")
        found = conclude_status(status_as_of="2099-01-01", catalog_status="con_hieu_luc", valid_from="2095-01-01",
                                valid_from_provenance={"method": "agent", "evidence": "a", "evidence_file": "a"},
                                valid_to="9999-12-31",
                                valid_to_provenance={"method": "agent", "evidence": "b", "evidence_file": "a"},
                                page=page, page_file="p.html")
        self.assertTrue(found.conflict)


if __name__ == "__main__":
    unittest.main()
