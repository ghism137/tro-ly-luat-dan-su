"""B4/B5 checks for `reschedule_missing` and `reschedules` relations (spec 001 FR-036, spec 002 FR-016 ý 16)."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

from intake.b4_items import item
from intake.b4_merge import walk
from intake.b4_repeal import _place, _resolver, mask, outline
from intake.b4_repeal_text import _PAPER, EXCEPT, KIND, read, triggers
from intake.b4_reschedule_dates import resched_dates, reschedules_failure
from intake.b4_retro_resched import EXAMPLE_RE
from intake.evidence import _ANY_NUMBER
from intake.locators import overlaps
from intake.structure.amending import quote_spans

RESCHEDULE = "reschedule_missing"
_RESCHED_ACT = r"(?:kéo\s+dài|gia\s+hạn|lùi|hoãn|dời|điều\s+chỉnh|rút\s+ngắn|thay\s+đổi|sửa\s+đổi)"
_AGENCY = (
    r"(?:Chính\s+phủ|Thủ\s+tướng(?:\s+Chính\s+phủ)?|Quốc\s+hội|Ủy\s+ban(?:\s+thường\s+vụ\s+Quốc\s+hội)?"
    r"|Bộ\s+trưởng|Hội\s+đồng\s+nhân\s+dân|Ủy\s+ban\s+nhân\s+dân|(?:cơ\s+quan|người)\s+có\s+thẩm\s+quyền)"
)
_AUTH_GRANT = re.compile(
    rf"\b(?:trường\s+hợp|nếu)\b[^;.]*?\b(?:quyết\s+định|{_RESCHED_ACT})\b"
    rf"|\b(?:có\s+quyền|được\s+quyền|thẩm\s+quyền|có\s+thể|được\s+phép|giao\s+chính\s+phủ"
    rf"|quy\s+định(?:\s+chi\s+tiết)?(?:\s+về)?\s+việc|xem\s+xét)\b[^;.]*?\b{_RESCHED_ACT}\b"
    rf"|(?<!của\s)\b{_AGENCY}[^,;.]*?\b(?:được|có\s+thể|quyết\s+định|quy\s+định|xem\s+xét)\b"
    rf"[^;.]*?\b{_RESCHED_ACT}\b",
    re.I,
)
_TARGET_NOUN = (
    r"(?:thời\s+(?:điểm|hạn|gian)|ngày|việc)\s*"
    r"(?:(?:có\s+)?hiệu\s+lực(?:\s+thi\s+hành)?|áp\s+dụng|thực\s+hiện|thi\s+hành)"
    r"|hiệu\s+lực(?:\s+thi\s+hành)?"
)
_ACTIVE_VERB = r"(?:điều\s+chỉnh|thay\s+đổi|lùi|hoãn|dời|gia\s+hạn|kéo\s+dài|rút\s+ngắn)"
_AMEND_EFF = r"sửa\s+đổi\s+(?:thời\s+(?:điểm|hạn|gian)|ngày)\s*(?:có\s+)?hiệu\s+lực(?:\s+thi\s+hành)?"
_RESCHED_CUE = re.compile(
    rf"(?:{_ACTIVE_VERB})\s+(?:{_TARGET_NOUN})|{_AMEND_EFF}"
    rf"|(?:{_TARGET_NOUN})[^;.]*?\b(?:được|bị)\s+(?:{_ACTIVE_VERB}|sửa\s+đổi)\b",
    re.I,
)
_CONT_CUE = re.compile(
    r"(?:(?:được\s+)?tiếp\s+tục\s+(?:được\s+)?(?:áp\s+dụng|thực\s+hiện|thi\s+hành)|tiếp\s+tục\s+có\s+hiệu\s+lực)",
    re.I,
)
_RESCHED_TITLE = re.compile(
    r"(?:sửa\s+đổi|bổ\s+sung)[^;.]*?\b(?:điều|khoản)\b[^;.]*?\bhiệu\s+lực(?:\s+thi\s+hành)?\b", re.I)
_AMEND_OPEN = re.compile(r"(?:sửa\s+đổi|bổ\s+sung)[^;.]*?như\s+sau\s*:", re.I)
_QUOTE_SELF_EFF = re.compile(
    rf"(?:{KIND.pattern}|(?<!\w)(?i:điều|khoản|văn\s+bản))\s+này\s+"
    r"(?:có\s+hiệu\s+lực|hết\s+hiệu\s+lực|được\s+(?:áp\s+dụng|gia\s+hạn|kéo\s+dài))", re.I)
_PREAMBLE_DATED = re.compile(r"^\s*(?:kể\s+)?từ\s+ngày\s+[^,;]*?(?<!hết\s)\bcó\s+hiệu\s+lực\s*,\s*", re.I)
_DATED_SUB = re.compile(
    r"\b(?:từ|trước|sau)\s+(?:ngày|khi|thời\s+điểm)\s+[^,;]*?(?<!hết\s)\bcó\s+hiệu\s+lực"
    r"|\b(?:khi|nếu)\b[^;.]*?\bthì\b", re.I)
_SUSPEND = re.compile(r"(?:ngưng|ngừng|đình\s+chỉ)\s+(?:việc\s+)?(?:hiệu\s+lực|thi\s+hành|áp\s+dụng)", re.I)
_SHOWN = 300


@dataclass
class _ReschedClaim:
    doc_id: str
    number: str
    place: str
    start: int
    end: int
    dates: set[str] = field(default_factory=set)


def _flat(masked: str, span: tuple[int, int]) -> str:
    return " ".join(masked[span[0]:span[1]].split())


def _quote_body(text: str, start: int, end: int) -> str:
    """If a replacement quote `“...”` opens in `[start, end]` or right after `end`, return its inner text."""
    for a, b in quote_spans(text)[0]:
        if a >= start and (a < end or not text[end:a].strip()):
            return text[a + 1:b - 1]
    return ""


def _paper_in_resched(seg: str, match: re.Match[str]) -> bool:
    """True when the subject or object of `match` is a permit, certificate, or contract rather than a text."""
    if _PAPER.match(seg.lstrip()):
        return True
    before = seg[:match.start()]
    if "," in before and _PAPER.match(before.rsplit(",", 1)[1].lstrip()):
        return True
    num = _ANY_NUMBER.search(match[0])
    head = match[0][:num.start()] if num else match[0]
    if _PAPER.search(head):
        return True
    num_after = _ANY_NUMBER.search(seg, match.end())
    tail = seg[match.end():num_after.start()] if num_after else seg[match.end():]
    return bool(re.match(rf"\s*(?:của|đối\s+với)?\s*{_PAPER.pattern}", tail))


def _resched_match(seg: str, has_end_date: bool) -> re.Match[str] | None:
    if _DATED_SUB.search(_PREAMBLE_DATED.sub("", seg)) or _PAPER.match(seg.lstrip()):
        return None
    match = _RESCHED_CUE.search(seg) or _RESCHED_TITLE.search(seg)
    if not match and has_end_date:
        match = _CONT_CUE.search(seg)
    if not match or _paper_in_resched(seg, match):
        return None
    if triggers(seg) and (exc := EXCEPT.search(seg)) and exc.start() < match.start():
        return None
    return match


def _lead_resched_dates(lead: str) -> tuple[bool, set[str]]:
    if (not lead.rstrip(" §”\"").endswith(":") or EXAMPLE_RE.match(lead)
            or _AUTH_GRANT.search(lead) or _SUSPEND.search(lead)):
        return False, set()
    s_d, e_d, _ = resched_dates(lead, None)
    match = _resched_match(lead, bool(e_d))
    if not match:
        return False, set()
    exc = list(EXCEPT.finditer(lead))
    if exc and exc[-1].start() > match.end():
        return False, set()
    return True, {d.isoformat() for d in (s_d | e_d)}


def _scan_resched_claims(text: str, nodes: list[dict], own: set[str], resolve) -> list[_ReschedClaim]:
    masked = mask(text)
    claims: list[_ReschedClaim] = []
    for art in (n for n in walk(nodes) if n.get("level") == "dieu"):
        art_docs: dict[str, str] = {}
        above: list[tuple[float, tuple[int, int]]] = []
        skip_example = False
        for level, spans, leading in outline(masked, art["char_start"], art["char_end"]):
            above = [entry for entry in above if entry[0] < level]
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
            lead_info = [_lead_resched_dates(_flat(masked, s)) for _, s in above]
            lead_dates = next((d for ok, d in reversed(lead_info) if ok), set())
            has_lead = any(ok for ok, _ in lead_info)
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
                            s_d, e_d, _ = resched_dates(qbody, None)
                            dates = {d.isoformat() for d in (s_d | e_d)}
                            claims.append(_ReschedClaim(doc, num, _place(span[0], nodes), span[0], span[1], dates))
                    continue
                for seg in sentence.split(";"):
                    s_d, e_d, _ = resched_dates(seg, None)
                    dates = {d.isoformat() for d in (s_d | e_d)}
                    match = _resched_match(seg, bool(e_d or (has_lead and lead_dates)))
                    under_lead = (has_lead and not match and not triggers(seg) and not _SUSPEND.search(seg)
                                  and not _PAPER.match(seg.lstrip())
                                  and not _DATED_SUB.search(_PREAMBLE_DATED.sub("", seg)))
                    if not match and not under_lead:
                        continue
                    roles = ("target", "kept") if match and match.re is _CONT_CUE else ("target",)
                    found = [(doc, m.number) for m in read(seg) if m.role in roles
                             and (doc := resolve(m.number)) and doc not in own]
                    for doc, num in found:
                        claims.append(_ReschedClaim(
                            doc, num, _place(span[0], nodes), span[0], span[1], dates or lead_dates))
            if leading:
                above.append((level, spans[-1]))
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
    """Document-level relation checks: repeals, reschedules, guidance, and VBHN footnote/body/original checks."""
    from ingestion.v2_guidance import b4_guidance_affected
    from intake.b4_body_amend import vbhn_extra_items
    from intake.b4_guidance import guidance_items
    from intake.b4_lapsed import lapsed_items
    from intake.b4_repeal import repeal_items

    all_cats = (*inputs.catalog_rows, inputs.catalog_row)
    combined = [*relations, *stored]
    out = repeal_items(inputs.text, context.nodes, context.files.text_name, combined, doc_id=context.doc_id,
                       original=context.original, consolidated=context.is_vbhn, catalog_rows=all_cats)
    out += reschedule_items(inputs.text, context.nodes, context.files.text_name, combined, doc_id=context.doc_id,
                            original=context.original, consolidated=context.is_vbhn, catalog_rows=all_cats)
    out += guidance_items(inputs, context, combined, merged_meta)
    out += b4_guidance_affected(inputs, relations, stored, context.manifest, merged_meta, inputs.store)
    out += lapsed_items(inputs, relations, stored, context.manifest, merged_meta)
    if context.is_vbhn:
        out += vbhn_extra_items(inputs.text, inputs.structure, context.files.text_name, relations, stored,
                                inputs.approved_relations, doc_id=context.doc_id, original=context.original,
                                catalog_rows=all_cats, merged_meta=merged_meta, manifest=context.manifest)
    return out
