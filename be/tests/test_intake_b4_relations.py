"""B4: the lines of `proposed.relations.jsonl`, `effective_from`, `partial` and the targets (spec 002 T019)."""

import json
import tempfile
import unittest
from pathlib import Path

from intake.b4_phrases import phrase_only
from intake.b4_run import run_b4
from intake.ids import relation_id
from tests import fixtures_b4 as f
from tests.fixtures_b4_relations import (DOC_TEXT, LAW_A, NUM_A, ORIGIN, ORIGIN_NUMBER, OWN, OWN_FROM, REPLACES,
                                         line, normative, own_line, run)

BLOCK, WARN = "block", "warn"


def found(items, code=None):
    return [(i["code"], i["severity"]) for i in items if code is None or i["code"] == code]


def check(evidence=REPLACES, *, meta=None, manifest=(), text=None, **changes):
    ready = normative(text=text or DOC_TEXT + "\n" + evidence)
    return run(ready, own_line(evidence, **changes), meta={**OWN_FROM, **(meta or {})}, manifest=manifest)


class LineTests(unittest.TestCase):
    def test_passing_line_gets_an_id_and_is_shown_to_the_reviewer(self):
        items, [relation] = check()
        self.assertEqual(relation["relation_id"], relation_id("replaces", OWN, "d2", ORIGIN, None))
        self.assertNotIn("partial", relation)
        self.assertEqual(found(items), [("agent_value", WARN)])
        self.assertEqual(items[0]["key"], f"replaces|{OWN}#d2|{ORIGIN}#")

    def test_broken_lines_are_reported_not_skipped(self):
        items, relations = run(normative(), "{not json", "[1]", json.dumps({"type": "replaces"}), "  ")
        self.assertEqual(relations, [])
        self.assertEqual(found(items), [("schema", BLOCK)] * 3)
        self.assertIn("dòng 1", items[0]["key"])

    def test_quote_must_stand_in_the_named_file(self):
        items, relations = check(text=DOC_TEXT.replace(REPLACES, "khác"))
        self.assertEqual((relations, found(items)), ([], [("evidence_not_found", BLOCK)]))
        wrong = json.loads(own_line())
        wrong["provenance"]["evidence_file"] = "khac.docx"
        items, relations = run(normative(text=DOC_TEXT), json.dumps(wrong), meta=OWN_FROM)
        self.assertEqual(found(items), [("evidence_not_found", BLOCK)])

    def test_quote_must_hold_the_number_of_the_other_document(self):
        items, relations = check("Nghị định này thay thế Luật số 112/2090/QH20.")
        self.assertEqual((relations, found(items)), ([], [("value_mismatch", BLOCK)]))

    def test_line_of_another_document_is_refused(self):
        items, relations = run(normative(text=f.TEXT + "\n" + REPLACES),
                               line("replaces", LAW_A, ORIGIN, None, evidence=REPLACES), meta=OWN_FROM)
        self.assertEqual((relations, found(items)), ([], [("value_mismatch", BLOCK)]))

    def test_repeats(self):
        ready = normative(text=DOC_TEXT)
        items, relations = run(ready, own_line(), own_line(), meta=OWN_FROM)
        self.assertEqual((len(relations), found(items, "agent_conflict")), (1, [("agent_conflict", WARN)]))
        later = f"Luật số {ORIGIN_NUMBER} hết hiệu lực kể từ ngày 01 tháng 7 năm 2099."
        ready = normative(text=DOC_TEXT + "\n" + later)
        items, relations = run(ready, own_line(), own_line(later, "2099-07-01"), meta=OWN_FROM)
        self.assertEqual(relations, [])
        self.assertIn(("value_mismatch", BLOCK), found(items))


class EffectiveFromTests(unittest.TestCase):
    def test_no_date_uses_the_source_valid_from(self):
        items, relations = check(effective="2099-05-02")
        self.assertEqual((relations, found(items)), ([], [("value_mismatch", BLOCK)]))
        items, relations = run(normative(text=DOC_TEXT), own_line())
        self.assertEqual(found(items), [("value_mismatch", BLOCK)])

    def test_date_of_the_quote_wins(self):
        quote = f"Luật số {ORIGIN_NUMBER} hết hiệu lực kể từ ngày 01 tháng 9 năm 2099."
        self.assertEqual(len(check(quote, effective="2099-09-01")[1]), 1)
        self.assertEqual(found(check(quote)[0]), [("value_mismatch", BLOCK)])

    def test_date_after_the_number_of_the_other_document(self):
        quote = (f"Nghị định số {f.NUMBER} sửa đổi một số điều của Luật số {ORIGIN_NUMBER}, "
                 "có hiệu lực kể từ ngày 01 tháng 8 năm 2099.")
        self.assertEqual(len(check(quote, effective="2099-08-01")[1]), 1)
        self.assertEqual(check(quote)[1], [])

    def test_several_dates_or_an_unread_date_block(self):
        for quote in (f"Luật số {ORIGIN_NUMBER} có hiệu lực từ ngày 01/8/2099, có hiệu lực từ ngày 01/9/2099.",
                      f"Kể từ ngày 01 tháng 9 năm 2099, bãi bỏ Luật số {ORIGIN_NUMBER}."):
            items, relations = check(quote)
            self.assertEqual((relations, found(items)), ([], [("value_mismatch", BLOCK)]), quote)

    def test_amending_types_need_a_date_but_guides_does_not(self):
        self.assertEqual(found(check(effective=None)[0]), [("schema", BLOCK)])
        self.assertEqual(len(check(effective=None, type_="guides")[1]), 1)

    def test_source_unit_with_its_own_date(self):
        meta = {"effective_exceptions": [{"locators": ["d2"], "valid_from": "2099-07-01"}]}
        self.assertEqual(len(check(meta=meta, effective="2099-07-01")[1]), 1)
        self.assertEqual(check(meta=meta)[1], [])

    def test_other_source_reads_the_approved_meta(self):
        quote = f"Luật số {NUM_A} sửa đổi Nghị định này."
        ready = normative(text=DOC_TEXT + "\n" + quote)
        row = line("amends", LAW_A, OWN, "d1", "2095-07-01", quote)
        self.assertEqual(run(ready, row)[1], [])
        manifest = [{"doc_id": LAW_A, "valid_from": "2095-07-01"}]
        self.assertEqual(len(run(ready, row, manifest=manifest)[1]), 1)


class PartialTests(unittest.TestCase):
    def test_phrase_sentences(self):
        tail = "theo quy định tại điểm a khoản 1 Điều 9 của Luật số 12/2099/QH20, có hiệu lực kể từ ngày 01/01/2099."
        for text in (f"Cụm từ “A” được thay thế bằng cụm từ “B” {tail}", f"Cụm từ “A” được bỏ {tail}",
                     f"Cụm từ “A” được thay thế bằng từ “B” {tail}", f"Cụm từ “A” tại khoản này được bỏ {tail}",
                     f"Khoản này được bổ sung cụm từ “A” {tail}",
                     "Thay thế cụm từ “A” bằng cụm từ “B” tại khoản 2 Điều 5.",
                     "Bỏ cụm từ “A” tại khoản 2 Điều 5.",
                     "Bổ sung cụm từ “A” vào sau cụm từ “B” tại khoản 2 Điều 5."):
            self.assertTrue(phrase_only(text), text)

    def test_whole_unit_sentences(self):
        for text in ("Khoản này được sửa đổi như sau: “1. Thay cụm từ “A” bằng cụm từ “B”.”",
                     "Sửa đổi khoản 2 Điều 5 như sau: “Cụm từ “A” được bỏ",
                     "Cụm từ “A” được bỏ; khoản này được sửa đổi theo Luật số 12/2099/QH20.",
                     "Bỏ cụm từ “A” tại khoản 1 Điều 5; bãi bỏ khoản 3 Điều 6.",
                     "Bãi bỏ Điều 5.", "bỏ cụm từ “A” tại khoản 1.” là nội dung khoản mới."):
            self.assertFalse(phrase_only(text), text)

    def test_b4_sets_true_and_never_false(self):
        phrase = f"Bỏ cụm từ “A” tại khoản 1 Điều 3 của Luật số {ORIGIN_NUMBER}."
        self.assertIs(check(phrase, type_="repeals", locator="d3k1", partial=False)[1][0]["partial"], True)
        self.assertIs(check(type_="repeals", partial=True)[1][0]["partial"], True)
        self.assertIs(check(type_="repeals", partial=False)[1][0]["partial"], False)


class TargetTests(unittest.TestCase):
    def test_position_of_the_document_under_review_must_exist(self):
        quote = f"Nghị định số {f.NUMBER} được hướng dẫn bởi Luật số {NUM_A}."
        ready = normative(text=DOC_TEXT + "\n" + quote)
        for locator, passed in (("d2", 1), ("d9", 0)):
            row = line("guides", LAW_A, OWN, locator, None, quote)
            self.assertEqual(len(run(ready, row)[1]), passed, locator)

    def test_amends_of_the_whole_text_and_unknown_target(self):
        quote = f"Sửa đổi Luật số {ORIGIN_NUMBER} và Nghị định số 77/2090/NĐ-CP."
        self.assertIn(("amendment_without_position", BLOCK), found(check(quote, type_="amends")[0]))
        ready = normative(text=DOC_TEXT + "\n" + quote)
        items = run(ready, line("replaces", OWN, "77_2090_ND-CP", None, "2099-05-01", quote), meta=OWN_FROM)[0]
        self.assertIn(("unknown_target", WARN), found(items))
        self.assertEqual(found(check()[0], "unknown_target"), [])

    def test_partly_expired_without_a_position(self):
        ready = normative(text=DOC_TEXT)
        items = run(ready, meta={"status": "het_hieu_luc_mot_phan"})[0]
        self.assertEqual(found(items), [("partial_repeal_without_relation", WARN)])
        approved = (f.relation("amends", "2099-05-10", "d1"),)
        ready = normative(text=DOC_TEXT, approved_relations=approved)
        self.assertEqual(run(ready, meta={"status": "het_hieu_luc_mot_phan"})[0], [])


class RunTests(unittest.TestCase):
    def test_report_holds_the_relations(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            text = DOC_TEXT
            files = {"intake.json": f.intake(), "structure.json": f.structure(), "proposed.meta.json": f.proposed()}
            for name, record in files.items():
                (folder / name).write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
            (folder / "text.md").write_bytes(text.encode("utf-8"))
            (folder / "proposed.relations.jsonl").write_text(own_line() + "\nhỏng\n", encoding="utf-8")
            rows = [f.row(), f.row(id="LD-02", doc_id=ORIGIN, official_number=ORIGIN_NUMBER)]
            catalog = folder / "catalog.csv"
            catalog.write_text("\n".join([",".join(rows[0]), *(",".join(r.values()) for r in rows)]) + "\n",
                               encoding="utf-8-sig")
            out = run_b4(folder, catalog, folder / "relations.jsonl", today=f.TODAY)
            self.assertEqual([r["target_doc_id"] for r in out["relations"]], [ORIGIN], out["items"])
            self.assertIn(("schema", BLOCK), found(out["items"], "schema"))
            self.assertFalse(out["passed"])
            self.assertNotEqual(out["merged_meta"]["status"], "het_hieu_luc_toan_bo")


if __name__ == "__main__":
    unittest.main()
