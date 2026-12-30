"""Date extraction and validation for `reschedules` relations (spec 001 FR-036, spec 002 FR-016 ý 16)."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Mapping

from intake.evidence import _DATE, _date_of, join_numbers, normalize, read_effective_date

_NEW_START = re.compile(
    r"(?:(?:sang|thành|thay\s+bằng|là)(?:\s+ngày)?|lùi[^,;.]*?(?:đến|sang|tới|về)(?:\s+ngày)?)"
    r"\s*$|(?<!hết\s)(?:có\s+hiệu\s+lực(?:\s+thi\s+hành)?|bắt\s+đầu\s+(?:có\s+hiệu\s+lực|áp\s+dụng))"
    r"(?:\s+(?:kể|từ))?(?:\s+ngày)?\s*$", re.I)
_NEW_END = re.compile(r"(?:cho\s+)?đến(?:\s+hết)?(?:\s+ngày)?\s*$", re.I)
_END_BEFORE = re.compile(
    r"(?:đến\s+trước|hết\s+hiệu\s+lực(?:\s+một\s+phần)?[^;.]*?(?:kể\s+)?từ)(?:\s+ngày)?\s*$", re.I)
_LUI_EFF = re.compile(
    r"(?:(?:lùi|hoãn|dời)[^;.]*?(?:hiệu\s+lực|áp\s+dụng|thực\s+hiện|thi\s+hành)"
    r"|(?:hiệu\s+lực|áp\s+dụng|thực\s+hiện|thi\s+hành)[^;.]*?\b(?:được|bị)\s+(?:lùi|hoãn|dời)"
    r"|(?:điều\s+chỉnh|thay\s+đổi|sửa\s+đổi)[^;.]*?hiệu\s+lực)",
    re.I,
)
_TO_SANG = re.compile(r"^\s*(?:sang|thành)\b", re.I)
_TO_UNTIL = re.compile(r"^\s*(?:cho\s+)?đến\b", re.I)


def resched_dates(quote: str, source_number: str | None) -> tuple[set[dt.date], set[dt.date], bool]:
    """Return `(new_starts, new_ends, has_bad_date)` stated for the target in a `reschedules` quote."""
    text = join_numbers(normalize(quote))
    starts, ends, bad = set(), set(), False
    src_day = read_effective_date(quote, source_number) if source_number else None
    for match in _DATE.finditer(text):
        day = _date_of(match)
        if day is None:
            bad = True
            continue
        before, after = text[:match.start()], text[match.end():]
        if _TO_SANG.match(after) or (_TO_UNTIL.match(after) and _LUI_EFF.search(before)):
            continue
        if _NEW_END.search(before):
            if "hết" not in before[-20:].casefold() and _LUI_EFF.search(before):
                starts.add(day)
            else:
                ends.add(day)
        elif _END_BEFORE.search(before):
            ends.add(day - dt.timedelta(days=1))
        elif _NEW_START.search(before):
            if src_day is not None and day == src_day and source_number and re.search(
                    re.escape(normalize(source_number)) + r"[^;.]*$", before):
                continue
            starts.add(day)
    return starts, ends, bad


def reschedules_failure(row: Mapping, quote: str, source_number: str | None, source_from: str | None,
                        human_link: bool) -> str | None:
    """Validate `effective_from`, `new_valid_from`, `new_valid_to` of a `reschedules` relation (FR-036)."""
    try:
        eff_from = dt.date.fromisoformat(row["effective_from"])
    except (TypeError, ValueError):
        return "effective_from không phải ngày có thật"
    nvf, nvt = row.get("new_valid_from"), row.get("new_valid_to")
    if nvf is None and nvt is None:
        return "reschedules cần ít nhất một trong new_valid_from, new_valid_to"
    try:
        nvf_day = dt.date.fromisoformat(nvf) if nvf is not None else None
        nvt_day = dt.date.fromisoformat(nvt) if nvt is not None else None
    except (TypeError, ValueError):
        return "new_valid_from hoặc new_valid_to không phải ngày có thật"
    if nvf_day and nvt_day and nvt_day < nvf_day:
        return "new_valid_to trước new_valid_from"
    src_day = read_effective_date(quote, source_number) if source_number else None
    if src_day is not None:
        if src_day != eff_from:
            return "effective_from khác ngày hiệu lực của văn bản quyết định ghi trong câu trích"
    elif source_from is not None:
        if source_from != row["effective_from"]:
            return "effective_from khác valid_from của văn bản quyết định (source)"
    elif not human_link:
        return "Chưa có valid_from đã kiểm của văn bản quyết định (source)"
    starts, ends, bad = resched_dates(quote, source_number)
    if bad:
        return "Câu trích chứa ngày không có thật"
    if nvf_day is not None and (nvf_day not in starts or len(starts) != 1):
        return "new_valid_from không khớp ngày hiệu lực mới trong câu trích"
    if nvt_day is not None and (nvt_day not in ends or len(ends) != 1):
        return "new_valid_to không khớp ngày kết thúc mới trong câu trích"
    return None
