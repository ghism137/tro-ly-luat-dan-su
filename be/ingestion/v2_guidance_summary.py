"""Chunk-part extraction and IngestReport summary for `v2_guidance` (spec 002 FR-041, data-model §9)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from intake.b4_guidance_refs import article_of

from .v2_guidance_dates import Unit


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
    unplaced: bool = False
    unlined: bool = False  # no line names this part: it is listed under a line of its text


def _collect_parts(node: dict, start: int, end: int) -> list[str]:
    if node.get("level") == "mo-dau" or node["char_end"] <= start or node["char_start"] >= end:
        return []
    kids = node.get("children") or ()
    if not kids:
        return [node["locator"]]
    hits = [loc for kid in kids for loc in _collect_parts(kid, start, end)]
    return hits or [node["locator"]]


def chunk_units(doc_id: str, entry) -> list[Unit]:
    """Build `Unit`s for `entry.chunks` with the exact leaf parts inside each chunk span."""
    rws = entry.rewrite_from or [c["valid_from"] for c in entry.chunks]
    out: list[Unit] = []
    for chunk, rw in zip(entry.chunks, rws):
        loc = chunk["chunk_id"].split("#", 1)[1]
        parts = tuple(p for n in entry.nodes for p in _collect_parts(n, chunk["char_start"], chunk["char_end"]))
        if not parts:
            parts = (loc.split("~", 1)[0],)
        out.append(Unit(doc_id, chunk["chunk_id"], loc, rw, chunk["valid_to"], parts))
    return out


def summarize_guidance(pending: list[PendingHit], minor_hits: list[tuple[str, str | None, str, str | None]],
                       kept_chunks: list[dict]) -> tuple[list[dict], int]:
    """Keep chunks left after dedupe and documents without chunks, collapse full articles, sort by `from`."""
    kept_ids = {c["chunk_id"] for c in kept_chunks}
    kept_by_doc: dict[str, dict[str, set[str]]] = {}
    for chunk in kept_chunks:
        base = chunk["chunk_id"].split("#", 1)[1].split("~", 1)[0]
        if base.startswith("d"):
            kept_by_doc.setdefault(chunk["doc_id"], {}).setdefault(article_of(base), set()).add(base)

    grouped: dict[tuple, list[PendingHit]] = {}
    for hit in pending:
        if hit.chunk_id is None or hit.chunk_id in kept_ids:
            grouped.setdefault(
                (hit.doc_id, hit.guides_id, hit.change_id, hit.from_date, hit.guides_src_loc), []).append(hit)

    out: list[dict] = []
    seen_out: set[tuple] = set()
    for (doc_id, guides_id, change_id, from_date, src_loc), hits in grouped.items():
        locs = {h.locator.split("~", 1)[0] for h in hits if h.chunk_id in kept_ids and h.locator}
        art_map = kept_by_doc.get(doc_id, {})
        collapsed = {art for art, all_locs in art_map.items()
                     if (src_loc is None or src_loc == art) and all_locs <= locs}
        for art in collapsed:
            locs -= art_map[art]
        final_locs: list[str | None] = sorted(collapsed | locs)
        for h in hits:
            if h.chunk_id is None:
                final_locs.append(h.locator.split("~", 1)[0] if h.locator else src_loc)
        for loc in final_locs:
            key = (doc_id, loc, guides_id, change_id, from_date)
            if key not in seen_out:
                seen_out.add(key)
                out.append({"doc_id": doc_id, "locator": loc, "guides": guides_id, "change": change_id,
                            "from": from_date, **({"position_unknown": True} if hits[0].unplaced else {})})
    out.sort(key=lambda r: (r["from"], r["doc_id"], r["locator"] or "", r["guides"], r["change"] or ""))
    minor_units = {(d, (c or "").split("#", 1)[1].split("~", 1)[0], g, ch)
                   for d, c, g, ch in minor_hits if c in kept_ids}
    return out, len(minor_units)


def with_days_remaining(items: list[dict], as_of: date) -> list[dict]:
    """Attach `days_remaining` from `as_of` without reading the clock (FR-041 item 4)."""
    return [{**entry, "days_remaining": (date.fromisoformat(entry["from"]) - as_of).days} for entry in items]
