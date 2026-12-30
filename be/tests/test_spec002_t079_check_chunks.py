"""Kiểm thử độc lập T079 cấp chunk: effect_refs, ranh giới Khoản/điểm, VBHN, cảnh báo vị trí."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC = "01_2099_ND-CP"
_AMEND = "02_2099_ND-CP"
_VBHN = "03_2099_VBHN-BXX"
_ADMIN = "12_2099_QD-TTG"
_APP = "01_2099_ND-CP__pl01"
_BASE = "2099-03-01"
_TXT = "Quy định mẫu tự đặt ra để kiểm thử độc lập, không lấy từ văn bản thật."
_R_SUSP = "a" * 16
_R_REP = "b" * 16
_R_AMD = "c" * 16


def _susp(target_doc: str = _DOC, locator: str | None = None, end: str | None = "2099-12-31",
          rel_id: str = _R_SUSP) -> dict:
    return {
        "relation_id": rel_id, "type": "suspends", "source_doc_id": _ADMIN, "source_locator": None,
        "target_doc_id": target_doc, "target_locator": locator, "effective_from": "2099-06-01",
        "effective_to": end,
        "provenance": {"method": "human", "evidence": f"Ngưng {target_doc}", "source_url": "https://vbpl.vn/x",
                       "checked_at": "2099-05-30"},
    }


def _non_size(warnings: list[dict]) -> list[dict]:
    return [w for w in warnings if w["code"] != "chunk_below_min"]


class CheckChunksT079Tests(BuildCase):
    def by_loc(self, result, doc_id: str = _DOC) -> dict[str, dict]:
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"].split("#")[1]: c for c in result.chunks if c["doc_id"] == doc_id}

    def test_short_article_suspends_one_clause_keeps_neighbour_range_and_dates(self):
        data = docx(
            "Điều 1. Phạm vi mẫu", _TXT,
            "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}", f"4. {_TXT}",
        )
        plain = self.build(self.add(_DOC, data))
        self.assertEqual(sorted(self.by_loc(plain)), ["d1", "d2"])

        res = self.build(self.add(_DOC, data), relations=[_susp(locator="d2k3")])
        self.assertEqual((res.blocked, _non_size(res.warnings)), ([], []))
        chunks = self.by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1-k2", "d2k3", "d2k4"])
        self.assertEqual(chunks["d2k3"]["effect_refs"], [_R_SUSP])
        for loc in ("d1", "d2k1-k2", "d2k4"):
            self.assertEqual(chunks[loc]["effect_refs"], [])
        for chunk in chunks.values():
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, None))

    def test_suspends_single_point_marks_clause_without_splitting_into_points(self):
        data = docx(
            "Điều 1. Phạm vi mẫu", _TXT,
            "Điều 2. Quy tắc mẫu", f"1. {_TXT}", "2. Các trường hợp mẫu:", f"a) {_TXT}", f"b) {_TXT}", f"3. {_TXT}",
        )
        res = self.build(self.add(_DOC, data), relations=[_susp(locator="d2k2pa")])
        self.assertEqual((res.blocked, _non_size(res.warnings)), ([], []))
        chunks = self.by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual(chunks["d2k2"]["effect_refs"], [_R_SUSP])
        for loc in ("d1", "d2k1", "d2k3"):
            self.assertEqual(chunks[loc]["effect_refs"], [])
        for chunk in chunks.values():
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, None))

    def test_suspends_whole_doc_and_exceptions_include_appendix_and_preserve_dates(self):
        data = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}")
        rep_plain = fm.relation(_R_REP, type="repeals", target_locator=None, effective_from="2099-09-01")
        without = self.build(self.add(_DOC, data), self.appendix(_APP), relations=[rep_plain])
        dates_without = {k: (c["valid_from"], c["valid_to"]) for k, c in self.by_loc(without).items()}

        exc = {"locators": None, "condition": "hợp đồng đang thực hiện", "until": "2100-06-30",
               "provenance": fm._quote("trừ hợp đồng đang thực hiện", "02.docx")}
        rep_exc = fm.relation(_R_REP, type="repeals", target_locator=None, effective_from="2099-09-01",
                              exceptions=[exc])
        with_both = self.build(self.add(_DOC, data), self.appendix(_APP), relations=[_susp(locator=None), rep_exc])
        chunks = self.by_loc(with_both)
        self.assertEqual(sorted(chunks), ["d1", "d2", "pl01"])
        self.assertEqual({k: (c["valid_from"], c["valid_to"]) for k, c in chunks.items()}, dates_without)
        for chunk in chunks.values():
            self.assertEqual(chunk["effect_refs"], [_R_SUSP, _R_REP])

    def test_vbhn_of_suspended_document_inherits_effect_refs_with_and_without_dedupe(self):
        body = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}")
        amd = fm.relation(_R_AMD, type="amends", source_doc_id=_AMEND, target_doc_id=_DOC,
                          target_locator="d2k1", effective_from="2099-07-01")
        orig = self.add(_DOC, body, issued_date="2099-01-01")
        vbhn = self.add(_VBHN, body, doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                        consolidated_through=[_AMEND], issued_date="2099-08-01",
                        provenance={**fm.document_meta(_VBHN)["provenance"],
                                    "consolidates": fm._quote(_DOC, "v.docx"),
                                    "consolidated_through": fm._quote(_AMEND, "v.docx")})
        res = self.build(orig, vbhn, relations=[amd, _susp(target_doc=_DOC, locator="d2k2")])
        self.assertEqual(res.blocked, [])
        orig_chunks, vbhn_chunks = self.by_loc(res, _DOC), self.by_loc(res, _VBHN)
        self.assertEqual(orig_chunks["d2k2"]["effect_refs"], [_R_SUSP])
        self.assertEqual(vbhn_chunks["d2k2"]["effect_refs"], [_R_SUSP])
        self.assertEqual((vbhn_chunks["d2k1"]["valid_from"], vbhn_chunks["d2k1"]["effect_refs"]), ("2099-07-01", []))
        self.assertEqual((vbhn_chunks["d2k2"]["valid_from"], vbhn_chunks["d2k2"]["valid_to"]), (_BASE, None))
        self.assertEqual((orig_chunks["d2k1"]["valid_to"], orig_chunks["d2k2"]["valid_to"]), ("2099-06-30", None))

        self.real_dedupe = True
        self.setUp()
        orig2 = self.add(_DOC, body, issued_date="2099-01-01")
        vbhn2 = self.add(_VBHN, body, doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                         consolidated_through=[_AMEND], issued_date="2099-08-01",
                         provenance={**fm.document_meta(_VBHN)["provenance"],
                                     "consolidates": fm._quote(_DOC, "v.docx"),
                                     "consolidated_through": fm._quote(_AMEND, "v.docx")})
        deduped = self.build(orig2, vbhn2, relations=[amd, _susp(target_doc=_DOC, locator=None)])
        kept_vbhn = self.by_loc(deduped, _VBHN)
        self.assertEqual(sorted(kept_vbhn), ["d1", "d2k1", "d2k2-k3"])
        for chunk in kept_vbhn.values():
            self.assertEqual(chunk["effect_refs"], [_R_SUSP])

    def test_missing_article_or_clause_in_suspends_emits_warning(self):
        data = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}")
        for loc in ("d99", "d2k9"):
            with self.subTest(loc=loc):
                res = self.build(self.add(_DOC, data), relations=[_susp(locator=loc)])
                self.assertEqual([(w["code"], w["detail"], w["doc_id"]) for w in _non_size(res.warnings)],
                                 [("relation_target_not_found", _R_SUSP, _DOC)])
                for chunk in self.by_loc(res).values():
                    self.assertEqual(chunk["effect_refs"], [])

    def test_missing_point_in_suspends_must_emit_warning(self):
        data = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Quy tắc mẫu", f"1. {_TXT}",
                    "2. Khoản hai:", f"a) {_TXT}", f"b) {_TXT}")
        res = self.build(self.add(_DOC, data), relations=[_susp(locator="d2k2pz")])
        self.assertTrue(any(w["code"] == "relation_target_not_found" for w in _non_size(res.warnings)))

    def test_missing_locator_in_relation_exceptions_must_emit_warning(self):
        data = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Đối tượng mẫu", _TXT)
        exc = {"locators": ["d99"], "condition": "trường hợp chuyển tiếp", "until": None,
               "provenance": fm._quote("trừ Điều 99 trường hợp chuyển tiếp", "02.docx")}
        rep = fm.relation(_R_REP, type="repeals", target_locator=None, effective_from="2099-09-01", exceptions=[exc])
        res = self.build(self.add(_DOC, data), relations=[rep])
        self.assertTrue(_non_size(res.warnings))

    def test_document_without_suspends_or_exceptions_only_adds_empty_effect_refs(self):
        data = docx("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}")
        eff_exc = [{"locators": ["d1"], "valid_from": "2099-05-01",
                    "provenance": fm._quote("Điều 1 từ 01/5/2099", "01.docx")}]
        amd = fm.relation(_R_AMD, type="amends", target_locator="d2k2", effective_from="2099-08-01")
        res = self.build(self.add(_DOC, data, effective_exceptions=eff_exc), relations=[amd])
        self.assertEqual((res.blocked, _non_size(res.warnings)), ([], []))
        chunks = self.by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2"])
        self.assertEqual((chunks["d1"]["valid_from"], chunks["d1"]["valid_to"]), ("2099-05-01", None))
        self.assertEqual((chunks["d2k2"]["valid_to"], chunks["d2k2"]["amended_by_ref"]), ("2099-07-31", [_R_AMD]))
        for chunk in chunks.values():
            self.assertEqual(chunk["effect_refs"], [])


if __name__ == "__main__":
    unittest.main()
