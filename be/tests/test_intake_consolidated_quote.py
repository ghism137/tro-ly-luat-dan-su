"""T072: the quote of `consolidated_through` may be long (spec 001 FR-014, spec 002 FR-016). All data is made up."""

import json
import unittest

from ingestion.v2_manifest import load_manifest
from intake.b4_values import unlisted_numbers
from intake.report_md import render_report
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NOTE, NUM, VBHN

KEY = "consolidated_through"
HEAD = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}"
ITEM = "LD-03"


def sentence(length: int, head: str = HEAD) -> str:
    """`head` and made-up filler, exactly `length` characters."""
    filler = ("nội dung thử " * 200)[: length - len(head) - 3]
    return f"{head}: {filler.rstrip().ljust(len(filler), 'a')}."


class Case(b5.DataCase):
    def vbhn(self, quote: str, *, listed=(NEW_DOC,), title: str | None = None) -> None:
        """A consolidated text whose first sentence is `quote`, proposed as the proof of `consolidated_through`."""
        short = f"Văn bản này hợp nhất Nghị định số {NUM}"
        values = {"consolidates": {"value": DOC, "provenance": b5.quote(short, VBHN)},
                  KEY: {"value": list(listed), "provenance": b5.quote(quote, VBHN)}}
        if title:
            values["official_title"] = {"value": b5.f.TITLE, "provenance": b5.quote(title, VBHN)}
        row = b5.relation("amends", NEW, NOTE, VBHN, "d1k1")
        self.item(ITEM, VBHN, doc_type="vbhn", body=quote + "\n" + vbhn_text("", "", "[^1]"), notes={"1": NOTE},
                  lines=(row,), proposed=values)

    def entries(self, key: str) -> list[tuple]:
        return [(i["code"], i["severity"]) for i in self.report(ITEM)["items"] if i["key"] == key]

    def stored(self) -> list[str]:
        """The quote as the manifest and the `.meta.json` hold it; the manifest must load for ingestion."""
        doc_id = "10_2099_VBHN-BXX"
        [meta_file] = self.root.glob(f"van_ban/*/vbhn/{b5.file_name(VBHN)}.meta.json")
        loaded = load_manifest(self.root / "van_ban")
        self.assertEqual(loaded.blocked, [])
        self.assertIn(doc_id, [m["doc_id"] for m in loaded.documents])
        records = (self.meta(doc_id), json.loads(meta_file.read_text(encoding="utf-8")))
        return [record["provenance"][KEY]["evidence"] for record in records]


class LengthTests(Case):
    def test_a_long_quote_reaches_the_store(self):
        for length in (501, 2000):
            with self.subTest(length):
                quote = sentence(length)
                self.assertEqual(len(quote), length)
                self.vbhn(quote)
                self.assertEqual(self.entries(KEY), [("agent_value", "warn")])
                self.assertIn(quote, render_report(self.report(ITEM)))  # the reviewer reads it whole
                self.approved(ITEM)
                self.assertEqual(self.stored(), [quote, quote])

    def test_2001_characters_are_refused(self):
        self.vbhn(sentence(2001))
        self.assertIn(("schema", "block"), [(i["code"], i["severity"]) for i in self.report(ITEM)["items"]])
        self.assertNotIn(KEY, self.report(ITEM)["merged_meta"])
        self.review(ITEM)
        self.refused("chưa có quyết định", ITEM)

    def test_any_other_quote_stays_at_500(self):
        quote = sentence(600)
        self.vbhn(quote, title=quote)
        self.assertNotIn("official_title", self.report(ITEM)["merged_meta"])
        self.assertIn("fields.official_title.provenance.evidence",
                      [i["key"] for i in self.report(ITEM)["items"] if i["code"] == "schema"])


class ReviewTests(Case):
    def decide(self, key: str, value: object, quote: str) -> None:
        decision = {"key": key, "action": "override", "value": value, "provenance": b5.quote(quote, VBHN)}
        self.review(ITEM, [ACCEPT_STATUS, decision])

    def test_an_override_takes_a_long_quote(self):
        quote = sentence(2000)
        self.vbhn(quote)
        self.decide(KEY, [NEW_DOC], quote)
        self.approve(ITEM)
        self.assertEqual(self.stored(), [quote, quote])

    def test_an_override_beyond_the_limit_is_refused(self):
        self.vbhn(sentence(2000))
        self.decide(KEY, [NEW_DOC], sentence(2001))
        self.refused("review.json không đạt schema", ITEM)
        self.decide("official_title", b5.f.TITLE, sentence(501))
        self.refused("review.json không đạt schema", ITEM)


class UnlistedNumberTests(Case):
    def test_a_number_the_value_leaves_out_warns(self):
        more = f"{HEAD} và Nghị quyết số 11/2099/NQ-UBTVQH15"
        self.vbhn(sentence(600, more))
        [entry] = [i for i in self.report(ITEM)["items"] if i["key"] == f"{KEY}|quote"]
        self.assertEqual((entry["code"], entry["severity"]), ("checklist", "warn"))
        self.assertIn("11/2099/NQ-UBTVQH15", entry["detail"])
        self.assertNotIn(NUM, entry["detail"])
        self.assertNotIn(NEW, entry["detail"])

    def test_the_warning_does_not_stop_a_correction_of_the_field(self):
        quote = f"{HEAD} và Nghị định số 11/2099/NĐ-CP."
        self.vbhn(quote)
        self.decide_list(quote, [NEW_DOC, "11_2099_ND-CP"])
        self.assertEqual(self.meta("10_2099_VBHN-BXX")[KEY], [NEW_DOC, "11_2099_ND-CP"])

    def decide_list(self, quote: str, value: list) -> None:
        decision = {"key": KEY, "action": "override", "value": value, "provenance": b5.quote(quote, VBHN)}
        self.approved(ITEM, [ACCEPT_STATUS, decision])

    def test_the_text_itself_and_its_original_are_not_expected(self):
        meta = {"doc_id": "10_2099_VBHN-BXX", "official_number": VBHN, "consolidates": DOC, KEY: [NEW_DOC]}
        proof = {KEY: {"evidence": f"Văn bản {VBHN} hợp nhất {NUM} và {NEW} ngày 01/01/2099."}}
        self.assertEqual(unlisted_numbers(meta, proof), [])
        [entry] = unlisted_numbers(meta | {"consolidates": None}, proof)
        self.assertIn(NUM, entry["detail"])


if __name__ == "__main__":
    unittest.main()
