"""Date helpers for own-expiry periods, `effective_exceptions.valid_to`, and VBHN-original checks (FR-031, FR-016)."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Collection, Iterable, Mapping

from intake.b4_items import WARN, item
from intake.evidence import (_AFTER_APPLY, _AFTER_EFFECT, _DATE, _date_of, join_numbers, normalize, read_date,
                             read_effective_date)
from intake.ids import doc_id_from_number
from intake.locators import contains

OWN = "own_expiry_missing"
_END_UNTIL = re.compile(r"(?:cho\s+)?đến(?:\s+hết)?(?:\s+ngày)?\s*$", re.I)
_END_BEFORE = re.compile(
    r"(?:đến\s+trước|hết\s+hiệu\s+lực(?:\s+một\s+phần)?[^;.]*?(?:kể\s+)?từ)(?:\s+ngày)?\s*$", re.I)
# Read for `valid_to` only, of a text or of an `effective_exceptions` item (FR-016 ý 12, research R7).
_GONE_BEFORE = re.compile(
    r"(?:chấm\s+dứt|không\s+còn)\s+hiệu\s+lực(?:\s+thi\s+hành)?\s*,?\s*(?:kể\s+)?từ\s+ngày\s*$", re.I)
_END_YEAR = re.compile(r"đến\s+hết\s+năm\s+(\d{4})(?!\d)", re.I)
_START_LEAD = re.compile(
    r"(?:có\s+hiệu\s+lực(?:\s+thi\s+hành)?|thi\s+hành|áp\s+dụng|(?<=được\s)thực\s+hiện)"
    r"(?:\s+(?:kể|bắt\s+đầu))?(?:\s+từ|\s+vào)?(?:\s+ngày|\s*:)*\s*$", re.I)
_FROM_ONLY = re.compile(r"(?:^|[:,])\s*(?:kể\s+)?từ(?:\s+ngày)?\s*$", re.I)
_TO_UNTIL = re.compile(r"^\s*(?:,?\s*(?:cho\s+)?đến(?:\s+hết)?\s+(?:ngày\s+)?\d)")
_ENDS_LATER = re.compile(r"^[^;.]*\bhết\s+hiệu\s+lực\b", re.I)
_PERIOD_END = re.compile(r"(?:cho\s+)?đến(?:\s+hết|\s+trước)?\s+(?:ngày|khi)\b|hết\s+hiệu\s+lực", re.I)
_MINUS_ONE = re.compile(r"(?:trước|(?:kể\s+)?từ)(?:\s+ngày)?\s*$", re.I)
_EXPIRY_BEFORE = re.compile(r"hết\s+hiệu\s+lực[^;.]*$", re.I)


def scan_effect_dates(quote: str, own_end: bool = False) -> tuple[set[dt.date], set[dt.date], bool]:
    """Return `(start_dates, end_dates, has_bad_date)` from a period or expiry quote. `own_end`: the quote is that of
    a `valid_to`, which may also be "đến hết năm N", or "chấm dứt, không còn hiệu lực từ ngày X" (X - 1)."""
    text = join_numbers(normalize(quote))
    starts: set[dt.date] = set()
    ends: set[dt.date] = set()
    bad = False
    for match in _END_YEAR.finditer(text) if own_end else ():
        try:
            ends.add(dt.date(int(match[1]), 12, 31))
        except ValueError:
            bad = True
    for match in _DATE.finditer(text):
        day = _date_of(match)
        if day is None:
            bad = True
            continue
        before, after = text[:match.start()], text[match.end():]
        if _END_UNTIL.search(before):
            ends.add(day)
        elif (_END_BEFORE.search(before) or (own_end and _GONE_BEFORE.search(before))
              or (_MINUS_ONE.search(before) and _ENDS_LATER.search(after))):
            ends.add(day - dt.timedelta(days=1))
        elif ((_START_LEAD.search(before) or _AFTER_EFFECT.search(before) or _AFTER_APPLY.search(before))
              and not _EXPIRY_BEFORE.search(before)):
            starts.add(day)
        elif _FROM_ONLY.search(before) and _TO_UNTIL.match(after):
            starts.add(day)
    return starts, ends, bad


def read_period_start_date(quote: str) -> dt.date | None:
    """Start date when `quote` states a period (`từ ngày X đến hết ngày Y`), else `None`."""
    if not _PERIOD_END.search(normalize(quote)):
        return None
    starts, _, bad = scan_effect_dates(quote)
    return next(iter(starts)) if not bad and len(starts) == 1 else None


def end_date_matches(value: object, quote: str, own_end: bool = False) -> bool:
    """`valid_to` is the last day in force: `đến hết ngày X` = X, `hết hiệu lực kể từ ngày X` = X - 1. `own_end`:
    as in `scan_effect_dates`."""
    if not isinstance(value, str):
        return False
    try:
        target = dt.date.fromisoformat(value)
    except ValueError:
        return False
    starts, ends, bad = scan_effect_dates(quote, own_end)
    if bad:
        return False
    if ends:
        return len(ends) == 1 and next(iter(ends)) == target
    if starts:
        return False
    day = read_date(quote)
    if day is None:
        return False
    norm = normalize(quote)
    for match in _DATE.finditer(norm):
        if _date_of(match) == day and _MINUS_ONE.search(norm[:match.start()]):
            day -= dt.timedelta(days=1)
            break
    return day == target


def effective_exception_failure(entry: Mapping, files, tree: Collection[str], *, method: str,
                                meta_valid_from: str | None = None, check_tree: bool = True
                                ) -> tuple[str, str] | None:
    """Validate one `effective_exceptions` item, including optional `valid_to` (spec 001 FR-031)."""
    from intake.b4_values import check_value, has_outer_space

    locs, v_from, v_to = entry.get("locators"), entry.get("valid_from"), entry.get("valid_to")
    proof = entry.get("provenance")
    if has_outer_space(locs) or has_outer_space(v_from) or has_outer_space(v_to):
        return "schema", "Giá trị có khoảng trắng hoặc xuống dòng ở đầu, cuối"
    if failure := check_value("", v_from, proof, files, method=method):
        return failure
    try:
        start_day = dt.date.fromisoformat(v_from)
    except (TypeError, ValueError):
        return "value_mismatch", "valid_from không phải ngày có thật"
    if check_tree:
        missing = [loc for loc in locs or () if loc not in tree]
        if missing:
            return "value_mismatch", "Văn bản không có vị trí: " + ", ".join(missing)
    quote = proof["evidence"]
    starts, ends, bad = scan_effect_dates(quote, own_end=True)
    if bad:
        return "value_mismatch", "Câu trích chứa ngày không có thật"
    if starts:
        if len(starts) != 1 or next(iter(starts)) != start_day:
            return "value_mismatch", "valid_from khác ngày bắt đầu ghi trong câu trích"
    elif v_to is not None:
        if meta_valid_from is None or v_from != meta_valid_from:
            return "value_mismatch", "Câu trích không ghi ngày bắt đầu riêng, valid_from phải bằng ngày chung"
    else:
        read = read_effective_date(quote)
        if read is None or read != start_day:
            return "value_mismatch", "Ngày không đọc ra được từ câu trích"
    if v_to is None:
        if ends:
            return "value_mismatch", "Câu trích có ngày kết thúc nhưng valid_to đang trống"
        return None
    try:
        end_day = dt.date.fromisoformat(v_to)
    except (TypeError, ValueError):
        return "value_mismatch", "valid_to không phải ngày có thật"
    if end_day < start_day:
        return "value_mismatch", "valid_to trước valid_from"
    if ends:
        if len(ends) != 1 or next(iter(ends)) != end_day:
            return "value_mismatch", "valid_to khác ngày kết thúc ghi trong câu trích"
    elif not end_date_matches(v_to, quote, own_end=True):
        return "value_mismatch", "valid_to không khớp ngày kết thúc trong câu trích"
    return None


def numbered_own(number: str, own: Collection) -> bool:
    try:
        return doc_id_from_number("".join(number.split()).rstrip("-/")) in own
    except ValueError:
        return False


def excepted_targets(sentence: str, targets: set[str], except_re: re.Pattern[str]) -> set[str]:
    """Which `targets` the exception is about: those named after "trừ", else before it, else every one."""
    from intake.b4_values import _quoted_doc_ids

    out: set[str] = set()
    for part in sentence.split(";"):
        if not (found := except_re.search(part)):
            continue
        before, after = part[:found.start()], part[found.end():]
        if ":" in after:
            return targets
        out |= _quoted_doc_ids(after) & targets or _quoted_doc_ids(before) & targets or targets
    return out or targets


def build_own_items(whole: Mapping[str, list[str]], by_loc: Mapping[str, list[str]],
                    unplaced: Mapping[str, list[str]], meta: Mapping, source_url: str | None) -> list[dict]:
    """Build `own_expiry_missing` (whole doc and placed parts) and `checklist` (unplaced parts)."""
    out = part_expiry_items(by_loc, unplaced, meta, source_url)
    if whole and meta.get("valid_to") is None:
        listed = " | ".join(f"({p}) “{s}”" for p, ss in whole.items() for s in ss)
        out.append(item(
            OWN, "valid_to", f"Văn bản nói chính nó hết hiệu lực mà valid_to trống: {listed}. Điền valid_to (ngày cuối "
            "còn hiệu lực) bằng override kèm provenance, hoặc drop kèm note khi câu không nói vậy; không accept được",
            source_url=source_url))
    return out


def _read_end_date(sentence: str) -> dt.date | None:
    starts, ends, bad = scan_effect_dates(sentence, own_end=True)
    if bad:
        return None
    if ends:
        return next(iter(ends)) if len(ends) == 1 else None
    if starts:
        return None
    day = read_date(sentence)
    if day is None:
        return None
    norm = normalize(sentence)
    for match in _DATE.finditer(norm):
        if _date_of(match) == day and _MINUS_ONE.search(norm[:match.start()]):
            return day - dt.timedelta(days=1)
    return day


def _entry_settles_sentence(entry: Mapping, loc: str, sentence: str) -> bool:
    v_to = entry.get("valid_to")
    if v_to is None:
        return False
    locs = [p for p in entry.get("locators") or () if contains(p, loc)]
    if not locs:
        return False
    if any(contains(loc, p) for p in locs):  # exact position: its date was already checked elsewhere
        return True
    end_day = _read_end_date(sentence)
    if end_day is None:
        return True
    try:
        return dt.date.fromisoformat(v_to) <= end_day
    except ValueError:
        return False


def part_expiry_items(by_loc: Mapping[str, list[str]], unplaced: Mapping[str, list[str]], meta: Mapping,
                      source_url: str | None) -> list[dict]:
    """Emit `own_expiry_missing` (`effective_exceptions|{loc}`) for placed parts and `checklist` for unplaced."""
    exceptions = meta.get("effective_exceptions") or ()
    out = [item("checklist", f"own_expiry|{place}", "Văn bản ghi một phần của chính nó hết hiệu lực, valid_to không "
                f"ghi được: {' | '.join(f'“{s}”' for s in sentences)}. Cần xem", severity=WARN, kind="document")
           for place, sentences in unplaced.items()]
    for loc, sentences in by_loc.items():
        if all(any(_entry_settles_sentence(e, loc, s) for e in exceptions) for s in sentences):
            continue
        listed = " | ".join(f"“{s}”" for s in dict.fromkeys(sentences))
        out.append(item(
            OWN, f"effective_exceptions|{loc}",
            f"Vị trí {loc} của chính văn bản hết hiệu lực nhưng chưa có valid_to trong effective_exceptions: {listed}. "
            "Điền mục effective_exceptions có valid_to bằng override tại đúng key kèm provenance, hoặc drop kèm note; "
            "không accept được", source_url=source_url,
        ))
    return out


def vbhn_original_expiry_items(meta: Mapping, manifest: Iterable[Mapping], has_whole_expiry: bool) -> list[dict]:
    """In a VBHN, block if its body states whole-text expiry and the stored original lacks `valid_to` (FR-016)."""
    original = meta.get("consolidates")
    if not original or not has_whole_expiry:
        return []
    orig_row = next((r for r in manifest if r.get("doc_id") == original), None)
    if orig_row is not None and orig_row.get("valid_to") is None:
        return [item(
            OWN, f"valid_to|{original}",
            f"Câu ở thân VBHN nói về văn bản gốc ({original}) hết hiệu lực nhưng bản ghi của văn bản gốc trong kho "
            "thiếu valid_to. Cần duyệt lại văn bản gốc có valid_to, hoặc drop kèm note nếu câu không nói vậy",
            kind="document", source_url=orig_row.get("source_url"),
        )]
    return []


def extra_date_errors(record: Mapping) -> list[str]:
    """Date checks for T084a fields (`effective_exceptions.valid_to`, `retroactive.applies_from`)."""
    errors: list[str] = []
    vf = record.get("valid_from")
    for i, entry in enumerate(record.get("effective_exceptions") or ()):
        v_to = entry.get("valid_to")
        if v_to is not None:
            try:
                if dt.date.fromisoformat(v_to) < dt.date.fromisoformat(entry["valid_from"]):
                    errors.append(f"effective_exceptions[{i}].valid_to: trước valid_from")
            except ValueError:
                errors.append(f"effective_exceptions[{i}].valid_to: ngày không tồn tại")
    for i, entry in enumerate(record.get("retroactive") or ()):
        try:
            app = dt.date.fromisoformat(entry["applies_from"])
            if vf and app >= dt.date.fromisoformat(vf):
                errors.append(f"retroactive[{i}].applies_from: phải sớm hơn valid_from")
        except ValueError:
            errors.append(f"retroactive[{i}].applies_from: ngày không tồn tại")
    return errors
