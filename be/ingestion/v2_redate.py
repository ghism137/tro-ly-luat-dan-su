"""Relations of an amender whose own first day was moved by `reschedules` (spec 002 T092, research R12).

    redate(metas, relations) -> (metas, relations); those that follow the moved day carry the new one
    movers(metas, relations) -> {relation_id: the `reschedules` that moved it}

Neither file is touched: the quotes of `relations.jsonl` state the old day. Chunk dates, the day D of FR-041, the
B4 checks and the `status` conclusion (R19) all read both through here. Running it twice changes nothing more.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta

from intake.locators import contains, depth, is_range

from .v2_validity_dates import exc_start, reschedule_conflict, reschedules_on, target_of

_DATED_BY_SOURCE = ("amends", "supplements", "repeals", "replaces", "ends_guidance")
_ENDING = ("repeals", "replaces", "ends_guidance")


def _holds(outer: str, inner: str) -> bool:
    try:
        return contains(outer, inner)
    except ValueError:  # a position that cannot be read holds nothing
        return False


def _rank(position: str) -> tuple[int, bool]:
    """How narrow a position is, as the chunk dates compare them."""
    return depth(position), not is_range(position)


def _new_day(relation: Mapping, metas: Mapping[str, Mapping], reschedules: list[dict]
             ) -> tuple[str, Mapping] | None:
    """`(day, reschedules)`: the day `relation` takes effect when its source was moved, and what moved it."""
    if relation["type"] not in _DATED_BY_SOURCE:
        return None
    doc_id, _, appendix = relation["source_doc_id"].partition("__pl")
    meta = metas.get(doc_id)
    old = meta.get("valid_from") if meta else None
    if not old:
        return None
    position = f"pl{appendix}" if appendix else relation.get("source_locator")
    own = [(loc, start) for entry in meta.get("effective_exceptions") or () if position
           if (start := exc_start(entry, old)) is not None for loc in entry["locators"] if _holds(loc, position)]
    # A position with a day of its own had that day, and only a decision aimed at that very place moves it: one for
    # the whole text, or for a wider place, does not. Any other position had the general day.
    place, day = max(own, key=lambda p: (_rank(p[0]), p[1], p[0])) if own else (None, old)
    if relation.get("effective_from") != day:  # the quote states another day
        return None
    moves = reschedules_on(meta, reschedules)
    if reschedule_conflict(moves):  # the source is blocked for it: no day is better than the other
        return None
    starts = [m for m in moves if m.get("new_valid_from") is not None]
    order = lambda m: (m["effective_from"], m.get("relation_id") or "")  # a row a reviewer adds has no id yet
    narrow = [m for m in starts if position and (loc := target_of(m)[1]) is not None and _holds(loc, position)
              and (place is None or _holds(place, loc))]
    if narrow:  # the most specific position wins, as for the chunks of the source itself
        move = max(narrow, key=lambda m: (_rank(target_of(m)[1]), target_of(m)[1], order(m)))
    else:
        whole = [m for m in starts if target_of(m)[1] is None] if place is None else []
        move = max(whole, key=order, default=None)
    if move is None or move["new_valid_from"] == day:
        return None
    return move["new_valid_from"], move


def movers(metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> dict[str, Mapping]:
    """`relation_id` -> the `reschedules` that moved it. `relations` as stored, not yet redated."""
    relations = list(relations)
    reschedules = [r for r in relations if r["type"] == "reschedules"]
    if not reschedules:
        return {}
    return {r["relation_id"]: found[1] for r in relations if (found := _new_day(r, metas, reschedules))}


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _moved_end(meta: Mapping, moved: list[tuple[dict, dict]]) -> Mapping:
    """B5 writes into a meta the `valid_to` it takes from a relation that ends the whole text (FR-029): that end
    moves with the relation. A day the text states itself, or one a person quoted from elsewhere, stays."""
    proof = (meta.get("provenance") or {}).get("valid_to") or {}
    if not meta.get("valid_to") or not proof.get("evidence") or proof.get("evidence_file") == meta.get("file_name"):
        return meta
    for old, new in moved:
        if (old["target_doc_id"] in (meta.get("doc_id"), meta.get("consolidates"))
                and proof["evidence"] == old["provenance"].get("evidence")
                and meta["valid_to"] == _day_before(old["effective_from"])):
            return {**meta, "valid_to": _day_before(new["effective_from"])}
    return meta


def redate(metas: Mapping[str, Mapping], relations: Iterable[dict]) -> tuple[dict[str, Mapping], list[dict]]:
    """`metas`: manifest records by `doc_id`. What moves is a copy; the inputs are left as they are."""
    relations = list(relations)
    reschedules = [r for r in relations if r["type"] == "reschedules"]
    if not reschedules:
        return dict(metas), relations
    out, ended = [], []
    for relation in relations:
        found = _new_day(relation, metas, reschedules)
        day = found[0] if found else None
        out.append(relation if day is None else {**relation, "effective_from": day})
        whole = not relation.get("target_locator") and not relation.get("partial")
        if day is not None and whole and relation["type"] in _ENDING:
            ended.append((relation, out[-1]))
    ended.sort(key=lambda pair: pair[0]["relation_id"])
    return {doc_id: _moved_end(meta, ended) for doc_id, meta in metas.items()}, out
