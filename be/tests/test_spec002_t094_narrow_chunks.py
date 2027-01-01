"""Narrow check of the fix of T094 in the chunks: blocked lines behind a decision, and places cleared of a decree that
was not read (spec 002 FR-041 ý 2 to 4). `expectedFailure` marks what the code does not do yet. Everything is made
up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_build
from ingestion.v2_split import Options
from tests.test_spec002_t085b_chunks import _CIRC, _GUIDE, _LAW_A, _LAW_B, _LAW_C, _R1, _R2, _dec_rel, _guide_rel
from tests.test_spec002_t093_guidance import _A_D1, _A_D2, _D, _END_A, _G
from tests.test_spec002_t093_recheck import _LAST, _Recheck

_RESOLVES = {"change": _R1, "from": _D}


class BlockedLineTests(_Recheck):
    def _decree_ends(self, *relations, **law) -> set[str | None]:
        records = (self._law(**law), self._law(_LAW_B, valid_from=_D), self._law(_LAW_C), self._doc(_GUIDE))
        self.manifest(*records, relations=relations)
        return {c["valid_to"] for c in v2_build.build(Options.from_env()).chunks if c["doc_id"] == _GUIDE}

    _ends = _dec_rel(_R2, "ends_guidance", _GUIDE, _RESOLVES, effective_from=_D)

    def test_the_same_line_twice(self):
        self.assertEqual(self._decree_ends(_A_D1, self._ends, _END_A, _END_A), {_LAST})

    # FR-041 ý 3: dòng bị chặn vì chính `relation_id` sai dạng thì cũng là không đọc được mã: quyết định phải giữ.
    @unittest.expectedFailure
    def test_a_line_whose_id_is_malformed_may_be_the_change(self):
        for bad in (_R1[:-1], _R1[:-1] + "X", _R1 + " "):
            with self.subTest(bad):
                self.assertEqual(self._decree_ends(_A_D1, self._ends, _END_A | {"relation_id": bad}), {_LAST})

    # FR-041 ý 3: `change` null, một trong hai dòng `guides` không đọc được: chưa đối chiếu được thì giữ quyết định.
    @unittest.expectedFailure
    def test_an_unreadable_line_may_be_the_guides_line_of_the_expired_law(self):
        ends = self._ends | {"resolves": {"change": None, "from": _D}}
        other = _guide_rel(_G[1], _GUIDE, _LAW_C, "d2", "d54")
        self.assertEqual(self._decree_ends(_A_D1, other, ends, valid_to=_LAST), {_LAST})
        self.assertEqual(self._decree_ends("{hỏng", other, ends, valid_to=_LAST), {_LAST})


class UnreadDecreeTests(_Recheck):
    """The law is replaced; the decree is read, or its file is blocked; the circular guides the decree."""

    def _waits(self, place: str, decision: dict, *, readable: bool) -> list[str]:
        """Places of the circular with the label; only its Điều 1 has a line, to `place` of the decree."""
        self.setUp()
        decree = self._doc(_GUIDE)
        seen = decree if readable else decree | {"file_sha256": "0" * 64}
        line = _guide_rel(_G[2], _CIRC, _GUIDE, "d1", place)
        result = self.build(self._law(), self._law(_LAW_B, valid_from=_D), seen, self._circular(),
                            relations=[_END_A, _A_D1, _A_D2, line, decision])
        return sorted(c["chunk_id"].split("#")[1] for c in result.chunks
                      if c["doc_id"] == _CIRC and "guidance_pending" in c)

    def _both(self, place: str, decision: dict) -> list[list[str]]:
        return [self._waits(place, decision, readable=readable) for readable in (True, False)]

    def test_one_article_kept_in_force(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, _RESOLVES, target_loc="d2")
        self.assertEqual(self._both("d2", kept), [[], []])
        self.assertEqual(self._both("d1", kept), [["d1"], ["d1"]])

    # FR-041 ý 2: Điều 2 đã hết hiệu lực theo, mọi Điều còn lại vẫn chờ: nghị định chờ toàn bộ, mọi Điều của thông tư
    # phải được liệt kê như khi đọc được nghị định (và như trước lượt sửa).
    @unittest.expectedFailure
    def test_one_article_ended_leaves_the_decree_waiting_as_a_whole(self):
        ended = _dec_rel(_R2, "ends_guidance", _GUIDE, _RESOLVES, target_loc="d2", effective_from=_D)
        self.assertEqual(self._both("d1", ended), [["d1", "d2"]] * 2)

    # FR-041 ý 2: tính theo cùng Điều: khoản 1 được giữ thì phần còn lại của Điều 2 vẫn chờ, thông tư hướng dẫn Điều 2
    # vẫn được liệt kê.
    @unittest.expectedFailure
    def test_one_clause_kept_does_not_clear_the_circular_on_that_article(self):
        kept = _dec_rel(_R2, "continues", _GUIDE, _RESOLVES, target_loc="d2k1")
        self.assertIn("d1", self._waits("d2k1", kept, readable=True))
        self.assertIn("d1", self._waits("d2k1", kept, readable=False))


if __name__ == "__main__":
    unittest.main()
