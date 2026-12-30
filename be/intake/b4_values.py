"""Check one proposed value against its quote and the file the quote names (spec 001 FR-015, research R7).

`check_value` answers `None` when the value is proven, else `(code, detail)`: the caller drops the value. A value
this module has no rule for still needs a quote that stands in its file.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass, field

from intake.b4_items import WARN, item
from intake.check_catalog import NUMBER
from intake.evidence import (_ANY_NUMBER, _DATE, _date_of, contains_number, contains_quote, from_signing_date,
                             join_numbers, normalize, read_date, read_effective_date)
from intake.html_text import SourcePage
from intake.ids import doc_id_from_number
from intake.legal_sources import is_allowed_source
from intake.status_rules import _PAGE_STATUS

Failure = tuple[str, str] | None


@dataclass(frozen=True)
class Files:
    """The files a quote may name: the document (`text.md` under its file name) and the saved source pages.

    `notes`: the footnotes of the document, which B2 keeps apart from `text.md`. They are part of the same file.
    """

    text_name: str
    text: str
    pages: Mapping[str, SourcePage] = field(default_factory=dict)
    link_flagged: bool = False
    notes: tuple[str, ...] = ()

    def holds(self, name: str | None, quote: str) -> bool:
        """The quote stands in the named file: whole in `text.md` or whole in one footnote, never across two."""
        if name == self.text_name:
            return any(contains_quote(part, quote) for part in (self.text, *self.notes))
        return name in self.pages and contains_quote(self.pages[name].text, quote)


def has_outer_space(value: object) -> bool:
    """True when a string in `value` starts or ends with white space after NFC."""
    if isinstance(value, str):
        text = unicodedata.normalize("NFC", value)
        return text != text.strip()
    if isinstance(value, Mapping):
        return any(has_outer_space(v) for v in value.values())
    return isinstance(value, list) and any(has_outer_space(v) for v in value)


def _fold(text: str) -> str:
    return normalize(text).casefold()


def _quoted_doc_ids(quote: str) -> set[str]:
    found = set()
    for match in NUMBER.finditer(join_numbers(normalize(quote))):
        try:
            found.add(doc_id_from_number(match[0]))
        except ValueError:
            continue
    return found


def _end_date_matches(value: object, quote: str) -> bool:
    """`valid_to` is the last day in force; "kể từ ngày X" names the first day without effect."""
    day = read_date(quote)
    if day is None:
        return False
    if re.search(r"\btừ\s+ngày\b", normalize(quote), re.IGNORECASE):
        day -= dt.timedelta(days=1)
    return value == day.isoformat()


def _matches(name: str, value: object, quote: str, proof_file: str, files: Files, *,
             issued_date: str | None = None, doc_type: str | None = None,
             official_number: str | None = None) -> bool:
    if name == "official_number":
        return isinstance(value, str) and contains_number(quote, value)
    if name == "issued_date":
        day = read_date(quote)
        return day is not None and day.isoformat() == value
    if name == "valid_from":
        day = read_effective_date(quote)
        if day is not None:
            return day.isoformat() == value
        return bool(issued_date and from_signing_date(quote, doc_type=doc_type, official_number=official_number)
                    and value == issued_date)
    if name == "valid_to":
        return _end_date_matches(value, quote)
    if name in ("issuer", "official_title", "source_doc_id"):
        return isinstance(value, str) and bool(value) and _fold(value) in _fold(quote)
    if name == "signers":
        return (isinstance(value, list) and bool(value)
                and all(isinstance(v, str) and v and _fold(v) in _fold(quote) for v in value))
    if name in ("consolidates", "parent_doc_id"):
        return value in _quoted_doc_ids(quote)
    if name == "consolidated_through":
        return (isinstance(value, list) and bool(value) and all(isinstance(v, str) for v in value)
                and set(value) <= _quoted_doc_ids(quote))
    if name == "status":
        page = files.pages.get(proof_file)
        return (page is not None and page.status is not None and _fold(page.status) in _fold(quote)
                and _PAGE_STATUS.get(page.status.casefold()) == value)
    return True  # short_name, doc_type, is_consolidated: compared elsewhere, the quote only has to exist


def unlisted_numbers(meta: Mapping, provenance: Mapping) -> list[dict]:
    """A warning when the quote of `consolidated_through` names a text the list leaves out (FR-016); `consolidates`
    and the text itself are not expected in it."""
    listed, proof = meta.get("consolidated_through"), provenance.get("consolidated_through") or {}
    if not listed or not proof.get("evidence"):
        return []
    known = {*listed, meta.get("consolidates"), meta.get("doc_id"),
             *_quoted_doc_ids(meta.get("official_number") or "")}
    # Every `n/…` that looks like a number, also of a form `NUMBER` does not know.
    missing = [n for n in dict.fromkeys(_ANY_NUMBER.findall(join_numbers(normalize(proof["evidence"]))))
               if not (ids := _quoted_doc_ids(n)) or not ids <= known]
    if not missing:
        return []
    return [item("checklist", "consolidated_through|quote", "Câu trích của consolidated_through nêu số hiệu mà giá trị "
                 f"không có: {', '.join(missing)}. Nếu là văn bản đã gộp thì sửa consolidated_through",
                 severity=WARN, evidence=proof["evidence"], evidence_file=proof.get("evidence_file"))]


def check_value(name: str, value: object, provenance: Mapping | None, files: Files, *, method: str,
                issued_date: str | None = None, doc_type: str | None = None,
                official_number: str | None = None) -> Failure:
    """`method` is the only way this value may claim to have been read ("file_text" for B2, "agent" for B3)."""
    if has_outer_space(value):
        return "schema", "Giá trị có khoảng trắng hoặc xuống dòng ở đầu, cuối"
    if not provenance or not provenance.get("evidence") or not provenance.get("evidence_file"):
        return "evidence_not_found", "Giá trị không có câu trích hoặc không nêu file chứa câu trích"
    if provenance.get("method") != method:
        return "schema", f"Giá trị ở bước này chỉ được ghi method = {method}"
    link = provenance.get("source_url")
    if link is not None and not is_allowed_source(link, link_flagged=files.link_flagged):
        return "schema", "source_url trong provenance không thuộc nguồn chính thống"
    quote, proof_file = provenance["evidence"], provenance["evidence_file"]
    if not files.holds(proof_file, quote):
        return "evidence_not_found", "Câu trích không có trong file được nêu"
    if not _matches(name, value, quote, proof_file, files, issued_date=issued_date, doc_type=doc_type,
                    official_number=official_number):
        return "value_mismatch", "Giá trị không đọc ra được từ câu trích"
    return None


def _until_matches(until: str, quote: str) -> bool:
    try:
        target = dt.date.fromisoformat(until)
    except ValueError:
        return False
    norm = normalize(quote)
    part = re.search(r"\b(?:ngoại\s+)?trừ\b", norm, re.I)
    tail_from = part.start() if part else 0
    for match in _DATE.finditer(norm):
        day = _date_of(match)
        if day is None:
            continue
        before = norm[:match.start()]
        if re.search(r"(?:cho\s+)?đến(?:\s+hết)?(?:\s+ngày)?\s*$", before, re.I) and day == target:
            return True
        if match.start() >= tail_from:
            if (re.search(r"(?:trước|kể\s+từ|từ)(?:\s+ngày)?\s*$", before, re.I)
                    and day - dt.timedelta(days=1) == target):
                return True
            if day == target and not re.search(r"\b(?:trước|(?:kể\s+)?từ)(?:\s+ngày)?\s*$", before, re.I):
                return True
    return False


def exception_failure(entry: Mapping, files: Files, tree: Collection[str], *, method: str,
                      target_in_tree: bool = False) -> Failure:
    """Validate one item of `exceptions` or `expiry_exceptions` (spec 001 FR-033)."""
    cond, locs = entry.get("condition"), entry.get("locators")
    until, proof = entry.get("until"), entry.get("provenance")
    if has_outer_space(locs):
        return "schema", "Locator ngoại lệ có khoảng trắng ở đầu, cuối"
    if not isinstance(cond, str) or not cond.strip():
        return "schema", "Điều kiện ngoại lệ (condition) không được trống"
    if failure := check_value("", cond, proof, files, method=method):
        return failure
    if _fold(cond) not in _fold(proof["evidence"]):
        return "value_mismatch", "Điều kiện ngoại lệ (condition) phải chép nguyên văn từ câu trích"
    if locs is not None and target_in_tree:
        missing = [loc for loc in locs if loc not in tree]
        if missing:
            return "value_mismatch", "Văn bản không có vị trí ngoại lệ: " + ", ".join(missing)
    if until is not None and not _until_matches(until, proof["evidence"]):
        return "value_mismatch", "Ngày kết thúc ngoại lệ (until) không khớp câu trích"
    return None
