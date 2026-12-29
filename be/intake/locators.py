"""Do two positions of a document share text (spec 002 research R14)? Shared by ingestion and retrieval.

    overlaps("d36k2-k4", "d36k2a")   -> True
    contains("d36", "d36k2pa~1")     -> True
    clause_of("d36k2pa")             -> "d36k2"
    depth("d36k2")                   -> 2

A position is a locator of common.schema.json, or what follows "#" in a `chunk_id` (the `~{n}` of a piece is
dropped). Anything else raises `ValueError`: a guess would put a date or a tag on the wrong text.
"""

from __future__ import annotations

import re
from typing import NamedTuple

_ARTICLE = re.compile(r"d([0-9]+)(dd|[a-z])?(?:k([0-9]+)(dd|[a-z])?(?:-k([0-9]+)(dd|[a-z])?)?)?"
                      r"(?:p([a-z]{1,2})(?:-p([a-z]{1,2}))?)?")
_APPENDIX = re.compile(r"pl([0-9]{2})(?:-([0-9]+))?")
_PRECEDENT = re.compile(r"((?:al-(?:the|nguon|vi-tri|khai-quat|quy-dinh|tu-khoa|vu-an|nhan-dinh|quyet-dinh|noi-dung)"
                        r"|ba-(?:dau|vu-an|nhan-dinh|quyet-dinh)))(?:-d([0-9]+)(?:-d([0-9]+))?)?")
_GUIDANCE = re.compile(r"gd-(?:(dau)|p([0-9]+)(?:-c([0-9]+))?)")
_PIECE = re.compile(r"~[1-9][0-9]*\Z")


def position_unknown(relation) -> bool:
    """`amends`, `supplements` that say a text was changed but not where (spec 001 FR-017): not the whole text.

    Not so when only words are replaced all through (`partial`), nor for an appendix filed on its own, which is
    itself the position in its parent.
    """
    return (relation["type"] in ("amends", "supplements") and not relation.get("target_locator")
            and not relation.get("partial") and "__pl" not in relation["target_doc_id"])


class _Level(NamedTuple):
    kind: str
    first: tuple
    last: tuple


def _letter(text: str | None) -> tuple:
    """Vietnamese order of the letter after a number or of a point: none < a..d < đ (dd) < e..; then two letters."""
    if not text:
        return (0, "", 0)
    return (1, "d", 1) if text == "dd" else (len(text), text, 0)


def _span(kind: str, first: tuple, last: tuple | None = None) -> _Level:
    last = first if last is None else last
    if last < first:
        raise ValueError(f"khoảng ngược ở mức {kind}")
    return _Level(kind, first, last)


def _parse(position: str) -> tuple[_Level, ...]:
    text = _PIECE.sub("", position)
    if m := _ARTICLE.fullmatch(text):
        if m[5] and m[7]:
            raise ValueError(f"locator không hợp lệ, điểm sau một khoảng Khoản: {position!r}")
        levels = [_span("d", (int(m[1]), _letter(m[2])))]
        if m[3]:
            levels.append(_span("k", (int(m[3]), _letter(m[4])), (int(m[5]), _letter(m[6])) if m[5] else None))
        if m[7]:
            levels.append(_span("p", _letter(m[7]), _letter(m[8]) if m[8] else None))
        return tuple(levels)
    if m := _APPENDIX.fullmatch(text):
        return (_span("pl", (int(m[1]),)), *([_span("muc", (int(m[2]),))] if m[2] else []))
    if m := _PRECEDENT.fullmatch(text):
        paragraphs = [_span("doan", (int(m[2]),), (int(m[3]),) if m[3] else None)] if m[2] else []
        return (_span(m[1], ()), *paragraphs)
    if m := _GUIDANCE.fullmatch(text):
        if m[1]:
            return (_span("gd-dau", ()),)
        return (_span("gd", (int(m[2]),)), *([_span("c", (int(m[3]),))] if m[3] else []))
    if text == "mo-dau":
        return (_span("mo-dau", ()),)
    raise ValueError(f"locator không hợp lệ: {position!r}")


def overlaps(a: str, b: str) -> bool:
    """Same position, one inside the other, or two ranges with a common unit."""
    return all(x.kind == y.kind and x.first <= y.last and y.first <= x.last for x, y in zip(_parse(a), _parse(b)))


def contains(outer: str, inner: str) -> bool:
    """All of `inner` lies in `outer` (a position contains itself)."""
    big, small = _parse(outer), _parse(inner)
    return len(big) <= len(small) and all(
        x.kind == y.kind and x.first <= y.first and y.last <= x.last for x, y in zip(big, small))


def clause_of(position: str) -> str:
    """The Khoản holding `position`, the Điều when it names no Khoản; an appendix for a part of one. A range of
    Khoản stays a range. Positions of judgments, precedents and guidance are returned as they are."""
    levels, text = _parse(position), _PIECE.sub("", position)
    if levels[0].kind == "pl":
        return text[:4]
    return text[:_ARTICLE.fullmatch(text).start(7) - 1] if levels[-1].kind == "p" else text


def depth(position: str) -> int:
    """1 for a Điều or an appendix, 2 for a Khoản (or a point right under a Điều), 3 for a point of a Khoản."""
    return len(_parse(position))


def is_range(position: str) -> bool:
    return any(level.first != level.last for level in _parse(position))
