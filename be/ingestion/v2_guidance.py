"""Guiding documents whose guided law changed: chunk `guidance_pending`, IngestReport, and B4 (FR-041, R12, R26)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path

from intake.b4_guidance_refs import _articles_of, _stored_nodes
from intake.locators import contains, overlaps

from .v2_guidance_b4 import appendix_units, waiting_items
from .v2_guidance_dates import (Change, Unit, apply_guidance_dates, fallback_units, family_root,
                                guidance_date_relations_on, guidance_date_warnings, primary_changes)
from .v2_guidance_match import (guide_src, is_resolved, joint_end, line_key, matches_guides, newer, only_elsewhere,
                                pointed_at, released_places, says_whole)
from .v2_guidance_summary import PendingHit, chunk_units, summarize_guidance, with_days_remaining
from .v2_redate import redate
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
    queue: list[Change] = [replace(ch, from_end=ch.is_whole_end) for ch in changes]
    visited_changes: set[tuple] = set()
    waits: dict[str, dict[Unit, set[Change]]] = {}  # only for texts that ended whole
    whole_from: dict[str, str] = {}

    while queue or (joint := joint_end(waits, units_by_doc, whole_from, metas, changes)):
        if not queue:
            whole_from[joint[0]] = joint[1][0].from_date
            queue += joint[1]
        ch = queue.pop(0)
        # Two texts that expire by themselves on one day share `change` null: each keeps its own chain, so that
        # B4 of either names every level below it.
        expired = ch.root_doc_id if ch.change_id is None else None
        ckey = (ch.target_root, ch.locator, ch.change_id, ch.from_date, ch.is_minor, ch.is_whole_end,
                ch.from_end, ch.joint, expired)
        if ckey in visited_changes:
            continue
        visited_changes.add(ckey)
        for doc_id, by_root in guides_by_doc.items():
            g_list = by_root.get(ch.target_root, ())
            has_per_art = any(target_of(r)[1] is not None or guide_src(r) is not None for r in g_list)
            if ch.joint and not has_per_art:  # the line for the whole text was reached by every part already
                continue
            if not (matching := [g for g in g_list if matches_guides(g, ch, has_per_art)]):
                continue
            doc_root = family_root(doc_id, metas)
            decs = decisions_by_family.get(doc_root, ())
            units = units_by_doc[doc_id]
            live = [u for u in units if u.valid_to is None or u.valid_to >= ch.from_date]
            # A whole end with a newer place in this text: what is below it is looked at Điều by Điều.
            by_place = ch.is_whole_end and any(newer(u, ch.from_date) for u in live)
            onward: list[Change] = []
            waiting: set[Unit] = set()
            others = [g for root, lines in by_root.items() if root != ch.target_root for g in lines]
            # Places cleared of a text that was not read: its one unit still waits, they are not passed on.
            released = released_places(ch, decs, g_list) if any(u.locator is None for u in units) else set()
            for guide, g_src, unaffected, covered, unlined in _reach(matching, g_list, others, units, ch):
                if ch.joint and g_src is not None:  # so was every place with a line of its own
                    continue
                eligible = [u for u in covered
                            if u.rewrite_from < ch.from_date and (u.valid_to is None or u.valid_to >= ch.from_date)]
                if ch.is_minor:
                    for u in eligible:
                        mkey = (doc_id, u.chunk_id or u.locator, guide["relation_id"], ch.change_id)
                        if mkey not in seen_minor:
                            seen_minor.add(mkey)
                            minor_hits.append(mkey)
                    continue
                for u in eligible:
                    if is_resolved(unaffected, g_src, u, ch, decs):
                        continue
                    waiting.add(u)
                    cleared = released if u.locator is None else set()
                    if ch.from_end and not cleared:
                        waits.setdefault(doc_id, {}).setdefault(u, set()).add(ch)
                    pkey = (doc_id, u.chunk_id, u.locator, guide["relation_id"], ch.change_id, ch.from_date, expired)
                    if pkey in seen_pending:
                        continue
                    seen_pending.add(pkey)
                    pending.append(PendingHit(doc_id, u.chunk_id, u.locator, guide["relation_id"], line_key(guide),
                                              g_src, ch.change_id, ch.from_date, ch.root_change_id, ch.root_doc_id,
                                              ch.unplaced, unlined))
                    prop_loc = u.locator.split("~", 1)[0] if u.locator else None if cleared else g_src
                    prop_whole = u.locator is None and g_src is None and not by_place and not cleared
                    onward.append(Change(doc_root, prop_loc, ch.change_id, ch.from_date, False,
                                         prop_whole, ch.root_change_id, ch.root_doc_id, ch.unplaced, ch.from_end))
                    if (by_place or cleared) and u.locator is None:
                        onward += [replace(onward[-1], locator=loc)
                                   for loc in pointed_at(relations, doc_root, metas, u, ch.from_date)
                                   if not any(contains(place, loc) for place in cleared)]
            # A text that waits as a whole passes that on: the texts guiding it wait whole too (FR-041 item 2).
            if ch.is_whole_end and not by_place and not released and waiting and all(u in waiting for u in live) \
                    and says_whole(doc_id, metas, units_by_doc):
                onward = [Change(doc_root, None, ch.change_id, ch.from_date, False, True,
                                 ch.root_change_id, ch.root_doc_id, from_end=True)]
                whole_from[doc_id] = min(whole_from.get(doc_id, ch.from_date), ch.from_date)
            queue += onward
    return pending, minor_hits


def _reach(matching: list[dict], g_list: list[dict], others: list[dict], units: list[Unit], ch: Change
           ) -> list[tuple[dict, str | None, tuple, list[Unit], bool]]:
    """(line, its place in the guiding text, its `unaffected_by`, the units it reaches, whether no line names
    them) for one guiding text.
    `g_list`, `others`: the lines of that text to the changed text, and to every other text."""
    named = [loc for r in g_list if (loc := guide_src(r)) is not None]
    left_out = only_elsewhere(units, named, [loc for r in others if (loc := guide_src(r)) is not None])
    out = []
    for guide in matching:
        g_src = guide_src(guide)
        covered = [u for u in units if g_src is None or u.locator is None or overlaps(g_src, u.locator)]
        if g_src is None:  # the line for the whole document leaves places with lines of their own, here or elsewhere
            covered = [u for u in covered if u not in left_out
                       and (u.locator is None or not any(overlaps(p, u.locator) for p in named))]
        out.append((guide, g_src, guide.get("unaffected_by") or (), covered, False))
    if ch.is_whole_end:  # the guided text ends or waits as a whole: so does every Điều here, whatever the lines say
        reached = {u for *_, covered, _ in out for u in covered}
        if rest := [u for u in units if u not in reached and u not in left_out]:
            # Listed under the first line; `unaffected_by` of a line says nothing about a part it does not name.
            out.append((matching[0], None, (), rest, True))
    return out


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
        if hit.chunk_id and hit.from_date >= GUIDANCE_CHUNK_THRESHOLD and not hit.unplaced:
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
    metas, relations = redate(metas, relations)

    def load(doc_id: str) -> list[Unit]:
        meta = metas[doc_id]
        if doc_id == own_id:
            nodes = inputs.structure["nodes"]
        elif nodes := (_articles_of(store, meta) if store else None):
            nodes = [*nodes, *(n for n in _stored_nodes(store, meta) if n["level"] == "phu-luc")]
        under_review = getattr(inputs, "appendices", ()) if doc_id == own_id else ()
        return fallback_units(meta, relations, nodes) + appendix_units(
            doc_id, metas, relations, under_review, {n["locator"] for n in nodes or ()})

    pending, _ = _evaluate(metas, relations, _LazyUnits(load))
    checked_ids = {r["relation_id"] for r in checked}
    by_key: dict[tuple[str, str | None, str], list[PendingHit]] = {}
    for hit in pending:
        caused = (hit.root_change_id in checked_ids) or (hit.root_change_id is None and hit.root_doc_id in own_family)
        if caused or hit.doc_id == own_id:
            by_key.setdefault((hit.guides_key, hit.change_id, hit.from_date), []).append(hit)
    return waiting_items(by_key, metas, own_id, checked_ids)
