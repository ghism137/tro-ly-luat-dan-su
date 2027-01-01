"""Relations of an amender whose own first day was moved by `reschedules` (spec 002 T092, research R12).

    redate(metas, relations) -> (metas, relations); those that follow the moved day carry the new one

Neither file is touched: the quotes of `relations.jsonl` state the old day. Chunk dates, the day D of FR-041 and the
B4 checks all read both through here. Running it twice changes nothing more.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta

from intake.locators import contains, depth, is_range

from .v2_validity_dates import apply_whole_reschedules, exc_start, reschedule_conflict, reschedules_on, target_of

_DATED_BY_SOURCE = ("amends", "supplements", "repeals", "replaces", "ends_guidance")
_ENDING = ("repeals", "replaces", "ends_guidance")


def _holds(outer: str, inner: str) -> bool:
    try:
        return contains(outer, inner)
    except ValueError:  # a position that cannot be read holds nothing
        return False


def _new_day(relation: Mapping, metas: Mapping[str, Mapping], reschedules: list[dict]) -> str | None:
    """The day `relation` takes effect when its source was moved, else `None`."""
    if relation["type"] not in _DATED_BY_SOURCE:
        return None
    doc_id, _, appendix = relation["source_doc_id"].partition("__pl")
    meta = metas.get(doc_id)
    old = meta.get("valid_from") if meta else None
    if not old or relation.get("effective_from") != old:  # another day than the general one is a day of its own
        return None
    position = f"pl{appendix}" if appendix else relation.get("source_locator")
    if position and any(_holds(loc, position) for entry in meta.get("effective_exceptions") or ()
                        if exc_start(entry, old) is not None for loc in entry["locators"]):
        return None
    moves = reschedules_on(meta, reschedules)
    if reschedule_conflict(moves):  # the source is blocked for it: no day is better than the other
        return None
    new = apply_whole_reschedules(moves, [], [], old)
    narrow = [(target_of(m)[1], m) for m in moves
              if position and m.get("new_valid_from") is not None and target_of(m)[1] is not None
              and _holds(target_of(m)[1], position)]
    if narrow:  # the most specific position wins, as for the chunks of the source itself
        new = max(narrow, key=lambda p: (depth(p[0]), not is_range(p[0]), p[0], p[1]["effective_from"],
                                         p[1]["relation_id"]))[1]["new_valid_from"]
    return None if new == old else new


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
        day = _new_day(relation, metas, reschedules)
        out.append(relation if day is None else {**relation, "effective_from": day})
        whole = not relation.get("target_locator") and not relation.get("partial")
        if day is not None and whole and relation["type"] in _ENDING:
            ended.append((relation, out[-1]))
    ended.sort(key=lambda pair: pair[0]["relation_id"])
    return {doc_id: _moved_end(meta, ended) for doc_id, meta in metas.items()}, out
