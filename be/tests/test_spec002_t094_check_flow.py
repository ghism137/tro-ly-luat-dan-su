"""Independent check of T094 through B4 and B5: linked decisions after one of them is dropped, and an exception to the
end of one place (spec 002 FR-016 ý 11 and 12, FR-041 ý 3 and 4, spec 001 FR-033). `expectedFailure` marks what the
code does not do yet. Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b5_approve import ApproveError
from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, NUM
from tests.fixtures_t093 import EXPIRED, IN_FORCE
from tests.test_spec002_t085_check import GUIDE_ID, GUIDE_NUM, _guide_rel, _human
from tests.test_spec002_t092a_resolves import _ends
from tests.test_spec002_t093_recheck_flow import _LATE, _Flow

_CIRC_NUM = "08/2099/TT-BXX"
_CIRC_ID = doc_id_from_number(_CIRC_NUM)
_CIRC_SCOPE = f"Thông tư này hướng dẫn Điều 1 của Nghị định số {GUIDE_NUM}."


class LinkedDecisionFlowTests(_Flow):
    """The decree ended with the amended law, the circular ended with the decree; LD-03 then moves the amendment."""

    def _status(self, catalog_id: str) -> list[dict]:
        return [ACCEPT_STATUS] if any(i["key"] == "status" for i in self.b4(catalog_id)["items"]) else []

    def _moved(self) -> list[str]:
        """Keys of the `decision_lapsed` items B4 shows for LD-03."""
        self._ended()
        [first] = [r for r in self.lines("relations.jsonl") if r["type"] == "ends_guidance"]
        body = "\n".join(["Điều 1. Phạm vi điều chỉnh", _CIRC_SCOPE, "Điều 2. Hiệu lực", b5.EFFECT])
        line = _guide_rel(_CIRC_ID, _CIRC_SCOPE, _CIRC_NUM, "d1", "d1") | {"target_doc_id": GUIDE_ID}
        self.item("LD-05", _CIRC_NUM, doc_type="thong_tu", body=body, lines=(line,))
        second = _ends(first["relation_id"]) | {
            "target_doc_id": _CIRC_ID, "provenance": _human(f"Thông tư số {_CIRC_NUM} hết hiệu lực theo.")}
        self.approved("LD-05", self._status("LD-05"), add_relations=[second])
        self.assertEqual((self.state(GUIDE_ID)[0], self.state(_CIRC_ID)[0]), (EXPIRED, EXPIRED))
        self.decide(_LATE, approve=False)
        return [i["key"] for i in self.b4("LD-03")["items"] if i["code"] == "decision_lapsed"]

    def _drop(self, *doc_ids: str) -> tuple:
        keys = [k for k in self._moved() if any(d in k for d in doc_ids)]
        self.assertEqual(len(keys), len(doc_ids))
        self.approved("LD-03", [*self._status("LD-03"), *({"key": k, "action": "drop", "note": "cũ"} for k in keys)])
        return self.state(GUIDE_ID), self.state(_CIRC_ID)

    def test_dropping_both_or_only_the_second_leaves_both_in_force(self):
        for dropped in ((GUIDE_ID, _CIRC_ID), (_CIRC_ID,)):
            with self.subTest(dropped=dropped):
                self.setUp()
                self.assertEqual(self._drop(*dropped), ((IN_FORCE, None), (IN_FORCE, None)))

    # FR-041 ý 3, 4: làm đúng `detail` (drop) cho nghị định trước thì thông tư lại thành hết hiệu lực toàn bộ.
    @unittest.expectedFailure
    def test_dropping_only_the_first_leaves_both_in_force(self):
        self.assertEqual(self._drop(GUIDE_ID), ((IN_FORCE, None), (IN_FORCE, None)))


class PlaceEndTests(b5.DataCase):
    """Khoản 2 of Điều 5 ends; the reviewer records it as the `detail` of B4 says."""

    def _approve(self, sentence: str, *exceptions: dict) -> dict:
        self.item(body="\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", b5.EFFECT, "Điều 5. Mẫu",
                                  "1. Nội dung khác.", f"2. {sentence}"]))
        proof = {"action": "override", "provenance": b5.quote(sentence, NUM, "file_text")}
        end = {"locators": ["d5k2"], "valid_from": "2099-05-01", "valid_to": "2100-12-30"}
        self.approved("LD-01", [ACCEPT_STATUS, {"key": "effective_exceptions|d5k2", "value": end, **proof},
                                *({**e, **proof} for e in exceptions)])
        return self.meta()

    def test_end_of_this_clause_is_recorded(self):
        meta = self._approve("Khoản này không còn hiệu lực từ ngày 31/12/2100.")
        self.assertEqual([(e["locators"], e["valid_to"]) for e in meta["effective_exceptions"]],
                         [(["d5k2"], "2100-12-30")])

    # FR-016 ý 11, spec 001 FR-033: B4 đòi ghi ngoại lệ của khoản này, B5 lại từ chối; chỉ còn cách drop, mất ngoại lệ.
    @unittest.expectedFailure
    def test_exception_to_the_end_of_this_clause_can_be_recorded(self):
        exception = {"key": "d5k2", "value": {"locators": None, "condition": "trường hợp mẫu", "until": None}}
        try:
            meta = self._approve("Khoản này không còn hiệu lực từ ngày 31/12/2100, trừ trường hợp mẫu.", exception)
        except ApproveError as error:
            self.fail(str(error))
        self.assertEqual([e["condition"] for e in meta["expiry_exceptions"]], ["trường hợp mẫu"])


if __name__ == "__main__":
    unittest.main()
