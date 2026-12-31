"""Guiding documents whose guided law changed: chunk `guidance_pending`, IngestReport, and B4 (FR-041, R12, R26)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from intake.b4_guidance_refs import _articles_of, article_of
from intake.b4_items import WARN, item
from intake.locators import clause_of, overlaps

from .v2_guidance_dates import (Change, Unit, apply_guidance_dates, fallback_units, family_root,
                                guidance_date_relations_on, guidance_date_warnings, primary_changes)

GUIDANCE_CHUNK_THRESHOLD = "2025-07-01"
_DECISION_REL = ("ends_guidance", "continues")

__all__ = [
    "GUIDANCE_CHUNK_THRESHOLD", "apply_guidance_dates", "apply_guidance_pending", "b4_guidance_affected",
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


@dataclass(frozen=True)
class PendingHit:
    doc_id: str
    chunk_id: str | None
    locator: str | None
    guides_id: str
    guides_key: str
    guides_src_loc: str | None
    change_id: str | None
    from_date: str
    root_change_id: str | None
    root_doc_id: str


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


def _is_resolved(guide: Mapping, unit: Unit, ch: Change, decisions: list[Mapping]) -> bool:
    for entry in guide.get("unaffected_by") or ():
        res = entry["resolves"]
        if res["change"] == ch.change_id and res["from"] == ch.from_date:
            return True
    for dec in decisions:
        res = dec.get("resolves") or {}
        if res.get("change") != ch.change_id or res.get("from") != ch.from_date:
            continue
        d_loc = dec.get("target_locator")
        if d_loc is None or unit.locator is None:
            return True
        loc = clause_of(d_loc) if d_loc.startswith("d") else d_loc
        if overlaps(loc, unit.locator):
            return True
    return False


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
            decisions_by_family.setdefault(family_root(rel["target_doc_id"], metas), []).append(rel)
        if rel["type"] == "guides":
            for doc_id, meta in metas.items():
                if meta.get("doc_type") == "phu_luc":
                    continue
                family = {doc_id, meta.get("consolidates")} - {None} if meta.get("is_consolidated") else {doc_id}
                if rel["source_doc_id"] in family:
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
            has_per_art = any(r.get("target_locator") is not None or r.get("source_locator") is not None
                              for r in g_list)
            if not any(_matches_guides(guide, ch, has_per_art) for guide in g_list):
                continue
            doc_root = family_root(doc_id, metas)
            decs = decisions_by_family.get(doc_root, ())
            units = units_by_doc[doc_id]
            for guide in g_list:
                if not _matches_guides(guide, ch, has_per_art):
                    continue
                g_src = guide.get("source_locator")
                covered = [u for u in units if g_src is None or u.locator is None or overlaps(g_src, u.locator)]
                if g_src is None and has_per_art:
                    per_art_locs = [r["source_locator"] for r in g_list if r.get("source_locator") is not None]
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
                    for u in units))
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
                    queue.append(Change(doc_root, prop_loc, ch.change_id, ch.from_date, False,
                                        whole_intact, ch.root_change_id, ch.root_doc_id))
    return pending, minor_hits


def apply_guidance_pending(entries: list, known: Mapping[str, Mapping], relations: list[dict]
                           ) -> tuple[list[PendingHit], list[tuple[str, str | None, str, str | None]]]:
    """Attach `guidance_pending` (`D >= 2025-07-01`, earliest D) to built chunks; return hits for IngestReport."""
    metas = dict(known)
    units_by_doc: dict[str, list[Unit]] = {}
    built_by_doc: dict[str, list] = {}
    for entry in entries:
        doc_id = entry.meta["doc_id"]
        if entry.meta.get("doc_type") == "phu_luc":
            continue
        built_by_doc[doc_id] = entry.chunks
        metas[doc_id] = entry.meta
        rws = entry.rewrite_from or [c["valid_from"] for c in entry.chunks]
        units_by_doc[doc_id] = [Unit(doc_id, c["chunk_id"], c["chunk_id"].split("#", 1)[1], rw, c["valid_to"])
                                for c, rw in zip(entry.chunks, rws)]
    for doc_id, meta in metas.items():
        if doc_id not in units_by_doc and meta.get("doc_type") != "phu_luc":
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


def summarize_guidance(pending: list[PendingHit], minor_hits: list[tuple[str, str | None, str, str | None]],
                       kept_chunks: list[dict]) -> tuple[list[dict], int]:
    """Filter to surviving chunks after dedupe, collapse full articles, and sort by `from`."""
    kept_ids = {c["chunk_id"] for c in kept_chunks}
    kept_by_doc: dict[str, dict[str, set[str]]] = {}
    for chunk in kept_chunks:
        base = chunk["chunk_id"].split("#", 1)[1].split("~", 1)[0]
        if base.startswith("d"):
            kept_by_doc.setdefault(chunk["doc_id"], {}).setdefault(article_of(base), set()).add(base)

    grouped: dict[tuple, list[PendingHit]] = {}
    for hit in pending:
        if hit.chunk_id in kept_ids:
            grouped.setdefault(
                (hit.doc_id, hit.guides_id, hit.change_id, hit.from_date, hit.guides_src_loc), []).append(hit)

    out: list[dict] = []
    seen_out: set[tuple] = set()
    for (doc_id, guides_id, change_id, from_date, src_loc), hits in grouped.items():
        locs = {h.locator.split("~", 1)[0] for h in hits if h.locator}
        art_map = kept_by_doc.get(doc_id, {})
        collapsed = {art for art, all_locs in art_map.items()
                     if (src_loc is None or src_loc == art) and all_locs <= locs}
        for art in collapsed:
            locs -= art_map[art]
        for loc in sorted(collapsed | locs):
            key = (doc_id, loc, guides_id, change_id, from_date)
            if key not in seen_out:
                seen_out.add(key)
                out.append({"doc_id": doc_id, "locator": loc, "guides": guides_id, "change": change_id,
                            "from": from_date})
    out.sort(key=lambda r: (r["from"], r["doc_id"], r["locator"] or "", r["guides"], r["change"] or ""))
    minor_units = {(d, (c or "").split("#", 1)[1].split("~", 1)[0], g, ch)
                   for d, c, g, ch in minor_hits if c in kept_ids}
    return out, len(minor_units)


def with_days_remaining(items: list[dict], as_of: date) -> list[dict]:
    """Attach `days_remaining` from `as_of` without reading the clock (FR-041 item 4)."""
    return [{**entry, "days_remaining": (date.fromisoformat(entry["from"]) - as_of).days} for entry in items]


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
