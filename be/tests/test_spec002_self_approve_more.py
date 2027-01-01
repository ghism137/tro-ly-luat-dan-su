"""Additional independent tests for T069: transitions, byte-exactness, affected docs, and resume."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.b5_store import folder_of
from intake.jsonio import encode_json, encode_line, write_bytes_atomic
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import PL, AppendixCase, a_docx, appendix_docx
from tests.fixtures_cli import run_cli
from tests.test_intake_e2e import TODAY

PDF_DOC, A_DOC = e.doc_id(e.NUMBERS[e.PDF]), e.doc_id(e.NUMBERS[e.A])
A_PL = f"{A_DOC}__pl01"
LATER_DAY = dt.date(2027, 2, 15)
ALT_ENTRY_1 = "Mục thử riêng của phụ lục mới do nhóm tự đặt ra để đủ độ dài kiểm thử thay file."
ALT_ENTRY_2 = "Mục thử riêng của phụ lục văn bản cũ do nhóm tự đặt ra để đủ độ dài kiểm thử."


def pdf_as_docx() -> bytes:
    """Docx replacement for `e.PDF` with identical legal text so B2/B3 quotes remain valid."""
    lines = [*e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi", "Nội dung bản PDF thử.",
             "Điều 2. Hiệu lực thi hành", e.PDF_EFFECT, e.REPEAL, *e.SIGNATURE]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


def stop_at_manifest(where: Path, data: bytes) -> None:
    if where.name == "manifest.jsonl":
        raise OSError("mất điện")
    write_bytes_atomic(where, data)


class SelfApproveMoreCase(AppendixCase):
    def write_review(self, catalog_id: str = e.PDF) -> None:
        folder = self.root / "xu_ly" / catalog_id
        keys = dict.fromkeys(i["key"] for i in self.work(catalog_id, "report.json")["items"]
                             if i["severity"] == "block")
        payload = {"id": catalog_id, "decisions": [e.accept_decision(k, TODAY.isoformat()) for k in keys],
                   "report_sha256": hashlib.sha256((folder / "report.json").read_bytes()).hexdigest()}
        (folder / "review.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def approve_cli(self, catalog_id: str, by: str, flag: bool = False, day: dt.date = TODAY) -> tuple[int, str, str]:
        return run_cli(self.root, "approve", catalog_id, "--by", by, *(["--tu-duyet"] if flag else []), today=day)

    def stored_metas(self) -> dict[str, dict]:
        return {doc_id: json.loads((folder_of(self.root, row) / f"{row['file_name']}.meta.json").read_text("utf-8"))
                for doc_id, row in self.manifest().items()}

    def set_assignee(self, catalog_id: str, new_assignee: str) -> None:
        path = self.root / "danh_muc" / "catalog.csv"
        lines = path.read_bytes().decode("utf-8").split("\n")
        updated = [x.replace(",m1,", f",{new_assignee},") if x.startswith(f"{catalog_id},") else x for x in lines]
        path.write_bytes("\n".join(updated).encode("utf-8"))


class TransitionAndByteExactTests(SelfApproveMoreCase):
    def test_other_then_self_reapproval_with_appendix_status_and_idempotency(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        self.write_review(e.PDF)
        code, out, err = self.approve_cli(e.PDF, "m2")
        self.assertEqual(code, 0, err)
        self.assertNotIn("tự duyệt", out)
        for store in (self.stored_metas(), self.manifest()):
            self.assertNotIn("self_approved", store[PDF_DOC])
            self.assertNotIn("self_approved", store[PL])
        self.assertNotIn(f"{e.PDF} |", self.cli("status")[1])
        all_status = self.cli("status", "--all")[1]
        self.assertIn(f"{e.PDF} | approved |", all_status)
        self.assertNotIn("tự duyệt", all_status)

        before = self.files("")
        code, out, _ = self.approve_cli(e.PDF, "m2", day=LATER_DAY)
        self.assertEqual((code, self.files("")), (0, before))
        self.assertIn("đã duyệt trước đó, không ghi gì", out)

        self.put(f"{e.PDF}.docx", pdf_as_docx())
        self.put(f"{e.PDF}_pl01.docx", appendix_docx(entry=ALT_ENTRY_1))
        self.prepare(e.PDF)
        self.assertIn(f"{e.PDF} | needs_review |", self.cli("status")[1])
        self.write_review(e.PDF)
        kept_store = self.files("van_ban")
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=False)[0], 1)
        self.assertEqual(self.approve_cli(e.PDF, "m2", flag=True)[0], 1)
        self.assertEqual(self.files("van_ban"), kept_store)

        code, out, err = self.approve_cli(e.PDF, "m1", flag=True)
        self.assertEqual(code, 0, err)
        self.assertIn("(tự duyệt)", out)
        for store in (self.stored_metas(), self.manifest()):
            self.assertEqual((store[PDF_DOC]["self_approved"], store[PDF_DOC]["verified_by"]), (True, "m1"))
            self.assertEqual((store[PL]["self_approved"], store[PL]["verified_by"]), (True, "m1"))
        self.assertNotIn(f"{e.PDF} |", self.cli("status")[1])
        self.assertIn(f"{e.PDF} | approved (tự duyệt) |", self.cli("status", "--all")[1])

        before = self.files("")
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True, day=LATER_DAY)[0], 0)
        self.assertEqual(self.files(""), before)

    def test_normal_approval_bytes_match_pre_5e96643_layout(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        self.write_review(e.PDF)
        code, out, err = self.approve_cli(e.PDF, "m2")
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith(f"{e.PDF}: đã duyệt {PDF_DOC}\n"))
        journal_path = self.root / "xu_ly" / e.PDF / "approval.json"
        journal = json.loads(journal_path.read_text(encoding="utf-8"))
        self.assertEqual(set(journal), {"approved_on", "by", "done", "report_sha256", "review_sha256",
                                        "status_override", "undo", "work_sha256"})
        self.assertEqual(journal_path.read_bytes(), encode_json(journal))
        manifest_rows = self.manifest()
        expected_manifest = "".join(encode_line(manifest_rows[k]) + "\n" for k in sorted(manifest_rows)).encode("utf-8")
        self.assertEqual((self.root / "van_ban" / "manifest.jsonl").read_bytes(), expected_manifest)
        for meta_path in (self.root / "van_ban").rglob("*.meta.json"):
            rec = json.loads(meta_path.read_text(encoding="utf-8"))
            self.assertNotIn("self_approved", rec)
            self.assertEqual(meta_path.read_bytes(), encode_json(rec))

    def test_assignee_changed_without_file_change_retakes_and_approves_to_self(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        self.write_review(e.PDF)
        self.assertEqual(self.approve_cli(e.PDF, "m2")[0], 0)
        kept_store = self.files("van_ban")

        self.set_assignee(e.PDF, "m2")
        code, out, err = self.cli("b1", e.PDF)
        self.assertEqual((code, self.work(e.PDF, "intake.json")["crawler"]), (0, "m2"), err)
        self.assertNotIn("không có file mới", out)
        self.assertEqual(self.files("van_ban"), kept_store)
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])

        self.assertEqual(self.cli("b2", e.PDF)[0], 0)
        self.assertEqual(self.cli("b4", e.PDF)[0], 1)  # blocked only by `status_unconfirmed` before review
        self.write_review(e.PDF)
        self.assertEqual(self.approve_cli(e.PDF, "m2", flag=False)[0], 1)
        code, out, err = self.approve_cli(e.PDF, "m2", flag=True)
        self.assertEqual(code, 0, err)
        self.assertIn("(tự duyệt)", out)
        for store in (self.stored_metas(), self.manifest()):
            for doc_id in (PDF_DOC, PL):
                self.assertEqual((store[doc_id]["crawler"], store[doc_id]["verified_by"],
                                  store[doc_id]["self_approved"]), ("m2", "m2", True))
        self.assertIn(f"{e.PDF} | approved (tự duyệt) |", self.cli("status", "--all")[1])


class AffectedAndInterruptedTests(SelfApproveMoreCase):
    def _setup_target_and_repealer(self) -> None:
        self.put(f"{e.A}.docx", a_docx())
        self.put(f"{e.A}_pl01.docx", appendix_docx(entry=ALT_ENTRY_2))
        self.reopen(e.A)
        self.prepare(e.A)
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)

    def test_affected_target_and_its_appendix_keep_their_own_self_approved_state(self):
        self._setup_target_and_repealer()
        self.write_review(e.A)
        self.assertEqual(self.approve_cli(e.A, "m2")[0], 0)
        self.cli("b4", e.PDF)
        self.write_review(e.PDF)
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True)[0], 0)
        for store in (self.stored_metas(), self.manifest()):
            self.assertEqual((store[A_DOC]["status"], store[A_PL]["status"]), ("het_hieu_luc_toan_bo",) * 2)
            self.assertNotIn("self_approved", store[A_DOC])
            self.assertNotIn("self_approved", store[A_PL])
            self.assertEqual((store[PDF_DOC]["self_approved"], store[PL]["self_approved"]), (True, True))
        all_status = self.cli("status", "--all")[1]
        self.assertIn(f"{e.A} | approved |", all_status)
        self.assertIn(f"{e.PDF} | approved (tự duyệt) |", all_status)

    def test_normal_repealer_preserves_self_approved_on_target_and_target_appendix(self):
        self._setup_target_and_repealer()
        self.write_review(e.A)
        self.assertEqual(self.approve_cli(e.A, "m1", flag=True)[0], 0)
        self.cli("b4", e.PDF)
        self.write_review(e.PDF)
        self.assertEqual(self.approve_cli(e.PDF, "m2")[0], 0)
        for store in (self.stored_metas(), self.manifest()):
            self.assertEqual((store[A_DOC]["status"], store[A_DOC]["self_approved"]), ("het_hieu_luc_toan_bo", True))
            self.assertEqual((store[A_PL]["status"], store[A_PL]["self_approved"]), ("het_hieu_luc_toan_bo", True))
            self.assertNotIn("self_approved", store[PDF_DOC])
            self.assertNotIn("self_approved", store[PL])

    def test_interrupted_approvals_refuse_wrong_flag_and_resume_to_exact_bytes(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)
        self.write_review(e.PDF)
        with mock.patch.object(b5_approve, "update_row", side_effect=OSError("mất điện")):
            self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True)[0], 1)
        self.assertIn("duyệt ghi dở", self.cli("status")[1])
        mid_state = self.files("")
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=False)[0], 1)
        self.assertEqual(self.approve_cli(e.PDF, "m2", flag=True)[0], 1)
        self.assertEqual(self.files(""), mid_state)
        self.assertEqual(self.approve_cli(e.PDF, "m1", flag=True, day=LATER_DAY)[0], 0)
        for store in (self.stored_metas(), self.manifest()):
            self.assertEqual((store[PDF_DOC]["self_approved"], store[PL]["self_approved"]), (True, True))

        self.prepare(e.DECREE)
        self.write_review(e.DECREE)
        with mock.patch.object(b5_approve, "write_bytes_atomic", stop_at_manifest):
            self.assertEqual(self.approve_cli(e.DECREE, "m2", flag=False)[0], 1)
        mid_normal = self.files("")
        self.assertEqual(self.approve_cli(e.DECREE, "m2", flag=True)[0], 1)
        self.assertEqual(self.files(""), mid_normal)
        self.assertEqual(self.approve_cli(e.DECREE, "m2", flag=False)[0], 0)
        self.assertNotIn("self_approved", self.manifest()[e.doc_id(e.NUMBERS[e.DECREE])])


if __name__ == "__main__":
    unittest.main()
