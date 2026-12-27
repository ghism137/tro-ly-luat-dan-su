"""`effective_from` of a proposed relation against its quote or the source's own date (spec 002 FR-016)."""

from __future__ import annotations

import re
from collections.abc import Mapping

from intake.evidence import _DATE, _effect_dates, normalize, read_effective_date
from intake.locators import contains, depth

_FROM = re.compile(r"\btừ(?:\s+ngày)?\s*$", re.IGNORECASE)


def source_valid_from(meta: Mapping, locator: str | None) -> str | None:
    """`valid_from` of the source at `locator`: an `effective_exceptions` entry holding it wins (FR-031)."""
    holding = [(depth(place), entry["valid_from"])
               for entry in meta.get("effective_exceptions") or () if locator
               for place in entry["locators"] if contains(place, locator)]
    return max(holding)[1] if holding else meta.get("valid_from")


def date_failure(effective: str, quote: str, source_number: str | None, source_from: str | None) -> str | None:
    """`None` when `effective` is proven; else why not. A date the quote states is never overridden."""
    day = read_effective_date(quote, source_number) if source_number else None
    day = day or read_effective_date(quote)
    if day is not None:
        return None if day.isoformat() == effective else "effective_from khác ngày hiệu lực ghi trong câu trích"
    text = normalize(quote)
    if _effect_dates(text) or any(_FROM.search(text[: m.start()]) for m in _DATE.finditer(text)):
        return "Câu trích có ngày nhưng không gán được một ngày hiệu lực"
    if source_from is None:
        return "Câu trích không có ngày và chưa có valid_from đã kiểm của văn bản source"
    return None if source_from == effective else "Câu trích không có ngày, effective_from khác valid_from của source"
