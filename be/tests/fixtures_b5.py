"""A made-up data folder for the B5 tests: work items that went through B4, and their reviews."""

import csv
import datetime as dt
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from intake.b4_run import run_b4
from intake.b5_approve import ApproveError, approve
from intake.catalog import COLUMNS, read_catalog
from intake.ids import doc_id_from_number
from intake.structure import parse_document
from tests import fixtures_b4 as f
from tests.fixtures_b4_relations import vbhn_text

TODAY = dt.date(2099, 6, 1)
NUM = "05/2099/NĐ-CP"
NEW = "09/2099/NĐ-CP"
VBHN = "10/2099/VBHN-BXX"
DOC = doc_id_from_number(NUM)
NEW_DOC = doc_id_from_number(NEW)
EFFECT = f.EFFECT
LATER = "Nghị định này có hiệu lực kể từ ngày 15 tháng 5 năm 2099."
REPLACES = f"Nghị định này thay thế Nghị định số {NUM}."
AMENDS = f"Sửa đổi khoản 1 Điều 1 của Nghị định số {NUM} như sau."
NOTE = (f"Khoản này được sửa đổi, bổ sung theo quy định tại Điều 1 của Nghị định số {NEW}, "
        "có hiệu lực kể từ ngày 01 tháng 5 năm 2099.")


def file_name(number: str) -> str:
    return f"{doc_id_from_number(number)}__thu.docx"


def quote(evidence: str, number: str, method: str = "agent") -> dict:
    return f.quote(evidence, method, file_name(number))


def relation(type_: str, source: str, evidence: str, file_of: str, locator: str | None = None,
             effective: str = "2099-05-01", **changes) -> dict:
    out = {"type": type_, "source_doc_id": doc_id_from_number(source), "source_locator": "d1", "target_doc_id": DOC,
           "target_locator": locator, "effective_from": effective, "provenance": quote(evidence, file_of)}
    out.update(changes)
    return out


def human(**changes) -> dict:
    out = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-30"}
    out.update(changes)
    return out


ACCEPT_STATUS = {"key": "status", "action": "accept",
                 "provenance": {"method": "human", "source_url": f.URL, "checked_at": TODAY.isoformat()}}


def accept(key: str) -> dict:
    """`accept` for one report key; a `status` accept carries the day the link was opened (spec 002 FR-017)."""
    return dict(ACCEPT_STATUS) if key == "status" else {"key": key, "action": "accept"}


def _dump(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


class DataCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name in ("danh_muc", "xu_ly", "van_ban"):
            (self.root / name).mkdir()
        self.rows: list[dict] = []

    # --- catalog and work items
    def row(self, catalog_id: str, number: str, **changes) -> None:
        path = self.root / "danh_muc" / "catalog.csv"
        if path.exists():
            self.rows = read_catalog(path)  # keep the cells an approval changed
        values = {"id": catalog_id, "official_number": number, "doc_id": "", **changes}  # blank, as in the real file
        self.rows = [r for r in self.rows if r["id"] != catalog_id] + [f.row(**values)]
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS)
            writer.writeheader()
            writer.writerows(self.rows)

    def folder(self, catalog_id: str) -> Path:
        return self.root / "xu_ly" / catalog_id

    def item(self, catalog_id: str = "LD-01", number: str = NUM, *, extra: tuple = (), body: str | None = None,
             notes: dict | None = None, doc_type: str = "nghi_dinh", lines: tuple = (), fields: dict | None = None,
             proposed: dict | None = None, content: bytes = b"made-up docx", row: dict | None = None,
             intake: dict | None = None, structure: dict | None = None, snapshots: dict | None = None,
             effect: str = EFFECT, day: str = "2099-05-01", check: bool = True) -> None:
        """One work item; `extra` are sentences added to its text, `body` replaces the two plain articles."""
        self.row(catalog_id, number, **(row or {}))
        doc_id, name = doc_id_from_number(number), file_name(number)
        number_line = f"Số: {number}"
        articles = body or "\n".join(["Điều 1. Phạm vi", "Nội dung thử.", "Điều 2. Hiệu lực", effect, *extra])
        text = "\n".join([f.ISSUER, number_line, f.DATE_LINE, f.TITLE, *([effect] if body else []), articles,
                          f.SIGNER])
        parsed = parse_document(text, "consolidated" if doc_type == "vbhn" else "standard")
        where = self.folder(catalog_id)
        where.mkdir(parents=True, exist_ok=True)
        (where / name).write_bytes(content)
        (where / "text.md").write_bytes(text.encode("utf-8"))
        saved = list(snapshots or {})
        for page, html in (snapshots or {}).items():
            (where / page).write_text(html, encoding="utf-8")
        _dump(where / "intake.json", f.intake(
            id=catalog_id, doc_id=doc_id, doc_type=doc_type, file_name=name, source_snapshot=saved,
            file_sha256=hashlib.sha256(content).hexdigest(), **(intake or {})))
        base = {
            "official_number": {"value": number, "provenance": quote(number_line, number, "file_text")},
            "issued_date": {"value": "2099-03-02", "provenance": quote(f.DATE_LINE, number, "file_text")},
            "issuer": {"value": "Chính phủ", "provenance": quote(f.ISSUER, number, "file_text")},
            "signers": {"value": [f.SIGNER], "provenance": quote(f.SIGNER, number, "file_text")},
            **(fields or {}),
        }
        tree = f.structure(id=catalog_id, doc_id=doc_id, nodes=parsed.nodes,
                           excluded_ranges=parsed.excluded_ranges,
                           footnotes=[{"marker": f"[^{n}]", "text": t} for n, t in (notes or {}).items()])
        tree["fields"] = base
        tree.update(structure or {})
        _dump(where / "structure.json", tree)
        values = {
            "official_title": {"value": f.TITLE, "provenance": quote(f.TITLE, number)},
            "short_name": {"value": "Nghị định thử", "provenance": quote(f.TITLE, number)},
            "valid_from": {"value": day, "provenance": quote(effect, number)},
            **(proposed or {}),
        }
        _dump(where / "proposed.meta.json", f.proposed(id=catalog_id, doc_id=doc_id) | {
            "fields": {k: v for k, v in values.items() if v is not None}})
        (where / "proposed.relations.jsonl").write_bytes(
            "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8"))
        if check:
            self.b4(catalog_id)

    def newer(self, lines: tuple | None = None, **changes) -> None:
        """A second decree, LD-02, that replaces the first one from 2099-05-15."""
        if lines is None:
            lines = (relation("replaces", NEW, REPLACES, NEW, effective="2099-05-15"),)
        self.item("LD-02", NEW, extra=(REPLACES,), lines=lines, effect=LATER, day="2099-05-15", **changes)

    def consolidated(self, catalog_id: str = "LD-03", lines: tuple | None = None, **changes) -> None:
        """A consolidated text of the first decree; its footnote records a change made by the second."""
        if lines is None:
            lines = (relation("amends", NEW, NOTE, VBHN, "d1k1"),)
        original = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."
        self.item(catalog_id, VBHN, doc_type="vbhn", body=original + "\n" + vbhn_text("", "", "[^1]"),
                  notes={"1": NOTE}, lines=lines, proposed={
                      "consolidates": {"value": DOC, "provenance": quote(original, VBHN)},
                      "consolidated_through": {"value": [NEW_DOC], "provenance": quote(original, VBHN)}}, **changes)

    def b4(self, catalog_id: str = "LD-01", today: dt.date = TODAY) -> dict:
        return run_b4(self.folder(catalog_id), self.root / "danh_muc" / "catalog.csv",
                      self.root / "van_ban" / "relations.jsonl", today=today)

    # --- review and approval
    def report(self, catalog_id: str = "LD-01") -> dict:
        return json.loads((self.folder(catalog_id) / "report.json").read_text(encoding="utf-8"))

    def review(self, catalog_id: str = "LD-01", decisions: list | None = None, **changes) -> None:
        data = (self.folder(catalog_id) / "report.json").read_bytes()
        record = {"id": catalog_id, "report_sha256": hashlib.sha256(data).hexdigest(),
                  "decisions": [ACCEPT_STATUS] if decisions is None else decisions, **changes}
        _dump(self.folder(catalog_id) / "review.json", record)

    def approve(self, catalog_id: str = "LD-01", by: str = "m2", today: dt.date = TODAY):
        return approve(catalog_id, by, root=self.root, today=today)

    def approved(self, catalog_id: str = "LD-01", decisions: list | None = None, **changes):
        self.review(catalog_id, decisions, **changes)
        return self.approve(catalog_id)

    def files(self) -> dict[str, bytes]:
        return {p.relative_to(self.root).as_posix(): p.read_bytes() for p in self.root.rglob("*") if p.is_file()}

    def refused(self, pattern: str, catalog_id: str = "LD-01", **kwargs) -> str:
        """`approve` raises with `pattern` in the message and no byte of the data folder changes."""
        before = self.files()
        with self.assertRaisesRegex(ApproveError, pattern) as caught:
            self.approve(catalog_id, **kwargs)
        self.assertEqual(self.files(), before)
        return str(caught.exception)

    # --- the store
    def lines(self, name: str) -> list[dict]:
        path = self.root / "van_ban" / name
        return [json.loads(x) for x in path.read_text(encoding="utf-8").split("\n") if x] if path.exists() else []

    def meta(self, doc_id: str = DOC) -> dict:
        [row] = [r for r in self.lines("manifest.jsonl") if r["doc_id"] == doc_id]
        return row

    def catalog(self, catalog_id: str = "LD-01") -> dict:
        [row] = [r for r in read_catalog(self.root / "danh_muc" / "catalog.csv") if r["id"] == catalog_id]
        return row
