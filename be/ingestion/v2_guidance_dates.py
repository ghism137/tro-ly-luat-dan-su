"""Date helpers and primary-change extraction for guiding documents (spec 002 FR-041, R12)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from intake.locators import clause_of, overlaps, position_unknown
from intake.status_reschedule import apply_reschedules, collect_part_ends, own_dates

from .v2_positions import Positions
from .v2_redate import redate
from .v2_validity_dates import reschedules_on, target_of

_TRIGGER_REL = ("amends", "repeals", "replaces", "ends_guidance")
_WHOLE_END = ("repeals", "replaces", "ends_guidance")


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


def family_root(doc_id: str, metas: Mapping[str, Mapping]) -> str:
    base = doc_id.partition("__pl")[0]
    meta = metas.get(base)
    return meta["consolidates"] if meta and meta.get("is_consolidated") and meta.get("consolidates") else base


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


def _own_and_rescheduled_ends(meta: Mapping, relations: list[dict]
                              ) -> tuple[str | None, str | None, dict[str, str], bool]:
    """`(eff_valid_from, eff_valid_to, part_ends_by_loc, clash)` using T084b's `status_reschedule` helpers."""
    family = {meta["doc_id"], meta.get("consolidates")} - {None}
    dates = own_dates(meta, meta.get("provenance") or {}, meta.get("file_name") or "")
    part_ends_raw = collect_part_ends(meta.get("effective_exceptions") or (), lambda *_, **__: None)
    rescheds = sorted(reschedules_on(meta, relations), key=lambda r: (r["effective_from"], r["relation_id"]))
    eff_vf, _, eff_vt, _, clash = apply_reschedules(
        rescheds, dates["valid_from"], None, dates["valid_to"], None, part_ends_raw,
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
    excs = [(loc, e["valid_from"]) for e in meta.get("effective_exceptions") or () for loc in e.get("locators") or ()]
    resched_starts = [(target_of(r)[1], r["new_valid_from"]) for r in reschedules_on(meta, relations)
                      if target_of(r)[1] is not None and r.get("new_valid_from") is not None]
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
        vf, vt = base_vf, eff_vt
        for e_loc, e_vf in excs + resched_starts:
            if overlaps(e_loc, loc) and e_vf > vf:
                vf = e_vf
        for r in merged_from:
            r_loc = target_of(r)[1]
            if (r_loc is None or overlaps(r_loc, loc)) and r["effective_from"] > vf:
                vf = r["effective_from"]
        for p_loc, p_vt in part_ends.items():
            if overlaps(p_loc, loc) and (vt is None or p_vt < vt):
                vt = p_vt
        for r in relations:
            if r["type"] in _WHOLE_END and target_of(r)[0] in family:
                r_loc = target_of(r)[1]
                if r_loc is not None and closes(r, r_loc) and overlaps(r_loc, loc) and not (
                        meta.get("is_consolidated") and r["source_doc_id"] in (meta.get("consolidated_through") or ())):
                    end = day_before(r["effective_from"])
                    if vt is None or end < vt:
                        vt = end
        units.append(Unit(doc_id, None, loc, vf, vt, parts))
    return units
