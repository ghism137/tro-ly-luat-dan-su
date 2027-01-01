"""Read the files of one work item and write `xu_ly/{id}/report.json` (spec 002 T018, T019). Offline and repeatable."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from ingestion.v2_lapsed import flag_blocked
from ingestion.v2_manifest import blocked_relations
from intake import b4_appendix
from intake.b4_affected import affected_items
from intake.b4_check import Inputs, build_report, check_fields
from intake.b4_relations import check_relations
from intake.catalog import read_catalog
from intake.jsonio import inputs_sha256, write_json
from intake.replace import differs, of_document, stored_files, unreadable
from intake.status_affected import rescheduled

WORK_FILES = ("intake.json", "structure.json", "text.md", "proposed.meta.json", "proposed.relations.jsonl")


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").split("\n") if line.strip()]


def restore(rows: list[dict], key: str, undo: Mapping | None) -> list[dict]:
    """`rows` as they were before an unfinished approval: `undo` maps a key to its old row, `None` if new."""
    if not undo:
        return rows
    out = [row for row in rows if row.get(key) not in undo] + [row for row in undo.values() if row is not None]
    return sorted(out, key=lambda row: str(row.get(key)))


def load_inputs(folder: Path, catalog_path: Path, relations_path: Path, *, today: dt.date,
                status_override: str | None = None, undo: Mapping | None = None) -> Inputs:
    """`folder` is `xu_ly/{id}/`; `relations_path` is `van_ban/relations.jsonl`, which may not exist yet.

    `undo` (B5 only): `catalog` {id: cells} and `relations` {relation_id: row} as before its own writes.
    """
    folder = Path(folder)
    intake, structure = _json(folder / "intake.json"), _json(folder / "structure.json")
    undo = undo or {}
    rows = [{**row, **undo.get("catalog", {}).get(row["id"], {})} for row in read_catalog(catalog_path)]
    found = [row for row in rows if row["id"] == intake["id"]]
    if len(found) != 1:
        raise ValueError(f"catalog: mã {intake['id']!r} có {len(found)} dòng, cần đúng 1")
    proposed = folder / "proposed.meta.json"
    names = [Path(name).name for name in intake.get("source_snapshot", [])]
    relations = restore(_jsonl(Path(relations_path)), "relation_id", undo.get("relations"))
    files = [folder / name for name in (*WORK_FILES, *b4_appendix.work_files(intake), *names)]
    digest = json.dumps([inputs_sha256(p for p in files if p.exists()), found[0], relations],
                        ensure_ascii=False, sort_keys=True)
    # The stored rows as the chunk build reads them: what its blocked lines leave unsure is marked.
    path = Path(relations_path)
    bad = blocked_relations(path.read_bytes()) if path.exists() else []
    return Inputs(
        intake=intake, structure=structure, text=(folder / "text.md").read_bytes().decode("utf-8"),
        catalog_row=found[0], catalog_rows=tuple(rows), today=today, status_override=status_override,
        inputs_sha256=hashlib.sha256(digest.encode("utf-8")).hexdigest(),
        proposed=_json(proposed) if proposed.exists() else None,
        snapshots={name: (folder / name).read_text(encoding="utf-8-sig", errors="replace") for name in names},
        approved_relations=tuple(flag_blocked(relations, bad)), appendices=b4_appendix.load(folder, intake),
        snapshot_dates={n: day[:10] for n, day in intake.get("source_snapshot_saved_at", {}).items() if n in names},
        store=Path(relations_path).parent,
    )


def _reschedule_lines(lines: Iterable[str]) -> list[dict]:
    """The proposed `reschedules` that name their target; a broken line is reported by the relation check."""
    out = []
    for line in lines:
        try:
            row = json.loads(line) if line.strip() else None
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("type") == "reschedules" and isinstance(row.get("target_doc_id"), str):
            out.append({"type": "reschedules", "target_doc_id": row["target_doc_id"],
                        "target_locator": row.get("target_locator")})
    return out


def prepare(folder: Path, catalog_path: Path, relations_path: Path, *, today: dt.date,
            status_override: str | None = None, undo: Mapping | None = None) -> tuple[Inputs, list[str], list[dict]]:
    """`(inputs, lines of proposed.relations.jsonl, rows of manifest.jsonl)`; `inputs_sha256` covers all three.

    `manifest.jsonl` is read beside `relations_path`.
    """
    inputs = load_inputs(folder, catalog_path, relations_path, today=today, status_override=status_override,
                         undo=undo)
    proposed = Path(folder) / "proposed.relations.jsonl"
    lines = proposed.read_text(encoding="utf-8-sig").split("\n") if proposed.exists() else []
    manifest = restore(_jsonl(Path(relations_path).parent / "manifest.jsonl"), "doc_id", (undo or {}).get("manifest"))
    # A source's approved dates or guided law's structure decide relations, so its row makes the report stale.
    guided = {r.get(k) for r in inputs.approved_relations if r.get("type") == "guides"
              for k in ("source_doc_id", "target_doc_id")}
    # Also what a line of this work item reschedules: its consolidated text may be all the store has of it.
    guided |= rescheduled([*inputs.approved_relations, *_reschedule_lines(lines)])
    used = [row for row in manifest if any(str(row.get("doc_id")) in line for line in lines)
            or row.get("doc_id") in guided or row.get("consolidates") in guided]
    stored = of_document(manifest, inputs.intake["doc_id"])
    inputs = replace(inputs, stored=stored, manifest=tuple(manifest))
    if differs(inputs.intake, stored, unreadable(inputs.appendices)):  # the approved files the report names
        digest = json.dumps([inputs.inputs_sha256, stored_files(stored)], ensure_ascii=False, sort_keys=True)
        inputs = replace(inputs, inputs_sha256=hashlib.sha256(digest.encode("utf-8")).hexdigest())
    if used:
        digest = json.dumps([inputs.inputs_sha256, used], ensure_ascii=False, sort_keys=True)
        inputs = replace(inputs, inputs_sha256=hashlib.sha256(digest.encode("utf-8")).hexdigest())
    return inputs, lines, manifest


def run_b4(folder: Path, catalog_path: Path, relations_path: Path, *, today: dt.date,
           status_override: str | None = None, relation_items: Iterable[dict] = (),
           relations: Iterable[Mapping] = ()) -> dict:
    """Check one work item, write its `report.json` and return it.

    `relation_items` and `relations` are added to those of `proposed.relations.jsonl`. The other documents whose
    status those relations change are flagged too (FR-027).
    """
    inputs, lines, manifest = prepare(folder, catalog_path, relations_path, today=today,
                                      status_override=status_override)
    check = check_fields(inputs)
    items, checked = check_relations(inputs, lines, merged_meta=check.merged_meta, manifest=manifest)
    items += affected_items(inputs, checked, manifest, Path(relations_path).parent, Path(catalog_path).parent,
                            meta=check.merged_meta)
    report = build_report(inputs, relation_items=[*relation_items, *items], relations=[*relations, *checked],
                          check=check)
    write_json(Path(folder) / "report.json", report)
    return report
