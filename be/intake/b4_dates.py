"""`effective_from` of a proposed relation against its quote or the source's own date (spec 002 FR-016)."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

from intake.b4_expiry_dates import read_period_start_date
from intake.evidence import (_AFTER_APPLY, _AFTER_EFFECT, _ANY_NUMBER, _D_STROKE, _DATE, _DOC_TYPE_NAMES,
                             _NOT_SUBJECT, _effect_dates, _number_pattern, from_signing_date, join_numbers,
                             normalize, read_effective_date)
from intake.locators import contains, depth
from intake.structure.amending import quote_spans

_FROM = re.compile(r"\btừ(?:\s+ngày)?\s*$", re.IGNORECASE)
_SAME_LEN = re.compile(r'\[\^[^\]\s]+\]|"[^"\n]*"')
_CLAUSE_CUT = re.compile(r"(?<=[.!?;])\s+")
_LABEL_START = re.compile(r"^(?:(?i:điều)\s+\d+[a-zđ]?\s*[.:]|\d+[a-zđ]?\.|[a-zđ]{1,2}\)|[-+–•])\s*")
_ARTICLE_LINE = re.compile(r"^(?i:điều)\s+\d+[a-zđ]?\s*[.:]")
_NEW_ITEM = re.compile(r"^(?:(?i:điều)\s+\d|\d+[a-zđ]?\.(?!\d)|[a-zđ]{1,2}\)|[-+–•]|[“\"§])")
_SENTENCE_END = re.compile(r"[.;:!?][§\s”\"]*$")
_UNFINISHED_TITLE = re.compile(r"(?:,|(?<!\w)(?i:của|và|hoặc|tại|theo|bởi|bằng|số|ngày|từ|đến|các))$")
_EXPIRY_LEAD = re.compile(r"\bhết\s+" + _AFTER_EFFECT.pattern, re.IGNORECASE)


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


def _paragraphs(masked: str, start: int, end: int) -> list[tuple[int, int]]:
    """Paragraph `[start, end)` spans in `masked[start:end]`; joins wrapped lines inside one paragraph."""
    out: list[list[int]] = []
    at, blank = start, True
    for raw in masked[start:end].split("\n"):
        body = raw.strip()
        if body:
            first = at + raw.index(body)
            last = first + len(body)
            if out and not blank:
                prev = masked[out[-1][0]:out[-1][1]]
                joins = (not _SENTENCE_END.search(prev) and not _NEW_ITEM.match(body)
                         and not (_ARTICLE_LINE.match(prev) and body[0].isupper()
                                  and not _UNFINISHED_TITLE.search(prev)))
                if joins:
                    out[-1][1] = last
                    at += len(raw) + 1
                    continue
            out.append([first, last])
            blank = False
        else:
            blank = True
        at += len(raw) + 1
    return [(a, b) for a, b in out]


def _clauses(masked: str, start: int, end: int):
    for p_start, p_end in _paragraphs(masked, start, end):
        at = p_start
        for cut in _CLAUSE_CUT.finditer(masked, p_start, p_end):
            yield at, cut.start()
            at = cut.end()
        if at < p_end:
            yield at, p_end


def _whole_mentions(norm: str, self_nay: re.Pattern[str], self_num: re.Pattern[str] | None) -> list[int]:
    ends = [m.end() for m in self_nay.finditer(norm) if not _NOT_SUBJECT.search(norm[:m.start()])]
    if self_num:
        plain = norm.translate(_D_STROKE)
        ends += [m.end() for m in self_num.finditer(plain) if not _NOT_SUBJECT.search(plain[:m.start()])]
    return ends


def _has_whole_numeric_date(clause: str, self_nay: re.Pattern[str], self_num: re.Pattern[str] | None) -> bool:
    if read_effective_date(clause) is None and read_period_start_date(clause) is None:
        return False
    norm = join_numbers(normalize(clause))
    ends = _whole_mentions(norm, self_nay, self_num)
    if not ends:
        return False
    for match in _DATE.finditer(norm):
        before = norm[:match.start()]
        if not any(lead.search(before) for lead in (_AFTER_EFFECT, _AFTER_APPLY)) or _EXPIRY_LEAD.search(before):
            continue
        if any(end <= match.start() and not _ANY_NUMBER.search(norm[end:match.start()]) for end in ends):
            return True
    return False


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
        for p_start, p_end in _clauses(masked, node["char_start"], node["char_end"]):
            clause = masked[p_start:p_end]
            if label := _LABEL_START.match(clause):
                p_start += label.end()
                clause = clause[label.end():]
            if _has_whole_numeric_date(clause, self_nay, self_num):
                return None  # the text also states a numeric effective date for itself
            if from_signing_date(clause, doc_type=doc_type, official_number=official_number):
                if trimmed := _trim_quote(text[p_start:p_end]):
                    found.append(trimmed)
    return found[0] if found else None
