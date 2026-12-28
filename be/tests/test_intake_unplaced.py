"""T070: `amends`, `supplements` that name no position (spec 002 FR-016, research R12, R19). All data is made up."""

import unittest
from datetime import date

from ingestion.v2_gaps import find_gaps
from ingestion.v2_report import build_report
from ingestion.v2_split import Options
from intake.locators import position_unknown
from intake.status_rules import conclude_status
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b4_relations import DOC_TEXT, ORIGIN, ORIGIN_NUMBER, OWN, OWN_FROM, line, normative, run
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM
from tests.test_ingestion_v2_validity import _DOC, _EFF, _LAW, _PL, _R1, _R2, _VBHN, Case, docx, relation

CODE = "amendment_without_position"
PARTLY = "het_hieu_luc_mot_phan"
AMENDS_SOME = f"Sửa đổi, bổ sung một số điều của Nghị định số {NUM}."
KEY = f"amends|{NEW_DOC}#d1|{DOC}#"


def checked(**changes) -> list[dict]:
    quote = f"Nghị định này sửa đổi, bổ sung Luật số {ORIGIN_NUMBER}."
    values = {"type_": "amends", "locator": None, **changes}
    row = line(source=OWN, target=ORIGIN, effective="2099-05-01", evidence=quote, **values)
    return run(normative(text=DOC_TEXT + "\n" + quote), row, meta=OWN_FROM)[0]


def about(items: list[dict]) -> list[tuple]:
    return [(i["code"], i["severity"]) for i in items if i["code"] in (CODE, "checklist")]


class B4Tests(unittest.TestCase):
    def test_amends_and_supplements_without_a_position_block(self):
        for kind in ("amends", "supplements"):
            with self.subTest(kind):
                items = checked(type_=kind)
                self.assertEqual(about(items), [(CODE, "block")])
                [entry] = [i for i in items if i["code"] == CODE]
                self.assertEqual((entry["kind"], entry["key"]), ("relation", f"{kind}|{OWN}#d2|{ORIGIN}#"))

    def test_words_replaced_all_through_only_warn(self):
        self.assertEqual(about(checked(partial=True)), [("checklist", "warn")])

    def test_a_named_position_or_a_whole_repeal_is_not_queued(self):
        for changes in ({"locator": "d3"}, {"type_": "repeals"}, {"type_": "replaces"}):
            with self.subTest(changes):
                self.assertEqual(about(checked(**changes)), [])

    def test_an_appendix_filed_on_its_own_is_a_position(self):
        base = {"type": "amends", "target_locator": None, "target_doc_id": "01_2099_ND-CP"}
        self.assertTrue(position_unknown(base))
        self.assertFalse(position_unknown({**base, "target_doc_id": "01_2099_ND-CP__pl01"}))


class ApproveTests(b5.DataCase):
    """A first decree already stored; a second one changes it without saying where."""

    def setUp(self):
        super().setUp()
        self.item()
        self.approved()
        self.amending()

    def amending(self, **changes):
        row = b5.relation("amends", NEW, AMENDS_SOME, NEW, None, **changes)
        self.item("LD-02", NEW, extra=(AMENDS_SOME,), lines=(row,))

    def decide(self, action: str, **changes) -> list[dict]:
        return [ACCEPT_STATUS, {"key": KEY, "action": action, **changes}]

    def stored(self) -> list[tuple]:
        return [(r["type"], r["target_locator"]) for r in self.lines("relations.jsonl")]

    def test_report_blocks_and_no_decision_is_refused(self):
        self.assertIn((CODE, KEY), [(i["code"], i["key"]) for i in self.report("LD-02")["items"]])
        self.assertFalse(self.report("LD-02")["passed"])
        self.review("LD-02")
        self.refused("chưa có quyết định", catalog_id="LD-02")

    def test_accept_stores_it_and_makes_the_target_partly_expired(self):
        self.approved("LD-02", self.decide("accept"))
        self.assertEqual(self.stored(), [("amends", None)])
        self.assertEqual((self.meta()["status"], self.catalog()["status"]), (PARTLY, PARTLY))
        self.assertIsNone(self.meta()["valid_to"])
        self.assertEqual(self.meta(NEW_DOC)["amends"], [DOC])
        self.assertFalse(self.approve("LD-02").changed)  # the same approval again writes nothing

    def test_drop_leaves_the_target_alone(self):
        self.approved("LD-02", self.decide("drop"))
        self.assertEqual(self.stored(), [])
        self.assertEqual(self.meta()["status"], "con_hieu_luc")

    def test_override_fills_in_the_position(self):
        proof = b5.quote(AMENDS_SOME, NEW)
        self.approved("LD-02", self.decide("override", value={"target_locator": "d1"}, provenance=proof))
        self.assertEqual(self.stored(), [("amends", "d1")])

    def test_override_that_still_names_no_position_is_refused(self):
        proof = b5.quote(AMENDS_SOME, NEW)
        self.review("LD-02", self.decide("override", value={"target_locator": None}, provenance=proof))
        self.refused(CODE, catalog_id="LD-02")

    def test_add_relations_without_a_position_is_refused(self):
        for extra in ({"type": "supplements"}, {"source_locator": "d2"}):
            with self.subTest(extra):
                added = b5.relation("amends", NEW, AMENDS_SOME, NEW, None) | extra
                self.review("LD-02", self.decide("accept"), add_relations=[added])
                self.refused(CODE, catalog_id="LD-02")

    def test_add_relations_on_a_report_without_the_entry_is_refused(self):
        self.item("LD-02", NEW, extra=(AMENDS_SOME,))
        added = b5.relation("amends", NEW, AMENDS_SOME, NEW, None)
        self.review("LD-02", [ACCEPT_STATUS], add_relations=[added])
        self.refused(CODE, catalog_id="LD-02")

    def test_a_footnote_with_a_position_is_not_covered_by_it(self):
        self.consolidated(lines=(b5.relation("amends", NEW, b5.NOTE, b5.VBHN, None),))
        codes = {i["code"] for i in self.report("LD-03")["items"]}
        self.assertLessEqual({CODE, "amendment_without_relation"}, codes)


class ChunkTests(Case):
    def unplaced(self, kind="amends", relation_id=_R1, **changes):
        return relation(None, relation_id, type=kind, **changes)

    def assert_untouched(self, *records, kind="amends"):
        before = self.build(*records)
        result = self.build(*records, relations=[self.unplaced(kind)])
        self.assertEqual((result.chunks, result.blocked), (before.chunks, []))
        self.assertFalse(any("amended_by_ref" in c for c in result.chunks))
        return result

    def test_base_text(self):
        for kind in ("amends", "supplements"):
            with self.subTest(kind):
                self.assertEqual(self.codes(self.assert_untouched(self.base(), self.add(_LAW), kind=kind)), [])

    def test_consolidated_text_that_folded_the_source_in(self):
        for kind in ("amends", "supplements"):
            with self.subTest(kind):
                result = self.assert_untouched(self.base(), self.vbhn(), kind=kind)
                self.assertEqual([w["code"] for w in result.warnings if w.get("doc_id") == _VBHN
                                  and w["code"] != "chunk_below_min"], ["consolidated_dates_not_applied"])

    def test_introduction_and_appendix_of_the_parent(self):
        self.assert_untouched(self.base(), self.appendix(lines=_PL))

    def test_appendix_filed_on_its_own_is_still_dated(self):
        row = relation(None, type="repeals") | {"type": "amends", "target_doc_id": f"{_DOC}__pl01"}
        result = self.build(self.base(), self.appendix(lines=_PL), relations=[row])
        ends = {c["chunk_id"].split("#")[1]: c["valid_to"] for c in result.chunks}
        self.assertEqual((ends["pl01"], ends["d1"]), ("2099-05-31", None))

    def test_report_names_them_in_a_stable_order(self):
        rows = [self.unplaced("supplements", _R2), self.unplaced("amends", _R1),
                relation(relation_id="3" * 16), relation(None, "4" * 16, partial=True)]
        result = self.build(self.base(), relations=rows)
        found = find_gaps(result, [], date(2099, 4, 1))["amendment_position_unknown"]
        self.assertEqual(found, [{"doc_id": _DOC, "relation_id": i, "effective_from": _EFF} for i in (_R1, _R2)])
        report = build_report(result, catalog=[], as_of=date(2099, 4, 1), chunks_sha256="0" * 64,
                              options=Options.from_env())
        self.assertEqual((report["amendment_position_unknown"], report["warning_counts"]
                          ["amendment_position_unknown"]), (found, 2))

    def test_printed_as_a_warning(self):
        self.manifest(self.add(_DOC, docx("Điều 1. Phạm vi mẫu", "Nội dung giả lập.")),
                      relations=[fm.relation(target_locator=None)])
        code, printed = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("CẢNH BÁO amendment_position_unknown: 1", printed)


class StatusTests(unittest.TestCase):
    def status(self, kind="amends", when="2099-02-01", consolidated_through=(), **changes):
        proof = {"method": "agent", "evidence": "câu giả lập", "evidence_file": "a.docx"}
        row = {"type": kind, "source_doc_id": "02_2099_ND-CP", "source_locator": "d1", "effective_from": when,
               "target_doc_id": "01_2099_ND-CP", "target_locator": None, "provenance": proof, **changes}
        return conclude_status(status_as_of="2099-03-01", catalog_status="con_hieu_luc", relations=[row],
                               consolidated_through=consolidated_through).status

    def test_an_unplaced_amendment_in_force_is_a_partial_expiry(self):
        self.assertEqual(self.status(), PARTLY)

    def test_what_does_not_count(self):
        for changes in ({"kind": "supplements"}, {"partial": True}, {"when": "2099-04-01"},
                        {"consolidated_through": ["02_2099_ND-CP"]}):
            with self.subTest(changes):
                self.assertIsNone(self.status(**changes))


if __name__ == "__main__":
    unittest.main()
