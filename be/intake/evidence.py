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
# The other wordings of an effect clause: "thi hành từ ngày", "áp dụng kể từ ngày".
_AFTER_APPLY = re.compile(r"(?:thi hành|áp dụng)\s+(?:kể\s+)?từ(?:\s+ngày)?\s*$", re.IGNORECASE)
# "hết hiệu lực <what> kể từ ngày": same sentence, and no exception ("trừ …") in between.
_AFTER_EXPIRY = re.compile(r"hết hiệu lực(?:(?!\btrừ\b)[^;.])*?\bkể từ(?:\s+ngày)?\s*$", re.IGNORECASE)
_UNTIL = re.compile(r"\s*,?\s*(?:cho\s+)?đến\s+(?:hết\s+)?(?:ngày\s+)?\d", re.IGNORECASE)
_AFTER_N_DAYS = re.compile(r"\bsau\s+\d+\s+ngày\b", re.IGNORECASE)
_DOC_TYPE_NAMES = {
    "hien_phap": r"hiến\s+pháp",
    "bo_luat": r"bộ\s+luật",
    "luat": r"(?<!bộ\s)luật",
    "nghi_quyet_qh": r"nghị\s+quyết",
    "nghi_quyet_ubtvqh": r"nghị\s+quyết",
    "nghi_quyet_hdtp": r"nghị\s+quyết",
    "nghi_dinh": r"nghị\s+định",
    "quyet_dinh_ttg": r"quyết\s+định",
    "thong_tu": r"thông\s+tư(?!\s+liên\s+tịch)",
    "thong_tu_lien_tich": r"thông\s+tư(?:\s+liên\s+tịch)?",
}
_ANY_DOC_KIND = "|".join(dict.fromkeys(_DOC_TYPE_NAMES.values()))
_SIGNING_TAIL = (r"có\s+hiệu\s+lực(?:\s+thi\s+hành)?\s+(?:kể\s+)?từ\s+ngày\s+(?:ký(?:\s+ban\s+hành)?|ban\s+hành)(?!\w)"
                 r"(?=\s*(?:$|[.;,:)]|(?:và|trừ|đến|cho\s+đến)(?!\w)))")  # not "ngày ký hợp đồng"
# "Điều 5 của Nghị định này có hiệu lực …": the subject is a part of the text (or a list/range of parts),
# or a paper it speaks of. "Điều 1. Nghị định này…" (with "." or ":") is an article label, not a part subject.
_UNIT_WORD = r"(?:điều|khoản|điểm|mục|tiểu\s+mục|chương|phần|phụ\s+lục|mẫu(?:\s+số)?)"
_UNIT_ID = r"(?:\d+[a-zđ]?|(?-i:[IVXL]+)|[a-zđ])"
_UNIT_REF = (rf"(?<!\w)(?:{_UNIT_WORD}\s+(?:số\s+)?{_UNIT_ID}"
             rf"(?:\s*(?:,|(?<!\w)(?:và|đến(?:\s+hết)?|tới|từ)(?!\w)|[-–])"
             rf"\s*(?:(?:các\s+)?{_UNIT_WORD}\s+(?:số\s+)?)?{_UNIT_ID}"
             rf"|\s+{_UNIT_WORD}\s+(?:số\s+)?{_UNIT_ID})*)")
_SOME_PART = r"(?<!\w)(?:một\s+phần|một\s+số\s+(?:điều|khoản|điểm|chương|mục|phụ\s+lục|quy\s+định|nội\s+dung))"
_NOT_SUBJECT = re.compile(
    rf"(?:(?<!\w)(?:của|tại|trong|thuộc|theo|với|về|cho)|{_UNIT_REF}|{_SOME_PART})\s*$",
    re.IGNORECASE,
)
# PDF text breaks a number after a hyphen ("TT- ABC"): it goes on when a whole upper-case code follows.
_ANY_NUMBER = re.compile(r"(?<![\w/.])\d+/(?:\d{4}/)?[^\W\d_](?:[\w\-/]|(?<=-)\s+(?=[A-ZĐ]{2}[A-ZĐ0-9]*(?!\w)))*")


def normalize(text: str) -> str:
    """NFC, footnote marks `[^n]` removed, any run of white space written as one space. Case is kept."""
    return " ".join(unicodedata.normalize("NFC", _FOOTNOTE_MARK.sub("", text)).split())


def join_numbers(text: str) -> str:
    """`text` with the breaks inside official numbers taken out."""
    return _ANY_NUMBER.sub(lambda m: "".join(m[0].split()), text)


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


def _effect_dates(text: str) -> list[tuple[int, dt.date | None]]:
    """`(offset, date)` of each date of `text` that is tied to effect. A period "… đến ngày" has no single date."""
    out = []
    for match in _DATE.finditer(text):
        before = text[: match.start()]
        if any(lead.search(before) for lead in (_AFTER_EFFECT, _AFTER_APPLY, _AFTER_EXPIRY)):
            out.append((match.start(), None if _UNTIL.match(text, match.end()) else _date_of(match)))
    return out


def _number_pattern(official_number: str) -> str:
    """The whole number, for a text where `Đ` is already written `D`."""
    number = normalize(official_number).translate(_D_STROKE)
    return rf"(?<![^\W_])(?<![^\W_][/.\-]){re.escape(number)}(?![^\W_])(?![/.\-][^\W_])"


def read_effective_date(quote: str, official_number: str | None = None) -> dt.date | None:
    """The effective date the quote states, or `None` when it states none (then spec 002 FR-016 applies).

    Only dates tied to effect count, so the issue date written after a number is never returned. Without
    `official_number` all of them must agree. With it, the date of that document is the first one after its number
    and before the next number.
    """
    text = join_numbers(normalize(quote))
    dates = _effect_dates(text)
    if official_number is None:
        values = {value for _, value in dates}
    elif not normalize(official_number):
        return None
    else:
        plain = text.translate(_D_STROKE)  # same length, so the offsets still hold
        values = set()
        for found in re.finditer(_number_pattern(official_number), plain):
            following = _ANY_NUMBER.search(plain, found.end())
            end = following.start() if following else len(plain)
            values.update([value for at, value in dates if found.end() <= at < end][:1])
    return values.pop() if len(values) == 1 else None


def contains_number(quote: str, official_number: str) -> bool:
    """True when the whole official number stands in the quote; `Đ` and `D` are the same letter.

    "5/2099/NĐ-CP" is not found in "15/2099/NĐ-CP", nor "05/2099/TT-AAA" in "05/2099/TT-AAA-BBB".
    """
    if not normalize(official_number):
        return False
    plain = join_numbers(normalize(quote)).translate(_D_STROKE)
    return re.search(_number_pattern(official_number), plain) is not None


def _whole_text(pattern: str, text: str) -> bool:
    return any(not _NOT_SUBJECT.search(text[:m.start()]) for m in re.finditer(pattern, text, re.IGNORECASE))


def from_signing_date(quote: str, *, doc_type: str | None = None, official_number: str | None = None) -> bool:
    """True when `quote` states this document takes effect on its signing/issue date (spec 001 FR-014)."""
    if doc_type is not None and doc_type not in _DOC_TYPE_NAMES:
        return False
    text = join_numbers(normalize(quote))
    if _AFTER_N_DAYS.search(text):
        return False
    if any(lead.search(text[:m.start()]) for m in _DATE.finditer(text) for lead in (_AFTER_EFFECT, _AFTER_APPLY)):
        return False
    kind = _DOC_TYPE_NAMES[doc_type] if doc_type is not None else _ANY_DOC_KIND
    if _whole_text(rf"(?<!\w)(?:{kind})\s+này\s+(?:(?:sẽ|cũng)\s+)?{_SIGNING_TAIL}", text):
        return True
    if not (official_number and normalize(official_number)):
        return False
    plain = text.translate(_D_STROKE)
    kind_plain = kind.translate(_D_STROKE)
    return _whole_text(
        rf"(?<!\w)(?:{kind_plain})\s+số\s+{_number_pattern(official_number)}\s+(?:(?:sẽ|cũng)\s+)?{_SIGNING_TAIL}",
        plain)
