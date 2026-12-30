"""Official numbers that PDF text breaks after a hyphen (spec 002 research R7). Numbers and texts are made up."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_dates import preamble_date
from intake.b4_phrases import amendments
from intake.b4_values import unlisted_numbers
from intake.evidence import contains_number, contains_quote, join_numbers, read_effective_date
from tests import fixtures_repeal as fr
from tests import test_ingestion_v2_amending as fa

CIRCULAR, CIRCULAR_ID = "26/2098/TT-BXXYY", "26_2098_TT-BXXYY"
BROKEN = "26/2098/TT- BXXYY"


class ReadingTests(unittest.TestCase):
    def test_only_a_break_after_a_hyphen_before_a_whole_code_is_joined(self):
        for text, joined in ((BROKEN, CIRCULAR), ("26/2098/TT-\nBXXYY", CIRCULAR), ("26/2098/TT-\xa0BXXYY", CIRCULAR),
                             ("05/2098/TTLT- BAA- BBB", "05/2098/TTLT-BAA-BBB"), ("09/2098/NĐ- CP,", "09/2098/NĐ-CP,"),
                             ("09/2098/ND- CP", "09/2098/ND-CP")):
            with self.subTest(text=text):
                self.assertEqual(join_numbers(text), joined)
        for text in ("09/2098/NĐ-CP - ABC", "09/2098/NĐ-CP ABC", "09/2098/NĐ- Chính phủ", "09/2098/NĐ- A",
                     "09/2098/NĐ -CP", "mục TT- ABC", "từ 1/2- ABC"):
            with self.subTest(text=text):
                self.assertEqual(join_numbers(text), text)

    def test_values_are_compared_without_the_break(self):
        quote = f"Thông tư số {BROKEN} có hiệu lực từ ngày 01 tháng 7 năm 2099."
        self.assertTrue(contains_number(quote, CIRCULAR))
        self.assertFalse(contains_number(quote, "26/2098/TT-BXX"))
        self.assertFalse(contains_number("26/2098/TT-BXXYY- BZZ", CIRCULAR))
        self.assertEqual(read_effective_date(quote, CIRCULAR).isoformat(), "2099-07-01")
        self.assertEqual(preamble_date(quote, CIRCULAR), "2099-07-01")
        self.assertEqual(amendments(f"Điều này được sửa đổi theo Thông tư số {BROKEN}."), [CIRCULAR])

    def test_the_quote_itself_stays_verbatim(self):
        self.assertTrue(contains_quote(f"Theo Thông tư số {BROKEN}.", BROKEN))
        self.assertFalse(contains_quote(f"Theo Thông tư số {BROKEN}.", CIRCULAR))

    def test_a_listed_document_is_not_reported_as_left_out(self):
        proof = {"consolidated_through": {"evidence": f"Thông tư số {BROKEN}"}}
        self.assertEqual(unlisted_numbers({"consolidated_through": [CIRCULAR_ID]}, proof), [])
        [entry] = unlisted_numbers({"consolidated_through": ["01_2098_TT-BAA"]}, proof)
        self.assertIn(CIRCULAR, entry["detail"])


class RepealTests(unittest.TestCase):
    SENTENCE = f"Thông tư số {BROKEN} hết hiệu lực kể từ ngày Thông tư này có hiệu lực."

    def test_the_whole_number_is_asked_for(self):
        self.assertEqual(fr.targets(self.SENTENCE), [CIRCULAR_ID])
        self.assertEqual(fr.targets(self.SENTENCE.replace("TT- ", "TT-\n")), [CIRCULAR_ID])

    def test_the_relation_settles_it(self):
        self.assertEqual(fr.left(self.SENTENCE, fr.stored(CIRCULAR_ID)), [])


class AmendingClauseTests(fa.Case):
    def test_the_clause_reaches_its_target(self):
        lines = (fa._LEAD, "1. Sửa đổi Điều 5 của Nghị định số 01/2098/NĐ- CP.", *fa._TAIL)
        result = self.run_on(*lines, relations=[fa.linked(), fa.ended()])
        self.assertEqual(self.expired(result), [(fa._DOC, "d1k1", "2099-06-30")])


if __name__ == "__main__":
    unittest.main()
