"""`effective_from` of a proposed relation against its quote or the source's own date (spec 002 FR-016)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from intake.evidence import (_ANY_NUMBER, _D_STROKE, _DATE, _DOC_TYPE_NAMES, _effect_dates, _number_pattern,
                             from_signing_date, join_numbers, normalize, read_effective_date)
from intake.locators import contains, depth
from intake.structure.amending import quote_spans

_FROM = re.compile(r"\btừ(?:\s+ngày)?\s*$", re.IGNORECASE)
_SAME_LEN = re.compile(r'\[\^[^\]\s]+\]|"[^"\n]*"')
_SENTENCE_CUT = re.compile(r"(?<=[.!?;])\s+|\n+")
_LABEL_START = re.compile(r"^(?:Điều\s+\d+[a-zđ]?\s*[.:]|\d+[a-zđ]?\.|[a-zđ]{1,2}\)|[-+–•])\s*")


def source_valid_from(meta: Mapping, locator: str | None) -> str | None:
    """`valid_from` of the source at `locator`: an `effective_exceptions` entry holding it wins (FR-031)."""
    holding = [(depth(place), entry["valid_from"])
               for entry in meta.get("effective_exceptions") or () if locator
               for place in entry["locators"] if contains(place, locator)]
    return max(holding)[1] if holding else meta.get("valid_from")


def _is_subject(line: str, number: str) -> bool:
    """The number opens the paragraph, or follows "bởi" after an earlier number (the original text's).

    Otherwise the paragraph is about another document that only cites this one, and its date is not this one's.
    """
    plain = line.translate(_D_STROKE)  # same length, so the offsets still hold
    found = re.search(_number_pattern(number), plain)
    if not found:
        return False
    earlier = list(_ANY_NUMBER.finditer(plain, 0, found.start()))
    return not earlier or bool(re.search(r"\bbởi\b", line[earlier[-1].end():found.start()]))


def preamble_date(preamble: str, source_number: str) -> str | None:
    """The day the opening of a consolidated text gives the source document (FR-016 (b)), else `None`.

    Read from the paragraphs (lines) that name the source and state a date of effect. One such paragraph with more
    than one date, or two paragraphs that disagree, give nothing.
    """
    days = set()
    for line in map(normalize, preamble.split("\n")):
        line = join_numbers(line)
        if not _is_subject(line, source_number):
            continue
        stated = {day for _, day in _effect_dates(line)}
        if not stated:
            continue
        if len(stated) > 1 or None in stated:
            return None
        if day := read_effective_date(line, source_number):
            days.add(day)
    return days.pop().isoformat() if len(days) == 1 else None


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


def _mask_quotes(text: str) -> str:
    chars = list(text)
    for start, end in quote_spans(text)[0]:
        chars[start:end] = ["\n" if c == "\n" else " " for c in chars[start:end]]
        chars[start] = "§"
    return _SAME_LEN.sub(lambda m: ("§" if m[0][0] == '"' else " ").ljust(len(m[0])), "".join(chars))


def _trim_quote(raw: str) -> str:
    quote = raw.strip()
    if 5 <= len(quote) <= 500:
        return quote
    return ""


def signing_valid_from(text: str, nodes: Sequence[Mapping], doc_type: str,
                       official_number: str | None = None) -> str | None:
    """Quote from a `dieu` node proving effect on the signing/issue date, else `None` (spec 002 FR-016 item 13)."""
    if doc_type not in _DOC_TYPE_NAMES:
        return None
    masked = _mask_quotes(text)
    kind = _DOC_TYPE_NAMES[doc_type]
    self_nay = re.compile(rf"(?<!\w)(?:{kind})\s+này(?!\w)", re.IGNORECASE)
    self_num = (re.compile(rf"(?<!\w)(?:{kind.translate(_D_STROKE)})\s+số\s+{_number_pattern(official_number)}(?!\w)",
                           re.IGNORECASE) if official_number and normalize(official_number) else None)
    found: list[str] = []
    for node in nodes:
        if node.get("level") != "dieu" or node["char_end"] <= node["char_start"]:
            continue
        start, end = node["char_start"], node["char_end"]
        pos = start
        for piece in _SENTENCE_CUT.split(masked[start:end]):
            p_start = masked.find(piece, pos, end)
            p_end = p_start + len(piece)
            pos = p_end
            clause = piece
            if label := _LABEL_START.match(clause):
                p_start += label.end()
                clause = clause[label.end():]
            norm = join_numbers(normalize(clause))
            has_self = bool(self_nay.search(norm) or (self_num and self_num.search(norm.translate(_D_STROKE))))
            if has_self and read_effective_date(clause) is not None:
                return None  # the text also states a numeric effective date for itself
            if from_signing_date(clause, doc_type=doc_type, official_number=official_number):
                if trimmed := _trim_quote(text[p_start:p_end]):
                    found.append(trimmed)
    return found[0] if found else None
