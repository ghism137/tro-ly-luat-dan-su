"""Guiding documents whose guided law changed: chunk `guidance_pending`, IngestReport, and B4 (FR-041, R12, R26)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from intake.b4_guidance_refs import _articles_of, article_of
from intake.b4_items import WARN, item
from intake.locators import contains, overlaps

from .v2_guidance_dates import (Change, Unit, apply_guidance_dates, fallback_units, family_root,
                                guidance_date_relations_on, guidance_date_warnings, primary_changes)
from .v2_guidance_summary import PendingHit, chunk_units, summarize_guidance, with_days_remaining
from .v2_validity_dates import target_of

GUIDANCE_CHUNK_THRESHOLD = "2025-07-01"
_DECISION_REL = ("ends_guidance", "continues")

__all__ = [
    "GUIDANCE_CHUNK_THRESHOLD", "PendingHit", "apply_guidance_dates", "apply_guidance_pending", "b4_guidance_affected",
    "guidance_date_relations_on", "guidance_date_warnings", "summarize_guidance", "with_days_remaining",
]


class _LazyUnits(dict):
    """Units of a document, read only when a change reaches it: B4 must not parse the whole store."""

    def __init__(self, load: Callable[[str], list[Unit]]):
        super().__init__()
        self._load = load

    def __missing__(self, doc_id: str) -> list[Unit]:
        self[doc_id] = self._load(doc_id)
        return self[doc_id]


def _same_article(a: str, b: str) -> bool:
    if a.startswith("d") and b.startswith("d"):
        return article_of(a) == article_of(b)
    return overlaps(a, b)


def _matches_guides(guide: Mapping, ch: Change, has_per_article: bool) -> bool:
    g_loc = guide.get("target_locator")
    if ch.is_minor:
        if g_loc is None:
            return not has_per_article or ch.locator is None
        return ch.locator is None or _same_article(g_loc, ch.locator)
    if g_loc is None:
        return (ch.locator is None and ch.is_whole_end) if has_per_article else True
    if ch.locator is None:
        return ch.is_whole_end
    return _same_article(g_loc, ch.locator)


def _guide_src(guide: Mapping) -> str | None:
    _, _, appendix = guide["source_doc_id"].partition("__pl")
    return f"pl{appendix}" if appendix else guide.get("source_locator")


def _decision_covers(dec: Mapping, ch: Change, part: str | None, guide_src: str | None) -> bool:
    if dec.get("partial"):
        return False
    res = dec.get("resolves") or {}
    if res.get("change") != ch.change_id or res.get("from") != ch.from_date:
        return False
    _, d_loc = target_of(dec)
    if d_loc is None:
        return True
    if part is None:
        return guide_src is not None and contains(d_loc, guide_src)
    return contains(d_loc, part)


def _is_resolved(guide: Mapping, unit: Unit, ch: Change, decs: list[Mapping]) -> bool:
    for entry in guide.get("unaffected_by") or ():
        res = entry["resolves"]
        if res["change"] == ch.change_id and res["from"] == ch.from_date:
            return True
    g_src = _guide_src(guide)
    parts = (None,) if unit.locator is None else (unit.parts or (unit.locator.split("~", 1)[0],))
    return all(any(_decision_covers(dec, ch, part, g_src) for dec in decs) for part in parts)


def _line_key(rel: Mapping) -> str:
    return (f"{rel['type']}|{rel['source_doc_id']}#{rel.get('source_locator') or ''}|"
            f"{rel['target_doc_id']}#{rel.get('target_locator') or ''}")


def _evaluate(metas: Mapping[str, Mapping], relations: list[dict],
              units_by_doc: Mapping[str, list[Unit]]
              ) -> tuple[list[PendingHit], list[tuple[str, str | None, str, str | None]]]:
    changes = primary_changes(metas, relations)
    decisions_by_family: dict[str, list[dict]] = {}
    guides_by_doc: dict[str, dict[str, list[dict]]] = {}
    for rel in sorted(relations, key=lambda r: r["relation_id"]):
        if rel["type"] in _DECISION_REL:
            decisions_by_family.setdefault(family_root(target_of(rel)[0], metas), []).append(rel)
        if rel["type"] == "guides":
            for doc_id, meta in metas.items():
                if meta.get("doc_type") == "phu_luc":
                    continue
                family = {doc_id, meta.get("consolidates")} - {None} if meta.get("is_consolidated") else {doc_id}
                if rel["source_doc_id"].partition("__pl")[0] in family:
                    guides_by_doc.setdefault(doc_id, {}).setdefault(
                        family_root(rel["target_doc_id"], metas), []).append(rel)

    pending: list[PendingHit] = []
    minor_hits: list[tuple[str, str | None, str, str | None]] = []
    seen_pending: set[tuple] = set()
    seen_minor: set[tuple] = set()
    queue: list[Change] = list(changes)
    visited_changes: set[tuple] = set()

    while queue:
        ch = queue.pop(0)
        ckey = (ch.target_root, ch.locator, ch.change_id, ch.from_date, ch.is_minor, ch.is_whole_end)
        if ckey in visited_changes:
            continue
        visited_changes.add(ckey)
        for doc_id, by_root in guides_by_doc.items():
            g_list = by_root.get(ch.target_root, ())
            has_per_art = any(r.get("target_locator") is not None or _guide_src(r) is not None for r in g_list)
            if not any(_matches_guides(guide, ch, has_per_art) for guide in g_list):
                continue
            doc_root = family_root(doc_id, metas)
            decs = decisions_by_family.get(doc_root, ())
            units = units_by_doc[doc_id]
            for guide in g_list:
                if not _matches_guides(guide, ch, has_per_art):
                    continue
                g_src = _guide_src(guide)
                covered = [u for u in units if g_src is None or u.locator is None or overlaps(g_src, u.locator)]
                if g_src is None and has_per_art:
                    per_art_locs = [loc for r in g_list if (loc := _guide_src(r)) is not None]
                    covered = [u for u in covered
                               if u.locator is None or not any(overlaps(p, u.locator) for p in per_art_locs)]
                eligible = [u for u in covered
                            if u.rewrite_from < ch.from_date and (u.valid_to is None or u.valid_to >= ch.from_date)]
                if ch.is_minor:
                    for u in eligible:
                        mkey = (doc_id, u.chunk_id or u.locator, guide["relation_id"], ch.change_id)
                        if mkey not in seen_minor:
                            seen_minor.add(mkey)
                            minor_hits.append(mkey)
                    continue
                whole_intact = (g_src is None and ch.is_whole_end and bool(units) and all(
                    u.rewrite_from < ch.from_date and (u.valid_to is None or u.valid_to >= ch.from_date)
                    and not _is_resolved(guide, u, ch, decs) for u in units))
                for u in eligible:
                    if _is_resolved(guide, u, ch, decs):
                        continue
                    pkey = (doc_id, u.chunk_id, u.locator, guide["relation_id"], ch.change_id, ch.from_date)
                    if pkey in seen_pending:
                        continue
                    seen_pending.add(pkey)
                    pending.append(PendingHit(doc_id, u.chunk_id, u.locator, guide["relation_id"], _line_key(guide),
                                              g_src, ch.change_id, ch.from_date, ch.root_change_id, ch.root_doc_id))
                    prop_loc = None if whole_intact else (u.locator.split("~", 1)[0] if u.locator else g_src)
                    prop_whole = whole_intact or (u.locator is None and g_src is None)
                    queue.append(Change(doc_root, prop_loc, ch.change_id, ch.from_date, False,
                                        prop_whole, ch.root_change_id, ch.root_doc_id))
    return pending, minor_hits


def apply_guidance_pending(entries: list, known: Mapping[str, Mapping], relations: list[dict]
                           ) -> tuple[list[PendingHit], list[tuple[str, str | None, str, str | None]]]:
    """Attach `guidance_pending` (`D >= 2025-07-01`, earliest D) to built chunks; return hits for IngestReport."""
    metas = dict(known)
    units_by_doc: dict[str, list[Unit]] = {}
    built_by_doc: dict[str, list] = {}
    built_apps: set[str] = set()
    for entry in entries:
        doc_id = entry.meta["doc_id"]
        metas[doc_id] = entry.meta
        if entry.meta.get("doc_type") == "phu_luc":
            built_apps.add(doc_id)
            parent_id = entry.meta["parent_doc_id"]
            built_by_doc.setdefault(parent_id, []).extend(entry.chunks)
            units_by_doc.setdefault(parent_id, []).extend(chunk_units(parent_id, entry))
            continue
        built_by_doc.setdefault(doc_id, []).extend(entry.chunks)
        units_by_doc[doc_id] = chunk_units(doc_id, entry) + units_by_doc.get(doc_id, [])
    for doc_id, meta in metas.items():
        if meta.get("doc_type") == "phu_luc":
            parent_id = meta["parent_doc_id"]
            if doc_id not in built_apps and parent_id in built_by_doc:
                pl_loc = f"pl{doc_id.partition('__pl')[2]}"
                units_by_doc[parent_id].extend(
                    fallback_units(metas[parent_id], relations, [{"level": "phu-luc", "locator": pl_loc}]))
            continue
        if doc_id not in units_by_doc:
            units_by_doc[doc_id] = fallback_units(meta, relations, None)
    pending, minor_hits = _evaluate(metas, relations, units_by_doc)
    by_chunk: dict[str, list[PendingHit]] = {}
    for hit in pending:
        if hit.chunk_id and hit.from_date >= GUIDANCE_CHUNK_THRESHOLD:
            by_chunk.setdefault(hit.chunk_id, []).append(hit)
    for chunks in built_by_doc.values():
        for chunk in chunks:
            if hits := by_chunk.get(chunk["chunk_id"]):
                chosen = min(hits, key=lambda h: (h.from_date, h.guides_id, h.change_id or ""))
                chunk["guidance_pending"] = {"from": chosen.from_date, "guides": chosen.guides_id,
                                             "change": chosen.change_id}
    return pending, minor_hits


def b4_guidance_affected(inputs, checked: list[dict], stored: list[dict], manifest: Iterable[Mapping],
                         merged_meta: Mapping, store: Path | None) -> list[dict]:
    """Emit `guidance_affected` (`warn`) in B4 for pending items in or caused by the work item."""
    own_id = inputs.intake["doc_id"]
    own_family = {own_id, merged_meta.get("consolidates")} - {None}
    # Keep stored `unaffected_by` on re-approved `guides` lines so B4 does not warn again before B5 preserves it.
    unaff_by_id = {r["relation_id"]: r["unaffected_by"] for r in inputs.approved_relations
                   if r.get("type") == "guides" and r.get("unaffected_by")}
    merged_checked = [{**r, "unaffected_by": unaff_by_id[r["relation_id"]]}
                      if r.get("type") == "guides" and "unaffected_by" not in r and r["relation_id"] in unaff_by_id
                      else r for r in checked]
    relations = [*stored, *merged_checked]
    if not any(r.get("type") == "guides" for r in relations):
        return []
    metas = {row["doc_id"]: row for row in manifest if row.get("doc_id") and row.get("doc_id") != own_id}
    metas[own_id] = {"doc_id": own_id, **merged_meta}

    def load(doc_id: str) -> list[Unit]:
        meta = metas[doc_id]
        nodes = inputs.structure["nodes"] if doc_id == own_id else (_articles_of(store, meta) if store else None)
        return fallback_units(meta, relations, nodes)

    pending, _ = _evaluate(metas, relations, _LazyUnits(load))
    checked_ids = {r["relation_id"] for r in checked}
    by_key: dict[tuple[str, str | None, str], list[PendingHit]] = {}
    for hit in pending:
        caused = (hit.root_change_id in checked_ids) or (hit.root_change_id is None and hit.root_doc_id in own_family)
        if caused or hit.doc_id == own_id:
            by_key.setdefault((hit.guides_key, hit.change_id, hit.from_date), []).append(hit)
    out = []
    for (gkey, change_id, day), hits in sorted(by_key.items(), key=lambda p: (p[0][2], p[0][0], p[0][1] or "")):
        locs = sorted({h.locator for h in hits if h.locator})
        where = f"tại {', '.join(locs)}" if locs else "cả văn bản"
        change_txt = change_id or "tự hết hiệu lực"
        detail = (f"Hướng dẫn {hits[0].doc_id} ({where}) chờ xác nhận từ {day} do thay đổi {change_txt}: "
                  f"thêm ends_guidance hoặc continues, hay override thêm unaffected_by "
                  f"(resolves change={change_id or 'null'}, from={day})")
        out.append(item("guidance_affected", gkey, detail, severity=WARN, kind="relation"))
    return out
