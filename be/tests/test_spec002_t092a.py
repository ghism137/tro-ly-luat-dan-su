"""Tests for T092 part A: B4 and B5 rules approved 2026-12-31 (spec 001 FR-034, FR-037; spec 002 FR-016, FR-041)."""

from __future__ import annotations

import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_guidance import GUIDES_UNLISTED
from intake.b4_guidance_refs import law_citations
from intake.ids import doc_id_from_number
from intake.structure import parse_document
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5

CODE_OLD = "10/2092/QH20"
CODE_NEW = "45/2099/QH21"
CODE_NEW_ID = doc_id_from_number(CODE_NEW)
CODE_VBHN = "22/VBHN-VPQH"
LAW_ITEM = "38/2093/QH20"
LAW_ITEM_ID = doc_id_from_number(LAW_ITEM)
GUIDE_NUM = "06/2100/NĐ-CP"
GUIDE_ID = doc_id_from_number(GUIDE_NUM)


def _guide_line(src: str, tgt: str, quote: str, file_of: str = GUIDE_NUM, src_loc: str | None = None,
                tgt_loc: str | None = None) -> dict:
    return {"type": "guides", "source_doc_id": src, "source_locator": src_loc, "target_doc_id": tgt,
            "target_locator": tgt_loc, "effective_from": None, "provenance": b5.quote(quote, file_of)}


class Point1NamedGuidesTests(b5.DataCase):
    def _seed_code_catalog(self) -> None:
        self.row("LD-10", CODE_OLD, title=f"Bộ luật Thử nghiệm {CODE_OLD}")
        self.row("LD-11", CODE_NEW, title=f"Bộ luật Thử nghiệm {CODE_NEW}")
        self.row("LD-11b", CODE_VBHN, title=f"Văn bản hợp nhất {CODE_VBHN} (01/02/2100) Bộ luật Thử nghiệm",
                 role="Hợp nhất")

    def test_p1_guides_by_law_name_whole_article_case_space_nfc_and_vbhn_ignored(self):
        self._seed_code_catalog()
        basis = "Căn cứ Bộ luật Thử nghiệm ngày 20 tháng 11 năm 2099;"
        scope = "Nghị định này quy định chi tiết một số điều của Bộ luật Thử nghiệm về chế độ mẫu."
        d2 = "Thực hiện theo khoản 2 Điều 5 Bộ luật Thử nghiệm."
        d3_nfd = unicodedata.normalize("NFD", "Hướng dẫn Điều 8   BỘ LUẬT   THỬ NGHIỆM.")
        d3_nfc = unicodedata.normalize("NFC", d3_nfd)
        body = "\n".join([
            basis,
            "Điều 1. Phạm vi điều chỉnh", scope,
            "Điều 2. Quy định một", d2,
            "Điều 3. Quy định hai", d3_nfd,
            "Điều 4. Hiệu lực thi hành", b5.EFFECT,
        ])
        lines = (
            _guide_line(GUIDE_ID, CODE_NEW_ID, scope),
            _guide_line(GUIDE_ID, CODE_NEW_ID, scope, src_loc="d1", tgt_loc="d1"),
            _guide_line(GUIDE_ID, CODE_NEW_ID, d2, src_loc="d2", tgt_loc="d5"),
            _guide_line(GUIDE_ID, CODE_NEW_ID, d3_nfc, src_loc="d3", tgt_loc="d8"),
        )
        self.item("LD-01", GUIDE_NUM, body=body, lines=lines)
        rep = self.report("LD-01")
        self.assertEqual(len(rep["relations"]), 4)
        self.assertEqual({r["target_doc_id"] for r in rep["relations"]}, {CODE_NEW_ID})
        self.assertNotIn("value_mismatch", {i["code"] for i in rep["items"]})

    def test_p1_inverse_conditions_partial_names_and_non_guides_rejected(self):
        self._seed_code_catalog()
        self.row("LD-12", LAW_ITEM, title=f"Luật Mẫu vật {LAW_ITEM}")
        self.row("LD-13", "46/2099/QH21", title="Luật Đơn lẻ 46/2099/QH21")
        single_id = doc_id_from_number("46/2099/QH21")

        # 1. Missing basis clause, missing full date, invalid date, or year mismatch
        for bad_basis in (
            "",
            "Căn cứ Bộ luật Thử nghiệm;",
            "Căn cứ Bộ luật Thử nghiệm năm 2099;",
            "Căn cứ Bộ luật Thử nghiệm ngày 31 tháng 2 năm 2099;",
            "Căn cứ Bộ luật Thử nghiệm ngày 20 tháng 11 năm 2098;",
        ):
            with self.subTest(bad_basis=bad_basis):
                q = "Hướng dẫn Điều 5 Bộ luật Thử nghiệm."
                body = "\n".join([bad_basis, "Điều 1. Nội dung", q, "Điều 2. Hiệu lực", b5.EFFECT])
                self.item("LD-01", GUIDE_NUM, body=body,
                          lines=(_guide_line(GUIDE_ID, CODE_NEW_ID, q, src_loc="d1", tgt_loc="d5"),))
                self.assertEqual(self.report("LD-01")["relations"], [])

        # 2. Two laws in catalog with same name AND same year -> still > 1 -> rejected
        self.row("LD-14", "11/2095/QH21", title="Luật Song trùng 11/2095/QH21")
        self.row("LD-15", "12/2095/QH21", title="Luật Song trùng 12/2095/QH21")
        dup_q = "Hướng dẫn Điều 3 Luật Song trùng."
        self.item("LD-01", GUIDE_NUM,
                  body="\n".join(["Căn cứ Luật Song trùng ngày 10 tháng 5 năm 2095;",
                                  "Điều 1. Nội dung", dup_q, "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_line(GUIDE_ID, doc_id_from_number("11/2095/QH21"), dup_q,
                                     src_loc="d1", tgt_loc="d3"),))
        self.assertEqual(self.report("LD-01")["relations"], [])

        # 3. Guiding text DOES write the law's official number elsewhere -> name-only quote rejected
        q_name = "Hướng dẫn Điều 5 Bộ luật Thử nghiệm."
        body_with_num = "\n".join([
            "Căn cứ Bộ luật Thử nghiệm ngày 20 tháng 11 năm 2099;",
            "Điều 1. Phạm vi", f"Áp dụng Bộ luật Thử nghiệm số {CODE_NEW}.",
            "Điều 2. Chi tiết", q_name,
            "Điều 3. Hiệu lực", b5.EFFECT,
        ])
        self.item("LD-01", GUIDE_NUM, body=body_with_num,
                  lines=(_guide_line(GUIDE_ID, CODE_NEW_ID, q_name, src_loc="d2", tgt_loc="d5"),))
        self.assertEqual(self.report("LD-01")["relations"], [])

        # 4. Partial / extended / wrong-kind names in quote rejected
        basis_all = "\n".join([
            "Căn cứ Bộ luật Thử nghiệm ngày 20 tháng 11 năm 2099;",
            "Căn cứ Luật Mẫu vật ngày 16 tháng 11 năm 2093;",
            "Căn cứ Luật Đơn lẻ ngày 10 tháng 6 năm 2099;",
        ])
        wrong_quotes = (
            (LAW_ITEM_ID, "Hướng dẫn Điều 5 Luật Mẫu vật của người học nghề."),
            (LAW_ITEM_ID, "Hướng dẫn Điều 5 Luật Mẫu vật công."),
            (LAW_ITEM_ID, "Theo Điều 1 Luật sửa đổi, bổ sung một số điều của Luật Mẫu vật."),
            (LAW_ITEM_ID, "Hướng dẫn Điều 5 Luật Mẫu vật năm 2090."),
            (CODE_NEW_ID, "Hướng dẫn Điều 5 Luật Thử nghiệm."),
            (single_id, "Hướng dẫn Điều 5 Bộ luật Đơn lẻ."),
            (single_id, "Thực hiện theo pháp luật đơn lẻ."),
        )
        for target_id, wrong_q in wrong_quotes:
            with self.subTest(wrong_q=wrong_q):
                body = "\n".join([basis_all, "Điều 1. Nội dung", wrong_q, "Điều 2. Hiệu lực", b5.EFFECT])
                self.item("LD-01", GUIDE_NUM, body=body,
                          lines=(_guide_line(GUIDE_ID, target_id, wrong_q, src_loc="d1", tgt_loc="d5"),))
                self.assertEqual(self.report("LD-01")["relations"], [])

        # 5. Non-guides relations still demand official number
        am_q = "Sửa đổi Điều 5 Luật Mẫu vật."
        am_line = {"type": "amends", "source_doc_id": GUIDE_ID, "source_locator": "d1",
                   "target_doc_id": LAW_ITEM_ID, "target_locator": "d5", "effective_from": "2099-05-01",
                   "provenance": b5.quote(am_q, GUIDE_NUM)}
        self.item("LD-01", GUIDE_NUM,
                  body="\n".join([basis_all, "Điều 1. Sửa đổi", am_q, "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(am_line,))
        self.assertEqual(self.report("LD-01")["relations"], [])

    def test_p1_guides_unlisted_and_law_citations_resolve_by_name(self):
        self.row("LD-12", LAW_ITEM, title=f"Luật Mẫu vật {LAW_ITEM}")
        basis = "Căn cứ Luật Mẫu vật ngày 16 tháng 11 năm 2093;"
        scope = "Nghị định này quy định chi tiết một số điều của Luật Mẫu vật."
        d2 = "Thực hiện theo khoản 1 Điều 10 Luật Mẫu vật và Mục 2 Chương II Luật Mẫu vật."
        d3 = "Áp dụng theo Điều 9 Luật Mẫu vật của người học nghề."
        body = "\n".join([
            basis,
            "Điều 1. Phạm vi điều chỉnh", scope,
            "Điều 2. Nội dung một", d2,
            "Điều 3. Nội dung hai", d3,
            "Điều 4. Hiệu lực thi hành", b5.EFFECT,
        ])
        self.item("LD-01", GUIDE_NUM, body=body, lines=(_guide_line(GUIDE_ID, LAW_ITEM_ID, scope),))
        [entry] = [i for i in self.report("LD-01")["items"] if i["code"] == GUIDES_UNLISTED]
        self.assertEqual(entry["value"], {
            "unlisted": ["d1", "d3"],
            "missed": {"d2": ["d10"]},
            "unknown_divisions": {"d2": ["Mục 2 Chương II"]},
        })

        parsed = parse_document(body)
        cat = [f.row(id="LD-12", title=f"Luật Mẫu vật {LAW_ITEM}", official_number=LAW_ITEM)]
        got = law_citations(body, parsed.nodes, doc_id=GUIDE_ID, known_doc_ids={LAW_ITEM_ID},
                            law_id=LAW_ITEM_ID, law_nodes=None, catalog_rows=cat)
        self.assertEqual(got, {"d2": ({"d10"}, ["Mục 2 Chương II"])})

        bad_cat = [f.row(id="LD-12", title="Luật Mẫu vật 38/2094/QH20", official_number="38/2094/QH20")]
        self.assertEqual(law_citations(body, parsed.nodes, doc_id=GUIDE_ID,
                                       known_doc_ids={doc_id_from_number("38/2094/QH20")},
                                       law_id=doc_id_from_number("38/2094/QH20"),
                                       law_nodes=None, catalog_rows=bad_cat), {})


class Point2AcceptStatusNeedsCheckedAtTests(b5.DataCase):
    def test_p2_accept_status_unconfirmed_without_link_day_is_refused(self):
        self.item()
        self.assertIn("status_unconfirmed", {i["code"] for i in self.report()["items"]})
        for proof in (None, {"method": "human", "source_url": f.URL}):
            with self.subTest(proof=proof):
                decision = {"key": "status", "action": "accept", **({"provenance": proof} if proof else {})}
                self.review(decisions=[decision])
                with self.assertRaises(b5.ApproveError) as caught:
                    self.approve()
                self.assertIn("checked_at", str(caught.exception))
                self.assertIn("ngày mở link", str(caught.exception))

    def test_p2_accept_with_link_day_keeps_that_day(self):
        self.item()
        proof = {"method": "human", "source_url": f.URL, "checked_at": "2099-05-21"}
        self.approved(decisions=[{"key": "status", "action": "accept", "provenance": proof}])
        self.assertEqual(self.meta()["status_checked_at"], "2099-05-21")
        self.assertEqual(self.meta()["provenance"]["status"]["checked_at"], "2099-05-21")

    def test_p2_extra_accept_without_provenance_keeps_old_behaviour(self):
        future = "Nghị định này có hiệu lực kể từ ngày 01 tháng 5 năm 2100."
        self.item(effect=future, day="2100-05-01", row={"status": "con_hieu_luc"})
        self.approved(decisions=[{"key": "status", "action": "accept", "note": "theo văn bản"}])
        self.assertIsNone(self.meta()["status_checked_at"])


if __name__ == "__main__":
    unittest.main()
