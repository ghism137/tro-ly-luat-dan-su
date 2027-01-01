"""Independent check of T094: waiting list and lapsed decisions in chunks and B4 when a decree cannot be read, and
when only one of two linked decisions is dropped (spec 002 FR-041 ý 2 to 4, data-model §5 and §9). `expectedFailure`
marks what the code does not do yet. Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_guidance import b4_guidance_affected
from tests.test_ingestion_v2_build import _APPENDIX_LINES, docx
from tests.test_spec002_t085b_chunks import (_CIRC, _GUIDE, _LAW_A, _LAW_B, _R1, _R2, _R3, _dec_rel, _guide_rel,
                                             _quote)
from tests.test_spec002_t093_guidance import _A_D1, _CIRC_D1, _D, _END_A, _G, _PL
from tests.test_spec002_t093_recheck import _LAST, _NEW, _Recheck, _move

_WHOLE = _guide_rel(_G[0], _GUIDE, _LAW_A)  # the decree guides the law as a whole
_RESOLVES = {"change": _R1, "from": _D}


def _later(place: str) -> dict:
    return {"effective_exceptions": [{"locators": [place], "valid_from": "2097-06-01", "provenance": _quote()}]}


def _circular_to(place: str | None, target: str = _GUIDE) -> dict:
    return _guide_rel(_G[2], _CIRC, target, "d1", place)


class LinkedDecisionTests(_Recheck):
    """The decree ended because the law was replaced, the circular ended because the decree did; then the day of the
    replacement moved."""

    _decree = _dec_rel(_R2, "ends_guidance", _GUIDE, _RESOLVES, effective_from=_D)
    _circ = _dec_rel(_R3, "ends_guidance", _CIRC, {"change": _R2, "from": _D}, effective_from=_D)

    def _ends(self, *decisions, moved: bool = True) -> dict[str, set[str | None]]:
        records = (self._law(), self._law(_LAW_B, valid_from=_D), self._doc(_GUIDE), self._circular())
        moves = [_move(_LAW_B, new_valid_from=_NEW)] if moved else []
        result = self.build(*records, relations=[_A_D1, _CIRC_D1, _END_A, *decisions, *moves])
        return {d: {c["valid_to"] for c in result.chunks if c["doc_id"] == d} for d in (_GUIDE, _CIRC)}

    def test_both_end_while_the_day_holds_and_neither_after_it_moved(self):
        self.assertEqual(self._ends(self._decree, self._circ, moved=False), {_GUIDE: {_LAST}, _CIRC: {_LAST}})
        for decisions in ((self._decree, self._circ), (self._decree,), ()):
            self.assertEqual(self._ends(*decisions), {_GUIDE: {None}, _CIRC: {None}})

    # FR-041 ý 3: quyết định của thông tư dựa vào quyết định đã drop của nghị định thì vẫn phải mất tác dụng.
    @unittest.expectedFailure
    def test_dropping_only_the_first_decision_does_not_revive_the_second(self):
        self.assertEqual(self._ends(self._circ), {_GUIDE: {None}, _CIRC: {None}})


class UnreadDecreeTests(_Recheck):
    """The decree is in the store, but its file is blocked (chunks) or was not read (B4)."""

    def _circular_waits(self, *relations, readable: bool, extra: tuple = (), **decree) -> tuple[bool, bool]:
        """(a chunk of the circular has the label, B4 of the law that brings the change names the circular)."""
        record = self._doc(_GUIDE, **decree)
        stored = [self._law(), record, self._circular(), *extra]
        seen = record if readable else record | {"file_sha256": "0" * 64}
        result = self.build(self._law(), seen, self._circular(), *extra, relations=[_END_A, *relations])
        inputs = SimpleNamespace(intake={"doc_id": _LAW_B}, approved_relations=[], structure={"nodes": []})
        items = b4_guidance_affected(inputs, [_END_A], list(relations), stored, self._law(_LAW_B, valid_from=_D),
                                     self.folder if readable else None)
        return (any(c["doc_id"] == _CIRC and "guidance_pending" in c for c in result.chunks),
                any(_CIRC in i["detail"] for i in items))

    def test_circular_waits_when_the_decree_is_read(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, _RESOLVES, target_loc="d1")
        for relations, decree in (((_WHOLE, _circular_to("d2k2")), _later("d2k2")),
                                  ((_A_D1, _circular_to("d2"), kept), {})):
            self.assertEqual(self._circular_waits(*relations, readable=True, **decree), (True, True))

    def test_circular_waits_when_an_unread_decree_has_no_later_place(self):
        self.assertEqual(self._circular_waits(_WHOLE, _circular_to("d2k2"), readable=False), (True, True))

    # FR-041 ý 2, 4: một khoản mới của nghị định không gỡ cả Điều; đọc được thì thông tư chờ, không đọc được thì mất.
    @unittest.expectedFailure
    def test_one_later_clause_does_not_hide_the_circular(self):
        found = self._circular_waits(_WHOLE, _circular_to("d2k2"), readable=False, **_later("d2k2"))
        self.assertEqual(found, (True, True))

    def _appendix(self, readable: bool) -> tuple[bool, bool]:
        appendix = self.add(_PL, docx(*_APPENDIX_LINES), doc_type="phu_luc", parent_doc_id=_GUIDE,
                            valid_from="2095-06-01", issued_date="2095-05-01")
        return self._circular_waits(_WHOLE, _circular_to(None, _PL), readable=readable, extra=(appendix,),
                                    **_later("d2"))

    def test_circular_guiding_an_appendix_of_a_read_decree(self):
        self.assertEqual(self._appendix(readable=True), (True, True))

    # FR-041 ý 4: thông tư hướng dẫn phụ lục của nghị định bị chặn: B4 nêu, chunk không có nhãn.
    @unittest.expectedFailure
    def test_circular_guiding_an_appendix_of_a_blocked_decree(self):
        self.assertEqual(self._appendix(readable=False), (True, True))

    # FR-041 ý 3: `continues` cho Điều 1 chỉ giữ Điều 1; nghị định không đọc được thì cả nhánh Điều 2 mất nhãn.
    @unittest.expectedFailure
    def test_continues_for_one_article_leaves_the_others_waiting(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, _RESOLVES, target_loc="d1")
        self.assertEqual(self._circular_waits(_A_D1, _circular_to("d2"), kept, readable=False), (True, True))

    # FR-041 ý 3: như trên, với `unaffected_by` ở dòng của Điều 1.
    @unittest.expectedFailure
    def test_unaffected_line_of_one_article_leaves_the_others_waiting(self):
        line = {**_A_D1, "unaffected_by": [{"resolves": _RESOLVES, "note": "không chạm", "checked_at": "2096-05-30"}]}
        self.assertEqual(self._circular_waits(line, _circular_to("d2"), readable=False), (True, True))


class LastDayTests(_Recheck):
    # data-model §9: một văn bản ghi `valid_to` 9999-12-31 (B5 nhận "đến hết năm 9999") không được làm hỏng cả lần chia
    # chunk; nay `day_after` ném OverflowError.
    @unittest.expectedFailure
    def test_last_possible_day_does_not_stop_the_build(self):
        self.assertTrue(self.build(self._law(valid_to="9999-12-31"), relations=[]).chunks)


if __name__ == "__main__":
    unittest.main()
