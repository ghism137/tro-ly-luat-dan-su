"""Independent tests for T069: self-approval with `self_approved` marker (spec 001 FR-011; spec 002 FR-017)."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion.v2_manifest import load_manifest
from intake.b5_approve import ApproveError, approve
from intake.b5_store import folder_of
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_e2e as e
from tests import fixtures_manifest as fm
from tests.fixtures_appendix import PL, AppendixCase, appendix_docx
from tests.fixtures_cli import run_cli
from tests.test_intake_e2e import TODAY

PDF_DOC = e.doc_id(e.NUMBERS[e.PDF])


class SchemaAndForgeryTests(AppendixCase):
    def write_review(self, catalog_id: str = e.PDF, *extra: dict, root_extra: dict | None = None) -> None:
        folder = self.root / "xu_ly" / catalog_id
        keys = dict.fromkeys(i["key"] for i in self.work(catalog_id, "report.json")["items"]
                             if i["severity"] == "block")
        decisions = [e.accept_decision(k, TODAY.isoformat()) for k in keys if k not in {x["key"] for x in extra}]
        payload = {"id": catalog_id, "decisions": [*decisions, *extra],
                   "report_sha256": hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()}
        if root_extra:
            payload.update(root_extra)
        (folder / "review.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def approve_cli(self, catalog_id: str, by: str, flag: bool = False) -> tuple[int, str, str]:
        return run_cli(self.root, "approve", catalog_id, "--by", by, *(["--tu-duyet"] if flag else []), today=TODAY)

    def stored_metas(self) -> dict[str, dict]:
        return {doc_id: json.loads((folder_of(self.root, row) / f"{row['file_name']}.meta.json").read_text("utf-8"))
                for doc_id, row in self.manifest().items()}

    def test_schema_and_manifest_loader_reject_false_and_non_true_self_approved(self):
        valid = fm.document_meta(crawler="m1", verified_by="m1", self_approved=True)
        self.assertEqual(validate("document-meta.schema.json", valid), [])
        for bad_val in (False, None, 0, 1, "true", [], {}):
            with self.subTest(bad_val=bad_val):
                errors = validate("document-meta.schema.json", {**valid, "self_approved": bad_val})
                self.assertTrue(any(err.startswith("self_approved:") for err in errors), errors)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            bad_doc = fm.document_meta("02_2099_ND-CP", crawler="m1", verified_by="m2", self_approved=False)
            fm.write_jsonl(folder / "manifest.jsonl", [bad_doc, valid])
            (folder / "contract_requirements.json").write_text("[]", encoding="utf-8")
            loaded = load_manifest(folder)
            self.assertEqual([d["doc_id"] for d in loaded.documents], ["01_2099_ND-CP"])
            self.assertEqual([(b.doc_id, "self_approved" in b.reason) for b in loaded.blocked],
                             [("02_2099_ND-CP", True)])

    def test_root_forgeries_and_review_suppression_attempts_are_blocked(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        prop_path = self.root / "xu_ly" / e.PDF / "proposed.meta.json"
        clean_prop = json.loads(prop_path.read_text(encoding="utf-8"))

        prop_path.write_text(json.dumps({**clean_prop, "self_approved": True}), encoding="utf-8")
        self.cli("b4", e.PDF)
        report = self.work(e.PDF, "report.json")
        self.assertNotIn("self_approved", report["merged_meta"])
        self.assertTrue(any(i["code"] == "schema" and i["severity"] == "block" for i in report["items"]))

        prop_path.write_text(json.dumps(clean_prop), encoding="utf-8")
        self.cli("b4", e.PDF)
        for extra, root_extra in (
            ((), {"self_approved": True}),
            (({"key": "self_approved", "action": "accept"},), None),
        ):
            self.write_review(e.PDF, *extra, root_extra=root_extra)
            before = self.files("")
            self.assertEqual(self.approve_cli(e.PDF, "m2")[0], 1)
            self.assertEqual(self.files(""), before)

        prop_path.write_text(json.dumps({**clean_prop, "conflicts": [{"field": "self_approved", "detail": "giả"}]}),
                             encoding="utf-8")
        self.cli("b4", e.PDF)
        human = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2027-01-09"}
        self.write_review(e.PDF, {"key": "self_approved", "action": "override", "value": False, "provenance": human})
        before = self.files("")
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True)[0], 1)
        self.assertEqual(self.files(""), before)

        self.write_review(e.PDF, {"key": "self_approved", "action": "drop"})
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True)[0], 0)
        for store in (self.stored_metas(), self.manifest()):
            self.assertEqual((store[PDF_DOC]["self_approved"], store[PL]["self_approved"]), (True, True))


class IdentityAndBlankAssigneeTests(b5.DataCase):
    def approve(self, catalog_id: str = "LD-01", by: str = "m2", today: dt.date = b5.TODAY, **kw):
        return approve(catalog_id, by, root=self.root, today=today, **kw)

    def test_case_and_outer_whitespace_in_member_codes(self):
        self.item(row={"assignee": "  M1  "})
        self.review()
        for bad_by in ("m1", "M1", "  m1  ", "\tM1\n"):
            self.refused("--tu-duyet", by=bad_by)
        self.refused("chỉ dùng khi --by là người tải", by="  M2  ", self_approve=True)
        self.assertTrue(self.approve("LD-01", "  m1  ", self_approve=True).changed)
        meta = self.meta()
        self.assertEqual((meta["verified_by"], meta["self_approved"]), ("m1", True))
        self.assertEqual(validate("document-meta.schema.json", meta), [])

    def test_blank_or_whitespace_assignee_refuses_with_or_without_flag(self):
        for blank in ("", "   "):
            self.item(row={"assignee": blank})
            self.review()
            self.refused("assignee trống", by="m2", self_approve=False)
            self.refused("assignee trống", by="m1", self_approve=True)

    def test_catalog_assignee_changed_after_b1_keeps_crawler_invariant(self):
        self.item(row={"assignee": "m1"})
        self.row("LD-01", b5.NUM, assignee="m2")
        self.b4()
        self.review()
        self.refused("chạy lại từ B1", by="m1", self_approve=False)

    def test_blank_assignee_after_prior_self_approval_writes_nothing(self):
        self.item(row={"assignee": "m1"})
        self.review()
        self.approve("LD-01", "m1", self_approve=True)
        self.row("LD-01", b5.NUM, assignee="", download_status="da_duyet")
        before = self.files()
        again = self.approve("LD-01", "m1", self_approve=True)
        self.assertFalse(again.changed)
        self.assertEqual(self.files(), before)
        self.refused("report.json đã cũ", by="m2", self_approve=False)
        self.b4()
        self.review()
        self.refused("assignee trống", by="m2", self_approve=False)
        self.refused("assignee trống", by="m1", self_approve=True)

    def test_rerun_with_outer_whitespace_on_same_approver_keeps_bytes(self):
        self.item(row={"assignee": "m1"})
        self.review()
        self.approve("LD-01", "m1", self_approve=True)
        before = self.files()
        again = self.approve("LD-01", "  m1  ", today=dt.date(2099, 7, 1), self_approve=True)
        self.assertFalse(again.changed)
        self.assertEqual(self.files(), before)


if __name__ == "__main__":
    unittest.main()
