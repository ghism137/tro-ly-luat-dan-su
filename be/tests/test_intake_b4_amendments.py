"""B4: `amendment_without_relation` for the footnotes of a consolidated text (spec 002 FR-016)."""

import unittest

from intake.b4_phrases import amendments
from tests.fixtures_b4 import relation
from tests.fixtures_b4_relations import (LAW_A, LAW_B, NOTE_A, NUM_A, NUM_B, ORIGIN, line, run, vbhn_inputs,
                                         vbhn_text)

CODE = "amendment_without_relation"
TWO = (f"Khoản này được sửa đổi, bổ sung theo quy định tại khoản 1 Điều 2 của Luật số {NUM_A}, có hiệu lực kể từ "
       f"ngày 01 tháng 01 năm 2096; được sửa đổi, bổ sung theo quy định tại điểm b khoản 3 Điều 4 của Luật số "
       f"{NUM_B}, có hiệu lực kể từ ngày 01 tháng 01 năm 2097.")


def missing(ready, *lines, **more):
    return [i for i in run(ready, *lines, **more)[0] if i["code"] == CODE]


class NoteTests(unittest.TestCase):
    def test_notes_that_change_nothing(self):
        for note in (
                f"Luật Mẫu số {NUM_A} có căn cứ ban hành như sau: “Căn cứ Bộ luật đã được sửa đổi;”",
                f"Điều 50 của Luật Mẫu số {NUM_A}, có hiệu lực kể từ ngày 01/01/2096 quy định như sau: "
                "“Điều 50. Khoản này được sửa đổi”",
                f"Nghị định số 8/2095/NĐ-CP quy định chi tiết Luật đã được sửa đổi, có căn cứ ban hành như sau: …"):
            self.assertEqual(amendments(note), [], note)
        kept = f"Khoản này được sửa đổi theo Luật số {NUM_A}. Điều 3 của Luật đó quy định như sau: “Điều 3.”"
        self.assertEqual(amendments(kept), [NUM_A])

    def test_changes_a_note_records(self):
        self.assertEqual(amendments(NOTE_A), [NUM_A])
        self.assertEqual(amendments(TWO), [NUM_A, NUM_B])
        self.assertEqual(amendments(f"Điều này được bãi bỏ theo Luật số {NUM_A}."), [NUM_A])
        self.assertEqual(amendments(f"Khoản này được sửa đổi và được bổ sung theo Luật số {NUM_A}."), [NUM_A])
        self.assertEqual(amendments("Khoản này được bãi bỏ."), [None])


class RelationNeededTests(unittest.TestCase):
    def test_footnote_with_date_needs_its_relation(self):
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A})
        [entry] = missing(ready)
        self.assertEqual((entry["severity"], entry["key"]), ("block", f"amends|{LAW_A}#|{ORIGIN}#d1k1"))
        for locator in ("d1k1", "d1"):
            self.assertEqual(missing(ready, line(locator=locator)), [], locator)
        for locator in ("d1k2", "d2", None):  # FR-017: `amends` without a position is not the whole text
            self.assertEqual(len(missing(ready, line(locator=locator))), 1, locator)

    def test_approved_relation_of_the_store_counts(self):
        def stored(locator="d1k1", source=LAW_A, target=ORIGIN):
            rows = (relation("amends", "2096-01-01", locator, source_doc_id=source, target_doc_id=target),)
            return vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A}, approved_relations=rows)

        for locator in ("d1k1", "d1"):
            self.assertEqual(missing(stored(locator)), [], locator)
        for ready in (stored("d1k2"), stored(source=LAW_B), stored(target=LAW_B)):
            self.assertEqual(len(missing(ready)), 1)

    def test_footnote_without_date(self):
        note = f"Khoản này được sửa đổi theo quy định tại Luật số {NUM_A}."
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": note})
        manifest = [{"doc_id": LAW_A, "valid_from": "2096-01-01"}]
        self.assertEqual(missing(ready, line(evidence=note), manifest=manifest), [])
        self.assertEqual(len(missing(ready, line(evidence=note))), 1)  # nothing proves the date

    def test_quote_of_a_footnote_is_found_in_the_footnote(self):
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A})
        items, relations = run(ready, line())
        self.assertEqual([r["source_doc_id"] for r in relations], [LAW_A], items)

    def test_two_changes_in_one_note(self):
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": TWO})
        [entry] = missing(ready, line(evidence=TWO))
        self.assertIn(LAW_B, entry["key"])
        second = line(source=LAW_B, evidence=TWO, effective="2097-01-01")
        self.assertEqual(missing(ready, line(evidence=TWO), second), [])

    def test_positions_of_marks(self):
        note = NOTE_A.replace("Khoản", "Nội dung")
        for marks, good in ((("", "[^1]"), "d1"), (("", "", "", "", "[^1]"), "d2")):
            ready = vbhn_inputs(vbhn_text(*marks), {"1": note})
            self.assertEqual(len(missing(ready)), 1, marks)
            self.assertEqual(missing(ready, line(locator=good, evidence=note)), [], marks)

    def test_several_marks_in_one_unit(self):
        other = NOTE_A.replace(NUM_A, NUM_B)
        ready = vbhn_inputs(vbhn_text("", "", "[^1][^2]"), {"1": NOTE_A, "2": other})
        [entry] = missing(ready, line())
        self.assertIn("[^2]", entry["detail"])

    def test_what_cannot_be_checked_blocks(self):
        self.assertEqual(len(missing(vbhn_inputs(vbhn_text(), {}))), 1)
        issue = [{"code": "typed_footnotes_unmatched", "detail": ""}]
        self.assertEqual(len(missing(vbhn_inputs(vbhn_text(), {"1": "Ghi chú."}, issue))), 1)
        self.assertEqual(len(missing(vbhn_inputs(vbhn_text(), {"1": NOTE_A}))), 1)  # no mark in the text
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A})
        self.assertTrue(missing(ready, meta={"consolidates": None}))

    def test_only_consolidated_texts_are_asked(self):
        ready = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A})
        plain = vbhn_inputs(vbhn_text("", "", "[^1]"), {"1": NOTE_A}, intake={**ready.intake, "doc_type": "luat"})
        self.assertEqual(missing(plain), [])


if __name__ == "__main__":
    unittest.main()
