"""`status` of the other documents a text's relations reach (spec 002 FR-026, FR-027; research R19).

B4 reports what this module concludes and B5 writes it, so both follow one rule. Nothing is written here.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from ingestion.v2_validity_dates import target_of
from intake.b5_review import ApproveError
from intake.catalog import read_catalog, row_doc_id
from intake.check_catalog import STATUS
from intake.html_text import read_snapshot
from intake.legal_sources import site_of
from intake.status_basis import PARTLY, combine_pages, quotes
from intake.status_reschedule import keeps_own_end, own_dates
from intake.status_rules import (_CHANGING, _EFFECT_CHANGES, _ENDING, EXPIRED, UNKNOWN, StatusResult,
                                 conclude_status)

_COURT = ("an_le", "ban_an", "giai_dap")
_APPENDIX_ID = re.compile(r"__pl[0-9]{2}$")
CATALOGS = {"AL": "an_le.csv", "GD": "giai_dap.csv", "BA": "ban_an.csv"}  # by id prefix; else catalog.csv


def read_catalogs(folder: Path, undo: Mapping) -> list[tuple[Path, dict]]:
    """`(file, row)` of every catalog in `danh_muc/`, with the cells an unfinished approval changed put back."""
    out = []
    for name in ("catalog.csv", *CATALOGS.values()):
        path = Path(folder) / name
        if path.exists():
            out += [(path, {**row, **undo.get(row["id"], {})}) for row in read_catalog(path)]
    return out


def folder_of(root: Path, row: Mapping) -> Path:
    """`van_ban/{domain}/{doc_type}/`, court documents without the domain (data-model §1)."""
    doc_type = row["doc_type"]
    parts = (doc_type,) if doc_type in _COURT else (row["domain"], doc_type)
    base = (root / "van_ban").resolve()
    out = base.joinpath(*parts).resolve()
    if base not in out.parents:
        raise ApproveError("đường dẫn đích ra ngoài van_ban/")
    return out


def file_names(row: Mapping) -> list[str]:
    """The files of a document beside its `.meta.json`; each must be a plain name."""
    names = [row["file_name"], *(p["file_name"] for p in row.get("file_parts", ())),
             *row.get("source_snapshot", ()), *filter(None, [row.get("original_pdf")])]
    if any(not n or Path(n).name != n or n in (".", "..") or "\\" in n for n in names):
        raise ApproveError("tên file không hợp lệ (chứa đường dẫn)")
    return names


def saved_pages(root: Path, row: Mapping) -> dict:
    """The source pages kept beside a stored document."""
    out = {}
    for name in file_names(row)[1:]:
        path = folder_of(root, row) / name
        if name.endswith(".html"):
            out[name] = read_snapshot(path.read_text(encoding="utf-8-sig", errors="replace"),
                                      site_of(row.get("source_url")) or "")
    return out


def own_file_names(sources: Iterable[Mapping | None]) -> set[str]:
    """Files whose quotes make a stored relation this document's own: of the work item and of its stored row."""
    return {name for source in sources if source
            for name in (source.get("file_name"), *(p["file_name"] for p in source.get("file_parts", ())),
                         *source.get("source_snapshot", [])) if name}


def reached(rows: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    """Documents the relations target, and every consolidated text of those."""
    targets = {r["target_doc_id"] for r in relations}
    found = targets | {doc_id for doc_id, row in rows.items() if row.get("consolidates") in targets}
    # A separate appendix has no status of its own: it follows its parent (`b5_appendix`).
    return {doc_id for doc_id in found if not _APPENDIX_ID.search(doc_id)}


def rescheduled(relations: Iterable[Mapping]) -> set[str]:
    """Documents whose days a `reschedules` of `relations` sets."""
    return {target_of(r)[0] for r in relations if r.get("type") == "reschedules"}


def follows_reschedules(changed: Iterable[Mapping], relations: Iterable[Mapping]) -> list[Mapping]:
    """The relations to reconsider when the `reschedules` among `changed` are approved, changed or dropped: those
    whose source is a document it dates, as what they target may now change at another time (R19)."""
    moved = rescheduled(changed)
    return [r for r in relations if r["source_doc_id"].partition("__pl")[0] in moved]


def without_derived_end(row: Mapping, relations: Iterable[Mapping]) -> Mapping:
    """`row` without a `valid_to` an earlier status step copied from one of `relations`: it is not the text's own
    day, also when that relation was recorded by a link and so names no file."""
    proof = row["provenance"].get("valid_to")
    if not proof or proof.get("evidence_file") == row["file_name"] \
            or not any(r["type"] in _ENDING and quotes(proof, r) for r in relations):
        return row
    return {**row, "valid_to": None, "provenance": {k: v for k, v in row["provenance"].items() if k != "valid_to"}}


def listed_rows(catalogs: Iterable[tuple[Path, Mapping]], doc_id: str) -> list[tuple[Path, Mapping]]:
    return [(p, c) for p, c in catalogs if row_doc_id(c) == doc_id and c["download_status"] != "bo_qua"]


@dataclass(frozen=True)
class Outcome:
    """What is known about one reached document. `result` is set only when there is a conclusion to apply.

    Without it, a non-empty `reason` means its status stays and a person must look. `undecided`: the reader
    reached no conclusion (`conflict`: because the evidence disagrees).
    """

    current: str
    result: StatusResult | None = None
    row_differs: bool = False  # the stored meta changes
    catalog: tuple = ()  # `(file, catalog row)` whose `status` changes
    reason: str = ""
    undecided: bool = False
    conflict: bool = False
    stale: bool = False  # the stored ending was moved past the mark and nothing proves the new status
    base: Mapping | None = None  # the stored meta to write the conclusion into


def judge(doc_id: str, row: Mapping | None, listed: list, relations: Iterable[Mapping],
          pages_of: Callable[[], Mapping], mark: str, *, dropped: bool = False,
          moved_by: Mapping[str, Mapping] | None = None, moved: Collection[str] = ()) -> Outcome:
    """`row`: the stored meta, `None` when only the catalog has the document; `relations`: all after approval, on
    the days `redate` gives them; `moved_by`: its `movers`; `moved`: also the documents a `reschedules` dated until
    this approval.

    `dropped`: the document loses a relation, so keeping its old status is worth a word.
    """
    relations = list(relations)
    current = row["status"] if row else listed[0][1]["status"]
    if current not in STATUS:
        return Outcome(current, reason="status trong danh mục không hợp lệ")
    targets = {doc_id, row.get("consolidates") if row else None} - {None}
    hits = [r for r in relations if r["target_doc_id"] in targets and r["type"] in _CHANGING]
    pages = pages_of()
    base = without_derived_end(row, hits) if row else None
    dates = own_dates(base, base["provenance"], base["file_name"]) if row else {}
    held = {"held_status": row["status"], "held_proof": row["provenance"].get("status")} if row else {}

    def conclude(name: str | None = None) -> StatusResult:
        return conclude_status(
            status_as_of=mark, catalog_status=current, **dates, relations=hits,
            consolidated_through=(row or {}).get("consolidated_through") or (), page=pages.get(name), page_file=name,
            **held, moved_by=moved_by)

    result = combine_pages(conclude, pages, current)
    if result.status is None:
        moved = {*moved, *rescheduled(relations)}
        if not result.conflict and current in (EXPIRED, PARTLY) and any(
                r["type"] in _EFFECT_CHANGES and r["effective_from"] > mark
                and r["source_doc_id"].partition("__pl")[0] in moved for r in hits):
            return Outcome(current, undecided=True, stale=True, reason="quan hệ làm văn bản hết hiệu lực đã được dời "
                           "sang sau mốc xét, không đủ căn cứ để tự đổi status")
        return Outcome(current, reason=result.reason if hits or dropped else "", undecided=True,
                       conflict=result.conflict)
    differs = bool(row) and (
        result.status != row["status"] or (base is not row and result.status != EXPIRED)
        or (result.status == EXPIRED and row["valid_to"] != result.valid_to
            and not keeps_own_end(base, base["provenance"], base["file_name"], result)))
    if differs and result.valid_to_missing:
        return Outcome(current, reason="hết hiệu lực toàn bộ nhưng không suy ra được valid_to")
    catalog = tuple((p, c) for p, c in listed if result.status != (c["status"] or UNKNOWN))
    return Outcome(current, result, differs, catalog, base=base)
