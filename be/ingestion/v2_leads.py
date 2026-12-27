"""Introductions that may need a chunk of their own (spec 002 FR-006, FR-031, data-model §6).

    lead_spans(text, nodes) -> [(start, cut, end)]

`[start, cut)` is the introduction of an article or clause (with the title of the article), `[cut, end)` the first
thing it introduces. The two share a chunk unless their dates differ, which `v2_validity` decides.
"""

from __future__ import annotations

import re

_MARK = re.compile(r"\[\^[^\]\s]+\]")


def lead_spans(text: str, nodes: list[dict]) -> list[tuple[int, int, int]]:
    out = []
    for article in (node for node in nodes if node["level"] == "dieu"):
        kids = article.get("children") or []
        if kids and _has_lead(text, article, kids[0]):
            first, inner = kids[0], kids[0].get("children") or []
            end = first["char_end"]
            if inner and _has_lead(text, first, inner[0]):
                end = inner[0]["char_start"]
            elif len(inner) > 1:  # a clause with no words of its own: its number goes with its first point
                end = inner[1]["char_start"]
            out.append((article["char_start"], first["char_start"], end))
        for clause in kids:
            points = clause.get("children") or []
            if points and _has_lead(text, clause, points[0]):
                out.append((clause["char_start"], points[0]["char_start"], points[0]["char_end"]))
    return out


def _has_lead(text: str, unit: dict, first: dict) -> bool:
    """Are there words before `first` other than the number of `unit`, the title of an article and footnote markers?"""
    words = _squash(_MARK.sub("", text[unit["char_start"]:first["char_start"]]))
    number = _squash(unit["label"]) + "."  # "Điều 5." or "3."; the separator may also be ":"
    return len(words) > len(number) + len(_squash(unit.get("title") or ""))


def _squash(value: str) -> str:
    return "".join(value.split())
