"""T085b chunk and IngestReport tests: FR-041 (items 2-6), R12, R26, data-model §6 and §9."""

from __future__ import annotations

import json
import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_build, v2_report
from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_LAW_A = "10_2095_QH21"
_LAW_B = "11_2096_QH21"
_LAW_C = "12_2097_QH21"
_GUIDE = "06_2099_ND-CP"
_GUIDE_VBHN = "07_VBHN-VPQH"
_CIRC = "08_2099_TT-BLDTBXH"
_OTHER = "99_2099_ND-CP"
_ADMIN = "15_2099_QD-TTG"

_R1, _R2, _R3, _R4 = "1" * 16, "2" * 16, "3" * 16, "4" * 16
_G1, _G2, _G3 = "a" * 16, "b" * 16, "c" * 16

_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử hướng dẫn thi hành."
_LAW_LINES = ("Điều 54. Quy định năm tư", f"1. {_TXT}", f"2. {_TXT}", "Điều 55. Quy định năm lăm", _TXT)
_GUIDE_LINES = ("Điều 1. Phạm vi mẫu", _TXT, "Điều 2. Hướng dẫn chi tiết", f"1. {_TXT}", f"2. {_TXT}",
                "Điều 3. Nội dung khác", _TXT)
_CIRC_LINES = ("Điều 1. Hướng dẫn thông tư", _TXT, "Điều 2. Quy định thêm", _TXT)


def _quote(text: str = "Điều khoản giả lập", file_name: str = "a.docx") -> dict:
    return {"method": "file_text", "evidence": text, "evidence_file": file_name}


def _guide_rel(rel_id: str, src: str, tgt: str, src_loc: str | None = None,
               tgt_loc: str | None = None, unaffected_by: list[dict] | None = None) -> dict:
    out = {"relation_id": rel_id, "type": "guides", "source_doc_id": src, "source_locator": src_loc,
           "target_doc_id": tgt, "target_locator": tgt_loc, "effective_from": None,
           "provenance": _quote(f"Hướng dẫn {tgt}", f"{src}.docx")}
    return out if unaffected_by is None else {**out, "unaffected_by": unaffected_by}


def _dec_rel(rel_id: str, rtype: str, target: str, resolves: dict, *, target_loc: str | None = None,
             effective_from: str | None = None, effective_to: str | None = None, src: str = _ADMIN) -> dict:
    out = {"relation_id": rel_id, "type": rtype, "source_doc_id": src, "source_locator": None,
           "target_doc_id": target, "target_locator": target_loc, "effective_from": effective_from,
           "resolves": resolves, "provenance": {"method": "human", "source_url": "https://vbpl.vn/x",
                                                "checked_at": "2099-05-30", "evidence": f"Quyết định {target}"}}
    return out if effective_to is None else {**out, "effective_to": effective_to}


class GuidanceChunkCase(BuildCase):
    def _doc(self, doc_id: str, lines: tuple[str, ...] = _GUIDE_LINES, *, valid_from: str = "2095-06-01",
             issued_date: str = "2095-05-01", valid_to: str | None = None, **changes) -> dict:
        doc = self.add(doc_id, docx(*lines), valid_from=valid_from, issued_date=issued_date,
                       valid_to=valid_to, **changes)
        if valid_to is not None:
            doc["provenance"]["valid_to"] = doc["provenance"]["valid_from"]
        return doc

    def _by_loc(self, result, doc_id: str = _GUIDE) -> dict[str, dict]:
        self.assertEqual(result.blocked_lines, [])
        self.assertEqual(result.blocked, [])
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"].split("#")[1]: c for c in result.chunks if c["doc_id"] == doc_id}

    def _report(self, *records, relations=(), as_of: date = date(2099, 1, 1)) -> tuple[v2_build.BuildResult, dict]:
        res = self.build(*records, relations=relations)
        raw = (json.dumps(res.chunks, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
        self.out.write_bytes(raw)
        rep = v2_report.build_report(res, catalog=[], as_of=as_of, chunks_sha256="0", options=v2_report.Options())
        return res, rep


class TriggerAndMatchingTests(GuidanceChunkCase):
    def test_same_article_different_clause_triggers_and_valid_to_unchanged(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        law_b = self._doc(_LAW_B, _LAW_LINES, doc_type="luat", valid_from="2097-03-01")
        guide = self._doc(_GUIDE)
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54k2")
        amd = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                          target_locator="d54k1", effective_from="2097-03-01")
        res, rep = self._report(law_a, law_b, guide, relations=[g_rel, amd], as_of=date(2097, 2, 1))
        chunks = self._by_loc(res)
        self.assertEqual(chunks["d2"]["guidance_pending"], {"from": "2097-03-01", "guides": _G1, "change": _R1})
        for loc in ("d1", "d3"):
            self.assertNotIn("guidance_pending", chunks[loc])
        for chunk in chunks.values():
            self.assertIsNone(chunk["valid_to"])
        self.assertEqual(rep["guidance_pending"], [{
            "doc_id": _GUIDE, "locator": "d2", "guides": _G1, "change": _R1,
            "from": "2097-03-01", "days_remaining": 28,
        }])

    def test_different_article_does_not_trigger(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        amd = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                          target_locator="d55", effective_from="2097-03-01")
        res, rep = self._report(law_a, guide, relations=[g_rel, amd])
        for chunk in self._by_loc(res).values():
            self.assertNotIn("guidance_pending", chunk)
        self.assertEqual(rep["guidance_pending"], [])

    def test_partial_and_supplements_do_not_trigger_only_count_separately(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g1 = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d3", "d55")
        part = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                           target_locator="d54", effective_from="2097-03-01", partial=True)
        supp = fm.relation(_R2, type="supplements", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                           target_locator="d55", effective_from="2097-03-01")
        res, rep = self._report(law_a, guide, relations=[g1, g2, part, supp])
        for chunk in self._by_loc(res).values():
            self.assertNotIn("guidance_pending", chunk)
        self.assertEqual(rep["guidance_pending"], [])
        self.assertEqual(rep["guidance_minor_changes_count"], 2)

    def test_whole_law_replaces_and_unlisted_articles(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g_whole = _guide_rel(_G1, _GUIDE, _LAW_A, None, None)
        g_d2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d2", "d54")
        amd_d54 = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                              target_locator="d54", effective_from="2097-03-01")
        res1, rep1 = self._report(law_a, guide, relations=[g_whole, g_d2, amd_d54])
        chunks1 = self._by_loc(res1)
        self.assertIn("guidance_pending", chunks1["d2"])
        self.assertNotIn("guidance_pending", chunks1["d1"])
        self.assertNotIn("guidance_pending", chunks1["d3"])
        self.assertEqual([(x["locator"], x["guides"]) for x in rep1["guidance_pending"]], [("d2", _G2)])

        rep_all = fm.relation(_R2, type="replaces", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                              target_locator=None, effective_from="2097-03-01")
        res2, rep2 = self._report(law_a, guide, relations=[g_whole, g_d2, rep_all])
        chunks2 = self._by_loc(res2)
        for loc in ("d1", "d2", "d3"):
            self.assertEqual(chunks2[loc]["guidance_pending"]["from"], "2097-03-01")
            self.assertIsNone(chunks2[loc]["valid_to"])
        self.assertEqual(chunks2["d2"]["guidance_pending"]["guides"], _G2)
        self.assertEqual(chunks2["d3"]["guidance_pending"]["guides"], _G1)
        self.assertEqual([x["locator"] for x in rep2["guidance_pending"]], ["d1", "d2", "d3"])

    def test_whole_doc_guides_alone_triggers_on_article_change(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g_whole = _guide_rel(_G1, _GUIDE, _LAW_A, None, None)
        amd_d54 = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                              target_locator="d54", effective_from="2097-03-01")
        res, rep = self._report(law_a, guide, relations=[g_whole, amd_d54])
        for loc in ("d1", "d2", "d3"):
            self.assertEqual(self._by_loc(res)[loc]["guidance_pending"]["guides"], _G1)
        self.assertEqual([x["locator"] for x in rep["guidance_pending"]], ["d1", "d2", "d3"])

    def test_guided_law_self_expiry_and_rescheduled_expiry_and_part_expiry(self):
        law_self = self._doc(_LAW_A, _LAW_LINES, doc_type="luat", valid_to="2097-02-28")
        guide = self._doc(_GUIDE)
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        res, rep = self._report(law_self, guide, relations=[g_rel])
        self.assertEqual(self._by_loc(res)["d2"]["guidance_pending"],
                         {"from": "2097-03-01", "guides": _G1, "change": None})
        self.assertIsNone(rep["guidance_pending"][0]["change"])

        resched = {"relation_id": _R2, "type": "reschedules", "source_doc_id": _ADMIN, "source_locator": None,
                   "target_doc_id": _LAW_A, "target_locator": None, "effective_from": "2097-01-01",
                   "new_valid_from": None, "new_valid_to": "2098-06-30", "provenance": _quote("Kéo dài", "a.docx")}
        res2, _ = self._report(law_self, guide, relations=[g_rel, resched])
        self.assertEqual(self._by_loc(res2)["d2"]["guidance_pending"]["from"], "2098-07-01")

        law_part = self._doc(_LAW_A, _LAW_LINES, doc_type="luat", effective_exceptions=[
            {"locators": ["d54k1"], "valid_from": "2095-06-01", "valid_to": "2097-02-28", "provenance": _quote()}])
        g_d3 = _guide_rel(_G2, _GUIDE, _LAW_A, "d3", "d55")
        res3, _ = self._report(law_part, guide, relations=[g_rel, g_d3])
        chunks3 = self._by_loc(res3)
        self.assertEqual(chunks3["d2"]["guidance_pending"], {"from": "2097-03-01", "guides": _G1, "change": None})
        self.assertNotIn("guidance_pending", chunks3["d3"])

    def test_guided_law_only_vbhn_in_store_and_guiding_doc_is_vbhn(self):
        law_vbhn = self._doc("04_VBHN-VPQH", _LAW_LINES, doc_type="vbhn", is_consolidated=True, consolidates=_LAW_A,
                             consolidated_through=[_OTHER],
                             provenance={**fm.document_meta("04_VBHN-VPQH")["provenance"],
                                         "consolidates": _quote(_LAW_A), "consolidated_through": _quote(_OTHER)})
        guide_vbhn = self._doc(_GUIDE_VBHN, _GUIDE_LINES, doc_type="vbhn", is_consolidated=True,
                               consolidates=_GUIDE, consolidated_through=[_OTHER],
                               provenance={**fm.document_meta(_GUIDE_VBHN)["provenance"],
                                           "consolidates": _quote(_GUIDE),
                                           "consolidated_through": _quote(_OTHER)})
        g_from_orig = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g_from_vbhn = _guide_rel(_G2, _GUIDE_VBHN, _LAW_A, "d3", "d55")
        amd = fm.relation(_R1, type="amends", source_doc_id=_LAW_C, target_doc_id=_LAW_A,
                          target_locator="d54", effective_from="2097-03-01")
        rep_55 = fm.relation(_R2, type="replaces", source_doc_id=_LAW_C, target_doc_id=_LAW_A,
                             target_locator="d55", effective_from="2097-04-01")
        res, _ = self._report(law_vbhn, guide_vbhn, relations=[g_from_orig, g_from_vbhn, amd, rep_55])
        chunks = self._by_loc(res, _GUIDE_VBHN)
        self.assertEqual(chunks["d2"]["guidance_pending"], {"from": "2097-03-01", "guides": _G1, "change": _R1})
        self.assertEqual(chunks["d3"]["guidance_pending"], {"from": "2097-04-01", "guides": _G2, "change": _R2})


class ChainAndDecisionTests(GuidanceChunkCase):
    def test_chain_law_decree_circular_pending_and_ended_and_cycle(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        decree = self._doc(_GUIDE)
        circ = self._doc(_CIRC, _CIRC_LINES, doc_type="thong_tu")
        g_dec = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g_circ = _guide_rel(_G2, _CIRC, _GUIDE, "d1", "d2")
        amd = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                          target_locator="d54", effective_from="2097-03-01")

        res, rep = self._report(law_a, decree, circ, relations=[g_dec, g_circ, amd])
        self.assertEqual(self._by_loc(res, _CIRC)["d1"]["guidance_pending"],
                         {"from": "2097-03-01", "guides": _G2, "change": _R1})
        self.assertNotIn("guidance_pending", self._by_loc(res, _CIRC)["d2"])
        self.assertEqual({(x["doc_id"], x["locator"]) for x in rep["guidance_pending"]},
                         {(_GUIDE, "d2"), (_CIRC, "d1")})

        end_dec = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": _R1, "from": "2097-03-01"},
                           target_loc="d2", effective_from="2097-03-01", src=_LAW_B)
        res2, rep2 = self._report(law_a, decree, circ, relations=[g_dec, g_circ, amd, end_dec])
        self.assertEqual(self._by_loc(res2, _GUIDE)["d2"]["valid_to"], "2097-02-28")
        self.assertNotIn("guidance_pending", self._by_loc(res2, _GUIDE)["d2"])
        self.assertEqual(self._by_loc(res2, _CIRC)["d1"]["guidance_pending"],
                         {"from": "2097-03-01", "guides": _G2, "change": _R2})
        self.assertEqual([(x["doc_id"], x["change"]) for x in rep2["guidance_pending"]], [(_CIRC, _R2)])

        cont_dec = _dec_rel(_R3, "continues", _GUIDE, {"change": _R1, "from": "2097-03-01"}, target_loc="d2")
        res3, _ = self._report(law_a, decree, circ, relations=[g_dec, g_circ, amd, cont_dec])
        self.assertNotIn("guidance_pending", self._by_loc(res3, _CIRC)["d1"])

        g_back = _guide_rel(_G3, _GUIDE, _CIRC, "d2", "d1")
        res4, _ = self._report(law_a, decree, circ, relations=[g_dec, g_circ, g_back, amd])
        self.assertEqual(self._by_loc(res4, _CIRC)["d1"]["guidance_pending"]["from"], "2097-03-01")

    def test_decisions_and_second_amendment_and_cross_doc_isolation(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        other = self._doc(_OTHER)
        g_rel = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        amd1 = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                           target_locator="d54", effective_from="2097-03-01")
        amd2 = fm.relation(_R2, type="amends", source_doc_id=_LAW_C, target_doc_id=_LAW_A,
                           target_locator="d54", effective_from="2098-01-01")

        wrong_doc = _dec_rel(_R3, "continues", _OTHER, {"change": _R1, "from": "2097-03-01"}, target_loc="d2")
        res_w, _ = self._report(law_a, guide, other, relations=[g_rel, amd1, wrong_doc])
        self.assertEqual(self._by_loc(res_w)["d2"]["guidance_pending"]["change"], _R1)

        cont1 = _dec_rel(_R3, "continues", _GUIDE, {"change": _R1, "from": "2097-03-01"}, target_loc="d2")
        res1, _ = self._report(law_a, guide, relations=[g_rel, amd1, amd2, cont1])
        self.assertEqual(self._by_loc(res1)["d2"]["guidance_pending"],
                         {"from": "2098-01-01", "guides": _G1, "change": _R2})
        self.assertIsNone(self._by_loc(res1)["d2"]["valid_to"])

        cont_end = _dec_rel(_R3, "continues", _GUIDE, {"change": _R1, "from": "2097-03-01"},
                            target_loc="d2", effective_to="2097-12-31")
        res_e, _ = self._report(law_a, guide, relations=[g_rel, amd1, cont_end])
        self.assertEqual(self._by_loc(res_e)["d2"]["valid_to"], "2097-12-31")
        self.assertNotIn("guidance_pending", self._by_loc(res_e)["d2"])

        g_unaff = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54", unaffected_by=[
            {"resolves": {"change": _R1, "from": "2097-03-01"}, "note": "không chạm", "checked_at": "2097-02-01"}])
        res_u, _ = self._report(law_a, guide, relations=[g_unaff, amd1, amd2])
        self.assertEqual(self._by_loc(res_u)["d2"]["guidance_pending"]["change"], _R2)

    def test_guiding_expired_before_d_excluded_and_after_d_kept(self):
        law_a = self._doc(_LAW_A, _LAW_LINES, doc_type="luat")
        guide = self._doc(_GUIDE)
        g1 = _guide_rel(_G1, _GUIDE, _LAW_A, "d2", "d54")
        g2 = _guide_rel(_G2, _GUIDE, _LAW_A, "d3", "d55")
        amd54 = fm.relation(_R1, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                            target_locator="d54", effective_from="2097-03-01")
        amd55 = fm.relation(_R2, type="amends", source_doc_id=_LAW_B, target_doc_id=_LAW_A,
                            target_locator="d55", effective_from="2097-03-01")
        rep_before = fm.relation(_R3, type="repeals", source_doc_id=_OTHER, target_doc_id=_GUIDE,
                                 target_locator="d2", effective_from="2097-03-01")
        rep_after = fm.relation(_R4, type="repeals", source_doc_id=_OTHER, target_doc_id=_GUIDE,
                                target_locator="d3", effective_from="2098-01-15")
        res, rep = self._report(law_a, guide, relations=[g1, g2, amd54, amd55, rep_before, rep_after])
        chunks = self._by_loc(res)
        self.assertEqual(chunks["d2"]["valid_to"], "2097-02-28")
        self.assertNotIn("guidance_pending", chunks["d2"])
        self.assertEqual(chunks["d3"]["valid_to"], "2098-01-14")
        self.assertEqual(chunks["d3"]["guidance_pending"], {"from": "2097-03-01", "guides": _G2, "change": _R2})
        self.assertEqual([x["locator"] for x in rep["guidance_pending"]], ["d3"])


if __name__ == "__main__":
    unittest.main()
