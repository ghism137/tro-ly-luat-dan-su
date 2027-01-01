"""Date helpers and primary-change extraction for guiding documents (spec 002 FR-041, R12)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from intake.locators import clause_of, contains, depth, is_range, overlaps, position_unknown
from intake.status_basis import quotes
from intake.status_reschedule import apply_reschedules, collect_part_ends

from .v2_positions import Positions
from .v2_redate import redate
from .v2_validity_dates import exc_start, family_root, reschedules_on, target_of

_TRIGGER_REL = ("amends", "repeals", "replaces", "ends_guidance")
_WHOLE_END = ("repeals", "replaces", "ends_guidance")
_CLOSING = ("amends", *_WHOLE_END)  # of one place; `supplements` adds to it (`closes`)


@dataclass(frozen=True)
class Change:
    target_root: str
    locator: str | None
    change_id: str | None
    from_date: str
    is_minor: bool
    is_whole_end: bool
    root_change_id: str | None
    root_doc_id: str
    unplaced: bool = False  # it comes from an `amends` whose place is unknown: listed, but marks no chunk
    from_end: bool = False  # the chain starts at a text that ends whole
    joint: bool = False  # several ended texts together make `target_root` wait whole: reaches what no line names


@dataclass(frozen=True)
class Unit:
    doc_id: str
    chunk_id: str | None
    locator: str | None
    rewrite_from: str
    valid_to: str | None
    parts: tuple[str, ...] = ()


def closes(relation: Mapping, position: str | None, new_text_in_kho: bool = False) -> bool:
    """Does the old text of the unit stop applying when the relation takes effect (R12)?"""
    if new_text_in_kho:
        return True
    return (relation["type"] != "supplements" and not relation.get("partial")
            and (position is None or clause_of(position) == position))


def day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def day_after(day: str) -> str:
    return (date.fromisoformat(day) + timedelta(days=1)).isoformat()


def guidance_date_relations_on(meta: Mapping, relations: Iterable[Mapping]) -> list[dict]:
    """`ends_guidance` and dated `continues` acting on `meta` or the text it consolidates."""
    family = {meta["doc_id"], meta.get("consolidates")} - {None}
    return [r for r in relations if target_of(r)[0] in family and (
        r["type"] == "ends_guidance" or (r["type"] == "continues" and r.get("effective_to") is not None))]


def apply_guidance_dates(home: Mapping, relations: Iterable[Mapping], places: Positions,
                         touched: Callable[[list[dict]], list[int]], chunks: list[dict],
                         closed: list[list[str]], refs: list[set[str]], seen: set[str],
                         points: dict[tuple[str, str], bool]) -> None:
    """Apply `ends_guidance` (`D - 1`) and `continues` (`effective_to`) onto chunk dates in `v2_validity`."""
    for rel in guidance_date_relations_on(home, relations):
        _, pos = target_of(rel)
        hit = list(range(len(chunks))) if pos is None else touched(places.named(places.unit(pos)))
        if hit and pos and pos.startswith("d") and clause_of(pos) != pos:
            points[(rel["relation_id"], pos)] = points.get((rel["relation_id"], pos), False) or bool(places.named(pos))
        end_day = day_before(rel["effective_from"]) if rel["type"] == "ends_guidance" else rel["effective_to"]
        if closes(rel, pos):
            for i in hit:
                closed[i].append(end_day)
        for i in hit:
            refs[i].add(rel["relation_id"])
            seen.add(rel["relation_id"])


def guidance_date_warnings(relations: Iterable[Mapping], built: list, known: dict[str, dict],
                           seen: set[str]) -> list[dict]:
    """Warn when `ends_guidance` or dated `continues` targets a position absent from all built chunks."""
    warnings = []
    for rel in sorted(relations, key=lambda r: r["relation_id"]):
        if rel["type"] != "ends_guidance" and not (rel["type"] == "continues" and rel.get("effective_to") is not None):
            continue
        reached = [e for e in built if guidance_date_relations_on(known.get(e.meta["parent_doc_id"]) or e.meta, [rel])]
        if reached and rel["relation_id"] not in seen:
            warnings.append({"code": "relation_target_not_found", "detail": rel["relation_id"],
                             "doc_id": target_of(rel)[0]})
    return warnings


def _own_end(meta: Mapping, family: set[str], relations: list[dict]) -> str | None:
    """`valid_to` of `meta` unless it was copied from a relation that is here: that relation gives its own change.
    A day from the text, a saved page or a person stands, and the text expires on it."""
    proof = (meta.get("provenance") or {}).get("valid_to")
    if proof and any(quotes(proof, r) for r in relations if r["type"] in (*_WHOLE_END, "continues", "reschedules")
                     and target_of(r)[0] in family):
        return None
    return meta.get("valid_to")


def _own_and_rescheduled_ends(meta: Mapping, relations: list[dict]
                              ) -> tuple[str | None, str | None, dict[str, str], bool]:
    """`(eff_valid_from, eff_valid_to, part_ends_by_loc, clash)` using T084b's `status_reschedule` helpers."""
    family = {meta["doc_id"], meta.get("consolidates")} - {None}
    part_ends_raw = collect_part_ends(meta.get("effective_exceptions") or (), lambda *_, **__: None)
    rescheds = sorted(reschedules_on(meta, relations), key=lambda r: (r["effective_from"], r["relation_id"]))
    eff_vf, _, eff_vt, _, clash = apply_reschedules(
        rescheds, meta.get("valid_from"), None, _own_end(meta, family, relations), None, part_ends_raw,
        day_fn=date.fromisoformat, relation_basis=lambda *_, **__: None)
    part_ends = {loc: day for loc, (day, _) in part_ends_raw.items()}
    for rel in relations:
        if rel["type"] == "continues" and rel.get("effective_to") is not None and target_of(rel)[0] in family:
            _, pos = target_of(rel)
            if not closes(rel, pos):
                continue
            if pos is None:
                if eff_vt is None or rel["effective_to"] < eff_vt:
                    eff_vt = rel["effective_to"]
            elif pos not in part_ends or rel["effective_to"] < part_ends[pos]:
                part_ends[pos] = rel["effective_to"]
    return eff_vf, (None if clash else eff_vt), part_ends, bool(clash)


def primary_changes(metas: Mapping[str, Mapping], relations: list[dict]) -> list[Change]:
    """All primary law changes: approved change relations and self-expiry of guided texts."""
    metas, relations = redate(metas, relations)
    out: list[Change] = []
    for doc_id, meta in sorted(metas.items()):
        if meta.get("doc_type") == "phu_luc":
            continue
        family = {doc_id, meta.get("consolidates")} - {None}
        root = family_root(doc_id, metas)
        _, eff_vt, part_ends, clash = _own_and_rescheduled_ends(meta, relations)
        whole_rels = {day_before(r["effective_from"]) for r in relations
                      if r["type"] in _WHOLE_END and target_of(r)[0] in family
                      and target_of(r)[1] is None and closes(r, None)}
        if not clash and eff_vt is not None and eff_vt not in whole_rels:
            out.append(Change(root, None, None, day_after(eff_vt), False, True, None, doc_id))
        for loc, day in sorted(part_ends.items()):
            if eff_vt is None or day < eff_vt:
                out.append(Change(root, loc, None, day_after(day), False, False, None, doc_id))
    for rel in sorted(relations, key=lambda r: r["relation_id"]):
        rtype = rel["type"]
        if rtype not in (*_TRIGGER_REL, "supplements"):
            continue
        tgt_doc, tgt_loc = target_of(rel)
        root = family_root(tgt_doc, metas)
        minor = rtype == "supplements" or bool(rel.get("partial"))
        whole_end = (not minor) and rtype in _WHOLE_END and tgt_loc is None
        out.append(Change(root, tgt_loc, rel["relation_id"], rel["effective_from"],
                          minor, whole_end, rel["relation_id"], rel["source_doc_id"],
                          rtype == "amends" and position_unknown(rel)))
    return out


def _node_parts(node: dict) -> tuple[str, ...]:
    kids = node.get("children") or ()
    if not kids:
        return (node["locator"],)
    return tuple(loc for kid in kids for loc in _node_parts(kid))


def _position_starts(meta: Mapping, relations: list[dict]) -> list[tuple[str, str]]:
    """(position, first day) in the order `apply_position_dates` applies them: a narrower position comes later and
    wins, and at one position `reschedules` wins over `effective_exceptions`."""
    ops = [(depth(loc), not is_range(loc), 0, day, loc)
           for entry in meta.get("effective_exceptions") or () if (day := exc_start(entry, meta.get("valid_from")))
           for loc in entry.get("locators") or ()]
    moved: dict[str, str] = {}
    for rel in sorted(reschedules_on(meta, relations), key=lambda r: (r["effective_from"], r.get("relation_id", ""))):
        if target_of(rel)[1] is not None and rel.get("new_valid_from") is not None:
            moved[target_of(rel)[1]] = rel["new_valid_from"]
    ops += [(depth(loc), not is_range(loc), 1, day, loc) for loc, day in moved.items()]
    return [(loc, day) for *_, day, loc in sorted(ops)]


def _start_of(part: str, general: str, starts: list[tuple[str, str]]) -> str:
    for loc, day in starts:
        if contains(loc, part):
            general = day
    return general


def fallback_units(meta: Mapping, relations: list[dict], nodes: list[dict] | None) -> list[Unit]:
    """Effective `(rewrite_from, valid_to)` per leaf unit when chunks have not been built yet (B4)."""
    doc_id = meta["doc_id"]
    family = {doc_id, meta.get("consolidates")} - {None}
    eff_vf, eff_vt, part_ends, _ = _own_and_rescheduled_ends(meta, relations)
    for rel in relations:
        if rel["type"] in _WHOLE_END and target_of(rel)[0] in family:
            _, r_pos = target_of(rel)
            if r_pos is None and closes(rel, r_pos):
                end_day = day_before(rel["effective_from"])
                if eff_vt is None or end_day < eff_vt:
                    eff_vt = end_day
    base_vf = eff_vf or meta.get("valid_from") or "0001-01-01"
    if not nodes:
        return [Unit(doc_id, None, None, base_vf, eff_vt)]
    merged_from = [r for r in relations if r["type"] in ("amends", "replaces") and not r.get("partial")
                   and target_of(r)[0] in family and meta.get("is_consolidated")
                   and r["source_doc_id"] in (meta.get("consolidated_through") or ())]
    starts = _position_starts(meta, relations)
    leaves: list[tuple[str, tuple[str, ...]]] = []
    for art in (n for n in nodes if n.get("level") == "dieu"):
        clauses = [c for c in art.get("children") or () if c.get("level") == "khoan"]
        if clauses:
            leaves += [(c["locator"], _node_parts(c)) for c in clauses]
        else:
            leaves.append((art["locator"], _node_parts(art)))
    for app in (n for n in nodes if n.get("level") == "phu-luc"):
        leaves.append((app["locator"], (app["locator"],)))
    units: list[Unit] = []
    for loc, parts in leaves:
        # The earliest of its parts: one part in force before a change is enough to wait for it.
        vf, vt = min(_start_of(part, base_vf, starts) for part in parts), eff_vt
        for r in merged_from:
            r_loc = target_of(r)[1]
            if (r_loc is None or overlaps(r_loc, loc)) and r["effective_from"] > vf:
                vf = r["effective_from"]
        # The unit lasts as long as one of its parts does.
        ends = [min((day for p_loc, day in part_ends.items() if contains(p_loc, part)), default=None)
                for part in parts]
        if all(ends) and (vt is None or max(ends) < vt):
            vt = max(ends)
        for r in relations:
            if r["type"] in _CLOSING and target_of(r)[0] in family:
                r_loc = target_of(r)[1]
                if r_loc is not None and closes(r, r_loc) and contains(r_loc, loc) and not (
                        meta.get("is_consolidated") and r["source_doc_id"] in (meta.get("consolidated_through") or ())):
                    end = day_before(r["effective_from"])
                    if vt is None or end < vt:
                        vt = end
        units.append(Unit(doc_id, None, loc, vf, vt, parts))
    return units
