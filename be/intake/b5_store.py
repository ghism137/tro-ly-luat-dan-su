"""B5: the new content of `van_ban/` and of the catalogs, built in memory (spec 002 FR-017, FR-027, data-model §5).

Nothing is written here. The caller passes the state before this approval, so a second run after a stopped one
builds the same bytes.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from ingestion.v2_manifest import _date_errors
from intake.b4_check import combine_pages
from intake.b5_review import ApproveError
from intake.catalog import read_catalog
from intake.check_catalog import STATUS
from intake.html_text import read_snapshot
from intake.jsonio import encode_line
from intake.legal_sources import site_of
from intake.schemas import validate
from intake.status_rules import (EXPIRED, REPORT_COLUMNS, UNKNOWN, Basis, StatusResult, conclude_status,
                                 status_as_of)

_COURT = ("an_le", "ban_an", "giai_dap")
CATALOGS = {"AL": "an_le.csv", "GD": "giai_dap.csv", "BA": "ban_an.csv"}  # by id prefix; else catalog.csv
# Generated fields (spec 001 FR-017): name -> (relation types, this document's end, the other end).
_GENERATED = {
    "amends": (("amends", "supplements"), "source_doc_id", "target_doc_id"),
    "amended_by": (("amends", "supplements"), "target_doc_id", "source_doc_id"),
    "replaces": (("replaces",), "source_doc_id", "target_doc_id"),
    "replaced_by": (("replaces",), "target_doc_id", "source_doc_id"),
    "guides": (("guides",), "source_doc_id", "target_doc_id"),
}
Rows = dict  # key -> (record, the line as stored, `None` for a new or changed record)


def catalog_name(catalog_id: str) -> str:
    return CATALOGS.get(catalog_id.split("-")[0], "catalog.csv")


def read_keyed(path: Path, key: str) -> Rows:
    """A JSONL file of the store by its key. A file that cannot be rewritten faithfully is refused."""
    out: Rows = {}
    if not path.exists():
        return out
    for number, line in enumerate(path.read_bytes().decode("utf-8-sig").split("\n"), 1):
        line = line.removesuffix("\r")
        if not line.strip():
            continue
        try:
            record = json.loads(line)
            name = record[key]
            fresh = name not in out
        except (ValueError, KeyError, TypeError):
            raise ApproveError(f"{path.name} dòng {number} hỏng hoặc thiếu {key}") from None
        if not fresh:
            raise ApproveError(f"{path.name} dòng {number} lặp {key}")
        out[name] = (record, line)
    return out


def as_bytes(rows: Rows) -> bytes:
    return "".join((rows[k][1] or encode_line(rows[k][0])) + "\n" for k in sorted(rows)).encode("utf-8")


def folder_of(root: Path, row: Mapping) -> Path:
    """`van_ban/{domain}/{doc_type}/`, court documents without the domain (data-model §1)."""
    doc_type = row["doc_type"]
    parts = (doc_type,) if doc_type in _COURT else (row["domain"], doc_type)
    base = (root / "van_ban").resolve()
    out = base.joinpath(*parts).resolve()
    if base not in out.parents:
        raise ApproveError("đường dẫn đích ra ngoài van_ban/")
    return out


def file_names(row: Mapping) -> list[str]:
    """The files of a document beside its `.meta.json`; each must be a plain name."""
    names = [row["file_name"], *row.get("source_snapshot", ()), *filter(None, [row.get("original_pdf")])]
    if any(not n or Path(n).name != n or n in (".", "..") or "\\" in n for n in names):
        raise ApproveError("tên file không hợp lệ (chứa đường dẫn)")
    return names


def merge_relations(old: Rows, own_files: set[str], new: list[dict]) -> tuple[Rows, list[dict]]:
    """`(rows after the approval, the rows that were this document's own)`.

    A row is this document's when its quote stands in one of its files; only those are replaced or dropped. A line
    equal in `relation_id` to another document's row is that row, or refuses the approval when they disagree.
    """
    mine = [r for r, _ in old.values() if r["provenance"]["evidence_file"] in own_files]
    out = {k: v for k, v in old.items() if v[0]["provenance"]["evidence_file"] not in own_files}
    for row in new:
        kept = out.get(row["relation_id"])
        if kept is None:
            before = old.get(row["relation_id"])
            out[row["relation_id"]] = before if before and before[0] == row else (row, None)
        elif (kept[0]["effective_from"], bool(kept[0].get("partial"))) != (row["effective_from"],
                                                                           bool(row.get("partial"))):
            raise ApproveError(
                f"quan hệ {row['relation_id']} đã có từ văn bản khác với ngày hoặc partial khác. Đang lưu: "
                f"{kept[0]['provenance']['evidence']!r}. Mới: {row['provenance']['evidence']!r}")
    return out, mine


def with_generated(row: Mapping, relations: list[Mapping]) -> dict:
    out = {k: v for k, v in row.items() if k not in _GENERATED}
    for name, (types, here, there) in _GENERATED.items():
        found = sorted({r[there] for r in relations if r["type"] in types and r[here] == row["doc_id"]})
        if found:
            out[name] = found
    return out


def checked_row(row: dict) -> dict:
    errors = validate("document-meta.schema.json", row)
    errors = errors or _date_errors(row)
    if errors:
        raise ApproveError(f"meta của {row.get('doc_id')} không đạt: " + "; ".join(errors))
    return row


@dataclass
class Statuses:
    changes: list[tuple[Path, str, StatusResult]] = field(default_factory=list)  # catalog file, id, conclusion
    unconcluded: list[str] = field(default_factory=list)  # for the person: relations point here, nothing concluded


def read_catalogs(root: Path, undo: Mapping) -> list[tuple[Path, dict]]:
    """`(file, row)` of every catalog, with the cells an unfinished approval changed put back."""
    out = []
    for name in ("catalog.csv", *CATALOGS.values()):
        path = root / "danh_muc" / name
        if path.exists():
            out += [(path, {**row, **undo.get(row["id"], {})}) for row in read_catalog(path)]
    return out


def _result(value: str, proof: Mapping, row: Mapping, mark: str) -> StatusResult:
    basis = Basis("source_page", proof.get("method"), proof.get("evidence") or proof.get("source_url"),
                  proof.get("evidence_file") or row.get("source_url"))
    return StatusResult(value, value, mark, (basis,))


def _apply(row: dict, result: StatusResult, day: str) -> dict:
    proof, provenance = result.basis[0], dict(row["provenance"])
    if proof.kind == "valid_from":
        provenance["status"] = dict(provenance["valid_from"])
    else:
        provenance["status"] = {"method": proof.method, "evidence": proof.quote, "evidence_file": proof.evidence_file}
    out = {**row, "status": result.status, "status_checked_at": day, "provenance": provenance}
    if result.status == EXPIRED:
        end = result.valid_to_basis
        out["valid_to"] = result.valid_to
        provenance["valid_to"] = {"method": end.method, "evidence": end.quote, "evidence_file": end.evidence_file}
    elif row["status"] == EXPIRED:
        out["valid_to"] = None
        provenance.pop("valid_to", None)
    return out


def _pages(root: Path, row: Mapping) -> dict:
    out = {}
    for name in file_names(row)[1:]:
        path = folder_of(root, row) / name
        if name.endswith(".html"):
            out[name] = read_snapshot(path.read_text(encoding="utf-8-sig", errors="replace"),
                                      site_of(row.get("source_url")) or "")
    return out


def conclude_affected(root: Path, rows: Rows, relations: list[dict], affected: set[str], own: str,
                      own_pages: Mapping, catalogs: list, dropped: set[str], *, day: str, today,
                      override: str | None, own_by_person: bool = False) -> Statuses:
    """Conclude `status` again for `affected` (research R19). Changes `rows` in place; no conclusion changes nothing.

    `dropped`: targets that lose a relation; without a conclusion their old status stays, so a person is told.
    Without a conclusion `own` keeps the status this approval has just settled, so it is not listed; evidence that
    disagrees is, unless the reviewer decided the status (`own_by_person`).
    """
    out, mark = Statuses(), status_as_of(today, override)
    for doc_id in sorted(affected):
        row = rows[doc_id][0] if doc_id in rows else None
        listed = [(p, c) for p, c in catalogs if c.get("doc_id") == doc_id and c["download_status"] != "bo_qua"]
        if row is None and not listed:
            continue
        current = row["status"] if row else listed[0][1]["status"]
        targets = {doc_id, row.get("consolidates") if row else None} - {None}
        hits = [r for r in relations if r["target_doc_id"] in targets]
        if current not in STATUS:
            out.unconcluded.append(f"{doc_id}: status trong danh mục không hợp lệ")
            continue
        pages = own_pages if doc_id == own else _pages(root, row) if row else {}

        def conclude(name: str | None = None) -> StatusResult:
            return conclude_status(
                status_as_of=mark, catalog_status=current, valid_from=row and row.get("valid_from"),
                valid_from_provenance=row and row["provenance"].get("valid_from"), relations=hits,
                consolidated_through=(row or {}).get("consolidated_through") or (), page=pages.get(name),
                page_file=name)

        result = combine_pages(conclude, pages, current)
        if result.status is None:
            settled = doc_id == own and (own_by_person or not result.conflict)
            if (hits or doc_id in dropped) and not settled:
                out.unconcluded.append(f"{doc_id}: {result.reason}")
            continue
        if row and (result.status != row["status"]
                    or (result.status == EXPIRED and row["valid_to"] != result.valid_to)):
            if result.valid_to_missing:
                out.unconcluded.append(f"{doc_id}: hết hiệu lực toàn bộ nhưng không suy ra được valid_to")
                continue
            rows[doc_id] = (checked_row(_apply(row, result, day)), None)
        if doc_id != own:
            out.changes += [(p, c["id"], result) for p, c in listed if result.status != (c["status"] or UNKNOWN)]
    return out


def own_change(row: Mapping, catalog_row: Mapping, mark: str) -> StatusResult | None:
    """The approved document's own `status` for the catalog, when it differs and has a proof."""
    proof = row["provenance"].get("status")
    if proof is None or row["status"] == (catalog_row["status"] or UNKNOWN):
        return None
    return _result(row["status"], proof, row, mark)


def check_report_file(path: Path) -> None:
    """Refuse before writing anything when `bao_cao_hieu_luc.csv` cannot be appended to."""
    if path.exists() and path.stat().st_size:
        header = next(csv.reader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline="")), [])
        if tuple(header) != REPORT_COLUMNS:
            raise ApproveError(f"{path.name}: tiêu đề cột không đúng")
