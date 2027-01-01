"""Ingestion v2 tests for T079: effect_refs and unchanged valid_from/valid_to/status."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC = "01_2099_ND-CP"
_ADMIN = "12_2099_QD-TTG"
_LAW = "02_2099_ND-CP"
_BASE = "2099-03-01"
_TEXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = (
    "Điều 1. Phạm vi mẫu", _TEXT,
    "Điều 2. Đối tượng mẫu", f"1. {_TEXT}", f"2. {_TEXT}", f"3. {_TEXT}",
)
_R_SUSP = "a" * 16
_R_REP = "b" * 16


class EffectRefsBuildTests(BuildCase):
    def base(self, **changes):
        return self.add(_DOC, docx(*_LINES), **changes)

    def by_loc(self, result, doc_id=_DOC) -> dict[str, dict]:
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"].split("#")[1]: c for c in result.chunks if c["doc_id"] == doc_id}

    def test_suspends_clause_splits_and_sets_effect_refs_without_changing_dates(self):
        rel = {
            "relation_id": _R_SUSP, "type": "suspends", "source_doc_id": _ADMIN, "source_locator": None,
            "target_doc_id": _DOC, "target_locator": "d2k2", "effective_from": "2099-06-01",
            "effective_to": "2099-12-31",
            "provenance": {"method": "human", "evidence": f"Ngưng k2 Điều 2 {_DOC}",
                           "source_url": "https://vbpl.vn/x", "checked_at": "2099-06-01"},
        }
        meta = self.base(status="con_hieu_luc", provenance={
            **fm.document_meta()["provenance"],
            "status": {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-03-01"},
        })
        result = self.build(meta, relations=[rel])
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        chunks = self.by_loc(result)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual(chunks["d2k2"]["effect_refs"], [_R_SUSP])
        for other in ("d1", "d2k1", "d2k3"):
            self.assertEqual(chunks[other]["effect_refs"], [])
        for chunk in chunks.values():
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, None))
            self.assertNotIn("amended_by_ref", chunk)

    def test_suspends_whole_doc_without_end_date_marks_all_chunks(self):
        rel = {
            "relation_id": _R_SUSP, "type": "suspends", "source_doc_id": _ADMIN, "source_locator": None,
            "target_doc_id": _DOC, "target_locator": None, "effective_from": "2099-06-01",
            "effective_to": None,
            "provenance": {"method": "human", "evidence": f"Ngưng {_DOC}",
                           "source_url": "https://vbpl.vn/x", "checked_at": "2099-06-01"},
        }
        result = self.build(self.base(), relations=[rel])
        chunks = self.by_loc(result)
        self.assertEqual(sorted(chunks), ["d1", "d2"])
        for chunk in chunks.values():
            self.assertEqual(chunk["effect_refs"], [_R_SUSP])
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, None))

    def test_repeal_exceptions_with_and_without_locators_keep_valid_to(self):
        exc_loc = {"locators": ["d2k2"], "condition": "trường hợp quy định tại khoản 2 Điều 2", "until": "2100-01-31",
                   "provenance": fm._quote("trừ khoản 2 Điều 2", "02.docx")}
        rep_loc = fm.relation(_R_REP, type="repeals", target_locator=None, effective_from="2099-09-01",
                              exceptions=[exc_loc])
        res = self.build(self.base(), relations=[rep_loc])
        chunks = self.by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual(chunks["d2k2"]["effect_refs"], [_R_REP])
        for other in ("d1", "d2k1", "d2k3"):
            self.assertEqual(chunks[other]["effect_refs"], [])
        for chunk in chunks.values():
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, "2099-08-31"))

        exc_all = {**exc_loc, "locators": None}
        rep_all = fm.relation(_R_REP, type="repeals", target_locator=None, effective_from="2099-09-01",
                              exceptions=[exc_all])
        res_all = self.build(self.base(), relations=[rep_all])
        for chunk in self.by_loc(res_all).values():
            self.assertEqual(chunk["effect_refs"], [_R_REP])
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, "2099-08-31"))

    def test_own_expiry_exceptions_leaves_valid_to_unchanged(self):
        meta = self.base(valid_to="2099-08-31", status="het_hieu_luc_toan_bo", expiry_exceptions=[{
            "locators": ["d2k2"], "condition": "trường hợp đang thực hiện", "until": None,
            "provenance": fm._quote("Nghị định này hết hiệu lực, trừ khoản 2 Điều 2", "01.docx")}])
        res = self.build(meta)
        for chunk in self.by_loc(res).values():
            self.assertEqual(chunk["valid_to"], "2099-08-31")
            self.assertEqual(chunk["effect_refs"], [])


if __name__ == "__main__":
    unittest.main()
