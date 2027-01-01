"""T085a B4 tests: `guides_missing`, `guides_unlisted`, Chapter/Section expansion, and no machine decisions."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_guidance import GUIDES_MISSING, GUIDES_UNLISTED
from intake.b4_guidance_refs import load_law_nodes
from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_docx import make_docx, paragraph

LAW_A = "10/2095/QH21"
LAW_B = "11/2096/QH21"
LAW_A_ID = doc_id_from_number(LAW_A)
LAW_B_ID = doc_id_from_number(LAW_B)
GUIDE_NUM = "06/2099/NĐ-CP"
GUIDE_ID = doc_id_from_number(GUIDE_NUM)


def _guide_rel(src: str, tgt: str, quote: str, file_of: str, src_loc: str | None = None,
               tgt_loc: str | None = None) -> dict:
    return {"type": "guides", "source_doc_id": src, "source_locator": src_loc, "target_doc_id": tgt,
            "target_locator": tgt_loc, "effective_from": None, "provenance": b5.quote(quote, file_of)}


class GuidesMissingB4Tests(b5.DataCase):
    def test_self_identifying_wordings_require_guides(self):
        positives = (
            ("NGHỊ ĐỊNH Quy định chi tiết thi hành một số điều của Luật số 10/2095/QH21",
             "Nghị định này quy định chung."),
            ("NGHỊ ĐỊNH Quy định về tiền lương thử",
             f"1. Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."),
            ("NGHỊ ĐỊNH Quy định về thử nghiệm",
             f"1. Thực hiện nhiệm vụ được giao, Nghị định này hướng dẫn thi hành Luật số {LAW_A}."),
            ("NGHỊ ĐỊNH Quy định về thử nghiệm",
             f"1. Một số điều của Luật số {LAW_A} được quy định chi tiết tại Nghị định này."),
            ("NGHỊ ĐỊNH Quy định về thử nghiệm",
             "1. Nghị định này quy định chi tiết các văn bản sau đây:\n"
             f"a) Luật số {LAW_A};"),
            ("NGHỊ ĐỊNH Quy định về thử nghiệm",
             f"1. Các điều khoản của Nghị định này quy định chi tiết thi hành Luật số {LAW_A}."),
        )
        for title, scope in positives:
            with self.subTest(title=title, scope=scope):
                self.setUp()
                body = "\n".join([title, "Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
                self.item("LD-01", GUIDE_NUM, body=body,
                          proposed={"official_title": {"value": title, "provenance": b5.quote(title, GUIDE_NUM)}})
                codes = {(i["code"], i["severity"]) for i in self.report()["items"]}
                self.assertIn((GUIDES_MISSING, "block"), codes)

    def test_inverse_sentences_do_not_trigger_guides_missing(self):
        negatives = (
            (f"NGHỊ ĐỊNH Sửa đổi Nghị định số 01/2090/NĐ-CP quy định chi tiết Luật số {LAW_A}",
             "Sửa đổi một số điều."),
            ("NGHỊ ĐỊNH Quy định về lao động",
             "Nghị định này hướng dẫn người sử dụng lao động lập hợp đồng."),
            ("NGHỊ ĐỊNH Quy định về lao động",
             "Bộ trưởng Bộ Lao động quy định chi tiết Điều này."),
            ("NGHỊ ĐỊNH Quy định về lao động",
             f"Nghị định này không hướng dẫn thi hành Luật số {LAW_A}."),
            ("NGHỊ ĐỊNH Quy định về lao động",
             f"Trong đó nêu: “Nghị định này quy định chi tiết Luật số {LAW_A}”."),
        )
        for title, scope in negatives:
            with self.subTest(scope=scope):
                self.setUp()
                body = "\n".join([title, "Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
                self.item("LD-01", GUIDE_NUM, body=body,
                          proposed={"official_title": {"value": title, "provenance": b5.quote(title, GUIDE_NUM)}})
                codes = {i["code"] for i in self.report()["items"]}
                self.assertNotIn(GUIDES_MISSING, codes)

    def test_catalog_role_only_warns_not_blocks(self):
        self.item("LD-01", GUIDE_NUM, row={"role": "Hướng dẫn"})
        items = [i for i in self.report()["items"] if i["key"] == "guides"]
        self.assertEqual([(i["code"], i["severity"]) for i in items], [("checklist", "warn")])

    def test_vbhn_counts_guides_with_original_source(self):
        orig = f"Văn bản này hợp nhất Nghị định số {GUIDE_NUM} và Nghị định số {b5.NEW}."
        scope = f"Điều 1. Phạm vi điều chỉnh\nNghị định này quy định chi tiết Điều 1 Luật số {LAW_A}."
        body = f"{orig}\n{scope}\n{vbhn_text('', '', '[^1]')}"
        props = {
            "official_title": {"value": f"NGHỊ ĐỊNH Quy định chi tiết Luật số {LAW_A}",
                               "provenance": b5.quote(f.TITLE, b5.VBHN)},
            "consolidates": {"value": GUIDE_ID, "provenance": b5.quote(orig, b5.VBHN)},
            "consolidated_through": {"value": [b5.NEW_DOC], "provenance": b5.quote(orig, b5.VBHN)},
        }
        am = b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1")
        self.item("LD-03", b5.VBHN, doc_type="vbhn", body=body, notes={"1": b5.NOTE},
                  lines=(am,), proposed=props)
        self.assertIn(GUIDES_MISSING, {i["code"] for i in self.report("LD-03")["items"]})

        # The line approved with the original text counts for the consolidated one.
        self.setUp()
        own = f"Nghị định này quy định chi tiết Điều 1 Luật số {LAW_A}."
        self.item("LD-01", GUIDE_NUM, body="\n".join(["Điều 1. Phạm vi điều chỉnh", own, "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, own, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-01")
        self.item("LD-03", b5.VBHN, doc_type="vbhn", body=body, notes={"1": b5.NOTE},
                  lines=(am,), proposed=props)
        self.assertNotIn(GUIDES_MISSING, {i["code"] for i in self.report("LD-03")["items"]})


class GuidesUnlistedB4Tests(b5.DataCase):
    def _law_docx(self) -> bytes:
        parts = [
            paragraph("CHÍNH PHỦ"), paragraph(f"Luật số: {LAW_A}"), paragraph(f.DATE_LINE),
            paragraph("LUẬT Thử nghiệm"), paragraph("Chương III"), paragraph("CHẾ ĐỘ THỬ"),
            paragraph("Mục 3"), paragraph("NỘI DUNG MỤC BA"),
            paragraph("Điều 43. Quy định bốn ba"), paragraph("Nội dung bốn ba."),
            paragraph("Điều 44. Quy định bốn bốn"), paragraph("Nội dung bốn bốn."),
            paragraph("Chương IV"), paragraph("ĐIỀU KHOẢN THI HÀNH"),
            paragraph("Điều 45. Hiệu lực"), paragraph(b5.EFFECT), paragraph(f.SIGNER),
        ]
        return make_docx("".join(parts))

    def test_listed_vs_unlisted_and_exempt_roles_and_missed_citations(self):
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        d2 = f"Thực hiện theo khoản 1 Điều 10 Luật số {LAW_A} và Điều 11 Luật số {LAW_A}."
        body = "\n".join([
            "Điều 1. Phạm vi điều chỉnh", scope,
            "Điều 2. Hướng dẫn cụ thể", d2,
            "Điều 3. Quy định khác", "Nội dung chung.",
            "Điều 4. Quy định chuyển tiếp", "Chuyển tiếp.",
            "Điều 5. Hiệu lực thi hành", b5.EFFECT,
            "Điều 6. Trách nhiệm thi hành", "Các Bộ trưởng chịu trách nhiệm thi hành Nghị định này.",
        ])
        listed = _guide_rel(GUIDE_ID, LAW_A_ID, d2, GUIDE_NUM, "d2", "d10")
        self.item("LD-01", GUIDE_NUM, body=body, lines=(listed,))
        self.assertNotIn(GUIDES_UNLISTED, {i["code"] for i in self.report()["items"]})

        doc_rel = _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, None, None)
        self.item("LD-01", GUIDE_NUM, body=body, lines=(doc_rel, listed))
        [entry] = [i for i in self.report()["items"] if i["code"] == GUIDES_UNLISTED]
        self.assertEqual(entry["key"], f"guides|{LAW_A_ID}")
        self.assertEqual(entry["value"], {"unlisted": ["d1", "d3"], "missed": {"d2": ["d11"]},
                                          "unknown_divisions": {}})
        for exempt in ("d4", "d5", "d6"):
            self.assertNotIn(exempt, json.dumps(entry["value"]))

    def test_two_guided_laws_get_separate_items(self):
        scope = f"Nghị định này hướng dẫn một số điều của Luật số {LAW_A} và Luật số {LAW_B}."
        d2 = f"Áp dụng Điều 10 Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", d2, "Điều 3. Hiệu lực", b5.EFFECT])
        r_a = _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM)
        r_b = _guide_rel(GUIDE_ID, LAW_B_ID, scope, GUIDE_NUM)
        self.item("LD-01", GUIDE_NUM, body=body, lines=(r_a, r_b))
        by_key = {i["key"]: i for i in self.report()["items"] if i["code"] == GUIDES_UNLISTED}
        self.assertEqual(sorted(by_key), [f"guides|{LAW_A_ID}", f"guides|{LAW_B_ID}"])
        self.assertEqual(by_key[f"guides|{LAW_A_ID}"]["value"]["missed"], {"d2": ["d10"]})
        self.assertEqual(by_key[f"guides|{LAW_B_ID}"]["value"]["unlisted"], ["d1", "d2"])

    def test_section_citation_with_and_without_law_structure_in_store(self):
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        d2 = f"Thực hiện theo Mục 3 Chương III Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", d2, "Điều 3. Hiệu lực", b5.EFFECT])
        doc_rel = _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM)

        # Store lacks law structure -> detail explains so reviewer can write articles manually
        self.item("LD-02", GUIDE_NUM, body=body, lines=(doc_rel,))
        [entry] = [i for i in self.report("LD-02")["items"] if i["code"] == GUIDES_UNLISTED]
        self.assertEqual(entry["value"]["unknown_divisions"], {"d2": ["Mục 3 Chương III"]})
        self.assertIn("chưa có cấu trúc", entry["detail"])

        # Approve law with real docx into store -> expands Mục 3 Chương III to d43, d44
        law_body = "\n".join([
            "Chương III", "CHẾ ĐỘ THỬ", "Mục 3", "NỘI DUNG MỤC BA",
            "Điều 43. Quy định bốn ba", "Nội dung bốn ba.",
            "Điều 44. Quy định bốn bốn", "Nội dung bốn bốn.",
            "Chương IV", "ĐIỀU KHOẢN THI HÀNH",
            "Điều 45. Hiệu lực", b5.EFFECT,
        ])
        self.item("LD-01", LAW_A, doc_type="luat", body=law_body, content=self._law_docx())
        self.approved("LD-01")
        self.b4("LD-02")
        [entry2] = [i for i in self.report("LD-02")["items"] if i["code"] == GUIDES_UNLISTED]
        self.assertEqual(entry2["value"]["missed"], {"d2": ["d43", "d44"]})
        self.assertEqual(entry2["value"]["unknown_divisions"], {})

        # A law kept only as a consolidated text gives its structure too, the newest text first.
        [row] = [r for r in self.lines("manifest.jsonl") if r["doc_id"] == LAW_A_ID]
        merged = row | {"is_consolidated": True, "consolidates": LAW_B_ID}
        missing = merged | {"doc_id": "01_VBHN-VPQH", "issued_date": "2099-12-01"}
        store = self.root / "van_ban"
        self.assertEqual([n["locator"] for n in load_law_nodes(store, [merged, missing], LAW_B_ID)], ["d43", "d44", "d45"])
        self.assertIsNone(load_law_nodes(store, [row], LAW_B_ID))

    def test_machine_cannot_propose_decisions(self):
        self.item("LD-01", GUIDE_NUM)
        bad_lines = (
            {"type": "ends_guidance", "source_doc_id": LAW_A_ID, "source_locator": None,
             "target_doc_id": GUIDE_ID, "target_locator": "d1", "effective_from": "2099-05-01",
             "resolves": {"change": "0" * 16, "from": "2099-05-01"},
             "provenance": b5.quote(b5.EFFECT, GUIDE_NUM)},
            {"type": "continues", "source_doc_id": LAW_A_ID, "source_locator": None,
             "target_doc_id": GUIDE_ID, "target_locator": "d1", "effective_from": "2099-05-01",
             "resolves": {"change": "0" * 16, "from": "2099-05-01"},
             "provenance": b5.quote(b5.EFFECT, GUIDE_NUM)},
            {**_guide_rel(GUIDE_ID, LAW_A_ID, b5.EFFECT, GUIDE_NUM),
             "unaffected_by": [{"resolves": {"change": "0" * 16, "from": "2099-05-01"},
                                "note": "x", "checked_at": "2099-05-30"}]},
        )
        for line in bad_lines:
            with self.subTest(line=line["type"]):
                self.item("LD-01", GUIDE_NUM, lines=(line,))
                self.assertEqual(self.report()["relations"], [])
                self.assertFalse(self.report()["passed"])


if __name__ == "__main__":
    unittest.main()
