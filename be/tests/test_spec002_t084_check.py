"""Independent check of T084 at B4 and B5: own expiry, `retroactive`, `reschedules` (spec 001 FR-031, FR-035, FR-036;
spec 002 FR-016 ý 12, 15, 16; data-model §4, §5). Every sentence and number is made up.

An `expectedFailure` case states what the spec asks and the code does not do yet.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import OWN, expiry_items
from intake.b4_reschedule import reschedule_items
from intake.b4_retro_resched import retroactive_items
from intake.ids import doc_id_from_number
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS as STATUS, DOC, NUM
from tests.fixtures_repeal import A, A_ID, B, B_ID, OWN as OWN_DOC, article, ready

ADMIN = "12/2099/QĐ-TTg"
ADMIN_DOC = doc_id_from_number(ADMIN)


def own_keys(*lines: str) -> list[str]:
    got = ready(article(*lines))
    return sorted(i["key"] for i in expiry_items(got.text, got.structure["nodes"], {"doc_id": OWN_DOC})
                  if i["code"] == OWN)


def retro_keys(*lines: str) -> list[str]:
    got = ready(article(*lines))
    return [i["key"] for i in retroactive_items(got.text, got.structure["nodes"],
                                                {"doc_id": OWN_DOC, "valid_from": "2099-05-01"})]


def moved_keys(*lines: str) -> list[str]:
    got = ready(article(*lines))
    return sorted(i["key"] for i in reschedule_items(
        got.text, got.structure["nodes"], "x.docx", (), doc_id=OWN_DOC, original=None, consolidated=False,
        catalog_rows=(f.row(),)))


def body(*lines: str) -> str:
    return "\n".join(["Điều 1. Phạm vi", *lines, "Điều 2. Hiệu lực", b5.EFFECT])


def override(key: str, value: object, sentence: str) -> dict:
    return {"key": key, "action": "override", "value": value, "provenance": b5.quote(sentence, NUM, "file_text")}


def retro(applies: str, locators: list | None = None, condition: str | None = None) -> dict:
    return {"locators": locators, "applies_from": applies, "condition": condition}


def linked(new_to: str | None, shown: str, new_from: str | None = None) -> dict:
    said = f"Quyết định số {ADMIN} điều chỉnh thời hạn áp dụng Nghị định số {NUM} đến hết ngày {shown}."
    return {"type": "reschedules", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": DOC,
            "target_locator": None, "effective_from": "2099-06-01", "new_valid_from": new_from,
            "new_valid_to": new_to, "provenance": {**b5.human(), "evidence": said}}


class ReviewTests(b5.DataCase):
    def test_last_day_is_the_day_before_across_year_end_and_february(self):
        for sentence, wrong, right in (
                ("Đến trước ngày 01 tháng 01 năm 2101, Nghị định này hết hiệu lực.", "2101-01-01", "2100-12-31"),
                ("Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100.", "2100-02-29", "2100-02-28"),
                ("Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2104.", "2104-02-28", "2104-02-29")):
            with self.subTest(sentence=sentence):
                self.item(extra=(sentence,))
                self.review(decisions=[STATUS, override("valid_to", wrong, sentence)])
                self.refused("valid_to")
                self.review(decisions=[STATUS, override("valid_to", right, sentence)])
                self.assertTrue(self.approve().changed)
                self.assertEqual(self.meta()["valid_to"], right)
                self.setUp()

    def test_one_entry_does_not_settle_the_other_position(self):
        said = "Khoản 1 và khoản 2 Điều 1 của Nghị định này hết hiệu lực kể từ ngày 01/01/2100."
        self.item(body=body("1. Một.", "2. Hai.", "3. " + said))
        entry = {"locators": ["d1k1"], "valid_from": "2099-05-01", "valid_to": "2099-12-31"}
        self.review(decisions=[STATUS, override("effective_exceptions|d1k1", entry, said)])
        self.refused(r"effective_exceptions\|d1k2")

    def test_retroactive_override_keeps_the_entry_already_there(self):
        first = "Chế độ thử nhất được thực hiện từ ngày 01/01/2099."
        second = "Chế độ thử hai được thực hiện từ ngày 01/3/2099."
        self.item(extra=(first, second), proposed={"retroactive": {"value": [
            {**retro("2099-01-01"), "provenance": b5.quote(first, NUM)}]}})
        self.review(decisions=[STATUS, override("d2", retro("2099-03-01"), second)])
        self.assertTrue(self.approve().changed)
        self.assertEqual([e["applies_from"] for e in self.meta()["retroactive"]], ["2099-01-01", "2099-03-01"])

    def test_drop_needs_a_note_and_accept_does_not_end_the_whole_text(self):
        ends = "Nghị định này hết hiệu lực kể từ ngày 01/01/2100."
        back = "Các chế độ thử được thực hiện từ ngày 01/01/2099."
        self.item(extra=(ends, back))
        for bad, key in (({"key": "valid_to", "action": "drop"}, "valid_to"),
                         ({"key": "valid_to", "action": "accept", "note": "ok"}, "valid_to"),
                         ({"key": "d2", "action": "drop", "note": "  "}, "d2")):
            with self.subTest(bad=bad):
                other = override("d2", retro("2099-01-01"), back) if key == "valid_to" else override(
                    "valid_to", "2099-12-31", ends)
                self.review(decisions=[STATUS, bad, other])
                self.refused(key)

    def test_wrong_retroactive_values_are_refused(self):
        said = "Các chế độ đối với người nghỉ việc trước ngày 01/5/2099 được áp dụng từ ngày 01/01/2099."
        self.item(extra=(said,))
        for value in (retro("2099-01-01", ["d9"]), retro("2099-01-01", None, "người đã nghỉ việc"),
                      retro("2099-01-01", None, "người nghỉ việc ... 01/5/2099"), retro("2098-01-01"),
                      retro("2099-06-01")):
            with self.subTest(value=value):
                self.review(decisions=[STATUS, override("d2", value, said)])
                self.refused("d2")

    def test_wrong_reschedules_rows_change_no_byte(self):
        self.item()
        for row in (linked(None, "31/12/2099"), linked("2099-06-01", "01/6/2099", "2099-07-01")):
            with self.subTest(row=(row["new_valid_from"], row["new_valid_to"])):
                self.review(add_relations=[row])
                self.refused("reschedules|add_relations")

    def test_reschedules_by_link_survive_reapproval_and_another_document(self):
        self.item()
        self.approved(add_relations=[linked("2099-12-31", "31/12/2099")])
        first = self.files()
        self.b4()
        self.approved()
        for name in ("van_ban/manifest.jsonl", "van_ban/relations.jsonl"):
            self.assertEqual(self.files()[name], first[name])
        self.b4()
        self.review(add_relations=[linked("2099-11-30", "30/11/2099")])
        self.refused("reschedules|quan hệ|status")
        self.newer()
        self.approved("LD-02")
        self.assertEqual(sorted(r["type"] for r in self.lines("relations.jsonl")), ["replaces", "reschedules"])

    @unittest.expectedFailure  # B5 takes any override at the key as settling every date still missing there
    def test_one_retroactive_entry_does_not_settle_two_dates(self):
        said = "Chế độ A được thực hiện từ ngày 01/01/2099; chế độ B được thực hiện từ ngày 01/3/2099."
        self.item(extra=(said,))
        self.review(decisions=[STATUS, override("d2", retro("2099-03-01"), said)])
        self.refused("d2")


class OwnExpiryTests(unittest.TestCase):
    @unittest.expectedFailure  # an entry of the whole Điều, ending on another day, clears the sentence of its Khoản
    def test_entry_of_the_parent_does_not_settle_an_earlier_end_of_a_clause(self):
        got = ready(article("1. Khoản 1 Điều 1 của Nghị định này hết hiệu lực kể từ ngày 01/7/2099."))
        meta = {"doc_id": OWN_DOC, "effective_exceptions": [
            {"locators": ["d1"], "valid_from": "2099-05-01", "valid_to": "2099-12-31"}]}
        self.assertEqual([i["key"] for i in expiry_items(got.text, got.structure["nodes"], meta) if i["code"] == OWN],
                         ["effective_exceptions|d1k1"])

    @unittest.expectedFailure  # positions listed after a colon are not seen
    def test_clauses_listed_after_a_colon_are_asked_one_by_one(self):
        found = own_keys("1. Kể từ ngày 01/01/2100, các quy định sau đây hết hiệu lực:",
                         "a) Khoản 1 Điều 5 của Nghị định này;", "b) Khoản 2 Điều 5 của Nghị định này.")
        self.assertEqual(found, ["effective_exceptions|d5k1", "effective_exceptions|d5k2"])

    @unittest.expectedFailure  # "có hiệu lực đến trước ngày X" is not read as an end
    def test_in_force_until_before_a_day_is_an_end(self):
        said = ("Nghị định này có hiệu lực đến trước ngày 01/01/2100.",
                "Khoản 1 Điều 1 của Nghị định này có hiệu lực đến trước ngày 01/01/2100.")
        self.assertEqual([own_keys("1. " + s) for s in said], [["valid_to"], ["effective_exceptions|d1k1"]])


class RetroactiveTests(unittest.TestCase):
    def test_past_events_of_files_permits_and_bodies_are_not_asked(self):
        for said in ("Hồ sơ nộp từ ngày 01/01/2099 được giải quyết theo quy định cũ.",
                     "Giấy phép đã cấp được thực hiện từ ngày 01/01/2099.",
                     "Ủy ban được thành lập từ ngày 01/01/2099 tiếp tục thực hiện nhiệm vụ."):
            with self.subTest(said=said):
                self.assertEqual(retro_keys("1. " + said), [])

    @unittest.expectedFailure  # "cấp", "đóng", "làm việc", "tham gia" before the date drop the whole sentence
    def test_allowances_contributions_and_workers_are_still_retroactive(self):
        said = ("Chế độ phụ cấp quy định tại Nghị định này được hưởng từ ngày 01/01/2099.",
                "Chế độ trợ cấp quy định tại Nghị định này được thực hiện từ ngày 01/01/2099.",
                "Mức đóng quy định tại Nghị định này được thực hiện từ ngày 01/01/2099.",
                "Quy định về người làm việc không trọn thời gian được áp dụng từ ngày 01/01/2099.",
                "Chế độ đối với người tham gia bảo hiểm được thực hiện từ ngày 01/01/2099.")
        self.assertEqual([s for s in said if retro_keys("1. " + s) != ["d1k1"]], [])

    @unittest.expectedFailure  # another decree number near the date drops the sentence
    def test_a_sentence_naming_the_amended_decree_is_still_retroactive(self):
        self.assertEqual(retro_keys(f"1. Mức hưởng tại Điều 1 {A} được thực hiện từ ngày 01/01/2099."), ["d1k1"])

    @unittest.expectedFailure  # the verb in the lead and the day in each point are never joined
    def test_days_listed_after_a_colon_are_retroactive(self):
        self.assertTrue(retro_keys("1. Các chế độ sau đây được thực hiện:", "a) Chế độ A từ ngày 01/01/2099;",
                                   "b) Chế độ B từ ngày 01/3/2099."))

    @unittest.expectedFailure  # a sentence about what was already done before is asked (note needed to drop it)
    def test_a_transition_about_a_past_event_is_not_asked(self):
        said = ("Người đã được hưởng chế độ từ ngày 01/01/2099 thì không tính lại.",
                "Đơn vị đã áp dụng thang lương từ ngày 01/01/2099 thì tiếp tục thực hiện.")
        self.assertEqual([s for s in said if retro_keys("1. " + s)], [])


class RescheduleTests(unittest.TestCase):
    def test_suspension_and_a_quoted_sentence_are_not_a_change_of_day(self):
        for said in (f"Ngưng hiệu lực thi hành của {A} từ ngày 01/5/2099 đến hết ngày 31/12/2099.",
                     f"{A} ngưng hiệu lực từ ngày 01/5/2099 đến hết ngày 31/12/2099.",
                     f"Trong đó nêu: “Thời hạn áp dụng {A} được kéo dài đến hết ngày 31/12/2099.”"):
            with self.subTest(said=said):
                self.assertEqual(moved_keys("1. " + said), [])

    def missed(self, *said: str) -> list[str]:
        return [s for s in said if moved_keys("1. " + s) != [f"d1k1|{A_ID}"]]

    @unittest.expectedFailure  # the passive voice is not read
    def test_passive_wordings_are_a_change_of_day(self):
        self.assertEqual(self.missed(
            f"Thời hạn áp dụng {A} được kéo dài đến hết ngày 31/12/2099.",
            f"Thời điểm có hiệu lực của {A} được lùi đến ngày 01/01/2100.",
            f"{A} được tiếp tục áp dụng đến hết ngày 31/12/2099."), [])

    @unittest.expectedFailure  # other words for the same act are not in the cue
    def test_other_nouns_are_a_change_of_day(self):
        self.assertEqual(self.missed(
            f"Kéo dài thời hạn hiệu lực của {A} đến hết ngày 31/12/2099.",
            f"Kéo dài việc áp dụng {A} đến hết ngày 31/12/2099.",
            f"Lùi thời điểm áp dụng {A} đến ngày 01/01/2100."), [])

    @unittest.expectedFailure  # words before the verb are taken for an authority grant or a dated clause
    def test_a_preamble_to_the_sentence_does_not_hide_the_change(self):
        self.assertEqual(self.missed(
            f"Theo đề nghị của Chính phủ, kéo dài thời hạn áp dụng {A} đến hết ngày 31/12/2099.",
            f"Kể từ ngày Nghị định này có hiệu lực, kéo dài thời hạn áp dụng {A} đến hết ngày 31/12/2099.",
            f"Đối với quy định tại Điều 1 của {A}, lùi thời điểm có hiệu lực đến ngày 01/01/2100."), [])

    @unittest.expectedFailure  # texts listed after a colon are not seen
    def test_texts_listed_after_a_colon_each_need_a_relation(self):
        found = moved_keys("1. Lùi thời điểm có hiệu lực thi hành của các văn bản sau đây đến ngày 01/01/2100:",
                           f"a) {A};", f"b) {B}.")
        self.assertEqual([key.split("|")[1] for key in found], [A_ID, B_ID])

    @unittest.expectedFailure  # a plain statement and a grant of power are asked (note needed to drop them)
    def test_stating_a_day_or_granting_power_is_not_a_change(self):
        said = (f"{A} có hiệu lực thi hành từ ngày 01/01/2099.",
                f"Chính phủ được điều chỉnh thời điểm có hiệu lực của {A}.")
        self.assertEqual([s for s in said if moved_keys("1. " + s)], [])


if __name__ == "__main__":
    unittest.main()
