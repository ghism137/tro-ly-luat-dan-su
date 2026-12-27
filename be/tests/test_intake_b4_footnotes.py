"""B4: a footnote is part of the document file, so a quote may come from it (spec 001 FR-015)."""

import unittest

from tests.fixtures_b4 import codes, proposed, quote, report, structure

NUM = "30/2095/QH21"
NOTE = f"Văn bản được sửa đổi theo Luật số {NUM}, có hiệu lực kể từ ngày 01 tháng 8 năm 2099."


def run(name, value, evidence):
    tree = structure(footnotes=[{"marker": "[^1]", "text": NOTE}, {"marker": "[^2]", "text": "Chú thích khác."}])
    fields = {name: {"value": value, "provenance": quote(evidence)}}
    return report(structure=tree, proposed=proposed(fields))


class FootnoteQuoteTests(unittest.TestCase):
    def test_quote_from_a_footnote_passes(self):
        out = run("consolidated_through", ["30_2095_QH21"], NOTE)
        self.assertEqual(out["merged_meta"]["consolidated_through"], ["30_2095_QH21"])
        self.assertEqual(run("valid_from", "2099-08-01", NOTE)["merged_meta"]["valid_from"], "2099-08-01")

    def test_quote_across_a_boundary_is_refused(self):
        # The end of `text.md` with the start of a footnote, and one footnote run into the next.
        for evidence in (f"Nguyễn Văn Mẫu {NOTE}", f"{NOTE} Chú thích khác."):
            out = run("consolidated_through", ["30_2095_QH21"], evidence)
            self.assertIn(("evidence_not_found", "block"), codes(out, "consolidated_through"), evidence)
            self.assertNotIn("consolidated_through", out["merged_meta"])

    def test_value_must_still_be_read_from_the_quote(self):
        out = run("valid_from", "2099-09-01", NOTE)
        self.assertIn(("value_mismatch", "block"), codes(out, "valid_from"))
        self.assertNotIn("valid_from", out["merged_meta"])

    def test_b2_fields_are_read_from_the_text_only(self):
        tree = structure({"official_number": {"value": NUM, "provenance": quote(NOTE, "file_text")}},
                         footnotes=[{"marker": "[^1]", "text": NOTE}])
        out = report(structure=tree)
        self.assertIn(("evidence_not_found", "block"), codes(out, "official_number"))


if __name__ == "__main__":
    unittest.main()
