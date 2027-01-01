"""B4: suspension of effect, "ngưng hiệu lực" and the wordings that mean the same (spec 002 FR-016 ý 9,
data-model §4, spec 001 FR-029, FR-032).

It is temporary: a suspended text is neither expired nor in force. It is stored as a `suspends` relation in
`relations.jsonl`; when B3 records it only in `conflicts` (`field = suspends`) or a saved source page prints it,
B4 blocks approval until a `suspends` relation is added (or B3's note is dropped with a reason).
"""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Iterable, Mapping

from intake.b4_items import WARN, item
from intake.b4_values import _quoted_doc_ids, has_outer_space
from intake.evidence import _DATE, _date_of, join_numbers, normalize, read_date, read_effective_date
from intake.html_text import PAGE_SUSPENDED, SourcePage, read_snapshot
from intake.legal_sources import is_allowed_source, site_of

CODE = "suspension"
KEY = "suspends"
# Stopping the enforcement of a judgment is court procedure, not a suspension of a text ("án lệ" is a text).
_JUDGMENT = r"(?!\s+(?:bản\s+)?án(?!\w)(?!\s+lệ))"
# "ngưng" counts before any object. "ngừng" and "đình chỉ" also stop measures and duties, which are not texts.
_PHRASE = re.compile(
    rf"(?:tạm\s+)?(?:ngưng(?:\s+việc)?\s+(?:hiệu\s+lực|(?:thi\s+hành|áp\s+dụng){_JUDGMENT})"
    rf"|(?<!\w)(?:ngừng|đình\s+chỉ)(?:\s+việc)?\s+(?:hiệu\s+lực|(?:thi\s+hành|áp\s+dụng){_JUDGMENT}"
    r"(?!\s+(?:biện\s+pháp|công\s+vụ|nhiệm\s+vụ))))", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.;!?]) ")
_START_LEAD = re.compile(r"(?:kể\s+)?từ(?:\s+ngày)?\s*$", re.IGNORECASE)
_END_UNTIL = re.compile(r"(?:cho\s+)?đến(?:\s+hết)?(?:\s+ngày)?\s*$", re.IGNORECASE)
_END_BEFORE = re.compile(r"đến\s+trước(?:\s+ngày)?\s*$", re.IGNORECASE)
_END_RESUME = re.compile(
    r"(?:tiếp\s+tục\s+(?:có\s+)?hiệu\s+lực|hết\s+(?:thời\s+hạn\s+)?(?:tạm\s+)?(?:ngưng|ngừng|đình\s+chỉ))"
    r"[^;.]*?(?:kể\s+)?từ(?:\s+ngày)?\s*$", re.IGNORECASE)
# After the suspended texts a sentence may name the one it relies on: "ngưng hiệu lực … theo Nghị quyết số …".
_RELIES = re.compile(r"(?<!\w)(?:theo|căn\s+cứ|quy\s+định\s+tại)(?!\w)", re.IGNORECASE)
_SUSPENDABLE = ("con_hieu_luc", "het_hieu_luc_mot_phan")
_AROUND = 100  # characters kept on each side of the phrase
_SHOWN = 3


def is_suspension(conflict: object) -> bool:
    """An entry of B3's `conflicts` about a suspension; a slightly wrong spelling of the field counts too."""
    return isinstance(conflict, Mapping) and str(conflict.get("field")).strip().casefold().startswith("suspend")


def _recorded(proposed: object) -> list[dict]:
    """Read without the schema: a proposal that fails it must not lose what it says about a suspension."""
    conflicts = proposed.get("conflicts") if isinstance(proposed, Mapping) else None
    out = []
    for conflict in filter(is_suspension, conflicts if isinstance(conflicts, list) else []):
        proofs = conflict.get("evidence")
        proof = proofs[0] if isinstance(proofs, list) and proofs and isinstance(proofs[0], Mapping) else {}
        shown = {name: str(proof[name]) for name in ("evidence", "evidence_file") if proof.get(name)}
        out.append(item(CODE, KEY, str(conflict.get("detail") or "B3 ghi có ngưng hiệu lực"), **shown))
    return out


def _sentences(texts: Iterable[str]) -> list[str]:
    out = []
    for text in texts:
        for sentence in _SENTENCE_END.split(normalize(text)):
            if found := _PHRASE.search(sentence):
                start, end = max(found.start() - _AROUND, 0), found.end() + _AROUND
                out.append(("…" if start else "") + sentence[start:end] + ("…" if end < len(sentence) else ""))
    return list(dict.fromkeys(out))


def text_items(proposed: object, texts: Iterable[str]) -> list[dict]:
    """B3's entries; with none, a warning when the document itself speaks of a suspension."""
    if out := _recorded(proposed):
        return out
    found = _sentences(texts)
    if not found:
        return []
    listed = " | ".join(f"“{sentence}”" for sentence in found[:_SHOWN])
    more = f" (và {len(found) - _SHOWN} câu khác)" if len(found) > _SHOWN else ""
    return [item("checklist", KEY, f"Văn bản có cụm ngưng hiệu lực mà B3 không ghi suspends, cần đọc: {listed}{more}",
                 severity=WARN, kind="document")]


def page_items(pages: Mapping[str, SourcePage], url: str | None) -> list[dict]:
    """The entry of the first saved page that prints a suspension; its key is `status`, which nothing settles."""
    for name, page in sorted(pages.items()):
        if page.status and PAGE_SUSPENDED.fullmatch(page.status):
            return [item(CODE, "status", f"Trang nguồn {name} ghi {page.status!r}, không kết luận status",
                         method="source_page", evidence=page.status, evidence_file=name, source_url=url)]
    return []


def suspended_ids(quote: str) -> set[str]:
    """`doc_id` of the texts a quote says are suspended: those after the verb, else all it names."""
    text = normalize(quote)
    found: set[str] = set()
    for sentence in _SENTENCE_END.split(text):
        verbs = list(_PHRASE.finditer(sentence))
        for at, verb in enumerate(verbs):
            end = verbs[at + 1].start() if at + 1 < len(verbs) else len(sentence)
            found |= _quoted_doc_ids(_RELIES.split(sentence[verb.end():end])[0])
    return found or _quoted_doc_ids(text)


def _recorded_by(entry: Mapping, relations: Iterable[Mapping], own: set[str]) -> bool:
    """Every text B3's entry names has its own `suspends`; an entry naming none takes any that touches `own`."""
    rows = [r for r in relations if r.get("type") == "suspends"
            and {r.get("source_doc_id"), r.get("target_doc_id")} & own]
    ids = suspended_ids(entry.get("evidence") or entry.get("detail") or "")
    targets = {r.get("target_doc_id") for r in rows}
    return bool(rows) and (not ids - own or ids - own <= targets) and (not ids & own or bool(targets & own))


def check_human_link(proof: Mapping, today: dt.date, *, link_flagged: bool = False) -> tuple[str, str] | None:
    """Check `method = human` on a link-recorded `suspends` relation (spec 001 FR-036)."""
    if has_outer_space(proof.get("evidence")):
        return "schema", "Câu trích có khoảng trắng hoặc xuống dòng ở đầu, cuối"
    if not is_allowed_source(proof.get("source_url") or "", link_flagged=link_flagged):
        return "schema", "source_url trong provenance không thuộc nguồn chính thống"
    try:
        checked = dt.date.fromisoformat(proof.get("checked_at") or "")
    except ValueError:
        return "value_mismatch", "checked_at không phải ngày có thật"
    if checked > today:
        return "value_mismatch", "checked_at sau ngày kiểm"
    return None


def _scan_dates(quote: str) -> tuple[set[dt.date], set[dt.date], bool]:
    """Return `(start_dates, end_dates, has_bad_date)` found in a `suspends` quote."""
    text = join_numbers(normalize(quote))
    starts, ends, bad = set(), set(), False
    for match in _DATE.finditer(text):
        day = _date_of(match)
        if day is None:
            bad = True
            continue
        before = text[:match.start()]
        if _END_UNTIL.search(before):
            ends.add(day)
        elif _END_RESUME.search(before) or _END_BEFORE.search(before):
            ends.add(day - dt.timedelta(days=1))
        elif _START_LEAD.search(before):
            starts.add(day)
    return starts, ends, bad


def suspends_date_failure(row: Mapping, quote: str, source_number: str | None, source_from: str | None,
                          to_quote: str | None = None) -> str | None:
    """Validate `effective_from` and `effective_to` of a `suspends` relation against its quote(s)."""
    try:
        eff_from = dt.date.fromisoformat(row["effective_from"])
    except ValueError:
        return "effective_from không phải ngày có thật"
    starts, ends, bad = _scan_dates(quote)
    if bad:
        return "Câu trích chứa ngày không có thật"
    if not starts:
        day = read_effective_date(quote, source_number) if source_number else read_effective_date(quote)
        if day is not None:
            starts.add(day)
    if starts:
        if len(starts) != 1 or next(iter(starts)) != eff_from:
            return "effective_from khác ngày bắt đầu ngưng ghi trong câu trích"
    else:
        if source_from is None:
            return "Câu trích không có ngày bắt đầu và chưa có valid_from đã kiểm của văn bản source"
        if source_from != row["effective_from"]:
            return "Câu trích không có ngày, effective_from khác valid_from của source"
    eff_to = row.get("effective_to")
    separate_to = row.get("effective_to_provenance") is not None
    if eff_to is None:
        if separate_to:
            return "Có effective_to_provenance nhưng effective_to đang trống"
        if ends:
            return "Câu trích có ngày kết thúc ngưng nhưng effective_to đang trống"
        return None
    try:
        end_day = dt.date.fromisoformat(eff_to)
    except ValueError:
        return "effective_to không phải ngày có thật"
    if end_day < eff_from:
        return "effective_to trước effective_from"
    _, to_ends, to_bad = _scan_dates(to_quote if to_quote is not None else quote)
    if to_bad:
        return "Câu trích của effective_to chứa ngày không có thật"
    if separate_to and not to_ends:
        read = read_effective_date(to_quote) or read_date(to_quote)
        if read is not None:
            norm = normalize(to_quote)
            if _END_RESUME.search(norm) or re.search(r"\btừ\s+ngày\b", norm, re.IGNORECASE):
                read -= dt.timedelta(days=1)
            to_ends.add(read)
    if len(to_ends) != 1 or next(iter(to_ends)) != end_day:
        return "effective_to không khớp ngày kết thúc trong câu trích"
    return None


def suspension_status_proof(relations: Iterable[Mapping], doc_id: str, original: str | None,
                            pages: Mapping[str, SourcePage]) -> tuple[dict | None, str | None]:
    """`(provenance.status, checked_at)` when a `suspends` relation settles a page suspension."""
    targets = {doc_id, original} - {None}
    for row in relations:
        if row.get("type") == "suspends" and row.get("target_doc_id") in targets:
            proof = row["provenance"]
            if proof.get("method") == "human":
                return ({"method": "human", "source_url": proof["source_url"], "checked_at": proof["checked_at"]},
                        proof["checked_at"])
    for name, page in sorted(pages.items()):
        if page.status and PAGE_SUSPENDED.fullmatch(page.status):
            return {"method": "source_page", "evidence": page.status, "evidence_file": name}, None
    return None, None


def settle_suspensions(items: Iterable[dict], meta: dict, inputs, relations: Iterable[Mapping]
                       ) -> tuple[list[dict], list[Mapping]]:
    """Drop `suspension` entries settled by `relations`, fill `provenance.status`, return `(items, all_rels)`."""
    intake = inputs.intake
    doc_id, original = intake["doc_id"], meta.get("consolidates")
    own = {intake.get("file_name"), *(p["file_name"] for p in intake.get("file_parts", ())),
           *intake.get("source_snapshot", [])} - {None}
    external = [r for r in inputs.approved_relations if r["provenance"].get("evidence_file") not in own]
    rels = list(relations)
    all_rels = [*rels, *external]
    own_ids = {doc_id, original} - {None}
    susp_page = any(r.get("type") == "suspends" and r.get("target_doc_id") in own_ids for r in all_rels)
    # A suspended text is otherwise in force, so the page is no proof of any other status of the catalog.
    if susp_page and meta.get("status") in _SUSPENDABLE and "status" not in meta.get("provenance", {}):
        site = site_of(inputs.catalog_row.get("source_url")) or ""
        pages = {name: read_snapshot(html, site) for name, html in inputs.snapshots.items()}
        proof, checked_at = suspension_status_proof(all_rels, doc_id, original, pages)
        if proof:
            meta.setdefault("provenance", {})["status"] = proof
        if checked_at:
            meta["status_checked_at"] = max(d for d in (meta.get("status_checked_at"), checked_at) if d)
    out = [i for i in items if not (
        (i["code"] == CODE and i["key"] == KEY and _recorded_by(i, rels, own_ids))
        or (i["code"] == CODE and i["key"] == "status" and susp_page)
    )]
    return out, all_rels
