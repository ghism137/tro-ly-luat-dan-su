"""B5: `method=human` for a number or issue date the file left empty (spec 001 FR-014)."""

import json
import unittest

from intake.report_md import render_report
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, NUM, human
from tests.test_intake_cli_review import CliCase

BLANK = {
    "official_number": {"code": "field_blank_in_text", "detail": "official_number: file để trống số hiệu"},
    "issued_date": {"code": "field_blank_in_text", "detail": "issued_date: file để trống ngày hoặc tháng"},
}
VALUES = {"official_number": NUM, "issued_date": "2099-03-02"}


def override(key: str, value: object, provenance: dict) -> dict:
    return {"key": key, "action": "override", "value": value, "provenance": provenance}


class BlankCase(b5.DataCase):
    def blank_item(self, **changes) -> None:
        """The file left both fields empty: B2 reads neither and says so."""
        empty = {name: {"value": None} for name in BLANK}
        self.item(fields=empty, structure={"issues": list(BLANK.values())}, **changes)

    def decisions(self, **changes) -> list:
        return [ACCEPT_STATUS, *(override(name, changes.get(name, value), human()) for name, value in VALUES.items())]


class BlankFieldTests(BlankCase):
    def test_link_check_fills_both(self):
        self.blank_item()
        codes = {(i["key"], i["code"]) for i in self.report()["items"]}
        self.assertLessEqual({(name, "missing_required") for name in BLANK}, codes)
        self.approved(decisions=self.decisions())
        meta = self.meta()
        self.assertEqual({name: meta[name] for name in VALUES}, VALUES)
        for name in VALUES:
            self.assertEqual(meta["provenance"][name], human())

    def test_d_and_dd_are_the_same_number(self):
        self.blank_item()
        self.approved(decisions=self.decisions(official_number=NUM.replace("Đ", "D")))

    def test_number_must_be_the_one_of_the_catalog(self):
        self.blank_item()
        for value in ("06/2099/NĐ-CP", "5/2099/NĐ-CP", 5):
            self.review(decisions=self.decisions(official_number=value))
            self.refused("trùng official_number")

    def test_link_and_day_are_checked(self):
        self.blank_item()
        for proof, why in ((human(source_url="https://vbpl.vn.evil.com/x"), "chính thống"),
                           (human(checked_at="2099-06-02"), "sau ngày duyệt")):
            self.review(decisions=[ACCEPT_STATUS, override("issued_date", "2099-03-02", proof),
                                   override("official_number", NUM, human())])
            self.refused(why)

    def test_a_date_that_does_not_exist(self):
        self.blank_item()
        self.review(decisions=self.decisions(issued_date="2099-02-30"))
        self.refused("issued_date")

    def test_refused_when_the_file_did_not_leave_the_field_empty(self):
        other = BLANK["issued_date"]
        self.item(fields={"official_number": {"value": None}}, structure={"issues": [other]})
        self.review(decisions=[ACCEPT_STATUS, override("official_number", NUM, human())])
        self.refused("file để trống trường này")

    def test_refused_when_a_quote_already_gave_a_value(self):
        self.item(structure={"issues": [BLANK["issued_date"]], "errors": [{"code": "article_gap", "detail": "d1"}]})
        self.review(decisions=[ACCEPT_STATUS, override("issued_date", "2099-03-03", human()),
                               {"key": "article_gap|d1", "action": "accept", "note": "n"}])
        self.refused("không có trong report|đã có giá trị")

    def test_report_names_the_way_to_fill(self):
        self.blank_item()
        text = render_report(self.report())
        self.assertIn("File để trống trường này", text)
        self.assertNotIn("Phải có câu trích", text)
        self.item(fields={name: {"value": None} for name in BLANK})
        text = render_report(self.report())
        self.assertIn("Phải có câu trích", text)
        self.assertNotIn("File để trống trường này", text)


class SampleTests(BlankCase, CliCase):
    def test_sample_shows_what_a_link_check_needs(self):
        self.blank_item()
        _, out, _ = self.cli("review", "LD-01")
        self.assertIn("File để trống issued_date, official_number", out)
        sample = json.loads((self.folder("LD-01") / "review.json").read_text(encoding="utf-8"))
        by_key = {d["key"]: d for d in sample["decisions"]}
        for name in BLANK:
            self.assertEqual(by_key[name]["provenance"]["method"], "human")
            self.assertEqual(by_key[name]["action"], "")
        self.assertEqual(by_key["status"], {"key": "status", "action": ""})


if __name__ == "__main__":
    unittest.main()
