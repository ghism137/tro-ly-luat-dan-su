"""`python -m intake` status, review, approve and coverage (spec 002 T022, contracts/cli.md)."""

import hashlib
import json
import unittest
from unittest import mock

from intake import b5_approve, cli_review
from tests import fixtures_docx as fx
from tests.fixtures_b5 import ACCEPT_STATUS, TODAY, DataCase
from tests.fixtures_cli import run_cli
from tests.intake_b1_helpers import InboxCase, docx


class CliCase(DataCase):
    def cli(self, *argv):
        return run_cli(self.root, *argv, today=TODAY)

    def table(self, *argv) -> dict[str, list[str]]:
        code, out, _ = self.cli("status", *argv)
        self.code = code
        return {c[0]: c[1:] for c in (line.split(" | ") for line in out.splitlines()[1:]) if len(c) == 5}

    def fill(self, catalog_id: str = "LD-01", action: str = "accept") -> None:
        path = self.folder(catalog_id) / "review.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        for decision in record["decisions"]:
            decision["action"] = action
            if action == "accept" and decision["key"] == "status":  # the day the link was opened (spec 002 FR-017)
                decision["provenance"] = dict(ACCEPT_STATUS["provenance"])
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")


class ReviewAndApproveTests(CliCase):
    def test_review_prints_entries_and_writes_an_empty_sample(self):
        self.item()
        code, out, _ = self.cli("review", "LD-01")
        self.assertEqual(code, 1)
        self.assertIn("status_unconfirmed", out)
        data = (self.folder("LD-01") / "report.json").read_bytes()
        sample = json.loads((self.folder("LD-01") / "review.json").read_text(encoding="utf-8"))
        self.assertEqual(sample, {"id": "LD-01", "report_sha256": hashlib.sha256(data).hexdigest(),
                                  "decisions": [{"key": "status", "action": ""}]})
        before = self.files()
        code, _, err = self.cli("approve", "LD-01", "--by", "m2")
        self.assertEqual(code, 1)  # nothing was decided
        self.assertIn("không duyệt", err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.files(), before)

    def test_review_never_overwrites_and_warns_when_old(self):
        self.item()
        self.review(decisions=[])
        record = self.folder("LD-01") / "review.json"
        before = record.read_bytes()
        self.assertNotIn("CẢNH BÁO", self.cli("review", "LD-01")[1])
        report = self.folder("LD-01") / "report.json"
        report.write_bytes(report.read_bytes() + b"\n")
        self.assertIn("report.json cũ", self.cli("review", "LD-01")[1])
        self.assertEqual(record.read_bytes(), before)

    def test_review_without_report(self):
        self.item(check=False)
        code, _, err = self.cli("review", "LD-01")
        self.assertEqual(code, 1)
        self.assertIn("chưa có report.json", err)
        self.assertFalse((self.folder("LD-01") / "review.json").exists())

    def test_approve_then_again(self):
        self.item()
        self.cli("review", "LD-01")
        self.fill()
        code, out, _ = self.cli("approve", "LD-01", "--by", "m2")
        self.assertEqual(code, 0)
        self.assertIn("đã duyệt 05_2099_ND-CP", out)
        self.assertEqual(self.catalog()["download_status"], "da_duyet")
        before = self.files()
        code, out, _ = self.cli("approve", "LD-01", "--by", "m2")
        self.assertEqual(code, 0)
        self.assertIn("đã duyệt trước đó, không ghi gì", out)
        self.assertEqual(self.files(), before)

    def test_approve_refuses_the_downloader(self):
        self.item()
        self.review()
        code, _, err = self.cli("approve", "LD-01", "--by", "m1")
        self.assertEqual(code, 1)
        self.assertIn("trùng người tải", err)

    def test_stop_while_writing_asks_to_run_the_same_command(self):
        self.item()
        self.review()
        real = b5_approve.write_bytes_atomic

        def full(path, data):
            if path.name == "manifest.jsonl":
                raise OSError("đĩa đầy")
            real(path, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", full):
            code, _, err = self.cli("approve", "LD-01", "--by", "m2")
        self.assertEqual(code, 1)
        self.assertIn('chạy lại đúng lệnh cũ: python -m intake approve LD-01 --by "m2"', err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(self.table()["LD-01"][3], "approve")
        self.assertEqual(self.cli("approve", "LD-01", "--by", "m2")[0], 0)

    def test_work_left_for_a_person_is_printed(self):
        self.item()
        done = b5_approve.Approved("LD-01", "05_2099_ND-CP", True, unconcluded=["X: vì thử"],
                                   kept_foreign=["ma-quan-he"], leftover=["van_ban/cu.docx"])
        with mock.patch.object(cli_review, "approve", return_value=done):
            code, out, _ = self.cli("approve", "LD-01", "--by", "m2")
        self.assertEqual(code, 0)
        for wanted in ("X: vì thử", "ma-quan-he", "van_ban/cu.docx"):
            self.assertIn(wanted, out)


class StatusTests(CliCase):
    def test_table_and_no_write(self):
        self.item()
        self.item("LD-02", "06/2099/NĐ-CP", check=False)
        self.item("LD-03", "07/2099/NĐ-CP", check=False,
                  structure={"stopped": {"code": "no_article", "detail": "x"}})
        self.row("LD-04", "08/2099/NĐ-CP")
        self.row("LD-05", "09/2099/NĐ-CP", download_status="bo_qua")
        before = self.files()
        table = self.table()
        self.assertEqual(self.files(), before)
        self.assertEqual(self.code, 1)
        self.assertEqual(sorted(table), ["LD-01", "LD-02", "LD-03", "LD-04"])
        self.assertEqual(table["LD-01"][0], "needs_review")
        self.assertEqual(table["LD-01"][2].split("/")[0], "1")
        self.assertEqual(table["LD-02"][0], "proposed")
        self.assertEqual(table["LD-03"][:2], ["dừng B2", "B2 no_article"])
        self.assertEqual(table["LD-04"], ["inbox", "", "", "không"])

    def test_approved_rows_need_all(self):
        self.item()
        self.approved()
        self.assertEqual(self.table(), {})
        self.assertEqual(self.table("--all")["LD-01"][::3], ["approved", "-"])
        self.assertEqual(self.code, 0)


class StaleTests(InboxCase):
    def setUp(self):
        super().setUp()
        self.tree(fx.catalog_row("LD-01"))
        self.put("LD-01.docx", docx())
        self.assertEqual(run_cli(self.root, "run", "LD-01")[0], 0)
        folder = self.root / "xu_ly" / "LD-01"
        self.proposal = folder / "proposed.meta.json"
        self.proposal.write_text(json.dumps(
            {"id": "LD-01", "doc_id": self.item()["doc_id"], "agent": "sonnet", "created_at": "2099-05-21",
             "fields": {}, "not_found": [], "conflicts": []}), encoding="utf-8")
        run_cli(self.root, "b4", "LD-01")

    def rerun(self) -> str:
        return run_cli(self.root, "status")[1].splitlines()[1].split(" | ")[4]

    def test_each_step_that_is_old(self):
        self.assertEqual(self.rerun(), "không")
        self.proposal.write_text(self.proposal.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        self.assertEqual(self.rerun(), "b4")
        copy = self.root / "xu_ly" / "LD-01" / self.item()["file_name"]
        data = copy.read_bytes()
        copy.write_bytes(data + b" ")
        self.assertEqual(self.rerun(), "b2")
        copy.write_bytes(data)
        self.put("LD-01.docx", docx(extra="mới"))
        self.assertEqual(self.rerun(), "b1")

    def test_catalog_cells(self):
        self.tree(fx.catalog_row("LD-01", status="con_hieu_luc"))  # written by approve: B1 does not read it
        self.assertEqual(self.rerun(), "b4")
        self.tree(fx.catalog_row("LD-01", title="Tên khác"))
        self.assertEqual(self.rerun(), "b1")

    def test_damaged_work_file_is_unknown(self):
        (self.root / "xu_ly" / "LD-01" / "text.md").unlink()
        self.assertEqual(self.rerun(), "không rõ")


class CoverageTests(CliCase):
    def test_counts_by_domain_group_and_status(self):
        self.row("LD-01", "05/2099/NĐ-CP", groups="LD1 LD2", download_status="da_tai")
        self.row("LD-02", "06/2099/NĐ-CP", groups="LD1", download_status="bo_qua")
        self.row("HN-01", "07/2099/NĐ-CP", groups="", domain="hon_nhan_gia_dinh", download_status="chua_tim")
        before = self.files()
        code, out, _ = self.cli("coverage")
        self.assertEqual((code, self.files()), (0, before))
        lines = out.splitlines()
        self.assertIn("lao_dong | LD1 | 0 | 0 | 1 | 0 | 1 | 2", lines)
        self.assertIn("lao_dong | (cả lĩnh vực) | 0 | 0 | 1 | 0 | 1 | 2", lines)
        self.assertIn("hon_nhan_gia_dinh | (không nhóm) | 1 | 0 | 0 | 0 | 0 | 1", lines)
        self.assertEqual(lines[-1], "Tổng: 3 dòng")


if __name__ == "__main__":
    unittest.main()
