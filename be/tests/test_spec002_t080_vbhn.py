"""T080: VBHN footnote repeals (FR-016 item 14) and body amendments (FR-016 item 17).

All sentences, numbers, and names are invented.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_relations import check_relations
from intake.structure import parse_document
from tests.fixtures_b4 import inputs, intake, relation, row, structure
from tests.fixtures_b4_relations import LAW_A, LAW_B, NOTE_A, NUM_A, NUM_B, ORIGIN, ORIGIN_NUMBER, line

VBHN_NUM = "10/2099/VBHN-BXX"
VBHN_ID = "10_2099_VBHN-BXX"
OTHER_NUM = "88/2094/NĐ-CP"
OTHER_ID = "88_2094_ND-CP"


def _vbhn(*body_lines: str, notes: dict | None = None, proposed_lines: tuple = (),
          approved_relations: tuple = (), doc_type: str = "vbhn", consolidates: str | None = ORIGIN,
          valid_from: str = "2090-05-01", manifest: tuple = ()) -> tuple[list[dict], list[dict]]:
    text = "\n".join([
        "VĂN BẢN HỢP NHẤT",
        f"Hợp nhất Luật số {ORIGIN_NUMBER} và Luật số {NUM_A}.",
        *body_lines,
    ])
    parsed = parse_document(text, "consolidated" if doc_type == "vbhn" else "standard")
    default_notes = {"9": "Ghi chú mẫu không sửa đổi."} if doc_type == "vbhn" else {}
    fn_list = [{"marker": f"[^{k}]", "text": v} for k, v in (default_notes if notes is None else notes).items()]
    tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges, footnotes=fn_list)
    catalog_rows = (
        row(),
        row(id="LD-02", official_number=ORIGIN_NUMBER, doc_id=ORIGIN),
        row(id="LD-03", official_number=NUM_A, doc_id=LAW_A),
        row(id="LD-04", official_number=NUM_B, doc_id=LAW_B),
        row(id="LD-05", official_number=OTHER_NUM, doc_id=OTHER_ID),
    )
    ready = inputs(
        intake=intake(doc_type=doc_type, doc_id=VBHN_ID if doc_type == "vbhn" else "05_2099_ND-CP"),
        structure=tree,
        text=text,
        catalog_row=row(),
        catalog_rows=catalog_rows,
        approved_relations=approved_relations,
    )
    meta = {"valid_from": valid_from}
    if doc_type == "vbhn":
        meta["consolidates"] = consolidates
    return check_relations(ready, proposed_lines, merged_meta=meta, manifest=manifest)


def _checklists(items: list[dict]) -> list[dict]:
    return [i for i in items if i["code"] == "checklist"]


class FootnoteRepealTests(unittest.TestCase):
    def test_footnote_repealing_other_doc_warns_when_missing_and_never_blocks(self):
        note = f"Điều 4 Luật số {NUM_A} quy định như sau: “Điều 4. Bãi bỏ Nghị định số {OTHER_NUM}.”"
        items, _ = _vbhn(
            "Điều 1. Quy định[^1]",
            "Nội dung điều một.[^2]",
            notes={"1": note, "2": NOTE_A},
            proposed_lines=(line(evidence=NOTE_A, locator="d1"),),
        )
        warns = [i for i in _checklists(items) if OTHER_NUM in i["detail"]]
        self.assertEqual(len(warns), 1)
        self.assertEqual((warns[0]["severity"], warns[0]["kind"]), ("warn", "document"))
        self.assertIn(f"Bãi bỏ Nghị định số {OTHER_NUM}", warns[0]["detail"])
        self.assertFalse(any(i["severity"] == "block" for i in items), items)

    def test_footnote_repealing_other_doc_clears_when_relation_exists(self):
        note = f"Bãi bỏ Nghị định số {OTHER_NUM} theo Luật số {NUM_A}."
        stored = relation("repeals", "2096-01-01", None, source_doc_id=LAW_A, target_doc_id=OTHER_ID)
        items, _ = _vbhn(
            "Điều 1. Quy định[^1]",
            "Nội dung điều một.",
            notes={"1": note},
            approved_relations=(stored,),
        )
        self.assertEqual(_checklists(items), [])

    def test_plain_document_footnotes_do_not_trigger(self):
        note = f"Bãi bỏ Nghị định số {OTHER_NUM}."
        items, _ = _vbhn("Điều 1. Quy định[^1]", "Nội dung điều một.", notes={"1": note}, doc_type="nghi_dinh")
        self.assertEqual(_checklists(items), [])


class BodyAmendmentRelationTests(unittest.TestCase):
    def test_amends_and_supplements_take_original_as_source_and_vbhn_valid_from(self):
        s1 = f"1. Sửa đổi khoản 2 Điều 5 của Luật số {NUM_A} như sau: “2. Nội dung mới.”"
        s2 = f"2. Bổ sung Điều 7a vào sau Điều 7 của Luật số {NUM_B} có hiệu lực từ ngày 01/07/2097."
        r1 = line("amends", ORIGIN, LAW_A, "d5k2", "2090-05-01", s1, source_locator="d1k1")
        r2 = line("supplements", ORIGIN, LAW_B, "d7a", "2097-07-01", s2, source_locator="d1k2")
        items, rels = _vbhn(
            "Điều 1. Sửa đổi, bổ sung một số điều của luật khác", s1, s2,
            proposed_lines=(r1, r2),
        )
        self.assertEqual(len(rels), 2)
        self.assertEqual([(r["source_doc_id"], r["target_doc_id"], r["effective_from"]) for r in rels],
                         [(ORIGIN, LAW_A, "2090-05-01"), (ORIGIN, LAW_B, "2097-07-01")])
        self.assertEqual(_checklists(items), [])

    def test_lead_in_and_phrase_only_and_missing_position_rules_apply(self):
        title = f"Điều 1. Sửa đổi, bổ sung một số điều của Luật số {NUM_A}"
        s1 = "1. Bổ sung cụm từ “mẫu mới” vào khoản 1 Điều 3."
        s2 = f"2. Sửa đổi một số quy định của Luật số {NUM_B}."
        r1 = line("amends", ORIGIN, LAW_A, "d3k1", "2090-05-01", s1, source_locator="d1k1")
        r2 = line("amends", ORIGIN, LAW_B, None, "2090-05-01", s2, source_locator="d1k2")
        items, rels = _vbhn(title, s1, s2, proposed_lines=(r1, r2))
        self.assertEqual(len(rels), 2)
        self.assertIs(rels[0]["partial"], True)
        self.assertIn(("amendment_without_position", "block"),
                      [(i["code"], i["severity"]) for i in items if i["key"] == f"amends|{ORIGIN}#d1k2|{LAW_B}#"])

    def test_footnote_quote_or_wrong_source_or_non_vbhn_still_rejected(self):
        s1 = f"1. Sửa đổi khoản 2 Điều 5 của Luật số {NUM_A}."
        fn_rel = line("amends", ORIGIN, LAW_A, "d5k2", "2090-05-01",
                      f"Sửa theo Luật số {NUM_A}.", source_locator="d1k1")
        items_fn, rels_fn = _vbhn("Điều 1. Quy định[^1]", "1. Nội dung.", notes={"1": f"Sửa theo Luật số {NUM_A}."},
                                  proposed_lines=(fn_rel,))
        self.assertEqual(rels_fn, [])
        self.assertIn(("value_mismatch", "block"), [(i["code"], i["severity"]) for i in items_fn])

        for bad_src in (VBHN_ID, LAW_B):
            bad_rel = line("amends", bad_src, LAW_A, "d5k2", "2090-05-01", s1, source_locator="d1k1")
            items_src, rels_src = _vbhn("Điều 1. Sửa đổi", s1, proposed_lines=(bad_rel,))
            self.assertEqual(rels_src, [], bad_src)
            self.assertIn(("value_mismatch", "block"), [(i["code"], i["severity"]) for i in items_src])

        plain_rel = line("amends", ORIGIN, LAW_A, "d5k2", "2090-05-01", s1, source_locator="d1k1")
        items_plain, rels_plain = _vbhn("Điều 1. Sửa đổi", s1, proposed_lines=(plain_rel,), doc_type="nghi_dinh")
        self.assertEqual(rels_plain, [])
        self.assertIn(("value_mismatch", "block"), [(i["code"], i["severity"]) for i in items_plain])


class BodyAmendmentChecklistTests(unittest.TestCase):
    def test_clauses_for_each_law_warn_when_missing_and_clear_when_present(self):
        s1 = f"1. Sửa đổi, bổ sung khoản 2 Điều 5 của Luật số {NUM_A} như sau: “2. Mới.”"
        s2 = f"2. Bổ sung Điều 8a của Luật số {NUM_B} như sau: “Điều 8a. Mới.”"
        items, _ = _vbhn("Điều 1. Sửa đổi, bổ sung một số điều của luật khác", s1, s2)
        warns = _checklists(items)
        self.assertEqual([(w["kind"], w["severity"], w["key"]) for w in warns],
                         [("document", "warn", f"amends|d1k1|{LAW_A}"),
                          ("document", "warn", f"amends|d1k2|{LAW_B}")])
        self.assertIn(NUM_A, warns[0]["detail"])
        self.assertIn("Sửa đổi, bổ sung khoản 2 Điều 5", warns[0]["detail"])
        self.assertFalse(any(i["severity"] == "block" for i in items))

        r1 = line("amends", ORIGIN, LAW_A, "d5k2", "2090-05-01", s1, source_locator="d1k1")
        stored_r2 = relation("supplements", "2090-05-01", "d8a", source_doc_id=ORIGIN, target_doc_id=LAW_B)
        items2, _ = _vbhn("Điều 1. Sửa đổi, bổ sung một số điều của luật khác", s1, s2,
                          proposed_lines=(r1,), approved_relations=(stored_r2,))
        self.assertEqual(_checklists(items2), [])

    def test_number_in_article_title_or_clause_lead_in(self):
        items_title, _ = _vbhn(
            f"Điều 1. Sửa đổi, bổ sung một số điều của Luật số {NUM_A}",
            "1. Sửa đổi khoản 2 Điều 5 như sau: “2. Mới.”",
            "2. Bổ sung Điều 7a vào sau Điều 7 như sau: “Điều 7a. Mới.”",
        )
        self.assertEqual([(w["key"], w["severity"]) for w in _checklists(items_title)],
                         [(f"amends|d1k1|{LAW_A}", "warn"), (f"amends|d1k2|{LAW_A}", "warn")])

        items_lead, _ = _vbhn(
            "Điều 1. Sửa đổi, bổ sung các luật",
            f"1. Sửa đổi, bổ sung một số điều của Luật số {NUM_A} như sau:",
            "a) Sửa đổi khoản 2 Điều 5 như sau: “2. Mới.”",
            f"2. Bổ sung một số điều của Luật số {NUM_B} như sau:",
            "a) Bổ sung khoản 3 Điều 4 như sau: “3. Mới.”",
        )
        self.assertEqual([(w["key"], w["severity"]) for w in _checklists(items_lead)],
                         [(f"amends|d1k1pa|{LAW_A}", "warn"), (f"amends|d1k2pa|{LAW_B}", "warn")])

        r_a = line("amends", ORIGIN, LAW_A, "d5k2", "2090-05-01",
                   "a) Sửa đổi khoản 2 Điều 5 như sau: “2. Mới.”", source_locator="d1k1pa")
        r_b = line("supplements", ORIGIN, LAW_B, "d4k3", "2090-05-01",
                   "a) Bổ sung khoản 3 Điều 4 như sau: “3. Mới.”", source_locator="d1k2pa")
        cleared, _ = _vbhn(
            "Điều 1. Sửa đổi, bổ sung các luật",
            f"1. Sửa đổi, bổ sung một số điều của Luật số {NUM_A} như sau:",
            "a) Sửa đổi khoản 2 Điều 5 như sau: “2. Mới.”",
            f"2. Bổ sung một số điều của Luật số {NUM_B} như sau:",
            "a) Bổ sung khoản 3 Điều 4 như sau: “3. Mới.”",
            proposed_lines=(r_a, r_b),
        )
        self.assertEqual(_checklists(cleared), [])

    def test_ignores_quotes_footnotes_history_and_plain_documents(self):
        items, _ = _vbhn(
            "Điều 1. Quy định áp dụng",
            f"1. Sửa đổi Điều 3 như sau: “Điều 3. Sửa đổi Luật số {NUM_A}.”",
            f"2. Luật số {NUM_A} đã được sửa đổi, bổ sung bởi Luật số {NUM_B}.",
            f"3. Thực hiện theo quy định tại Luật số {NUM_A} đã được sửa đổi, bổ sung theo Luật số {NUM_B}.",
            notes={"1": NOTE_A},
            proposed_lines=(line(evidence=NOTE_A, locator="d1k1"),),
        )
        self.assertEqual(_checklists(items), [])

        plain_items, _ = _vbhn(
            f"Điều 1. Sửa đổi, bổ sung khoản 2 Điều 5 của Luật số {NUM_A}.",
            doc_type="nghi_dinh",
        )
        self.assertEqual(_checklists(plain_items), [])

    def test_mixed_amend_and_repeal_keeps_repeal_blocking(self):
        sentence = f"1. Sửa đổi khoản 1 Điều 3 và bãi bỏ khoản 2 Điều 5 của Luật số {NUM_A}."
        items, _ = _vbhn("Điều 1. Sửa đổi và bãi bỏ", sentence)
        repeals = [i for i in items if i["code"] == "repeal_without_relation"]
        amends = _checklists(items)
        self.assertEqual(len(repeals), 1)
        self.assertEqual((repeals[0]["severity"], repeals[0]["key"]), ("block", f"d1k1|{LAW_A}"))
        self.assertEqual(len(amends), 1)
        self.assertEqual((amends[0]["severity"], amends[0]["key"]), ("warn", f"amends|d1k1|{LAW_A}"))


if __name__ == "__main__":
    unittest.main()
