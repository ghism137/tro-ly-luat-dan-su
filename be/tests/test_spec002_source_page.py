"""T076, independent cases: P0 self-approval and the saved source page (spec 001 FR-011, FR-013; spec 002 FR-017)."""

from __future__ import annotations

import csv
import sys
import unicodedata
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.b5_approve import ApproveError, approve
from intake.catalog import COLUMNS, read_catalog
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import AppendixCase, appendix_docx, attached
from tests.test_intake_parts import PartCase, part_one, part_two

PAGE = b5.file_name(b5.NUM).removesuffix(".docx") + "__nguon.html"
HTML = fx.source_page_html(url=b5.f.URL, status="Còn hiệu lực", valid_from="01/05/2099")
REASON = "P0 tự duyệt phải có bản lưu trang nguồn"
NAME = "Người Thử"


def set_cell(path: Path, catalog_id: str, column: str, value: str) -> None:
    rows = read_catalog(path)
    for row in rows:
        if row["id"] == catalog_id:
            row[column] = value
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


class RuleCase(b5.DataCase):
    def decide(self, catalog_id: str = "LD-01") -> None:
        keys = dict.fromkeys(i["key"] for i in self.report(catalog_id)["items"] if i["severity"] == "block")
        self.review(catalog_id, decisions=[{"key": k, "action": "accept"} for k in keys])

    def make(self, *, priority: str = "P0", assignee: str = "m1", **changes) -> None:
        intake = {"crawler": assignee, **changes.pop("intake", {})}
        self.item(row={"priority": priority, "assignee": assignee}, intake=intake, **changes)
        self.decide()

    def run_as(self, by: str, self_approve: bool = True, catalog_id: str = "LD-01"):
        return approve(catalog_id, by, root=self.root, today=b5.TODAY, self_approve=self_approve)

    def rejected(self, pattern: str, by: str = "m1", self_approve: bool = True) -> str:
        before = self.files()
        with self.assertRaisesRegex(ApproveError, pattern) as caught:
            self.run_as(by, self_approve)
        self.assertEqual(self.files(), before)
        self.assertNotIn("Traceback", str(caught.exception))
        return str(caught.exception)

    def set_priority(self, value: str) -> None:
        set_cell(self.root / "danh_muc" / "catalog.csv", "LD-01", "priority", value)

    def stop_at_manifest(self, by: str = "m1") -> None:
        real = b5_approve.write_bytes_atomic

        def failing(path: Path, data: bytes) -> None:
            if path.name == "manifest.jsonl":
                raise OSError("disk full")
            real(path, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", failing), self.assertRaises(OSError):
            self.run_as(by)


class NameAndPriorityTests(RuleCase):
    def test_other_spellings_of_the_downloader_are_still_self_approval(self):
        self.make(assignee=NAME)
        for by in (f"  {NAME.upper()} ", NAME.lower(), unicodedata.normalize("NFD", NAME), f"{NAME}\u00a0"):
            with self.subTest(by=ascii(by)):
                self.rejected(REASON, by=by)
                self.rejected("--tu-duyet", by=by, self_approve=False)

    def test_priority_with_spaces_is_p0(self):
        self.make(priority=" P0 ")
        self.rejected(REASON)

    def test_priority_raised_after_b4_needs_b4_and_then_the_page(self):
        self.make(priority="P1")
        self.set_priority("P0")
        self.rejected("report.json đã cũ")
        self.b4()
        self.decide()
        self.rejected(REASON)

    def test_priority_lowered_after_b4_passes_after_b4_again(self):
        self.make()
        self.set_priority("P1")
        self.b4()
        self.decide()
        self.assertTrue(self.run_as("m1").changed)


class EmptyPageTests(RuleCase):
    # FR-011: the page is there so another person can check what the reviewer saw; an empty file shows nothing.
    @unittest.expectedFailure
    def test_an_empty_page_is_not_a_saved_page(self):
        self.make(snapshots={PAGE: ""})
        self.rejected(REASON)


class EarlierErrorTests(RuleCase):
    def test_wrong_reviewer_name_and_flag_keep_their_reason(self):
        for snapshots, delete in ((None, False), ({PAGE: HTML}, True)):
            with self.subTest(deleted=delete):
                self.setUp()
                self.make(snapshots=snapshots)
                if delete:
                    (self.folder("LD-01") / PAGE).unlink()
                self.assertNotIn(REASON, self.rejected("--tu-duyet chỉ dùng", by="m9"))
                self.assertNotIn(REASON, self.rejected("--by trống", by="  "))

    def test_missing_flag_is_reported_before_the_page(self):
        self.make()
        self.assertNotIn(REASON, self.rejected("chạy lại với --tu-duyet", self_approve=False))

    def test_downloader_in_intake_differs_from_assignee(self):
        self.make(intake={"crawler": "m7"})
        for by in ("m1", "m7"):
            self.assertNotIn(REASON, self.rejected("cột assignee đã đổi", by=by))


class LaterApprovalTests(RuleCase):
    def test_approved_by_another_without_page_cannot_turn_into_self_approval(self):
        self.make()
        self.assertTrue(self.run_as("m2", False).changed)
        self.b4()
        self.decide()
        self.rejected(REASON)

    def test_priority_raised_while_a_self_approval_is_stopped(self):
        self.make(priority="P1")
        self.stop_at_manifest()
        self.set_priority("P0")
        self.rejected("report.json đã cũ")
        self.b4()
        self.decide()
        self.rejected(REASON)

    # FR-013: the page is not mandatory for another reviewer; the refusal even advises that way out.
    @unittest.expectedFailure
    def test_another_reviewer_can_approve_after_the_page_is_deleted(self):
        self.make(snapshots={PAGE: HTML})
        (self.folder("LD-01") / PAGE).unlink()
        self.assertIn("nhờ người khác duyệt", self.rejected(REASON))
        self.assertTrue(self.run_as("m2", False).changed)


class DocumentShapeTests(RuleCase):
    def test_consolidated_text(self):
        for snapshots, ok in ((None, False), ({"hop-nhat__nguon.html": HTML}, True)):
            with self.subTest(snapshot=ok):
                self.setUp()
                self.consolidated("LD-01", row={"priority": "P0"}, snapshots=snapshots)
                self.decide()
                if ok:
                    self.assertTrue(self.run_as("m1").changed)
                else:
                    self.rejected(REASON)


class ShapeSteps:
    """P0 through the CLI with a document of several files; the saved page is added as the refusal says."""

    def approve_p0(self) -> None:
        catalog = self.root / "danh_muc" / "catalog.csv"
        set_cell(catalog, e.PDF, "priority", "P0")
        [row] = [r for r in read_catalog(catalog) if r["id"] == e.PDF]
        self.prepare(e.PDF)
        self.decide_only()
        before = self.files(".")
        code, _, err = self.cli("approve", e.PDF, "--by", row["assignee"], "--tu-duyet")
        self.assertEqual(code, 1, err)
        self.assertIn(REASON, err)
        self.assertEqual(self.files("."), before)

        html = fx.source_page_html(url=row["source_url"], status="Chưa xác định", valid_from="01/06/2021")
        self.put(f"{e.PDF}.html", html.encode("utf-8"))
        self.prepare(e.PDF)
        self.decide_only()
        code, _, err = self.cli("approve", e.PDF, "--by", row["assignee"], "--tu-duyet")
        self.assertEqual(code, 0, err)
        rows = self.manifest().values()
        self.assertTrue(all(r["self_approved"] for r in rows))
        self.assertTrue(any(r.get("source_snapshot") for r in rows))

    def decide_only(self) -> None:
        real = self.cli

        def no_approve(*argv):
            return (0, "", "") if argv[0] == "approve" else real(*argv)

        with mock.patch.object(self, "cli", no_approve):
            self.decide(e.PDF)


class AppendixPageTests(ShapeSteps, AppendixCase):
    def test_separate_appendix(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(attached(e.NUMBERS[e.PDF])))
        self.approve_p0()


class PartsPageTests(ShapeSteps, PartCase):
    def test_two_parts(self):
        self.put(f"{e.PDF}_p1.docx", part_one())
        self.put(f"{e.PDF}_p2.docx", part_two())
        self.approve_p0()


if __name__ == "__main__":
    unittest.main()
