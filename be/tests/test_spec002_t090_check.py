"""Independent tests for T090: missing, empty, or altered source snapshots (spec 002 FR-017)."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake import b5_approve
from intake.b1_receive import receive
from intake.b2_extract import extract
from intake.b5_approve import ApproveError, approve
from intake.jsonio import write_bytes_atomic, write_json
from intake.schemas import validate
from tests import fixtures_b5 as b5, fixtures_docx as fx, fixtures_e2e as e
from tests.fixtures_cli import run_cli

ID, URL = e.DECREE, f"https://vbpl.vn/trang-mau-{e.DECREE}"
HTML_1 = fx.source_page_html(url=URL, status="Còn hiệu lực", valid_from="01/03/2020").encode("utf-8")
HTML_2 = HTML_1 + b"<!-- 2 -->"
TAMPERED = fx.source_page_html(url=URL, status="Hết hiệu lực", valid_from="01/03/2020").encode("utf-8")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def _main_docx(extra: str = "") -> bytes:
    body = "Nội dung thử nghiệm quy định mẫu do nhóm tự đặt ra để kiểm tra quy trình nhận tệp và bản lưu." + extra
    lines = [*e.head(e.NUMBERS[ID], "10 tháng 01 năm 2020"), "Điều 1. Phạm vi", body,
             "Điều 2. Hiệu lực thi hành", e.DECREE_EFFECT, "TM. CHÍNH PHỦ", "THỦ TƯỚNG", "Người ký mẫu"]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))

def _appendix_docx() -> bytes:
    lines = ["PHỤ LỤC I", "DANH MỤC MẪU THỬ NGHIỆM",
             "Mục 1. Nội dung phụ lục thử nghiệm thứ nhất do nhóm tự đặt ra để kiểm tra nhận phụ lục riêng.",
             "Mục 2. Nội dung phụ lục thử nghiệm thứ hai cũng do nhóm tự đặt ra cho đủ ký tự tiếng Việt."]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))

def _tree(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}

def _stamps(root: Path) -> dict[str, tuple[bytes, int]]:
    return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}

def _write_review(folder: Path) -> None:
    raw = (folder / "report.json").read_bytes()
    keys = dict.fromkeys(i["key"] for i in json.loads(raw.decode("utf-8"))["items"] if i["severity"] == "block")
    write_json(folder / "review.json", {"id": folder.name, "report_sha256": _sha(raw),
                                        "decisions": [{"key": k, "action": "accept"} for k in keys]})

def _rerun_pipeline(root: Path, folder: Path) -> None:
    for step in ("b1", "b2"):
        assert run_cli(root, step, ID, today=b5.TODAY)[0] == 0
    if not (folder / "proposed.meta.json").is_file():
        e.propose(root, ID)
    run_cli(root, "b4", ID, today=b5.TODAY)
    _write_review(folder)

def _prepare(root: Path, *, priority: str = "P0", approved: bool = False) -> tuple[Path, Path]:
    row = fx.catalog_row(ID, official_number=e.NUMBERS[ID], doc_id="", groups="LD1",
                         priority=priority, status="con_hieu_luc", source_url=URL)
    fx.make_data_tree(root, [row])
    inbox = root / "nhap" / "quy_pham" / "LD"
    (inbox / f"{ID}.docx").write_bytes(_main_docx())
    (inbox / f"{ID}.html").write_bytes(HTML_1)
    folder = root / "xu_ly" / ID
    _rerun_pipeline(root, folder)
    snap = folder / json.loads((folder / "intake.json").read_text("utf-8"))["source_snapshot"][0]
    if approved:
        assert run_cli(root, "approve", ID, "--by", "m1", "--tu-duyet", today=b5.TODAY)[0] == 0
    return folder, snap


class RerunFromB1RecoveryTests(unittest.TestCase):
    def test_da_tai_rerun_b1_recovers_deleted_or_altered_snapshot_when_inbox_kept(self):
        for mode in ("deleted_same_inbox", "altered_updated_inbox"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                folder, snap = _prepare(root, priority="P0")
                if mode == "deleted_same_inbox":
                    snap.unlink()
                else:
                    snap.write_bytes(TAMPERED)
                    (root / "nhap" / "quy_pham" / "LD" / f"{ID}.html").write_bytes(HTML_2)
                before = _stamps(root)
                code, _, err = run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)
                self.assertEqual((code, _stamps(root)), (1, before))
                self.assertIn("chạy lại từ B1", err)
                _rerun_pipeline(root, folder)
                code, _, err = run_cli(root, "approve", ID, "--by", "m1", "--tu-duyet", today=b5.TODAY)
                self.assertEqual(code, 0, err)
                stored = [p.read_bytes() for p in (root / "van_ban").rglob("*__nguon.html")]
                self.assertEqual(stored, [HTML_1 if mode == "deleted_same_inbox" else HTML_2])

    def test_da_tai_rerun_b1_when_inbox_html_deleted_or_all_inbox_deleted(self):
        for priority, by, expect_ok in (("P1", ["m1", "--tu-duyet"], True), ("P0", ["m2"], True),
                                        ("P0", ["m1", "--tu-duyet"], False)):
            with self.subTest(priority=priority, by=by), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                folder, snap = _prepare(root, priority=priority)
                snap.write_bytes(TAMPERED)
                (root / "nhap" / "quy_pham" / "LD" / f"{ID}.html").unlink()
                _rerun_pipeline(root, folder)
                intake = json.loads((folder / "intake.json").read_text("utf-8"))
                self.assertEqual((intake["source_snapshot"], "source_snapshot_sha256" in intake, snap.exists()),
                                 ([], False, False))
                before = _tree(root)
                code, _, err = run_cli(root, "approve", ID, "--by", *by, today=b5.TODAY)
                self.assertEqual(code, 0 if expect_ok else 1, err)
                if not expect_ok:
                    self.assertIn("thiếu bản lưu trong intake.json", err)
                    self.assertEqual(_tree(root), before)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder, snap = _prepare(root, priority="P1")
            for p in (root / "nhap" / "quy_pham" / "LD").iterdir():
                p.unlink()
            snap.unlink()
            before = _tree(root)
            self.assertEqual((run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)[0], _tree(root)), (1, before))
            self.assertEqual(run_cli(root, "b1", ID, today=b5.TODAY)[0], 1)
            stop_code = json.loads((folder / "intake.json").read_text("utf-8"))["stopped"]["code"]
            self.assertEqual((stop_code, run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)[0]),
                             ("missing_file", 1))

    def test_da_duyet_rerun_b1_restores_deleted_snapshot_when_inbox_kept(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder, snap = _prepare(root, priority="P0", approved=True)
            snap.unlink()
            code, _, err = run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)
            self.assertEqual(code, 1)
            self.assertIn("chạy lại từ B1", err)
            code, out, err = run_cli(root, "b1", ID, today=b5.TODAY)
            self.assertEqual(code, 0, err)
            self.assertTrue(snap.is_file(), out)
            for step in ("b2", "b4"):
                run_cli(root, step, ID, today=b5.TODAY)
            _write_review(folder)
            self.assertEqual(run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)[0], 0)

    def test_da_duyet_rerun_b1_clears_altered_snapshot_when_inbox_html_deleted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder, snap = _prepare(root, priority="P1", approved=True)
            snap.write_bytes(TAMPERED)
            (root / "nhap" / "quy_pham" / "LD" / f"{ID}.html").unlink()
            code, _, err = run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)
            self.assertEqual(code, 1)
            self.assertIn("chạy lại từ B1", err)
            code, out, err = run_cli(root, "b1", ID, today=b5.TODAY)
            self.assertEqual(code, 0, err)
            self.assertEqual(json.loads((folder / "intake.json").read_text("utf-8"))["source_snapshot"], [], out)


class OldIntakeInterruptedAndReapproveTests(b5.DataCase):
    def test_old_intake_rerun_b1_adds_hash_without_changing_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder, snap = _prepare(root, priority="P1")
            intake_path = folder / "intake.json"
            old_intake = json.loads(intake_path.read_text("utf-8"))
            old_intake.pop("source_snapshot_sha256")
            write_json(intake_path, old_intake)
            rel = intake_path.relative_to(root).as_posix()
            others_before = {k: v for k, v in _stamps(root).items() if k != rel}
            receive([ID], root=root)
            self.assertEqual({k: v for k, v in _stamps(root).items() if k != rel}, others_before)
            new_intake = json.loads(intake_path.read_text("utf-8"))
            self.assertEqual((validate("intake.schema.json", new_intake), new_intake["source_snapshot_sha256"]),
                             ([], {snap.name: _sha(HTML_1)}))
            self.assertEqual(extract([ID], root=root).results[0].status, "unchanged")
            self.assertEqual({k: v for k, v in _stamps(root).items() if k != rel}, others_before)
            snap.write_bytes(TAMPERED)
            run_cli(root, "b4", ID, today=b5.TODAY)
            _write_review(folder)
            before = _stamps(root)
            code, _, err = run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)
            self.assertEqual((code, _stamps(root)), (1, before))
            self.assertIn("khác mã băm", err)

    def test_interrupted_approval_then_snapshot_altered_refuses_and_resumes(self):
        page_name = b5.file_name(b5.NUM).removesuffix(".docx") + "__nguon.html"
        raw = fx.source_page_html(url=b5.f.URL, status="Còn hiệu lực", valid_from="01/05/2099").encode("utf-8")
        self.item(row={"priority": "P0", "assignee": "m1"}, snapshots={page_name: raw.decode("utf-8")},
                  intake={"crawler": "m1", "source_snapshot_sha256": {page_name: _sha(raw)}}, check=False)
        snap = self.folder("LD-01") / page_name
        snap.write_bytes(raw)
        self.b4("LD-01")
        keys = dict.fromkeys(i["key"] for i in self.report()["items"] if i["severity"] == "block")
        self.review(decisions=[{"key": k, "action": "accept"} for k in keys])

        def stop_at_manifest(path: Path, data: bytes) -> None:
            if path.name == "manifest.jsonl":
                raise OSError("mất điện giữa chừng")
            write_bytes_atomic(path, data)
        with mock.patch.object(b5_approve, "write_bytes_atomic", stop_at_manifest), self.assertRaises(OSError):
            approve("LD-01", "m2", root=self.root, today=b5.TODAY)
        self.assertFalse(json.loads((self.folder("LD-01") / "approval.json").read_text("utf-8"))["done"])
        for bad, reason in ((TAMPERED, "khác mã băm"), (b"", "rỗng"), (None, "bị mất")):
            snap.unlink(missing_ok=True) if bad is None else snap.write_bytes(bad)
            before = _stamps(self.root)
            with self.assertRaisesRegex(ApproveError, reason):
                approve("LD-01", "m2", root=self.root, today=b5.TODAY)
            self.assertEqual(_stamps(self.root), before)
            code, _, err = run_cli(self.root, "approve", "LD-01", "--by", "m2", today=b5.TODAY)
            self.assertEqual((code, _stamps(self.root)), (1, before))
            self.assertIn(reason, err)
        snap.write_bytes(raw)
        self.assertTrue(approve("LD-01", "m2", root=self.root, today=b5.TODAY).changed)
        self.assertTrue(json.loads((self.folder("LD-01") / "approval.json").read_text("utf-8"))["done"])
        self.assertEqual(next((self.root / "van_ban").rglob(page_name)).read_bytes(), raw)

    def test_approved_doc_reapprove_with_broken_snapshot_keeps_van_ban_untouched(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder, snap = _prepare(root, priority="P0", approved=True)
            van_ban_before, danh_muc_before = _tree(root / "van_ban"), _tree(root / "danh_muc")
            snap.write_bytes(TAMPERED)
            all_before = _stamps(root)
            self.assertEqual((run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)[0], _stamps(root)),
                             (1, all_before))
            run_cli(root, "b4", ID, today=b5.TODAY)
            _write_review(folder)
            after_b4 = _stamps(root)
            code, _, err = run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)
            self.assertEqual((code, _stamps(root)), (1, after_b4))
            self.assertIn("khác mã băm", err)
            (root / "nhap" / "quy_pham" / "LD" / f"{ID}.docx").write_bytes(_main_docx(" Thêm câu mới."))
            run_cli(root, "run", ID, today=b5.TODAY)
            _write_review(folder)
            snap.write_bytes(TAMPERED)
            after_prep = _stamps(root)
            self.assertEqual((run_cli(root, "approve", ID, "--by", "m2", today=b5.TODAY)[0], _stamps(root)),
                             (1, after_prep))
            self.assertEqual((_tree(root / "van_ban"), _tree(root / "danh_muc")), (van_ban_before, danh_muc_before))


class SnapshotNamingAppendixAndOrderTests(unittest.TestCase):
    def test_second_snapshot_separate_appendix_uppercase_and_order_invariance(self):
        spec = [(f"{ID}.DOCX", _main_docx()), (f"{ID}_PL01.DOCX", _appendix_docx()),
                (f"{ID}.HTML", HTML_1), (f"{ID}_2.html", HTML_2)]
        ts = 1_800_000_000
        with tempfile.TemporaryDirectory() as tmp_a, tempfile.TemporaryDirectory() as tmp_b:
            root_a, root_b = Path(tmp_a), Path(tmp_b)
            row = fx.catalog_row(ID, official_number=e.NUMBERS[ID], doc_id="", groups="LD1",
                                 status="con_hieu_luc", source_url=URL)
            for target, ordered in ((root_a, spec), (root_b, list(reversed(spec)))):
                fx.make_data_tree(target, [dict(row)])
                for name, payload in ordered:
                    p = target / "nhap" / "quy_pham" / "LD" / name
                    p.write_bytes(payload)
                    os.utime(p, (ts, ts))
            receive([ID], root=root_a)
            orig_rglob = Path.rglob
            with mock.patch.object(Path, "rglob", lambda s, pat: reversed(list(orig_rglob(s, pat)))):
                receive([ID], root=root_b)
            raw_a = (root_a / "xu_ly" / ID / "intake.json").read_bytes()
            self.assertEqual(raw_a, (root_b / "xu_ly" / ID / "intake.json").read_bytes())
            intake = json.loads(raw_a.decode("utf-8"))
            s1, s2 = intake["source_snapshot"]
            self.assertEqual((validate("intake.schema.json", intake), intake["source_snapshot_sha256"]),
                             ([], {s1: _sha(HTML_1), s2: _sha(HTML_2)}))
            self.assertTrue(s1.endswith("__nguon.html") and s2.endswith("__nguon-2.html"))
            self.assertIsNone(intake["appendices"][0]["stopped"])
            self.assertEqual(run_cli(root_a, "b2", ID, today=b5.TODAY)[0], 0)
            e.propose(root_a, ID)
            run_cli(root_a, "b4", ID, today=b5.TODAY)
            folder = root_a / "xu_ly" / ID
            _write_review(folder)
            (folder / s2).write_bytes(TAMPERED)
            before = _stamps(root_a)
            code, _, err = run_cli(root_a, "approve", ID, "--by", "m2", today=b5.TODAY)
            self.assertEqual((code, _stamps(root_a), _tree(root_a / "van_ban")), (1, before, {}))
            self.assertIn(s2, err)
            (folder / s2).write_bytes(HTML_2)
            self.assertEqual(run_cli(root_a, "approve", ID, "--by", "m2", today=b5.TODAY)[0], 0)
            self.assertEqual({p.name: p.read_bytes() for p in (root_a / "van_ban").rglob("*.html")},
                             {s1: HTML_1, s2: HTML_2})
            self.assertEqual(len(list((root_a / "van_ban").rglob("*__pl01.docx"))), 1)
        lines = Path(__file__).read_text(encoding="utf-8").splitlines()
        self.assertTrue(len(lines) < 300 and all(len(line) <= 120 for line in lines))

if __name__ == "__main__":
    unittest.main()
