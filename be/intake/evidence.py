"""Check a quoted sentence against its source and read the value it proves (spec 002 T015, research R7).

Spec 001 FR-015: a quote that is not in the file, or a value that cannot be read from it, counts as missing. Every
function here answers "not found" (`False`, `None`) when in doubt.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata

_FOOTNOTE_MARK = re.compile(r"\[\^\d+\]")
_DATE = re.compile(
    r"(?<!\w)ngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})(?!\d)"
    r"|(?<![\d/])(\d{1,2})/(\d{1,2})/(\d{4})(?![\d/])",
    re.IGNORECASE,
)
# "hiệu lực" followed only by the words that lead to its date: "hiệu lực thi hành kể từ ngày <date>".
_AFTER_EFFECT = re.compile(r"hiệu lực(?:\s+(?:thi hành|kể|từ|vào|bắt đầu|ngày)|\s*:)*\s*$", re.IGNORECASE)
_D_STROKE = str.maketrans("Đđ", "Dd")


def normalize(text: str) -> str:
    """NFC, footnote marks `[^n]` removed, any run of white space written as one space. Case is kept."""
    return " ".join(unicodedata.normalize("NFC", _FOOTNOTE_MARK.sub("", text)).split())


def contains_quote(source: str, quote: str) -> bool:
    """True when `quote` stands in `source` after `normalize`.

    A place where the quote starts or ends inside a run of digits does not count: "1/7/2099" cut out of
    "11/7/2099" is a different date.
    """
    text, part = normalize(source), normalize(quote)
    if not part:
        return False
    at = text.find(part)
    while at >= 0:
        end = at + len(part)
        cut_start = at > 0 and text[at - 1].isdigit() and part[0].isdigit()
        cut_end = end < len(text) and text[end].isdigit() and part[-1].isdigit()
        if not (cut_start or cut_end):
            return True
        at = text.find(part, at + 1)
    return False


def _date_of(match: re.Match[str]) -> dt.date | None:
    day, month, year = (int(g) for g in match.groups() if g is not None)
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def read_date(quote: str) -> dt.date | None:
    """The date the quote proves, from `ngày D tháng M năm YYYY` or `D/M/YYYY`.

    With several different dates, only those standing right after "hiệu lực" count, and they must agree. A date
    that does not exist is never returned.
    """
    text = normalize(quote)
    found = [(m, _date_of(m)) for m in _DATE.finditer(text)]
    if len({value for _, value in found}) > 1:
        found = [(m, value) for m, value in found if _AFTER_EFFECT.search(text[: m.start()])]
    values = {value for _, value in found}
    return values.pop() if len(values) == 1 else None


def contains_number(quote: str, official_number: str) -> bool:
    """True when the whole official number stands in the quote; `Đ` and `D` are the same letter.

    "5/2099/NĐ-CP" is not found in "15/2099/NĐ-CP", nor "05/2099/TT-AAA" in "05/2099/TT-AAA-BBB".
    """
    number = normalize(official_number).translate(_D_STROKE)
    if not number:
        return False
    pattern = rf"(?<![^\W_])(?<![^\W_][/.\-]){re.escape(number)}(?![^\W_])(?![/.\-][^\W_])"
    return re.search(pattern, normalize(quote).translate(_D_STROKE)) is not None
