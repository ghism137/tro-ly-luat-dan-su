"""The footnote example of the intake-b3 skill is one that B4 accepts (spec 002 T041).

The two `json` examples are checked in `test_intake_schemas`.
"""

import json
import re
import unittest

from data_paths import REPO_ROOT
from intake.b4_dates import date_failure
from intake.b4_phrases import amendments, phrase_only
from intake.schemas import validate

_SKILL = REPO_ROOT / ".Agent" / "skills" / "intake-b3" / "SKILL.md"
_NUMBERS = {"30_2095_QH21": "30/2095/QH21", "31_2096_QH21": "31/2096/QH21"}


class FootnoteExampleTests(unittest.TestCase):
    def setUp(self):
        text = _SKILL.read_text(encoding="utf-8")
        [self.note] = re.findall(r"^> (Khoản này .*)$", text, re.M)
        [block] = re.findall(r"^```jsonl\n(.*?)^```", text, re.M | re.S)
        self.rows = [json.loads(line) for line in block.splitlines()]

    def test_one_line_per_change_of_the_note(self):
        self.assertEqual([_NUMBERS[row["source_doc_id"]] for row in self.rows], amendments(self.note))

    def test_lines_pass_the_checks(self):
        for row in self.rows:
            quote, number = row["provenance"]["evidence"], _NUMBERS[row["source_doc_id"]]
            self.assertEqual(validate("proposed-relation.schema.json", row), [])
            self.assertIn(quote, self.note)
            self.assertIn(number, quote)
            self.assertIsNone(date_failure(row["effective_from"], quote, number, None))
            self.assertEqual(row.get("partial", False), phrase_only(quote))


if __name__ == "__main__":
    unittest.main()
