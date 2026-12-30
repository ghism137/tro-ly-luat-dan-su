"""What the words of a sentence say was changed (spec 002 FR-016, data-model §4).

Only the words outside quotation marks count: quoted text is the law being written, not what is done to it.
"""

from __future__ import annotations

import re

from intake.evidence import _ANY_NUMBER, normalize

_HOLE = "§"
_PAIR = re.compile(r'“[^“”]*”|"[^"]*"')

_VERB = r"(?:sửa đổi(?:,\s*bổ sung)?|bổ sung|thay thế|thay|bãi bỏ|bỏ)"
_PASSIVE = re.compile(rf"(?<!đã )\bđược\s+{_VERB}\b", re.IGNORECASE)
_PHRASE = rf"(?:các\s+)?(?:cụm\s+từ|từ)\s*{_HOLE}"
_UNIT = r"(?:các\s+)?(?:điểm|khoản|điều|chương|mục|phụ lục|đoạn)\b"
_ACTIVE = rf"(?<!được )\b(?:sửa đổi|bổ sung|thay thế|thay|bãi bỏ|bỏ)\s+"
_ACTIVE_PHRASE = re.compile(_ACTIVE + _PHRASE, re.IGNORECASE)
# Not the title of a law: "Luật sửa đổi, bổ sung Điều 6 của ...".
_ACTIVE_UNIT = re.compile(
    r"(?<!luật )(?<!luật sửa đổi, )(?<!định sửa đổi, )(?<!tư sửa đổi, )" + _ACTIVE + _UNIT, re.IGNORECASE)
# Notes that only copy the legal bases or the effect clause of an amending document.
# Such a note opens with the name of a document or of one of its units, never with "Khoản này", "Cụm từ".
_COPIES = re.compile(
    r"^(?:(?:luật|bộ luật|nghị định|thông tư|pháp lệnh|nghị quyết)\b|(?:các\s+)?(?:điều|khoản)\s+\d[^§]*?\bcủa\b)"
    r".*?(?:có căn cứ ban hành|quy định như sau)", re.IGNORECASE)


def unquoted(text: str) -> str:
    """`text` normalized, each quoted part written as `§`; a mark without a partner hides the quoted side."""
    out, count = normalize(text), 1
    while count:
        out, count = _PAIR.subn(_HOLE, out)
    return re.split(r'[“"]', out.rsplit("”", 1)[-1], maxsplit=1)[0]


def phrase_only(quote: str) -> bool:
    """True when the sentence only replaces, removes or adds words or phrases (`partial`, spec 001 FR-017)."""
    text = unquoted(quote)
    phrase, whole = bool(_ACTIVE_PHRASE.search(text)), bool(_ACTIVE_UNIT.search(text))
    for clause in re.split(r"[;.]", text):
        last = 0
        for found in _PASSIVE.finditer(clause):
            subject = re.search(rf"\b{_PHRASE}", clause[last:found.start()], re.IGNORECASE)
            object_ = re.match(rf"\s+{_PHRASE}", clause[found.end():], re.IGNORECASE)
            phrase, whole, last = phrase or bool(subject or object_), whole or not (subject or object_), found.end()
    return phrase and not whole


def amendments(note: str) -> list[str | None]:
    """One entry per change a footnote records: the number of the amending document it names, else `None`.

    A clause "được …" that names no number belongs to the next one; only a trailing one stays `None`.
    """
    text = unquoted(note)
    if _COPIES.search(text):
        return []
    starts = [m.end() for m in _PASSIVE.finditer(text)]
    out: list[str | None] = []
    for at, start in enumerate(starts):
        number = _ANY_NUMBER.search(text, start, starts[at + 1] if at + 1 < len(starts) else len(text))
        if number:
            out.append("".join(number[0].split()).rstrip("-/"))
        elif at + 1 == len(starts):
            out.append(None)
    return out
