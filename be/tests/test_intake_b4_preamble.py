"""B4: the date of a footnote change from the opening of the consolidated text (spec 002 FR-016 (b))."""

import unittest

from intake.b4_dates import preamble_date
from tests.fixtures_b4_relations import (LAW_A, NUM_A, ORIGIN_NUMBER, line, run, vbhn_inputs, vbhn_text)

NOTE = f"Khoản này được sửa đổi, bổ sung theo quy định tại Luật số {NUM_A}."
ORIGINAL = f"Luật số {ORIGIN_NUMBER} ngày 25 tháng 6 năm 2090 của Quốc hội được sửa đổi, bổ sung bởi:"
AMENDER = (f"Luật số {NUM_A} ngày 25 tháng 6 năm 2095 của Quốc hội quy định mẫu, có hiệu lực kể từ ngày 01 "
           "tháng 7 năm 2095.")
DAY = "2095-07-01"


def check(*opening, note=NOTE, evidence=None, effective=DAY, manifest=()):
    text = "\n".join([*opening, vbhn_text("", "", "[^1]")])
    ready = vbhn_inputs(text, {"1": note})
    return run(ready, line(evidence=evidence or note, effective=effective), manifest=manifest)


def passed(*opening, **kwargs) -> bool:
    return bool(check(*opening, **kwargs)[1])


class PreambleTests(unittest.TestCase):
    def test_date_of_the_paragraph_that_names_the_source(self):
        self.assertTrue(passed(ORIGINAL, AMENDER))
        self.assertTrue(passed(f"{ORIGINAL} {AMENDER}"))

    def test_effective_from_must_be_that_day(self):
        self.assertFalse(passed(ORIGINAL, AMENDER, effective="2095-06-25"))

    def test_original_date_is_not_taken(self):
        before = f"Luật số {ORIGIN_NUMBER}, có hiệu lực kể từ ngày 01 tháng 01 năm 2091, được sửa đổi bởi:"
        self.assertTrue(passed(before, AMENDER))
        # Both dates in one paragraph: several dates of effect, so none is used.
        self.assertFalse(passed(f"{before} {AMENDER}"))
        self.assertFalse(passed(f"{before} {AMENDER}", effective="2091-01-01"))
        undated = f"Luật số {NUM_A}."
        self.assertFalse(passed(f"{before} {undated}", effective="2091-01-01"))

    def test_paragraphs_must_agree(self):
        other = AMENDER.replace("tháng 7 năm 2095", "tháng 8 năm 2095")
        self.assertTrue(passed(ORIGINAL, AMENDER, AMENDER))
        self.assertFalse(passed(ORIGINAL, AMENDER, other))

    def test_no_usable_paragraph(self):
        self.assertFalse(passed(ORIGINAL))
        self.assertFalse(passed(ORIGINAL, f"Luật số {NUM_A} ngày 25 tháng 6 năm 2095."))
        cites = (f"Luật số 99/2096/QH21 sửa đổi Luật số {NUM_A}, có hiệu lực kể từ ngày 01 tháng 7 năm 2095.")
        self.assertFalse(passed(ORIGINAL, cites))

    def test_source_already_in_the_store(self):
        self.assertFalse(passed(ORIGINAL, AMENDER, manifest=[{"doc_id": LAW_A}]))
        approved = [{"doc_id": LAW_A, "valid_from": "2095-09-01"}]
        self.assertFalse(passed(ORIGINAL, AMENDER, manifest=approved))
        self.assertTrue(passed(ORIGINAL, AMENDER, manifest=approved, effective="2095-09-01"))

    def test_quote_must_be_a_footnote(self):
        body = f"Luật số {NUM_A} sửa đổi."
        self.assertFalse(passed(ORIGINAL, AMENDER, body, evidence=body))

    def test_note_with_its_own_date_is_not_overridden(self):
        dated = NOTE[:-1] + ", có hiệu lực kể từ ngày 01 tháng 01 năm 2096."
        self.assertFalse(passed(ORIGINAL, AMENDER, note=dated))

    def test_only_for_a_consolidated_text(self):
        text = "\n".join([ORIGINAL, AMENDER, vbhn_text()])
        ready = vbhn_inputs(text, {"1": NOTE})
        ready = vbhn_inputs(text, {"1": NOTE}, intake={**ready.intake, "doc_type": "luat"})
        self.assertEqual(run(ready, line(evidence=NOTE, effective=DAY))[1], [])

    def test_periods_and_dates_that_do_not_exist(self):
        period = f"Luật số {NUM_A} có hiệu lực từ ngày 01/7/2095 đến ngày 01/7/2096."
        self.assertIsNone(preamble_date(period, NUM_A))
        self.assertIsNone(preamble_date(f"Luật số {NUM_A} có hiệu lực từ ngày 30/02/2095.", NUM_A))


if __name__ == "__main__":
    unittest.main()
