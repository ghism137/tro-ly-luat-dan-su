"""B5: approve one work item and write the store (spec 002 T021, FR-017; data-model §5, §12).

    approve(catalog_id, by, *, root=None, today, status_override=None, self_approve=False) -> Approved

Everything is built and checked in memory first; `ApproveError` means nothing was written. The writes are recorded
beforehand in `xu_ly/{id}/approval.json` with the values they replace, so running the same approval again after a
stop ends in the same bytes, and running it again after success writes nothing. `download_status = da_duyet` is
the last change to the data.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from data_paths import data_root
from intake import b4_appendix
from intake.b4_affected import KEY_PREFIX, affected_items
from intake.b4_check import build_report, check_fields
from intake.b4_relations import check_relations
from intake.b4_run import WORK_FILES, prepare
from intake.b5_appendix import is_separate, place_appendices
from intake.b5_merge import Merged, linked_rows, merge_review
from intake.b5_review import (ApproveError, check_approver, check_missing_snapshot, check_review, check_source_page,
                              read_record, tidy_name)
from intake.b5_store import (as_bytes, catalog_name, check_report_file, checked_row, conclude_affected, file_names,
                             folder_of, merge_relations, own_change, read_catalogs, read_keyed, with_generated)
from intake.catalog import update_row
from intake.jsonio import encode_json, inputs_sha256, write_bytes_atomic, write_json
from intake.parts import file_list
from intake.replace import considered, differs, of_document, unreadable
from intake.schemas import load_schemas
from intake.status_affected import own_file_names, reached
from intake.status_rules import record_status, status_as_of

__all__ = ["ApproveError", "Approved", "approve"]
_JOURNAL = "approval.json"


@dataclass
class Approved:
    catalog_id: str
    doc_id: str
    changed: bool  # False: this approval was already complete, nothing was written
    written: list[str] = field(default_factory=list)  # paths under the data root
    status_changed: list[str] = field(default_factory=list)  # catalog ids whose `status` changed
    kept_foreign: list[str] = field(default_factory=list)  # relation_id with this source, owned by another document
    unconcluded: list[str] = field(default_factory=list)  # affected documents whose status needs a person
    leftover: list[str] = field(default_factory=list)  # files of the replaced version, not deleted


@dataclass
class _Plan:
    result: Approved
    journal: dict
    journal_path: Path
    files: dict[Path, bytes]
    statuses: list
    catalog_path: Path


def _read_journal(path: Path) -> dict | None:
    if not path.exists():
        return None
    try:
        out = json.loads(path.read_text(encoding="utf-8"))
        out["done"], out["undo"]["manifest"], out["by"]
    except (ValueError, KeyError, TypeError):
        raise ApproveError(f"{path.parent.name}/{_JOURNAL} hỏng") from None
    return out


def _check_stopped(folder: Path) -> None:
    for name in ("intake.json", "structure.json"):
        record = json.loads((folder / name).read_text(encoding="utf-8-sig"))
        if record.get("stopped"):
            raise ApproveError(f"{name} đang dừng: {record['stopped'].get('code')}, chưa duyệt được")


def _plan(catalog_id: str, by: str, root: Path, today: dt.date, override: str | None,
          self_approve: bool) -> _Plan | Approved:
    work = root / "xu_ly"
    folder = work / catalog_id
    for other in sorted(work.glob(f"*/{_JOURNAL}")):
        if other.parent.name != catalog_id and not _read_journal(other)["done"]:
            raise ApproveError(f"lần duyệt {other.parent.name} đang ghi dở, chạy lại approve cho mã đó trước")
    _check_stopped(folder)
    report, report_sha = read_record(folder / "report.json", "report.schema.json")
    review_record, review_sha = read_record(folder / "review.json", "review.schema.json")
    intake = json.loads((folder / "intake.json").read_text(encoding="utf-8-sig"))
    names = [Path(n).name for n in intake.get("source_snapshot", [])]
    keys = {"report_sha256": report_sha, "review_sha256": review_sha, "by": by, "status_override": override,
            "work_sha256": inputs_sha256(p for p in (folder / n for n in (
                *WORK_FILES, *b4_appendix.work_files(intake), *names)) if p.exists())}
    keys |= {"self_approve": True} if self_approve else {}  # absent otherwise: the journal keeps its bytes
    journal = _read_journal(folder / _JOURNAL)
    same = journal is not None and all(journal.get(k) == v for k, v in keys.items()) \
        and bool(journal.get("self_approve")) == self_approve
    catalog_path = root / "danh_muc" / catalog_name(catalog_id)
    if same and journal["done"]:
        rows = [c for p, c in read_catalogs(root / "danh_muc", {}) if p == catalog_path and c["id"] == catalog_id]
        if rows and rows[0]["download_status"] == "da_duyet":
            return Approved(catalog_id, report["doc_id"], changed=False)

    pending = journal["undo"] if journal and not journal["done"] else {}
    undo = pending if same else {}
    day = dt.date.fromisoformat(journal["approved_on"]) if same else today
    store = root / "van_ban"
    check_missing_snapshot(folder, catalog_path, catalog_id, by, intake, self_approve)
    inputs, lines, manifest_rows = prepare(folder, catalog_path, store / "relations.jsonl", today=day,
                                           status_override=override, undo=undo)
    if intake["id"] != catalog_id or report["doc_id"] != inputs.intake["doc_id"]:
        raise ApproveError("id hoặc doc_id của intake.json, report.json không khớp")
    if report["inputs_sha256"] != inputs.inputs_sha256:
        raise ApproveError("report.json đã cũ (đầu vào đã đổi), chạy lại B4 rồi duyệt lại")
    row = inputs.catalog_row
    if row["download_status"] not in ("da_tai", "da_duyet"):
        raise ApproveError(f"dòng danh mục có download_status = {row['download_status']!r}, không duyệt")
    by = check_approver(by, row.get("assignee") or "", self_approve, crawler=inputs.intake.get("crawler") or "")
    check_source_page(folder, inputs.intake, row, self_approve=self_approve)
    review = check_review(review_record, report, report_sha, catalog_id, lines=lines, linked=linked_rows(inputs))
    _check_seen(inputs, lines, manifest_rows, report, store, undo.get("catalog"))

    doc_id = inputs.intake["doc_id"]
    manifest = read_keyed(store / "manifest.jsonl", "doc_id")
    relations = read_keyed(store / "relations.jsonl", "relation_id")
    for rows, name in ((manifest, "manifest"), (relations, "relations")):
        for key, value in undo.get(name, {}).items():
            rows.pop(key, None)
            if value is not None:
                rows[key] = (value, None)
    old = manifest.get(doc_id, (None, None))[0]
    before = of_document((r for r, _ in manifest.values()), doc_id)
    if differs(inputs.intake, before, unreadable(inputs.appendices)):
        decision = review.decisions.get(doc_id)
        codes = {e["code"] for e in report["items"] if e["key"] == doc_id}
        if "duplicate_document" not in codes or not decision or decision["action"] != "accept":
            raise ApproveError("văn bản đã duyệt có file khác, cần accept mục duplicate_document để thay")
    own_files = own_file_names((inputs.intake, old))
    merged = merge_review(inputs, lines, manifest_rows, report, review, own_files, today=day)
    return _build(root, catalog_id, by, day, override, inputs, merged, manifest, relations, own_files, keys, undo,
                  pending)


def _check_seen(inputs, lines: list[str], manifest: list[dict], report: Mapping, store: Path,
                cells: Mapping | None) -> None:
    """The reviewer saw every entry B4 gives today: a new one (a later run date, an edited report) needs B4 again.

    What the report says about other documents must still be exactly so: their status changes without a decision.
    """
    check = check_fields(inputs)
    items, relations = check_relations(inputs, lines, merged_meta=check.merged_meta, manifest=manifest)
    items += affected_items(inputs, relations, manifest, store, store.parent / "danh_muc", undo=cells)

    def others(entries: list) -> list[str]:
        return sorted(json.dumps(e, sort_keys=True) for e in entries if e["key"].startswith(KEY_PREFIX))

    if others(items) != others(report["items"]):
        raise ApproveError("tình trạng văn bản bị tác động đã khác lúc chạy B4, chạy lại B4 rồi duyệt lại")
    now = build_report(inputs, relation_items=items, relations=relations, check=check)

    def keys(record: Mapping) -> set:
        return {(e["kind"], e["key"], e["code"], e["severity"]) for e in record["items"]}

    if keys(now) - keys(report):
        raise ApproveError("report.json thiếu mục mà B4 hiện ra, chạy lại B4 rồi duyệt lại")


def _build(root: Path, catalog_id: str, by: str, day: dt.date, override: str | None, inputs, merged: Merged,
           manifest: dict, relations: dict, own_files: set[str], keys: dict, undo: Mapping,
           pending: Mapping) -> _Plan:
    doc_id, folder, stamp = inputs.intake["doc_id"], root / "xu_ly" / catalog_id, day.isoformat()
    meta = {**merged.meta, "verified_by": by} | ({"self_approved": True} if keys.get("self_approve") else {})
    if merged.accepted:
        meta["accepted_issues"] = merged.accepted
    new_relations, mine = merge_relations(relations, own_files, merged.relations, merged.dropped)
    linked = [r for r, _ in new_relations.values()]
    old = manifest.get(doc_id, (None, None))[0]
    after = dict(manifest)
    after[doc_id] = (checked_row(with_generated(meta, linked)), None)
    for key, (row, _) in manifest.items():
        if key != doc_id and (fresh := with_generated(row, linked)) != row:
            after[key] = (checked_row(fresh), None)

    # Documents the relations of this one reach, before or after; a stopped run may have dropped some already.
    removed = [r for r in pending.get("relations", {}).values() if r]
    targets = reached({k: v[0] for k, v in after.items()}, [*mine, *merged.relations, *removed])
    affected = targets | (set() if merged.status_by_person else {doc_id})
    catalogs = read_catalogs(root / "danh_muc", undo.get("catalog", {}))
    lost = {r["target_doc_id"] for r in [*mine, *removed] if r["relation_id"] not in new_relations}
    statuses = conclude_affected(root, after, linked, affected, doc_id, merged.pages, catalogs, lost, day=stamp,
                                 today=day, override=override, own_by_person=merged.status_by_person)
    place_appendices(after, manifest, doc_id, list(merged.appendices),
                     lambda record: checked_row(with_generated(record, linked)))
    catalog_path = root / "danh_muc" / catalog_name(catalog_id)
    mine_row = next(c for p, c in catalogs if p == catalog_path and c["id"] == catalog_id)
    if (change := own_change(after[doc_id][0], mine_row, status_as_of(day, override))) is not None:
        statuses.changes.append((catalog_path, catalog_id, change))
    check_report_file(root / "xu_ly" / "bao_cao_hieu_luc.csv")
    if pending and not undo:  # a stopped approval replaced by a new review: what it wrote elsewhere stays
        others = {*pending.get("manifest", {}), *pending.get("catalog", {})} - {doc_id, catalog_id}
        others = {key for key in others if not key.startswith(f"{doc_id}__pl")}
        statuses.unconcluded += [f"{key}: lần ghi dở trước đã đổi, kiểm lại status" for key in sorted(others)]

    # Copies, then `.meta.json`, then the two JSONL files.
    files: dict[Path, bytes] = {}
    own = [doc_id, *(a["doc_id"] for a in merged.appendices)]
    for row in (after[key][0] for key in own):
        expected = dict(file_list(row))
        for name in file_names(row):
            data = (folder / name).read_bytes()
            if name in expected and hashlib.sha256(data).hexdigest() != expected[name]:
                raise ApproveError("file trong xu_ly/ khác file_sha256 của intake.json, chạy lại B1")
            files[folder_of(root, row) / name] = data
    changed = [k for k, v in after.items() if k in own or v[0] != manifest.get(k, (None,))[0]]
    removed_rows = [k for k in manifest if k not in after]  # appendices no longer part of the document
    for key in sorted(changed):
        record = after[key][0]
        file_names(record)
        files[folder_of(root, record) / f"{record['file_name']}.meta.json"] = encode_json(record)
    files[root / "van_ban" / "manifest.jsonl"] = as_bytes(after)
    files[root / "van_ban" / "relations.jsonl"] = as_bytes(new_relations)

    cells = {row_id: {"status": c["status"]} for p, c in catalogs
             for q, row_id, _ in statuses.changes if p == q and c["id"] == row_id}
    cells[catalog_id] = {"status": mine_row["status"], "download_status": mine_row["download_status"]}
    undo = {
        "catalog": {**undo.get("catalog", {}), **cells},
        "manifest": {k: manifest.get(k, (None,))[0] for k in (*changed, *removed_rows)},
        "relations": {k: relations.get(k, (None,))[0] for k in {*relations, *new_relations}
                      if relations.get(k, (None,))[0] != new_relations.get(k, (None,))[0]},
    }
    leftover = []
    replaced = [old] if old else []
    replaced += [row for key, (row, _) in sorted(manifest.items())
                 if is_separate(key, row) and row["parent_doc_id"] == doc_id]
    for record in replaced:
        previous = folder_of(root, record)
        names = [*file_names(record), f"{record['file_name']}.meta.json"]
        leftover += [(previous / n).relative_to(root.resolve()).as_posix() for n in names
                     if (previous / n) not in files and (previous / n).exists()]
    result = Approved(
        catalog_id, doc_id, changed=True, unconcluded=statuses.unconcluded, leftover=leftover,
        status_changed=sorted(row_id for _, row_id, _ in statuses.changes),
        kept_foreign=sorted(r["relation_id"] for r in linked
                            if r["source_doc_id"] == doc_id and r["provenance"].get("evidence_file") not in own_files))
    record = {**keys, **considered(inputs.intake, merged.appendices), "approved_on": stamp, "done": False, "undo": undo}
    return _Plan(result, record, folder / _JOURNAL, files, statuses.changes, catalog_path)


def _write(plan: _Plan, root: Path) -> Approved:
    result, base = plan.result, root.resolve()

    def note(path: Path) -> None:
        name = path.resolve().relative_to(base).as_posix()
        if name not in result.written:
            result.written.append(name)

    write_json(plan.journal_path, plan.journal)
    for path, data in plan.files.items():
        if not path.is_file() or path.read_bytes() != data:
            write_bytes_atomic(path, data)
            note(path)
    report = root / "xu_ly" / "bao_cao_hieu_luc.csv"
    for catalog_path, row_id, status in plan.statuses:
        if record_status(catalog_path, report, row_id, status, date=plan.journal["approved_on"]):
            note(report)
            note(catalog_path)
    before = plan.catalog_path.read_bytes()
    update_row(plan.catalog_path, result.catalog_id, download_status="da_duyet")
    if plan.catalog_path.read_bytes() != before:
        note(plan.catalog_path)
    write_json(plan.journal_path, {**plan.journal, "done": True})
    return result


def approve(catalog_id: str, by: str, *, root: Path | None = None, today: dt.date,
            status_override: str | None = None, self_approve: bool = False) -> Approved:
    """Approve `xu_ly/{catalog_id}/` as reviewer `by` on `today`; `root` is the data folder.

    `ApproveError`: refused, nothing written. An `OSError` while writing leaves the approval unfinished: run the
    same call again.
    """
    pattern = load_schemas()["common.schema.json"]["$defs"]["catalog_id"]["pattern"]
    if not re.fullmatch(pattern, catalog_id):
        raise ApproveError("mã danh mục không hợp lệ")
    root, by = Path(root) if root else data_root(), tidy_name(by)  # one spelling, so the journal matches again
    try:
        plan = _plan(catalog_id, by, root, today, status_override, self_approve)
    except ApproveError:
        raise
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise ApproveError(f"không duyệt được {catalog_id}: {type(error).__name__}: {error}") from error
    return plan if isinstance(plan, Approved) else _write(plan, root)
