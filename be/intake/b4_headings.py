"""Footnote marks in the name of a Phần, Chương or Mục (spec 002 FR-016, data-model §4).

A note that only changes the name concerns the first Điều under it. Any other note concerns the whole unit, so every
Điều under the name: a note that cannot be told apart is read that way (fail-closed).
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from intake.b4_merge import walk
from intake.b4_phrases import _PASSIVE, amendments, unquoted
from intake.ids import doc_id_from_number
from intake.locators import contains
from intake.structure.common import heading, split_lines

_MARK = re.compile(r"\[\^([^\]\s]+)\]")
_RANKS = {"part": 0, "chapter": 1, "section": 2, "subsection": 3}
_NAME = r"tên\s+(?:của\s+)?(?:phần|chương|tiểu mục|mục)(?:\s+(?:này|[ivxlc]+[a-z]?|\d+[a-z]?))?"
_PHRASE = r"(?:các\s+)?(?:cụm từ|từ)\s*§"
_PLACE = r"\s+(?:tại|ở|trong)\s+"
_SUBJECT = re.compile(rf"(?:{_PHRASE}{_PLACE})?{_NAME}")
_REPLACED_THERE = re.compile(rf"\s+bằng\s+{_PHRASE}{_PLACE}{_NAME}\s*(?=,|theo\b|$)")


def renames_only(note: str) -> bool:
    """Every change the note records is said of the name: "Tên Chương này được sửa đổi", a phrase in the name."""
    found_any, named = False, False
    for clause in re.split(r"[;.]", unquoted(note).casefold()):
        last = 0
        for found in _PASSIVE.finditer(clause):
            subject = re.sub(r"^(?:và\b|,)\s*", "", clause[last:found.start()].strip(" ,"))
            if subject and subject != "và":  # an empty subject is the one before
                named = bool(_SUBJECT.fullmatch(subject) or (
                    re.fullmatch(_PHRASE, subject) and _REPLACED_THERE.match(clause, found.end())))
            if not named:
                return False
            found_any, last = True, found.end()
    return found_any


def _rank(text: str, excluded: Mapping) -> int:
    lines = split_lines(text[excluded["char_start"]:excluded["char_end"]])
    head = heading(lines[0].text) if lines else None
    return _RANKS[head[0]] if head else 0


def heading_units(at: int, text: str, structure: Mapping) -> list[str]:
    """The units under the heading that holds `at`: its Điều up to the next heading of the same or a higher level."""
    headings = [r for r in structure["excluded_ranges"] if r["reason"] == "tieu_de"]
    here = next((r for r in headings if r["char_start"] <= at < r["char_end"]), None)
    if here is None:
        return []
    rank = _rank(text, here)
    stop = min((r["char_start"] for r in headings if r["char_start"] >= here["char_end"] and _rank(text, r) <= rank),
               default=len(text))
    inside = [n for n in walk(structure["nodes"]) if here["char_end"] <= n["char_start"] < stop]
    return [n["locator"] for n in ([n for n in inside if n["level"] == "dieu"] or inside)]


def renamed_targets(text: str, structure: Mapping) -> set[tuple[str, str]]:
    """`(source doc_id, Điều)` changed only in the name of the Chương or Mục above it: the relation is `partial`.

    A source that another footnote shows to change the Điều itself, or its whole unit, is left out.
    """
    notes = {f["marker"].removeprefix("[^").removesuffix("]"): f["text"] for f in structure["footnotes"]}
    nodes = list(walk(structure["nodes"]))
    renamed, changed = set(), set()
    for mark in _MARK.finditer(text):
        note = notes.get(mark[1])
        if note is None:
            continue
        sources = set()
        for number in amendments(note):
            try:
                sources.add(doc_id_from_number(number) if number else None)
            except ValueError:
                continue
        inside = [n for n in nodes if n["char_start"] <= mark.start() < n["char_end"]]
        if inside:
            units = [min(inside, key=lambda n: n["char_end"] - n["char_start"])["locator"]]
        else:
            units = heading_units(mark.start(), text, structure)
        only_name = not inside and renames_only(note)
        for source in sources - {None}:
            if only_name:
                renamed |= {(source, unit) for unit in units[:1]}
            else:
                changed |= {(source, unit) for unit in units}
    return {(source, unit) for source, unit in renamed
            if not any(other == source and contains(unit, place) for other, place in changed)}
