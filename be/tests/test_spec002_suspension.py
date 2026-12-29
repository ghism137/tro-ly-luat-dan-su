"""Independent tests for T071: suspension of effect (`suspension`, spec 001 FR-029, spec 002 FR-016)."""

from __future__ import annotations

import json
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b5_approve import ApproveError
from intake.report_md import render_report
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_e2e as e
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM
from tests.test_intake_e2e import BatchCase

CODE = "suspension"
PAGE = "05_2099_ND-CP__thu__nguon.html"


def _html(status: str, valid_to: str = "", table: bool = False) -> str:
    extra = f"<p>Ngày hết hiệu lực: {valid_to}</p>" if valid_to else ""
    if table:
        return f"<html><body><table><tr><td>Tình trạng hiệu lực</td><td>{status}</td></tr></table>{extra}</body></html>"
    return f"<html><body><p>Tình trạng hiệu lực: {status}</p>{extra}</body></html>"


def _items(report: dict, code: str | None = None, key: str | None = None) -> list[dict]:
    return [i for i in report["items"] if (code is None or i["code"] == code) and (key is None or i["key"] == key)]


class SuspensionB4B5Tests(b5.DataCase):
    """Cases missing from `test_intake_suspension.py` across B4, B5 and `report.md`."""

    def add_conflict(self, conflict: dict, *, snapshots: dict | None = None) -> dict:
        self.item(snapshots=snapshots, check=False)
        path = self.folder("LD-01") / "proposed.meta.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["conflicts"] = [conflict]
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return self.b4()

    def test_b3_suspends_without_evidence_or_typo_still_blocks_and_matches_schema(self):
        for field in ("suspends", "suspend"):
            with self.subTest(field=field):
                report = self.add_conflict({"field": field, "detail": "Ngưng thi hành Điều 1"})
                self.assertEqual(validate("report.schema.json", report), [])
                found = _items(report, CODE, "suspends")
                self.assertEqual([(i["severity"], i["detail"]) for i in found], [("block", "Ngưng thi hành Điều 1")])
                self.assertFalse(report["passed"])
                self.assertIn("Ngưng thi hành Điều 1", render_report(report))

    def test_unrecorded_phrase_variants_warn_only_and_do_not_block_approval(self):
        variants = (
            "NGƯNG\nTHI\tHÀNH một phần quy định.",
            "Tạm ngưng\xa0áp dụng Điều 1 đến hết năm.",
            unicodedata.normalize("NFD", "Quyết định ngưng hiệu lực Điều 1."),
        )
        for idx, line in enumerate(variants, 1):
            with self.subTest(idx=idx):
                self.item(extra=(line,), row={"status": "chua_xac_dinh"})
                report = self.report()
                self.assertEqual(validate("report.schema.json", report), [])
                self.assertTrue(report["passed"])
                self.assertEqual(_items(report, CODE), [])
                warns = _items(report, "checklist", "suspends")
                self.assertEqual([w["severity"] for w in warns], ["warn"])
                self.assertTrue(self.approved(decisions=[]).changed)

    def test_similar_non_suspension_phrases_neither_warn_nor_block(self):
        phrases = (
            "Người lao động tạm ngừng việc trong thời gian chờ sửa chữa.",
            "Việc ngưng việc do sự cố điện phải được lập biên bản.",
            "Hai bên thỏa thuận tạm hoãn thực hiện hợp đồng lao động.",
            "Ngừng thi hành biện pháp xử lý nội bộ khi hết thời hạn.",
            "Cơ sở sản xuất ngừng hoạt động từ tháng 6.",
        )
        self.item(extra=phrases, row={"status": "chua_xac_dinh"})
        report = self.report()
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertEqual(_items(report, key="suspends"), [])
        self.assertEqual(_items(report, CODE), [])
        self.assertTrue(report["passed"])
        self.assertTrue(self.approved(decisions=[]).changed)

    def test_ordinary_expiry_and_in_force_pages_are_not_suspension(self):
        for label, valid_to, expected in (
            ("Còn hiệu lực", "", "con_hieu_luc"),
            ("Hết hiệu lực một phần", "", "het_hieu_luc_mot_phan"),
            ("Hết hiệu lực toàn bộ", "01/05/2099", "het_hieu_luc_toan_bo"),
            ("Hết hiệu lực", "01/05/2099", "het_hieu_luc_toan_bo"),
        ):
            with self.subTest(label=label):
                self.item(snapshots={PAGE: _html(label, valid_to)}, row={"status": expected})
                report = self.report()
                self.assertEqual(validate("report.schema.json", report), [])
                self.assertEqual(_items(report, CODE), [])
                self.assertTrue(report["passed"])
                self.assertTrue(self.approved(decisions=[]).changed)
                self.assertEqual(self.meta()["status"], expected)

    def test_source_page_case_nfd_table_cell_blocks_and_idempotent(self):
        for raw in ("NGƯNG HIỆU LỰC", unicodedata.normalize("NFD", "Ngưng hiệu lực một phần")):
            with self.subTest(raw=raw):
                self.item(snapshots={PAGE: _html(raw, table=True)})
                first_bytes = (self.folder("LD-01") / "report.json").read_bytes()
                self.b4()
                self.assertEqual((self.folder("LD-01") / "report.json").read_bytes(), first_bytes)
                report = json.loads(first_bytes.decode("utf-8"))
                self.assertEqual(validate("report.schema.json", report), [])
                self.assertEqual([(i["key"], i["severity"]) for i in _items(report, CODE)], [("status", "block")])
                self.assertIn("https://vbpl.vn/x", render_report(report))
                self.review(decisions=[{"key": "status", "action": "drop", "note": "không đúng"}])
                before = self.files()
                with self.assertRaises(ApproveError):
                    self.approve()
                self.assertEqual(self.files(), before)

    def test_normal_document_without_suspension_unaffected_and_idempotent(self):
        self.item()
        first = (self.folder("LD-01") / "report.json").read_bytes()
        self.b4()
        self.assertEqual((self.folder("LD-01") / "report.json").read_bytes(), first)
        self.assertEqual(_items(self.report(), CODE), [])
        self.assertTrue(self.approved().changed)
        self.assertFalse(self.approve().changed)


class SuspensionCliTests(BatchCase):
    """CLI enforcement for `suspension` using `fixtures_e2e` and `fixtures_cli`."""

    def test_cli_refuses_accept_and_allows_noted_drop(self):
        self.b3(e.DECREE)
        path = self.root / "xu_ly" / e.DECREE / "proposed.meta.json"
        proposal = json.loads(path.read_text(encoding="utf-8"))
        proposal["conflicts"] = [{"field": "suspends", "detail": "Ngưng thi hành Điều 1"}]
        path.write_text(json.dumps(proposal, ensure_ascii=False), encoding="utf-8")
        self.cli("b4", e.DECREE)
        report = self.work(e.DECREE, "report.json")
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertIn((CODE, "block", "suspends"), self.entries(e.DECREE))
        before = self.files("van_ban")
        self.assertEqual(self.decide(e.DECREE)[0], 1)
        self.assertEqual(self.files("van_ban"), before)
        review_path = self.root / "xu_ly" / e.DECREE / "review.json"
        review = json.loads(review_path.read_text(encoding="utf-8"))
        review["decisions"] = [
            {"key": "suspends", "action": "drop", "note": "câu chỉ nói về trình tự ngưng"}
            if d["key"] == "suspends" else d for d in review["decisions"]]
        review_path.write_text(json.dumps(review, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.cli("approve", e.DECREE, "--by", "m2")[0], 0)
        self.assertEqual(self.row(e.DECREE)["download_status"], "da_duyet")
        after = self.files("van_ban")
        self.assertEqual(self.cli("approve", e.DECREE, "--by", "m2")[0], 0)
        self.assertEqual(self.files("van_ban"), after)


if __name__ == "__main__":
    unittest.main()
