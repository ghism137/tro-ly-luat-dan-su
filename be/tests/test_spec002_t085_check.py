"""Independent checks of T085 in B4 and B5 (spec 001 FR-037, spec 002 FR-041 items 1, 3, 7; data-model §4, §5)."""

from __future__ import annotations

import hashlib
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_guidance import GUIDES_MISSING, GUIDES_UNLISTED
from intake.b5_approve import ApproveError
from intake.ids import doc_id_from_number
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS

LAW_A = "10/2095/QH21"
LAW_A_ID = doc_id_from_number(LAW_A)
GUIDE_NUM = "06/2099/NĐ-CP"
GUIDE_ID = doc_id_from_number(GUIDE_NUM)
OTHER_NUM = "07/2099/NĐ-CP"
ADMIN_ID = doc_id_from_number("12/2099/QĐ-TTg")
SCOPE = f"Nghị định này quy định chi tiết Điều 1 của Luật số {LAW_A}."
BODY = "\n".join(["Điều 1. Phạm vi điều chỉnh", SCOPE, "Điều 2. Hiệu lực", b5.EFFECT])
KEY = f"guides|{GUIDE_ID}#d1|{LAW_A_ID}#d1"
ACCEPT_DOC = {"key": GUIDE_ID, "action": "accept"}
ENTRY = {"resolves": {"change": None, "from": "2099-05-15"}, "note": "không chạm", "checked_at": "2099-05-30"}


def _guide_rel(src: str, quote: str, file_of: str, src_loc: str | None = None, tgt_loc: str | None = None) -> dict:
    return {"type": "guides", "source_doc_id": src, "source_locator": src_loc, "target_doc_id": LAW_A_ID,
            "target_locator": tgt_loc, "effective_from": None, "provenance": b5.quote(quote, file_of)}


def _human(evidence: str = f"Văn bản số {GUIDE_NUM}") -> dict:
    return {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-30", "evidence": evidence}


def _override(entry: dict) -> dict:
    return {"key": KEY, "action": "override", "value": {"unaffected_by": [entry]}, "provenance": _human()}


def _continues(change: str, day: str = "2099-05-15") -> dict:
    return {"type": "continues", "source_doc_id": ADMIN_ID, "source_locator": None, "target_doc_id": GUIDE_ID,
            "target_locator": "d1", "effective_from": None, "resolves": {"change": change, "from": day},
            "provenance": _human(f"Nghị định số {GUIDE_NUM} tiếp tục có hiệu lực.")}


def two_changes(case: b5.DataCase) -> list[str]:
    """A law and a later one that changes two of its Điều from 2099-05-15: the ids of those two stored changes."""
    case.item("LD-08", LAW_A, doc_type="luat")
    case.approved("LD-08")
    first, second = f"Sửa đổi Điều 1 của Luật số {LAW_A}.", f"Bãi bỏ Điều 2 của Luật số {LAW_A}."
    case.item("LD-09", b5.NEW, doc_type="luat", extra=(first, second), effect=b5.LATER, day="2099-05-15",
              lines=tuple(b5.relation(kind, b5.NEW, sentence, b5.NEW, place, effective="2099-05-15",
                                      target_doc_id=LAW_A_ID)
                          for kind, sentence, place in (("amends", first, "d1"), ("repeals", second, "d2"))))
    case.approved("LD-09")
    return sorted(r["relation_id"] for r in case.lines("relations.jsonl"))


class GuidesMissingCheckTests(b5.DataCase):
    def _codes(self, title: str, scope: str) -> set[str]:
        self.setUp()
        body = "\n".join([title, "Điều 1. Phạm vi điều chỉnh", scope, "Điều 2. Hiệu lực", b5.EFFECT])
        self.item("LD-01", GUIDE_NUM, body=body,
                  proposed={"official_title": {"value": title, "provenance": b5.quote(title, GUIDE_NUM)}})
        return {i["code"] for i in self.report()["items"]}

    def test_other_wordings_in_title_or_scope_article_block(self):
        cases = (
            ("NGHỊ ĐỊNH Quy định chi tiết và biện pháp thi hành Bộ luật Lao động", "Quy định chung."),
            ("THÔNG TƯ Hướng dẫn một số điều của Bộ luật Lao động", "Quy định chung."),
            ("NGHỊ ĐỊNH Quy định về hợp đồng",
             "Nghị định này quy định chi tiết và biện pháp thi hành một số điều của Bộ luật Lao động."),
            ("NGHỊ ĐỊNH Quy định về hợp đồng", "Nghị định này hướng dẫn một số điều của Bộ luật Lao động."),
        )
        for title, scope in cases:
            with self.subTest(title=title, scope=scope):
                self.assertIn(GUIDES_MISSING, self._codes(title, scope))

    # FR-041 ý 1: "hướng dẫn viên", "người hướng dẫn tập nghề" is not "quy định chi tiết hoặc hướng dẫn thi hành".
    def test_guide_as_a_job_is_not_a_guiding_text(self):
        cases = (
            ("NGHỊ ĐỊNH Quy định chế độ đối với người hướng dẫn tập nghề theo Bộ luật Lao động", "Quy định chung."),
            ("NGHỊ ĐỊNH Quy định xử phạt đối với hướng dẫn viên du lịch theo Luật Du lịch", "Quy định chung."),
        )
        for title, scope in cases:
            with self.subTest(title=title):
                self.assertNotIn(GUIDES_MISSING, self._codes(title, scope))

    def test_guides_line_of_another_document_does_not_settle(self):
        other = SCOPE.replace("Điều 1", "Điều 2")
        self.item("LD-02", OTHER_NUM, body="\n".join(["Điều 1. Phạm vi điều chỉnh", other, "Điều 2. Hiệu lực",
                                                      b5.EFFECT]),
                  lines=(_guide_rel(doc_id_from_number(OTHER_NUM), other, OTHER_NUM, "d1", "d2"),))
        self.approved("LD-02")
        self.item("LD-01", GUIDE_NUM, body=BODY)
        self.assertIn(GUIDES_MISSING, {i["code"] for i in self.report()["items"]})

    # FR-041 ý 7: "Dẫn Chương, Mục mà kho chưa có cấu trúc của luật thì mục nêu rõ để người duyệt tự ghi các Điều".
    def test_unresolved_section_is_named_even_when_the_article_has_a_line_or_another_citation(self):
        scope = f"Nghị định này quy định chi tiết một số điều của Luật số {LAW_A}."
        both = f"Thực hiện Điều 10 Luật số {LAW_A} và Mục 3 Chương III Luật số {LAW_A}."
        body = "\n".join(["Điều 1. Phạm vi", scope, "Điều 2. Nội dung", both, "Điều 3. Hiệu lực", b5.EFFECT])
        whole = _guide_rel(GUIDE_ID, scope, GUIDE_NUM)
        for name, lines in (("chưa có dòng", (whole,)),
                            ("đã ghi Điều 10", (whole, _guide_rel(GUIDE_ID, both, GUIDE_NUM, "d2", "d10")))):
            with self.subTest(name):
                self.item("LD-01", GUIDE_NUM, body=body, lines=lines)
                entries = [i for i in self.report()["items"] if i["code"] == GUIDES_UNLISTED]
                self.assertIn("Mục 3", " ".join(i["detail"] for i in entries))


class DecisionCheckTests(b5.DataCase):
    def _guide(self, **changes) -> None:
        changes.setdefault("lines", (_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.item("LD-01", GUIDE_NUM, body=BODY, **changes)

    def test_missing_resolves_or_note_key_is_refused_without_writing(self):
        self._guide()
        no_resolves = {k: v for k, v in _continues("0" * 16).items() if k != "resolves"}
        self.review("LD-01", [ACCEPT_STATUS], add_relations=[no_resolves])
        self.refused("resolves")
        self.review("LD-01", [ACCEPT_STATUS, _override({k: v for k, v in ENTRY.items() if k != "note"})])
        self.refused("note")

    def test_unaffected_by_cannot_be_rewritten_and_survives_approving_the_law(self):
        self._guide()
        self.approved("LD-01", [ACCEPT_STATUS, _override(ENTRY)])
        self._guide(content=b"v2", row={"download_status": "da_duyet"})
        self.review("LD-01", [ACCEPT_STATUS, ACCEPT_DOC, _override(ENTRY | {"note": "lý do khác"})])
        self.refused("drop")
        self.item("LD-02", LAW_A, doc_type="luat")
        self.approved("LD-02")
        [saved] = [r for r in self.lines("relations.jsonl") if r["type"] == "guides"]
        self.assertEqual(saved["unaffected_by"], [ENTRY])

    # data-model §5: unaffected_by "giữ nguyên khi duyệt lại, chỉ mất khi review.json ghi drop".
    def test_unaffected_by_is_not_lost_when_b3_writes_the_line_differently(self):
        self._guide()
        self.approved("LD-01", [ACCEPT_STATUS, _override(ENTRY)])
        self._guide(content=b"v2", row={"download_status": "da_duyet"},
                    lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d2"),))
        try:
            self.approved("LD-01", [ACCEPT_STATUS, ACCEPT_DOC])
        except ApproveError:
            return
        self.assertIn(ENTRY, [e for r in self.lines("relations.jsonl") for e in r.get("unaffected_by") or ()])

    # FR-041 ý 3: `from` is the day D of the change; here the reviewer records it while approving the changing law.
    def test_wrong_day_is_refused_when_recorded_with_the_changing_law(self):
        self.item("LD-01", LAW_A, doc_type="luat")
        self.approved("LD-01")
        self.item("LD-02", GUIDE_NUM, body=BODY, lines=(_guide_rel(GUIDE_ID, SCOPE, GUIDE_NUM, "d1", "d1"),))
        self.approved("LD-02")
        sentence = f"Luật số {b5.NEW} thay thế Luật số {LAW_A}."
        self.item("LD-03", b5.NEW, doc_type="luat", extra=(sentence,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("replaces", b5.NEW, sentence, b5.NEW, target_doc_id=LAW_A_ID,
                                     effective="2099-05-15"),))
        change = hashlib.sha256(f"replaces|{b5.NEW_DOC}#d1|{LAW_A_ID}#".encode()).hexdigest()[:16]
        wrong = {"type": "ends_guidance", "source_doc_id": b5.NEW_DOC, "source_locator": None,
                 "target_doc_id": GUIDE_ID, "target_locator": None, "effective_from": "2099-05-10",
                 "resolves": {"change": change, "from": "2099-05-10"},
                 "provenance": _human(f"Nghị định số {GUIDE_NUM} hết hiệu lực theo.")}
        self.review("LD-03", [ACCEPT_STATUS], add_relations=[wrong])
        self.refused("resolves", catalog_id="LD-03")

    # data-model §5: relation_id of continues carries resolves, so one announcement settles several changes.
    def test_one_announcement_can_continue_a_part_against_two_changes(self):
        changes = two_changes(self)
        self._guide()
        self.review("LD-01", [ACCEPT_STATUS], add_relations=[_continues(change) for change in changes])
        self.approve("LD-01")
        saved = [r for r in self.lines("relations.jsonl") if r["type"] == "continues"]
        self.assertEqual(sorted(r["resolves"]["change"] for r in saved), changes)


if __name__ == "__main__":
    unittest.main()
