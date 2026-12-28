"""Invented inbox for the B1 tests."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path

from intake.b1_receive import receive
from tests import fixtures_docx as fx

BODY = "Đây là đoạn chữ thử nghiệm do nhóm tự đặt để kiểm tra việc nhận tệp của hệ thống, không phải luật. " * 3
MTIME = 1_900_000_000


def docx(*first: str, extra: str = "") -> bytes:
    """A readable docx; `first` are its opening lines, `extra` makes its bytes differ."""
    lines = [*first, "Điều 1. Phạm vi thử nghiệm", BODY + extra]
    return fx.make_docx("".join(fx.paragraph(line) for line in lines))


def pdf(tag: str = "a") -> bytes:
    """B1 never opens a PDF to classify it; the check file does."""
    return f"%PDF-1.4 mau {tag}".encode()


class InboxCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def tree(self, *rows: dict) -> None:
        fx.make_data_tree(self.root, list(rows) or None)

    def put(self, name: str, data: bytes, folder: str = "LD") -> Path:
        path = self.root / "nhap" / "quy_pham" / folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        os.utime(path, (MTIME, MTIME))
        return path

    def checks(self, *rows: tuple[bytes, str, str]) -> None:
        """`(content, code result, model result)` rows of `kiem_dang_file.csv`."""
        with (self.root / "xu_ly" / "kiem_dang_file.csv").open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["sha256", "ket_qua", "model_ket_qua"])
            writer.writerows([hashlib.sha256(d).hexdigest(), code, model] for d, code, model in rows)

    def run_b1(self, ids=None, **kwargs):
        return receive(ids, root=self.root, **kwargs)

    def item(self, catalog_id: str = "LD-01") -> dict:
        return json.loads((self.root / "xu_ly" / catalog_id / "intake.json").read_text(encoding="utf-8"))

    def stopped(self, catalog_id: str = "LD-01") -> str | None:
        stop = self.item(catalog_id)["stopped"]
        return stop and stop["code"]

    def roles(self, catalog_id: str = "LD-01") -> dict[str, str]:
        return {e["inbox_name"]: e["role"] for e in self.item(catalog_id)["received"]}

    def snapshot(self, folder: str) -> dict[str, tuple[bytes, int]]:
        base = self.root / folder
        return {p.relative_to(base).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(base.rglob("*")) if p.is_file()}
