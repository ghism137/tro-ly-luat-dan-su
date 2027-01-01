"""Relations of an amender whose own first day was moved by `reschedules` (spec 002 T092, research R12).

    redate(metas, relations) -> (metas, relations); those that follow the moved day carry the new one
    movers(metas, relations) -> {relation_id: the `reschedules` that moved it}
    lapsed_ids(metas, relations) -> {relation_id} of the decisions that no longer act
    lapse_notes(metas, relations) -> {relation_id: (old day, new day, texts with no record)} to report
    lapse_warnings(metas, relations) -> the `decision_lapsed` entries of the IngestReport

A source that is in the store only as its consolidated text takes its days from there. A reviewer decision on a
consolidated text is read as one on the text it consolidates, and decisions whose change now falls on another day are
retired (`v2_lapsed`); `movers` names what moved that change too.
Neither file is touched: the quotes of `relations.jsonl` state the old day. Chunk dates, the day D of FR-041, the
B4 checks and the `status` conclusion (R19) all read both through here. Running it twice changes nothing more.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, timedelta

from intake.locators import contains, depth, is_range

from .v2_lapsed import CODE, dates_record, detail_of, lapsed_decisions, notes, on_original, retire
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


def _records(doc_id: str, metas: Mapping[str, Mapping]) -> list[Mapping]:
    """The records that state the days of the text `doc_id`: its own, else those of its consolidated texts, in
    `doc_id` order so that the answer does not depend on the order of the store."""
    if doc_id in metas:
        return [metas[doc_id]]
    return [metas[key] for key in sorted(metas) if metas[key].get("consolidates") == doc_id]


def _new_day(relation: Mapping, metas: Mapping[str, Mapping], reschedules: list[dict]
             ) -> tuple[str, Mapping] | None:
    """`(day, reschedules)`: the day `relation` takes effect when its source was moved, and what moved it."""
    if relation["type"] not in _DATED_BY_SOURCE:
        return None
    doc_id, _, appendix = relation["source_doc_id"].partition("__pl")
    position = f"pl{appendix}" if appendix else relation.get("source_locator")
    for meta in _records(doc_id, metas):
        old = meta.get("valid_from")
        if not old:
            continue
        own = [(loc, start) for entry in meta.get("effective_exceptions") or () if position
               if (start := exc_start(entry, old)) is not None for loc in entry["locators"] if _holds(loc, position)]
        # A position with a day of its own had that day, and only a decision aimed at that very place moves it: one
        # for the whole text, or for a wider place, does not. Any other position had the general day.
        place, day = max(own, key=lambda p: (_rank(p[0]), p[1], p[0])) if own else (None, old)
        if relation.get("effective_from") == day:  # else the quote states another day
            return _moved_to(day, place, position, reschedules_on(meta, reschedules))
    return None


def _moved_to(day: str, place: str | None, position: str | None, moves: list[dict]) -> tuple[str, Mapping] | None:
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


def _moves(metas: Mapping[str, Mapping], relations: list[dict]) -> tuple[list[dict], dict[str, Mapping], list]:
    """(relations on the moved days, `relation_id` -> what moved it, the pairs that end a whole text)."""
    relations = on_original(relations, metas)
    reschedules = [r for r in relations if r["type"] == "reschedules"]
    if not reschedules:
        return relations, {}, []
    out, moved, ended = [], {}, []
    for relation in relations:
        found = _new_day(relation, metas, reschedules)
        if found is None:
            out.append(relation)
            continue
        out.append({**relation, "effective_from": found[0]})
        if rid := relation.get("relation_id"):
            moved[rid] = found[1]
        if not relation.get("target_locator") and not relation.get("partial") and relation["type"] in _ENDING:
            ended.append((relation, out[-1]))
    ended.sort(key=lambda pair: pair[0].get("relation_id") or "")
    return out, moved, ended


def movers(metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> dict[str, Mapping]:
    """`relation_id` -> the `reschedules` that moved it, or moved the change it had resolved. `relations` as stored,
    not yet redated."""
    out, moved, _ = _moves(metas, list(relations))
    lapsed = lapsed_decisions(metas, out, moved)
    return moved | {rid: move for rid, move in lapsed.items() if move}


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _moved_end(meta: Mapping, moved: list[tuple[dict, dict]], metas: Mapping[str, Mapping]) -> Mapping:
    """B5 writes into a meta the `valid_to` it takes from a relation that ends the whole text (FR-029): that end
    moves with the relation, also the copy an appendix filed apart holds. A day the text states itself, or one a
    person quoted from elsewhere, stays."""
    proof = (meta.get("provenance") or {}).get("valid_to") or {}
    if not meta.get("valid_to") or not proof.get("evidence") or proof.get("evidence_file") == meta.get("file_name"):
        return meta
    for old, new in moved:
        if (dates_record(old, meta, metas)
                and proof["evidence"] == old["provenance"].get("evidence")
                and meta["valid_to"] == _day_before(old["effective_from"])):
            return {**meta, "valid_to": _day_before(new["effective_from"])}
    return meta


def _on_moved_days(metas: Mapping[str, Mapping], relations: Iterable[Mapping]
                   ) -> tuple[dict[str, Mapping], list[dict], dict[str, Mapping | None]]:
    """(metas, relations, lapsed decisions) on the moved days."""
    out, moved, ended = _moves(metas, list(relations))
    dated = {doc_id: _moved_end(meta, ended, metas) for doc_id, meta in metas.items()}
    return dated, out, lapsed_decisions(dated, out, moved)


def lapsed_ids(metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    return set(_on_moved_days(metas, relations)[2])


def lapse_notes(metas: Mapping[str, Mapping], relations: Iterable[Mapping]
                ) -> dict[str, tuple[str, str, list[str]]]:
    """`relations` as stored, not yet redated; the same for `lapse_warnings`."""
    return notes(*_on_moved_days(metas, relations))


def lapse_warnings(metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> list[dict]:
    relations = list(relations)
    targets = {r.get("relation_id"): r["target_doc_id"] for r in on_original(relations, metas)}
    return [{"code": CODE, "doc_id": targets[rid], "relation_id": rid, "old_date": old, "new_date": new,
             "detail": detail_of(rid, old, new, missing)}
            for rid, (old, new, missing) in lapse_notes(metas, relations).items()]


def redate(metas: Mapping[str, Mapping], relations: Iterable[dict]) -> tuple[dict[str, Mapping], list[dict]]:
    """`metas`: manifest records by `doc_id`. What moves is a copy; the inputs are left as they are."""
    dated, out, lapsed = _on_moved_days(metas, relations)
    return retire(dated, out, lapsed) if lapsed else (dated, out)
