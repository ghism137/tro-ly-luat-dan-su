"""B4/B5 checks for `reschedule_missing` and `reschedules` relations (spec 001 FR-036, spec 002 FR-016 ý 16)."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from intake.b4_items import item
from intake.b4_merge import walk
from intake.b4_repeal import _place, _resolver, mask, outline
from intake.b4_repeal_text import _PAPER, KIND, read
from intake.b4_retro_resched import EXAMPLE_RE
from intake.evidence import _DATE, _date_of, join_numbers, normalize, read_effective_date
from intake.locators import overlaps
from intake.structure.amending import quote_spans

RESCHEDULE = "reschedule_missing"
_AUTH_GRANT = re.compile(
    r"\b(?:trường\s+hợp|nếu)\b[^;.]*?\b(?:quyết\s+định|kéo\s+dài|gia\s+hạn|lùi|hoãn|điều\s+chỉnh|rút\s+ngắn)\b"
    r"|\b(?:có\s+quyền|được\s+quyền|thẩm\s+quyền|có\s+thể|được\s+phép|giao\s+chính\s+phủ"
    r"|quy\s+định(?:\s+việc)?|xem\s+xét|đề\s+nghị|trình)\b"
    r"[^;.]*?\b(?:kéo\s+dài|gia\s+hạn|lùi|hoãn|điều\s+chỉnh|rút\s+ngắn)\b", re.I)
_RESCHED_CUE = re.compile(
    r"(?:điều\s+chỉnh|thay\s+đổi|sửa\s+đổi|lùi|hoãn|dời)\s+(?:thời\s+(?:điểm|hạn|gian)|ngày)?\s*(?:có\s+)?hiệu\s+lực"
    r"|(?:gia\s+hạn|kéo\s+dài|rút\s+ngắn)\s+(?:thời\s+(?:hạn|gian)\s+"
    r"(?:có\s+hiệu\s+lực|áp\s+dụng|thực\s+hiện|thi\s+hành)|hiệu\s+lực(?:\s+thi\s+hành)?)"
    r"|(?:tiếp\s+tục\s+(?:được\s+)?(?:áp\s+dụng|thực\s+hiện)"
    r"|(?<!hết\s)có\s+hiệu\s+lực(?:\s+thi\s+hành)?\s+(?:kể\s+từ|từ|đến(?:\s+hết)?)\s+ngày)", re.I)
_RESCHED_TITLE = re.compile(
    r"(?:sửa\s+đổi|bổ\s+sung)[^;.]*?\b(?:điều|khoản)\b[^;.]*?\bhiệu\s+lực(?:\s+thi\s+hành)?\b", re.I)
_AMEND_OPEN = re.compile(r"(?:sửa\s+đổi|bổ\s+sung)[^;.]*?như\s+sau\s*:", re.I)
_QUOTE_SELF_EFF = re.compile(
    rf"(?:{KIND.pattern}|(?<!\w)(?i:điều|khoản|văn\s+bản))\s+này\s+"
    r"(?:có\s+hiệu\s+lực|hết\s+hiệu\s+lực|được\s+(?:áp\s+dụng|gia\s+hạn|kéo\s+dài))", re.I)
_NEW_START = re.compile(
    r"(?:(?:sang|thành|thay\s+bằng|là)(?:\s+ngày)?|lùi[^,;.]*?(?:đến|sang|tới|về)(?:\s+ngày)?)"
    r"\s*$|(?<!hết\s)(?:có\s+hiệu\s+lực(?:\s+thi\s+hành)?|bắt\s+đầu\s+(?:có\s+hiệu\s+lực|áp\s+dụng))"
    r"(?:\s+(?:kể|từ))?(?:\s+ngày)?\s*$", re.I)
_NEW_END = re.compile(r"(?:cho\s+)?đến(?:\s+hết)?(?:\s+ngày)?\s*$", re.I)
_END_BEFORE = re.compile(
    r"(?:đến\s+trước|hết\s+hiệu\s+lực(?:\s+một\s+phần)?[^;.]*?(?:kể\s+)?từ)(?:\s+ngày)?\s*$", re.I)
_LUI_EFF = re.compile(r"(?:lùi|hoãn|dời|điều\s+chỉnh|thay\s+đổi|sửa\s+đổi)[^;.]*?hiệu\s+lực", re.I)
_TO_SANG = re.compile(r"^\s*(?:sang|thành)\b", re.I)
_TO_UNTIL = re.compile(r"^\s*(?:cho\s+)?đến\b", re.I)
_DATED_SUB = re.compile(
    r"\b(?:từ|trước|sau)\s+(?:ngày|khi|thời\s+điểm)\s+[^,;]*?(?<!hết\s)\bcó\s+hiệu\s+lực"
    r"|\b(?:khi|nếu)\b[^;.]*?\bthì\b", re.I)
_SHOWN = 300


def _flat(masked: str, span: tuple[int, int]) -> str:
    return " ".join(masked[span[0]:span[1]].split())


def _resched_dates(quote: str, source_number: str | None) -> tuple[set[dt.date], set[dt.date], bool]:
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
    starts, ends, bad = _resched_dates(quote, source_number)
    if bad:
        return "Câu trích chứa ngày không có thật"
    if nvf_day is not None and (nvf_day not in starts or len(starts) != 1):
        return "new_valid_from không khớp ngày hiệu lực mới trong câu trích"
    if nvt_day is not None and (nvt_day not in ends or len(ends) != 1):
        return "new_valid_to không khớp ngày kết thúc mới trong câu trích"
    return None


@dataclass
class _ReschedClaim:
    doc_id: str
    number: str
    place: str
    start: int
    end: int
    dates: set[str] = field(default_factory=set)


def _quote_body(text: str, start: int, end: int) -> str:
    """If a replacement quote `“...”` opens in `[start, end]` or right after `end`, return its inner text."""
    for a, b in quote_spans(text)[0]:
        if a >= start and (a < end or not text[end:a].strip()):
            return text[a + 1:b - 1]
    return ""


def _scan_resched_claims(text: str, nodes: list[dict], own: set[str], resolve) -> list[_ReschedClaim]:
    masked = mask(text)
    claims: list[_ReschedClaim] = []
    for art in (n for n in walk(nodes) if n.get("level") == "dieu"):
        art_docs: dict[str, str] = {}
        skip_example = False
        for level, spans, leading in outline(masked, art["char_start"], art["char_end"]):
            if level == 0.5 and skip_example:
                skip_example = False
            para = _flat(masked, (spans[0][0], spans[-1][1])) if spans else ""
            if EXAMPLE_RE.match(para):
                skip_example = True
                continue
            if skip_example:
                continue
            if level <= 0:
                art_docs = {}
            for span in spans:
                sentence = _flat(masked, span)
                if EXAMPLE_RE.match(sentence) or _AUTH_GRANT.search(sentence) or _PAPER.match(sentence):
                    continue
                if _AMEND_OPEN.search(sentence):
                    docs_here = {doc: m.number for m in read(sentence) if m.role == "target"
                                 and (doc := resolve(m.number)) and doc not in own}
                    if level <= 0 and leading:
                        art_docs = docs_here
                    qbody = _quote_body(text, span[0], span[1])
                    if qbody and not EXAMPLE_RE.search(qbody) and _QUOTE_SELF_EFF.search(qbody):
                        for doc, num in (docs_here or art_docs).items():
                            s_d, e_d, _ = _resched_dates(qbody, None)
                            dates = {d.isoformat() for d in (s_d | e_d)}
                            claims.append(_ReschedClaim(doc, num, _place(span[0], nodes), span[0], span[1], dates))
                    continue
                for seg in sentence.split(";"):
                    if _DATED_SUB.search(seg) or _PAPER.match(seg.lstrip()):
                        continue
                    if not (_RESCHED_CUE.search(seg) or _RESCHED_TITLE.search(seg)):
                        continue
                    found = [(doc, m.number) for m in read(seg) if m.role == "target"
                             and (doc := resolve(m.number)) and doc not in own]
                    for doc, num in found:
                        s_d, e_d, _ = _resched_dates(seg, None)
                        dates = {d.isoformat() for d in (s_d | e_d)}
                        claims.append(_ReschedClaim(doc, num, _place(span[0], nodes), span[0], span[1], dates))
    return claims


def reschedule_items(text: str, nodes: list[dict], file_name: str, relations: Iterable[Mapping], *, doc_id: str,
                     original: str | None, consolidated: bool, catalog_rows: Iterable[Mapping]) -> list[dict]:
    """`reschedule_missing` when a sentence changes another document's effective dates without `reschedules`."""
    source = original if consolidated else doc_id
    own = {doc_id, original} - {None}
    usable = [r for r in relations if r["type"] == "reschedules" and r["source_doc_id"] == source]
    claims = _scan_resched_claims(text, nodes, own, _resolver(catalog_rows))
    used: set[int] = set()
    open_: dict[str, list[_ReschedClaim]] = {}
    for claim in claims:
        matched = None
        for idx, rel in enumerate(usable):
            if idx in used or rel["target_doc_id"] != claim.doc_id:
                continue
            src_loc = rel.get("source_locator")
            if src_loc and not overlaps(src_loc, claim.place):
                continue
            if claim.dates and not ({rel.get("new_valid_from"), rel.get("new_valid_to")} & claim.dates):
                continue
            matched = idx
            break
        if matched is not None:
            used.add(matched)
        else:
            open_.setdefault(f"{claim.place}|{claim.doc_id}", []).append(claim)
    out = []
    for key, grouped in open_.items():
        claim = grouped[0]
        sentence = " ".join(text[claim.start:claim.end].split())
        shown = sentence if len(sentence) <= _SHOWN else sentence[:_SHOWN] + "…"
        out.append(item(
            RESCHEDULE, key,
            f"Câu “{shown}” đổi ngày hiệu lực của {claim.number} nhưng chưa có quan hệ reschedules tương ứng. "
            "Thêm bằng add_relations (new_valid_from/new_valid_to; effective_from là ngày quyết định có hiệu lực), "
            "hoặc drop kèm note; không accept được",
            kind="document", evidence=text[claim.start:claim.end], evidence_file=file_name,
        ))
    return out


def extra_document_items(inputs, context, relations: list[dict], stored: list[dict],
                         merged_meta: Mapping) -> list[dict]:
    """Document-level relation checks: repeals, reschedules, and VBHN footnote/body/original checks."""
    from intake.b4_body_amend import vbhn_extra_items
    from intake.b4_repeal import repeal_items

    all_cats = (*inputs.catalog_rows, inputs.catalog_row)
    combined = [*relations, *stored]
    out = repeal_items(inputs.text, context.nodes, context.files.text_name, combined, doc_id=context.doc_id,
                       original=context.original, consolidated=context.is_vbhn, catalog_rows=all_cats)
    out += reschedule_items(inputs.text, context.nodes, context.files.text_name, combined, doc_id=context.doc_id,
                            original=context.original, consolidated=context.is_vbhn, catalog_rows=all_cats)
    if context.is_vbhn:
        out += vbhn_extra_items(inputs.text, inputs.structure, context.files.text_name, relations, stored,
                                inputs.approved_relations, doc_id=context.doc_id, original=context.original,
                                catalog_rows=all_cats, merged_meta=merged_meta, manifest=context.manifest)
    return out

