"""Kiểm thử độc lập T080: hiệu lực kể từ ngày ký (ý 13), bãi bỏ ở chú thích VBHN (ý 14),
và sửa đổi ở thân VBHN (ý 17). Mọi số hiệu, câu chữ trong file này đều là giả định."""
from __future__ import annotations

import json
import sys
import unittest
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_check import build_report, check_fields
from intake.b4_relations import check_relations
from intake.b5_merge import merge_review
from intake.b5_review import ApproveError, Review
from intake.status_affected import own_file_names
from intake.structure import parse_document
from tests.fixtures_b4 import (DATE_LINE, ISSUER, NUMBER, NUMBER_LINE, SIGNER, TITLE, TODAY,
                               codes, inputs, intake, proposed, relation, row, structure)
from tests.fixtures_b4_relations import LAW_A, LAW_B, NUM_A, NUM_B, ORIGIN, ORIGIN_NUMBER, line

DEF_FILE = intake()["file_name"]
VBHN_ID, VBHN_NUM = "10_2099_VBHN-BXX", "10/2099/VBHN-BXX"
VBHN_FILE = "10_2099_VBHN-BXX__van_ban_hop_nhat_thu.docx"
OTHER_ID, OTHER_NUM = "88_2094_ND-CP", "88/2094/NĐ-CP"
THIRD_ID, THIRD_NUM = "77_2093_TT-BXX", "77/2093/TT-BXX"
PREAMBLE = f"Nghị định số {ORIGIN_NUMBER} ngày 01/05/2090 có hiệu lực từ ngày 01/05/2090."
S_EFF = "Nghị định này có hiệu lực kể từ ngày ký."


def _q(ev: str, method: str = "agent", fname: str = DEF_FILE) -> dict:
    return {"method": method, "evidence": ev, "evidence_file": fname,
            **({"agent": "sonnet"} if method == "agent" else {})}


def _cats(cat: dict) -> tuple[dict, ...]:
    pairs = (("LD-02", ORIGIN_NUMBER, ORIGIN), ("LD-03", NUM_A, LAW_A), ("LD-04", NUM_B, LAW_B),
             ("LD-05", OTHER_NUM, OTHER_ID), ("LD-06", THIRD_NUM, THIRD_ID))
    return (cat, *(row(id=cid, official_number=num, doc_id=did) for cid, num, did in pairs))


def _std(*body: str, header: str = "NGHỊ ĐỊNH", doc_type: str = "nghi_dinh",
         num_line: str = NUMBER_LINE, cat_num: str = NUMBER, cat_id: str = "05_2099_ND-CP",
         issued: dict | bool = True, extra: dict | None = None,
         issues: list | None = None, snapshots: dict | None = None):
    text = "\n".join([ISSUER, num_line, *([DATE_LINE] if issued is not False else []),
                      header, TITLE, *body, SIGNER])
    parsed = parse_document(text, "standard")
    tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges, issues=issues or [])
    tree["doc_id"] = cat_id
    tree["fields"]["official_number"] = {"value": cat_num, "provenance": _q(num_line, "file_text")}
    if issued is False:
        tree["fields"].pop("issued_date", None)
    elif isinstance(issued, dict):
        tree["fields"]["issued_date"] = issued
    pfields = {"official_title": {"value": TITLE, "provenance": _q(TITLE)},
               "short_name": {"value": "Văn bản kiểm thử 2099", "provenance": _q(TITLE)}, **(extra or {})}
    cat = row(official_number=cat_num, doc_id=cat_id, status="chua_xac_dinh")
    return inputs(intake=intake(doc_type=doc_type, doc_id=cat_id), structure=tree, text=text,
                  proposed=proposed() | {"doc_id": cat_id, "fields": pfields},
                  catalog_row=cat, catalog_rows=_cats(cat), snapshots=snapshots or {})


def _vbhn(*body: str, notes: dict | None = None, approved: tuple = (), stored: tuple = (),
          doc_type: str = "vbhn", consolidates: str | None = ORIGIN, valid_from: str | None = "2090-05-01"):
    num, fname = (VBHN_NUM, VBHN_FILE) if doc_type == "vbhn" else (NUMBER, DEF_FILE)
    doc_id = VBHN_ID if doc_type == "vbhn" else "05_2099_ND-CP"
    text = "\n".join([ISSUER, f"Số: {num}", DATE_LINE, "VĂN BẢN HỢP NHẤT", TITLE, PREAMBLE, *body, SIGNER])
    parsed = parse_document(text, "consolidated" if doc_type == "vbhn" else "standard")
    fmap = {"9": "Ghi chú xác thực mẫu."} if (notes is None and doc_type == "vbhn") else (notes or {})
    fns = [{"marker": f"[^{k}]", "text": v} for k, v in fmap.items()]
    tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges, footnotes=fns)
    tree["doc_id"] = doc_id
    for fk, ev, val in (("official_number", f"Số: {num}", num), ("issued_date", DATE_LINE, "2099-03-02"),
                        ("issuer", ISSUER, "Chính phủ"), ("signers", SIGNER, tree["fields"]["signers"]["value"])):
        tree["fields"][fk] = {"value": val, "provenance": _q(ev, "file_text", fname)}
    pfields = {"official_title": {"value": TITLE, "provenance": _q(TITLE, fname=fname)},
               "short_name": {"value": "VBHN kiểm thử 2099", "provenance": _q(TITLE, fname=fname)}}
    if valid_from is not None:
        pfields["valid_from"] = {"value": valid_from, "provenance": _q(PREAMBLE, fname=fname)}
    if doc_type == "vbhn" and consolidates is not None:
        pfields["consolidates"] = {"value": consolidates, "provenance": _q(PREAMBLE, fname=fname)}
        pfields["consolidated_through"] = {"value": [ORIGIN], "provenance": _q(PREAMBLE, fname=fname)}
    cat = row(official_number=num, doc_id=doc_id, status="chua_xac_dinh")
    return inputs(intake=intake(doc_type=doc_type, doc_id=doc_id, file_name=fname), structure=tree,
                  text=text, proposed=proposed() | {"doc_id": doc_id, "fields": pfields},
                  catalog_row=cat, catalog_rows=_cats(cat), approved_relations=approved, stored=stored)


def _rep(inp, rel_lines: tuple[str, ...] = (), manifest: tuple = ()) -> dict:
    chk = check_fields(inp)
    r_items, rels = check_relations(inp, rel_lines, merged_meta=chk.merged_meta, manifest=manifest)
    return build_report(inp, relation_items=r_items, relations=rels, check=chk)


def _rj(rtype: str, src: str, sloc: str | None, tgt: str, tloc: str | None, eff: str | None, ev: str) -> str:
    return json.dumps({"type": rtype, "source_doc_id": src, "source_locator": sloc, "target_doc_id": tgt,
                       "target_locator": tloc, "effective_from": eff,
                       "provenance": _q(ev, fname=VBHN_FILE)}, ensure_ascii=False)


class T080IndependentCheckTests(unittest.TestCase):
    def test_01_y13_rejects_other_doc_deadline_clause_appendix_and_quote(self):
        cases = (
            ("NGHỊ QUYẾT", "nghi_quyet_qh", "Số: 05/2099/NQ-QH15", "05/2099/NQ-QH15", "05_2099_NQ-QH15",
             ("Điều 1. Quy định", "Nghị quyết số 99/2098/NQ-QH15 có hiệu lực kể từ ngày ký.")),
            ("NGHỊ ĐỊNH", "nghi_dinh", NUMBER_LINE, NUMBER, "05_2099_ND-CP",
             ("Điều 1. Thời hạn", "Chậm nhất 30 ngày kể từ ngày ký hợp đồng thử việc, phải thông báo.",
              "Trong thời hạn chậm nhất 30 ngày kể từ ngày ký Nghị định này, Bộ ban hành hướng dẫn.")),
            ("QUYẾT ĐỊNH", "quyet_dinh_ttg", "Số: 05/2099/QĐ-TTg", "05/2099/QĐ-TTg", "05_2099_QD-TTG",
             ("Điều 1. Ban hành mẫu", "Phụ lục I", "MẪU QUYẾT ĐỊNH",
              "Điều 2. Quyết định này có hiệu lực kể từ ngày ký.")),
            ("NGHỊ ĐỊNH", "nghi_dinh", NUMBER_LINE, NUMBER, "05_2099_ND-CP",
             ("Điều 1. Sửa đổi", "“1. Nghị định này có hiệu lực kể từ ngày ký.\n2. Bãi bỏ mục cũ.”")),
            ("NGHỊ ĐỊNH", "nghi_dinh", NUMBER_LINE, NUMBER, "05_2099_ND-CP",
             ("Điều 1. Hiệu lực", "1. Nghị định này có hiệu lực thi hành từ ngày 01/07/2099.",
              "2. Khoản 3 Điều 4 của Nghị định này có hiệu lực kể từ ngày ký.")),
        )
        for header, dtype, nline, cnum, cid, body in cases:
            with self.subTest(cid=cid, line=body[1]):
                out = _rep(_std(*body, header=header, doc_type=dtype, num_line=nline, cat_num=cnum, cat_id=cid))
                self.assertNotIn("valid_from", out["merged_meta"])
                self.assertIn(("missing_required", "block"), codes(out, "valid_from"))

    def test_02_y13_accepts_semicolon_thi_hanh_uppercase_and_blocks_vbhn_cert(self):
        for sentence in ("Nghị định này có hiệu lực kể từ ngày ký; bãi bỏ quy định cũ.",
                         "Bãi bỏ quy định cũ; Nghị định này có hiệu lực thi hành kể từ ngày ký.",
                         "NGHỊ ĐỊNH NÀY CÓ HIỆU LỰC KỂ TỪ NGÀY KÝ."):
            out = _rep(_std("Điều 1. Hiệu lực", sentence))
            self.assertEqual((out["merged_meta"].get("valid_from"), out["passed"]), ("2099-03-02", True))
        inp_v = _vbhn("Điều 1. Hiệu lực", S_EFF, valid_from=None)
        vf_entry = {"value": "2099-03-02", "provenance": _q(S_EFF, fname=VBHN_FILE)}
        out_v = _rep(replace(inp_v, proposed={**inp_v.proposed,
                                              "fields": {**inp_v.proposed["fields"], "valid_from": vf_entry}}))
        self.assertNotIn("valid_from", out_v["merged_meta"])
        self.assertIn(("value_mismatch", "block"), codes(out_v, "valid_from"))

    def test_03_y13_b3_different_valid_from_and_invalid_issued_date(self):
        snap = "05_2099_ND-CP__quy_dinh_thu__nguon.html"
        vf = {"valid_from": {"value": "2099-04-15", "provenance": _q("Hiệu lực: 15/04/2099", fname=snap)}}
        inp_page = _std("Điều 1. Hiệu lực", S_EFF, snapshots={snap: "<html>Hiệu lực: 15/04/2099</html>"}, extra=vf)
        self.assertEqual(_rep(inp_page)["merged_meta"].get("valid_from"), "2099-04-15")
        bad_i = {"value": "2099-03-02", "provenance": _q("Câu không có trong file", "file_text")}
        out_rej = _rep(_std("Điều 1. Hiệu lực", S_EFF, issued=bad_i))
        self.assertNotIn("valid_from", out_rej["merged_meta"])
        self.assertIn(("missing_required", "block"), codes(out_rej, "valid_from"))

    def test_04_y13_b5_override_blank_issued_date_allows_signing_valid_from(self):
        inp = _std("Điều 1. Hiệu lực", S_EFF, issued=False,
                   issues=[{"code": "field_blank_in_text", "detail": "issued_date: để trống"}])
        rep = _rep(inp)
        h_proof = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-20"}
        iss_dec = {"key": "issued_date", "action": "override", "value": "2099-03-10", "provenance": h_proof}
        vf_ok = {"key": "valid_from", "action": "override",
                 "value": "2099-03-10", "provenance": _q(S_EFF, "file_text")}
        merged = merge_review(inp, (), [], rep, Review({"issued_date": iss_dec, "valid_from": vf_ok}, ()),
                              own_file_names((inp.intake,)), today=TODAY)
        self.assertEqual((merged.meta["issued_date"], merged.meta["valid_from"]), ("2099-03-10", "2099-03-10"))
        rev_bad = Review({"issued_date": iss_dec, "valid_from": {**vf_ok, "value": "2099-03-02"}}, ())
        with self.assertRaises(ApproveError):
            merge_review(inp, (), [], rep, rev_bad, own_file_names((inp.intake,)), today=TODAY)

    def test_05_y13_relation_without_date_uses_signing_valid_from(self):
        s_rep = f"Bãi bỏ Nghị định số {OTHER_NUM}."
        inp = _std("Điều 1. Bãi bỏ", s_rep, "Điều 2. Hiệu lực", S_EFF)
        out_ok = _rep(inp, (line("repeals", "05_2099_ND-CP", OTHER_ID, None, "2099-03-02", s_rep, "d1"),))
        self.assertEqual((out_ok["passed"], out_ok["relations"][0]["effective_from"]), (True, "2099-03-02"))
        out_bad = _rep(inp, (line("repeals", "05_2099_ND-CP", OTHER_ID, None, "2099-04-01", s_rep, "d1"),))
        self.assertFalse(out_bad["passed"])
        self.assertTrue(any(i["code"] == "value_mismatch" and i["kind"] == "relation" for i in out_bad["items"]))

    def test_06_y14_footnote_two_numbers_stored_relation_history_never_blocks(self):
        fn1 = (f"Điều 4 Luật số {NUM_A} quy định như sau: “Điều 4. Bãi bỏ Nghị định số {OTHER_NUM} đã được "
               f"sửa đổi, bổ sung theo Luật số {NUM_B}, và bãi bỏ Thông tư số {THIRD_NUM}.”")
        fn2 = f"Điều này được sửa đổi, bổ sung theo Luật số {NUM_A}, trước đó sửa đổi theo Luật số {NUM_B}."
        s1 = relation("repeals", "2096-01-01", None, source_doc_id=LAW_A, target_doc_id=OTHER_ID)
        rels = (_rj("amends", LAW_A, None, ORIGIN, "d1", "2096-01-01", fn2),
                _rj("consolidates", VBHN_ID, None, ORIGIN, None, None, PREAMBLE))
        mf = ({"doc_id": LAW_A, "valid_from": "2096-01-01"},)
        inp = _vbhn("Điều 1. Quy định[^1][^2]", "Nội dung.", notes={"1": fn1, "2": fn2}, approved=(s1,))
        out = _rep(inp, rels, manifest=mf)
        warns = [i for i in out["items"] if i["code"] == "checklist" and i["key"].startswith("repeal|")]
        self.assertEqual([(w["key"], w["severity"]) for w in warns], [(f"repeal|[^1]|{THIRD_ID}", "warn")])
        self.assertTrue(out["passed"], out["items"])
        s2 = relation("repeals", "2096-01-01", None, source_doc_id=LAW_A, target_doc_id=THIRD_ID)
        out2 = _rep(replace(inp, approved_relations=(s1, s2)), rels, manifest=mf)
        self.assertEqual([i for i in out2["items"] if i["key"].startswith("repeal|")], [])

    def test_07_y17_scope_third_party_source_and_missing_consolidates(self):
        fn_third = f"Điều 2 Luật số {NUM_A} sửa đổi khoản 1 Điều 4 của Nghị định số {OTHER_NUM}."
        quoted = f"1. Dẫn chiếu: “1. Sửa đổi khoản 1 Điều 4 của Nghị định số {OTHER_NUM}.\n2. Giữ nguyên.”"
        meta = {"valid_from": "2090-05-01", "consolidates": ORIGIN}
        items1, _ = check_relations(_vbhn("Điều 1. Quy định", quoted, notes={"1": fn_third}), (), merged_meta=meta)
        self.assertEqual([i for i in items1 if i["key"].startswith("amends|")], [])
        body_am = f"Điều 1. Sửa đổi khoản 1 Điều 4 của Nghị định số {OTHER_NUM}."
        items2, _ = check_relations(_vbhn(body_am, doc_type="nghi_dinh"), (),
                                    merged_meta={"valid_from": "2090-05-01"})
        self.assertEqual([i for i in items2 if i["key"].startswith("amends|")], [])
        inp_w = _vbhn(body_am, approved=(relation("amends", "2096-01-01", "d4k1",
                                                  source_doc_id=LAW_A, target_doc_id=OTHER_ID),))
        items3, _ = check_relations(inp_w, (), merged_meta=meta)
        self.assertEqual([i["key"] for i in items3 if i["key"].startswith("amends|")], [f"amends|d1|{OTHER_ID}"])
        items4, _ = check_relations(inp_w, (), merged_meta={"valid_from": "2090-05-01", "consolidates": None})
        self.assertIn("consolidates", [i["detail"] for i in items4 if i["key"].startswith("amends|")][0])

    def test_08_y17_lead_in_position_wrong_dates_two_targets_and_mixed_repeal_block(self):
        lead = f"1. Sửa đổi, bổ sung một số điều của Nghị định số {OTHER_NUM} như sau:"
        p_a = "a) Thay cụm từ “cũ” bằng cụm từ “mới” trong toàn bộ văn bản."
        p_b = f"b) Sửa đổi một số quy định của Thông tư số {THIRD_NUM}."
        p_c = f"c) Bổ sung Điều 9a của Luật số {NUM_A} có hiệu lực từ ngày 01/08/2097."
        c2 = (f"2. Sửa đổi khoản 2 Điều 5 của Nghị định số {OTHER_NUM} "
              f"và bổ sung Điều 6a của Thông tư số {THIRD_NUM}.")
        c3 = f"3. Sửa đổi khoản 1 Điều 3 và bãi bỏ khoản 2 Điều 8 của Luật số {NUM_B}."
        r_lines = (_rj("amends", ORIGIN, "d1k1pa", OTHER_ID, None, "2090-05-01", p_a),
                   _rj("amends", ORIGIN, "d1k1pb", THIRD_ID, None, "2090-05-01", p_b),
                   _rj("amends", ORIGIN, "d1k1pa", OTHER_ID, "d1", "2099-03-02", p_a),
                   _rj("supplements", ORIGIN, "d1k1pc", LAW_A, "d9a", "2090-05-01", p_c),
                   _rj("amends", ORIGIN, "d1k2", OTHER_ID, "d5k2", "2090-05-01", c2),
                   _rj("amends", ORIGIN, "d1k3", LAW_B, "d3k1", "2090-05-01", c3))
        out = _rep(_vbhn("Điều 1. Sửa đổi, bãi bỏ", lead, p_a, p_b, p_c, c2, c3), r_lines)
        by_key = {i["key"]: (i["code"], i["severity"]) for i in out["items"] if i["code"] != "agent_value"}
        self.assertEqual(by_key.get(f"amends|{ORIGIN}#d1k1pa|{OTHER_ID}#"), ("checklist", "warn"))
        self.assertEqual(by_key.get(f"amends|{ORIGIN}#d1k1pb|{THIRD_ID}#"), ("amendment_without_position", "block"))
        bad_rels = [i for i in out["items"] if i["code"] == "value_mismatch" and i["kind"] == "relation"]
        self.assertEqual(len(bad_rels), 2)
        chk_keys = [i["key"] for i in out["items"] if i["code"] == "checklist"]
        self.assertTrue(f"amends|d1k2|{THIRD_ID}" in chk_keys and f"amends|d1k2|{OTHER_ID}" not in chk_keys)
        self.assertEqual((by_key.get(f"d1k3|{LAW_B}"), out["passed"]), (("repeal_without_relation", "block"), False))

    def test_09_y17_approve_twice_produces_identical_bytes(self):
        c1 = f"1. Sửa đổi khoản 2 Điều 5 của Nghị định số {OTHER_NUM} như sau: “2. Nội dung mới.”"
        r_lines = (_rj("amends", ORIGIN, "d1k1", OTHER_ID, "d5k2", "2090-05-01", c1),
                   _rj("consolidates", VBHN_ID, None, ORIGIN, None, None, PREAMBLE))
        inp1 = _vbhn("Điều 1. Sửa đổi văn bản khác", c1)
        m1 = merge_review(inp1, r_lines, [], _rep(inp1, r_lines), Review({}, ()),
                          own_file_names((inp1.intake,)), today=TODAY)
        s_meta = {**m1.meta, "verified_by": "m2"}
        inp2 = _vbhn("Điều 1. Sửa đổi văn bản khác", c1, approved=tuple(m1.relations), stored=(s_meta,))
        m2 = merge_review(inp2, r_lines, [s_meta], _rep(inp2, r_lines, manifest=(s_meta,)),
                          Review({}, ()), own_file_names((inp2.intake, *inp2.stored)), today=TODAY)
        b1 = json.dumps({"meta": m1.meta, "relations": m1.relations}, sort_keys=True, ensure_ascii=False).encode()
        b2 = json.dumps({"meta": m2.meta, "relations": m2.relations}, sort_keys=True, ensure_ascii=False).encode()
        self.assertEqual(b1, b2)

    # Trái spec FR-014, FR-016 ý 13: câu "Điều 3, 4 Nghị định này..." bị lấy làm valid_from của cả văn bản.
    @unittest.expectedFailure
    def test_10_bug_y13_multi_article_subject_signing_date_pollutes_doc_valid_from(self):
        out = _rep(_std("Điều 1. Hiệu lực thi hành",
                        "1. Nghị định này có hiệu lực thi hành sau 45 ngày kể từ ngày ký.",
                        "2. Điều 3, 4 Nghị định này có hiệu lực kể từ ngày ký."))
        self.assertNotIn("valid_from", out["merged_meta"])

    # Trái spec FR-015, FR-016 ý 13: ngắt dòng giữa câu hiệu lực làm b4_dates cắt đứt câu và bỏ sót valid_from.
    @unittest.expectedFailure
    def test_11_bug_y13_line_break_inside_signing_date_sentence_missed(self):
        out = _rep(_std("Điều 1. Hiệu lực", "Nghị định này có hiệu lực thi hành\nkể từ ngày ký."))
        self.assertEqual(out["merged_meta"].get("valid_from"), "2099-03-02")

    # Trái spec FR-014, FR-015, FR-016 ý 13: câu trích bắt đầu bằng đầu mục "Điều 1." bị bác nhầm chủ ngữ.
    @unittest.expectedFailure
    def test_12_bug_y13_article_heading_in_signing_date_quote_rejected(self):
        line_str = "Điều 1. Nghị định này có hiệu lực kể từ ngày ký."
        out = _rep(_std(line_str, extra={"valid_from": {"value": "2099-03-02", "provenance": _q(line_str)}}))
        self.assertNotIn(("value_mismatch", "block"), codes(out, "valid_from"))

    # Trái spec FR-016 ý 13: khoản ngoại lệ "Khoản 1 Điều 1 của Nghị định này..." làm mất valid_from kể từ ngày ký.
    @unittest.expectedFailure
    def test_13_bug_y13_clause_exception_date_cancels_general_signing_date(self):
        out = _rep(_std("Điều 1. Quy định", "Điều 2. Hiệu lực thi hành", f"1. {S_EFF}",
                        "2. Khoản 1 Điều 1 của Nghị định này có hiệu lực từ ngày 01/07/2099."))
        self.assertEqual(out["merged_meta"].get("valid_from"), "2099-03-02")

    # Trái spec FR-016 ý 14: chú thích VBHN có nhiều đoạn/xuống dòng trước "quy định như sau" bị bỏ sót cảnh báo.
    @unittest.expectedFailure
    def test_14_bug_y14_multiline_copied_footnote_repeal_missed(self):
        fn = (f"Khoản này được bổ sung theo Luật số {NUM_A}, có hiệu lực từ ngày 01/01/2096.\n"
              f"Điều 4 Luật số {NUM_A}\nquy định như sau: “Điều 4. Bãi bỏ Nghị định số {OTHER_NUM}.”")
        r_items, _ = check_relations(_vbhn("Điều 1. Quy định[^1]", "Nội dung.", notes={"1": fn}), (),
                                     merged_meta={"valid_from": "2090-05-01", "consolidates": ORIGIN})
        self.assertEqual([i["key"] for i in r_items if i["key"].startswith("repeal|")], [f"repeal|[^1]|{OTHER_ID}"])

    # Trái spec FR-016 ý 7, 17: câu vừa sửa văn bản A vừa bãi bỏ văn bản B vẫn cảnh báo đòi amends cho văn bản B.
    @unittest.expectedFailure
    def test_15_bug_y17_mixed_amend_and_repeal_two_docs_falsely_warns_amends(self):
        c1 = f"1. Sửa đổi khoản 1 Điều 3 của Luật số {NUM_A} và bãi bỏ khoản 2 Điều 8 của Luật số {NUM_B}."
        r_lines = (_rj("amends", ORIGIN, "d1k1", LAW_A, "d3k1", "2090-05-01", c1),
                   _rj("repeals", ORIGIN, "d1k1", LAW_B, "d8k2", "2090-05-01", c1))
        out = _rep(_vbhn("Điều 1. Sửa đổi và bãi bỏ", c1), r_lines)
        self.assertEqual([i["key"] for i in out["items"] if i["key"].startswith("amends|")], [])


if __name__ == "__main__":
    unittest.main()
