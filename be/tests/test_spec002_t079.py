"""Independent tests for T079: suspends, exceptions, expiry_exceptions, status_checked_at."""

from __future__ import annotations

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_check import build_report
from intake.report_md import render_report
from intake.schemas import validate
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM

EXC = "expiry_with_exception"
SUSP = "suspension"
OLD = "09/2098/NĐ-CP"
OLD_DOC = "09_2098_ND-CP"
ADMIN = "12/2099/QĐ-TTg"
ADMIN_DOC = "12_2099_QD-TTG"
PAGE = "05_2099_ND-CP__thu__nguon.html"
COND = "trường hợp quy định tại Điều 5"
SELF_EXC = f"Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100, trừ {COND}."
REPEAL_EXC = f"Bãi bỏ Nghị định số {OLD}, trừ {COND}."
SUSP_OPEN = f"Quyết định số {ADMIN} ngưng hiệu lực khoản 2 Điều 2 Nghị định số {NUM} từ ngày 01 tháng 6 năm 2099."
SUSP_DATED = (
    f"Quyết định số {ADMIN} ngưng hiệu lực khoản 2 Điều 2 Nghị định số {NUM} "
    "từ ngày 01 tháng 6 năm 2099 đến hết ngày 31 tháng 12 năm 2099."
)


def _human(checked_at: str = "2099-05-30", evidence: str | None = None) -> dict:
    out = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": checked_at}
    if evidence is not None:
        out["evidence"] = evidence
    return out


class SchemaTests(unittest.TestCase):
    def test_relation_suspends_and_exceptions(self):
        old_rel = fm.relation()
        self.assertEqual(validate("relation.schema.json", old_rel), [])
        susp_link = {
            "relation_id": "a" * 16, "type": "suspends", "source_doc_id": ADMIN_DOC, "source_locator": None,
            "target_doc_id": DOC, "target_locator": "d2k2", "effective_from": "2099-06-01",
            "effective_to": "2099-12-31", "provenance": _human(evidence=SUSP_DATED),
        }
        self.assertEqual(validate("relation.schema.json", susp_link), [])
        self.assertEqual(validate("relation.schema.json", susp_link | {"effective_to": None}), [])
        self.assertTrue(validate("relation.schema.json", susp_link | {"effective_from": None}))
        self.assertTrue(validate("relation.schema.json", old_rel | {"effective_to": "2099-12-31"}))

        exc = {"locators": ["d5"], "condition": COND, "until": "2100-06-30",
               "provenance": fm._quote(REPEAL_EXC, "a.docx")}
        rep = fm.relation(type="repeals", target_locator=None,
                          exceptions=[exc, {**exc, "locators": None, "until": None}])
        self.assertEqual(validate("relation.schema.json", rep), [])
        self.assertTrue(validate("relation.schema.json", fm.relation(type="amends", exceptions=[exc])))

    def test_meta_and_chunk_schemas(self):
        old_meta = fm.document_meta()
        self.assertEqual(validate("document-meta.schema.json", old_meta), [])
        meta_null = fm.document_meta(status_checked_at=None, expiry_exceptions=[{
            "locators": None, "condition": COND, "until": None, "provenance": fm._quote(SELF_EXC, "a.docx")}])
        self.assertEqual(validate("document-meta.schema.json", meta_null), [])

        chunk = {
            "chunk_id": f"{DOC}#d1", "doc_id": DOC, "content": "Nội dung mẫu.", "char_start": 0, "char_end": 13,
            "valid_from": "2099-03-01", "valid_to": None, "has_table": False, "groups": ["*"], "domain": "chung",
            "content_hash": "0" * 64, "text_source": "docx", "parser_version": "p-1", "chunk_method": "structure",
        }
        self.assertEqual(validate("chunk.schema.json", chunk), [])
        self.assertEqual(validate("chunk.schema.json", chunk | {"effect_refs": []}), [])
        self.assertEqual(validate("chunk.schema.json", chunk | {"effect_refs": ["a" * 16]}), [])
        self.assertTrue(validate("chunk.schema.json", chunk | {"effect_refs": ["bad"]}))


class SuspensionB5Tests(b5.DataCase):
    def _setup_conflict(self) -> None:
        body = "Điều 1. Phạm vi\nNội dung.\nĐiều 2. Hiệu lực\n1. Mục 1.\n2. Mục 2.\n" + f.EFFECT
        self.item(body=body, check=False)
        path = self.folder("LD-01") / "proposed.meta.json"
        rec = json.loads(path.read_text(encoding="utf-8"))
        rec["conflicts"] = [{"field": "suspends", "detail": "Ngưng khoản 2 Điều 2", "evidence": [f.quote(f.EFFECT)]}]
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        self.b4()

    def test_suspends_with_and_without_end_date_by_link_and_reapprove_keeps_it(self):
        for quote_text, end_date in ((SUSP_OPEN, None), (SUSP_DATED, "2099-12-31")):
            with self.subTest(end_date=end_date):
                self.setUp()
                self._setup_conflict()
                rel = {
                    "type": "suspends", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": DOC,
                    "target_locator": "d2k2", "effective_from": "2099-06-01", "effective_to": end_date,
                    "provenance": _human(evidence=quote_text),
                }
                self.review(decisions=[ACCEPT_STATUS], add_relations=[rel])
                self.assertTrue(self.approve().changed)
                [stored] = self.lines("relations.jsonl")
                self.assertEqual((stored["type"], stored["source_doc_id"], stored["target_locator"],
                                  stored["effective_from"], stored["effective_to"]),
                                 ("suspends", ADMIN_DOC, "d2k2", "2099-06-01", end_date))
                self.assertNotIn("evidence_file", stored["provenance"])
                meta = self.meta()
                self.assertEqual((meta["valid_from"], meta["valid_to"], meta["status"]),
                                 ("2099-05-01", None, "con_hieu_luc"))
                self.assertEqual(self.catalog()["status"], "con_hieu_luc")
                self.assertTrue(render_report(self.report()))

                # Re-approve with updated content: link-recorded suspends is kept.
                body = "Điều 1. Phạm vi\nNội dung mới.\nĐiều 2. Hiệu lực\n1. Mục 1.\n2. Mục 2.\n" + f.EFFECT
                self.item(body=body, content=b"updated docx", row={"download_status": "da_duyet"})
                self.approved(decisions=[ACCEPT_STATUS, {"key": DOC, "action": "accept"}])
                self.assertEqual([r["relation_id"] for r in self.lines("relations.jsonl")], [stored["relation_id"]])

    def test_saved_page_suspension_settled_only_by_add_relations(self):
        html = "<html><body><p>Tình trạng hiệu lực: Ngưng hiệu lực một phần</p></body></html>"
        self.item(snapshots={PAGE: html})
        rel = {
            "type": "suspends", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": DOC,
            "target_locator": None, "effective_from": "2099-06-01", "effective_to": None,
            "provenance": _human(evidence=SUSP_OPEN),
        }
        for action in ("accept", "drop", "override"):
            extra = ({"value": "con_hieu_luc", "provenance": b5.human(), "note": "n"}
                     if action == "override" else {"note": "n"})
            self.review(decisions=[{"key": "status", "action": action, **extra}], add_relations=[rel])
            self.refused(SUSP)
        self.review(decisions=[], add_relations=[rel])
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.meta()["status"], "con_hieu_luc")
        self.assertEqual(self.meta()["status_checked_at"], "2099-05-30")

    def test_effective_to_from_other_document(self):
        self.item("LD-01", NUM)
        end_proof = _human(
            "2099-06-01",
            evidence=f"Tiếp tục có hiệu lực Nghị định số {NUM} kể từ ngày 01 tháng 01 năm 2100.",
        )
        rel = {
            "type": "suspends", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": DOC,
            "target_locator": None, "effective_from": "2099-06-01", "effective_to": "2099-12-31",
            "provenance": _human(evidence=SUSP_OPEN), "effective_to_provenance": end_proof,
        }
        self.review("LD-01", decisions=[ACCEPT_STATUS], add_relations=[rel])
        self.assertTrue(self.approve("LD-01").changed)
        [stored] = self.lines("relations.jsonl")
        self.assertEqual(stored["effective_to"], "2099-12-31")
        self.assertEqual(stored["effective_to_provenance"], end_proof)


class ExceptionB5Tests(b5.DataCase):
    def test_override_existing_relation_adds_exceptions_and_keeps_old_provenance(self):
        self.item(extra=(REPEAL_EXC,), lines=(b5.relation("repeals", NUM, REPEAL_EXC, NUM,
                                                           source_locator="d2", target_doc_id=OLD_DOC),))
        self.review(decisions=[ACCEPT_STATUS, {"key": "d2", "action": "accept", "note": COND}])
        self.refused("d2")

        rel_key = f"repeals|{DOC}#d2|{OLD_DOC}#"
        self.review(decisions=[ACCEPT_STATUS, {
            "key": rel_key, "action": "override",
            "value": {"exceptions": [{"locators": ["d5"], "condition": COND, "until": None}]},
            "provenance": b5.quote(REPEAL_EXC, NUM, "file_text"),
        }])
        self.assertTrue(self.approve().changed)
        [saved] = self.lines("relations.jsonl")
        self.assertEqual(saved["provenance"]["method"], "agent")
        self.assertEqual(saved["exceptions"][0]["condition"], COND)
        self.assertEqual(saved["exceptions"][0]["provenance"]["method"], "file_text")

        # Drop with note also settles expiry_with_exception without adding exceptions; until checks match/mismatch.
        self.setUp()
        self.item("LD-02", OLD, effect="Nghị định này có hiệu lực kể từ ngày 01 tháng 01 năm 2090.", day="2090-01-01")
        self.approved("LD-02")
        until_sent = f"Bãi bỏ Nghị định số {OLD}, trừ Điều 5 tiếp tục áp dụng đến hết ngày 31/12/2099."
        self.item(extra=(until_sent,), lines=(b5.relation(
            "repeals", NUM, until_sent, NUM, source_locator="d2", target_doc_id=OLD_DOC),))
        rel_key = f"repeals|{DOC}#d2|{OLD_DOC}#"
        bad_until = {
            "key": rel_key, "action": "override",
            "value": {"exceptions": [{"locators": None, "condition": "trừ Điều 5 tiếp tục áp dụng",
                                      "until": "2099-12-30"}]},
            "provenance": b5.quote(until_sent, NUM, "file_text"),
        }
        self.review(decisions=[ACCEPT_STATUS, bad_until])
        self.refused("value_mismatch")
        good_until = {**bad_until, "value": {"exceptions": [
            {"locators": None, "condition": "trừ Điều 5 tiếp tục áp dụng", "until": "2099-12-31"}]}}
        self.review(decisions=[ACCEPT_STATUS, good_until])
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.lines("relations.jsonl")[0]["exceptions"][0]["until"], "2099-12-31")

        self.setUp()
        self.item(extra=(REPEAL_EXC,), lines=(b5.relation("repeals", NUM, REPEAL_EXC, NUM,
                                                           source_locator="d2", target_doc_id=OLD_DOC),))
        self.review(decisions=[ACCEPT_STATUS, {"key": "d2", "action": "drop", "note": "không coi là ngoại lệ"}])
        self.assertTrue(self.approve().changed)

    def test_self_expiry_exceptions_via_override_and_b3_and_verbatim_check(self):
        body = "Điều 1. Phạm vi\nNội dung.\nĐiều 2. Hiệu lực\n" + SELF_EXC + "\nĐiều 5. Chuyển tiếp\nNội dung."
        self.item(body=body)
        bad_cond = {"key": "d2", "action": "override",
                    "value": {"locators": ["d5"], "condition": "tóm tắt", "until": None},
                    "provenance": b5.quote(SELF_EXC, NUM, "file_text")}
        self.review(decisions=[ACCEPT_STATUS, bad_cond, {
            "key": "valid_to", "action": "override", "value": "2100-02-28",
            "provenance": b5.quote(SELF_EXC, NUM, "file_text")}])
        self.refused("condition|nguyên văn")

        good_cond = {**bad_cond, "value": {"locators": ["d5"], "condition": COND, "until": None}}
        self.review(decisions=[ACCEPT_STATUS, good_cond, {
            "key": "valid_to", "action": "override", "value": "2100-02-28",
            "provenance": b5.quote(SELF_EXC, NUM, "file_text")}])
        self.assertTrue(self.approve().changed)
        meta = self.meta()
        self.assertEqual(meta["valid_to"], "2100-02-28")
        self.assertEqual(meta["expiry_exceptions"][0]["locators"], ["d5"])

        # Proposed by B3 directly settles expiry_with_exception without blocking.
        self.setUp()
        self.item(body=body, proposed={
            "valid_to": {"value": "2100-02-28", "provenance": b5.quote(SELF_EXC, NUM)},
            "expiry_exceptions": {"value": [{"locators": ["d5"], "condition": COND, "until": None,
                                             "provenance": b5.quote(SELF_EXC, NUM)}]},
        })
        self.assertFalse(any(i["code"] == EXC for i in self.report()["items"]))
        self.assertTrue(self.approved().changed)


class StatusCheckedAtTests(b5.DataCase):
    def test_b4_and_b5_unchecked_is_null_not_retrieved_at_or_today(self):
        self.item(row={"status": "chua_xac_dinh"})
        self.assertIsNone(self.report()["merged_meta"]["status_checked_at"])
        self.approved(decisions=[])
        self.assertIsNone(self.meta()["status_checked_at"])

    def test_b5_uses_checked_at_or_snapshot_date_whichever_is_later(self):
        self.item()
        self.approved(decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-20")}])
        self.assertEqual(self.meta()["status_checked_at"], "2099-05-20")

        # Snapshot date later than link checked_at wins.
        inputs = f.inputs(snapshots={PAGE: "<html></html>"}, snapshot_dates={PAGE: "2099-05-25"})
        report = build_report(inputs)
        self.assertEqual(report["merged_meta"]["status_checked_at"], "2099-05-25")

    def test_b5_store_affected_does_not_overwrite_with_approval_date(self):
        self.item("LD-01", NUM)
        self.approved("LD-01", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-20")}])
        self.newer()
        self.approved("LD-02", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-29")}])
        old = self.meta(DOC)
        self.assertEqual(old["status"], "het_hieu_luc_toan_bo")
        self.assertEqual(old["status_checked_at"], "2099-05-20")


if __name__ == "__main__":
    unittest.main()
