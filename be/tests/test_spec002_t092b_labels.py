"""T092 part B, item 1: a suspension or exception at one point marks only the chunks holding it (research R12)."""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _ACTOR = "01_2099_ND-CP", "02_2099_ND-CP"
_R1 = "1" * 16
_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử, viết đủ dài để đứng riêng một đoạn."
# Point b goes on in two paragraphs, so with a small limit it is cut into more than one chunk.
_LINES = ("Điều 1. Phạm vi mẫu", _TXT,
          "Điều 2. Đối tượng mẫu",
          "1. Các trường hợp mẫu sau đây:",
          f"a) ALFA {_TXT}",
          f"b) BETA {_TXT}", f"BETAHAI {_TXT}", f"BETABA {_TXT}",
          f"c) GAMMA {_TXT}",
          f"2. DELTA {_TXT}")
_SMALL = {"CHUNK_MAX_CHARS": "150", "CHUNK_MIN_CHARS": "10"}


def _suspends(locator: str | None, **more) -> dict:
    return fm.relation(_R1, type="suspends", source_doc_id=_ACTOR, target_doc_id=_DOC, target_locator=locator,
                       effective_from="2099-06-01", effective_to=None, **more)


def _repeals_but(*locators: str) -> dict:
    exception = {"locators": list(locators), "condition": "đối tượng mẫu", "until": None,
                 "provenance": {"method": "file_text", "evidence": "trừ đối tượng mẫu", "evidence_file": "a.docx"}}
    return fm.relation(_R1, type="repeals", source_doc_id=_ACTOR, target_doc_id=_DOC, target_locator=None,
                       effective_from="2099-06-01", exceptions=[exception])


class PointLabelTests(BuildCase):
    def _chunks(self, relation: dict, limits: dict | None = None) -> tuple[list[dict], list[str]]:
        """(chunks of the target, warning codes)."""
        with mock.patch.dict(os.environ, limits or {}):
            result = self.build(self.add(_DOC, docx(*_LINES)), relations=[relation])
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return result.chunks, [w["code"] for w in result.warnings]

    def _marked(self, chunks: list[dict]) -> list[str]:
        return [c["chunk_id"] for c in chunks if _R1 in c["effect_refs"]]

    def _holding(self, chunks: list[dict], *words: str) -> list[str]:
        return [c["chunk_id"] for c in chunks if any(word in c["content"] for word in words)]

    def _assert_split(self, chunks: list[dict]) -> None:
        self.assertGreater(len(self._holding(chunks, "BETA")), 1, "point b must span several chunks")
        clause = {c["chunk_id"] for c in chunks if "#d2k1" in c["chunk_id"]}
        self.assertGreater(len(clause), len(self._holding(chunks, "BETA")))

    def test_suspended_point_marks_every_chunk_holding_it_and_no_other(self):
        for make in (_suspends, _repeals_but):
            with self.subTest(make=make.__name__):
                chunks, codes = self._chunks(make("d2k1pb"), _SMALL)
                self._assert_split(chunks)
                self.assertEqual(self._marked(chunks), self._holding(chunks, "BETA"))
                self.assertNotIn("relation_target_not_found", codes)

    def test_range_of_points_marks_only_their_chunks(self):
        chunks, _ = self._chunks(_suspends("d2k1pa-pb"), _SMALL)
        self.assertEqual(self._marked(chunks), self._holding(chunks, "ALFA", "BETA"))

    def test_clause_and_article_mark_every_chunk_inside(self):
        for make, locator, prefix in ((_suspends, "d2k1", "#d2k1"), (_suspends, "d2", "#d2"),
                                      (_repeals_but, "d2k1", "#d2k1"), (_repeals_but, "d2", "#d2")):
            with self.subTest(make=make.__name__, locator=locator):
                chunks, _ = self._chunks(make(locator), _SMALL)
                inside = [c["chunk_id"] for c in chunks if prefix in c["chunk_id"]]
                self.assertGreater(len(inside), 1)
                self.assertEqual(self._marked(chunks), inside)

    def test_clause_in_one_chunk_keeps_the_label_of_its_point(self):
        for make in (_suspends, _repeals_but):
            with self.subTest(make=make.__name__):
                chunks, _ = self._chunks(make("d2k1pb"))
                marked = self._marked(chunks)
                self.assertEqual(marked, self._holding(chunks, "BETA"))
                self.assertEqual(len(marked), 1)

    def test_point_that_cannot_be_found_marks_every_chunk_of_the_clause(self):
        for make in (_suspends, _repeals_but):
            with self.subTest(make=make.__name__):
                chunks, codes = self._chunks(make("d2k1pe"), _SMALL)
                self.assertEqual(self._marked(chunks), [c["chunk_id"] for c in chunks if "#d2k1" in c["chunk_id"]])
                self.assertIn("relation_target_not_found", codes)


if __name__ == "__main__":
    unittest.main()
