"""T073: `repeal_without_relation` in B4 and B5, also for a consolidated text (spec 002 FR-016). Data is made up."""

import unittest

from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NOTE, NUM, VBHN

CODE = "repeal_without_relation"
OLD = "01/2090/NĐ-CP"
OLD_DOC = doc_id_from_number(OLD)
SENTENCE = f"Nghị định số {OLD} hết hiệu lực."
ORIGINAL = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."
BODY = "\n".join([ORIGINAL, vbhn_text("", "", "[^1]"), "Điều 3. Hiệu lực", SENTENCE])
EARLIER = "Nghị định này có hiệu lực kể từ ngày 01 tháng 01 năm 2090."


def repeals(source: str = NUM, evidence: str = SENTENCE, file_of: str = NUM, **changes) -> dict:
    """The relation the sentence asks for; `file_of`: the text the quote is taken from."""
    out = b5.relation("repeals", source, evidence, file_of, source_locator="d3" if file_of == VBHN else "d2")
    out.update({"target_doc_id": OLD_DOC, **changes})
    return out


class Case(b5.DataCase):
    def old(self) -> None:
        """The text that ends, approved before."""
        self.item("LD-02", OLD, effect=EARLIER, day="2090-01-01")
        self.approved("LD-02")

    def original(self, lines: tuple = (), **changes) -> None:
        self.item(extra=(SENTENCE,), lines=lines, **changes)

    def vbhn(self, lines: tuple = ()) -> None:
        """A consolidated text of the first decree: one footnote with its relation, and the repeal sentence."""
        footnote = b5.relation("amends", NEW, NOTE, VBHN, "d1k1")
        self.item("LD-03", VBHN, doc_type="vbhn", body=BODY, notes={"1": NOTE}, lines=(footnote, *lines), proposed={
            "consolidates": {"value": DOC, "provenance": b5.quote(ORIGINAL, VBHN)},
            "consolidated_through": {"value": [NEW_DOC], "provenance": b5.quote(ORIGINAL, VBHN)}})

    def stored(self) -> list[tuple]:
        return [(r["type"], r["source_doc_id"], r["target_doc_id"]) for r in self.lines("relations.jsonl")
                if r["type"] == "repeals"]

    def asked(self, catalog_id: str = "LD-01") -> list[str]:
        return [i["key"] for i in self.report(catalog_id)["items"] if i["code"] == CODE]

    def refusals(self, catalog_id: str = "LD-01") -> set:
        report = self.report(catalog_id)
        return {(i["code"], i["severity"]) for i in report["items"] if i["severity"] == "block"}


class DecisionTests(Case):
    def setUp(self):
        super().setUp()
        self.old()
        self.original()
        [self.key] = self.asked()

    def decide(self, action: str | None, added: tuple = (), **changes) -> None:
        decision = [] if action is None else [{"key": self.key, "action": action, **changes}]
        self.review(decisions=[ACCEPT_STATUS, *decision], add_relations=list(added))

    def test_the_report_blocks_and_a_rerun_keeps_every_byte(self):
        self.assertEqual(self.key, f"d2|{OLD_DOC}")
        self.assertFalse(self.report()["passed"])
        before = (self.folder("LD-01") / "report.json").read_bytes()
        self.b4()
        self.assertEqual((self.folder("LD-01") / "report.json").read_bytes(), before)

    def test_only_a_relation_or_a_noted_drop_settles_it(self):
        proof = b5.human()
        for action, changes in ((None, {}), ("accept", {}), ("accept", {"note": "đã đọc"}), ("drop", {}),
                                ("drop", {"note": "  "}),
                                ("override", {"value": "x", "provenance": proof, "note": "đã đọc"})):
            with self.subTest(action=action, changes=changes):
                self.decide(action, **changes)
                self.refused(CODE)

    def test_accept_is_refused_even_with_the_relation_added(self):
        self.decide("accept", (repeals(),), note="đã đọc")
        self.refused(CODE)

    def test_a_noted_drop(self):
        self.decide("drop", note="câu chỉ nhắc lại việc đã xảy ra")
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.lines("relations.jsonl"), [])
        self.assertEqual(self.catalog("LD-02")["status"], "con_hieu_luc")

    def test_an_added_relation_needs_no_decision(self):
        self.decide(None, (repeals(),))
        self.assertTrue(self.approve().changed)
        self.assertEqual([r["target_doc_id"] for r in self.lines("relations.jsonl")], [OLD_DOC])
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_toan_bo")

    def test_an_added_relation_at_one_place_does_not_cover_the_whole_text(self):
        self.decide(None, (repeals(target_locator="d1"),))
        self.refused(CODE)


class LineTests(Case):
    def test_a_line_of_b3_that_passes_leaves_no_entry(self):
        self.old()
        self.original((repeals(),))
        self.assertEqual(self.asked(), [])

    def test_a_line_that_fails_its_checks_does_not_count(self):
        self.old()
        self.original((repeals(effective_from="2099-07-07"),))
        self.assertEqual(len(self.asked()), 1)
        self.assertIn(("value_mismatch", "block"), self.refusals())

    def test_an_own_stored_row_no_longer_proposed_does_not_count(self):
        self.old()
        self.original((repeals(),))
        self.approved()
        self.original()
        self.assertEqual(len(self.asked()), 1)


class ConsolidatedTests(Case):
    def test_the_original_is_the_source_from_b4_to_the_store(self):
        self.old()
        self.vbhn()
        self.assertEqual(self.asked("LD-03"), [f"d3|{OLD_DOC}"])
        self.vbhn((repeals(file_of=VBHN),))
        report = self.report("LD-03")
        self.assertEqual(self.asked("LD-03"), [])
        self.assertIn((DOC, "2099-05-01"), [(r["source_doc_id"], r["effective_from"]) for r in report["relations"]
                                            if r["type"] == "repeals"])
        self.approved("LD-03")
        self.assertEqual(self.stored(), [("repeals", DOC, OLD_DOC)])
        self.assertEqual(self.catalog("LD-02")["status"], "het_hieu_luc_toan_bo")
        self.assertEqual(self.meta(OLD_DOC)["valid_to"], "2099-04-30")
        before = self.files()
        self.assertFalse(self.approve("LD-03").changed)
        self.assertEqual(self.files(), before)

    def test_the_text_itself_as_the_source_does_not_count(self):
        self.vbhn((repeals(VBHN, file_of=VBHN),))
        self.assertEqual(self.asked("LD-03"), [f"d3|{OLD_DOC}"])

    def test_only_a_repeal_quoted_from_the_body_takes_the_original_as_source(self):
        for row in (repeals(file_of=VBHN, type="amends", target_locator="d1"),
                    repeals(evidence="Nội dung không có.", file_of=VBHN)):
            with self.subTest(row["type"]):
                self.vbhn((row,))
                self.assertEqual([r["source_doc_id"] for r in self.report("LD-03")["relations"]], [NEW_DOC])
                self.assertEqual(len(self.asked("LD-03")), 1)

    def test_add_relations_with_the_original_as_source(self):
        self.old()
        self.vbhn()
        self.approved("LD-03", add_relations=[repeals(file_of=VBHN)])
        self.assertEqual(self.stored(), [("repeals", DOC, OLD_DOC)])

    def test_the_original_stating_it_too_keeps_one_row(self):
        self.old()
        self.vbhn((repeals(file_of=VBHN),))
        self.approved("LD-03")
        self.item(extra=("Điều 3. Hiệu lực", SENTENCE), lines=(repeals(source_locator="d3"),))
        self.assertEqual(self.asked(), [])
        self.approved()
        self.assertEqual(self.stored(), [("repeals", DOC, OLD_DOC)])

    def test_a_row_of_the_original_already_stored_answers_the_consolidated_text(self):
        self.old()
        self.original((repeals(),))
        self.approved()
        self.vbhn()
        self.assertEqual(self.asked("LD-03"), [])

    def test_the_two_may_not_disagree_on_the_day(self):
        self.old()
        self.vbhn((repeals(file_of=VBHN),))
        self.approved("LD-03")
        later = f"Nghị định số {OLD} hết hiệu lực kể từ ngày 01 tháng 7 năm 2099."
        row = repeals(evidence=later, effective_from="2099-07-01", source_locator="d1")
        self.item(extra=(later,), lines=(row,))
        self.review()
        self.refused("ngày khác")


if __name__ == "__main__":
    unittest.main()
