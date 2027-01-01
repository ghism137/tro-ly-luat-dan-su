"""Independent checks of T093 (spec 002 FR-041 item 2, research R12 and R19). `expectedFailure` marks what the code
does not do yet."""

from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from ingestion.v2_redate import movers, redate
from intake.status_affected import judge
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import DOC, NEW_DOC
from tests.fixtures_t093 import EXPIRED, IN_FORCE, PARTLY, link_move
from tests.test_spec002_t085_check import BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE
from tests.test_spec002_t085_check import _guide_rel as _b5_guide
from tests.test_spec002_t085b_chunks import _CIRC, _CIRC_LINES, _GUIDE, _R1, _guide_rel
from tests.test_spec002_t093_guidance import _2_D2, _A_D1, _ALL, _CIRC_ALL, _CIRC_D1, _D, _END_A, _G, _LAW_2, _Case
from tests.test_spec002_t093_joint import _LATER, _end_2

_LOWER = "09_2099_TT-BLDTBXH"
_MARK, _LATE = "2099-06-01", "2099-09-01"


class LawEndedByItsSourcePageTests(_Case):
    """B4 takes the last day of a law from its saved source page; nothing in the store says what ended it."""

    # FR-041 ý 2: luật hết hiệu lực cả văn bản thì mọi Điều hướng dẫn chờ xác nhận, dù ngày hết lấy từ trang nguồn.
    def test_chunks_and_report_list_the_decree(self):
        law = self._law(valid_to="2097-02-28")
        law["provenance"]["valid_to"] = {"method": "source_page", "evidence": "28/02/2097",
                                         "evidence_file": "trang_nguon.html"}
        self.assertEqual(self._run(law, self._doc(_GUIDE), relations=[_A_D1]), {_GUIDE: _ALL})


class LawEndedByItsSourcePageFlowTests(b5.DataCase):
    # FR-041 ý 4: cùng ca đó qua B4, B5 thật; báo cáo B4 của văn bản hướng dẫn phải nêu.
    def test_b4_names_the_decree(self):
        page = b5.file_name(LAW_A).removesuffix(".docx") + "__nguon.html"
        html = ("<html><body><p>Tình trạng hiệu lực: Hết hiệu lực toàn bộ</p>"
                "<p>Ngày hết hiệu lực: 15/05/2099</p></body></html>")
        self.item("LD-08", LAW_A, doc_type="luat", snapshots={page: html})
        self.approved("LD-08", [])
        self.assertEqual((self.meta(LAW_A_ID)["status"], self.meta(LAW_A_ID)["valid_to"]), (EXPIRED, "2099-05-15"))
        self.item("LD-01", GUIDE_NUM, body=BODY, lines=(_b5_guide(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.assertIn("guidance_affected", {i["code"] for i in self.report()["items"]})


class WaitingListTests(_Case):
    # FR-041 ý 3, 4: `unaffected_by` của một dòng `guides` chỉ gỡ vị trí của dòng đó; B4 nói rõ d2, d3 (không có
    # dòng riêng) phải gỡ bằng cách khác, và chúng vẫn chờ.
    def test_unaffected_by_clears_only_the_place_of_its_line_as_b4_says(self):
        law, guide = self._law(), self._doc(_GUIDE)
        inputs = SimpleNamespace(intake={"doc_id": _GUIDE}, approved_relations=[],
                                 structure={"nodes": [{"locator": loc, "level": "dieu"} for loc in _ALL]})
        [entry] = b4_guidance_affected(inputs, [_A_D1], [_END_A], [law], guide, None)
        self.assertIn("(tại d1, d2, d3)", entry["detail"])
        self.assertIn("unaffected_by cho d1.", entry["detail"])
        self.assertIn("d2, d3 chưa có dòng guides riêng nên không gỡ được bằng unaffected_by, "
                      "chỉ bằng ends_guidance hoặc continues", entry["detail"])
        done = [{"resolves": {"change": _R1, "from": _D}, "note": "không chạm", "checked_at": "2096-05-30"}]
        self.assertEqual(self._run(law, guide, relations=[{**_A_D1, "unaffected_by": done}, _END_A]),
                         {_GUIDE: ["d2", "d3"]})

    # FR-041 ý 4: hai luật cùng tự hết một ngày; B4 của luật thứ hai phải nêu cả thông tư, như B4 của luật thứ nhất.
    def test_two_laws_expiring_on_one_day_are_reported_alike(self):
        laws = [self._law(valid_to="2097-02-28"), self._law(_LAW_2, valid_to="2097-02-28")]
        others = [self._doc(_GUIDE), self._circular()]
        relations = [_A_D1, _guide_rel(_G[1], _GUIDE, _LAW_2, "d1", "d54"), _CIRC_D1]
        named = []
        for own in laws:
            inputs = SimpleNamespace(intake={"doc_id": own["doc_id"]}, approved_relations=[], structure={"nodes": []})
            rest = [m for m in laws if m is not own] + others
            items = b4_guidance_affected(inputs, [], relations, rest, own, self.folder)
            named.append({i["detail"].split()[2] for i in items})
        self.assertEqual(named[0], {_GUIDE, _CIRC})
        self.assertEqual(named[1], named[0])

    def test_joint_waiting_goes_on_two_levels_down_in_any_order(self):
        records = [self._law(), self._law(_LAW_2), self._doc(_GUIDE), self._circular(),
                   self._doc(_LOWER, _CIRC_LINES, doc_type="thong_tu")]
        relations = [_A_D1, _2_D2, _CIRC_D1, _guide_rel(_G[4], _LOWER, _CIRC, "d1", "d1"), _END_A, _end_2(_LATER)]
        expected = {_GUIDE: _ALL, _CIRC: _CIRC_ALL, _LOWER: _CIRC_ALL}
        first = self.build(*records, relations=relations)
        for seed in range(4):
            order = random.Random(seed)
            order.shuffle(records)
            order.shuffle(relations)
            with self.subTest(seed=seed):
                self.assertEqual(self._run(*records, relations=relations), expected)
                self.assertEqual(self.build(*records, relations=relations).guidance_pending, first.guidance_pending)

    def test_texts_guiding_each_other_end_the_search(self):
        back = _guide_rel(_G[4], _GUIDE, _CIRC, "d2", "d1")
        records = (self._law(), self._doc(_GUIDE), self._circular())
        self.assertEqual(self._run(*records, relations=[_A_D1, _CIRC_D1, back, _END_A]),
                         {_GUIDE: _ALL, _CIRC: _CIRC_ALL})


class StatusTests(unittest.TestCase):
    """Text DOC, changed or ended by NEW_DOC from 2099-05-15; a decision then moves NEW_DOC past the mark."""

    def _proof(self, evidence: str) -> dict:
        return {"method": "file_text", "evidence": evidence, "evidence_file": "khac.docx"}

    def _judge(self, metas: dict, relations: list[dict], row: dict):
        moved = {**link_move(_LATE), "relation_id": "3" * 16}
        every = [*relations, moved]
        return judge(DOC, row, [], redate(metas, every)[1], dict, _MARK, moved_by=movers(metas, every),
                     moved={NEW_DOC})

    def _row(self, status: str, proof: dict, **changes) -> dict:
        meta = fm.document_meta(DOC)
        ended = {"valid_to": proof} if "valid_to" in changes else {}
        return {**meta, "status": status, **changes, "provenance": {**meta["provenance"], "status": proof, **ended}}

    # R19: dời ngày phải đổi `status` của văn bản đích, cả khi kho chỉ có VBHN của văn bản bị dời.
    def test_ending_by_a_text_stored_as_its_consolidated_text(self):
        proof = self._proof("Câu thay thế mẫu")
        ends = fm.relation("1" * 16, type="replaces", source_doc_id=NEW_DOC, target_doc_id=DOC, target_locator=None,
                           effective_from="2099-05-15", provenance=proof)
        row = self._row(EXPIRED, proof, valid_to="2099-05-14")
        plain = {NEW_DOC: {"doc_id": NEW_DOC, "valid_from": "2099-05-15"}}
        self.assertEqual(self._judge(plain, [ends], row).result.status, IN_FORCE)
        merged = {"10_VBHN-ABC": {"doc_id": "10_VBHN-ABC", "is_consolidated": True, "consolidates": NEW_DOC,
                                  "valid_from": "2099-05-15"}}
        self.assertEqual(self._judge(merged, [ends], row).result.status, IN_FORCE)

    # Spec 001 FR-014, R19: còn hết hiệu lực một phần vì văn bản khác thì căn cứ phải là câu của văn bản khác đó.
    def test_partly_ended_for_another_reason_takes_the_proof_of_that_reason(self):
        first, second = self._proof("Câu sửa đổi thứ nhất"), self._proof("Câu sửa đổi thứ hai")
        relations = [fm.relation("1" * 16, type="amends", source_doc_id=NEW_DOC, target_doc_id=DOC,
                                 target_locator="d1", effective_from="2099-05-15", provenance=first),
                     fm.relation("2" * 16, type="amends", source_doc_id="08_2099_ND-CP", target_doc_id=DOC,
                                 target_locator="d2", effective_from="2099-05-20", provenance=second)]
        metas = {NEW_DOC: {"doc_id": NEW_DOC, "valid_from": "2099-05-15"}}
        found = self._judge(metas, relations, self._row(PARTLY, first))
        self.assertEqual((found.result.status, found.result.basis[0].quote), (PARTLY, second["evidence"]))
        self.assertTrue(found.row_differs, "the stored proof still quotes the change that was moved")


if __name__ == "__main__":
    unittest.main()
