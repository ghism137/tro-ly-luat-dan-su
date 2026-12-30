"""B5: P0 self-approval requires a saved source page in `xu_ly/{id}/` (spec 001 FR-011, FR-013; spec 002 FR-017)."""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.b5_approve import approve
from intake.catalog import COLUMNS, read_catalog
from intake.jsonio import write_bytes_atomic
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_b5 import NUM
from tests.fixtures_cli import run_cli

PAGE = b5.file_name(NUM).removesuffix(".docx") + "__nguon.html"
PAGE_2 = b5.file_name(NUM).removesuffix(".docx") + "__nguon-2.html"
HTML = fx.source_page_html(url=f.URL, status="Còn hiệu lực", valid_from="01/05/2099")
CLI_TODAY = dt.date(2027, 1, 10)


class SourcePageRuleTests(b5.DataCase):
    def setup_item(self, *, priority: str = "P0", snapshots: dict | None = None, content: bytes = b"made-up docx",
                   download_status: str = "da_tai", decisions: list | None = None) -> None:
        self.item(row={"priority": priority, "download_status": download_status}, snapshots=snapshots, content=content)
        if decisions is None:
            keys = dict.fromkeys(i["key"] for i in self.report()["items"] if i["severity"] == "block")
            decisions = [{"key": k, "action": "accept"} for k in keys]
        self.review(decisions=decisions)

    def self_approve(self, catalog_id: str = "LD-01", by: str = "m1", today: dt.date = b5.TODAY):
        return approve(catalog_id, by, root=self.root, today=today, self_approve=True)

    def refused_self(self, pattern: str = "bản lưu trang nguồn", by: str = "m1") -> str:
        before = self.files()
        with self.assertRaisesRegex(b5_approve.ApproveError, pattern) as caught:
            self.self_approve(by=by)
        self.assertEqual(self.files(), before)
        return str(caught.exception)

    def test_p0_self_approve_requires_snapshot_while_others_do_not(self):
        self.setup_item(priority="P0", snapshots=None)
        message = self.refused_self()
        self.assertIn("P0", message)
        self.assertIn("lưu trang nguồn", message)
        self.assertIn("nhờ người khác duyệt", message)

        result = self.approve(by="m2")
        self.assertTrue(result.changed)
        self.assertNotIn("self_approved", self.meta())

    def test_p0_self_approve_succeeds_with_snapshot(self):
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        result = self.self_approve()
        self.assertTrue(result.changed)
        self.assertTrue(self.meta()["self_approved"])
        self.assertIn(f"van_ban/lao_dong/nghi_dinh/{PAGE}", result.written)

    def test_non_p0_self_approve_does_not_require_snapshot(self):
        for priority in ("P1", "P2", "P3", ""):
            with self.subTest(priority=priority):
                self.setUp()
                self.setup_item(priority=priority, snapshots=None)
                result = self.self_approve()
                self.assertTrue(result.changed)
                self.assertTrue(self.meta()["self_approved"])

    def test_priority_in_lower_case_counts(self):
        self.setup_item(priority="p0", snapshots=None)
        self.refused_self()

    def test_stray_html_not_listed_in_intake_is_still_refused(self):
        self.setup_item(priority="P0", snapshots=None)
        (self.folder("LD-01") / PAGE).write_text(HTML, encoding="utf-8")
        self.refused_self()

    def test_deleted_snapshot_after_b1_is_refused_without_touching_files(self):
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        (self.folder("LD-01") / PAGE).unlink()
        message = self.refused_self()
        self.assertIn(PAGE, message)
        self.assertNotIn("nhờ người khác duyệt", message)  # another reviewer is stopped too

        self.setUp()
        self.setup_item(priority="P0", snapshots={PAGE: HTML, PAGE_2: HTML})
        (self.folder("LD-01") / PAGE_2).unlink()
        message = self.refused_self()
        self.assertIn(PAGE_2, message)

    def test_path_traversal_in_source_snapshot_is_refused(self):
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        intake_path = self.folder("LD-01") / "intake.json"
        record = json.loads(intake_path.read_text(encoding="utf-8"))
        record["source_snapshot"] = ["../danh_muc/catalog.csv"]
        intake_path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        self.refused_self()

    def test_reapprove_and_idempotency(self):
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        self.assertTrue(self.self_approve().changed)
        before = self.files()
        again = self.self_approve(today=dt.date(2099, 7, 1))
        self.assertFalse(again.changed)
        self.assertEqual(self.files(), before)

        # Replacing without a snapshot fails for self-approval, and succeeds for another reviewer.
        self.setup_item(priority="P0", snapshots=None, content=b"v2", download_status="da_duyet")
        self.refused_self()
        self.assertTrue(self.approve(by="m2").changed)
        self.assertNotIn("self_approved", self.meta())

        # Re-approving with a new file and snapshot under `--tu-duyet` marks `self_approved` again.
        self.setup_item(priority="P0", snapshots={PAGE: HTML}, content=b"v3", download_status="da_duyet")
        self.assertTrue(self.self_approve().changed)
        self.assertTrue(self.meta()["self_approved"])

    def test_resume_interrupted_p0_self_approval_and_refuse_when_snapshot_removed(self):
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        real = b5_approve.write_bytes_atomic

        def fail_manifest(path: Path, data: bytes) -> None:
            if path.name == "manifest.jsonl":
                raise OSError("disk full")
            real(path, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", fail_manifest), self.assertRaises(OSError):
            self.self_approve()
        self.assertFalse(json.loads((self.folder("LD-01") / "approval.json").read_text("utf-8"))["done"])
        resumed = self.self_approve(today=dt.date(2099, 7, 1))
        self.assertTrue(resumed.changed)
        self.assertTrue(self.meta()["self_approved"])

        self.setUp()
        self.setup_item(priority="P0", snapshots={PAGE: HTML})
        with mock.patch.object(b5_approve, "write_bytes_atomic", fail_manifest), self.assertRaises(OSError):
            self.self_approve()
        (self.folder("LD-01") / PAGE).unlink()
        self.refused_self()


class CliSourcePageTests(unittest.TestCase):
    def _setup_p0_decree(self, root: Path, *, with_html: bool) -> None:
        e.make_inbox(root)
        catalog = root / "danh_muc" / "catalog.csv"
        rows = read_catalog(catalog)
        for row in rows:
            if row["id"] == e.DECREE:
                row["priority"] = "P0"
                target = row
        with catalog.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        if with_html:
            html = fx.source_page_html(url=target["source_url"], status="Chưa xác định", valid_from="01/03/2020")
            (root / "nhap" / "quy_pham" / "LD" / f"{e.DECREE}.html").write_text(html, encoding="utf-8")
        for argv in (("b1", e.DECREE), ("b2", e.DECREE)):
            code, _, err = run_cli(root, *argv, today=CLI_TODAY)
            self.assertEqual(code, 0, err)
        e.propose(root, e.DECREE)
        self.assertEqual(run_cli(root, "b4", e.DECREE, today=CLI_TODAY)[0], 0)
        folder = root / "xu_ly" / e.DECREE
        sha = hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()
        decisions = [{"key": i["key"], "action": "accept"}
                     for i in json.loads((folder / "report.json").read_text("utf-8"))["items"]
                     if i["severity"] == "block"]
        (folder / "review.json").write_text(json.dumps(
            {"id": e.DECREE, "report_sha256": sha, "decisions": decisions}, ensure_ascii=False), encoding="utf-8")

    def _snapshot(self, root: Path) -> dict[str, bytes]:
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

    def test_cli_tu_duyet_p0_without_and_with_source_page(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._setup_p0_decree(root, with_html=False)
            before = self._snapshot(root)
            code, _, err = run_cli(root, "approve", e.DECREE, "--by", "m1", "--tu-duyet", today=CLI_TODAY)
            self.assertEqual(code, 1)
            self.assertIn("bản lưu trang nguồn", err)
            self.assertIn("nhờ người khác duyệt", err)
            self.assertEqual(self._snapshot(root), before)
            self.assertEqual(run_cli(root, "approve", e.DECREE, "--by", "m2", today=CLI_TODAY)[0], 0)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._setup_p0_decree(root, with_html=True)
            code, out, err = run_cli(root, "approve", e.DECREE, "--by", "m1", "--tu-duyet", today=CLI_TODAY)
            self.assertEqual(code, 0, err)
            self.assertIn("(tự duyệt)", out)
            manifest = [json.loads(x) for x in (root / "van_ban" / "manifest.jsonl").read_text("utf-8").splitlines()
                        if x]
            self.assertTrue(manifest[0]["self_approved"])
            self.assertTrue(manifest[0]["source_snapshot"])

    def test_cli_tu_duyet_p0_refuses_when_snapshot_deleted_after_b1(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._setup_p0_decree(root, with_html=True)
            intake = json.loads((root / "xu_ly" / e.DECREE / "intake.json").read_text("utf-8"))
            for name in intake["source_snapshot"]:
                (root / "xu_ly" / e.DECREE / name).unlink()
            before = self._snapshot(root)
            code, _, err = run_cli(root, "approve", e.DECREE, "--by", "m1", "--tu-duyet", today=CLI_TODAY)
            self.assertEqual(code, 1)
            self.assertIn("bản lưu trang nguồn", err)
            self.assertEqual(self._snapshot(root), before)


if __name__ == "__main__":
    unittest.main()
