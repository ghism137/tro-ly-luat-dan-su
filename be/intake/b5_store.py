"""B5: the new content of `van_ban/` and of the catalogs, built in memory (spec 002 FR-017, FR-027, data-model §5).

Nothing is written here. The caller passes the state before this approval, so a second run after a stopped one
builds the same bytes.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from ingestion.v2_manifest import _date_errors
from ingestion.v2_redate import movers, redate
from intake.b4_expiry_dates import extra_date_errors
from intake.b4_repeal import ENDING
from intake.b5_review import ApproveError
from intake.jsonio import encode_line
from intake.schemas import validate
from intake.status_affected import CATALOGS, file_names, folder_of, judge, listed_rows, read_catalogs, saved_pages
from intake.status_reschedule import has_own_end, keeps_own_end
from intake.status_rules import EXPIRED, REPORT_COLUMNS, UNKNOWN, Basis, StatusResult, status_as_of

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


def merge_relations(old: Rows, own_files: set[str], new: list[dict], dropped: Collection[str] = ()
                    ) -> tuple[Rows, list[dict]]:
    """`(rows after the approval, the rows that were this document's own)`.

    A row is this document's when its quote stands in one of its files; only those are replaced or dropped.
    `dropped`: `relation_id` of the rows recorded by a link that the review drops; they go too. A line
    equal in `relation_id` to another document's row is that row, or refuses the approval when they disagree.
    """
    gone = {k for k, (r, _) in old.items() if r["provenance"].get("evidence_file") in own_files or k in dropped}
    mine = [r for k, (r, _) in old.items() if k in gone]
    out = {k: v for k, v in old.items() if k not in gone}
    for row in new:
        kept = out.get(row["relation_id"])
        if kept is None and (other := _other_date(out, row)):
            raise ApproveError(
                f"văn bản khác đã ghi {row['type']} cùng đích với ngày khác. Đang lưu: "
                f"{other['provenance']['evidence']!r}. Mới: {row['provenance']['evidence']!r}")
        if kept is None:
            before = old.get(row["relation_id"])
            out[row["relation_id"]] = before if before and before[0] == row else (row, None)
        elif _said(kept[0]) != _said(row):
            raise ApproveError(
                f"quan hệ {row['relation_id']} đã có từ văn bản khác với ngày hoặc partial khác (quan hệ ghi theo "
                "link thì drop dòng cũ trong cùng review). Đang lưu: "
                f"{kept[0]['provenance']['evidence']!r}. Mới: {row['provenance']['evidence']!r}")
    return out, mine


def _said(row: Mapping) -> tuple:
    return (row["effective_from"], bool(row.get("partial")), row.get("effective_to"),
            row.get("new_valid_from"), row.get("new_valid_to"),
            json.dumps(row.get("resolves"), sort_keys=True) if row.get("resolves") is not None else None,
            json.dumps(row.get("unaffected_by"), sort_keys=True) if row.get("unaffected_by") is not None else None)


def _other_date(rows: Rows, new: Mapping) -> Mapping | None:
    """A stored row that ends the same place of the same text from the same source on another day: the original and
    its consolidated text state one repeal from different sentences."""
    if new["type"] not in ENDING:
        return None
    same = ("source_doc_id", "target_doc_id", "target_locator")
    return next((r for r, _ in rows.values() if r["type"] in ENDING and r["effective_from"] != new["effective_from"]
                 and all(r[name] == new[name] for name in same)), None)


def with_generated(row: Mapping, relations: list[Mapping]) -> dict:
    out = {k: v for k, v in row.items() if k not in _GENERATED}
    for name, (types, here, there) in _GENERATED.items():
        found = sorted({r[there] for r in relations if r["type"] in types and r[here] == row["doc_id"]})
        if found:
            out[name] = found
    return out


def checked_row(row: dict) -> dict:
    errors = validate("document-meta.schema.json", row)
    errors = errors or (_date_errors(row) + extra_date_errors(row))
    if errors:
        raise ApproveError(f"meta của {row.get('doc_id')} không đạt: " + "; ".join(errors))
    return row


@dataclass
class Statuses:
    changes: list[tuple[Path, str, StatusResult]] = field(default_factory=list)  # catalog file, id, conclusion
    unconcluded: list[str] = field(default_factory=list)  # for the person: relations point here, nothing concluded


def _result(value: str, proof: Mapping, row: Mapping, mark: str) -> StatusResult:
    basis = Basis("source_page", proof.get("method"), proof.get("evidence") or proof.get("source_url"),
                  proof.get("evidence_file") or row.get("source_url"))
    return StatusResult(value, value, mark, (basis,))


def _apply(row: dict, result: StatusResult, day: str) -> dict:
    provenance = {**row["provenance"], "status": result.basis[0].provenance()}
    out = {**row, "status": result.status, "status_checked_at": row.get("status_checked_at"),
           "provenance": provenance}
    if result.status == EXPIRED:
        if not keeps_own_end(row, provenance, row["file_name"], result):
            out["valid_to"], provenance["valid_to"] = result.valid_to, result.valid_to_basis.provenance()
    elif row["status"] == EXPIRED and not has_own_end(row, provenance, row["file_name"]):
        out["valid_to"] = None
        provenance.pop("valid_to", None)
    return out


def conclude_affected(root: Path, rows: Rows, relations: list[dict], affected: set[str], own: str,
                      own_pages: Mapping, catalogs: list, dropped: set[str], *, day: str, today,
                      override: str | None, own_by_person: bool = False,
                      moved: Collection[str] = ()) -> Statuses:
    """Conclude `status` again for `affected` (research R19). Changes `rows` in place; no conclusion changes nothing.

    `dropped`: targets that lose a relation; without a conclusion their old status stays, so a person is told.
    Without a conclusion `own` keeps the status this approval has just settled, so it is not listed; evidence that
    disagrees is, unless the reviewer decided the status (`own_by_person`). `moved`: documents a `reschedules` of
    this approval dates, or dated until it.
    """
    out, mark = Statuses(), status_as_of(today, override)
    metas = {key: value[0] for key, value in rows.items()}
    days, moved_by = redate(metas, relations)[1], movers(metas, relations)
    for doc_id in sorted(affected):
        row = rows[doc_id][0] if doc_id in rows else None
        listed = listed_rows(catalogs, doc_id)
        if row is None and not listed:
            continue
        found = judge(doc_id, row, listed, days,
                      lambda: own_pages if doc_id == own else saved_pages(root, row) if row else {}, mark,
                      dropped=doc_id in dropped, moved_by=moved_by, moved=moved)
        if found.result is None or found.notice:
            settled = doc_id == own and found.undecided and not found.notice \
                and (own_by_person or not found.conflict)
            if found.reason and not settled:
                out.unconcluded.append(f"{doc_id}: {found.reason}")
            continue
        if found.row_differs:
            rows[doc_id] = (checked_row(_apply(found.base, found.result, day)), None)
        if doc_id != own:
            out.changes += [(p, c["id"], found.result) for p, c in found.catalog]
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
