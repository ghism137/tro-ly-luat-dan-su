"""Reviewer decisions whose change now takes effect on another day (spec 002 FR-041 item 3).

    lapsed_decisions(metas, relations, moved) -> {relation_id: the `reschedules` behind the new day, or None}
    retire(metas, relations, lapsed) -> (metas, relations) as they count from now on

A decision (`ends_guidance`, `continues`) resolves one change on one day. When that change has moved, it no longer
ends or keeps anything: its part waits again from the new day. `retire` turns such a row into type `lapsed`, which
no date or list step reads, and takes from a meta the `valid_to` copied from it. The `status` step alone reads
those rows, to take back the label it had drawn from them (R19). `unaffected_by` needs nothing: it is matched on
the day.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta

from intake.status_basis import quotes

from .v2_validity_dates import family_root, reschedules_on, target_of

LAPSED = "lapsed"
DECISIONS = ("ends_guidance", "continues")
_CHANGE = ("amends", "repeals", "replaces", "ends_guidance")


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def guided_texts(doc_id: str, metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    """Texts that `doc_id` guides, directly or through the texts it guides (family roots)."""
    roots: set[str] = set()
    frontier = [family_root(doc_id, metas)]
    seen = set(frontier)
    relations = list(relations)
    while frontier:
        cur = frontier.pop()
        for rel in relations:
            if rel.get("type") == "guides" and family_root(rel["source_doc_id"], metas) == cur:
                target = family_root(rel["target_doc_id"], metas)
                roots.add(target)
                if target not in seen:
                    seen.add(target)
                    frontier.append(target)
    return roots


def _expiry_days(meta: Mapping, reschedules: list[Mapping]) -> tuple[set[str], set[str]]:
    """(days on which `meta` or a part of it expires by itself as things stand, days it was ever said to)."""
    ends = {None: meta.get("valid_to")}
    for entry in meta.get("effective_exceptions") or ():
        if entry.get("valid_to"):
            ends.update({loc: entry["valid_to"] for loc in entry.get("locators") or ()})
    said = {day for day in ends.values() if day}
    for rel in sorted(reschedules_on(meta, reschedules), key=lambda r: (r["effective_from"], r.get("relation_id", ""))):
        if day := rel.get("new_valid_to"):
            ends[target_of(rel)[1]] = day
            said.add(day)
    return {_shift(day, 1) for day in ends.values() if day}, {_shift(day, 1) for day in said}


def _self_expiry_moved(rel: Mapping, metas: Mapping[str, Mapping], relations: list[Mapping]) -> bool:
    """`change` null: the day resolved was an expiry of a guided text, and no guided text expires then any more."""
    day = rel["resolves"]["from"]
    reschedules = [r for r in relations if r["type"] == "reschedules"]
    now: set[str] = set()
    before: set[str] = set()
    for root in guided_texts(target_of(rel)[0], metas, relations):
        if root in metas:
            current, said = _expiry_days(metas[root], reschedules)
            now |= current
            before |= said
    return day in before and day not in now


def lapsed_decisions(metas: Mapping[str, Mapping], relations: list[Mapping], moved: Mapping[str, Mapping]
                     ) -> dict[str, Mapping | None]:
    """`relations` on the days `moved` gives them."""
    by_id = {r["relation_id"]: r for r in relations if r.get("relation_id")}
    decisions = [r for r in by_id.values() if r["type"] in DECISIONS and r.get("resolves")]
    out: dict[str, Mapping | None] = {}
    grown = True
    while grown:  # a decision on a lapsed `ends_guidance` lapses with it
        grown = False
        for rel in sorted(decisions, key=lambda r: r["relation_id"]):
            if rel["relation_id"] in out:
                continue
            change, day = rel["resolves"]["change"], rel["resolves"]["from"]
            if change is None:
                gone, why = _self_expiry_moved(rel, metas, relations), None
            else:
                hit = by_id.get(change)
                gone = bool(hit) and (change in out or (hit["type"] in _CHANGE and hit.get("effective_from") != day))
                why = out.get(change) or moved.get(change)
            if gone:
                out[rel["relation_id"]] = why
                grown = True
    return out


def _copied_end(meta: Mapping, ended: list[Mapping]) -> Mapping:
    proof = (meta.get("provenance") or {}).get("valid_to")
    if not meta.get("valid_to") or not proof:
        return meta
    for rel in ended:
        if target_of(rel)[0] not in (meta.get("doc_id"), meta.get("consolidates")) or target_of(rel)[1] is not None:
            continue
        last = _shift(rel["effective_from"], -1) if rel["type"] == "ends_guidance" else rel.get("effective_to")
        if meta["valid_to"] == last and quotes(proof, rel):
            return {**meta, "valid_to": None,
                    "provenance": {k: v for k, v in meta["provenance"].items() if k != "valid_to"}}
    return meta


def retire(metas: Mapping[str, Mapping], relations: list[dict], lapsed: Mapping[str, object]
           ) -> tuple[dict[str, Mapping], list[dict]]:
    ended = [r for r in relations if r.get("relation_id") in lapsed]
    out = [{**r, "type": LAPSED} if r.get("relation_id") in lapsed else r for r in relations]
    return {doc_id: _copied_end(meta, ended) for doc_id, meta in metas.items()}, out
