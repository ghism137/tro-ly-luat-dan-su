"""Effective dates of each chunk (spec 002 T025, T075; FR-031, FR-037, research R12, data-model §6).

    boundaries(nodes, exceptions, amended) -> units that must not share a chunk with their neighbours
    apply(entries, known, relations)       -> (blocked {manifest doc_id: reason}, warnings); sets the dates

Order: dates of the meta, then `effective_exceptions` (the more specific position wins), then approved relations,
then the last day of a clause that only changes laws which are gone (`v2_amending`).
A chunk takes the date of a unit when their character ranges meet, so the introduction of a long article does not
take the date of one of its clauses. An introduction whose dates differ from those of what it introduces is cut apart
before (`v2_leads`), which depends on the consolidated texts present, so `apply` asks for those chunks itself.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field
from datetime import date, timedelta

from intake.locators import clause_of, depth, position_unknown

from .v2_guidance_dates import apply_guidance_dates, guidance_date_relations_on, guidance_date_warnings
from .v2_leads import lead_spans
from .v2_positions import Positions
from .v2_validity_dates import (apply_position_dates, apply_retroactive, apply_whole_reschedules, reschedule_conflict,
                                reschedule_warnings, reschedules_on, target_of)

CHANGES = ("amends", "supplements", "repeals", "replaces")  # guides and consolidates change no date


@dataclass
class Entry:
    """One built manifest document. `meta`: its own record; the chunks of an appendix file carry the parent's id."""
    meta: dict
    chunks: list[dict]
    nodes: list[dict]
    text: str = ""  # the whole source text; offsets of `chunks` and `nodes` point into it
    warnings: list[dict] = field(default_factory=list)  # of building these chunks
    # The same document with a chunk ending at each of the given offsets.
    recut: Callable[[frozenset[int]], Entry] | None = None
    amending: list = field(default_factory=list)  # `v2_amending.Finding` of its units
    rewrite_from: list[str] = field(default_factory=list)


def relations_on(meta: dict, relations: Iterable[dict]) -> list[dict]:
    """Relations that change dates of the document `meta` or of the text it consolidates."""
    family = {meta["doc_id"], meta.get("consolidates")}
    # A change at an unknown place dates no chunk; the IngestReport names it (research R12).
    return [r for r in relations
            if r["type"] in CHANGES and target_of(r)[0] in family and not position_unknown(r)]


def suspends_on(meta: dict, relations: Iterable[dict]) -> list[dict]:
    """`suspends` relations that mark chunks of `meta` or the text it consolidates without changing dates."""
    family = {meta["doc_id"], meta.get("consolidates")}
    return [r for r in relations if r["type"] == "suspends" and target_of(r)[0] in family]


def boundaries(nodes: list[dict], exceptions: Collection[str], amended: Collection[str]) -> frozenset[str]:
    """`exceptions`: locators of `effective_exceptions`, cut down to the point; `amended`: targets of relations,
    cut down to the Khoản."""
    places = Positions(nodes)
    wanted = [*exceptions, *(places.unit(loc) for loc in amended if loc)]
    return frozenset(node["locator"] for loc in wanted for node in places.named(loc))


def _closes(relation: dict, position: str | None, new_text_in_kho: bool) -> bool:
    """Does the old text of the unit stop applying when the relation takes effect?"""
    if new_text_in_kho:  # a consolidated text that has chunks holds the new text in full
        return True
    return (relation["type"] != "supplements" and not relation.get("partial")
            and (position is None or clause_of(position) == position))


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _values(entry: Entry, chunks: list[dict], known: dict[str, dict], relations: list[dict], present: Collection[str],
            places: Positions, seen: set[str], points: dict[tuple[str, str], bool],
            seen_effects: set[str] | None = None, seen_resched: set[str] | None = None,
            seen_guidance: set[str] | None = None,
            ) -> tuple[list[tuple[str, str | None, list[str], list[str], str | None, str]],
                       list[str], list[str], list[str], str | None]:
    """`((valid_from, valid_to, amended_by_ref, effect_refs, applies_from), missing exc, late, missing retro, err)`.
    A chunk whose dates contradict each other is returned like the others. See `_dates` for the other arguments."""
    own = entry.meta
    home = known[own["parent_doc_id"]] if own["doc_type"] == "phu_luc" else own
    starts = [chunk["valid_from"] for chunk in chunks]
    ends = [chunk["valid_to"] for chunk in chunks]
    refs: list[set[str]] = [set() for _ in chunks]
    effects: list[set[str]] = [set() for _ in chunks]

    def touched(units: list[dict]) -> list[int]:
        return [i for i, c in enumerate(chunks)
                if any(c["char_start"] < u["char_end"] and c["char_end"] > u["char_start"] for u in units)]

    rescheds = reschedules_on(home, relations)
    resched_err = reschedule_conflict(rescheds)
    base_vf = apply_whole_reschedules(rescheds, starts, ends, own["valid_from"])
    r_seen = set() if seen_resched is None else seen_resched
    missing, late = apply_position_dates(own, home, known, places, touched, rescheds, starts, ends, base_vf, r_seen)

    merged_from: list[list[str]] = [[] for _ in chunks]
    merged_minor: list[list[bool]] = [[] for _ in chunks]
    closed: list[list[str]] = [[] for _ in chunks]
    for relation in relations_on(home, relations):
        target, position = target_of(relation)
        source, day = relation["source_doc_id"], relation["effective_from"]
        if position is None:
            hit = list(range(len(chunks)))
        else:
            hit = touched(places.named(places.unit(position)))  # a new position is in no chunk of the old text
        merged = source in (home.get("consolidated_through") or []) and home["is_consolidated"]
        in_kho = any(known[other].get("consolidates") == target and source in known[other]["consolidated_through"]
                     for other in present if known[other]["is_consolidated"])
        # A supplement adds a point the old text lacks; a merged text may have dropped it. Neither says anything.
        if hit and position and position.startswith("d") and clause_of(position) != position \
                and not merged and relation["type"] != "supplements":
            key = (relation["relation_id"], position)
            points[key] = points.get(key, False) or bool(places.named(position))
        for i in hit:
            refs[i].add(relation["relation_id"])
            seen.add(relation["relation_id"])
            if merged:
                merged_from[i].append(day)
                merged_minor[i].append(relation["type"] == "supplements" or bool(relation.get("partial")))
            elif _closes(relation, position, in_kho):
                closed[i].append(_day_before(day))
        if home is own and hit:  # a position of the old text that is not there marks no chunk: say so
            for loc in {loc for e in relation.get("exceptions") or () for loc in e["locators"] or ()}:
                if not (loc.startswith("pl") and f"{own['doc_id']}__{loc[:4]}" in known):
                    key = (relation["relation_id"], loc)
                    points[key] = points.get(key, False) or bool(places.named(loc))
        for exc in relation.get("exceptions") or ():
            exc_hit = (hit if exc["locators"] is None
                       else [i for loc in exc["locators"] for i in touched(places.named(places.unit(loc)))])
            for i in exc_hit:
                effects[i].add(relation["relation_id"])

    for relation in suspends_on(home, relations):
        _, position = target_of(relation)
        hit = list(range(len(chunks))) if position is None else touched(places.named(places.unit(position)))
        if hit and position and position.startswith("d") and clause_of(position) != position:
            key = (relation["relation_id"], position)
            points[key] = points.get(key, False) or bool(places.named(position))
        for i in hit:
            effects[i].add(relation["relation_id"])
            if seen_effects is not None:
                seen_effects.add(relation["relation_id"])

    apply_guidance_dates(home, relations, places, touched, chunks, closed, refs,
                         set() if seen_guidance is None else seen_guidance, points)
    rewrite = [max([start, *(d for d, minor in zip(m, mf) if not minor)])
               for start, m, mf in zip(starts, merged_from, merged_minor)]
    starts = [max([start, *merged]) for start, merged in zip(starts, merged_from)]  # never earlier than the text
    for found in entry.amending:
        hit = touched(places.named(found.locator)) if found.last_day else []
        if all(starts[i] <= found.last_day for i in hit):  # else the unit would end before it starts (FR-037)
            for i in hit:
                closed[i].append(found.last_day)
    applies, missing_retro = apply_retroactive(own, home, known, places, touched, len(chunks))
    out = []
    for i in range(len(chunks)):
        end = min([d for d in (ends[i], *closed[i]) if d], default=None)
        out.append((starts[i], end, sorted(refs[i]), sorted(effects[i]), applies[i], rewrite[i]))
    return out, missing, late, missing_retro, resched_err


def _dates(entry: Entry, known: dict[str, dict], relations: list[dict], present: Collection[str], places: Positions,
           seen: set[str], points: dict[tuple[str, str], bool], seen_effects: set[str] | None = None,
           seen_resched: set[str] | None = None, seen_guidance: set[str] | None = None,
           ) -> tuple[list[tuple[str, str | None, list[str], list[str], str | None, str]],
                      str | None, list[str], list[str]]:
    """`((valid_from, valid_to, amended_by_ref, effect_refs, applies_from, rewrite_from), block, ...)`."""
    out, missing, late, missing_retro, resched_err = _values(
        entry, entry.chunks, known, relations, present, places, seen, points, seen_effects, seen_resched,
        seen_guidance)
    if resched_err:
        return [], resched_err, missing, missing_retro
    for chunk, (start, end, ids, _, _, _) in zip(entry.chunks, out):
        if end and start > end:
            return [], (f"ngày hiệu lực trái nhau ở {chunk['chunk_id'].split('#')[1]}: valid_from {start} sau "
                        f"valid_to {end} (relation_id: {', '.join(ids) or 'không có'})"), missing, missing_retro
    if late:
        return ([], f"effective_exceptions ghi ngày muộn hơn cho vị trí không tìm thấy: {', '.join(sorted(late))}",
                missing, missing_retro)
    return out, None, missing, missing_retro


def _lead_cuts(entry: Entry, known: dict[str, dict], relations: list[dict], present: Collection[str],
               places: Positions) -> frozenset[int]:
    """Ends of the introductions that are not dated like what they introduce. All of them are dated in one call."""
    own = entry.meta
    home = known[own["parent_doc_id"]] if own["doc_type"] == "phu_luc" else own
    if not (home.get("effective_exceptions") or home.get("retroactive") or own.get("retroactive")
            or reschedules_on(home, relations) or relations_on(home, relations)
            or guidance_date_relations_on(home, relations)
            or any(found.last_day for found in entry.amending)):
        return frozenset()
    leads = lead_spans(entry.text, entry.nodes)
    dates = {key: own.get(key) for key in ("valid_from", "valid_to")}
    spans = [{"char_start": a, "char_end": b, **dates}
             for start, cut, end in leads for a, b in ((start, cut), (cut, end))]
    values, _, late, _, resched_err = _values(entry, spans, known, relations, present, places, set(), {})
    if late or resched_err:  # the document is blocked, however it is cut
        return frozenset()
    found = [None if end and start > end else (start, end, app) for start, end, _, _, app, _ in values]
    return frozenset(cut for (_, cut, _), lead, rest in zip(leads, found[::2], found[1::2]) if lead != rest)


def apply(entries: list[Entry], known: dict[str, dict], relations: list[dict]) -> tuple[dict[str, str], list[dict]]:
    """Set `valid_from`, `valid_to`, `amended_by_ref` on the chunks of the documents that stay.

    A consolidated text counts only if it gives chunks, and this step can block it, so the answer is found by
    repetition. It does not depend on the order of `entries`: what is left contradicting itself is blocked.
    The chunks and warnings of an entry are replaced when an introduction has to be a chunk of its own.
    """
    made: dict[tuple[int, frozenset[int]], Entry] = {}
    indexes: dict[str, Positions] = {}  # by doc_id: a recut entry has the same units

    def places(entry: Entry) -> Positions:
        doc_id = entry.meta["doc_id"]
        if doc_id not in indexes:
            indexes[doc_id] = Positions(entry.nodes)
        return indexes[doc_id]

    def fitted(entry: Entry, present: frozenset[str]) -> Entry:
        cuts = _lead_cuts(entry, known, relations, present, places(entry))
        if not cuts:
            return entry
        if (id(entry), cuts) not in made:
            made[id(entry), cuts] = entry.recut(cuts)
        return made[id(entry), cuts]

    def passing(present: frozenset[str]) -> tuple[frozenset[str], dict[str, str]]:
        reasons = {}
        for entry in entries:
            reason = _dates(fitted(entry, present), known, relations, present, places(entry), set(), {})[1]
            if reason:
                reasons[entry.meta["doc_id"]] = reason
        for entry in entries:
            parent = entry.meta["parent_doc_id"]
            if entry.meta["doc_type"] == "phu_luc" and parent in reasons:
                reasons.setdefault(entry.meta["doc_id"], f"văn bản mẹ {parent} bị chặn")
        return frozenset(e.meta["doc_id"] for e in entries) - set(reasons), reasons

    everything = frozenset(e.meta["doc_id"] for e in entries)
    sure, first = passing(everything)  # fewer documents mean fewer closed dates, so `sure` only grows
    while True:
        possible, under_sure = passing(sure)
        grown, under_possible = passing(possible)
        if grown == sure:
            break
        sure = grown
    blocked = {doc_id: reason for doc_id, reason in {**first, **under_possible, **under_sure}.items()
               if doc_id not in sure}

    warnings, seen, seen_effects, seen_resched, seen_g = [], set(), set(), set(), set()
    built, points = [], {}
    for entry in entries:
        doc_id = entry.meta["doc_id"]
        if doc_id in blocked:
            continue
        chosen = fitted(entry, sure)
        entry.chunks, entry.warnings = chosen.chunks, chosen.warnings
        dates, _, missing, missing_retro = _dates(
            entry, known, relations, sure, places(entry), seen, points, seen_effects, seen_resched, seen_g)
        for chunk, (start, end, ids, effects, app, _) in zip(entry.chunks, dates):
            chunk["valid_from"], chunk["valid_to"], chunk["effect_refs"] = start, end, effects
            if ids:
                chunk["amended_by_ref"] = ids
            if app is not None:
                chunk["applies_from"] = app
        entry.rewrite_from = [d[5] for d in dates]
        warnings += [{"code": "effective_exception_not_found", "detail": loc, "doc_id": doc_id} for loc in missing]
        warnings += [{"code": "retroactive_target_not_found", "detail": loc, "doc_id": doc_id}
                     for loc in missing_retro]
        built.append(entry)
    warnings += reschedule_warnings(relations, built, known, seen_resched)
    warnings += guidance_date_warnings(relations, built, known, seen_g)
    for relation in sorted(relations, key=lambda r: r["relation_id"]):
        target = target_of(relation)[0]
        if relation["type"] == "suspends":
            reached = [e for e in built if suspends_on(known.get(e.meta["parent_doc_id"]) or e.meta, [relation])]
            if reached and relation["relation_id"] not in seen_effects:
                warnings.append({"code": "relation_target_not_found", "detail": relation["relation_id"],
                                 "doc_id": target})
            continue
        reached = [e for e in built if relations_on(known.get(e.meta["parent_doc_id"]) or e.meta, [relation])]
        if not reached:
            continue
        detail = {"detail": relation["relation_id"], "doc_id": target}
        if relation["type"] != "supplements" and relation["relation_id"] not in seen:
            warnings.append({"code": "relation_target_not_found", **detail})
    targets = {r["relation_id"]: target_of(r)[0] for r in relations}
    warnings += [{"code": "relation_target_not_found", "detail": relation_id, "locator": position,
                  "doc_id": targets[relation_id]}
                 for (relation_id, position), found in sorted(points.items()) if not found]
    return blocked, warnings
