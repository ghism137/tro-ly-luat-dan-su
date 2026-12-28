"""`python -m intake` b1, b2, b4, run and the usage errors (spec 002 T022, contracts/cli.md)."""

import json
import unittest
from unittest import mock

from intake import b1_receive, cli_steps
from tests import fixtures_docx as fx
from tests.fixtures_b5 import TODAY, DataCase
from tests.fixtures_cli import run_cli
from tests.intake_b1_helpers import InboxCase, docx

NUMBERS = {"LD-01": "01/2099/NĐ-CP", "LD-02": "02/2099/NĐ-CP"}


def rows(**second) -> list[dict]:
    out = [fx.catalog_row(i, official_number=n, doc_id=n.replace("/", "_").replace("Đ", "D"))
           for i, n in NUMBERS.items()]
    out[1].update(second)
    return out


class InboxCli(InboxCase):
    def setUp(self):
        super().setUp()
        self.tree(*rows())
        self.put("LD-01.docx", docx(extra="một"))
        self.put("LD-02.docx", docx(extra="hai"))

    def cli(self, *argv):
        return run_cli(self.root, *argv)

    def bytes_of(self):
        return {name: value[0] for name, value in self.snapshot("xu_ly").items()}


class UsageTests(InboxCli):
    def test_wrong_usage_is_exit_2_and_writes_nothing(self):
        for argv in (["b1"], ["b1", "LD-01", "--all"], ["b2"], ["b4", "LD-01", "--all"], ["run"], ["b1", "LD-99"],
                     ["b2", "LD-99"], ["b4", "LD-99"], ["run", "LD-99"], ["review", "LD-99"],
                     ["approve", "LD-99", "--by", "m2"], ["approve", "LD-01", "--by", "  "], ["approve", "LD-01"],
                     ["khac"], []):
            with self.subTest(argv=argv):
                code, _, err = self.cli(*argv)
                self.assertEqual(code, 2)
                self.assertTrue(err)
        self.assertEqual(self.snapshot("xu_ly"), {})

    def test_missing_data_folders(self):
        self.assertEqual(run_cli(self.root / "khong_co", "b1", "--all")[0], 2)
        (self.root / "nhap").rename(self.root / "nhap_cu")
        code, _, err = self.cli("b1", "--all")
        self.assertEqual(code, 2)
        self.assertIn("nhap", err)


class B1Tests(InboxCli):
    def test_all_with_one_stopped_document(self):
        self.tree(*rows(source_url=""), fx.catalog_row("LD-03", download_status="bo_qua"))
        self.put("LD-03.docx", b"x")
        self.put("la_file_la.docx", b"x")
        self.put("LD-01.txt", b"x")
        code, out, _ = self.cli("b1", "--all")
        self.assertEqual(code, 1)
        self.assertIsNone(self.item("LD-01")["stopped"])
        for wanted in ("LD-01: B1 đã nhận", "LD-02: B1 DỪNG missing_source_url", "bỏ qua LD/LD-01.txt",
                       "Bỏ qua 1 dòng bo_qua", "File thừa của dòng bo_qua: LD/LD-03.docx", "LD/la_file_la.docx"):
            self.assertIn(wanted, out)
        self.assertFalse((self.root / "xu_ly" / "LD-03").exists())

    def test_one_failing_document_does_not_stop_the_batch(self):
        real = b1_receive._write

        def broken(out, item, files):
            if item["id"] == "LD-01":
                raise ValueError("hỏng thử")
            real(out, item, files)

        with mock.patch.object(b1_receive, "_write", broken):
            code, out, err = self.cli("b1", "--all")
        self.assertEqual(code, 1)
        self.assertIn("LD-01: LỖI ValueError", err)
        self.assertNotIn("Traceback", err)
        self.assertIn("LD-02: B1 đã nhận", out)
        self.assertIsNone(self.item("LD-02")["stopped"])

    def test_ids_not_due_and_rerun_writes_nothing_new(self):
        self.tree(*rows(download_status="chua_tim"))
        code, out, _ = self.cli("b1", "LD-02", "LD-01")
        self.assertEqual(code, 0)
        self.assertIn("LD-02: không nhận", out)
        before = self.snapshot("xu_ly")
        self.assertEqual(self.cli("b1", "--all")[0], 0)
        self.assertEqual(self.snapshot("xu_ly"), before)


class B2AndRunTests(InboxCli):
    def test_b2_all_reports_each_document(self):
        self.put("LD-02.docx", fx.make_docx(fx.paragraph("Không có điều nào. " * 20)))
        self.cli("b1", "--all")
        code, out, _ = self.cli("b2", "--all")
        self.assertEqual(code, 1)
        self.assertIn("LD-01: B2 đã ghi", out)
        self.assertIn("LD-02: B2 DỪNG no_article", out)
        before = self.bytes_of()
        code, out, _ = self.cli("b2", "--all")  # a stopped item stays stopped when nothing changed
        self.assertEqual(code, 1)
        self.assertIn("LD-01: B2 không đổi", out)
        self.assertIn("LD-02: B2 DỪNG no_article", out)
        self.assertEqual(self.bytes_of(), before)

    def test_b2_skips_what_b1_did_not_finish_and_bo_qua_rows(self):
        self.tree(*rows(source_url=""))
        code, out, _ = self.cli("b2", "LD-01")
        self.assertEqual(code, 1)
        self.assertIn("chưa qua B1", out)
        self.cli("b1", "--all")
        code, out, _ = self.cli("b2", "LD-02")
        self.assertEqual(code, 1)
        self.assertIn("B1 đã dừng: missing_source_url", out)
        self.tree(*rows(download_status="bo_qua"))
        code, out, _ = self.cli("b2", "--all")
        self.assertEqual(code, 0)
        self.assertIn("LD-02: bỏ qua, dòng danh mục là bo_qua", out)

    def test_b2_failure_of_one_document(self):
        self.cli("b1", "--all")
        real = cli_steps.extract

        def broken(ids, **kwargs):
            if ids == ["LD-01"]:
                raise ValueError("hỏng thử")
            return real(ids, **kwargs)

        with mock.patch.object(cli_steps, "extract", broken):
            code, out, err = self.cli("b2", "--all")
        self.assertEqual(code, 1)
        self.assertIn("LD-01: LỖI", err)
        self.assertIn("LD-02: B2 đã ghi", out)

    def test_run_calls_b4_only_with_a_proposal(self):
        code, _, _ = self.cli("run", "--all")
        self.assertEqual(code, 0)
        folder = self.root / "xu_ly" / "LD-01"
        self.assertTrue((folder / "structure.json").is_file())
        self.assertFalse((folder / "report.json").exists())
        item = self.item("LD-01")
        (folder / "proposed.meta.json").write_text(json.dumps(
            {"id": "LD-01", "doc_id": item["doc_id"], "agent": "sonnet", "created_at": "2099-05-21",
             "fields": {}, "not_found": [], "conflicts": []}), encoding="utf-8")
        code, out, _ = self.cli("run", "--all")
        self.assertEqual(code, 1)  # required fields are still empty
        self.assertIn("LD-01: B4 CÒN MỤC CHẶN", out)
        self.assertTrue((folder / "report.md").is_file())
        self.assertFalse((self.root / "xu_ly" / "LD-02" / "report.json").exists())


class B4Tests(DataCase):
    def cli(self, *argv):
        return run_cli(self.root, *argv, today=TODAY)

    def test_writes_both_reports_and_exit_codes(self):
        self.item(check=False, row={"status": "chua_xac_dinh"})
        code, out, _ = self.cli("b4", "LD-01")
        self.assertEqual(code, 0, out)
        self.assertTrue(self.report()["passed"])
        self.assertTrue((self.folder("LD-01") / "report.md").is_file())
        before = self.files()
        self.assertEqual(self.cli("b4", "--all")[0], 0)
        self.assertEqual(self.files(), before)

    def test_stopped_and_broken_documents_do_not_stop_the_others(self):
        self.item(check=False)
        self.item("LD-02", "06/2099/NĐ-CP", check=False,
                  intake={"stopped": {"code": "ocr", "detail": "cần OCR"}})
        self.item("LD-03", "07/2099/NĐ-CP", check=False)
        (self.folder("LD-03") / "text.md").unlink()
        self.item("LD-04", "08/2099/NĐ-CP", check=False)
        (self.folder("LD-04") / "structure.json").unlink()
        code, out, err = self.cli("b4", "--all")
        self.assertEqual(code, 1)
        self.assertIn("LD-01: B4 CÒN MỤC CHẶN", out)  # status_unconfirmed
        self.assertIn("LD-02: bỏ qua B4: B1 đã dừng: ocr", out)
        self.assertIn("LD-04: bỏ qua B4: chưa qua B2", out)
        self.assertIn("LD-03: LỖI FileNotFoundError", err)
        self.assertNotIn("Traceback", err)
        self.assertTrue((self.folder("LD-01") / "report.json").is_file())
        self.assertFalse((self.folder("LD-02") / "report.json").exists())

    def test_all_leaves_approved_and_unfinished_approvals_alone(self):
        self.item()
        self.approved()
        before = self.files()
        code, out, _ = self.cli("b4", "--all")
        self.assertEqual(code, 0)
        self.assertIn("đã duyệt", out)
        self.assertEqual(self.files(), before)
        (self.folder("LD-01") / "approval.json").write_text('{"done": false}', encoding="utf-8")
        code, out, _ = self.cli("b4", "LD-01")
        self.assertEqual(code, 1)
        self.assertIn("ghi dở", out)


if __name__ == "__main__":
    unittest.main()
