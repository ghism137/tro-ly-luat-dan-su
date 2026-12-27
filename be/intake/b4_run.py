"""Read the files of one work item and write `xu_ly/{id}/report.json` (spec 002 T018, T019). Offline and repeatable."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from intake.b4_check import Inputs, build_report, check_fields
from intake.b4_relations import check_relations
from intake.catalog import read_catalog
from intake.jsonio import inputs_sha256, write_json

_WORK_FILES = ("intake.json", "structure.json", "text.md", "proposed.meta.json", "proposed.relations.jsonl")


def _json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8-sig").split("\n") if line.strip()]


def load_inputs(folder: Path, catalog_path: Path, relations_path: Path, *, today: dt.date,
                status_override: str | None = None) -> Inputs:
    """`folder` is `xu_ly/{id}/`; `relations_path` is `van_ban/relations.jsonl`, which may not exist yet."""
    folder = Path(folder)
    intake, structure = _json(folder / "intake.json"), _json(folder / "structure.json")
    rows = read_catalog(catalog_path)
    found = [row for row in rows if row["id"] == intake["id"]]
    if len(found) != 1:
        raise ValueError(f"catalog: mã {intake['id']!r} có {len(found)} dòng, cần đúng 1")
    proposed = folder / "proposed.meta.json"
    names = [Path(name).name for name in intake.get("source_snapshot", [])]
    relations = _jsonl(Path(relations_path))
    files = [folder / name for name in (*_WORK_FILES, *names)]
    digest = json.dumps([inputs_sha256(p for p in files if p.exists()), found[0], relations],
                        ensure_ascii=False, sort_keys=True)
    return Inputs(
        intake=intake, structure=structure, text=(folder / "text.md").read_bytes().decode("utf-8"),
        catalog_row=found[0], catalog_rows=tuple(rows), today=today, status_override=status_override,
        inputs_sha256=hashlib.sha256(digest.encode("utf-8")).hexdigest(),
        proposed=_json(proposed) if proposed.exists() else None,
        snapshots={name: (folder / name).read_text(encoding="utf-8-sig", errors="replace") for name in names},
        approved_relations=tuple(relations),
    )


def run_b4(folder: Path, catalog_path: Path, relations_path: Path, *, today: dt.date,
           status_override: str | None = None, relation_items: Iterable[dict] = (),
           relations: Iterable[Mapping] = ()) -> dict:
    """Check one work item, write its `report.json` and return it.

    `relation_items` and `relations` are added to those of `proposed.relations.jsonl`. `manifest.jsonl` is read
    beside `relations_path`.
    """
    inputs = load_inputs(folder, catalog_path, relations_path, today=today, status_override=status_override)
    proposed = Path(folder) / "proposed.relations.jsonl"
    lines = proposed.read_text(encoding="utf-8-sig").split("\n") if proposed.exists() else []
    manifest = _jsonl(Path(relations_path).parent / "manifest.jsonl")
    # A source's approved dates decide relations, so its row makes the report stale like any input.
    used = [row for row in manifest if any(str(row.get("doc_id")) in line for line in lines)]
    if used:
        digest = json.dumps([inputs.inputs_sha256, used], ensure_ascii=False, sort_keys=True)
        inputs = replace(inputs, inputs_sha256=hashlib.sha256(digest.encode("utf-8")).hexdigest())
    check = check_fields(inputs)
    items, checked = check_relations(inputs, lines, merged_meta=check.merged_meta, manifest=manifest)
    report = build_report(inputs, relation_items=[*relation_items, *items], relations=[*relations, *checked],
                          check=check)
    write_json(Path(folder) / "report.json", report)
    return report
