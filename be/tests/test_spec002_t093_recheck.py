"""Second independent check of T092 and T093: waiting list and lapsed decisions in chunks and B4 (spec 002 FR-041
items 2 to 4, research R12). `expectedFailure` marks what the code does not do yet. Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from intake.b4_guidance_refs import article_of
from intake.structure import parse_document
from tests import fixtures_manifest as fm
from tests.fixtures_t093 import link_move
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import (_CIRC, _GUIDE, _GUIDE_LINES, _GUIDE_VBHN, _LAW_A, _LAW_B, _LAW_LINES,
                                             _OTHER, _R1, _R2, _R3, _R4, _dec_rel, _guide_rel, _quote)
from tests.test_spec002_t093_guidance import _A_D1, _ALL, _CIRC_ALL, _CIRC_D1, _D, _END_A, _G, _PL, _Case, _change

_LAST, _NEW = "2097-02-28", "2097-05-01"  # the last day before _D; the day a later decision moves a change to
_LAW_VBHN = "05_VBHN-VPQH"


def _move(target: str, **days) -> dict:
    return {**link_move(_NEW), "relation_id": _R4, "target_doc_id": target, "effective_from": "2097-01-01",
            "new_valid_from": None, "new_valid_to": None, **days}


class _Recheck(_Case):
    def _merged(self, doc_id: str, original: str, lines: tuple[str, ...], **changes) -> dict:
        proof = {**fm.document_meta(doc_id)["provenance"], "consolidates": _quote(original),
                 "consolidated_through": _quote(_OTHER)}
        return self._doc(doc_id, lines, doc_type="vbhn", is_consolidated=True, consolidates=original,
                         consolidated_through=[_OTHER], provenance=proof, **changes)

    def _state(self, doc_id: str, *records, relations) -> dict[str, tuple[str | None, str | None]]:
        """locator -> (`valid_to`, the day the chunk waits from) of `doc_id`."""
        chunks = self._by_loc(self.build(*records, relations=relations), doc_id)
        return {loc: (c["valid_to"], c.get("guidance_pending", {}).get("from")) for loc, c in chunks.items()}


class SelfExpiryMovedTests(_Recheck):
    """The guided law expires by itself; `ends_guidance` (change null) was recorded; then the expiry moves."""

    _ends = _dec_rel(_R2, "ends_guidance", _GUIDE, {"change": None, "from": _D}, effective_from=_D)

    def _decree(self, law: dict) -> dict:
        move = _move(_LAW_A, new_valid_to="2098-02-28")
        return self._state(_GUIDE, law, self._doc(_GUIDE), relations=[_A_D1, self._ends, move])

    def test_law_stored_as_itself(self):
        self.assertEqual(self._decree(self._law(valid_to=_LAST)), dict.fromkeys(_ALL, (None, "2098-03-01")))

    # FR-041 ý 3: thay đổi bị dời thì quyết định cũ thôi tác dụng, cả khi kho chỉ có VBHN của luật được hướng dẫn.
    @unittest.expectedFailure
    def test_law_stored_only_as_its_consolidated_text(self):
        law = self._merged(_LAW_VBHN, _LAW_A, _LAW_LINES, valid_to=_LAST)
        self.assertEqual(self._decree(law), dict.fromkeys(_ALL, (None, "2098-03-01")))


class ChainedExpiryTests(_Recheck):
    # FR-041 ý 3: `continues` của nghị định mất tác dụng thì ngày cuối của nó cũng mất; `ends_guidance` của thông tư
    # dựa vào ngày cuối đó phải thôi tác dụng theo.
    @unittest.expectedFailure
    def test_decision_on_the_end_of_a_lapsed_continues_lapses_too(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, {"change": _R1, "from": _D}, effective_to="2097-12-31")
        ends = _dec_rel(_R3, "ends_guidance", _CIRC, {"change": None, "from": "2098-01-01"},
                        effective_from="2098-01-01")
        records = (self._law(), self._law(_LAW_B, valid_from=_D), self._doc(_GUIDE), self._circular())
        relations = [_A_D1, _CIRC_D1, _END_A, kept, ends, _move(_LAW_B, new_valid_from=_NEW)]
        self.assertEqual(self._state(_GUIDE, *records, relations=relations), dict.fromkeys(_ALL, (None, _NEW)))
        self.assertEqual(self._state(_CIRC, *records, relations=relations), dict.fromkeys(_CIRC_ALL, (None, _NEW)))


class ConsolidatedDecreeTests(_Recheck):
    # FR-041 ý 3: B4 của VBHN bảo thêm `ends_guidance` cho chính VBHN; ghi vậy thì văn bản gốc hết chờ mà vẫn còn
    # hiệu lực, không nhãn.
    @unittest.expectedFailure
    def test_a_decision_on_the_consolidated_text_does_not_silence_the_original(self):
        ends = _dec_rel(_R2, "ends_guidance", _GUIDE_VBHN, {"change": _R1, "from": _D}, effective_from=_D)
        records = (self._law(), self._doc(_GUIDE), self._merged(_GUIDE_VBHN, _GUIDE, _GUIDE_LINES))
        found = self._state(_GUIDE, *records, relations=[_A_D1, _END_A, ends])
        self.assertNotIn((None, None), set(found.values()))

    def _circular_waits(self, *decrees) -> set[str]:
        rewritten = _change("amends", _GUIDE, "d2", _R2) | {"source_doc_id": _OTHER}
        found = self._state(_CIRC, self._law(), self._circular(), *decrees,
                            relations=[_A_D1, _CIRC_D1, _END_A, rewritten])
        return {loc for loc, (_, day) in found.items() if day}

    def test_decree_with_a_rewritten_article_does_not_wait_whole(self):
        self.assertEqual(self._circular_waits(self._merged(_GUIDE_VBHN, _GUIDE, _GUIDE_LINES)), {"d1"})

    # FR-041 ý 2: Điều 2 đã viết lại từ ngày D nên nghị định không chờ toàn bộ; có thêm bản gốc trong kho thì kết
    # quả không được khác.
    @unittest.expectedFailure
    def test_the_same_when_the_original_is_stored_too(self):
        merged = self._merged(_GUIDE_VBHN, _GUIDE, _GUIDE_LINES)
        self.assertEqual(self._circular_waits(self._doc(_GUIDE), merged), {"d1"})


class PositionLastsLongerTests(_Recheck):
    """"… hết hiệu lực từ ngày X, riêng Điều … có hiệu lực đến hết ngày Y": Y is after X."""

    _far = "2099-01-01"

    def _longer(self, *places: str, valid_to: str = _far) -> dict:
        return {"locators": list(places), "valid_from": "2095-06-01", "valid_to": valid_to, "provenance": _quote()}

    def _both(self, guide: dict) -> tuple[set[str], set[str]]:
        """Điều of the decree that wait, in the IngestReport and in B4 of that decree."""
        law = self._law()
        lines = [_guide_rel(_G[n], _GUIDE, _LAW_A, loc, "d54") for n, loc in enumerate(_ALL)]
        result = self.build(law, guide, relations=[*lines, _END_A])
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        nodes = parse_document("\n".join(_GUIDE_LINES), "standard").nodes
        inputs = SimpleNamespace(intake={"doc_id": _GUIDE}, approved_relations=[], structure={"nodes": nodes})
        items = b4_guidance_affected(inputs, lines, [_END_A], [law], guide, None)
        said = [i["detail"].split("(tại ")[1].split(")")[0].split(", ") for i in items]
        return ({article_of(x["locator"]) for x in result.guidance_pending},
                {article_of(loc) for locs in said for loc in locs})

    def test_an_article_that_ends_earlier_is_listed_by_neither(self):
        self.assertEqual(self._both(self._doc(_GUIDE, effective_exceptions=[self._longer("d3", valid_to=_LAST)])),
                         ({"d1", "d2"}, {"d1", "d2"}))

    # FR-041 ý 4, R12: Điều còn hiệu lực lâu hơn cả văn bản thì vẫn đang chờ; B4 lấy ngày chung nên bỏ sót.
    @unittest.expectedFailure
    def test_b4_lists_the_article_that_outlives_its_text(self):
        guide = self._doc(_GUIDE, valid_to=_LAST, effective_exceptions=[self._longer("d3")])
        self.assertEqual(self._both(guide), ({"d3"}, {"d3"}))

    # R12: vị trí cụ thể hơn thắng (Khoản 2 thắng Điều 2); B4 lấy ngày sớm nhất.
    @unittest.expectedFailure
    def test_b4_takes_the_day_of_the_narrower_position(self):
        guide = self._doc(_GUIDE, effective_exceptions=[self._longer("d2", valid_to=_LAST), self._longer("d2k2")])
        self.assertEqual(self._both(guide), (set(_ALL), set(_ALL)))

    # FR-041 ý 2: Điều 54 của luật tự hết sau cả luật; đó là một thay đổi, phần hướng dẫn nó phải chờ lại từ ngày đó.
    @unittest.expectedFailure
    def test_guided_article_that_outlives_its_law_is_a_change_when_it_ends(self):
        law = self._law(valid_to=_LAST, effective_exceptions=[self._longer("d54")])
        done = [{"resolves": {"change": None, "from": _D}, "note": "Điều 54 còn", "checked_at": "2096-05-30"}]
        found = self._state(_GUIDE, law, self._doc(_GUIDE), relations=[{**_A_D1, "unaffected_by": done}])
        self.assertEqual(found["d1"], (None, "2099-01-02"))


class CopiedEndOfAnAppendixTests(_Recheck):
    # R12: `valid_to` chép từ quan hệ dời theo quan hệ đó; bản ghi phụ lục tách riêng chép cùng ngày, cùng căn cứ.
    @unittest.expectedFailure
    def test_it_moves_with_the_end_of_the_parent(self):
        ends = _change("replaces", _GUIDE, None)
        guide = self._doc(_GUIDE)
        appendix = self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                            valid_from="2095-06-01", issued_date="2095-05-01")
        for record in (guide, appendix):
            record["valid_to"] = _LAST
            record["provenance"]["valid_to"] = ends["provenance"]
        result = self.build(self._law(_LAW_B, valid_from=_D), guide, appendix,
                            relations=[ends, _move(_LAW_B, new_valid_from=_NEW)])
        self.assertEqual({c["valid_to"] for c in self._by_loc(result).values()}, {"2097-04-30"})


if __name__ == "__main__":
    unittest.main()
