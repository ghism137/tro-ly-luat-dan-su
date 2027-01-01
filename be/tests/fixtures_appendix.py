"""Separate appendix files added to the made-up batch of `fixtures_e2e` (spec 002 FR-034)."""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ingestion.v2_chunker import main as chunker
from intake.b1_doc import SofficeMissing
from intake.catalog import update_row
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_cli import run_cli
from tests.test_intake_e2e import TODAY

PL = "903_2021_ND-CP__pl01"
ENTRY = "Mục thử của phụ lục do nhóm tự đặt ra, không lấy từ văn bản nào."


def no_soffice(source, out_dir):
    raise SofficeMissing


def appendix_docx(*before: str, heading: str = "PHỤ LỤC I", entry: str = ENTRY) -> bytes:
    lines = [*before, heading, "DANH MỤC MẪU", entry, "Mục thử thứ hai cũng do nhóm tự đặt ra cho đủ chữ."]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


def attached(number: str) -> str:
    return f"(Kèm theo Nghị định số {number} ngày 12 tháng 4 năm 2021 của Chính phủ)"


def a_docx() -> bytes:
    lines = [*e.head(e.NUMBERS[e.A], "02 tháng 02 năm 2018"), "Điều 1. Phạm vi", "Nội dung văn bản cũ.",
             "Điều 2. Hiệu lực thi hành", e.effect("01 tháng 4 năm 2020"), *e.SIGNATURE]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


class AppendixCase(unittest.TestCase):
    def setUp(self):
        temporary = [tempfile.TemporaryDirectory() for _ in range(2)]
        for folder in temporary:
            self.addCleanup(folder.cleanup)
        self.root, self.out = (Path(folder.name) for folder in temporary)
        e.make_inbox(self.root)

    def put(self, name: str, data: bytes) -> None:
        (self.root / "nhap" / "quy_pham" / "LD" / name).write_bytes(data)

    def check(self, data: bytes, result: str) -> None:
        with (self.root / "xu_ly" / "kiem_dang_file.csv").open("a", encoding="utf-8") as handle:
            handle.write(f"{hashlib.sha256(data).hexdigest()},{result},{result}\n")

    def cli(self, *argv) -> tuple[int, str, str]:
        code, out, err = run_cli(self.root, *argv, today=TODAY, convert=no_soffice)
        self.assertNotIn("Traceback", err)
        return code, out, err

    def work(self, catalog_id: str, name: str) -> dict:
        return json.loads((self.root / "xu_ly" / catalog_id / name).read_text(encoding="utf-8"))

    def prepare(self, *ids: str) -> None:
        for catalog_id in ids:
            self.cli("run", catalog_id)
            e.propose(self.root, catalog_id)
            self.cli("b4", catalog_id)

    def decide(self, catalog_id: str, note: str | None = None):
        self.cli("review", catalog_id)
        path = self.root / "xu_ly" / catalog_id / "review.json"
        report = self.work(catalog_id, "report.json")
        extra = {"note": note} if note else {}
        keys = dict.fromkeys(i["key"] for i in report["items"] if i["severity"] == "block")
        path.write_text(json.dumps({
            "id": catalog_id, "report_sha256": hashlib.sha256((path.parent / "report.json").read_bytes()).hexdigest(),
            "decisions": [e.accept_decision(k, TODAY.isoformat(), **extra) for k in keys]}, ensure_ascii=False),
            encoding="utf-8")
        return self.cli("approve", catalog_id, "--by", "m2")

    def reopen(self, catalog_id: str) -> None:
        update_row(self.root / "danh_muc" / "catalog.csv", catalog_id, download_status="da_tai")

    def files(self, folder: str = "van_ban") -> dict[str, bytes]:
        base = self.root / folder
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}

    def manifest(self) -> dict[str, dict]:
        text = (self.root / "van_ban" / "manifest.jsonl").read_text(encoding="utf-8")
        return {row["doc_id"]: row for row in map(json.loads, filter(None, text.split("\n")))}

    def ingest(self) -> tuple[list[dict], dict]:
        sink = io.StringIO()
        with mock.patch.dict(os.environ, {"DATA_ROOT": str(self.root)}), contextlib.redirect_stdout(sink), \
                contextlib.redirect_stderr(sink):
            chunker(["--out", str(self.out / "chunks.json"), "--as-of", TODAY.isoformat()])
        return tuple(json.loads((self.out / name).read_text(encoding="utf-8"))
                     for name in ("chunks.json", "ingestion_v2_report.json"))
