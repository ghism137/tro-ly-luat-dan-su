"""An introduction with another date than what it introduces is a chunk of its own (spec 002 FR-006, FR-031)."""

import os
import unittest
from unittest import mock

from ingestion import v2_validity
from ingestion.v2_leads import lead_spans
from intake.schemas import validate
from intake.structure import parse_document
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _LAW, _VBHN = "01_2099_ND-CP", "02_2099_ND-CP", "04_VBHN-ABC"
_BASE, _EARLY, _LATE, _BEFORE = "2099-03-01", "2099-01-15", "2099-06-01", "2099-05-31"
_TITLE, _INTRO = "Điều 5. Đối tượng mẫu", "Đối tượng giả lập gồm các trường hợp sau:"
_K1, _PA, _PB = "1. Khoản một giả lập gồm:", "a) trường hợp mẫu thứ nhất;", "b) trường hợp mẫu thứ hai."
_K2 = "2. Khoản hai giả lập do nhóm tự đặt."
_LINES = (_TITLE, _INTRO, _K1, _PA, _PB, _K2)
_LONG = " ".join(["Chữ giả lập do nhóm tự đặt để kéo dài câu."] * 5)
_SMALL = {"CHUNK_MAX_CHARS": "150", "CHUNK_MIN_CHARS": "80", "CHUNK_SOLID_MAX_CHARS": "150"}


def exception(day, *locators):
    return {"locators": list(locators), "valid_from": day,
            "provenance": {"method": "file_text", "evidence": "Câu giả lập", "evidence_file": "a.docx"}}


def relation(target="d5k1", **changes):
    return fm.relation("1" * 16, target_locator=target, **changes)


class LeadCase(BuildCase):
    def chunks(self, lines=_LINES, exceptions=(), relations=(), vbhn=False, doc_id=_DOC):
        """{locator: (content, valid_from, valid_to)} of one document. Each line must be in exactly one chunk."""
        meta = {"effective_exceptions": [exception(day, *locs) for day, *locs in exceptions]} if exceptions else {}
        records = [self.add(_DOC, docx(*lines), **meta)]
        if vbhn:
            records.append(self.add(_VBHN, docx(*lines), is_consolidated=True, consolidates=_DOC,
                                    consolidated_through=[_LAW]))
        result = self.build(*records, relations=relations)
        self.assertEqual(result.blocked, [])
        ids = [c["chunk_id"] for c in result.chunks]
        self.assertEqual(len(ids), len(set(ids)))
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        mine = [c for c in result.chunks if c["doc_id"] == doc_id]
        for line in (line.replace("[^1]", "") for line in lines):
            if len(line) < 150:  # a longer one may be cut into pieces
                self.assertEqual(sum(line in c["content"] for c in mine), 1, line)
        self.warnings = result.warnings
        return {c["chunk_id"].split("#")[1]: (c["content"], c["valid_from"], c["valid_to"]) for c in mine}

    def dates(self, found):
        return {loc: value[1] for loc, value in found.items()}


class ExceptionTests(LeadCase):
    def test_first_point_earlier_or_later(self):
        for day in (_EARLY, _LATE):
            with self.subTest(day=day):
                found = self.chunks(exceptions=((day, "d5k1pa"),))
                self.assertEqual(self.dates(found), {"d5k1~1": _BASE, "d5k1pa": day, "d5k1pb": _BASE, "d5k2": _BASE})
                self.assertEqual(found["d5k1~1"][0], f"{_TITLE}\n{_INTRO}\n{_K1}")
                self.assertIn({"code": "chunk_below_min", "chunk_id": f"{_DOC}#d5k1~1", "size": len(found["d5k1~1"][0]),
                               "doc_id": _DOC}, self.warnings)

    def test_later_point_keeps_the_introduction_with_the_first(self):
        found = self.chunks(exceptions=((_LATE, "d5k1pb"),))
        self.assertEqual(self.dates(found), {"d5k1pa": _BASE, "d5k1pb": _LATE, "d5k2": _BASE})
        self.assertIn(_K1, found["d5k1pa"][0])

    def test_same_date_is_not_cut_apart(self):
        for day, locator in ((_BASE, "d5k1pa"), (_BASE, "d5k1"), (_LATE, "d5")):
            with self.subTest(at=(locator, day)):
                self.assertEqual([loc for loc in self.chunks(exceptions=((day, locator),)) if "~" in loc], [])

    def test_exception_on_a_whole_clause_keeps_its_introduction_with_the_points(self):
        self.assertNotIn("d5k1~1", self.chunks(exceptions=((_LATE, "d5k1"),)))

    def test_first_clause_with_an_introduced_article(self):
        for day in (_EARLY, _LATE):
            with self.subTest(day=day):
                found = self.chunks(exceptions=((day, "d5k1"),))
                self.assertEqual(self.dates(found), {"d5~1": _BASE, "d5k1": day, "d5k2": _BASE})
                self.assertEqual(found["d5~1"][0], f"{_TITLE}\n{_INTRO}")

    def test_title_alone_goes_with_the_first_clause(self):
        for first in (_TITLE, _TITLE + "[^1]"):
            with self.subTest(first=first):
                found = self.chunks((first, _K1, _PA, _PB, _K2), exceptions=((_LATE, "d5k1"),))
                self.assertEqual(self.dates(found), {"d5k1": _LATE, "d5k2": _BASE})
                self.assertIn(_TITLE, found["d5k1"][0])

    def test_first_line_of_an_untitled_article_is_an_introduction(self):
        first = "Điều 5. " + _INTRO
        found = self.chunks((first, _K1, _K2), exceptions=((_LATE, "d5k1"),))
        self.assertEqual(self.dates(found), {"d5~1": _BASE, "d5k1": _LATE, "d5k2": _BASE})
        self.assertEqual(found["d5~1"][0], first)

    def test_points_without_clauses(self):
        found = self.chunks((_TITLE, _INTRO, _PA, _PB), exceptions=((_LATE, "d5pa"),))
        self.assertEqual(self.dates(found), {"d5~1": _BASE, "d5pa": _LATE, "d5pb": _BASE})
        found = self.chunks((_TITLE, _INTRO, _PA, _PB), exceptions=((_LATE, "d5pb"),))
        self.assertEqual(self.dates(found), {"d5pa": _BASE, "d5pb": _LATE})

    def test_nested_exceptions(self):
        lines = (_TITLE, _INTRO, "1. Khoản một giả lập.", "2. Khoản hai giả lập.", "3. Khoản ba gồm:", _PA, _PB)
        found = self.chunks(lines, exceptions=((_LATE, "d5k3"), (_EARLY, "d5k3pa")))
        self.assertEqual({k: v for k, v in self.dates(found).items() if k.startswith("d5k3")},
                         {"d5k3~1": _LATE, "d5k3pa": _EARLY, "d5k3pb": _LATE})
        same = self.chunks(lines, exceptions=((_LATE, "d5k3"), (_LATE, "d5k3pa")))
        self.assertNotIn("d5k3~1", same)

    def test_both_introductions(self):
        found = self.chunks(exceptions=((_LATE, "d5k1"), (_EARLY, "d5k1pa")))
        self.assertEqual(self.dates(found), {"d5~1": _BASE, "d5k1~1": _LATE, "d5k1pa": _EARLY, "d5k1pb": _LATE,
                                             "d5k2": _BASE})

    def test_long_article_and_long_introduction(self):
        with mock.patch.dict(os.environ, _SMALL):
            found = self.chunks((_TITLE, _INTRO, f"1. {_LONG}", f"2. {_LONG}"), exceptions=((_LATE, "d5k1"),))
            self.assertEqual({v[1] for k, v in found.items() if k.startswith("d5k1")}, {_LATE})
            self.assertEqual(found["d5~1"], (f"{_TITLE}\n{_INTRO}", _BASE, None))
            found = self.chunks((_TITLE, _LONG, _K1, _PA, _PB), exceptions=((_LATE, "d5k1"),))
        intro = [v for k, v in found.items() if k.startswith("d5~")]
        self.assertGreater(len(intro), 1)
        self.assertEqual({v[1] for v in intro}, {_BASE})


class RelationTests(LeadCase):
    def test_first_clause_in_the_original_text(self):
        found = self.chunks(relations=[relation()])
        self.assertEqual(found["d5~1"], (f"{_TITLE}\n{_INTRO}", _BASE, None))
        self.assertEqual(found["d5k1"][2], _BEFORE)

    def test_original_and_consolidated_text(self):
        for doc_id, expected in ((_DOC, (_BASE, _BEFORE)), (_VBHN, (_LATE, None))):
            with self.subTest(doc_id=doc_id):
                found = self.chunks(relations=[relation("d5k1pa")], vbhn=True, doc_id=doc_id)
                self.assertEqual(found["d5~1"][1:], (_BASE, None))
                self.assertEqual(found["d5k1"][1:], expected)
                self.assertNotIn("d5k1~1", found)  # the whole clause takes the date (R12)

    def test_a_change_that_moves_no_date_cuts_nothing(self):
        found = self.chunks(relations=[relation(partial=True)])
        self.assertNotIn("d5~1", found)
        found = self.chunks(relations=[relation(partial=True)], vbhn=True)  # the new words are in it now
        self.assertIn("d5~1", found)

    def test_whole_article_cuts_nothing(self):
        self.assertNotIn("d5~1", self.chunks(relations=[relation("d5")], vbhn=True))

    def test_blocked_consolidated_text_is_absent(self):
        record = self.add(_DOC, docx(*_LINES))
        broken = self.add(_VBHN, b"not a zip", is_consolidated=True, consolidates=_DOC, consolidated_through=[_LAW])
        result = self.build(record, broken, relations=[relation(partial=True)])
        self.assertNotIn(f"{_DOC}#d5~1", [c["chunk_id"] for c in result.chunks])


class UnchangedTests(LeadCase):
    def test_no_special_date_leaves_the_chunks_as_before(self):
        found = self.chunks()
        self.assertEqual({k: v[0] for k, v in found.items()}, {"d5": "\n".join(_LINES)})
        with mock.patch.dict(os.environ, _SMALL):
            found = self.chunks()
        self.assertEqual({k: v[0] for k, v in found.items()},
                         {"d5k1": "\n".join(_LINES[:5]), "d5k2": _K2})


class CostTests(LeadCase):
    def calls(self, clauses):
        """(date computations, indexes built) of one build of a document with `clauses` introductions."""
        lines = [_TITLE, _INTRO]
        for n in range(1, clauses + 1):
            lines += [f"{n}. Khoản {n} giả lập gồm:", f"a) trường hợp {n} thứ nhất;", f"b) trường hợp {n} thứ hai."]
        with mock.patch.object(v2_validity, "_values", wraps=v2_validity._values) as values, \
                mock.patch.object(v2_validity, "Positions", wraps=v2_validity.Positions) as positions:
            self.chunks(tuple(lines), relations=[relation()], vbhn=True)
        return values.call_count, positions.call_count

    def test_work_does_not_grow_with_the_number_of_introductions(self):
        self.assertEqual(self.calls(2), self.calls(20))


class SpanTests(unittest.TestCase):
    def spans(self, *lines):
        text = "\n".join(lines)
        return [(text[a:b].strip(), text[b:c].strip()) for a, b, c in lead_spans(text, parse_document(text).nodes)]

    def test_introductions_and_what_follows(self):
        self.assertEqual(self.spans(*_LINES), [(f"{_TITLE}\n{_INTRO}", _K1), (_K1, _PA)])
        self.assertEqual(self.spans(_TITLE, "1. Khoản một giả lập."), [])
        self.assertEqual(self.spans("Điều 5.", "1. Khoản một giả lập."), [])


if __name__ == "__main__":
    unittest.main()
