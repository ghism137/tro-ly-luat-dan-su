"""T085b B4, status_rules, and end-to-end B5->chunk tests (FR-041 items 2-6, R19, data-model §4)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_build, v2_guidance, v2_report
from ingestion.v2_split import Options
from intake.b4_guidance import GUIDANCE_AFFECTED
from intake.ids import doc_id_from_number
from intake.report_md import render_report
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.test_ingestion_v2_build import docx as real_docx

LAW_A = "10/2095/QH21"
LAW_B = "11/2096/QH21"
LAW_C = "12/2097/QH21"
GUIDE_NUM = "06/2099/NĐ-CP"
CIRC_NUM = "08/2099/TT-BLĐTBXH"
ADMIN = "15/2099/QĐ-TTg"

LAW_A_ID = doc_id_from_number(LAW_A)
LAW_B_ID = doc_id_from_number(LAW_B)
LAW_C_ID = doc_id_from_number(LAW_C)
GUIDE_ID = doc_id_from_number(GUIDE_NUM)
CIRC_ID = doc_id_from_number(CIRC_NUM)
ADMIN_ID = doc_id_from_number(ADMIN)


def _guide_rel(src: str, tgt: str, quote: str, file_of: str, src_loc: str | None = None,
               tgt_loc: str | None = None) -> dict:
    return {"type": "guides", "source_doc_id": src, "source_locator": src_loc, "target_doc_id": tgt,
            "target_locator": tgt_loc, "effective_from": None, "provenance": b5.quote(quote, file_of)}


def _human(day: str = "2099-05-30", evidence: str = f"Văn bản số {GUIDE_NUM}") -> dict:
    return {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": day, "evidence": evidence}


class GuidanceB4Tests(b5.DataCase):
    def _law_a_body(self) -> str:
        return "\n".join([
            "Điều 54. Quy định năm tư", "1. Nội dung một.", "2. Nội dung hai.",
            "Điều 55. Quy định năm lăm", "Nội dung năm lăm.",
            "Điều 56. Hiệu lực", b5.EFFECT,
        ])

    def _guide_body(self) -> str:
        return "\n".join([
            "Điều 1. Phạm vi", f"Nghị định này quy định chi tiết khoản 2 Điều 54 của Luật số {LAW_A}.",
            "Điều 2. Chi tiết", f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.",
            "Điều 3. Nội dung khác", "Nội dung thử.",
            "Điều 4. Hiệu lực", b5.EFFECT,
        ])

    def test_imported_after_and_before_change_both_warn_in_b4(self):
        eff_95 = "Luật này có hiệu lực từ ngày 01 tháng 01 năm 2095."
        eff_95_nd = "Nghị định này có hiệu lực từ ngày 01 tháng 06 năm 2095."
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(), effect=eff_95, day="2095-01-01")
        self.approved("LD-01")
        amd = f"Sửa đổi khoản 1 Điều 54 Luật số {LAW_A} như sau."
        self.item("LD-02", LAW_B, doc_type="luat", extra=(amd,), effect="Luật này có hiệu lực từ ngày 01/3/2097.",
                  day="2097-03-01",
                  lines=(b5.relation("amends", LAW_B, amd, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                     effective="2097-03-01"),))
        self.approved("LD-02")
        scope_q = f"Nghị định này quy định chi tiết khoản 2 Điều 54 của Luật số {LAW_A}."
        g_line = _guide_rel(GUIDE_ID, LAW_A_ID, f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.",
                            GUIDE_NUM, "d2", "d54k2")
        self.item("LD-03", GUIDE_NUM, body=self._guide_body(), effect=eff_95_nd, day="2095-06-01",
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, scope_q, GUIDE_NUM, "d1", "d54k2"), g_line))
        rep_c = self.report("LD-03")
        affected_c = [i for i in rep_c["items"] if i["code"] == GUIDANCE_AFFECTED]
        self.assertEqual(len(affected_c), 2)
        self.assertTrue(all(i["severity"] == "warn" and i["kind"] == "relation" for i in affected_c))
        self.assertIn("`guidance_affected`", render_report(rep_c))

        self.setUp()
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(), effect=eff_95, day="2095-01-01")
        self.approved("LD-01")
        self.item("LD-03", GUIDE_NUM, body=self._guide_body(), effect=eff_95_nd, day="2095-06-01", lines=(g_line,))
        self.approved("LD-03")
        self.item("LD-02", LAW_B, doc_type="luat", extra=(amd,), effect="Luật này có hiệu lực từ ngày 01/3/2097.",
                  day="2097-03-01",
                  lines=(b5.relation("amends", LAW_B, amd, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                     effective="2097-03-01"),))
        rep_b = self.report("LD-02")
        affected_b = [i for i in rep_b["items"] if i["code"] == GUIDANCE_AFFECTED]
        self.assertEqual([(i["key"], i["severity"]) for i in affected_b],
                         [(f"guides|{GUIDE_ID}#d2|{LAW_A_ID}#d54k2", "warn")])

    def test_b4_reads_only_the_guiding_text_a_change_reaches(self):
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(),
                  effect="Luật này có hiệu lực từ ngày 01/01/2095.", day="2095-01-01")
        self.approved("LD-01")
        quote = f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}."
        other = "07/2099/NĐ-CP"
        other_quote = f"Hướng dẫn Điều 55 của Luật số {LAW_A}."
        for code, number, text, line in (
                ("LD-03", GUIDE_NUM, quote, _guide_rel(GUIDE_ID, LAW_A_ID, quote, GUIDE_NUM, "d2", "d54k2")),
                ("LD-04", other, other_quote,
                 _guide_rel(doc_id_from_number(other), LAW_A_ID, other_quote, other, "d2", "d55"))):
            self.item(code, number, body=self._guide_body().replace(quote, text), day="2095-06-01",
                      effect="Nghị định này có hiệu lực từ ngày 01/6/2095.", lines=(line,))
            self.approved(code)
        amd = f"Sửa đổi khoản 1 Điều 54 Luật số {LAW_A} như sau."
        with mock.patch.object(v2_guidance, "_articles_of", wraps=v2_guidance._articles_of) as read:
            self.item("LD-02", LAW_B, doc_type="luat", extra=(amd,), effect="Luật này có hiệu lực từ ngày 01/3/2097.",
                      day="2097-03-01",
                      lines=(b5.relation("amends", LAW_B, amd, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                         effective="2097-03-01"),))
        self.assertEqual([i["key"] for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED],
                         [f"guides|{GUIDE_ID}#d2|{LAW_A_ID}#d54k2"])
        self.assertEqual({call.args[1]["doc_id"] for call in read.call_args_list}, {GUIDE_ID})

    def test_b4_excludes_partial_supplements_new_valid_from_and_keeps_pre2025(self):
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(),
                  effect="Luật này có hiệu lực từ ngày 01/01/2020.", day="2020-01-01")
        self.approved("LD-01")
        g_line = _guide_rel(GUIDE_ID, LAW_A_ID, f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.",
                            GUIDE_NUM, "d2", "d54k2")
        self.item("LD-03", GUIDE_NUM, body=self._guide_body(),
                  effect="Nghị định này có hiệu lực từ ngày 01/01/2021.", day="2021-01-01", lines=(g_line,))
        self.approved("LD-03")

        part = f"Thay thế cụm từ tại Điều 54 Luật số {LAW_A}."
        self.item("LD-02", LAW_B, doc_type="luat", extra=(part,), effect="Luật này có hiệu lực từ ngày 01/7/2025.",
                  day="2025-07-01",
                  lines=(b5.relation("amends", LAW_B, part, LAW_B, "d54", target_doc_id=LAW_A_ID,
                                     effective="2025-07-01", partial=True),))
        self.assertEqual([i for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED], [])

        amd = f"Sửa đổi khoản 1 Điều 54 Luật số {LAW_A} như sau."
        self.item("LD-02", LAW_B, doc_type="luat", extra=(amd,), effect="Luật này có hiệu lực từ ngày 30/6/2025.",
                  day="2025-06-30",
                  lines=(b5.relation("amends", LAW_B, amd, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                     effective="2025-06-30"),))
        self.assertEqual(len([i for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED]), 1)

        self.approved("LD-02")
        other_g = "07/2099/NĐ-CP"
        self.item("LD-04", other_g, body=self._guide_body().replace(GUIDE_NUM, other_g),
                  effect="Nghị định này có hiệu lực từ ngày 30/6/2025.", day="2025-06-30",
                  lines=(_guide_rel(doc_id_from_number(other_g), LAW_A_ID,
                                    f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.", other_g, "d2", "d54k2"),))
        self.assertEqual([i for i in self.report("LD-04")["items"] if i["code"] == GUIDANCE_AFFECTED], [])

    def test_reapprove_no_double_count_and_decisions_clear_and_second_amendment_reappears(self):
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(),
                  effect="Luật này có hiệu lực từ ngày 01/01/2095.", day="2095-01-01")
        self.approved("LD-01")
        amd1 = f"Sửa đổi khoản 1 Điều 54 Luật số {LAW_A} như sau."
        self.item("LD-02", LAW_B, doc_type="luat", extra=(amd1,), effect="Luật này có hiệu lực từ ngày 01/3/2097.",
                  day="2097-03-01",
                  lines=(b5.relation("amends", LAW_B, amd1, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                     effective="2097-03-01"),))
        self.approved("LD-02")
        change1 = [r["relation_id"] for r in self.lines("relations.jsonl") if r["type"] == "amends"][0]

        g_line = _guide_rel(GUIDE_ID, LAW_A_ID, f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.",
                            GUIDE_NUM, "d2", "d54k2")
        g_key = f"guides|{GUIDE_ID}#d2|{LAW_A_ID}#d54k2"
        eff_95_nd = "Nghị định này có hiệu lực từ ngày 01/06/2095."
        self.item("LD-03", GUIDE_NUM, body=self._guide_body(), effect=eff_95_nd, day="2095-06-01", lines=(g_line,))
        unaff = {"resolves": {"change": change1, "from": "2097-03-01"}, "note": "không chạm",
                 "checked_at": "2099-05-30"}
        self.approved("LD-03", [ACCEPT_STATUS, {"key": g_key, "action": "override",
                                                "value": {"unaffected_by": [unaff]}, "provenance": _human()}])

        self.item("LD-03", GUIDE_NUM, body=self._guide_body(), content=b"v2", effect=eff_95_nd, day="2095-06-01",
                  row={"download_status": "da_duyet"}, lines=(g_line,))
        self.assertEqual([i for i in self.report("LD-03")["items"] if i["code"] == GUIDANCE_AFFECTED], [])

        self.item("LD-02", LAW_B, doc_type="luat", content=b"v2", extra=(amd1,),
                  effect="Luật này có hiệu lực từ ngày 01/3/2097.", day="2097-03-01",
                  row={"download_status": "da_duyet"},
                  lines=(b5.relation("amends", LAW_B, amd1, LAW_B, "d54k1", target_doc_id=LAW_A_ID,
                                     effective="2097-03-01"),))
        self.assertEqual([i for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED], [])

        amd2 = f"Sửa đổi khoản 2 Điều 54 Luật số {LAW_A} tiếp theo."
        self.item("LD-04", LAW_C, doc_type="luat", extra=(amd2,), effect="Luật này có hiệu lực từ ngày 01/1/2098.",
                  day="2098-01-01",
                  lines=(b5.relation("amends", LAW_C, amd2, LAW_C, "d54k2", target_doc_id=LAW_A_ID,
                                     effective="2098-01-01"),))
        self.assertEqual(len([i for i in self.report("LD-04")["items"] if i["code"] == GUIDANCE_AFFECTED]), 1)

    def test_end_to_end_b5_to_v2_build_and_report_with_chain(self):
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(),
                  effect="Luật này có hiệu lực từ ngày 01/01/2095.", day="2095-01-01")
        self.approved("LD-01")

        scope_c = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        d2_c = f"Hướng dẫn Điều 54 Luật số {LAW_A}."
        body_c = "\n".join(["Điều 1. Phạm vi", scope_c, "Điều 2. Chi tiết", d2_c,
                            "Điều 3. Nội dung khác", "Quy định thêm.", "Điều 4. Hiệu lực", b5.EFFECT])
        self.item("LD-02", GUIDE_NUM, body=body_c, effect="Nghị định này có hiệu lực từ ngày 01/06/2095.",
                  day="2095-06-01",
                  lines=(_guide_rel(GUIDE_ID, LAW_A_ID, scope_c, GUIDE_NUM),
                         _guide_rel(GUIDE_ID, LAW_A_ID, d2_c, GUIDE_NUM, "d2", "d54")))
        self.approved("LD-02", [ACCEPT_STATUS, {"key": f"guides|{LAW_A_ID}", "action": "accept", "note": "chỉ dẫn"}])

        d1_g = f"Hướng dẫn Điều 3 Nghị định số {GUIDE_NUM}."
        body_g = "\n".join(["Điều 1. Hướng dẫn", d1_g, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item("LD-03", CIRC_NUM, doc_type="thong_tu", body=body_g,
                  effect="Thông tư này có hiệu lực từ ngày 01/08/2095.", day="2095-08-01",
                  lines=(_guide_rel(CIRC_ID, GUIDE_ID, d1_g, CIRC_NUM, "d1", "d3"),))
        self.approved("LD-03")

        rep_all = f"Luật số {LAW_B} thay thế Luật số {LAW_A}."
        self.item("LD-04", LAW_B, doc_type="luat", extra=(rep_all,), effect="Luật này có hiệu lực từ ngày 01/3/2097.",
                  day="2097-03-01",
                  lines=(b5.relation("replaces", LAW_B, rep_all, LAW_B, None, target_doc_id=LAW_A_ID,
                                     effective="2097-03-01"),))
        affected_keys = {i["key"] for i in self.report("LD-04")["items"] if i["code"] == GUIDANCE_AFFECTED}
        self.assertIn(f"guides|{CIRC_ID}#d1|{GUIDE_ID}#d3", affected_keys)
        self.approved("LD-04")

        cid_by_doc = {LAW_A_ID: "LD-01", GUIDE_ID: "LD-02", CIRC_ID: "LD-03", LAW_B_ID: "LD-04"}
        updated = []
        for r in self.lines("manifest.jsonl"):
            folder = self.root / "van_ban" / r["domain"] / r["doc_type"]
            text = (self.root / "xu_ly" / cid_by_doc[r["doc_id"]] / "text.md").read_text(encoding="utf-8")
            raw = real_docx(*text.splitlines())
            (folder / r["file_name"]).write_bytes(raw)
            r["file_sha256"] = hashlib.sha256(raw).hexdigest()
            (folder / f"{r['file_name']}.meta.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
            updated.append(r)
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", updated)

        with mock.patch.dict(os.environ, {"DATA_ROOT": str(self.root)}):
            res = v2_build.build(Options.from_env())
            rep = v2_report.build_report(res, catalog=None, as_of=dt.date(2097, 2, 1), chunks_sha256="0",
                                         options=Options.from_env())
        self.assertEqual(res.blocked, [])
        c_chunks = {c["chunk_id"].split("#")[1]: c for c in res.chunks if c["doc_id"] == GUIDE_ID}
        g_chunks = {c["chunk_id"].split("#")[1]: c for c in res.chunks if c["doc_id"] == CIRC_ID}
        self.assertEqual(c_chunks["d3"]["guidance_pending"]["from"], "2097-03-01")
        self.assertIsNone(c_chunks["d3"]["valid_to"])
        self.assertEqual(g_chunks["d1"]["guidance_pending"]["from"], "2097-03-01")
        self.assertIsNone(g_chunks["d1"]["valid_to"])
        self.assertTrue(any(x["doc_id"] == CIRC_ID and x["locator"] == "d1" for x in rep["guidance_pending"]))

    def test_b4_self_expiry_and_unlisted_and_decisions_clear(self):
        # Guided law self-expiry triggers guidance_affected in B4 (change=null)
        end_line = "Luật này có hiệu lực từ ngày 01/01/2095 đến hết ngày 28/02/2097."
        self.item("LD-01", LAW_A, doc_type="luat", body=self._law_a_body(), effect=end_line, day="2095-01-01",
                  proposed={"valid_to": {"value": "2097-02-28", "provenance": b5.quote(end_line, LAW_A)}})
        self.approved("LD-01")
        g_line = _guide_rel(GUIDE_ID, LAW_A_ID, f"Hướng dẫn khoản 2 Điều 54 của Luật số {LAW_A}.",
                            GUIDE_NUM, "d2", "d54")
        self.item("LD-02", GUIDE_NUM, body=self._guide_body(),
                  effect="Nghị định này có hiệu lực từ ngày 01/06/2095.", day="2095-06-01", lines=(g_line,))
        affected = [i for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED]
        self.assertEqual(len(affected), 1)
        self.assertIn("from=2097-03-01", affected[0]["detail"])

        # Adding continues for d2 in B5 clears d2 on re-run of B4; the law ended whole, so the other Điều still wait
        cont = {"type": "continues", "source_doc_id": ADMIN_ID, "source_locator": None,
                "target_doc_id": GUIDE_ID, "target_locator": "d2", "effective_from": None,
                "resolves": {"change": None, "from": "2097-03-01"},
                "provenance": _human(evidence=f"Nghị định số {GUIDE_NUM} tiếp tục có hiệu lực.")}
        self.approved("LD-02", [ACCEPT_STATUS], add_relations=[cont])
        self.item("LD-02", GUIDE_NUM, body=self._guide_body(), content=b"v2",
                  effect="Nghị định này có hiệu lực từ ngày 01/06/2095.", day="2095-06-01",
                  row={"download_status": "da_duyet"}, lines=(g_line,))
        affected = [i for i in self.report("LD-02")["items"] if i["code"] == GUIDANCE_AFFECTED]
        self.assertEqual(len(affected), 1)
        self.assertIn("(tại d1, d3, d4)", affected[0]["detail"])


if __name__ == "__main__":
    unittest.main()
