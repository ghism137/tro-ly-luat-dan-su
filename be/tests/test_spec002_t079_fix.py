"""T079 after the independent check: which text an exception or a suspension is about, and link-recorded relations."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import _EXCEPT
from intake.b4_expiry_dates import excepted_targets
from intake.b4_suspension import suspended_ids, suspends_date_failure
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM

A, B = "08/2097/NĐ-CP", "09/2098/NĐ-CP"
A_ID, B_ID = "08_2097_ND-CP", "09_2098_ND-CP"
ADMIN, ADMIN_ID = "12/2099/QĐ-TTg", "12_2099_QD-TTG"
KEY = f"suspends|{ADMIN_ID}#|{DOC}#"


class ReadingTests(unittest.TestCase):
    def test_the_exception_belongs_to_the_text_it_names(self):
        both = {A_ID, B_ID}
        for sentence, expected in (
                (f"Nghị định số {A} và Nghị định số {B} hết hiệu lực, trừ Điều 5 Nghị định số {A}.", {A_ID}),
                (f"Nghị định số {A} hết hiệu lực, trừ Điều 5; Nghị định số {B} hết hiệu lực.", {A_ID}),
                (f"Nghị định số {A} và Nghị định số {B} hết hiệu lực, trừ hợp đồng đã ký.", both),
                (f"Các văn bản sau hết hiệu lực, trừ hợp đồng đã ký: 1. Nghị định số {A}; 2. Nghị định số {B}.", both),
                (f"Nghị định số {A} hết hiệu lực, trừ trường hợp tại Luật số 30/2095/QH21; số {B}.", {A_ID})):
            with self.subTest(sentence):
                self.assertEqual(excepted_targets(sentence, both, _EXCEPT), expected)

    def test_the_suspended_texts_stand_after_the_verb(self):
        for quote, expected in (
                (f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {A} và Nghị định số {B}.", {A_ID, B_ID}),
                (f"Ngưng hiệu lực Nghị định số {A} theo Nghị định số {B}.", {A_ID}),
                (f"Nghị định số {A} tạm ngưng hiệu lực từ ngày 01/06/2099.", {A_ID}),
                ("Ngưng hiệu lực Điều 5 của Nghị định này.", set())):
            with self.subTest(quote):
                self.assertEqual(suspended_ids(quote), expected)

    def test_until_before_a_day_ends_the_day_before(self):
        quote = "Ngưng hiệu lực từ ngày 01/06/2099 đến trước ngày 01/01/2100."
        for end, passes in (("2099-12-31", True), ("2100-01-01", False)):
            why = suspends_date_failure({"effective_from": "2099-06-01", "effective_to": end}, quote, None, None)
            self.assertEqual(why is None, passes, why)


class LinkRelationTests(b5.DataCase):
    PAGE = "05_2099_ND-CP__thu__nguon.html"
    HTML = "<html><body><p>Tình trạng hiệu lực: Ngưng hiệu lực</p></body></html>"

    def line(self, end: str | None = None) -> dict:
        until = f" đến hết ngày {end[8:]}/{end[5:7]}/{end[:4]}" if end else ""
        quote = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099{until}."
        return {"type": "suspends", "source_doc_id": ADMIN_ID, "source_locator": None, "target_doc_id": DOC,
                "target_locator": None, "effective_from": "2099-06-01", "effective_to": end,
                "provenance": {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-20",
                               "evidence": quote}}

    def again(self, **item) -> list[dict]:
        self.item(content=b"second file", row={"download_status": "da_duyet"}, **item)
        return [ACCEPT_STATUS, {"key": DOC, "action": "accept"}]

    def test_a_new_end_day_is_never_lost_in_silence(self):
        self.item()
        self.approved(decisions=[ACCEPT_STATUS], add_relations=[self.line()])
        decisions = self.again()
        before = self.files()
        self.review(decisions=decisions, add_relations=[self.line("2099-12-31")])
        self.refused("drop dòng cũ")
        self.assertEqual({k: v for k, v in self.files().items() if "review.json" not in str(k)},
                         {k: v for k, v in before.items() if "review.json" not in str(k)})
        self.approved(decisions=[*decisions, {"key": KEY, "action": "drop"}], add_relations=[self.line("2099-12-31")])
        self.assertEqual([r["effective_to"] for r in self.lines("relations.jsonl")], ["2099-12-31"])

    def test_dropping_it_brings_back_the_block_of_the_source_page(self):
        self.item(snapshots={self.PAGE: self.HTML})
        self.approved(decisions=[], add_relations=[self.line()])
        decisions = self.again(snapshots={self.PAGE: self.HTML})[1:]
        self.review(decisions=[*decisions, {"key": KEY, "action": "drop"}])
        self.refused("suspension")

    def test_only_a_link_relation_of_this_text_can_be_dropped(self):
        self.item()
        self.approved(decisions=[ACCEPT_STATUS], add_relations=[self.line()])
        self.item("LD-02", b5.NEW, effect=b5.LATER, day="2099-05-15")
        self.review("LD-02", decisions=[ACCEPT_STATUS, {"key": KEY, "action": "drop"}])
        self.refused("không có trong report.json", "LD-02")


if __name__ == "__main__":
    unittest.main()
