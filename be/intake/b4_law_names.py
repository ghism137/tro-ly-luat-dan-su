"""Resolve guided laws cited only by name when all three FR-016 item 2 conditions hold (spec 002 T092a)."""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from intake.b4_values import _quoted_doc_ids
from intake.catalog import row_doc_id
from intake.evidence import _ANY_NUMBER, contains_number, normalize
from intake.ids import doc_type_from_number
from intake.structure.amending import quote_spans

_LAW_NUM = re.compile(r"^(\d+)/(\d{4})/QH\d+$", re.I)
_LAW_HEAD = re.compile(r"^(?:bộ\s+luật|luật)\s+\S", re.I)
_STRAIGHT_QUOTE = re.compile(r'"[^"\n]*"')
_FIRST_DIEU = re.compile(r"(?m)^\s*Điều\s+\d+")
_PREAMBLE_BREAK = re.compile(r"^(?:căn\s+cứ|theo\s+đề\s+nghị|xét\s+đề\s+nghị|số\s*:|điều\s+\d+)\b", re.I)
_BASIS_OPEN = re.compile(r"^căn\s+cứ\s+(?:vào\s+)?", re.I)
_BASIS_ITEM = re.compile(
    r"^\s*((?:bộ\s+luật|luật)\s+.+?),?\s+(?:ban\s+hành\s+)?ngày\s+"
    r"(?:(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})|(\d{1,2})/(\d{1,2})/(\d{4}))(?!\d)",
    re.I,
)
_BASIS_NEXT = re.compile(
    r"^\s*(?:,|và|(?:đã\s+)?được\s+sửa\s+đổi(?:,\s*bổ\s+sung)?(?:\s+một\s+số\s+điều)?\s+theo)\s+",
    re.I,
)
_EFFECT_TAIL = re.compile(
    r"(?:có\s+hiệu\s+lực(?:\s+thi\s+hành)?(?:\s+kể)?\s+từ|(?:thi\s+hành|áp\s+dụng)\s+(?:kể\s+)?từ|kể\s+từ)$",
    re.I,
)
_BO_OR_PHAP = re.compile(r"(?<!\w)(?:bộ|pháp)\s+$", re.I)
_AMENDING_TITLE_LEFT = re.compile(
    r"(?<!\w)(?:bộ\s+luật|luật|pháp\s+lệnh)\s+sửa\s+đổi(?:,\s*bổ\s+sung)?\s+"
    r"(?:một\s+số\s+điều\s+)?(?:của\s+)?(?:các\s+)?$",
    re.I,
)
_TAIL_PUNCT = re.compile(r"^\s*(?:$|[.,;:!?)\]}\x01”\"'\n]|[–—-](?:\s|$))")
_TAIL_DATE = re.compile(
    r"^,?\s*(?:ban\s+hành\s+)?ngày\s+"
    r"(?:(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})|(\d{1,2})/(\d{1,2})/(\d{4}))(?!\d)",
    re.I,
)
_TAIL_YEAR = re.compile(r"^\s+(?:năm\s+)?(\d{4})(?!\d)", re.I)
_TAIL_CONJ = re.compile(
    r"^\s+(?:và|hoặc)\s+(?:(?:các|những|một\s+số)\s+)?"
    r"(?:điều|khoản|điểm|chương|mục|tiểu\s+mục|phần|phụ\s+lục|bộ\s+luật|luật|pháp\s+lệnh"
    r"|nghị\s+định|thông\s+tư|nghị\s+quyết|quyết\s+định|văn\s+bản|quy\s+định|hướng\s+dẫn"
    r"|chính\s+sách|chế\s+độ)(?!\w)",
    re.I,
)
_TAIL_CLAUSE = re.compile(
    r"^\s+(?:về|thì|là|mà|được|bị|đã|sẽ|đang|cũng|vẫn|đều|chỉ|không|chưa|phải|cần"
    r"|quy\s+định|hướng\s+dẫn|áp\s+dụng|thực\s+hiện|thi\s+hành|ban\s+hành|giao"
    r"|có\s+(?:hiệu\s+lực|quy\s+định|liên\s+quan)|hết\s+hiệu\s+lực|tiếp\s+tục|bãi\s+bỏ|thay\s+thế"
    r"|gồm|bao\s+gồm|thuộc|đối\s+với|để|nhằm|bằng|bởi|do|khi|nếu|trường\s+hợp|trừ|như"
    r"|nêu\s+trên|đã\s+nêu|nói\s+trên|kể\s+từ"
    r"|tại\s+(?:các\s+|những\s+)?(?:điều|khoản|điểm|chương|mục|tiểu\s+mục|phần|phụ\s+lục"
    r"|bộ\s+luật|luật|nghị\s+định|thông\s+tư|quyết\s+định|nghị\s+quyết|văn\s+bản"
    r"|cơ\s+quan|đơn\s+vị|doanh\s+nghiệp|nơi)"
    r"|từ\s+(?:ngày|tháng|năm|điều|khoản|điểm)|đến\s+(?:ngày|hết|khi|điều|khoản|điểm)"
    r"|theo\s+(?:quy\s+định|hướng\s+dẫn|điều|khoản|điểm|chương|mục|nghị\s+định|thông\s+tư"
    r"|quyết\s+định|nghị\s+quyết))(?!\w)",
    re.I,
)
_OWNER_LEAD = re.compile(r"\s*(?:của\s+)?", re.I)


@dataclass(frozen=True)
class _CatLaw:
    doc_id: str
    official_number: str
    year: int
    key: str


@dataclass(frozen=True)
class NamedLaw:
    doc_id: str
    official_number: str
    key: str
    issue_date: dt.date
    pattern: re.Pattern[str]
    longer_patterns: tuple[re.Pattern[str], ...]


def _word_re(key: str) -> re.Pattern[str]:
    return re.compile(r"\s+".join(re.escape(w) for w in key.split()) + r"(?!\w)", re.I)


def _parse_match_date(match: re.Match[str], offset: int = 2) -> dt.date | None:
    groups = [g for g in match.groups()[offset - 1:] if g is not None]
    try:
        return dt.date(int(groups[2]), int(groups[1]), int(groups[0]))
    except ValueError:
        return None


def _extract_catalog_name(raw_title: str, number: str, year: int) -> str | None:
    title = normalize(raw_title)
    if not _LAW_HEAD.match(title):
        return None
    cleaned = re.sub(r"\([^)]*\)", " ", title)
    num_re = rf"(?:,?\s*(?<!\w)số\s*:?\s*)?(?<![\w/.\-]){re.escape(number)}(?![\w/.\-])"
    cleaned = normalize(re.sub(num_re, " ", cleaned, flags=re.I)).strip(" ,;:-–.")
    tail_date = (rf"(?:,?\s*(?:ban\s+hành\s+)?ngày\s+"
                 rf"(?:\d{{1,2}}\s+tháng\s+\d{{1,2}}\s+năm\s+{year}|\d{{1,2}}/\d{{1,2}}/{year})"
                 rf"|,?\s*(?:năm\s+)?{year})\s*$")
    cleaned = normalize(re.sub(tail_date, "", cleaned, flags=re.I)).strip(" ,;:-–.")
    if not _LAW_HEAD.match(cleaned) or _ANY_NUMBER.search(cleaned):
        return None
    return cleaned.casefold()


def _catalog_laws(catalog_rows: Iterable[Mapping]) -> tuple[dict[str, list[_CatLaw]], set[str]]:
    by_name: dict[str, list[_CatLaw]] = defaultdict(list)
    seen_ids: set[str] = set()
    for row in catalog_rows:
        doc_id = row_doc_id(row)
        num = normalize(row.get("official_number") or "")
        if not doc_id or doc_id in seen_ids or not num:
            continue
        if doc_type_from_number(num) is not None or normalize(row.get("role") or "") == "Hợp nhất":
            continue
        match = _LAW_NUM.fullmatch(num)
        if not match:
            continue
        seen_ids.add(doc_id)
        key = _extract_catalog_name(row.get("title") or "", num, int(match[2]))
        if key:
            by_name[key].append(_CatLaw(doc_id=doc_id, official_number=num, year=int(match[2]), key=key))
    return by_name, set(by_name)


def _preamble_slice(text: str, nodes: Sequence[Mapping]) -> str:
    nfc = unicodedata.normalize("NFC", text)
    starts = [n["char_start"] for n in nodes if n.get("level") == "dieu" and n.get("char_end", 0) > 0]
    if starts and unicodedata.normalize("NFC", text) == text:
        raw = nfc[:min(starts)]
    else:
        hit = _FIRST_DIEU.search(nfc)
        raw = nfc[:hit.start()] if hit else nfc
    chars = list(raw)
    for start, end in quote_spans(raw)[0]:
        chars[start:end] = ["\n" if c == "\n" else " " for c in chars[start:end]]
    return _STRAIGHT_QUOTE.sub(" ", "".join(chars))


def _basis_entries(preamble: str) -> tuple[dict[str, set[dt.date]], set[str]]:
    blocks: list[str] = []
    for raw_line in preamble.splitlines():
        line = normalize(raw_line)
        if not line:
            continue
        if _BASIS_OPEN.match(line):
            blocks.append(line)
        elif (blocks and not blocks[-1].endswith((";", ".")) and not _PREAMBLE_BREAK.match(line)
              and line != line.upper()):
            blocks[-1] = f"{blocks[-1]} {line}"
    found: dict[str, set[dt.date]] = defaultdict(set)
    bad: set[str] = set()
    for block in blocks:
        pieces = block.split(";")
        pieces[0] = _BASIS_OPEN.sub("", pieces[0], count=1)
        for piece in pieces:
            cur = piece.strip().rstrip(".")
            while match := _BASIS_ITEM.match(cur):
                raw_name = normalize(match[1]).strip(" ,;:-–.")
                key = raw_name.casefold()
                day = _parse_match_date(match, offset=2)
                if not _ANY_NUMBER.search(raw_name) and not _EFFECT_TAIL.search(raw_name):
                    if day is None:
                        bad.add(key)
                    else:
                        found[key].add(day)
                rest = cur[match.end():]
                conn = _BASIS_NEXT.match(rest)
                if not conn:
                    break
                cur = rest[conn.end():]
    return found, bad


def resolve_named_laws(text: str, nodes: Sequence[Mapping], catalog_rows: Iterable[Mapping],
                       notes: Iterable[str] = ()) -> dict[str, NamedLaw]:
    """Return `{law_name_key: NamedLaw}` for laws satisfying all three FR-016 item 2 conditions."""
    by_name, all_cat_keys = _catalog_laws(catalog_rows)
    if not by_name:
        return {}
    sources = (unicodedata.normalize("NFC", text), *(unicodedata.normalize("NFC", n) for n in notes))
    basis, bad_names = _basis_entries(_preamble_slice(text, nodes))
    all_keys = all_cat_keys | set(basis)
    resolved: dict[str, NamedLaw] = {}
    for bkey, dates in basis.items():
        if bkey in bad_names or len(dates) != 1:
            continue
        issue_date = next(iter(dates))
        candidates = by_name.get(bkey, [])
        if len(candidates) > 1:
            candidates = [c for c in candidates if c.year == issue_date.year]
        if len(candidates) != 1 or candidates[0].year != issue_date.year:
            continue
        chosen = candidates[0]
        if any(contains_number(src, chosen.official_number) or chosen.doc_id in _quoted_doc_ids(src)
               for src in sources):
            continue
        numbered_same = re.compile(r"\s+".join(re.escape(w) for w in bkey.split()) + r"\s+số\s*:?\s*\d+/", re.I)
        if any(numbered_same.search(normalize(src)) for src in sources):
            continue
        longer = tuple(_word_re(k) for k in sorted(all_keys) if len(k) > len(bkey) and k.startswith(bkey + " "))
        resolved[bkey] = NamedLaw(
            doc_id=chosen.doc_id, official_number=chosen.official_number, key=bkey,
            issue_date=issue_date, pattern=_word_re(bkey), longer_patterns=longer,
        )
    return resolved


def _complete_tail(tail: str, issue_date: dt.date) -> bool:
    if _TAIL_PUNCT.match(tail):
        return True
    if m_date := _TAIL_DATE.match(tail):
        day = _parse_match_date(m_date, offset=1)
        return day == issue_date
    if m_year := _TAIL_YEAR.match(tail):
        return int(m_year[1]) == issue_date.year and _complete_tail(tail[m_year.end():], issue_date)
    return bool(_TAIL_CONJ.match(tail) or _TAIL_CLAUSE.match(tail))


def _matches_at(text: str, start: int, law: NamedLaw) -> int | None:
    if start > 0 and (text[start - 1].isalnum() or text[start - 1] == "_"):
        return None
    before = text[:start]
    if law.key.startswith("luật ") and _BO_OR_PHAP.search(before):
        return None
    if _AMENDING_TITLE_LEFT.search(before):
        return None
    match = law.pattern.match(text, start)
    if not match or any(lp.match(text, start) for lp in law.longer_patterns):
        return None
    return match.end() if _complete_tail(text[match.end():], law.issue_date) else None


def quote_names_law(quote: str, target_doc_id: str, resolved: Mapping[str, NamedLaw]) -> bool:
    """True when `quote` names `target_doc_id` with its complete resolved law name."""
    laws = [law for law in resolved.values() if law.doc_id == target_doc_id]
    if not laws:
        return False
    norm = normalize(quote)
    for law in laws:
        for match in law.pattern.finditer(norm):
            if _matches_at(norm, match.start(), law) is not None:
                return True
    return False


def owner_named_law(text: str, pos: int, resolved: Mapping[str, NamedLaw]) -> str | None:
    """Return `doc_id` when `text[pos:]` starts with `[của] <complete resolved law name>`, else `None`."""
    if not resolved:
        return None
    lead = _OWNER_LEAD.match(text, pos)
    at = lead.end() if lead else pos
    for law in sorted(resolved.values(), key=lambda item: len(item.key), reverse=True):
        if _matches_at(text, at, law) is not None:
            return law.doc_id
    return None
