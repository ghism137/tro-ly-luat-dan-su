"""Regression & inverse tests for T085 fixes (spec 001 FR-037, spec 002 FR-041, R12, data-model §5, §6, §9)."""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_guidance import GUIDES_MISSING, GUIDES_UNLISTED
from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_docx import make_docx, paragraph
from tests.test_spec002_t085_check import (
    BODY, ENTRY, GUIDE_ID, GUIDE_NUM, KEY, LAW_A, LAW_A_ID, SCOPE, _continues, _guide_rel, _human, _override,
    two_changes,
)
from tests.test_spec002_t085_check_guidance import _AMEND, _CIRC, _CIRC_GUIDES, _D, _GUIDES, _Case, _rel
from tests.test_spec002_t085b_chunks import (
    _G1, _G2, _GUIDE, _GUIDE_LINES, _GUIDE_VBHN, _LAW_A, _LAW_B, _OTHER, _R1, _R2, _R3, _TXT, _dec_rel,
    _guide_rel as _chunk_guide_rel, _quote,
)
from tests import fixtures_manifest as fm

_SPLIT_GUIDE = (
    "Điều 1. Phạm vi mẫu", _TXT,
    "Điều 2. Hướng dẫn chi tiết", f"1. {_TXT * 45}", f"2. {_TXT * 45}",
    "Điều 3. Nội dung khác", _TXT,
)
_POINTS_GUIDE = (
    "Điều 1. Phạm vi mẫu", _TXT,
    "Điều 2. Hướng dẫn chi tiết", f"1. {_TXT}", f"a) {_TXT}", f"b) {_TXT}", f"2. {_TXT}",
    "Điều 3. Nội dung khác", _TXT,
)


class GuidanceChunkSuaTests(_Case):
    def test_1_ends_guidance_clause_and_continues_point_vs_clause_valid_to(self):
        law, guide = self._law(), self._doc(_GUIDE, _POINTS_GUIDE)
        end_k1 = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k1",
                          effective_from=_D, src=_LAW_B)
        chunks = self._chunks(law, guide, relations=[_GUIDES, _AMEND, end_k1])
        self.assertEqual(chunks["d2k1"]["valid_to"], "2097-02-28")
        self.assertEqual(chunks["d2k1"]["amended_by_ref"], [_R2])
        self.assertIsNone(chunks["d2k2"]["valid_to"])

        cont_pt = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D},
                           target_loc="d2k1pa", effective_to="2098-12-31")
        chunks_pt = self._chunks(law, guide, relations=[_GUIDES, _AMEND, cont_pt])
        self.assertIsNone(chunks_pt["d2k1"]["valid_to"])
        self.assertEqual(chunks_pt["d2k1"]["amended_by_ref"], [_R2])

        cont_k1 = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D},
                           target_loc="d2k1", effective_to="2098-12-31")
        chunks_k1 = self._chunks(law, guide, relations=[_GUIDES, _AMEND, cont_k1])
        self.assertEqual(chunks_k1["d2k1"]["valid_to"], "2098-12-31")

    def test_2_all_parts_required_partial_ignored_and_circular_propagation(self):
        law = self._law()
        guide_merged = self._doc(_GUIDE)
        c1 = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k1")
        c2 = _dec_rel(_R3, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k2")
        self.assertNotIn("guidance_pending",
                         self._chunks(law, guide_merged, relations=[_GUIDES, _AMEND, c1, c2])["d2"])
        self.assertIn("guidance_pending",
                      self._chunks(law, guide_merged, relations=[_GUIDES, _AMEND, c1 | {"partial": True}, c2])["d2"])
        self.assertNotIn("guidance_pending",
                         self._chunks(law, guide_merged, relations=[_GUIDES, _AMEND,
                                                                    _dec_rel(_R2, "continues", _GUIDE,
                                                                             {"change": _R1, "from": _D},
                                                                             target_loc="d2")])["d2"])

        guide_pts = self._doc(_GUIDE, _POINTS_GUIDE)
        cut = _rel(_R3, "amends", _GUIDE, "d2k1", "2096-01-01", _OTHER, partial=True)
        pa = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k1pa")
        pb = _dec_rel("5" * 16, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc="d2k1pb")
        self.assertNotIn("guidance_pending",
                         self._chunks(law, guide_pts, relations=[_GUIDES, _AMEND, cut, pa, pb])["d2k1"])

        # Circular propagation: partial decree decision keeps circular pending; full decree decision clears it.
        guide_split = self._doc(_GUIDE, _SPLIT_GUIDE)
        res_half = self.build(law, guide_split, self._circular(), relations=[_GUIDES, _CIRC_GUIDES, _AMEND, c1])
        self.assertNotIn("guidance_pending", self._by_loc(res_half, _GUIDE)["d2k1"])
        self.assertIn("guidance_pending", self._by_loc(res_half, _GUIDE)["d2k2"])
        self.assertIn("guidance_pending", self._by_loc(res_half, _CIRC)["d1"])
        res_full = self.build(law, guide_split, self._circular(), relations=[_GUIDES, _CIRC_GUIDES, _AMEND, c1, c2])
        self.assertNotIn("guidance_pending", self._by_loc(res_full, _CIRC)["d1"])

    def test_3_whole_doc_decision_clears_both_body_and_separate_appendix(self):
        whole_dec = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D}, target_loc=None)
        res = self.build(self._law(), self._doc(_GUIDE), self._appendix(),
                         relations=[_GUIDES, _AMEND, whole_dec])
        for chunk in res.chunks:
            if chunk["doc_id"] == _GUIDE:
                self.assertNotIn("guidance_pending", chunk)

    def test_4_blocked_guiding_doc_exact_cover_vs_whole_doc(self):
        guide = self._doc(_GUIDE) | {"file_sha256": "f" * 64}
        law, circ = self._law(), self._circular()
        # Blocked decree with d2 guides: d2 decision clears circular, d2k1 decision does not.
        res_d2 = self.build(law, guide, circ, relations=[
            _GUIDES, _CIRC_GUIDES, _AMEND, _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D},
                                                     target_loc="d2")])
        self.assertFalse(any("guidance_pending" in c for c in res_d2.chunks if c["doc_id"] == _CIRC))
        res_k1 = self.build(law, guide, circ, relations=[
            _GUIDES, _CIRC_GUIDES, _AMEND, _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D},
                                                     target_loc="d2k1")])
        self.assertTrue(any("guidance_pending" in c for c in res_k1.chunks if c["doc_id"] == _CIRC))

        # Whole-doc guides on blocked decree: only whole-doc decision clears; partial d2 does not.
        whole_g = _chunk_guide_rel(_G1, _GUIDE, _LAW_A)
        _, rep_d2 = self._report(law, guide, relations=[whole_g, _AMEND,
                                                        _dec_rel(_R2, "continues", _GUIDE,
                                                                 {"change": _R1, "from": _D}, target_loc="d2")])
        self.assertEqual([(x["doc_id"], x["locator"]) for x in rep_d2["guidance_pending"]], [(_GUIDE, None)])
        _, rep_all = self._report(law, guide, relations=[whole_g, _AMEND,
                                                         _dec_rel(_R2, "continues", _GUIDE,
                                                                  {"change": _R1, "from": _D}, target_loc=None)])
        self.assertEqual(rep_all["guidance_pending"], [])

    def test_5_separate_appendix_per_article_vs_whole_end_and_own_dates(self):
        whole_g = _chunk_guide_rel(_G1, _GUIDE, _LAW_A)
        res1 = self.build(self._law(), self._doc(_GUIDE), self._appendix(),
                          relations=[whole_g, _GUIDES | {"relation_id": _G2, "source_locator": "d2",
                                                         "target_locator": "d54"}, _AMEND])
        pl1 = [c for c in res1.chunks if c["chunk_id"].endswith("#pl01")][0]
        self.assertNotIn("guidance_pending", pl1)

        rep_all = _rel(_R2, "replaces", _LAW_A, None)
        res2 = self.build(self._law(), self._doc(_GUIDE), self._appendix(),
                          relations=[whole_g, _GUIDES | {"relation_id": _G2, "source_locator": "d2",
                                                         "target_locator": "d54"}, rep_all])
        pl2 = [c for c in res2.chunks if c["chunk_id"].endswith("#pl01")][0]
        self.assertEqual(pl2["guidance_pending"]["change"], _R2)

        old_pl = self._appendix() | {"valid_to": "2097-02-28",
                                     "provenance": {**self._appendix()["provenance"],
                                                    "valid_to": self._appendix()["provenance"]["valid_from"]}}
        res3 = self.build(self._law(), self._doc(_GUIDE), old_pl, relations=[whole_g, _AMEND])
        pl3 = [c for c in res3.chunks if c["chunk_id"].endswith("#pl01")][0]
        self.assertNotIn("guidance_pending", pl3)

    def test_6_blocked_guides_locator_in_report(self):
        guide_bad = self._doc(_GUIDE) | {"file_sha256": "f" * 64}
        _, rep_d2 = self._report(self._law(), guide_bad, relations=[_GUIDES, _AMEND])
        self.assertEqual([(x["doc_id"], x["locator"]) for x in rep_d2["guidance_pending"]], [(_GUIDE, "d2")])
        _, rep_none = self._report(self._law(), guide_bad, relations=[_chunk_guide_rel(_G1, _GUIDE, _LAW_A), _AMEND])
        self.assertEqual([(x["doc_id"], x["locator"]) for x in rep_none["guidance_pending"]], [(_GUIDE, None)])


class DedupeGuidanceSuaTests(_Case):
    real_dedupe = True

    def test_6_deduped_doc_stays_excluded_from_report(self):
        orig = self._doc(_GUIDE, issued_date="2095-05-01")
        vbhn_lines = (*_GUIDE_LINES[:-1], f"{_TXT} Bổ sung.")
        vbhn = self._doc(_GUIDE_VBHN, vbhn_lines, issued_date="2096-01-01", doc_type="vbhn", is_consolidated=True,
                         consolidates=_GUIDE, consolidated_through=[_OTHER],
                         provenance={**fm.document_meta(_GUIDE_VBHN)["provenance"],
                                     "consolidates": _quote(_GUIDE), "consolidated_through": _quote(_OTHER)})
        res_d, rep_d = self._report(self._law(), orig, vbhn, relations=[_GUIDES, _AMEND])
        self.assertTrue(any(d.chunk_id == f"{_GUIDE}#d2" for d in res_d.dropped))
        self.assertEqual([x["doc_id"] for x in rep_d["guidance_pending"]], [_GUIDE_VBHN])


class GuidanceIntakeSuaTests(b5.DataCase):
    def test_1_b4_point_continues_with_effective_to_does_not_close_clause(self):
        self.item("LD-01", LAW_A, doc_type="luat", body="Điều 54. Mẫu\nNội dung.",
                  effect="Luật này có hiệu lực từ ngày 01/01/2095.", day="2095-01-01")
        self.approved("LD-01")
        guide_body = "\n".join(["Điều 1. Phạm vi", f"Hướng dẫn Điều 54 Luật số {LAW_A}.",
                                "Điều 2. Chi tiết", "1. Quy định.\na) Điểm a.\nb) Điểm b.",
                                "Điều 3. Hiệu lực", b5.EFFECT])
        g_line = _guide_rel(GUIDE_ID, f"Hướng dẫn Điều 54 Luật số {LAW_A}.", GUIDE_NUM, "d2", "d54")
        pt_cont = {"type": "continues", "source_doc_id": doc_id_from_number("12/2099/QĐ-TTg"),
                   "source_locator": None, "target_doc_id": GUIDE_ID, "target_locator": "d2k1pa",
                   "effective_from": None, "effective_to": "2097-02-28",
                   "resolves": {"change": None, "from": "2097-01-01"},
                   "provenance": _human(f"Nghị định số {GUIDE_NUM} tiếp tục đến hết ngày 28/02/2097.")}
        self.item("LD-02", GUIDE_NUM, body=guide_body, effect="Nghị định này có hiệu lực từ ngày 01/06/2095.",
                  day="2095-06-01", lines=(g_line,))
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[pt_cont])
        circ_num = "08/2099/TT-BLĐTBXH"
        circ_id = doc_id_from_number(circ_num)
        c_line = {"type": "guides", "source_doc_id": circ_id, "source_locator": "d1", "target_doc_id": GUIDE_ID,
                  "target_locator": "d2", "effective_from": None,
                  "provenance": b5.quote(f"Hướng dẫn Điều 2 Nghị định số {GUIDE_NUM}.", circ_num)}
        self.item("LD-03", circ_num, doc_type="thong_tu",
                  body=f"Điều 1. Mẫu\nHướng dẫn Điều 2 Nghị định số {GUIDE_NUM}.\nĐiều 2. Hiệu lực\n{b5.EFFECT}",
                  lines=(c_line,))
        self.assertEqual([i for i in self.report("LD-03")["items"] if i["code"] == "guidance_affected"], [])

    def test_7_resolved_section_in_store_clears_unknown_divisions(self):
        law_docx = make_docx("".join([
            paragraph("CHÍNH PHỦ"), paragraph(f"Luật số: {LAW_A}"), paragraph(f.DATE_LINE),
            paragraph("LUẬT Thử nghiệm"), paragraph("Chương III"), paragraph("CHẾ ĐỘ THỬ"),
            paragraph("Mục 3"), paragraph("NỘI DUNG MỤC BA"),
            paragraph("Điều 43. Quy định bốn ba"), paragraph("Nội dung bốn ba."),
            paragraph("Chương IV"), paragraph("ĐIỀU KHOẢN THI HÀNH"),
            paragraph("Điều 44. Hiệu lực thi hành"), paragraph(b5.EFFECT), paragraph(f.SIGNER),
        ]))
        law_body = "\n".join(["Chương III", "CHẾ ĐỘ THỬ", "Mục 3", "NỘI DUNG MỤC BA",
                              "Điều 43. Quy định bốn ba", "Nội dung bốn ba.",
                              "Chương IV", "ĐIỀU KHOẢN THI HÀNH",
                              "Điều 44. Hiệu lực thi hành", b5.EFFECT])
        self.item("LD-01", LAW_A, doc_type="luat", body=law_body, content=law_docx)
        self.approved("LD-01")
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        d2 = f"Thực hiện Điều 43 Luật số {LAW_A} và Mục 3 Chương III Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", d2, "Điều 3. Hiệu lực", b5.EFFECT])
        self.item("LD-02", GUIDE_NUM, body=body, lines=(
            _guide_rel(GUIDE_ID, scope, GUIDE_NUM),
            _guide_rel(GUIDE_ID, scope, GUIDE_NUM, "d1", "d43"),
            _guide_rel(GUIDE_ID, d2, GUIDE_NUM, "d2", "d43"),
        ))
        self.assertEqual([i for i in self.report("LD-02")["items"] if i["code"] == GUIDES_UNLISTED], [])

    def test_8_same_batch_right_day_passes_and_self_expiry_wrong_day_refused(self):
        self.item("LD-01", LAW_A, doc_type="luat",
                  effect="Luật này có hiệu lực từ ngày 01/01/2095 đến hết ngày 28/02/2097.", day="2095-01-01",
                  proposed={"valid_to": {"value": "2097-02-28",
                                         "provenance": b5.quote("đến hết ngày 28/02/2097.", LAW_A)}})
        self.approved("LD-01")
        self.item("LD-02", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        wrong_self = _continues(None, "2097-02-28")
        self.review("LD-02", [ACCEPT_STATUS], add_relations=[wrong_self])
        self.refused("resolves", catalog_id="LD-02")
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[_continues(None, "2097-03-01")])

        sentence = f"Luật số {b5.NEW} thay thế Luật số {LAW_A}."
        self.item("LD-03", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("replaces", b5.NEW, sentence, b5.NEW, target_doc_id=LAW_A_ID,
                                     effective="2099-05-15"),))
        change = hashlib.sha256(f"replaces|{b5.NEW_DOC}#d1|{LAW_A_ID}#".encode()).hexdigest()[:16]
        right = {"type": "ends_guidance", "source_doc_id": b5.NEW_DOC, "source_locator": None,
                 "target_doc_id": GUIDE_ID, "target_locator": None, "effective_from": "2099-05-15",
                 "resolves": {"change": change, "from": "2099-05-15"},
                 "provenance": _human(f"Nghị định số {GUIDE_NUM} hết hiệu lực theo từ ngày 15/5/2099.")}
        self.approved("LD-03", [ACCEPT_STATUS], add_relations=[right])

    def test_9_drop_unaffected_by_allows_rewritten_guides_line(self):
        self.item("LD-01", LAW_A, doc_type="luat")
        self.approved("LD-01")
        self.item("LD-02", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-02", [ACCEPT_STATUS, _override(ENTRY)])
        self.item("LD-02", GUIDE_NUM, body=BODY, content=b"v2", row={"download_status": "da_duyet"},
                  lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d2"),))
        self.review("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}])
        self.refused(f"drop.*{KEY}", catalog_id="LD-02")
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"},
                                {"key": f"{KEY}|unaffected_by", "action": "drop"}])
        self.assertEqual([r.get("unaffected_by") for r in self.lines("relations.jsonl") if r["type"] == "guides"],
                         [None])

    def test_10_same_relation_different_resolves_kept_both_same_batch_and_stored(self):
        for stored_first in (False, True):
            with self.subTest(stored_first=stored_first):
                self.setUp()
                changes = two_changes(self)
                first, second = (_continues(change) for change in changes)
                line = (_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),)
                self.item("LD-01", GUIDE_NUM, body=BODY, lines=line)
                self.approved("LD-01", [ACCEPT_STATUS], add_relations=[first] if stored_first else [first, second])
                if stored_first:
                    self.item("LD-01", GUIDE_NUM, body=BODY, content=b"v2", row={"download_status": "da_duyet"},
                              lines=line)
                    self.approved("LD-01", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}],
                                  add_relations=[second])
                saved = [r for r in self.lines("relations.jsonl") if r["type"] == "continues"]
                self.assertEqual(sorted(r["resolves"]["change"] for r in saved), changes)

    def test_11_can_bo_huong_dan_vs_huong_dan_nguoi_lao_dong(self):
        cases = (
            ("NGHỊ ĐỊNH Quy định chế độ đối với cán bộ hướng dẫn thực tập theo Luật Giáo dục",
             "Quy định chung.", False),
            (f"NGHỊ ĐỊNH Hướng dẫn viên chức thực hiện Luật số {LAW_A}", "Quy định chung.", True),
            (f"NGHỊ ĐỊNH Hướng dẫn người lao động thực hiện Luật số {LAW_A}",
             "Quy định chung.", True),
            ("NGHỊ ĐỊNH Quy định chung",
             f"Nghị định này hướng dẫn người lao động thực hiện Luật số {LAW_A}.", True),
        )
        for title, scope, expected in cases:
            with self.subTest(title=title, scope=scope):
                self.setUp()
                body = "\n".join([title, "Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
                self.item("LD-01", GUIDE_NUM, body=body,
                          proposed={"official_title": {"value": title, "provenance": b5.quote(title, GUIDE_NUM)}})
                codes = {i["code"] for i in self.report()["items"]}
                self.assertEqual(GUIDES_MISSING in codes, expected)


if __name__ == "__main__":
    unittest.main()
