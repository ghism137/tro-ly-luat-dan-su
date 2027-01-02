"""Narrow check of the fix of T094 through B4 and B5: a decision whose change, or whose `guides` line, stands on a
blocked line of `relations.jsonl` (spec 002 FR-041 ý 3, 4). `expectedFailure` marks what the code does not do yet.
Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS
from tests.fixtures_t093 import EXPIRED, IN_FORCE, effect
from tests.test_spec002_t085_check import BODY, GUIDE_ID, GUIDE_NUM, LAW_A, LAW_A_ID, SCOPE, _guide_rel
from tests.test_spec002_t092a_resolves import _ends
from tests.test_spec002_t093_recheck_flow import _DAY, _Flow

CODE = "decision_lapsed"
_LAW_2 = "13/2095/QH21"
_AGAIN = {"content": b"v2", "row": {"download_status": "da_duyet"}}


class _Blocked(_Flow):
    def _break(self, wanted) -> None:
        rows = self.lines("relations.jsonl")
        for row in rows:
            if wanted(row):
                row["unknown_field"] = 1
        fm.write_jsonl(self.root / "van_ban" / "relations.jsonl", rows)

    def _details(self, catalog_id: str) -> str:
        return " ".join(i["detail"] for i in self.report(catalog_id)["items"] if i["code"] == CODE)

    def _accepts(self, catalog_id: str) -> list[dict]:
        """`accept` with a note for every entry that blocks."""
        return [ACCEPT_STATUS if i["key"] == "status" else {"key": i["key"], "action": "accept", "note": "đã xem"}
                for i in self.report(catalog_id)["items"] if i["severity"] == "block"]

    def _amend_the_decree(self):
        """LD-05 changes one Khoản of the decree, so B5 concludes the `status` of the decree again."""
        number, sentence = "21/2099/NĐ-CP", f"Sửa đổi khoản 1 Điều 1 của Nghị định số {GUIDE_NUM} như sau."
        line = b5.relation("amends", number, sentence, number, "d1k1", target_doc_id=GUIDE_ID)
        self.item("LD-05", number, extra=(sentence,), lines=(line,))
        return self.approved("LD-05", self._accepts("LD-05"))


class BlockedChangeTests(_Blocked):
    def test_b5_keeps_the_end_of_the_decree_and_writes_no_mark(self):
        change = self._ended()
        self._break(lambda row: row["relation_id"] == change)
        self._amend_the_decree()
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))
        self.b4("LD-01")
        self.assertIn("chưa đối chiếu được", self._details("LD-01"))
        self.reapprove("LD-01")
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))
        before = self.files()
        self.assertFalse(self.approve("LD-01").changed)
        self.assertEqual(self.files(), before)
        for name, data in before.items():
            for mark in (b'"change_blocked"', b'"blocked"'):
                self.assertNotIn(mark, data, name)

    # FR-041 ý 3, 4: duyệt lại văn bản sửa đổi làm dòng bị chặn đổi mã: B4 nói quyết định vẫn giữ, B5 bỏ quyết định và
    # đổi nghị định thành còn hiệu lực.
    @unittest.expectedFailure
    def test_b4_says_what_b5_does_when_the_blocked_change_gets_another_id(self):
        change = self._ended()
        self._break(lambda row: row["relation_id"] == change)
        sentence = f"Sửa đổi Điều 2 của Luật số {LAW_A}."
        line = b5.relation("amends", b5.NEW, sentence, b5.NEW, "d2", effective=_DAY, target_doc_id=LAW_A_ID)
        self.item("LD-02", b5.NEW, doc_type="luat", extra=(sentence,), effect=effect(_DAY), day=_DAY, lines=(line,),
                  **_AGAIN)
        told, flag = self._details("LD-02"), self.flag("LD-02", GUIDE_ID)
        self.approved("LD-02", self._accepts("LD-02"))
        self.assertEqual(self.state(GUIDE_ID), (IN_FORCE, None))
        self.assertEqual(("không còn hiệu lực" in told, flag is not None), (True, True))

    # data-model §5: lần duyệt dở chạy lại phải xong như thường; số dòng bị chặn trong `detail` đổi theo file đã ghi dở
    # nên B5 từ chối.
    @unittest.expectedFailure
    def test_a_stopped_approval_goes_on_when_the_blocked_line_moves(self):
        change = self._ended()
        self._break(lambda row: row["relation_id"] == change)
        scope = f"Nghị định này quy định chi tiết Điều 1, Điều 2, Điều 3, Điều 4, Điều 5 của Luật số {LAW_A}."
        lines = tuple(_guide_rel(GUIDE_ID, scope, GUIDE_NUM, "d1", f"d{n}") for n in range(1, 6))
        self.item("LD-01", GUIDE_NUM, body=BODY.replace(SCOPE, scope), lines=lines, **_AGAIN)
        self.review("LD-01", self._accepts("LD-01"))
        with mock.patch.object(b5_approve, "update_row", side_effect=OSError("disk full")):
            self.assertRaises(OSError, self.approve, "LD-01")
        self.assertTrue(self.approve("LD-01").changed)


class BlockedGuidesLineTests(_Blocked):
    """The decree guides two laws; the first expired by itself and `ends_guidance` (change null) ended the decree."""

    def _ended_by_itself(self) -> None:
        sentence = "Luật này có hiệu lực từ ngày 01 tháng 5 năm 2099 đến hết ngày 14 tháng 5 năm 2099."
        last = {"valid_to": {"value": "2099-05-14", "provenance": b5.quote(sentence, LAW_A)}}
        self.item("LD-08", LAW_A, doc_type="luat", extra=(sentence,), proposed=last)
        self.approved("LD-08", self._accepts("LD-08"))
        self.item("LD-07", _LAW_2, doc_type="luat")
        self.approved("LD-07")
        second = f"Nghị định này quy định chi tiết Điều 2 của Luật số {_LAW_2}."
        lines = (_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),
                 _guide_rel(GUIDE_ID, second, GUIDE_NUM, "d1", "d2") | {"target_doc_id": doc_id_from_number(_LAW_2)})
        self.item("LD-01", GUIDE_NUM, body=BODY.replace(SCOPE, f"1. {SCOPE}\n2. {second}"), lines=lines)
        self.approved("LD-01", self._accepts("LD-01"), add_relations=[_ends(None)])

    def test_the_decree_stays_ended(self):
        self._ended_by_itself()
        self._amend_the_decree()
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))

    # FR-041 ý 3: dòng `guides` bị chặn vì lỗi thì không phải là mất; nay ngày `from` bị coi là không còn khớp, quyết
    # định bị bỏ và B5 xóa `valid_to` của nghị định.
    @unittest.expectedFailure
    def test_a_blocked_guides_line_does_not_revive_the_decree(self):
        self._ended_by_itself()
        self._break(lambda row: row["type"] == "guides" and row["target_doc_id"] == LAW_A_ID)
        self._amend_the_decree()
        self.assertEqual(self.state(GUIDE_ID), (EXPIRED, "2099-05-14"))


if __name__ == "__main__":
    unittest.main()
