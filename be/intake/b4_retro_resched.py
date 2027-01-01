"""B4/B5 checks for `retroactive_missing` and `retroactive` metadata (spec 001 FR-035, spec 002 FR-016 ý 15)."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Collection, Mapping

from intake.b4_items import item, proof_extra
from intake.b4_repeal_text import _PAPER
from intake.b4_values import Files, check_value, has_outer_space
from intake.evidence import _ANY_NUMBER, _DATE, _date_of, join_numbers, normalize

RETROACTIVE = "retroactive_missing"
EXAMPLE_RE = re.compile(r"^\s*ví\s+dụ(?:\s+\d+)?\s*:", re.I)
_RETRO_VERB = re.compile(
    r"(?:(?:được\s+)?(?:áp\s+dụng|thực\s+hiện|thi\s+hành|hưởng|tính\s+hưởng|chi\s+trả)"
    r"|(?:có\s+)?hiệu\s+lực\s+(?:trở\s+về\s+trước|hồi\s+tố))", re.I)
_PAST_PREFIX = re.compile(r"(?<!\w)(?:đã|không)\s+$", re.I)
_FROM_LEAD = re.compile(r"(?:kể\s+)?từ(?:\s+ngày)?\s*$|vào\s+ngày\s*$", re.I)
_BAD_RETRO_LEAD = re.compile(
    r"(?:hết\s+hiệu\s+lực|đã\s+(?:có\s+hiệu\s+lực|ban\s+hành|ký)|(?<!phụ\s)(?<!trợ\s)(?<!\w)cấp(?!\w)"
    r"|nộp|giao\s+kết|làm\s+việc|tham\s+gia|đóng|phát\s+sinh|xảy\s+ra|kết\s+hôn|ly\s+hôn)[^,;.]*$", re.I)
_OTHER_DOC_DATE = re.compile(
    r"^\s*\(?\s*(?:(?:đã\s+)?(?:ban\s+hành|ký|thông\s+qua|có\s+hiệu\s+lực(?:\s+thi\s+hành)?)"
    r"(?:\s+(?:(?:kể\s+)?từ|vào))?(?:\s+ngày)?|(?:vào\s+)?ngày)\s*$", re.I)
_FRONTED_DATE = re.compile(r"^\s*(?:kể\s+)?từ(?:\s+ngày)?\s*$", re.I)
_SHOWN = 300


def _is_past_verb(text: str, verb: re.Match[str]) -> bool:
    if "trở về trước" in verb[0].casefold() or "hồi tố" in verb[0].casefold():
        return False
    return bool(_PAST_PREFIX.search(text[:verb.start()]))


def _fold(text: str) -> str:
    return normalize(text).casefold()


def _flat(masked: str, span: tuple[int, int]) -> str:
    return " ".join(masked[span[0]:span[1]].split())


def retroactive_failure(entry: Mapping, files: Files, tree: Collection[str], *, method: str,
                        valid_from: str | None = None, check_tree: bool = True) -> tuple[str, str] | None:
    """Validate one `retroactive` entry against its quote, structure, and `valid_from` (FR-035)."""
    locs, applies = entry.get("locators"), entry.get("applies_from")
    cond, proof = entry.get("condition"), entry.get("provenance")
    if has_outer_space(locs) or has_outer_space(applies) or has_outer_space(cond):
        return "schema", "Giá trị có khoảng trắng hoặc xuống dòng ở đầu, cuối"
    if failure := check_value("", applies, proof, files, method=method):
        return failure
    try:
        app_day = dt.date.fromisoformat(applies)
    except (TypeError, ValueError):
        return "value_mismatch", "applies_from không phải ngày có thật"
    if cond is not None:
        if not isinstance(cond, str) or not cond.strip():
            return "schema", "Điều kiện (condition) không được trống"
        if _fold(cond) not in _fold(proof["evidence"]):
            return "value_mismatch", "Điều kiện (condition) phải chép nguyên văn từ câu trích"
    if check_tree and locs is not None:
        if missing := [loc for loc in locs if loc not in tree]:
            return "value_mismatch", "Văn bản không có vị trí: " + ", ".join(missing)
    text = join_numbers(normalize(proof["evidence"]))
    from_dates: set[dt.date] = set()
    all_dates: set[dt.date] = set()
    verbs = [v for v in _RETRO_VERB.finditer(text) if not _is_past_verb(text, v)]
    for match in _DATE.finditer(text):
        day = _date_of(match)
        if day is None:
            return "value_mismatch", "Câu trích chứa ngày không có thật"
        all_dates.add(day)
        before = text[:match.start()]
        prev_verbs = [v for v in verbs if v.start() < match.start()]
        check_span = text[prev_verbs[-1].end():match.start()] if prev_verbs else before
        if _FROM_LEAD.search(before) and not _BAD_RETRO_LEAD.search(check_span):
            from_dates.add(day)
    matched = app_day in from_dates if from_dates else (len(all_dates) == 1 and app_day in all_dates)
    if not matched:
        return "value_mismatch", "applies_from không khớp ngày áp dụng trong câu trích"
    if valid_from is not None:
        try:
            vf_day = dt.date.fromisoformat(valid_from)
        except ValueError:
            return None
        if app_day >= vf_day:
            return "value_mismatch", "applies_from phải sớm hơn valid_from của văn bản"
    return None


def check_retroactive_vs_valid_from(out) -> list[dict]:
    """Drop `retroactive` entries whose `applies_from` is not earlier than `out.meta['valid_from']`."""
    entries = out.meta.get("retroactive")
    vf_str = out.meta.get("valid_from")
    if not entries or not vf_str:
        return []
    try:
        vf_day = dt.date.fromisoformat(vf_str)
    except ValueError:
        return []
    kept, items = [], []
    for i, entry in enumerate(entries):
        if dt.date.fromisoformat(entry["applies_from"]) >= vf_day:
            items.append(item("value_mismatch", f"retroactive[{i}]",
                              "applies_from phải sớm hơn valid_from của văn bản",
                              **proof_extra(entry, entry.get("provenance"))))
        else:
            kept.append(entry)
    if kept:
        out.meta["retroactive"] = kept
    else:
        out.meta.pop("retroactive", None)
    return items


def _retro_dates_in_clause(clause: str, vf: dt.date, *, lead_retro: bool = False) -> set[dt.date]:
    if EXAMPLE_RE.match(clause) or _PAPER.match(clause.lstrip()):
        return set()
    text = join_numbers(clause)
    verbs = [v for v in _RETRO_VERB.finditer(text) if not _is_past_verb(text, v)]
    if not verbs and not lead_retro:
        return set()
    found: set[dt.date] = set()
    for match in _DATE.finditer(text):
        day = _date_of(match)
        if day is None or day >= vf:
            continue
        before = text[:match.start()]
        if not _FROM_LEAD.search(before):
            continue
        nums = [n for n in _ANY_NUMBER.finditer(before)]
        if nums and _OTHER_DOC_DATE.search(before[nums[-1].end():]):
            continue
        prev_verbs = [v for v in verbs if v.start() < match.start()]
        if prev_verbs:
            if not _BAD_RETRO_LEAD.search(text[prev_verbs[-1].end():match.start()]):
                found.add(day)
        elif lead_retro:
            if (not _BAD_RETRO_LEAD.search(before)
                    and not any(_is_past_verb(text, v) for v in _RETRO_VERB.finditer(before))):
                found.add(day)
        elif _FRONTED_DATE.match(before) and verbs:
            found.add(day)
    return found


def _lead_retro(lead: str) -> bool:
    if EXAMPLE_RE.match(lead) or _PAPER.match(lead.lstrip()) or not lead.rstrip(" §”\"").endswith(":"):
        return False
    verbs = [v for v in _RETRO_VERB.finditer(lead) if not _is_past_verb(lead, v)]
    return bool(verbs) and not _BAD_RETRO_LEAD.search(lead[verbs[-1].end():])


def retroactive_items(text: str, nodes: list[dict], meta: Mapping, source_url: str | None = None) -> list[dict]:
    """`retroactive_missing` in `hieu_luc`, `chuyen_tiep`, and the last 3 Điều (FR-016 ý 15, data-model §4)."""
    from intake.b4_merge import walk
    from intake.b4_repeal import _place, mask, outline

    vf_str = meta.get("valid_from")
    if not vf_str:
        return []
    try:
        vf = dt.date.fromisoformat(vf_str)
    except ValueError:
        return []
    articles = sorted((n for n in walk(nodes) if n.get("level") == "dieu"), key=lambda n: n["char_start"])
    last_three = {id(n) for n in articles[-3:]}
    target = [n for n in articles if id(n) in last_three
              or set(n.get("provision_roles") or ()) & {"hieu_luc", "chuyen_tiep"}]
    settled = {entry["applies_from"] for entry in meta.get("retroactive") or () if entry.get("applies_from")}
    masked = mask(text)
    by_place: dict[str, tuple[set[str], list[str]]] = {}
    for art in target:
        above: list[tuple[float, tuple[int, int]]] = []
        skip_example = False
        for level, spans, leads in outline(masked, art["char_start"], art["char_end"]):
            above = [entry for entry in above if entry[0] < level]
            para = _flat(masked, (spans[0][0], spans[-1][1])) if spans else ""
            if EXAMPLE_RE.match(para):
                skip_example = True
                continue
            if level == 0.5 and skip_example:
                skip_example = False
            if skip_example:
                continue
            lead_spans = [s for _, s in above if _lead_retro(_flat(masked, s))]
            lead_retro = bool(lead_spans)
            for span in spans:
                sentence = _flat(masked, span)
                if EXAMPLE_RE.match(sentence):
                    continue
                dates = set()
                for clause in sentence.split(";"):
                    dates |= _retro_dates_in_clause(clause, vf, lead_retro=lead_retro)
                unsettled = {d.isoformat() for d in dates if d.isoformat() not in settled}
                if unsettled:
                    place = _place(span[0], nodes)
                    has_own_verb = any(not _is_past_verb(sentence, v) for v in _RETRO_VERB.finditer(sentence))
                    used_spans = [span] if has_own_verb or not lead_retro else [lead_spans[-1], span]
                    raw = " ".join(" ".join(text[a:b] for a, b in sorted(used_spans)).split())
                    d_set, s_list = by_place.setdefault(place, (set(), []))
                    d_set |= unsettled
                    s_list.append(raw)
            if leads:
                above.append((level, spans[-1]))
    out = []
    for place, (dates, sentences) in by_place.items():
        shown = " | ".join(f"“{s}”" for s in dict.fromkeys(sentences))
        if len(shown) > _SHOWN:
            shown = shown[:_SHOWN] + "…"
        out.append(item(
            RETROACTIVE, place,
            f"Câu cho áp dụng trở về trước (ngày {', '.join(sorted(dates))} sớm hơn valid_from = {vf_str}): {shown}. "
            f"Ghi bằng override tại key {place} (locators, applies_from, condition, provenance), hoặc drop kèm note; "
            "không accept được", kind="document", source_url=source_url,
        ))
    return out
