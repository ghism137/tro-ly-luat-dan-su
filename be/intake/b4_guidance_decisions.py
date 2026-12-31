"""Batch deduplication and `resolves` validation for B4/B5 guidance decisions (FR-041 ý 3, data-model §5)."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping

from ingestion.v2_guidance_dates import family_root, primary_changes
from intake.b4_items import WARN, item


def _line_key(row: Mapping) -> str:
    return (f"{row.get('type')}|{row.get('source_doc_id')}#{row.get('source_locator') or ''}|"
            f"{row.get('target_doc_id')}#{row.get('target_locator') or ''}")


def dedupe_relations(rows: list[tuple[int, dict]], items: list[dict]) -> list[dict]:
    """One relation per `relation_id`. Repeats disagreeing on `effective_from` or `resolves` are all dropped."""
    groups: dict[str, list[tuple[int, dict]]] = {}
    for number, row in rows:
        groups.setdefault(row["relation_id"], []).append((number, row))
    out = []
    for group in groups.values():
        first = group[0][1]
        if len(group) > 1:
            lines = ", ".join(str(number) for number, _ in group)
            if len({row["effective_from"] for _, row in group}) > 1:
                items.append(item("value_mismatch", _line_key(first), f"Dòng {lines} trùng quan hệ nhưng khác ngày",
                                  kind="relation"))
                continue
            if len({json.dumps(row.get("resolves"), sort_keys=True) for _, row in group}) > 1:
                items.append(item("value_mismatch", _line_key(first),
                                  f"Dòng {lines} cùng quan hệ nhưng khác resolves", kind="relation"))
                continue
            items.append(item("agent_conflict", _line_key(first), f"Dòng {lines} trùng quan hệ, chỉ giữ một",
                              severity=WARN, kind="relation"))
            if any(row.get("partial") for _, row in group):
                first["partial"] = True
        out.append(first)
    return out


def _guided_targets(doc_id: str, metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    roots: set[str] = set()
    frontier = [family_root(doc_id, metas)]
    seen = set(frontier)
    while frontier:
        cur = frontier.pop()
        for rel in relations:
            if rel.get("type") == "guides" and family_root(rel["source_doc_id"], metas) == cur:
                tgt = family_root(rel["target_doc_id"], metas)
                roots.add(tgt)
                if tgt not in seen:
                    seen.add(tgt)
                    frontier.append(tgt)
    return roots


def _fail(row: Mapping, detail: str, items: list[dict]) -> None:
    proof = row["provenance"]
    items.append(item("value_mismatch", _line_key(row), detail, kind="relation", value=row["effective_from"],
                      method=proof["method"], evidence=proof.get("evidence"), evidence_file=proof.get("evidence_file")))


def check_batch_guidance_decisions(context, relations: list[dict], stored: list[dict],
                                   items: list[dict]) -> list[dict]:
    """Validate `resolves` against stored and in-flight relations using the chunking day D."""
    if not any(r["type"] in ("ends_guidance", "continues") or "unaffected_by" in r for r in relations):
        return relations
    stored_by_id = {r["relation_id"]: r for r in stored if r.get("relation_id")}
    metas = {row["doc_id"]: row for row in context.manifest
             if row.get("doc_id") and row.get("doc_id") != context.doc_id}
    metas[context.doc_id] = {"doc_id": context.doc_id, **context.meta}
    all_rels = [*(r for r in stored if r.get("relation_id")), *relations]
    changes = primary_changes(metas, all_rels)
    day_by_change = {c.change_id: c.from_date for c in changes if c.change_id is not None}
    for rel in all_rels:
        if rel.get("effective_from"):
            day_by_change.setdefault(rel["relation_id"], rel["effective_from"])
    self_days: dict[str, set[str]] = {}
    for ch in changes:
        if ch.change_id is None:
            self_days.setdefault(ch.target_root, set()).add(ch.from_date)

    kept = []
    for row in relations:
        rid = row["relation_id"]
        old = stored_by_id.get(rid)
        if old is not None and "resolves" in row and row.get("resolves") != old.get("resolves"):
            _fail(row, f"Hai dòng cùng quan hệ nhưng khác resolves ({_line_key(row)}; "
                       "drop dòng cũ trước khi ghi lại)", items)
            continue
        entries = ([row["resolves"]] if row["type"] in ("ends_guidance", "continues")
                   else [e["resolves"] for e in row.get("unaffected_by") or ()])
        bad = None
        for res in entries:
            change, day = res.get("change"), res.get("from")
            if change is not None:
                expected = day_by_change.get(change)
                if expected is not None and expected != day:
                    bad = f"resolves.from ({day}) khác ngày hiệu lực của thay đổi {change} ({expected})"
                    break
            else:
                g_doc = row["source_doc_id"] if "unaffected_by" in row else row["target_doc_id"]
                targets = _guided_targets(g_doc, metas, all_rels)
                if targets and all(t in metas for t in targets):
                    days = {d for t in targets for d in self_days.get(t, ())}
                    if days and day not in days:
                        bad = f"resolves.from ({day}) khác ngày hết hiệu lực D ({', '.join(sorted(days))})"
                        break
        if bad:
            _fail(row, bad, items)
            continue
        kept.append(row)
    return kept
