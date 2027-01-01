"""B4/B5 checks for guiding texts and reviewer decisions (spec 001 FR-036, FR-037; spec 002 FR-041)."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping

from intake.b4_expiry_dates import end_date_matches, scan_effect_dates
from intake.b4_guidance_refs import article_of, law_citations, load_law_nodes
from intake.b4_items import WARN, item
from intake.b4_repeal import mask, outline
from intake.b4_repeal_text import KIND
from intake.catalog import row_doc_id
from intake.evidence import _ANY_NUMBER, _number_pattern, join_numbers, normalize, read_effective_date
from intake.locators import overlaps

GUIDES_MISSING = "guides_missing"
GUIDES_UNLISTED = "guides_unlisted"
GUIDANCE_AFFECTED = "guidance_affected"
_EXEMPT_ROLES = frozenset({"hieu_luc", "chuyen_tiep", "trach_nhiem"})

_GUIDE_CUE = re.compile(
    r"(?<!không\s)(?<!chưa\s)(?:quy\s+định\s+chi\s+tiết"
    r"|(?<!người\s)(?<!cán\sbộ\s)hướng\s+dẫn(?!\s+viên\b(?!\s+chức))(?:\s+(?:thi\s+hành|thực\s+hiện|áp\s+dụng))?)",
    re.I,
)
_TITLE_AMEND = re.compile(
    rf"^\s*(?:(?:{KIND.pattern}|Văn\s+bản\s+hợp\s+nhất)\s+)?(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)\b", re.I,
)
_PREAMBLE_STOP = re.compile(r"^\s*(?:căn\s+cứ|theo\s+đề\s+nghị|xét\s+đề\s+nghị)\b", re.I)
_SELF_REF = re.compile(rf"(?:{KIND.pattern}|(?<!\w)(?i:văn\s+bản))\s+này(?!\w)")
_SELF_UNIT = re.compile(r"(?<!\w)(?i:điều|khoản|điểm|chương|mục|phần|phụ\s+lục)\s+này(?!\w)")
_PASSIVE = re.compile(r"(?<!\w)(?:được|đều\s+được)\s+$", re.I)
_AT_SELF = re.compile(rf"(?:tại|trong|ở|bởi)\s+(?:{KIND.pattern}|(?<!\w)(?i:văn\s+bản))\s+này(?!\w)")
_OTHER_DOC = re.compile(rf"(?:{KIND.pattern})(?!\s+này(?!\w))|{_ANY_NUMBER.pattern}")
_OTHER_AGENCY = re.compile(
    r"(?:chính\s+phủ|thủ\s+tướng|quốc\s+hội|ủy\s+ban|bộ\s+trưởng|hội\s+đồng|cơ\s+quan)\s*$", re.I)
_NEGATION = re.compile(r"(?<!\w)(?:không|chưa|ngừng|chấm\s+dứt)\s+$", re.I)
_HEX16 = re.compile(r"^[0-9a-f]{16}$")


def _title_lines(text: str, nodes: list[dict]) -> str:
    mo_dau = [n for n in nodes if n.get("level") == "mo-dau"]
    if not mo_dau:
        return ""
    lines = []
    for raw in text[mo_dau[0]["char_start"]:mo_dau[0]["char_end"]].splitlines():
        line = normalize(raw)
        if _PREAMBLE_STOP.match(line):
            break
        lines.append(line)
    return " ".join(lines)


def _has_other_doc(segment: str, own_num: str | None) -> bool:
    for m in _OTHER_DOC.finditer(segment):
        token = m[0]
        if own_num and re.fullmatch(_number_pattern(own_num), join_numbers(token), re.I):
            continue
        if _SELF_REF.match(segment[m.start():]) or _SELF_UNIT.match(segment[m.start():]):
            continue
        return True
    return False


def _is_guiding_title(title: str, own_num: str | None) -> bool:
    norm = join_numbers(normalize(title))
    if not norm or _TITLE_AMEND.match(norm):
        return False
    return any(not _NEGATION.search(norm[:m.start()]) and _has_other_doc(norm[m.end():], own_num)
               for m in _GUIDE_CUE.finditer(norm))


def _clause_guides(clause: str, leads: list[str], own_num: str | None) -> bool:
    norm = join_numbers(normalize(clause))
    lead_active = any(_GUIDE_CUE.search(l) and _SELF_REF.search(l) for l in leads)
    lead_passive = any(_GUIDE_CUE.search(l) and _AT_SELF.search(l) for l in leads)
    if (lead_active or lead_passive) and _has_other_doc(norm, own_num) and not _NEGATION.search(norm):
        return True
    for m in _GUIDE_CUE.finditer(norm):
        before, after = norm[:m.start()], norm[m.end():]
        if _NEGATION.search(before):
            continue
        if _PASSIVE.search(before):
            if (_AT_SELF.search(after) or (own_num and re.search(_number_pattern(own_num), after))) and _has_other_doc(
                    before, own_num):
                return True
            continue
        if _OTHER_AGENCY.search(before.strip()):
            continue
        has_self = bool(_SELF_REF.search(before) or (own_num and re.search(_number_pattern(own_num), before)))
        if not has_self:
            continue
        if _has_other_doc(after, own_num):
            return True
    return False


def self_identifies_guiding(text: str, nodes: list[dict], merged_meta: Mapping) -> bool:
    """True when the title or scope article states that this text regulates/guides another text in detail."""
    own_num = merged_meta.get("official_number")
    title = merged_meta.get("official_title") or _title_lines(text, nodes)
    if title and _is_guiding_title(title, own_num):
        return True
    articles = [n for n in nodes if n.get("level") == "dieu"]
    scope = [n for n in articles if "phạm vi" in (n.get("title") or "").casefold()]
    if not scope and articles and not (set(articles[0].get("provision_roles") or ()) & _EXEMPT_ROLES):
        scope = [articles[0]]
    masked = mask(text)
    for art in scope:
        above: list[tuple[float, str]] = []
        for level, spans, leads in outline(masked, art["char_start"], art["char_end"]):
            above = [entry for entry in above if entry[0] < level]
            for span in spans:
                sentence = " ".join(masked[span[0]:span[1]].split())
                for clause in sentence.split(";"):
                    if _clause_guides(clause, [s for _, s in above], own_num):
                        return True
            if leads:
                above.append((level, " ".join(masked[spans[-1][0]:spans[-1][1]].split())))
    return False


def _resolves_failure(res: object, approved: Iterable[Mapping]) -> str | None:
    if not isinstance(res, Mapping) or set(res) != {"change", "from"}:
        return "resolves phải gồm change và from"
    change, day = res.get("change"), res.get("from")
    if change is not None and (not isinstance(change, str) or not _HEX16.fullmatch(change)):
        return "resolves.change phải là relation_id 16 ký tự hex hoặc null"
    try:
        dt.date.fromisoformat(day or "")
    except ValueError:
        return "resolves.from không phải ngày có thật"
    if change is not None:
        hit = next((r for r in approved if r.get("relation_id") == change), None)
        if hit and hit.get("effective_from") and hit["effective_from"] != day:
            return f"resolves.from ({day}) khác ngày hiệu lực của thay đổi {change} ({hit['effective_from']})"
    return None


def guidance_relation_failure(row: Mapping, today: dt.date, approved: Iterable[Mapping], by_person: bool, *,
                              source_number: str | None, source_from: str | None,
                              human_link: bool) -> tuple[str, str] | None:
    """Validate `ends_guidance`, `continues`, and `unaffected_by` (spec 001 FR-037, spec 002 FR-041)."""
    row_type = row["type"]
    is_decision = row_type in ("ends_guidance", "continues") or "unaffected_by" in row
    if not is_decision:
        return None
    if not by_person:
        return "value_mismatch", "Máy không được tự ghi ends_guidance, continues hay unaffected_by; chỉ người duyệt ghi"
    if row_type in ("ends_guidance", "continues") and row["provenance"].get("method") == "agent":
        return "schema", "Quyết định của người duyệt không được ghi method = agent"
    if "unaffected_by" in row:
        for entry in row["unaffected_by"]:
            if why := _resolves_failure(entry.get("resolves"), approved):
                return "value_mismatch", why
            if not isinstance(entry.get("note"), str) or not entry["note"].strip():
                return "schema", "unaffected_by.note không được trống"
            try:
                checked = dt.date.fromisoformat(entry.get("checked_at") or "")
            except ValueError:
                return "value_mismatch", "unaffected_by.checked_at không phải ngày có thật"
            if checked > today:
                return "value_mismatch", "unaffected_by.checked_at sau ngày kiểm"
        return None
    if why := _resolves_failure(row.get("resolves"), approved):
        return "value_mismatch", why
    quote = row["provenance"]["evidence"]
    if row_type == "ends_guidance":
        try:
            eff_from = dt.date.fromisoformat(row["effective_from"])
        except (TypeError, ValueError):
            return "value_mismatch", "effective_from không phải ngày có thật"
        if row["effective_from"] != row["resolves"]["from"]:
            return "value_mismatch", "effective_from của ends_guidance phải bằng resolves.from"
        day = read_effective_date(quote, source_number) if source_number else read_effective_date(quote)
        if day is not None and day != eff_from:
            return "value_mismatch", "effective_from khác ngày hiệu lực ghi trong câu trích"
        return None
    # continues
    starts, ends, bad = scan_effect_dates(quote)
    if bad:
        return "value_mismatch", "Câu trích chứa ngày không có thật"
    eff_from = None
    if row["effective_from"] is not None:
        try:
            eff_from = dt.date.fromisoformat(row["effective_from"])
        except ValueError:
            return "value_mismatch", "effective_from không phải ngày có thật"
        day = read_effective_date(quote, source_number) if source_number else read_effective_date(quote)
        if starts:
            if len(starts) != 1 or next(iter(starts)) != eff_from:
                return "value_mismatch", "effective_from khác ngày bắt đầu ghi trong câu trích"
        elif day is not None:
            if day != eff_from:
                return "value_mismatch", "effective_from khác ngày hiệu lực ghi trong câu trích"
        elif not human_link and source_from is not None and source_from != row["effective_from"]:
            return "value_mismatch", "effective_from khác valid_from của văn bản source"
    eff_to = row.get("effective_to")
    if eff_to is None:
        return ("value_mismatch", "Câu trích có ngày kết thúc nhưng effective_to đang trống") if ends else None
    try:
        end_day = dt.date.fromisoformat(eff_to)
    except ValueError:
        return "value_mismatch", "effective_to không phải ngày có thật"
    if eff_from is not None and end_day < eff_from:
        return "value_mismatch", "effective_to trước effective_from"
    if ends:
        if len(ends) != 1 or next(iter(ends)) != end_day:
            return "value_mismatch", "effective_to không khớp ngày kết thúc trong câu trích"
    elif starts or not end_date_matches(eff_to, quote):
        return "value_mismatch", "effective_to không khớp ngày kết thúc trong câu trích"
    return None


def check_guidance_relation(row: Mapping, context, by_person: bool, number: str | None,
                            source_from: str | None, human_link: bool) -> tuple[str, str] | None:
    """Context-taking wrapper around `guidance_relation_failure` for `b4_relations`."""
    return guidance_relation_failure(row, context.today, context.approved_relations, by_person,
                                     source_number=number, source_from=source_from, human_link=human_link)


def guidance_items(inputs, context, relations: Iterable[Mapping], merged_meta: Mapping) -> list[dict]:
    """Emit `guides_missing` (or `checklist` for catalog role) and `guides_unlisted` per guided law."""
    own = {context.doc_id, context.original} - {None} if context.is_vbhn else {context.doc_id}
    guides_rels = [r for r in relations if r.get("type") == "guides" and r.get("source_doc_id") in own]
    if not guides_rels:
        if self_identifies_guiding(inputs.text, context.nodes, merged_meta):
            return [item(GUIDES_MISSING, "guides", "Văn bản tự ghi là quy định chi tiết hoặc hướng dẫn văn bản khác "
                         "nhưng chưa có quan hệ guides nào. Thêm bằng add_relations, hoặc drop kèm note",
                         kind="document")]
        if normalize(inputs.catalog_row.get("role") or "").strip() == "Hướng dẫn":
            return [item("checklist", "guides", "Danh mục ghi role = Hướng dẫn nhưng văn bản chưa có quan hệ guides "
                         "nào: kiểm xem có hướng dẫn văn bản khác không", severity=WARN, kind="document")]
        return []
    candidates = [n for n in context.nodes if n.get("level") == "dieu"
                  and not (set(n.get("provision_roles") or ()) & _EXEMPT_ROLES)]
    known = {row_doc_id(r) for r in (*inputs.catalog_rows, inputs.catalog_row) if row_doc_id(r)}
    known |= {r["doc_id"] for r in context.manifest if r.get("doc_id")}
    by_law: dict[str, list[Mapping]] = {}
    for rel in guides_rels:
        by_law.setdefault(rel["target_doc_id"], []).append(rel)
    out = []
    for law_id in sorted(by_law):
        law_guides = by_law[law_id]
        if not any(r.get("target_locator") is None for r in law_guides):
            continue
        law_nodes = load_law_nodes(inputs.store, context.manifest, law_id)
        citations = law_citations(inputs.text, context.nodes, doc_id=context.doc_id,
                                  known_doc_ids=known, law_id=law_id, law_nodes=law_nodes,
                                  named_laws=context.named_laws)
        unlisted, missed, unk_divs = [], {}, {}
        for art in candidates:
            loc = art["locator"]
            art_guides = [r for r in law_guides if r.get("source_locator") and r.get("target_locator")
                          and overlaps(r["source_locator"], loc)]
            covered = {article_of(r["target_locator"]) for r in art_guides}
            cited, divs = citations.get(loc, (set(), []))
            missing = sorted(cited - covered)
            if missing:
                missed[loc] = missing
            if divs:
                unk_divs[loc] = divs
            if not art_guides and not missing and not divs:
                unlisted.append(loc)
        if not (unlisted or missed or unk_divs):
            continue
        parts = []
        if missed:
            parts.append("Điều có dẫn luật mà B3 chưa ghi: "
                         + ", ".join(f"{k} (thiếu {', '.join(v)})" for k, v in sorted(missed.items())))
        if unk_divs:
            parts.append(f"Điều dẫn Chương/Mục khi kho chưa có cấu trúc của {law_id} để tách Điều, "
                         "người duyệt tự ghi: "
                         + ", ".join(f"{k} ({'; '.join(v)})" for k, v in sorted(unk_divs.items())))
        if unlisted:
            parts.append("Điều chưa có dòng guides: " + ", ".join(unlisted))
        law_num = context.numbers.get(law_id) or law_id
        detail = (f"Văn bản hướng dẫn {law_num} không liệt kê Điều: {'; '.join(parts)}. "
                  "Thêm quan hệ guides cho từng cặp Điều hoặc accept kèm note không rỗng")
        value = {"unlisted": unlisted, "missed": missed, "unknown_divisions": unk_divs}
        out.append(item(GUIDES_UNLISTED, f"guides|{law_id}", detail, kind="document", value=value))
    return out
