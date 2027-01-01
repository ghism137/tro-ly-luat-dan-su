"""Approving one's own download, marked as such (spec 002 T069; FR-017, spec 001 FR-011, data-model §5)."""

import hashlib
import json
import unittest
from unittest import mock

from intake import b5_approve
from intake.b5_approve import approve
from intake.jsonio import write_bytes_atomic
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests import fixtures_e2e as e
from tests.fixtures_appendix import PL, AppendixCase, appendix_docx

PDF_DOC = e.doc_id(e.NUMBERS[e.PDF])
OWNER, OTHER = "m1", "m2"  # `m1` is the assignee of every made-up row


class SelfCase(AppendixCase):
    def setUp(self):
        super().setUp()
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        self.prepare(e.PDF)

    def review(self, *extra: dict) -> None:
        """`review.json` of the PDF decree: accept every `block` entry, plus the `extra` decisions."""
        folder = self.root / "xu_ly" / e.PDF
        keys = dict.fromkeys(i["key"] for i in self.work(e.PDF, "report.json")["items"] if i["severity"] == "block")
        decisions = [e.accept_decision(k, "2027-01-10") for k in keys if k not in {x["key"] for x in extra}]
        (folder / "review.json").write_text(json.dumps({
            "id": e.PDF, "report_sha256": hashlib.sha256((folder / "report.json").read_bytes()).hexdigest(),
            "decisions": [*decisions, *extra]}, ensure_ascii=False), encoding="utf-8")

    def approve(self, by: str, flag: bool = False, catalog_id: str = e.PDF):
        return self.cli("approve", catalog_id, "--by", by, *(["--tu-duyet"] if flag else []))

    def metas(self) -> list[dict]:
        """The parent and its appendix: the `.meta.json` files and the manifest lines."""
        manifest = self.manifest()
        stored = {m["doc_id"]: m for m in (json.loads(p.read_text(encoding="utf-8"))
                                           for p in (self.root / "van_ban").rglob("*.meta.json"))}
        return [store[doc_id] for store in (stored, manifest) for doc_id in (PDF_DOC, PL)]

    def refused(self, by: str, flag: bool, message: str) -> None:
        before = self.files("")
        code, _, err = self.approve(by, flag)
        self.assertEqual(code, 1, err)
        self.assertIn(message, err)
        self.assertEqual(self.files(""), before)


class ApproverTests(SelfCase):
    def test_refusals_write_nothing(self):
        self.review()
        self.refused(OWNER, False, "--tu-duyet")
        self.refused(OTHER, True, "chỉ dùng khi --by là người tải")
        path = self.root / "danh_muc" / "catalog.csv"
        lines = path.read_bytes().decode("utf-8").split("\n")
        path.write_bytes("\n".join(x.replace(f",{OWNER},", ",,") if x.startswith(f"{e.PDF},") else x
                                   for x in lines).encode("utf-8"))
        self.cli("b4", e.PDF)
        self.review()
        self.refused(OWNER, True, "assignee trống")

    def test_marked_everywhere_and_removed_by_another_reviewer(self):
        self.review()
        code, out, err = self.approve(OWNER, True)
        self.assertEqual(code, 0, err)
        self.assertIn("(tự duyệt)", out)
        for meta in self.metas():
            self.assertEqual((meta["self_approved"], meta["verified_by"]), (True, OWNER))
            self.assertEqual(validate("document-meta.schema.json", meta), [])
        status = self.cli("status", "--all")[1]
        self.assertIn(f"{e.PDF} | approved (tự duyệt) |", status)
        self.assertEqual(status.count("tự duyệt"), 1)
        self.assertNotIn("tự duyệt", self.cli("status")[1])

        before = self.files("")
        self.assertIn("đã duyệt trước đó (tự duyệt)", self.approve(OWNER, True)[1])
        self.assertEqual(self.files(""), before)
        self.refused(OWNER, False, "không duyệt, chưa ghi gì")  # the same files without the flag are not "done"
        self.refused(OTHER, True, "không duyệt, chưa ghi gì")

        chunks, report = self.ingest()
        self.assertEqual(report["blocked_documents"], [])
        self.assertTrue(any(c["doc_id"] == PDF_DOC for c in chunks))

        self.cli("b4", e.PDF)
        self.review()
        self.refused(OWNER, False, "--tu-duyet")
        code, out, err = self.approve(OTHER)
        self.assertEqual(code, 0, err)
        self.assertNotIn("tự duyệt", out)
        for meta in self.metas():
            self.assertNotIn("self_approved", meta)
        self.assertNotIn("tự duyệt", self.cli("status", "--all")[1])

    def test_only_b5_writes_the_field(self):
        path = self.root / "xu_ly" / e.PDF / "proposed.meta.json"
        clean = path.read_text(encoding="utf-8")
        proposed = json.loads(clean)
        proof = proposed["fields"]["short_name"]["provenance"]
        proposed["fields"]["self_approved"] = {"value": True, "provenance": proof}
        path.write_text(json.dumps(proposed), encoding="utf-8")
        self.cli("b4", e.PDF)
        report = self.work(e.PDF, "report.json")
        self.assertNotIn("self_approved", report["merged_meta"])
        self.assertIn("schema", [i["code"] for i in report["items"]])

        proposed = json.loads(clean)
        proposed["conflicts"] = [{"field": "self_approved", "detail": "mục thử"}]
        path.write_text(json.dumps(proposed), encoding="utf-8")
        self.cli("b4", e.PDF)
        self.review({"key": "self_approved", "action": "override", "value": True,
                            "provenance": {"method": "human", "source_url": "https://vbpl.vn/x",
                                           "checked_at": "2027-01-09"}})
        self.refused(OTHER, False, "do code ghi")
        self.review()
        self.assertEqual(self.approve(OTHER)[0], 0)
        for meta in self.metas():
            self.assertNotIn("self_approved", meta)

    def test_half_written_self_approval_resumes(self):
        self.review()

        def stop_at_manifest(where, data):
            if where.name == "manifest.jsonl":
                raise OSError("mất điện")
            write_bytes_atomic(where, data)

        with mock.patch.object(b5_approve, "write_bytes_atomic", stop_at_manifest):
            code, _, err = self.approve(OWNER, True)
        self.assertEqual(code, 1)
        self.assertIn(f'--by "{OWNER}" --tu-duyet', err)
        journal = self.work(e.PDF, "approval.json")
        self.assertEqual((journal["self_approve"], journal["done"]), (True, False))
        code, _, err = self.approve(OWNER, True)
        self.assertEqual(code, 0, err)
        for meta in self.metas():
            self.assertTrue(meta["self_approved"])

    def test_approval_by_another_person_has_no_trace_of_the_flag(self):
        self.review()
        self.assertEqual(self.approve(OTHER)[0], 0)
        self.assertNotIn("self_approve", self.work(e.PDF, "approval.json"))
        self.assertNotIn(b"self_approv", b"".join(self.files("van_ban").values()))


class NameTests(SelfCase):
    def reassign(self) -> None:
        path = self.root / "danh_muc" / "catalog.csv"
        text = path.read_bytes().decode("utf-8")
        lines = [x.replace(f",{OWNER},", f",{OTHER},") if x.startswith(f"{e.PDF},") else x for x in text.split("\n")]
        path.write_bytes("\n".join(lines).encode("utf-8"))

    def test_assignee_changed_since_b1_is_refused(self):
        self.reassign()
        self.cli("b4", e.PDF)
        self.review()
        self.refused(OWNER, False, "chạy lại từ B1")  # the meta would name the reviewer as downloader
        self.refused(OTHER, True, "chạy lại từ B1")
        self.refused("m3", False, "chạy lại từ B1")
        for command in ("b1", "b2", "b4"):
            self.cli(command, e.PDF)
        self.review()
        self.refused(OTHER, False, "--tu-duyet")
        self.assertEqual(self.approve(OWNER)[0], 0)

    def test_approved_document_can_be_approved_again_after_the_assignee_changed(self):
        self.review()
        self.assertEqual(self.approve(OWNER, True)[0], 0)
        before = self.files("van_ban")
        self.reassign()
        code, out, _ = self.cli("b1", e.PDF)
        self.assertEqual((code, self.work(e.PDF, "intake.json")["crawler"]), (0, OTHER))
        self.assertNotIn("không có file mới", out)
        self.assertEqual(self.files("van_ban"), before)
        self.assertIn("không có file mới", self.cli("b1", e.PDF)[1])  # only once
        for command in ("b2", "b4"):
            self.cli(command, e.PDF)
        self.review()
        self.assertEqual(self.approve(OWNER)[0], 0)
        self.assertTrue(all((m["crawler"], m["verified_by"]) == (OTHER, OWNER) and "self_approved" not in m
                            for m in self.metas()))

    def test_spaces_around_the_name_write_nothing_new(self):
        self.review()
        self.assertEqual(self.approve(OTHER)[0], 0)
        before = self.files("")
        code, out, err = self.approve(f"  {OTHER}  ")
        self.assertEqual(code, 0, err)
        self.assertIn("đã duyệt trước đó", out)
        self.assertEqual(self.files(""), before)
        self.assertEqual(self.manifest()[PDF_DOC]["verified_by"], OTHER)


class AffectedTests(b5.DataCase):
    def test_a_later_approval_that_rewrites_the_meta_keeps_the_mark(self):
        self.item()
        self.newer()
        self.review()
        owner = self.catalog()["assignee"]
        approve("LD-01", owner, root=self.root, today=b5.TODAY, self_approve=True)
        self.b4("LD-02")
        self.approved("LD-02")
        self.assertIn("replaced_by", self.meta())
        self.assertTrue(self.meta()["self_approved"])
        self.assertNotIn("self_approved", self.meta(b5.NEW_DOC))
        stored = [p for p in (self.root / "van_ban").rglob("*.meta.json") if p.name.startswith(b5.DOC)]
        self.assertTrue(json.loads(stored[0].read_text(encoding="utf-8"))["self_approved"])


if __name__ == "__main__":
    unittest.main()
