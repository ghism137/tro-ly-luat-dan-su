"""T071: suspension of effect blocks approval (spec 002 FR-016, spec 001 FR-029). All data is made up."""

import json
import unicodedata
import unittest

from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS

CODE = "suspension"
DETAIL = "09/2099/NĐ-CP ngưng hiệu lực Điều 2 từ ngày 01/6/2099"
SENTENCE = "Ngưng hiệu lực Điều 2 của Nghị định số 09/2099/NĐ-CP cho đến khi có quy định mới."
PAGE = "05_2099_ND-CP__thu__nguon.html"


def conflict(detail: str = DETAIL, field: str = "suspends") -> dict:
    return {"field": field, "detail": detail, "evidence": [f.quote(f.EFFECT)]}


def html(status: str) -> str:
    return f"<html><body><p>Tình trạng hiệu lực: {status}</p></body></html>"


def said(result: dict, code: str = CODE) -> list[tuple]:
    return [(i["key"], i["severity"]) for i in result["items"] if i["code"] == code]


class RecordedByB3Tests(unittest.TestCase):
    def test_a_suspends_entry_blocks_instead_of_warning(self):
        result = f.report(proposed=f.proposed(conflicts=[conflict()]))
        self.assertEqual(said(result), [("suspends", "block")])
        self.assertEqual(said(result, "agent_conflict"), [])
        [entry] = [i for i in result["items"] if i["code"] == CODE]
        self.assertEqual((entry["detail"], entry["evidence"]), (DETAIL, f.EFFECT))
        self.assertFalse(result["passed"])

    def test_other_conflicts_still_only_warn(self):
        result = f.report(proposed=f.proposed(conflicts=[conflict(field="valid_from")]))
        self.assertEqual((said(result), said(result, "agent_conflict")), ([], [("valid_from", "warn")]))

    def test_an_unusable_proposal_does_not_lose_it(self):
        result = f.report(proposed=f.proposed(conflicts=[conflict()], unknown_key=1))
        self.assertEqual(said(result), [("suspends", "block")])


class PhraseTests(unittest.TestCase):
    def warned(self, text: str = f.TEXT, **changes) -> list[str]:
        result = f.report(text=text, **changes)
        return [i["detail"] for i in result["items"] if i["code"] == "checklist" and i["key"] == "suspends"]

    def test_each_wording_in_any_case_and_form(self):
        for phrase in ("ngưng hiệu lực", "NGƯNG  HIỆU\nLỰC", "Ngưng thi hành", "ngưng áp dụng",
                       unicodedata.normalize("NFD", "ngưng hiệu lực")):
            with self.subTest(phrase=phrase):
                [detail] = self.warned(f"{f.TEXT}\nCâu trước. Nay {phrase} quy định thử. Câu sau.")
                self.assertIn("quy định thử.", detail)
                self.assertNotIn("Câu trước", detail)

    def test_a_footnote_counts_and_a_long_sentence_is_cut(self):
        notes = [{"marker": "[^1]", "text": "a " * 300 + SENTENCE[:-1] + " b" * 300}]
        [detail] = self.warned(structure=f.structure(footnotes=notes))
        self.assertLess(len(detail), 350)
        self.assertIn("Ngưng hiệu lực Điều 2", detail)

    def test_no_warning_without_the_words_or_once_b3_recorded_it(self):
        self.assertEqual(self.warned(), [])
        self.assertEqual(self.warned(f"{f.TEXT}\n{SENTENCE}", proposed=f.proposed(conflicts=[conflict()])), [])


class SourcePageTests(unittest.TestCase):
    def test_the_page_blocks_in_place_of_status_conflict(self):
        for printed in ("Ngưng hiệu lực", "Ngưng hiệu lực một phần", "Ngưng hiệu lực toàn bộ"):
            with self.subTest(printed):
                result = f.report(snapshots={PAGE: html(printed)})
                self.assertEqual(said(result), [("status", "block")])
                self.assertEqual((said(result, "status_conflict"), said(result, "status_unconfirmed")), ([], []))
                self.assertNotIn("status", result["merged_meta"]["provenance"])

    def test_it_wins_over_another_page(self):
        pages = {"a__nguon.html": html("Chưa có hiệu lực"), "b__nguon.html": html("Ngưng hiệu lực")}
        result = f.report(snapshots=pages)
        self.assertEqual((said(result), said(result, "status_conflict")), ([("status", "block")], []))


class ApproveTests(b5.DataCase):
    def recorded(self) -> None:
        self.item(check=False)
        path = self.folder("LD-01") / "proposed.meta.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["conflicts"] = [conflict()]
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        self.b4()

    def decide(self, key: str, action: str, **changes) -> None:
        others = [] if key == "status" else [ACCEPT_STATUS]
        self.review(decisions=[*others, {"key": key, "action": action, **changes}])

    def test_a_b3_entry_is_not_accepted_or_overridden(self):
        self.recorded()
        for action, changes in (("accept", {"note": "đã đọc"}), ("drop", {}), ("drop", {"note": "  "}),
                                ("override", {"value": "x", "provenance": b5.human(), "note": "đã đọc"})):
            with self.subTest(action=action, changes=changes):
                self.decide("suspends", action, **changes)
                self.refused("suspends")

    def test_a_b3_entry_goes_with_a_noted_drop(self):
        self.recorded()
        self.decide("suspends", "drop", note="câu chỉ nói về thủ tục ngưng hiệu lực")
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.catalog()["download_status"], "da_duyet")

    def test_no_decision_on_status_settles_a_page_entry(self):
        self.item(snapshots={PAGE: html("Ngưng hiệu lực một phần")})
        proof = b5.human()
        for action, changes in (("accept", {"note": "đã mở"}), ("drop", {"note": "không đúng"}),
                                ("override", {"value": "con_hieu_luc", "provenance": proof, "note": "đã mở"})):
            with self.subTest(action):
                self.decide("status", action, **changes)
                self.refused("suspension")

    def test_a_report_without_the_entry_does_not_let_it_through(self):
        self.recorded()
        path = self.folder("LD-01") / "report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["items"] = [i for i in report["items"] if i["code"] != CODE]
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        self.review()
        self.refused("suspends|chạy lại B4")


if __name__ == "__main__":
    unittest.main()
