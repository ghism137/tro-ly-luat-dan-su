"""B4: flag the other documents whose `status` approving this one would change (spec 002 FR-026, FR-027).

The entries are `status_conflict`, `warn`, key `status|{doc_id}`; they need no decision.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from ingestion.v2_redate import movers, redate
from intake.b4_check import Inputs
from intake.b4_items import WARN, item
from intake.status_affected import (Outcome, follows_reschedules, judge, listed_rows, moved_end_notice,
                                    own_file_names, reached, read_catalogs, rescheduled, saved_pages,
                                    switched_decisions)
from intake.status_rules import EXPIRED, status_as_of

KEY_PREFIX = "status|"


def _entry(doc_id: str, row: Mapping | None, listed: list, found: Outcome) -> dict:
    record = row or listed[0][1]
    number = record.get("official_number") or doc_id
    ids = ", ".join(c["id"] for _, c in listed)
    where = f"{number} ({'mã ' + ids if ids else 'chưa có trong danh mục'})"
    url = record.get("source_url") or (listed[0][1].get("source_url") if listed else None) or None
    key = KEY_PREFIX + doc_id
    # Both places are named, so a change to either after B4 makes the report differ and B5 asks for B4 again.
    now = [f"kho đang ghi {row['status']}"] if row else []
    now += [f"danh mục đang ghi {c['status'] or '(trống)'}" for _, c in listed]
    state = "; ".join(now)
    if found.result is None or found.notice:
        return item("status_conflict", key, f"Văn bản {where}: {found.reason}. status của văn bản này giữ nguyên, "
                    f"cần người xem ({state})", severity=WARN, kind="document", catalog_value=found.current,
                    source_url=url)
    result = found.result
    old = found.catalog[0][1]["status"] if found.catalog else found.current
    end = f", valid_to = {result.valid_to}" if result.status == EXPIRED and result.valid_to else ""
    proof = result.basis[0]
    return item("status_conflict", key, f"Duyệt văn bản này sẽ đổi status của {where}: {old or '(trống)'} → "
                f"{result.status}{end} ({state})", severity=WARN, kind="document", value=result.status,
                catalog_value=old, method=proof.method, evidence=proof.quote,
                evidence_file=proof.evidence_file, source_url=url)


def _own_notice(row: Mapping | None, days: list, moved: set, moved_by: Mapping, mark: str) -> list[dict]:
    """The document under review, already stored: its status is concluded with its fields, but a day a person wrote
    that a moved relation no longer backs still has to be pointed out (R19)."""
    if not row:
        return []
    targets = {row["doc_id"], row.get("consolidates")}
    why = moved_end_notice(row, [r for r in days if r["target_doc_id"] in targets], moved, moved_by, mark)
    if not why:
        return []
    return [item("status_conflict", KEY_PREFIX + row["doc_id"], f"Văn bản đang xét: {why}", severity=WARN,
                 kind="document", catalog_value=row["status"], source_url=row.get("source_url"))]


def affected_items(inputs: Inputs, relations: Iterable[Mapping], manifest: Iterable[Mapping], store: Path,
                   catalog_folder: Path, *, meta: Mapping, undo: Mapping | None = None) -> list[dict]:
    """`relations`: those of this document that passed; `meta`: its merged meta; `store`: `van_ban/`; `manifest`:
    its rows.

    `undo` (B5 only): the catalog cells an unfinished approval changed.
    """
    doc_id = inputs.intake["doc_id"]
    rows = {row["doc_id"]: row for row in manifest}
    own = own_file_names((inputs.intake, rows.get(doc_id)))
    stored = inputs.approved_relations
    mine = [r for r in stored if r["provenance"].get("evidence_file") in own]
    after = {r["relation_id"]: r for r in relations}
    # A row another document owns stays as it is stored, also when this one states the same relation.
    after.update({r["relation_id"]: r for r in stored if r["provenance"].get("evidence_file") not in own})
    every, changed = list(after.values()), [*mine, *relations]
    mark = status_as_of(inputs.today, inputs.status_override)
    metas = {**rows, doc_id: meta}
    days, moved_by, moved = redate(metas, every)[1], movers(metas, every), rescheduled(changed, metas)
    out = _own_notice(rows.get(doc_id), days, moved, moved_by, mark)
    follows = [*follows_reschedules(changed, every, metas), *switched_decisions((rows, stored), (metas, every))]
    affected = reached(metas, [*changed, *follows]) - {doc_id}
    if not affected:
        return out
    catalogs = read_catalogs(catalog_folder, undo or {})
    for target in sorted(affected):
        row, listed = rows.get(target), listed_rows(catalogs, target)
        if row is None and not listed:
            continue
        found = judge(target, row, listed, days, lambda: saved_pages(store.parent, row) if row else {},
                      mark, moved_by=moved_by, moved=moved)
        # No basis at all and nothing to write is not worth an entry; evidence that disagrees is, and so is an
        # ending that was moved away from a status nobody can now prove.
        if found.undecided and not found.conflict and not found.stale:
            continue
        if found.reason or found.row_differs or found.catalog:
            out.append(_entry(target, row, listed, found))
    return out
