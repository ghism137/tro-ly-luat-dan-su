"""Independent check of T084 on chunks: `reschedules` with the other two forms (spec 001 FR-031, FR-036; spec 002
research R12, data-model §6). Every sentence and number is made up.

An `expectedFailure` case states what the spec asks and the code does not do yet.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _OTHER, _ADMIN = "01_2099_ND-CP", "02_2099_ND-CP", "12_2099_QD-TTG"
_BASE = "2099-03-01"
_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TXT,
          "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}")
_POINTS = ("Điều 1. Phạm vi mẫu", _TXT,
           "Điều 2. Đối tượng mẫu", f"1. {_TXT}", "2. Gồm các trường hợp:", f"a) {_TXT}", f"b) {_TXT}")


def _proof(text: str = "Điều khoản giả lập") -> dict:
    return {"method": "file_text", "evidence": text, "evidence_file": "a.docx"}


def _resched(effective: str, *, new_from: str | None = None, new_to: str | None = None, target: str = _DOC,
             locator: str | None = None, rel_id: str = "1" * 16) -> dict:
    return {"relation_id": rel_id, "type": "reschedules", "source_doc_id": _ADMIN, "source_locator": None,
            "target_doc_id": target, "target_locator": locator, "effective_from": effective,
            "new_valid_from": new_from, "new_valid_to": new_to, "provenance": _proof("Đổi ngày mẫu")}


def _part_end(locator: str) -> dict:
    """An entry whose sentence states only an end: its start is the general day (spec 001 FR-031)."""
    return {"locators": [locator], "valid_from": _BASE, "valid_to": "2099-12-31", "provenance": _proof()}


class CheckChunkT084Tests(BuildCase):
    def _days(self, result, doc_id: str = _DOC) -> dict[str, tuple]:
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"].split("#")[1]: (c["valid_from"], c["valid_to"])
                for c in result.chunks if c["doc_id"] == doc_id}

    def test_two_changes_of_one_point_keep_the_latest_of_each_day(self):
        first = _resched("2099-01-01", new_from="2099-04-01", new_to="2099-10-31", locator="d2k2pa")
        later = _resched("2099-02-01", new_to="2099-11-30", locator="d2k2pa", rel_id="2" * 16)
        days = self._days(self.build(self.add(_DOC, docx(*_POINTS)), relations=[later, first]))
        self.assertEqual(days.pop("d2k2pa"), ("2099-04-01", "2099-11-30"))
        self.assertEqual(set(days.values()), {(_BASE, None)})
        self.assertIn("d2k2pb", days)

    def test_a_change_of_another_text_moves_nothing_here(self):
        other = _resched("2099-01-01", new_from="2099-09-01", target=_OTHER)
        result = self.build(self.add(_DOC, docx(*_LINES)), self.add(_OTHER, docx(*_LINES)), relations=[other])
        self.assertEqual(set(self._days(result).values()), {(_BASE, None)})
        self.assertEqual(set(self._days(result, _OTHER).values()), {("2099-09-01", None)})

    @unittest.expectedFailure  # the general day copied into the part-end entry overrides the rescheduled start
    def test_a_part_with_only_its_own_end_follows_the_new_start(self):
        for new_from in ("2099-08-01", "2099-01-15"):
            with self.subTest(new_from=new_from):
                doc = self.add(_DOC, docx(*_LINES), effective_exceptions=[_part_end("d2k2")])
                days = self._days(self.build(doc, relations=[_resched("2099-02-01", new_from=new_from)]))
                self.assertEqual(days["d2k2"], (new_from, "2099-12-31"))

    @unittest.expectedFailure  # a change of the whole text is applied, then reported as "target not found"
    def test_a_change_of_the_whole_text_raises_no_warning(self):
        result = self.build(self.add(_DOC, docx(*_LINES)), relations=[_resched("2099-02-01", new_from="2099-08-01")])
        self.assertEqual(set(self._days(result).values()), {("2099-08-01", None)})
        self.assertEqual([w for w in result.warnings if w["code"] == "relation_target_not_found"], [])


if __name__ == "__main__":
    unittest.main()
