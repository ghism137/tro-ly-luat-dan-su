"""T085a B5 tests: full B4->B5 integration for guides_missing, guides_unlisted, and the three reviewer decisions."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_docx import make_docx, paragraph

LAW_A = "10/2095/QH21"
LAW_B = "11/2096/QH21"
LAW_A_ID = doc_id_from_number(LAW_A)
LAW_B_ID = doc_id_from_number(LAW_B)
GUIDE_NUM = "06/2099/NĐ-CP"
GUIDE_ID = doc_id_from_number(GUIDE_NUM)
ADMIN = "12/2099/QĐ-TTg"
ADMIN_ID = doc_id_from_number(ADMIN)


def _human(day: str = "2099-05-30", evidence: str = f"Văn bản số {GUIDE_NUM}") -> dict:
    return {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": day, "evidence": evidence}


def _guide_rel(src: str, tgt: str, quote: str, file_of: str = GUIDE_NUM, src_loc: str | None = None,
               tgt_loc: str | None = None) -> dict:
    return {"type": "guides", "source_doc_id": src, "source_locator": src_loc, "target_doc_id": tgt,
            "target_locator": tgt_loc, "effective_from": None, "provenance": b5.quote(quote, file_of)}


class GuidesQueueB5Tests(b5.DataCase):
    def test_guides_missing_settle_by_drop_with_note_or_add_relations(self):
        scope = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item("LD-01", GUIDE_NUM, body=body)
        for bad in ({"key": "guides", "action": "accept", "note": "ok"},
                    {"key": "guides", "action": "drop"},
                    {"key": "guides", "action": "drop", "note": "  "}):
            self.review("LD-01", [ACCEPT_STATUS, bad])
            self.refused("guides_missing")
        self.approved("LD-01", [ACCEPT_STATUS, {"key": "guides", "action": "drop", "note": "không hướng dẫn"}])
        self.assertEqual(self.lines("relations.jsonl"), [])

        self.setUp()
        self.item("LD-01", GUIDE_NUM, body=body)
        rel = _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, "d1", "d1")
        self.approved("LD-01", [ACCEPT_STATUS], add_relations=[rel])
        self.assertEqual(self.meta(GUIDE_ID)["guides"], [LAW_A_ID])

    def test_guides_unlisted_accept_note_and_invalidation_when_list_changes(self):
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        d2 = f"Thực hiện theo Mục 3 Chương III Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", d2, "Điều 3. Hiệu lực", b5.EFFECT])
        doc_rel = _guide_rel(GUIDE_ID, LAW_A_ID, scope)
        self.item("LD-02", GUIDE_NUM, body=body, lines=(doc_rel,))
        key = f"guides|{LAW_A_ID}"
        for bad in ({"key": key, "action": "accept"}, {"key": key, "action": "accept", "note": "  "},
                    {"key": key, "action": "drop", "note": "x"}):
            self.review("LD-02", [ACCEPT_STATUS, bad])
            self.refused("guides", catalog_id="LD-02")

        # Accepting when list is known, then law structure is approved -> list changes -> old accept refused
        self.review("LD-02", [ACCEPT_STATUS, {"key": key, "action": "accept", "note": "chỉ dẫn chiếu chung"}])
        law_docx = make_docx("".join([
            paragraph("CHÍNH PHỦ"), paragraph(f"Luật số: {LAW_A}"), paragraph(f.DATE_LINE),
            paragraph("LUẬT Thử nghiệm"), paragraph("Chương III"), paragraph("CHẾ ĐỘ THỬ"),
            paragraph("Mục 3"), paragraph("NỘI DUNG MỤC BA"),
            paragraph("Điều 43. Quy định bốn ba"), paragraph("Nội dung bốn ba."),
            paragraph("Chương IV"), paragraph("ĐIỀU KHOẢN THI HÀNH"),
            paragraph("Điều 45. Hiệu lực"), paragraph(b5.EFFECT), paragraph(f.SIGNER),
        ]))
        law_body = "\n".join(["Chương III", "CHẾ ĐỘ THỬ", "Mục 3", "NỘI DUNG MỤC BA",
                              "Điều 43. Quy định bốn ba", "Nội dung bốn ba.",
                              "Chương IV", "ĐIỀU KHOẢN THI HÀNH",
                              "Điều 45. Hiệu lực", b5.EFFECT])
        self.item("LD-01", LAW_A, doc_type="luat", body=law_body, content=law_docx)
        self.approved("LD-01")
        self.refused("đã đổi", catalog_id="LD-02")

        # Re-run B4 and resolve by adding the missing guides rows (no accept needed!)
        self.b4("LD-02")
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[
            _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, "d1", "d1"),
            _guide_rel(GUIDE_ID, LAW_A_ID, d2, GUIDE_NUM, "d2", "d43"),
        ])
        self.assertEqual(len([r for r in self.lines("relations.jsonl") if r["type"] == "guides"]), 3)

    def test_accepting_one_law_does_not_settle_second_law(self):
        scope = f"Nghị định này hướng dẫn một số điều của Luật số {LAW_A} và Luật số {LAW_B}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", "Nội dung.", "Điều 3. Hiệu lực", b5.EFFECT])
        self.item("LD-01", GUIDE_NUM, body=body, lines=(
            _guide_rel(GUIDE_ID, LAW_A_ID, scope), _guide_rel(GUIDE_ID, LAW_B_ID, scope)))
        self.review("LD-01", [ACCEPT_STATUS, {"key": f"guides|{LAW_A_ID}", "action": "accept", "note": "ok"}])
        self.refused(f"guides\\|{LAW_B_ID}")


class DecisionB5Tests(b5.DataCase):
    def _setup_guided_pair(self):
        self.item("LD-01", LAW_A, doc_type="luat")
        self.approved("LD-01")
        scope = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item("LD-02", GUIDE_NUM, body=body, lines=(_guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-02")
        return scope

    def test_valid_to_unchanged_before_decision_and_ends_guidance_updates_it(self):
        self._setup_guided_pair()
        rep = f"Luật số {b5.NEW} thay thế Luật số {LAW_A}."
        self.item("LD-03", b5.NEW, doc_type="luat", extra=(rep,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("replaces", b5.NEW, rep, b5.NEW, target_doc_id=LAW_A_ID, effective="2099-05-15"),))
        self.approved("LD-03")
        # Before any decision on guidance, guiding text valid_to is unchanged
        self.assertIsNone(self.meta(GUIDE_ID)["valid_to"])
        change_id = [r["relation_id"] for r in self.lines("relations.jsonl") if r["type"] == "replaces"][0]

        # Missing resolves / mismatched effective_from / agent method -> refused
        self.item("LD-02", GUIDE_NUM, content=b"v2", row={"download_status": "da_duyet"},
                  body="\n".join([f"Điều 1. Phạm vi điều chỉnh\nNghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                  "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                    GUIDE_NUM, "d1", "d1"),))
        bad_end = {"type": "ends_guidance", "source_doc_id": b5.NEW_DOC, "source_locator": None,
                   "target_doc_id": GUIDE_ID, "target_locator": None, "effective_from": "2099-05-15",
                   "resolves": {"change": change_id, "from": "2099-05-16"},
                   "provenance": _human(evidence=f"Nghị định số {GUIDE_NUM} hết hiệu lực theo Luật số {b5.NEW}.")}
        self.review("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}], add_relations=[bad_end])
        self.refused("value_mismatch", catalog_id="LD-02")
        scope_text = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        self.review("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}],
                    add_relations=[bad_end | {"target_doc_id": LAW_A_ID,
                                              "source_doc_id": GUIDE_ID,
                                              "provenance": b5.quote(scope_text, GUIDE_NUM)}])
        self.refused("schema", catalog_id="LD-02")

        # Valid ends_guidance -> updates guiding doc valid_to and survives re-approval until dropped
        good_end = bad_end | {"resolves": {"change": change_id, "from": "2099-05-15"}}
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}], add_relations=[good_end])
        self.assertEqual((self.meta(GUIDE_ID)["status"], self.meta(GUIDE_ID)["valid_to"]),
                         ("het_hieu_luc_toan_bo", "2099-05-14"))

        # Re-approve without drop keeps ends_guidance; another resolves is a second line (FR-041 item 3); drop removes
        self.item("LD-02", GUIDE_NUM, content=b"v3", row={"download_status": "da_duyet"},
                  body="\n".join([f"Điều 1. Phạm vi điều chỉnh\nNghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                  "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                    GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}])
        self.assertIn("ends_guidance", [r["type"] for r in self.lines("relations.jsonl")])
        self.item("LD-02", GUIDE_NUM, content=b"v4", row={"download_status": "da_duyet"},
                  body="\n".join([f"Điều 1. Phạm vi điều chỉnh\nNghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                  "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                    GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}],
                      add_relations=[good_end | {"resolves": {"change": None, "from": "2099-05-15"}}])
        self.assertCountEqual([r["resolves"]["change"] for r in self.lines("relations.jsonl")
                               if r["type"] == "ends_guidance"], [change_id, None])
        scope = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        self.item("LD-02", GUIDE_NUM, content=b"v5", row={"download_status": "da_duyet"},
                  body="\n".join(["Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, "d1", "d1"),))
        line = f"ends_guidance|{b5.NEW_DOC}#|{GUIDE_ID}#"
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"},
                                {"key": f"{line}|{change_id}|2099-05-15", "action": "drop"},
                                {"key": f"{line}||2099-05-15", "action": "drop"}])
        self.assertNotIn("ends_guidance", [r["type"] for r in self.lines("relations.jsonl")])

    def test_continues_valid_and_missing_data_and_reapprove(self):
        self._setup_guided_pair()
        q = f"Quyết định số {ADMIN} công bố Nghị định số {GUIDE_NUM} tiếp tục có hiệu lực đến hết ngày 31/12/2099."
        cont = {"type": "continues", "source_doc_id": ADMIN_ID, "source_locator": None,
                "target_doc_id": GUIDE_ID, "target_locator": "d1", "effective_from": None,
                "effective_to": "2099-12-31", "resolves": {"change": None, "from": "2099-05-15"},
                "provenance": _human(evidence=q)}
        self.item("LD-02", GUIDE_NUM, content=b"v2", row={"download_status": "da_duyet"},
                  body="\n".join([f"Điều 1. Phạm vi điều chỉnh\nNghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                  "Điều 2. Hiệu lực", b5.EFFECT]),
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}.",
                                    GUIDE_NUM, "d1", "d1"),))
        self.review("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}],
                    add_relations=[cont | {"effective_to": "2099-12-30"}])
        self.refused("value_mismatch", catalog_id="LD-02")
        scope_text = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        self.review("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}],
                    add_relations=[cont | {"source_doc_id": GUIDE_ID, "target_doc_id": LAW_A_ID,
                                           "provenance": b5.quote(scope_text, GUIDE_NUM)}])
        self.refused("schema", catalog_id="LD-02")
        self.approved("LD-02", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}], add_relations=[cont])
        [saved] = [r for r in self.lines("relations.jsonl") if r["type"] == "continues"]
        self.assertEqual((saved["effective_to"], self.meta(GUIDE_ID)["valid_to"]), ("2099-12-31", None))

    def test_unaffected_by_valid_missing_preserve_and_drop(self):
        scope = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
        rel = _guide_rel(GUIDE_ID, LAW_A_ID, scope, GUIDE_NUM, "d1", "d1")
        g_key = f"guides|{GUIDE_ID}#d1|{LAW_A_ID}#d1"
        self.item("LD-01", GUIDE_NUM, body=body, lines=(rel,))
        for bad in ({"resolves": {"change": "0" * 16, "from": "2099-05-15"}, "note": "  ", "checked_at": "2099-05-30"},
                    {"resolves": {"change": "0" * 16, "from": "2099-05-15"}, "note": "ok", "checked_at": "2099-06-05"}):
            self.review("LD-01", [ACCEPT_STATUS, {"key": g_key, "action": "override",
                                                  "value": {"unaffected_by": [bad]}, "provenance": _human()}])
            self.refused("note|checked_at")

        good = {"resolves": {"change": None, "from": "2099-05-15"}, "note": "không chạm", "checked_at": "2099-05-30"}
        self.approved("LD-01", [ACCEPT_STATUS, {"key": g_key, "action": "override",
                                                "value": {"unaffected_by": [good]}, "provenance": _human()}])
        [saved] = self.lines("relations.jsonl")
        self.assertEqual((saved["unaffected_by"], saved["provenance"]), ([good], rel["provenance"]))

        # Re-approve without drop -> unaffected_by preserved!
        self.item("LD-01", GUIDE_NUM, body=body, content=b"v2", row={"download_status": "da_duyet"}, lines=(rel,))
        self.approved("LD-01", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"}])
        self.assertEqual(self.lines("relations.jsonl")[0]["unaffected_by"], [good])

        # Re-approve with drop -> unaffected_by removed, guides kept!
        self.item("LD-01", GUIDE_NUM, body=body, content=b"v3", row={"download_status": "da_duyet"}, lines=(rel,))
        self.approved("LD-01", [ACCEPT_STATUS, {"key": GUIDE_ID, "action": "accept"},
                                {"key": f"{g_key}|unaffected_by", "action": "drop"}])
        self.assertNotIn("unaffected_by", self.lines("relations.jsonl")[0])

    def test_vbhn_guides_through_b4_and_b5(self):
        from tests.fixtures_b4_relations import vbhn_text

        orig = f"Văn bản này hợp nhất Nghị định số {GUIDE_NUM} và Nghị định số {b5.NEW}."
        scope = f"NGHỊ ĐỊNH Quy định chi tiết Điều 1 Luật số {LAW_A}"
        rel = _guide_rel(doc_id_from_number(b5.VBHN), LAW_A_ID, scope, b5.VBHN, "d1", "d1")
        body = f"{scope}\n{orig}\n{vbhn_text('', '', '[^1]')}"
        props = {
            "official_title": {"value": scope, "provenance": b5.quote(scope, b5.VBHN)},
            "consolidates": {"value": GUIDE_ID, "provenance": b5.quote(orig, b5.VBHN)},
            "consolidated_through": {"value": [b5.NEW_DOC], "provenance": b5.quote(orig, b5.VBHN)},
        }
        am = b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1", target_doc_id=GUIDE_ID)
        self.item("LD-03", b5.VBHN, doc_type="vbhn", body=body, notes={"1": b5.NOTE},
                  lines=(am, rel), proposed=props)
        self.approved("LD-03")
        self.assertIn("guides", [r["type"] for r in self.lines("relations.jsonl")])

    def test_report_md_renders_new_codes_and_relations(self):
        from intake.report_md import render_report

        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item("LD-01", GUIDE_NUM, body=body, lines=(_guide_rel(GUIDE_ID, LAW_A_ID, scope),))
        md = render_report(self.report("LD-01"))
        self.assertIn("`guides_unlisted`", md)


if __name__ == "__main__":
    unittest.main()
