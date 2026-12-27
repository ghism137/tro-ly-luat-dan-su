"""The other document's number taken from an article title or a lead-in (spec 002 FR-016 (a)).

A quote of an amending text often names no number: it stands in the title of the Điều, or in the sentence that leads
into its clauses. Fail-closed: any doubt about where the quote stands or what the lead says gives `False`.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Sequence

from intake.evidence import _ANY_NUMBER, _FOOTNOTE_MARK, normalize
from intake.locators import contains
from intake.structure.amending import quote_spans

_STRAIGHT = re.compile(r'"[^"\n]*"')


def _places(text: str, quote: str) -> list[tuple[int, int]]:
    """`(start, end)` in `text` of every place `quote` stands, matched as `contains_quote` matches."""
    if unicodedata.normalize("NFC", text) != text:
        return []  # the offsets of the structure would not hold
    marks = {m.start(): m.end() for m in _FOOTNOTE_MARK.finditer(text)}
    flat: list[str] = []
    offsets: list[int] = []
    at = 0
    while at < len(text):
        if at in marks:
            at = marks[at]
            continue
        if not text[at].isspace():
            flat.append(text[at])
            offsets.append(at)
        elif flat and flat[-1] != " ":
            flat.append(" ")
            offsets.append(at)
        at += 1
    joined, part = "".join(flat), normalize(quote)
    out, found = [], joined.find(part) if part else -1
    while found >= 0:
        end = found + len(part)
        cut_start = found > 0 and joined[found - 1].isdigit() and part[0].isdigit()
        cut_end = end < len(joined) and joined[end].isdigit() and part[-1].isdigit()
        if not (cut_start or cut_end):
            out.append((offsets[found], offsets[end - 1] + 1))
        found = joined.find(part, found + 1)
    return out


def _holding(nodes: Sequence[dict], start: int, end: int) -> list[dict]:
    """The units holding `[start, end)`, from the outermost to the smallest."""
    for node in nodes:
        if node["char_start"] <= start and end <= node["char_end"]:
            return [node, *_holding(node.get("children", ()), start, end)]
    return []


def _without_quoted(text: str) -> str | None:
    """`text` with every quoted part blanked, same length; `None` when a quotation mark has no partner."""
    spans, lonely = quote_spans(text)
    if lonely:
        return None
    for start, end in spans:
        text = text[:start] + " " * (end - start) + text[end:]
    text = _STRAIGHT.sub(lambda m: " " * len(m[0]), text)
    return None if '"' in text else text


def _decides(chain: list[dict], start: int, text: str, names: Callable[[str], bool]) -> bool:
    """The first level, from the smallest unit up, whose title or lead-in states a number names the other one."""
    outer = chain[0]
    body = _without_quoted(text[outer["char_start"]:outer["char_end"]])
    if body is None:
        return False
    for depth, node in enumerate(reversed(chain)):
        stop = min((child["char_start"] for child in node.get("children", ())), default=node["char_end"])
        if depth == 0:
            stop = min(stop, start)  # what follows the quote is neither a title nor a lead-in
        lead = normalize(body[node["char_start"] - outer["char_start"]:max(stop - outer["char_start"], 0)])
        if _ANY_NUMBER.search(lead):
            return names(lead)
    return False


def lead_names(quote: str, source_locator: str | None, text: str, nodes: Sequence[dict],
               names: Callable[[str], bool]) -> bool:
    """Whether the titles and lead-ins above `quote` prove the other document. `names`: does a text state it.

    The quote must state no number itself. Every place it stands must lie in a Điều, inside `source_locator` when
    that is given, and be decided the same way.
    """
    if _ANY_NUMBER.search(normalize(quote)):
        return False
    places = _places(text, quote)
    for start, end in places:
        chain = _holding(nodes, start, end)
        if not chain or chain[0]["level"] != "dieu":
            return False
        if source_locator and not contains(source_locator, chain[-1]["locator"]):
            return False
        if not _decides(chain, start, text, names):
            return False
    return bool(places)
