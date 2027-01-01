"""Independent checks of T092 in chunk dates and in the waiting list, which B4 and the IngestReport must give alike
(spec 002 research R12, FR-041 items 2, 4). `expectedFailure` marks what the code does not do yet."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from intake.structure import parse_document
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import _GUIDE, _GUIDE_LINES, _LAW_A, _LAW_B, _LAW_LINES, _OTHER
from tests.test_spec002_t085b_chunks import _guide_rel, _quote
from tests.test_spec002_t092b_redate import _ACT, _LAW, _LINES, _R1, _amend, _resched
from tests.test_spec002_t092b_redate import _Case as _RedateCase
from tests.test_spec002_t093_guidance import _A_D1, _D, _G, _PL, _change
from tests.test_spec002_t093_guidance import _Case as _WaitingCase

_MERGED_ACT, _FIRST = "05_VBHN-ABC", "03_2099_ND-CP"
_BIG = " ".join(["Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."] * 12)


class AmenderStoredAsMergedTextTests(_RedateCase):
    """The amender is in the store only as its consolidated text; its relations name the original (FR-016)."""

    def _end(self, new: str, merged: bool) -> tuple[str, str | None]:
        """(first day of the amender's own chunks, last day of the law it repeals)."""
        actor = self._actor()
        if merged:
            proof = {**fm.document_meta(_MERGED_ACT)["provenance"], "consolidates": _quote(_ACT),
                     "consolidated_through": _quote(_FIRST)}
            actor = self.add(_MERGED_ACT, docx(*_LINES), doc_type="vbhn", is_consolidated=True, consolidates=_ACT,
                             consolidated_through=[_FIRST], valid_from="2099-06-01", provenance=proof)
        result = self._run(self._law(), actor, relations=[_amend(loc=None, rtype="repeals"), _resched(new)])
        return self._dates(result, actor["doc_id"])["d1"][0], self._dates(result, _LAW)["d1"][1]

    # R12: quan hệ có nguồn là văn bản bị dời ngày tính theo ngày mới, cả khi kho chỉ có VBHN của văn bản đó.
    @unittest.expectedFailure
    def test_its_repeal_moves_with_it(self):
        for new, last in (("2099-09-01", "2099-08-31"), ("2099-05-01", "2099-04-30")):
            with self.subTest(new=new):
                self.assertEqual(self._end(new, merged=False), (new, last))
                self.assertEqual(self._end(new, merged=True), (new, last))


class PointLabelTests(_RedateCase):
    def test_point_of_an_article_without_clauses_marks_only_its_chunk(self):
        law = self.add(_LAW, docx("Điều 1. Danh mục mẫu", "Các loại gồm:", *(f"{x}) {_BIG}" for x in "abcd")),
                       issued_date="2099-01-01")
        for place, marked in (("d1pa", ["d1pa-pc"]), ("d1pd", ["d1pd"])):
            with self.subTest(place=place):
                line = fm.relation(_R1, type="suspends", source_doc_id=_ACT, target_doc_id=_LAW, target_locator=place,
                                   effective_from="2099-06-01", effective_to=None)
                result = self._run(law, relations=[line])
                self.assertEqual([c["chunk_id"].split("#")[1] for c in result.chunks if c["effect_refs"]], marked)


class SameListTests(_WaitingCase):
    def _b4(self, own: dict, lines: tuple, checked: list, stored: list, others: list) -> set[str]:
        """Places B4 names for the guiding decree while `own` is under review."""
        inputs = SimpleNamespace(intake={"doc_id": own["doc_id"]}, approved_relations=stored,
                                 structure={"nodes": parse_document("\n".join(lines), "standard").nodes})
        items = b4_guidance_affected(inputs, checked, stored, others, own, self.folder)
        said = [i["detail"].split("(tại ")[1].split(")")[0] for i in items if "(tại " in i["detail"]]
        return {place for part in said for place in part.split(", ")}

    def _ingest(self, *records, relations) -> set[str]:
        result = self.build(*records, relations=relations)
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        return {x["locator"] for x in result.guidance_pending if x["doc_id"] == _GUIDE}

    # FR-041 ý 4: B4 cũng phải nêu phần chờ xác nhận nằm ở phụ lục lưu riêng, như IngestReport.
    @unittest.expectedFailure
    def test_separate_appendix(self):
        law, guide = self._law(), self._doc(_GUIDE)
        appendix = self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                            valid_from="2095-06-01", issued_date="2095-05-01")
        line, change = _guide_rel(_G[2], _PL, _LAW_A, None, "d54"), _change("amends", _LAW_A, "d54")
        self.assertEqual(self._ingest(law, guide, appendix, relations=[line, change]), {"pl01"})
        by = self._doc(_LAW_B, _LAW_LINES, doc_type="luat", valid_from=_D)
        self.assertEqual(self._b4(by, _LAW_LINES, [change], [line], [law, guide, appendix]), {"pl01"})

    # FR-041 ý 2, 4: Điều có hiệu lực riêng sớm hơn ngày chung và trước D thì đang chờ; B4 lấy ngày chung nên bỏ sót.
    @unittest.expectedFailure
    def test_article_in_force_before_the_rest_of_its_text(self):
        early = [{"locators": ["d1"], "valid_from": "2096-01-01", "provenance": _quote()}]
        law, guide = self._law(), self._doc(_GUIDE, valid_from="2097-06-01", effective_exceptions=early)
        change = _change("amends", _LAW_A, "d54")
        self.assertEqual(self._ingest(law, guide, relations=[_A_D1, change]), {"d1"})
        self.assertEqual(self._b4(guide, _GUIDE_LINES, [_A_D1], [change], [law]), {"d1"})

    # FR-041 ý 3: phần đã hết trước ngày D (ở đây bị sửa trọn Điều từ trước) thì không liệt kê; B4 vẫn nêu.
    @unittest.expectedFailure
    def test_article_already_replaced_by_an_earlier_amendment(self):
        law, guide = self._law(), self._doc(_GUIDE)
        earlier = fm.relation(_G[4], type="amends", source_doc_id=_OTHER, target_doc_id=_GUIDE, target_locator="d1",
                              effective_from="2096-05-01")
        stored = [earlier, _change("amends", _LAW_A, "d54")]
        self.assertEqual(self._ingest(law, guide, relations=[_A_D1, *stored]), set())
        self.assertEqual(self._b4(guide, _GUIDE_LINES, [_A_D1], stored, [law]), set())


class AppendixLineTests(_WaitingCase):
    # FR-041 ý 2: dòng tới phụ lục của luật (`__plNN`) không phải dòng tới cả luật; sửa Điều 54 không chạm phụ lục.
    @unittest.expectedFailure
    def test_line_to_an_appendix_of_the_law_is_not_a_line_to_the_whole_law(self):
        line = _guide_rel(_G[2], _GUIDE, f"{_LAW_A}__pl01", "d1")
        change = _change("amends", _LAW_A, "d54")
        self.assertEqual(self._run(self._law(), self._doc(_GUIDE), relations=[line, change]), {})

    def test_change_of_that_appendix_reaches_the_line(self):
        line = _guide_rel(_G[2], _GUIDE, _LAW_A, "d1", "pl01")
        for target, place in ((_LAW_A, "pl01"), (f"{_LAW_A}__pl01", None)):
            with self.subTest(target=target):
                relations = [line, _change("amends", target, place)]
                self.assertEqual(self._run(self._law(), self._doc(_GUIDE), relations=relations), {_GUIDE: ["d1"]})


if __name__ == "__main__":
    unittest.main()
