"""Clauses that only change other laws, all of them gone (spec 002 FR-037, research R12).

    amending_clauses(meta, nodes, text, known, relations) -> [Finding]   one per clause that changes another text
    outcomes(entries)                                     -> (expired, unresolved) lines of the IngestReport

A unit is a Khoản, or a Điều without Khoản. It gets a last day only when its words, quotations left out, are nothing
but amending sentences, approved relations from this text at this unit reach every document it names, and every
document they act on has an approved `repeals`/`replaces` of the whole text. In any doubt no day is given: ending a
text that is in force is worse than keeping one that is spent. Catalog and meta `status` are never read.

A unit that does nothing but end whole texts (the effect clause of a law) changes no law and is left alone.
Sentences are read by `v2_amending_text`.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from intake.b4_repeal import mask, paragraphs
from intake.ids import doc_id_from_number
from intake.locators import contains

from .v2_amending_text import Words, doubtful_quotes, only_changes, words
from .v2_positions import Positions
from .v2_validity import CHANGES, Entry, target_of

_ENDING = ("repeals", "replaces")


@dataclass
class Finding:
    locator: str
    reason: str | None  # why no day is given; `None` when `last_day` is
    last_day: str | None = None  # last day on which one of the documents changed is in force
    targets: list[str] = field(default_factory=list)
    relation_ids: list[str] = field(default_factory=list)  # that link the unit to the targets and that end them


def _units(masked: str, nodes: list[dict]):
    """(node, its paragraphs, words of the article above it) of every Khoản, and of every Điều without one."""
    for article in (node for node in nodes if node["level"] == "dieu"):
        clauses = [kid for kid in article.get("children") or [] if kid["level"] == "khoan"]
        if not clauses:
            lines = paragraphs(masked, article["char_start"], article["char_end"])
            yield article, lines[1:] or lines, words(masked, lines[:1])  # the title is no content, but it names
            continue
        lines = paragraphs(masked, article["char_start"], clauses[0]["char_start"])
        above, body = words(masked, lines), words(masked, lines[1:] or lines)
        above.amends, above.other = body.amends, body.other
        for clause in clauses:
            yield clause, paragraphs(masked, clause["char_start"], clause["char_end"]), above


def _inside(unit: str, position: str | None) -> bool:
    try:
        return bool(position) and contains(unit, position)
    except ValueError:  # a position that cannot be read links nothing
        return False


def _same(name: str, numbered: str) -> bool:
    return name == numbered or name.startswith(numbered + " ") and only_changes(name[len(numbered):])


def _home(doc_id: str, known: dict[str, dict]) -> str:
    """The original a consolidated text or a separately filed appendix stands for."""
    doc_id = doc_id.partition("__pl")[0]
    meta = known.get(doc_id)
    return meta["consolidates"] if meta and meta["is_consolidated"] and meta.get("consolidates") else doc_id


def _whole_end(relation: dict) -> bool:
    return relation["type"] in _ENDING and target_of(relation)[1] is None and not relation.get("partial")


def _doc_of(number: str, listed: dict[str, str]) -> str:
    try:
        doc_id = doc_id_from_number(number)
    except ValueError:
        return number  # matches no relation: the unit stays unresolved
    return listed.get(doc_id, doc_id)


def _listed(known: dict[str, dict]) -> dict[str, str]:
    """doc_id as built from the number -> `doc_id` of the manifest."""
    out = {}
    for doc_id, meta in known.items():
        try:
            out[doc_id_from_number(meta["official_number"])] = doc_id
        except ValueError:
            continue
    return out


def amending_clauses(meta: dict, nodes: list[dict], text: str, known: dict[str, dict],
                     relations: list[dict]) -> list[Finding]:
    """The units of the document `meta` that change another document, each with its last day or why it has none."""
    source = meta.get("consolidates") if meta["is_consolidated"] else meta["doc_id"]
    own = _home(meta["doc_id"], known)
    from_here = [r for r in relations if r["type"] in CHANGES and r["source_doc_id"] == source]
    ends: dict[str, list[tuple[str, str]]] = {}  # document -> (effective_from, relation_id) of what ends it whole
    for relation in relations:
        target = _home(target_of(relation)[0], known)
        if _whole_end(relation) and _home(relation["source_doc_id"], known) != target:
            ends.setdefault(target, []).append((relation["effective_from"], relation["relation_id"]))
    listed, masked, doubts, out = _listed(known), mask(text), doubtful_quotes(text), []
    for node, lines, above in _units(masked, nodes):
        links = [r for r in from_here if _inside(node["locator"], r.get("source_locator"))]
        said = words(masked, lines, led=above.amends and not above.other)
        numbers, names, named = set(said.numbers), list(said.names), set(said.named)
        if said.bare or (not any(said.numbers.values()) and not names):  # it acts on what the article above names
            numbers |= set(above.numbers)
            names, named = [*names, *above.names], named | above.named
        names = list(dict.fromkeys(n for n in names if not any(_same(n, x) for x in named)))
        changed = {_doc_of(number, listed): number for number in numbers}
        changed = {doc: number for doc, number in changed.items() if _home(doc, known) != own}
        # With no relation, a number that is only referred to does not make the unit one that changes a law.
        acted = {number for number, is_target in {**above.numbers, **said.numbers}.items() if is_target}
        if not links and not (said.amends and (names or acted & set(changed.values()))):
            continue
        targets = sorted({_home(target_of(r)[0], known) for r in links})
        missing = sorted(number for doc, number in changed.items() if _home(doc, known) not in targets)
        if links and all(map(_whole_end, links)) and not missing and not names:
            continue
        said.mixed |= any(node["char_start"] <= at < node["char_end"] for at in doubts)
        out.append(_conclude(node["locator"], said, links, targets, missing, names, own, ends))
    return out


def _conclude(locator: str, said: Words, links: list[dict], targets: list[str], missing: list[str],
              names: list[str], own: str, ends: dict) -> Finding:
    alive = [t for t in targets if t not in ends]
    reason = (
        "Khoản còn nội dung khác ngoài câu sửa đổi, bổ sung, thay thế, bãi bỏ"
        if said.other or said.mixed or not said.amends else
        "chưa có quan hệ đã duyệt nối Khoản với văn bản bị sửa" if not links else
        "chưa có quan hệ đã duyệt nối tới văn bản nêu trong Khoản: " + ", ".join(missing) if missing else
        "có văn bản được nêu tên không kèm số hiệu, không đối chiếu được: " + "; ".join(names) if names else
        "Khoản có quan hệ tới chính văn bản này" if own in targets else
        "chưa biết văn bản bị sửa đã hết hiệu lực toàn bộ: " + ", ".join(alive) if alive else None)
    if reason:
        return Finding(locator, reason)
    firsts = [min(ends[t]) for t in targets]  # a document ends at the first thing that ends it whole
    day = date.fromisoformat(max(day for day, _ in firsts)) - timedelta(days=1)
    ids = sorted({r["relation_id"] for r in links} | {relation_id for _, relation_id in firsts})
    return Finding(locator, None, day.isoformat(), targets, ids)


def outcomes(entries: list[Entry]) -> tuple[list[dict], list[dict]]:
    """(`amending_clause_expired`, `amending_clause_unresolved`) once the chunks of `entries` carry their dates."""
    expired, unresolved = [], []
    for entry in sorted(entries, key=lambda e: e.meta["doc_id"]):
        places = Positions(entry.nodes)
        for found in entry.amending:
            line = {"doc_id": entry.meta["doc_id"], "locator": found.locator}
            units = places.named(found.locator)
            chunks = [c for c in entry.chunks
                      if any(c["char_start"] < u["char_end"] and c["char_end"] > u["char_start"] for u in units)]
            start = max((c["valid_from"] for c in chunks), default=None)
            if found.reason:
                unresolved.append({**line, "reason": found.reason})
            elif start and start > found.last_day:  # `v2_validity` left the dates alone
                unresolved.append({**line, "reason": f"Khoản có hiệu lực từ {start}, sau ngày cuối còn hiệu lực của "
                                                     f"văn bản bị sửa ({found.last_day})"})
            elif chunks:
                expired.append({**line, "valid_to": max(c["valid_to"] for c in chunks), "targets": found.targets,
                                "relation_ids": found.relation_ids})
    return expired, unresolved
