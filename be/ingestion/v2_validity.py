"""Effective dates of each chunk (spec 002 T025; FR-031, research R12, data-model §6).

    boundaries(nodes, exceptions, amended) -> units that must not share a chunk with their neighbours
    apply(entries, known, relations)       -> (blocked {manifest doc_id: reason}, warnings); sets the dates

Order: dates of the meta, then `effective_exceptions` (the more specific position wins), then approved relations.
A chunk takes the date of a unit when their character ranges meet, so the introduction of a long article does not
take the date of one of its clauses. An introduction whose dates differ from those of what it introduces is cut apart
before (`v2_leads`), which depends on the consolidated texts present, so `apply` asks for those chunks itself.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from intake.locators import clause_of, contains, depth, is_range

from .v2_leads import lead_spans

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


def target_of(relation: dict) -> tuple[str, str | None]:
    """(document, position) a relation acts on; an appendix filed on its own is a position of its parent."""
    doc_id, _, appendix = relation["target_doc_id"].partition("__pl")
    return (doc_id, f"pl{appendix}") if appendix else (doc_id, relation["target_locator"])


def relations_on(meta: dict, relations: Iterable[dict]) -> list[dict]:
    """Relations that change dates of the document `meta` or of the text it consolidates."""
    family = {meta["doc_id"], meta.get("consolidates")}
    return [r for r in relations if r["type"] in CHANGES and target_of(r)[0] in family]


def _index(nodes: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for node in nodes:
        if node["level"] != "mo-dau":
            out[node["locator"]] = node
            out.update(_index(node.get("children") or []))
    return out


def _named(index: dict[str, dict], position: str) -> list[dict]:
    """Units of the document a position names, at its own level (the clauses of a range, not the points in them)."""
    level = depth(position)
    return [node for loc, node in index.items() if depth(loc) == level and contains(position, loc)]


def _unit(index: dict[str, dict], position: str) -> str:
    """The unit a relation is applied to: the Khoản, or the Điều when it has no Khoản (R12)."""
    unit = clause_of(position)
    for loc, node in index.items():
        if node["level"] == "dieu" and contains(loc, unit):
            return unit if any(kid["level"] == "khoan" for kid in node.get("children") or []) else loc
    return unit


def boundaries(nodes: list[dict], exceptions: Collection[str], amended: Collection[str]) -> frozenset[str]:
    """`exceptions`: locators of `effective_exceptions`, cut down to the point; `amended`: targets of relations,
    cut down to the Khoản."""
    index = _index(nodes)
    wanted = [*exceptions, *(_unit(index, loc) for loc in amended if loc)]
    return frozenset(node["locator"] for loc in wanted for node in _named(index, loc))


def _closes(relation: dict, position: str | None, new_text_in_kho: bool) -> bool:
    """Does the old text of the unit stop applying when the relation takes effect?"""
    if new_text_in_kho:  # a consolidated text that has chunks holds the new text in full
        return True
    return (relation["type"] != "supplements" and not relation.get("partial")
            and (position is None or clause_of(position) == position))


def _day_before(day: str) -> str:
    return (date.fromisoformat(day) - timedelta(days=1)).isoformat()


def _dates(entry: Entry, known: dict[str, dict], relations: list[dict], present: Collection[str],
           seen: set[str], points: dict[tuple[str, str], bool]) -> tuple[list[tuple[str, str | None, list[str]]], str | None, list[str]]:
    """((valid_from, valid_to, relation ids) per chunk, reason to block, exception positions not found).
    `present`: the documents that give chunks. `seen` receives the relations that reached a chunk, `points` whether
    the point each (relation_id, position) names was found in a text that has its Khoản and has not merged it."""
    own = entry.meta
    home = known[own["parent_doc_id"]] if own["doc_type"] == "phu_luc" else own
    index = _index(entry.nodes)
    starts = [chunk["valid_from"] for chunk in entry.chunks]
    ends = [chunk["valid_to"] for chunk in entry.chunks]
    refs: list[set[str]] = [set() for _ in entry.chunks]

    def touched(units: list[dict]) -> list[int]:
        return [i for i, c in enumerate(entry.chunks)
                if any(c["char_start"] < u["char_end"] and c["char_end"] > u["char_start"] for u in units)]

    exceptions = [(loc, e["valid_from"]) for e in own.get("effective_exceptions") or [] for loc in e["locators"]]
    if home is not own:  # the parent document may date its appendix, which is filed on its own
        exceptions += [(loc, e["valid_from"]) for e in home.get("effective_exceptions") or [] for loc in e["locators"]
                       if loc.startswith("pl") and _named(index, loc)]
    missing = []
    # Least specific first, so that the last one written wins; on a tie the later date does.
    for loc, day in sorted(exceptions, key=lambda e: (depth(e[0]), not is_range(e[0]), e[1], e[0])):
        units = _named(index, loc)
        filed_apart = loc.startswith("pl") and f"{own['doc_id']}__{loc[:4]}" in known
        if not units and not filed_apart:
            missing.append(loc)
        for i in touched(units):
            starts[i] = day

    merged_from: list[list[str]] = [[] for _ in entry.chunks]
    closed: list[list[str]] = [[] for _ in entry.chunks]
    for relation in relations_on(home, relations):
        target, position = target_of(relation)
        source, day = relation["source_doc_id"], relation["effective_from"]
        if position is None:
            hit = list(range(len(entry.chunks)))
        else:
            unit = _unit(index, position)
            hit = touched(_named(index, unit))  # a new position is in no chunk of the old text
        merged = source in (home.get("consolidated_through") or []) and home["is_consolidated"]
        in_kho = any(known[other].get("consolidates") == target and source in known[other]["consolidated_through"]
                     for other in present if known[other]["is_consolidated"])
        # A supplement adds a point the old text lacks; a merged text may have dropped it. Neither says anything.
        if hit and position and position.startswith("d") and clause_of(position) != position \
                and not merged and relation["type"] != "supplements":
            key = (relation["relation_id"], position)
            points[key] = points.get(key, False) or bool(_named(index, position))
        for i in hit:
            refs[i].add(relation["relation_id"])
            seen.add(relation["relation_id"])
            if merged:
                merged_from[i].append(day)
            elif _closes(relation, position, in_kho):
                closed[i].append(_day_before(day))

    out = []
    for i, chunk in enumerate(entry.chunks):
        start = max([starts[i], *merged_from[i]])  # never earlier than the text itself
        end = min([d for d in (ends[i], *closed[i]) if d], default=None)
        ids = sorted(refs[i])
        if end and start > end:
            return [], (f"ngày hiệu lực trái nhau ở {chunk['chunk_id'].split('#')[1]}: valid_from {start} sau "
                        f"valid_to {end} (relation_id: {', '.join(ids) or 'không có'})"), missing
        out.append((start, end, ids))
    late = [loc for loc in missing if any(e == loc and day > own["valid_from"] for e, day in exceptions)]
    if late:
        return [], f"effective_exceptions ghi ngày muộn hơn cho vị trí không tìm thấy: {', '.join(sorted(late))}", missing
    return out, None, missing


def _lead_cuts(entry: Entry, known: dict[str, dict], relations: list[dict], present: Collection[str]) -> frozenset[int]:
    """Ends of the introductions that are not dated like what they introduce."""
    own = entry.meta
    home = known[own["parent_doc_id"]] if own["doc_type"] == "phu_luc" else own
    if not (home.get("effective_exceptions") or relations_on(home, relations)):
        return frozenset()

    def dated(a: int, b: int) -> list[tuple[str, str | None]]:
        dates = {key: own.get(key) for key in ("valid_from", "valid_to")}
        span = {"chunk_id": "#", "char_start": a, "char_end": b, **dates}
        found = _dates(replace(entry, chunks=[span]), known, relations, present, set(), {})[0]
        return [(start, end) for start, end, _ in found]  # empty: the dates contradict each other

    spans = lead_spans(entry.text, entry.nodes)
    return frozenset(cut for start, cut, end in spans if dated(start, cut) != dated(cut, end))


def apply(entries: list[Entry], known: dict[str, dict], relations: list[dict]) -> tuple[dict[str, str], list[dict]]:
    """Set `valid_from`, `valid_to`, `amended_by_ref` on the chunks of the documents that stay.

    A consolidated text counts only if it gives chunks, and this step can block it, so the answer is found by
    repetition. It does not depend on the order of `entries`: what is left contradicting itself is blocked.
    The chunks and warnings of an entry are replaced when an introduction has to be a chunk of its own.
    """
    made: dict[tuple[int, frozenset[int]], Entry] = {}

    def fitted(entry: Entry, present: frozenset[str]) -> Entry:
        cuts = _lead_cuts(entry, known, relations, present)
        if not cuts:
            return entry
        if (id(entry), cuts) not in made:
            made[id(entry), cuts] = entry.recut(cuts)
        return made[id(entry), cuts]

    def passing(present: frozenset[str]) -> tuple[frozenset[str], dict[str, str]]:
        reasons = {}
        for entry in entries:
            reason = _dates(fitted(entry, present), known, relations, present, set(), {})[1]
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

    warnings, seen, built, points = [], set(), [], {}
    for entry in entries:
        doc_id = entry.meta["doc_id"]
        if doc_id in blocked:
            continue
        chosen = fitted(entry, sure)
        entry.chunks, entry.warnings = chosen.chunks, chosen.warnings
        dates, _, missing = _dates(entry, known, relations, sure, seen, points)
        for chunk, (start, end, ids) in zip(entry.chunks, dates):
            chunk["valid_from"], chunk["valid_to"] = start, end
            if ids:
                chunk["amended_by_ref"] = ids
        warnings += [{"code": "effective_exception_not_found", "detail": loc, "doc_id": doc_id} for loc in missing]
        built.append(entry)
    for relation in sorted(relations, key=lambda r: r["relation_id"]):
        target = target_of(relation)[0]
        reached = [e for e in built if relations_on(known.get(e.meta["parent_doc_id"]) or e.meta, [relation])]
        if not reached:
            continue
        detail = {"detail": relation["relation_id"], "doc_id": target}
        if relation["type"] == "amends" and target_of(relation)[1] is None and not relation.get("partial"):
            warnings.append({"code": "amends_whole_document", **detail})
        if relation["type"] != "supplements" and relation["relation_id"] not in seen:
            warnings.append({"code": "relation_target_not_found", **detail})
    targets = {r["relation_id"]: target_of(r)[0] for r in relations}
    warnings += [{"code": "relation_target_not_found", "detail": relation_id, "locator": position,
                  "doc_id": targets[relation_id]}
                 for (relation_id, position), found in sorted(points.items()) if not found]
    return blocked, warnings
