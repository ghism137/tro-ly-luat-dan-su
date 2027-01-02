"""Extra chunk-date helpers: `reschedules`, `effective_exceptions.valid_to`, and `retroactive` (T084b)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from datetime import date, timedelta

from intake.locators import depth, is_range

from .v2_positions import Positions


def day_after(day: str) -> str | None:
    """The day after `day`; `None` after the last day a date can hold (9999-12-31: no day follows)."""
    value = date.fromisoformat(day)
    return None if value == date.max else (value + timedelta(days=1)).isoformat()


def target_of(relation: dict) -> tuple[str, str | None]:
    """(document, position) a relation acts on; an appendix filed on its own is a position of its parent."""
    doc_id, _, appendix = relation["target_doc_id"].partition("__pl")
    return (doc_id, f"pl{appendix}") if appendix else (doc_id, relation["target_locator"])


def family_root(doc_id: str, metas: Mapping[str, Mapping]) -> str:
    """The text `doc_id` stands for: a consolidated text is the text it consolidates, an appendix its parent."""
    base = doc_id.partition("__pl")[0]
    meta = metas.get(base)
    return meta["consolidates"] if meta and meta.get("is_consolidated") and meta.get("consolidates") else base


def reschedules_on(meta: dict, relations: Iterable[dict]) -> list[dict]:
    """`reschedules` relations acting on `meta` or the text it consolidates."""
    family = {meta["doc_id"], meta.get("consolidates")}
    return [r for r in relations if r["type"] == "reschedules" and target_of(r)[0] in family]


def reschedule_conflict(relations: Iterable[dict]) -> str | None:
    """Block when two `reschedules` for the same target and `effective_from` state different new dates."""
    grouped: dict[tuple[str, str], list[dict]] = {}
    for rel in relations:
        pos = target_of(rel)[1] or ""
        grouped.setdefault((pos, rel["effective_from"]), []).append(rel)
    for (pos, day), group in grouped.items():
        starts = {r["new_valid_from"] for r in group if r.get("new_valid_from") is not None}
        ends = {r["new_valid_to"] for r in group if r.get("new_valid_to") is not None}
        if len(starts) > 1 or len(ends) > 1:
            ids = ", ".join(sorted(r["relation_id"] for r in group))
            where = pos or "cả văn bản"
            return f"quan hệ reschedules cùng ngày {day} tại {where} ghi ngày mới khác nhau ({ids})"
    return None


def apply_whole_reschedules(rescheds: list[dict], starts: list[str], ends: list[str | None], base_vf: str) -> str:
    """Apply whole-document `reschedules` in chronological order (latest `effective_from` wins)."""
    whole = sorted((r for r in rescheds if target_of(r)[1] is None),
                   key=lambda r: (r["effective_from"], r["relation_id"]))
    for rel in whole:
        if rel.get("new_valid_from") is not None:
            base_vf = rel["new_valid_from"]
            starts[:] = [base_vf] * len(starts)
        if rel.get("new_valid_to") is not None:
            ends[:] = [rel["new_valid_to"]] * len(ends)
    return base_vf


def exc_start(entry: dict, meta_valid_from: str) -> str | None:
    """An exception with `valid_to` and `valid_from == meta.valid_from` only states an end; keep whole start."""
    if entry.get("valid_to") is not None and entry["valid_from"] == meta_valid_from:
        return None
    return entry["valid_from"]


def apply_position_dates(
    own: dict, home: dict, known: dict[str, dict], places: Positions, touched: Callable[[list[dict]], list[int]],
    rescheds: list[dict], starts: list[str], ends: list[str | None], base_vf: str, seen_resched: set[str],
) -> tuple[list[str], list[str]]:
    """Apply `effective_exceptions` (with optional `valid_to`) and position-specific `reschedules`."""
    if starts:
        seen_resched.update(
            r["relation_id"] for r in rescheds
            if target_of(r)[1] is None and (r.get("new_valid_from") is not None or r.get("new_valid_to") is not None)
        )
    exceptions = [(loc, exc_start(e, own["valid_from"]), e.get("valid_to"))
                  for e in own.get("effective_exceptions") or [] for loc in e["locators"]]
    if home is not own:  # the parent document may date its appendix, which is filed on its own
        exceptions += [(loc, exc_start(e, home["valid_from"]), e.get("valid_to"))
                       for e in home.get("effective_exceptions") or [] for loc in e["locators"]
                       if loc.startswith("pl") and places.named(loc)]
    by_pos: dict[str, tuple[str | None, str | None, list[str]]] = {}
    for rel in sorted((r for r in rescheds if target_of(r)[1] is not None),
                      key=lambda r: (r["effective_from"], r["relation_id"])):
        pos = target_of(rel)[1]
        nvf, nvt, ids = by_pos.get(pos, (None, None, []))
        by_pos[pos] = (
            rel["new_valid_from"] if rel.get("new_valid_from") is not None else nvf,
            rel["new_valid_to"] if rel.get("new_valid_to") is not None else nvt,
            [*ids, rel["relation_id"]],
        )
    # Least specific first; at the same position, `reschedules` (tag=1) overrides `effective_exceptions` (tag=0).
    ops = [(depth(loc), not is_range(loc), 0, v_from or "", loc, v_from, v_to, ())
           for loc, v_from, v_to in exceptions]
    ops += [(depth(pos), not is_range(pos), 1, "", pos, nvf, nvt, tuple(ids))
            for pos, (nvf, nvt, ids) in by_pos.items()]
    ops.sort()

    missing, late_candidates = [], []
    for _, _, tag, _, loc, v_from, v_to, ids in ops:
        units = places.named(loc)
        filed_apart = loc.startswith("pl") and f"{own['doc_id']}__{loc[:4]}" in known
        if tag == 0:
            if not units and not filed_apart:
                missing.append(loc)
                if v_from is not None and v_from > base_vf:
                    late_candidates.append(loc)
        elif units or filed_apart:
            seen_resched.update(ids)
        for i in touched(units):
            if v_from is not None:
                starts[i] = v_from
            if v_to is not None:
                ends[i] = v_to
    return missing, sorted(set(late_candidates))


def apply_retroactive(
    own: dict, home: dict, known: dict[str, dict], places: Positions,
    touched: Callable[[list[dict]], list[int]], count: int,
) -> tuple[list[str | None], list[str]]:
    """Compute `applies_from` per chunk from this document's own `retroactive` entries (never copied to VBHN)."""
    applies: list[str | None] = [None] * count
    missing: list[str] = []
    retro = list(own.get("retroactive") or ())
    if home is not own:
        retro += [e for e in home.get("retroactive") or ()
                  if e.get("locators") is None
                  or any(loc.startswith("pl") and places.named(loc) for loc in e["locators"])]
    for entry in retro:
        day, locs = entry["applies_from"], entry.get("locators")
        if locs is None:
            for i in range(count):
                applies[i] = day if applies[i] is None else min(applies[i], day)
            continue
        for loc in locs:
            units = places.named(loc)
            filed_apart = loc.startswith("pl") and f"{own['doc_id']}__{loc[:4]}" in known
            if not units and not filed_apart:
                missing.append(loc)
            for i in touched(units):
                applies[i] = day if applies[i] is None else min(applies[i], day)
    return applies, missing


def reschedule_warnings(relations: list[dict], built: list, known: dict[str, dict], seen_resched: set[str]
                        ) -> list[dict]:
    """Warn when a `reschedules` relation names a target position absent from all built documents."""
    warnings = []
    for relation in sorted(relations, key=lambda r: r["relation_id"]):
        if relation["type"] != "reschedules":
            continue
        target = target_of(relation)[0]
        reached = [e for e in built if reschedules_on(known.get(e.meta["parent_doc_id"]) or e.meta, [relation])]
        if reached and relation["relation_id"] not in seen_resched:
            warnings.append({"code": "relation_target_not_found", "detail": relation["relation_id"],
                             "doc_id": target})
    return warnings
