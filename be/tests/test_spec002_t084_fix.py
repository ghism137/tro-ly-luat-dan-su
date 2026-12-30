"""Negative (counter-example) and edge-case tests for the T084 fixes (`test_spec002_t084_fix.py`).

Every sentence, number, and date is made up. No real document text or Data/ path is used.
"""

from __future__ import annotations

import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_expiry import OWN, expiry_items
from intake.b4_reschedule import reschedule_items
from intake.b4_reschedule_dates import reschedules_failure
from intake.b4_retro_resched import retroactive_failure, retroactive_items
from intake.b4_values import Files
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_repeal import A, A_ID, B, OWN as OWN_DOC, article, ready
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _ADMIN = "01_2099_ND-CP", "12_2099_QD-TTG"
_BASE = "2099-03-01"
_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TXT,
          "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}")


def _own_keys(*lines: str, meta: dict | None = None, footnotes: tuple = ()) -> list[str]:
    got = ready(article(*lines), footnotes=footnotes)
    return sorted(i["key"] for i in expiry_items(got.text, got.structure["nodes"], meta or {"doc_id": OWN_DOC})
                  if i["code"] == OWN)


def _retro_keys(*lines: str, footnotes: tuple = ()) -> list[str]:
    got = ready(article(*lines), footnotes=footnotes)
    return [i["key"] for i in retroactive_items(got.text, got.structure["nodes"],
                                                {"doc_id": OWN_DOC, "valid_from": "2099-05-01"})]


def _moved_keys(*lines: str, footnotes: tuple = ()) -> list[str]:
    got = ready(article(*lines), footnotes=footnotes)
    return sorted(i["key"] for i in reschedule_items(
        got.text, got.structure["nodes"], "x.docx", (), doc_id=OWN_DOC, original=None, consolidated=False,
        catalog_rows=(f.row(),)))


class OwnExpiryFixTests(unittest.TestCase):
    def test_negative_own_expiry_traps(self):
        # 1. Exception list after colon ("trừ các quy định sau:") does not trigger part expiry.
        self.assertEqual(
            _own_keys("1. Nghị định này hết hiệu lực kể từ ngày 01/01/2100, trừ các quy định sau:",
                      "a) Khoản 1 Điều 5 của Nghị định này;"),
            ["valid_to"],
        )
        # 2. Item marked as continuing in force inside expiry list is skipped.
        self.assertEqual(
            _own_keys("1. Các quy định sau đây hết hiệu lực:",
                      "a) Khoản 1 Điều 5 của Nghị định này tiếp tục có hiệu lực;",
                      "b) Khoản 2 Điều 5 của Nghị định này."),
            ["effective_exceptions|d5k2"],
        )
        # 3. Colon list about another decree's clauses is not own expiry.
        self.assertEqual(
            _own_keys("1. Các quy định sau đây hết hiệu lực:", f"a) Khoản 1 Điều 5 của {A};"),
            [],
        )
        # 4. Colon list about permits is not own expiry.
        self.assertEqual(
            _own_keys("1. Các giấy phép sau đây hết hiệu lực:",
                      "a) Giấy phép cấp theo Khoản 1 Điều 5 của Nghị định này;"),
            [],
        )
        # 5. "có hiệu lực đến trước ngày X" for permits, contracts, other texts, quotes, footnotes, suspensions.
        for safe in (
            "Giấy phép lao động có hiệu lực đến trước ngày 01/01/2100.",
            "Hợp đồng theo Khoản 1 Điều 1 của Nghị định này có hiệu lực đến trước ngày 01/01/2100.",
            f"{A} có hiệu lực đến trước ngày 01/01/2100.",
            "Sửa đổi Điều 2 như sau: “Nghị định này có hiệu lực đến trước ngày 01/01/2100.”",
            "Khoản 1 Điều 1 của Nghị định này ngưng hiệu lực đến trước ngày 01/01/2100.",
        ):
            with self.subTest(safe=safe):
                self.assertEqual(_own_keys("1. " + safe), [])
        self.assertEqual(
            _own_keys("1. Nội dung thử.[^1]", footnotes=("Nghị định này có hiệu lực đến trước ngày 01/01/2100.",)),
            [],
        )

    def test_colon_list_implicitly_for_own_and_parent_expiry_date(self):
        self.assertEqual(
            _own_keys("1. Kể từ ngày 01/01/2100, các quy định sau đây của Nghị định này hết hiệu lực:",
                      "a) Khoản 1 Điều 5;", "b) Khoản 2 Điều 5."),
            ["effective_exceptions|d5k1", "effective_exceptions|d5k2"],
        )
        earlier_parent = {"doc_id": OWN_DOC, "effective_exceptions": [
            {"locators": ["d1"], "valid_from": "2099-05-01", "valid_to": "2099-06-30"}]}
        self.assertEqual(
            _own_keys("1. Khoản 1 Điều 1 của Nghị định này hết hiệu lực kể từ ngày 01/7/2099.", meta=earlier_parent),
            [],
        )


class RetroactiveFixTests(unittest.TestCase):
    def test_negative_retroactive_traps(self):
        for safe in (
            # 6. Action words between the applying verb and the date still reject.
            "Đối tượng được hưởng chế độ do làm việc từ ngày 01/01/2099 tại vùng thử.",
            "Người lao động được hưởng chế độ do tham gia bảo hiểm từ ngày 01/01/2099.",
            # 7. Date belonging to another decree.
            f"Được áp dụng theo quy định của {A} có hiệu lực từ ngày 01/01/2099.",
            f"Thực hiện theo {A} ban hành vào ngày 01/01/2099.",
            # 8. Past events ("đã (được) ...").
            "Cá nhân đã thực hiện nghĩa vụ từ ngày 01/01/2099 thì không phải nộp lại.",
            "Cơ quan đã chi trả phụ cấp từ ngày 01/01/2099 thì giữ nguyên.",
            "Trường hợp đã áp dụng quy định từ ngày 01/01/2099 thì không điều chỉnh.",
        ):
            with self.subTest(safe=safe):
                self.assertEqual(_retro_keys("1. " + safe), [])

        # 9. Colon lists without valid retro verb, in examples, or with bad/past items.
        self.assertEqual(_retro_keys("1. Các quy định sau đây hết hiệu lực:", "a) Chế độ A từ ngày 01/01/2099;"), [])
        self.assertEqual(_retro_keys("1. Ví dụ: Các chế độ sau đây được thực hiện:",
                                     "a) Chế độ A từ ngày 01/01/2099;"), [])
        self.assertEqual(_retro_keys("1. Các trường hợp sau đây được áp dụng:",
                                     "a) Hồ sơ nộp từ ngày 01/01/2099;",
                                     "b) Người làm việc từ ngày 01/01/2099;",
                                     "c) Người đã được hưởng từ ngày 01/01/2099;"), [])
        self.assertEqual(_retro_keys("1. Quy định thử.[^1]",
                                     footnotes=("Chế độ A được thực hiện từ ngày 01/01/2099.",)), [])

    def test_colon_list_points_and_override_validation(self):
        self.assertEqual(
            _retro_keys("1. Các chế độ sau đây được thực hiện:",
                        "a) Chế độ A từ ngày 01/01/2099;", "b) Chế độ B từ ngày 01/3/2099."),
            ["d1k1pa", "d1k1pb"],
        )
        quote = "Chế độ phụ cấp quy định tại Nghị định này được hưởng từ ngày 01/01/2099 (ban hành ngày 02/03/2099)."
        files = Files("a.docx", quote)
        entry = {"locators": None, "applies_from": "2099-01-01", "condition": None,
                 "provenance": {"method": "file_text", "evidence": quote, "evidence_file": "a.docx"}}
        self.assertIsNone(retroactive_failure(entry, files, {"d1k1"}, method="file_text", valid_from="2099-05-01"))


class RetroactiveB5SplitTests(b5.DataCase):
    def test_missing_date_message_and_proposed_plus_override(self):
        said = "Chế độ A được thực hiện từ ngày 01/01/2099; chế độ B được thực hiện từ ngày 01/3/2099."
        self.item(extra=(said,))
        ov = {"key": "d2", "action": "override",
              "value": {"locators": None, "applies_from": "2099-03-01", "condition": None},
              "provenance": b5.quote(said, b5.NUM, "file_text")}
        self.review(decisions=[b5.ACCEPT_STATUS, ov])
        with self.assertRaisesRegex(b5.ApproveError, r"2099-01-01.*proposed\.meta\.json"):
            self.approve()

        # Adding the other date in proposed.meta.json settles both.
        first = {"locators": None, "applies_from": "2099-01-01", "condition": None,
                 "provenance": b5.quote(said, b5.NUM)}
        self.item(extra=(said,), proposed={"retroactive": {"value": [first]}})
        self.review(decisions=[b5.ACCEPT_STATUS, ov])
        self.assertTrue(self.approve().changed)
        self.assertEqual(sorted(e["applies_from"] for e in self.meta()["retroactive"]), ["2099-01-01", "2099-03-01"])


class RescheduleFixTests(unittest.TestCase):
    def test_negative_reschedule_traps(self):
        for safe in (
            # 10. Permits, certificates, contracts in passive / other-noun wordings.
            f"Thời hạn của giấy phép cấp theo {A} được kéo dài đến hết ngày 31/12/2099.",
            f"Thời hạn hiệu lực của chứng chỉ hành nghề theo {A} được kéo dài đến hết ngày 31/12/2099.",
            f"Thời hạn hợp đồng lao động theo {A} được kéo dài đến hết ngày 31/12/2099.",
            f"Trong trường hợp này, hợp đồng theo {A} được tiếp tục áp dụng đến hết ngày 31/12/2099.",
            f"Kéo dài việc áp dụng giấy phép theo {A} đến hết ngày 31/12/2099.",
            # 11. Boilerplate continuation without an end date.
            f"Các quy định khác của {A} tiếp tục được áp dụng.",
            f"{A} được tiếp tục áp dụng theo quy định hiện hành.",
            # 12. Example, repeal-with-exception, suspension.
            f"Ví dụ: Thời hạn áp dụng {A} được kéo dài đến hết ngày 31/12/2099.",
            f"Bãi bỏ {A}, trừ Điều 1 tiếp tục được áp dụng đến hết ngày 31/12/2099.",
            f"Thời hạn áp dụng {A} bị ngưng hiệu lực đến hết ngày 31/12/2099.",
            # 13. Plain statement and agency authority grants.
            f"Căn cứ {A} có hiệu lực thi hành từ ngày 01/01/2099.",
            f"Thủ tướng Chính phủ được kéo dài thời hạn áp dụng {A}.",
            f"Bộ trưởng được lùi thời điểm có hiệu lực của {A}.",
        ):
            with self.subTest(safe=safe):
                self.assertEqual(_moved_keys("1. " + safe), [])

        # 14. Footnotes and negative colon lists.
        self.assertEqual(_moved_keys("1. Nội dung thử.[^1]",
                                     footnotes=(f"Thời hạn áp dụng {A} được kéo dài đến hết ngày 31/12/2099.",)), [])
        self.assertEqual(_moved_keys("1. Kéo dài thời hạn áp dụng của các văn bản sau, trừ các văn bản:",
                                     f"a) {B};"), [])
        self.assertEqual(_moved_keys("1. Lùi thời điểm có hiệu lực của các văn bản sau đến ngày 01/01/2100:",
                                     f"a) {A} ngưng hiệu lực;"), [])

    def test_reschedule_date_validation_for_passive_and_other_nouns(self):
        for sent in (
            f"Thời điểm có hiệu lực của {A} được lùi đến ngày 01/01/2100.",
            f"Lùi thời điểm áp dụng {A} đến ngày 01/01/2100.",
        ):
            row = {"type": "reschedules", "source_doc_id": OWN_DOC, "source_locator": "d1k1",
                   "target_doc_id": A_ID, "target_locator": None, "effective_from": "2099-05-01",
                   "new_valid_from": "2100-01-01", "new_valid_to": None}
            self.assertIsNone(reschedules_failure(row, sent, None, "2099-05-01", False))


class ChunkExceptionKeepOwnStartTests(BuildCase):
    def test_exception_with_distinct_start_keeps_its_own_start(self):
        exc = [{"locators": ["d2k2"], "valid_from": "2099-04-15", "valid_to": "2099-12-31",
                "provenance": {"method": "file_text", "evidence": "Điều khoản giả lập", "evidence_file": "a.docx"}}]
        doc = self.add(_DOC, docx(*_LINES), effective_exceptions=exc)
        rel = {"relation_id": "1" * 16, "type": "reschedules", "source_doc_id": _ADMIN, "source_locator": None,
               "target_doc_id": _DOC, "target_locator": None, "effective_from": "2099-02-01",
               "new_valid_from": "2099-08-01", "new_valid_to": None,
               "provenance": {"method": "file_text", "evidence": "Đổi ngày mẫu", "evidence_file": "a.docx"}}
        res = self.build(doc, relations=[rel])
        days = {c["chunk_id"].split("#")[1]: (c["valid_from"], c["valid_to"]) for c in res.chunks}
        self.assertEqual(days["d2k2"], ("2099-04-15", "2099-12-31"))
        self.assertEqual(days["d2k1"], ("2099-08-01", None))


if __name__ == "__main__":
    unittest.main()
