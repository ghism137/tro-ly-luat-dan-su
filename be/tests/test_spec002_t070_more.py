"""Independent tests (pass 2) for T070-T072 gaps and edge cases. All data is made up."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_build import build
from ingestion.v2_report import build_report
from ingestion.v2_split import Options
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import AppendixCase, a_docx, appendix_docx
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM
from tests.test_intake_consolidated_quote import HEAD, ITEM, KEY, Case, sentence
from tests.test_intake_e2e import BatchCase

AMENDS_SOME = f"Sửa đổi, bổ sung một số điều của Nghị định số {NUM}."
AMEND_D1 = f"Sửa đổi Điều 1 của Nghị định số {NUM}."
FOURTH, FOURTH_DOC = "12/2099/NĐ-CP", "12_2099_ND-CP"
UNPLACED_KEY = f"amends|{NEW_DOC}#d1|{DOC}#"
QD, NQ = "12/2099/QD-TTg", "13/2099/NQ-HDTP"


def _docx(number: str, extra: tuple = (), body: str | None = None, effect: str = b5.EFFECT) -> bytes:
    articles = body or "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", effect, *extra])
    lines = [b5.f.ISSUER, f"Số: {number}", b5.f.DATE_LINE, b5.f.TITLE,
             *([effect] if body else []), articles, b5.f.SIGNER]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


class UnplacedGapTests(b5.DataCase):
    """add_relations, re-approval with stored unplaced relation, and two amenders + VBHN."""

    def doc_item(self, catalog_id: str = "LD-01", number: str = NUM, **kw) -> None:
        raw = _docx(number, kw.get("extra", ()), kw.get("body"), kw.get("effect", b5.EFFECT))
        self.item(catalog_id, number, content=raw, **kw)

    def test_add_relations_drop_same_key_refused_and_partial_accepted(self):
        self.doc_item()
        self.approved()
        row = b5.relation("amends", NEW, AMENDS_SOME, NEW, None)
        self.doc_item("LD-02", NEW, extra=(AMENDS_SOME,), lines=(row,))
        self.review("LD-02", [ACCEPT_STATUS, {"key": UNPLACED_KEY, "action": "drop"}], add_relations=[row])
        self.refused("amendment_without_position", catalog_id="LD-02")

        part_quote = f"Thay thế cụm từ “cũ” bằng cụm từ “mới” tại Nghị định số {NUM}."
        self.doc_item("LD-02", NEW, extra=(AMENDS_SOME, part_quote), lines=(row,))
        part_rel = b5.relation("amends", NEW, part_quote, NEW, None, partial=True)
        self.approved("LD-02", [ACCEPT_STATUS, {"key": UNPLACED_KEY, "action": "drop"}], add_relations=[part_rel])
        self.assertEqual([(r["type"], r.get("partial")) for r in self.lines("relations.jsonl")], [("amends", True)])
        self.assertEqual(self.meta()["status"], "con_hieu_luc")

    def test_reapprove_target_and_amender_with_stored_unplaced_relation(self):
        self.row("LD-01", NUM)
        row = b5.relation("amends", NEW, AMENDS_SOME, NEW, None)
        self.doc_item("LD-02", NEW, extra=(AMENDS_SOME,), lines=(row,))
        self.approved("LD-02", [ACCEPT_STATUS, {"key": UNPLACED_KEY, "action": "accept"}])
        self.assertEqual(self.catalog("LD-01")["status"], "het_hieu_luc_mot_phan")

        self.doc_item("LD-01", NUM)
        report = self.report("LD-01")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertTrue(report["passed"])
        self.assertIn(("partial_repeal_without_relation", "warn"),
                      [(i["code"], i["severity"]) for i in report["items"]])
        self.approved("LD-01", [])
        self.assertEqual(self.meta()["status"], "het_hieu_luc_mot_phan")

        self.doc_item("LD-01", NUM, extra=("Câu mới bổ sung.",))
        dup = self.report("LD-01")
        self.assertIn(("duplicate_document", "block"), [(i["code"], i["severity"]) for i in dup["items"]])
        self.approved("LD-01", [{"key": DOC, "action": "accept"}])
        self.assertEqual(len(self.lines("relations.jsonl")), 1)

        self.doc_item("LD-02", NEW, extra=("Câu không còn sửa.",), lines=())
        res = self.approved("LD-02", [ACCEPT_STATUS, {"key": NEW_DOC, "action": "accept"}])
        self.assertTrue(any(DOC in msg for msg in res.unconcluded))
        self.assertEqual(self.lines("relations.jsonl"), [])

    def test_two_amenders_one_placed_one_unplaced_and_vbhn(self):
        self.doc_item()
        self.approved()
        placed = b5.relation("amends", NEW, AMEND_D1, NEW, "d1", effective="2099-05-15")
        self.doc_item("LD-02", NEW, extra=(AMEND_D1,), lines=(placed,), effect=b5.LATER, day="2099-05-15")
        self.approved("LD-02")
        unplaced = b5.relation("amends", FOURTH, AMENDS_SOME, FOURTH, None, effective="2099-05-15")
        self.doc_item("LD-04", FOURTH, extra=(AMENDS_SOME,), lines=(unplaced,), effect=b5.LATER, day="2099-05-15")
        self.approved("LD-04", [ACCEPT_STATUS, {"key": f"amends|{FOURTH_DOC}#d1|{DOC}#", "action": "accept"}])

        vbhn_head = f"Văn bản này hợp nhất Nghị định số {NUM}, {NEW} và {FOURTH}."
        note1 = f"Điều này được sửa đổi theo Điều 1 của Nghị định số {NEW}, có hiệu lực kể từ ngày 15/5/2099."
        vbhn_body = "\n".join([vbhn_head, "Điều 1. Phạm vi[^1]", "Nội dung mới.",
                               "Điều 2. Tổ chức", "Nội dung điều hai hợp nhất."])
        self.item("LD-03", b5.VBHN, doc_type="vbhn", body=vbhn_body, notes={"1": note1}, content=_docx(
            b5.VBHN, body=vbhn_body), lines=(b5.relation("amends", NEW, note1, b5.VBHN, "d1", "2099-05-15"),),
            proposed={"consolidates": {"value": DOC, "provenance": b5.quote(vbhn_head, b5.VBHN)},
                      "consolidated_through": {"value": [NEW_DOC, FOURTH_DOC],
                                               "provenance": b5.quote(vbhn_head, b5.VBHN)}})
        self.approved("LD-03")
        built = build(Options.from_env(), self.root / "van_ban")
        by_doc = {d: {c["chunk_id"].split("#")[1]: c for c in built.chunks if c["doc_id"] == d}
                  for d in (DOC, "10_2099_VBHN-BXX")}
        self.assertEqual(by_doc[DOC]["d1"]["valid_to"], "2099-05-14")
        self.assertTrue(by_doc[DOC]["d1"]["amended_by_ref"])
        self.assertIsNone(by_doc[DOC]["d2"]["valid_to"])
        self.assertNotIn("amended_by_ref", by_doc[DOC]["d2"])
        self.assertEqual((by_doc["10_2099_VBHN-BXX"]["d1"]["valid_from"],
                          by_doc["10_2099_VBHN-BXX"]["d2"]["valid_from"]), ("2099-05-15", "2099-05-01"))
        con_warns = [w["detail"] for w in built.warnings if w["code"] == "consolidated_dates_not_applied"]
        self.assertTrue(len(con_warns) == 1 and FOURTH_DOC in con_warns[0] and NEW_DOC not in con_warns[0])
        ingest = build_report(built, catalog=[], as_of=dt.date(2099, 4, 1), chunks_sha256="0" * 64,
                              options=Options.from_env())
        self.assertEqual([g["relation_id"] for g in ingest["amendment_position_unknown"]],
                         [self.report("LD-04")["relations"][0]["relation_id"]])

        # When only VBHN is built before 2099-05-15, both placed d1 and unplaced None miss current text.
        only_vbhn = [r for r in self.lines("manifest.jsonl") if r["doc_id"] == "10_2099_VBHN-BXX"]
        (self.root / "van_ban" / "manifest.jsonl").write_text(
            json.dumps(only_vbhn[0], ensure_ascii=False) + "\n", encoding="utf-8")
        built2 = build(Options.from_env(), self.root / "van_ban")
        ingest2 = build_report(built2, catalog=[], as_of=dt.date(2099, 4, 1), chunks_sha256="0" * 64,
                               options=Options.from_env())
        self.assertEqual(sorted((c["source_doc_id"], c["locator"]) for c in ingest2["current_text_missing"]),
                         [(NEW_DOC, "d1"), (FOURTH_DOC, None)])


class SeparateAppendixTests(AppendixCase):
    """Separate appendices under T070 and T071."""

    def _propose_rel(self, target_doc_id: str) -> None:
        self.reopen(e.A)
        self.put(f"{e.A}.docx", a_docx())
        self.put(f"{e.A}_pl01.docx", appendix_docx())
        self.prepare(e.A)
        self.assertEqual(self.decide(e.A)[0], 0)
        # The decree amends instead of repealing: a repealing sentence would ask for a `repeals` line (FR-016 item 7).
        amends = f"Sửa đổi Nghị định số {e.NUMBERS[e.A]} kể từ ngày Nghị định này có hiệu lực."
        data = e.pdf_bytes([*e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi",
                            "Nội dung bản PDF thử.", "Điều 2. Hiệu lực thi hành", e.PDF_EFFECT, amends, *e.SIGNATURE])
        self.put(f"{e.PDF}.pdf", data)
        self.check(data, "chu")
        self.cli("run", e.PDF)
        e.propose(self.root, e.PDF)
        name = self.work(e.PDF, "intake.json")["file_name"]
        rel = {"type": "amends", "source_doc_id": "903_2021_ND-CP", "source_locator": "d2",
               "target_doc_id": target_doc_id, "target_locator": None, "effective_from": "2021-06-01",
               "provenance": {"method": "agent", "evidence": amends, "evidence_file": name, "agent": "sonnet"}}
        (self.root / "xu_ly" / e.PDF / "proposed.relations.jsonl").write_text(
            json.dumps(rel, ensure_ascii=False) + "\n", encoding="utf-8")
        self.cli("b4", e.PDF)

    def test_unplaced_amendment_on_parent_updates_appendix_status_and_keeps_chunks(self):
        self._propose_rel("905_2018_ND-CP")
        self.assertEqual(self.decide(e.PDF)[0], 0)
        rows = self.manifest()
        self.assertEqual(rows["905_2018_ND-CP"]["status"], "het_hieu_luc_mot_phan")
        self.assertEqual(rows["905_2018_ND-CP__pl01"]["status"], "het_hieu_luc_mot_phan")
        chunks, _ = self.ingest()
        a_chunks = [c for c in chunks if c["doc_id"] == "905_2018_ND-CP"]
        self.assertTrue(any(c["chunk_id"].endswith("#pl01") for c in a_chunks))
        self.assertTrue(all(c["valid_to"] is None and "amended_by_ref" not in c for c in a_chunks))

    def test_suspension_phrase_in_separate_appendix_warns_checklist(self):
        line = "Mục thử thứ nhất của phụ lục: ngưng áp dụng mức thử này cho tới khi có quy định mới của cơ quan."
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(entry=line))
        self.prepare(e.PDF)
        items = self.work(e.PDF, "report.json")["items"]
        self.assertIn(("checklist", "warn", "suspends"), [(i["code"], i["severity"], i["key"]) for i in items])

    def test_relation_naming_the_appendix_record_is_blocked(self):
        # A change of an appendix names the parent and `plNN` (skill intake-b3); the record id is not accepted.
        self._propose_rel("905_2018_ND-CP__pl01")
        items = self.work(e.PDF, "report.json")["items"]
        self.assertIn(("value_mismatch", "block"), [(i["code"], i["severity"]) for i in items])


class SuspensionWithRepealTests(b5.DataCase):
    """Suspension alongside real `repeals` relations."""

    def test_suspends_conflict_with_real_repeals_blocks_until_noted_drop(self):
        self.item()
        self.approved()
        self.newer(check=False)
        path = self.folder("LD-02") / "proposed.meta.json"
        prop = json.loads(path.read_text(encoding="utf-8"))
        prop["conflicts"] = [{"field": "suspends", "detail": "Ngưng thi hành Điều 1"}]
        path.write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
        report = self.b4("LD-02")
        self.assertIn(("suspension", "block", "suspends"),
                      [(i["code"], i["severity"], i["key"]) for i in report["items"]])
        self.assertIn(("status_conflict", "warn", f"status|{DOC}"),
                      [(i["code"], i["severity"], i["key"]) for i in report["items"]])
        self.review("LD-02", [ACCEPT_STATUS, {"key": "suspends", "action": "accept", "note": "đã đọc"}])
        self.refused("suspends", catalog_id="LD-02")
        self.assertEqual(self.catalog("LD-01")["status"], "con_hieu_luc")
        self.assertFalse((self.root / "xu_ly" / "bao_cao_hieu_luc.csv").exists())

        self.approved("LD-02", [ACCEPT_STATUS, {"key": "suspends", "action": "drop", "note": "không ngưng"}])
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), ("het_hieu_luc_toan_bo", "2099-05-14"))
        self.assertTrue((self.root / "xu_ly" / "bao_cao_hieu_luc.csv").exists())

    def test_target_source_page_suspension_stops_repeal_from_expiring_it(self):
        page = "05_2099_ND-CP__thu__nguon.html"
        html = "<html><body><p>Tình trạng hiệu lực: Ngưng hiệu lực</p></body></html>"
        self.item(snapshots={page: "<html><body><p>Tình trạng hiệu lực: Còn hiệu lực</p></body></html>"})
        self.approved(decisions=[])
        stored_page = self.root / "van_ban" / "lao_dong" / "nghi_dinh" / page
        stored_page.write_text(html, encoding="utf-8")
        self.newer()
        res = self.approved("LD-02")
        self.assertIn(DOC, " ".join(res.unconcluded))
        self.assertEqual((self.meta()["status"], self.meta()["valid_to"]), ("con_hieu_luc", None))


class RunStopTests(BatchCase):
    """CLI `run` stops cleanly on blocked steps."""

    def test_run_stops_at_b2_and_b4_blocks_and_skips_unchanged_approved(self):
        # B4 block in --all does not block another clean item; van_ban stays untouched.
        self.b3(e.DECREE, e.PDF)
        p_path = self.root / "xu_ly" / e.PDF / "proposed.meta.json"
        prop = json.loads(p_path.read_text(encoding="utf-8"))
        prop["conflicts"] = [{"field": "suspends", "detail": "Ngưng thi hành Điều 1"}]
        p_path.write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
        before_store = self.files("van_ban")
        self.assertEqual(self.cli("run", "--all")[0], 1)
        self.assertFalse(self.work(e.PDF, "report.json")["passed"])
        self.assertTrue(self.work(e.DECREE, "report.json")["passed"])
        self.assertEqual(self.files("van_ban"), before_store)

        # Unchanged approved doc exits 0 without touching B2/B4.
        self.assertEqual(self.decide(e.DECREE)[0], 0)
        report_bytes = (self.root / "xu_ly" / e.DECREE / "report.json").read_bytes()
        self.assertEqual(self.cli("run", e.DECREE)[0], 0)
        self.assertEqual((self.root / "xu_ly" / e.DECREE / "report.json").read_bytes(), report_bytes)

        # B2 block (no article) stops before B4 even if proposed.meta.json exists.
        no_art = fx.make_docx("".join(fx.paragraph(l) for l in [*e.head(e.NUMBERS[e.DECREE], "10 tháng 01 năm 2020"),
                                                              "Nội dung không có điều.", *e.SIGNATURE]))
        (self.root / "nhap" / "quy_pham" / "LD" / f"{e.DECREE}.docx").write_bytes(no_art)
        (self.root / "xu_ly" / e.DECREE / "report.json").unlink()
        self.assertEqual(self.cli("run", e.DECREE)[0], 1)
        self.assertFalse((self.root / "xu_ly" / e.DECREE / "report.json").exists())


class DWithoutStrokeTests(Case):
    """D instead of Đ (ND-CP, QD-TTg, NQ-HDTP) in relations and consolidated_through (de07be2)."""

    def test_d_without_stroke_in_relations_unlisted_target_and_dates(self):
        q_nd = "Sửa đổi Điều 1 Nghị định số 11/2099/ND-CP, có hiệu lực từ 01/05/2099."
        q_qd = (f"Quyết định số {QD} có hiệu lực từ 01/06/2099 sửa đổi Điều 1 Nghị định số {NEW}; "
                f"Nghị quyết số {NQ} có hiệu lực từ 01/07/2099 sửa đổi Điều 2 Nghị định số {NEW}.")
        rels = (
            b5.relation("amends", NEW, q_nd, NEW, "d1", effective="2099-05-01") | {"target_doc_id": "11_2099_ND-CP"},
            b5.relation("amends", QD, q_qd, NEW, "d1", effective="2099-06-01") | {
                "source_doc_id": "12_2099_QD-TTG", "target_doc_id": NEW_DOC},
            b5.relation("amends", NQ, q_qd, NEW, "d2", effective="2099-07-01") | {
                "source_doc_id": "13_2099_NQ-HDTP", "target_doc_id": NEW_DOC},
        )
        self.item("LD-02", NEW, extra=(q_nd, q_qd), lines=rels)
        report = self.report("LD-02")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertEqual(len(report["relations"]), 3)
        self.assertFalse(any(i["severity"] == "block" and i["kind"] == "relation" for i in report["items"]))

    def test_d_without_stroke_in_consolidated_through_b4_b5_and_build(self):
        head = f"{HEAD}, {QD} và {NQ}"
        quote = sentence(550, head)
        self.vbhn(quote, listed=(NEW_DOC, "12_2099_QD-TTG", "13_2099_NQ-HDTP"))
        folder = self.folder(ITEM)
        text = (folder / "text.md").read_text(encoding="utf-8")
        raw = fx.make_docx("".join(fx.paragraph(line) for line in text.splitlines()), footnotes={1: b5.NOTE})
        (folder / b5.file_name(b5.VBHN)).write_bytes(raw)
        intake = json.loads((folder / "intake.json").read_text(encoding="utf-8"))
        intake["file_sha256"] = hashlib.sha256(raw).hexdigest()
        (folder / "intake.json").write_text(json.dumps(intake, ensure_ascii=False), encoding="utf-8")
        report = self.b4(ITEM)
        self.assertEqual([i for i in report["items"] if i["key"] == f"{KEY}|quote"], [])
        self.approved(ITEM)
        self.assertEqual(len(self.stored()), 2)
        built = build(Options.from_env(), self.root / "van_ban")
        self.assertIn("10_2099_VBHN-BXX", built.built)

        self.vbhn(quote, listed=(NEW_DOC,))
        [warn] = [i for i in self.report(ITEM)["items"] if i["key"] == f"{KEY}|quote"]
        self.assertTrue(QD in warn["detail"] and NQ in warn["detail"])


if __name__ == "__main__":
    unittest.main()
