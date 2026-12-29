"""Independent flow tests for T075 (FR-037, FR-031, FR-007): boundaries, VBHN, dedupe, ordering, B5->build."""

from __future__ import annotations

import datetime as dt
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_build, v2_report
from ingestion.v2_split import Options
from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f4
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _NEW, _VBHN = "05_2099_ND-CP", "09_2099_ND-CP", "04_2099_VBHN-ABC"
_A, _B = "11_2098_ND-CP", "12_2098_ND-CP"
_NA, _NB = "11/2098/NĐ-CP", "12/2098/NĐ-CP"
_BASE = "2099-03-01"
_LEAD = "Điều 1. Sửa đổi, bổ sung các nghị định có liên quan"
_INTRO = "Sửa đổi, bổ sung các nội dung sau đây:"
_K1 = f"1. Sửa đổi Điều 5 của Nghị định số {_NA}."
_K2 = "2. Quy định mẫu không sửa luật khác, vẫn giữ nguyên hiệu lực thi hành."
_K3 = f"3. Bãi bỏ Điều 7 của Nghị định số {_NB}."
_TAIL = ("Điều 2. Hiệu lực mẫu", "Nội dung mẫu dùng cho kiểm thử độc lập, không lấy từ văn bản thật.")


def link(source_locator="d1k1", target=_A, relation_id="1" * 16, **changes):
    defaults = {"source_doc_id": _DOC, "target_locator": "d5", "effective_from": _BASE, **changes}
    return fm.relation(relation_id, source_locator=source_locator, target_doc_id=target, **defaults)


def end(target=_A, day="2099-07-01", relation_id="a" * 16, **changes):
    defaults = {"type": "replaces", "source_doc_id": _NEW, "target_locator": None, "effective_from": day, **changes}
    return fm.relation(relation_id, target_doc_id=target, **defaults)


class BoundaryAndLeadFlowTests(BuildCase):
    def ends(self, result, doc_id=_DOC):
        return {c["chunk_id"].split("#")[1]: (c["valid_from"], c["valid_to"])
                for c in result.chunks if c["doc_id"] == doc_id}

    def test_sibling_clauses_and_intro_keep_dates_without_straddling_chunks(self):
        rels = [link("d1k1", _A, "1" * 16), link("d1k3", _B, "3" * 16, type="repeals", target_locator="d7"),
                end(_A, "2099-07-01", "a" * 16), end(_B, "2099-09-01", "b" * 16)]
        res = self.build(self.add(_DOC, docx(_LEAD, _INTRO, _K1, _K2, _K3, *_TAIL)), relations=rels)
        self.assertEqual(self.ends(res), {
            "d1~1": (_BASE, None),
            "d1k1": (_BASE, "2099-06-30"),
            "d1k2": (_BASE, None),
            "d1k3": (_BASE, "2099-08-31"),
            "d2": (_BASE, None),
        })
        for chunk in res.chunks:
            if chunk["chunk_id"].endswith("#d1k1"):
                self.assertNotIn("Quy định mẫu không sửa", chunk["content"])

    def test_short_clauses_under_min_chars_never_merge_across_different_dates(self):
        filler = "3. " + ("Quy định mẫu dài để vượt ngưỡng điều. " * 55)
        rels = [link("d1k1", _A, "1" * 16), link("d1k2", _B, "2" * 16, type="repeals", target_locator="d7"),
                end(_A, "2099-07-01", "a" * 16), end(_B, "2099-09-01", "b" * 16)]
        res = self.build(self.add(_DOC, docx(_LEAD, _K1, _K2, filler, *_TAIL)), relations=rels)
        self.assertLess(len(_K1), 250)
        self.assertLess(len(_K2), 250)
        ends = self.ends(res)
        self.assertEqual((ends["d1k1"], ends["d1k2"]), ((_BASE, "2099-06-30"), (_BASE, None)))

        res_two = self.build(self.add(_DOC, docx(_LEAD, _K1, f"2. Bãi bỏ Điều 7 của Nghị định số {_NB}.", filler,
                                                 *_TAIL)), relations=rels)
        ends_two = self.ends(res_two)
        self.assertEqual((ends_two["d1k1"], ends_two["d1k2"]), ((_BASE, "2099-06-30"), (_BASE, "2099-08-31")))

    def test_long_expired_clause_split_into_points_all_carry_valid_to(self):
        pad = "Nội dung trích mẫu giả lập dùng để kéo dài điểm vượt ngưỡng. " * 20
        lines = (_LEAD,
                 f"1. Sửa đổi, bổ sung một số điều của Nghị định số {_NA}:",
                 f"a) Sửa đổi Điều 5 như sau: “Điều 5. {pad}”;",
                 f"b) Bãi bỏ Điều 6 như sau: “Điều 6. {pad}”.",
                 _K2, *_TAIL)
        rels = [link("d1k1pa", _A, "1" * 16), link("d1k1pb", _A, "2" * 16, target_locator="d6"), end()]
        res = self.build(self.add(_DOC, docx(*lines)), relations=rels)
        ends = self.ends(res)
        self.assertIn("d1k1pa", ends)
        self.assertIn("d1k1pb", ends)
        self.assertEqual((ends["d1k1pa"], ends["d1k1pb"], ends["d1k2"]),
                         ((_BASE, "2099-06-30"), (_BASE, "2099-06-30"), (_BASE, None)))

    def test_effective_exception_before_and_after_target_expiry(self):
        prov = {"method": "file_text", "evidence": "Hiệu lực riêng giả lập", "evidence_file": "a.docx"}
        early = {"locators": ["d1k1"], "valid_from": "2099-04-01", "provenance": prov}
        res_ok = self.build(self.add(_DOC, docx(_LEAD, _K1, _K2, *_TAIL), effective_exceptions=[early]),
                            relations=[link(), end()])
        self.assertEqual(self.ends(res_ok), {"d1k1": ("2099-04-01", "2099-06-30"),
                                             "d1k2": (_BASE, None), "d2": (_BASE, None)})
        late = {"locators": ["d1k1"], "valid_from": "2099-08-01", "provenance": prov}
        res_late = self.build(self.add(_DOC, docx(_LEAD, _K1, _K2, *_TAIL), effective_exceptions=[late]),
                              relations=[link(), end()])
        self.assertEqual(self.ends(res_late)["d1k1"], ("2099-08-01", None))
        self.assertEqual(res_late.amending_expired, [])
        self.assertEqual(len(res_late.amending_unresolved), 1)


class VbhnDedupeAndOrderFlowTests(BuildCase):
    real_dedupe = True

    def vbhn(self, *lines, **changes):
        return self.add(_VBHN, docx(*lines), doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                        consolidated_through=[_NEW], issued_date="2099-02-01", **changes)

    def test_vbhn_alone_without_original_in_manifest_expires_clause(self):
        res = self.build(self.vbhn(_LEAD, _K1, _K2, *_TAIL), relations=[link(), end()])
        chunks = {c["chunk_id"]: c["valid_to"] for c in res.chunks}
        self.assertEqual(chunks, {f"{_VBHN}#d1k1": "2099-06-30", f"{_VBHN}#d1k2": None, f"{_VBHN}#d2": None})
        self.assertEqual(res.amending_expired[0]["doc_id"], _VBHN)

    def test_dedupe_after_fr037_keeps_vbhn_valid_to_and_transfers_tags(self):
        orig = self.add(_DOC, docx(_LEAD, _K1, _K2, *_TAIL), issued_date="2099-01-01")
        vbhn = self.vbhn(_LEAD, _K1, _K2, *_TAIL)
        self.manifest(orig, vbhn, relations=[link(), end()])
        req = [{"contract_type": "hd_mau", "doc_id": _DOC, "locator": "d1k1", "loai": "noi_dung",
                "muc_do": "bat_buoc", "evidence": "Sửa đổi Điều 5", "verified_by": "kiem-thu"}]
        (self.folder / "contract_requirements.json").write_text(json.dumps(req), encoding="utf-8")
        res = v2_build.build(Options.from_env())
        kept = {c["chunk_id"]: (c["valid_to"], c.get("contract_types") or []) for c in res.chunks}
        self.assertEqual(kept, {f"{_VBHN}#d1k1": ("2099-06-30", ["hd_mau"]),
                                f"{_VBHN}#d1k2": (None, []), f"{_VBHN}#d2": (None, [])})
        self.assertIn(f"{_DOC}#d1k1", {d.chunk_id for d in res.dropped})

    def test_dedupe_keeps_both_when_periods_only_partly_overlap(self):
        orig = self.add(_DOC, docx(_LEAD, _K1, _K2, *_TAIL), issued_date="2099-01-01",
                        valid_from="2099-01-01", valid_to="2099-05-31")
        orig["provenance"]["valid_to"] = orig["provenance"]["valid_from"]
        vbhn = self.vbhn(_LEAD, _K1, _K2, *_TAIL, valid_from="2099-03-01")
        res = self.build(orig, vbhn, relations=[link(effective_from="2099-01-01"), end()])
        kept_k1 = sorted(c["chunk_id"] for c in res.chunks if c["chunk_id"].endswith("#d1k1"))
        self.assertEqual(kept_k1, sorted([f"{_DOC}#d1k1", f"{_VBHN}#d1k1"]))
        ends = {c["chunk_id"]: (c["valid_from"], c["valid_to"]) for c in res.chunks if c["chunk_id"].endswith("#d1k1")}
        self.assertEqual(ends, {f"{_DOC}#d1k1": ("2099-01-01", "2099-05-31"),
                                f"{_VBHN}#d1k1": ("2099-03-01", "2099-06-30")})

    def test_manifest_and_relations_order_gives_identical_report(self):
        orig = self.add(_DOC, docx(_LEAD, _K1, _K2, *_TAIL), issued_date="2099-01-01")
        vbhn = self.vbhn(_LEAD, _K1, _K2, *_TAIL)
        old = self.add(_A, docx(*_TAIL), official_number=_NA, issued_date="2098-01-01", valid_from="2098-05-01")
        new = self.add(_NEW, docx(*_TAIL), issued_date="2099-05-01", valid_from="2099-07-01")
        docs = [orig, vbhn, old, new]
        rels = [link(), link("d1k2", _B, "2" * 16), end()]
        reports = []
        for d_order, r_order in ((docs, rels), (docs[::-1], rels[::-1])):
            res = self.build(*d_order, relations=r_order)
            rep = v2_report.build_report(res, catalog=[], as_of=dt.date(2099, 4, 1),
                                         chunks_sha256="0", options=Options())
            reports.append((sorted(c["chunk_id"] for c in res.chunks),
                            rep["amending_clause_expired"], rep["amending_clause_unresolved"],
                            rep["warning_counts"]))
        self.assertEqual(reports[0], reports[1])


class B5ToBuildFlowTests(b5.DataCase):
    def _make_doc(self, cat_id: str, number: str, body: str, *, day: str = "2099-05-01",
                  effect: str = b5.EFFECT, lines: tuple = ()) -> None:
        raw_lines = [f4.ISSUER, f"Số: {number}", f4.DATE_LINE, f4.TITLE, effect, body, f4.SIGNER]
        raw = fx.make_docx("".join(fx.paragraph(line) for line in raw_lines))
        self.item(cat_id, number, body=body, content=raw, day=day, effect=effect, lines=lines)

    def test_approved_b5_store_builds_chunks_and_report_with_fr037(self):
        self._make_doc("LD-01", _NA, "Điều 1. Phạm vi\nNội dung cũ giả lập.", day="2098-05-01",
                       effect="Nghị định này có hiệu lực kể từ ngày 01 tháng 05 năm 2098.")
        self.approved("LD-01")

        k1_line = f"1. Sửa đổi Điều 1 của Nghị định số {_NA}."
        body_am = "\n".join([_LEAD, k1_line, _K2, *_TAIL])
        rel_am = b5.relation("amends", b5.NUM, k1_line, b5.NUM, locator="d1", source_locator="d1k1")
        rel_am["target_doc_id"] = doc_id_from_number(_NA)
        self._make_doc("LD-02", b5.NUM, body_am, lines=(rel_am,))
        self.approved("LD-02")

        rep_line = f"Nghị định này thay thế Nghị định số {_NA}."
        body_rep = f"Điều 1. Phạm vi\nNội dung mới giả lập.\nĐiều 2. Hiệu lực\n{b5.LATER}\n{rep_line}"
        rel_rep = b5.relation("replaces", b5.NEW, rep_line, b5.NEW, locator=None, effective="2099-05-15")
        rel_rep["target_doc_id"] = doc_id_from_number(_NA)
        self._make_doc("LD-03", b5.NEW, body_rep, day="2099-05-15", effect=b5.LATER, lines=(rel_rep,))
        self.approved("LD-03")

        (self.root / "van_ban" / "contract_requirements.json").write_text("[]", encoding="utf-8")
        with mock.patch.dict("os.environ", {"DATA_ROOT": str(self.root)}):
            res = v2_build.build(Options.from_env())
            rep = v2_report.build_report(res, catalog=[], as_of=dt.date(2099, 6, 1),
                                         chunks_sha256="0", options=Options())
        self.assertEqual(res.blocked, [])
        am_chunks = {c["chunk_id"].split("#")[1]: c["valid_to"]
                     for c in res.chunks if c["doc_id"] == b5.DOC}
        self.assertEqual(am_chunks, {"d1k1": "2099-05-14", "d1k2": None, "d2": None})
        self.assertEqual(rep["amending_clause_expired"], [{
            "doc_id": b5.DOC, "locator": "d1k1", "valid_to": "2099-05-14",
            "targets": [_A], "relation_ids": sorted([r["relation_id"] for r in res.manifest.relations])}])


if __name__ == "__main__":
    unittest.main()
