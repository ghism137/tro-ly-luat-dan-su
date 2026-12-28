"""Fields that follow a rule, read by code from `text.md` (spec 002 FR-014, data-model §3).

    extract_fields(text, excluded_ranges, doc_type, file_name) -> (fields, issues)

Each value carries the quote that proves it (`method = file_text`). A value that cannot be proved, or two different
candidates, leaves the field out for B3 and a person: nothing is guessed (spec 001 FR-015).
"""

from __future__ import annotations

import re

from intake.b2_head import DATE, MARKS, MOTTO, NATION, NUMBER_LEAD, letterhead
from intake.b2_signers import read_signers
from intake.b4_values import Files, check_value
from intake.evidence import read_date
from intake.structure.appendix import _ISSUERS, _SPELLING
from intake.structure.common import Line, split_lines
from intake.structure.tail import _OFFICE

_CERTIFIED = "XÁC THỰC VĂN BẢN HỢP NHẤT"
_BEFORE_CERTIFIED = 6  # the date and number of a certification may stand just above its title
_NUMBER = re.compile(r"\d+[a-z]?(?:/\d{4})?/[^\W\d_](?:[\w-]*\w)?")
_BROKEN = re.compile(r"[-/](?![-_])|\s+[-/]\s*(?![-_\s])")  # the number goes on after the match
_RULE = re.compile(r"[-–—_*=]{2,}|\*")
_NOISE = re.compile(r"CÔNG BÁO|PHẦN VĂN BẢN|^[\W\d_]*$")
_NUMBER_WORD = re.compile(r"(?<!\w)[Ss]ố\s*:")
_OFFICE_AFTER = re.compile(rf"(?:(?:KT|TM|TL|TUQ|Q)\.|(?:{_OFFICE})(?!\w))")
# A digitally signed PDF keeps the number or the day out of its text layer.
_BLANK_NUMBER = re.compile(r"\s*/[\w/-]+")
_BLANK_DATE = re.compile(r",\s*ngày[\s._…]*(?:tháng|\d{1,2}\s+tháng[\s._…]*năm)")


def extract_fields(text: str, excluded: list[dict], doc_type: str, file_name: str) -> tuple[dict, list[dict]]:
    """`excluded`: `excluded_ranges` of the parsed text. Returns (`fields` of structure.json, issues)."""
    lines = split_lines(text)
    head = letterhead(lines)
    issues: list[dict] = []
    fields: dict[str, dict] = {}

    files = Files(file_name, text)

    def keep(name: str, value: object, quote: str) -> None:
        """Written only when it passes the very check B4 applies to it (research R7)."""
        provenance = {"method": "file_text", "evidence": quote, "evidence_file": file_name}
        if not 5 <= len(quote) <= 500 or check_value(name, value, provenance, files, method="file_text"):
            issues.append({"code": "field_unproven", "detail": f"{name}: câu trích không chứng được giá trị"})
            return
        fields[name] = {"value": value, "provenance": provenance}

    consolidated = doc_type == "vbhn"
    certified = _certified(lines, excluded) if consolidated else []
    numbers, broken, blank = [], False, False
    for area in (_plain(text, head), _certified_area(certified)):
        found, bad = _numbers(area)
        numbers += [(v, q) for v, q in found if not consolidated or "/VBHN-" in v]
        broken = broken or bad
        blank = blank or any((empty := _BLANK_NUMBER.match(area, lead.end()))
                             and (not consolidated or "/VBHN" in empty[0]) for lead in NUMBER_LEAD.finditer(area))
    if broken:
        issues.append({"code": "number_unreadable", "detail": "official_number: số hiệu bị ngắt hoặc tách rời"})
    elif len({v for v, _ in numbers}) > 1:
        issues.append({"code": "field_ambiguous", "detail": "official_number: nhiều số hiệu khác nhau"})
    elif numbers:
        keep("official_number", *numbers[0])
    elif blank:
        issues.append({"code": "field_blank_in_text", "detail": "official_number: file để trống số hiệu"})

    # A consolidated text is dated and issued by its certification; the head counts only with the VBHN number on it.
    own_head = not consolidated or any("/VBHN-" in v for v, _ in _numbers(_plain(text, head))[0])
    dated = (head if own_head else [], certified)
    dates = [found for area in dated for found in _dates(area)] + _certification_dates(certified)
    if len({v for v, _ in dates}) > 1:
        issues.append({"code": "field_ambiguous", "detail": "issued_date: nhiều ngày khác nhau"})
    elif dates:
        keep("issued_date", *dates[0])
    elif any(_BLANK_DATE.search(_plain(text, area)) for area in dated):
        issues.append({"code": "field_blank_in_text", "detail": "issued_date: file để trống ngày hoặc tháng"})

    # The certification may name no agency: the letterhead that carries the VBHN number then does.
    top = _issuer(text, head) if own_head else None
    certifier = (_issuer(text, certified) or _certifier(certified)) if certified else None
    if top and certifier and _spelled(top[0]) != _spelled(certifier[0]):
        issues.append({"code": "field_ambiguous", "detail": "issuer: phần đầu và khối xác thực nêu hai cơ quan"})
    elif certifier or top:
        keep("issuer", *(certifier or top))

    signed = [line for line in lines if any(r["reason"] in ("noi_nhan", "chu_ky")
              and r["char_start"] <= line.start < r["char_end"] for r in excluded)]
    if consolidated:  # only who certified the consolidated text
        at = next((i for i, line in enumerate(signed) if _CERTIFIED in line.text), len(signed))
        signed = signed[at:]
    signers = read_signers(text, signed)
    if signers:
        keep("signers", *signers)
    return fields, issues


def _certified(lines: list[Line], excluded: list[dict]) -> list[Line]:
    """Lines of the certification block of a consolidated text, up to the end of the signature."""
    ranges = [r for r in excluded if r["reason"] in ("noi_nhan", "chu_ky")]
    inside = [i for i, line in enumerate(lines) if _CERTIFIED in line.text
              and any(r["char_start"] <= line.start < r["char_end"] for r in ranges)]
    if not inside:
        return []
    end = max(r["char_end"] for r in ranges)
    return [line for line in lines[max(inside[-1] - _BEFORE_CERTIFIED, 0):] if line.start < end]


def _plain(text: str, lines: list[Line]) -> str:
    return MARKS.sub("", text[lines[0].start:lines[-1].end]) if lines else ""


def _certified_area(lines: list[Line]) -> str:
    """The certification block, one cell per line. A table cell joins its paragraphs, so "Số:" that follows the agency
    name in capitals starts a line of its own."""
    out = []
    for segment in (s for line in lines for s in _segments(line)):
        word = _NUMBER_WORD.search(segment)
        if word and not any(c.islower() for c in segment[:word.start()]):
            out.append(segment[:word.start()])
            segment = segment[word.start():]
        out.append(segment)
    return "\n".join(out)


def _numbers(area: str) -> tuple[list[tuple[str, str]], bool]:
    """`(number, quote)` of each "Số: …" of the area, and whether one of them is cut apart."""
    found, broken = [], False
    for lead in NUMBER_LEAD.finditer(area):
        number = _NUMBER.match(area, lead.end())
        if not number:
            broken = broken or bool(re.match(r"\d+[a-z]?\s*/", area[lead.end():]))
        elif _BROKEN.match(area, number.end()):
            broken = True
        else:
            found.append((number[0], area[lead.start():number.end()].strip()))
    return found, broken


def _segments(line: Line) -> list[str]:
    """Cells of a table row, else the whole line; footnote marks removed."""
    cells = line.text.strip("|").split("|") if line.text.startswith("|") else [line.text]
    return [MARKS.sub("", cell).strip() for cell in cells]


def _dates(lines: list[Line]) -> list[tuple[str, str]]:
    """`(ISO date, quote)` of each "Nơi, ngày … tháng … năm …" that ends its line or cell."""
    out = []
    for segment in (s for line in lines for s in _segments(line)):
        for lead in NUMBER_LEAD.finditer(segment):
            number = _NUMBER.match(segment, lead.end())
            if number:
                segment = segment[number.end():]
        for pattern in (NATION, MOTTO, _RULE):  # one cell may hold the national title above the date
            segment = pattern.sub("\n", segment)
        match = DATE.fullmatch(segment.strip(" \n\t-–—_*."))
        if match and (date := _place_date(match)):
            out.append(date)
    return out


def _certification_dates(lines: list[Line]) -> list[tuple[str, str]]:
    """The date between the certification title and the office of the signer, all joined in one cell."""
    out = []
    for segment in (s for line in lines for s in _segments(line)):
        _, title, after = segment.partition(_CERTIFIED)
        after = after.lstrip(" \t-–—_*.")
        match = DATE.match(after) if title else None
        if match and _OFFICE_AFTER.match(after[match.end():].lstrip(" \t-–—_*.")) and (date := _place_date(match)):
            out.append(date)
    return out


def _place_date(match: re.Match[str]) -> tuple[str, str] | None:
    date = read_date(match[0]) if match[1][0].isupper() and len(match[1].split()) <= 5 else None
    return (date.isoformat(), match[0]) if date else None


def _spelled(name: str) -> str:
    for old, new in _SPELLING:
        name = name.replace(old, new)
    return " ".join(name.split())


def _issuer(text: str, lines: list[Line]) -> tuple[str, str] | None:
    """The agency name above or beside the national title. Only a known agency name is accepted: a block that holds
    anything else (two agencies of a joint text, a running header) is left to B3."""
    nation = next((i for i, line in enumerate(lines) if NATION.search(line.text)), None)
    if nation is None:
        return None
    motto = next((i for i in range(nation, min(nation + 4, len(lines))) if MOTTO.search(lines[i].text)), nation)
    split_title = not re.search(r"VIỆT\s+NAM", lines[nation].text)
    parts: list[tuple[str, Line]] = []
    for line in lines[:motto + 1]:
        for segment in _segments(line):
            segment = NUMBER_LEAD.split(segment)[0]
            for pattern in (NATION, MOTTO, DATE, _RULE):
                segment = pattern.sub("\n", segment)
            for piece in segment.split("\n"):
                piece = piece.strip(" .:")
                if split_title and piece.startswith("VIỆT NAM"):
                    piece, split_title = piece.removeprefix("VIỆT NAM").strip(), False
                if piece and not _NOISE.search(piece):
                    parts.append((piece, line))
    value = " ".join(piece for piece, _ in parts)
    if not parts or any(c.islower() for c in value) or _spelled(value) not in _ISSUERS:
        return None
    (first, top), (last, bottom) = parts[0], parts[-1]
    start, end = text.find(first, top.start, top.end), text.find(last, bottom.start, bottom.end)
    return (value, text[start:end + len(last)]) if start >= 0 and end >= 0 else None


def _certifier(lines: list[Line]) -> tuple[str, str] | None:
    """The agency of a certification block, which has no national title: the nearest line or cell above the
    certification title that holds a known agency name and nothing else (before its number)."""
    at = next(i for i in range(len(lines) - 1, -1, -1) if _CERTIFIED in lines[i].text)
    for line in reversed(lines[:at + 1]):
        for segment in _segments(line):
            name = _RULE.split(_NUMBER_WORD.split(segment)[0])[0].strip()
            if name and not any(c.islower() for c in name) and _spelled(name) in _ISSUERS:
                return name, name
    return None
