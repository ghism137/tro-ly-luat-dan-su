"""`status` of the other documents a text's relations reach (spec 002 FR-026, FR-027; research R19).

B4 reports what this module concludes and B5 writes it, so both follow one rule. Nothing is written here.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from ingestion.v2_lapsed import DECISIONS, LAPSED, guided_texts, on_original
from ingestion.v2_redate import lapsed_ids
from ingestion.v2_validity_dates import family_root, target_of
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


def targets_of(relations: Iterable[Mapping], rows: Mapping[str, Mapping]) -> set[str]:
    """What the relations target; a decision on a consolidated text targets the text it consolidates too."""
    relations = list(relations)
    return {r["target_doc_id"] for r in (*relations, *on_original(relations, rows))}


def reached(rows: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    """Documents the relations target, and every consolidated text of those."""
    targets = targets_of(relations, rows)
    found = targets | {doc_id for doc_id, row in rows.items() if row.get("consolidates") in targets}
    # A separate appendix has no status of its own: it follows its parent (`b5_appendix`).
    return {doc_id for doc_id in found if not _APPENDIX_ID.search(doc_id)}


def rescheduled(relations: Iterable[Mapping], metas: Mapping[str, Mapping] | None = None) -> set[str]:
    """Documents whose days a `reschedules` of `relations` sets. One aimed at a consolidated text that is all the
    store has of its original sets the days of that original too, as `v2_redate` reads it."""
    found = {target_of(r)[0] for r in relations if r.get("type") == "reschedules"}
    originals = {(metas or {}).get(doc_id, {}).get("consolidates") for doc_id in found}
    return found | {doc_id for doc_id in originals if doc_id and doc_id not in metas}


def follows_reschedules(changed: Iterable[Mapping], relations: Iterable[Mapping],
                        metas: Mapping[str, Mapping] | None = None) -> list[Mapping]:
    """The relations to reconsider when the `reschedules` among `changed` are approved, changed or dropped: those
    whose source is a document it dates, as what they target may now change at another time (R19), and the reviewer
    decisions on what they change, or on the expiry of a guided document it dates (FR-041 item 3)."""
    relations, moved = list(relations), rescheduled(changed, metas)
    if not moved:
        return []
    found = [r for r in relations if r["source_doc_id"].partition("__pl")[0] in moved]
    ids = {r.get("relation_id") for r in found} - {None}
    decisions = [r for r in relations if r["type"] in DECISIONS and r.get("resolves")]
    for rel in decisions:
        if rel["resolves"]["change"] is None \
                and moved & guided_texts(target_of(rel)[0], metas or {}, relations):
            found.append(rel)
            ids.add(rel.get("relation_id"))
    grown = True
    while grown:  # a decision on a decision follows it, also on the end a `continues` gave a guided text
        grown = False
        continued = {family_root(target_of(r)[0], metas or {}) for r in found if r["type"] == "continues"}
        for rel in decisions:
            change = rel["resolves"]["change"]
            if rel not in found and (change in ids if change is not None
                                     else continued & guided_texts(target_of(rel)[0], metas or {}, relations)):
                found.append(rel)
                ids.add(rel.get("relation_id"))
                grown = True
    return found


def switched_decisions(before: tuple[Mapping, Iterable[Mapping]], after: tuple[Mapping, Iterable[Mapping]]
                       ) -> list[Mapping]:
    """The decisions that stop acting, or act again, with this approval, whatever the cause: a `reschedules`, or a
    text approved again with another day. Their targets are concluded again (FR-041 item 3, R19).

    `before`, `after`: `(metas, relations)` as stored.
    """
    relations = list(after[1])
    switched = lapsed_ids(*before) ^ lapsed_ids(after[0], relations)
    return [r for r in relations if r.get("relation_id") in switched]


def without_derived_end(row: Mapping, relations: Iterable[Mapping]) -> Mapping:
    """`row` without a `valid_to` an earlier status step copied from one of `relations`: it is not the text's own
    day, also when that relation was recorded by a link and so names no file."""
    proof = row["provenance"].get("valid_to")
    if not proof or proof.get("evidence_file") == row["file_name"] \
            or not any(r["type"] in (*_ENDING, LAPSED) and quotes(proof, r) for r in relations):
        return row
    return {**row, "valid_to": None, "provenance": {k: v for k, v in row["provenance"].items() if k != "valid_to"}}


def _ended_text(relation: Mapping) -> bool:
    """A lapsed decision that had ended what it targets."""
    return relation["type"] == LAPSED and (
        relation["was"] == "ends_guidance" or relation.get("effective_to") is not None)


def moved_end_notice(row: Mapping | None, relations: Iterable[Mapping], moved: Collection[str],
                     moved_by: Mapping[str, Mapping] | None, mark: str) -> str | None:
    """Why a person has to look: `row` is ended on a `valid_to` recorded from a link or a saved page, not from a
    relation, while the relation that ends the whole text was moved past the mark, or the decision that ended it no
    longer acts (R19). Nothing is changed.

    `relations`: those targeting the document or its original, on the moved days.
    """
    proof = ((row or {}).get("provenance") or {}).get("valid_to") or {}
    if not row or row.get("status") != EXPIRED or not row.get("valid_to") \
            or proof.get("method") not in ("human", "source_page") \
            or any(quotes(proof, r) for r in relations if r["type"] in (*_ENDING, LAPSED, "continues", "reschedules")):
        return None
    whole = [r for r in relations if not r.get("target_locator") and not r.get("partial")
             and "__pl" not in r["target_doc_id"]]
    ending = [r for r in whole if r["type"] in _ENDING]
    if any(r["effective_from"] <= mark for r in ending):
        return None
    if any(map(_ended_text, whole)):
        why = ("quyết định làm văn bản hết hiệu lực nay không còn tác dụng vì thay đổi nó giải quyết đã sang ngày"
               " khác hoặc không còn trong kho")
    elif any(r["source_doc_id"].partition("__pl")[0] in moved or r.get("relation_id") in (moved_by or {})
             for r in ending):
        why = "quan hệ làm văn bản hết hiệu lực nay đã được dời sang sau mốc xét"
    else:
        return None
    return (f"valid_to = {row['valid_to']} do người duyệt ghi theo link hoặc nguồn khác, mà {why}: không tự đổi, cần "
            "kiểm lại valid_to và status")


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
    notice: bool = False  # to say also of the document under review, whose own status this approval settles
    base: Mapping | None = None  # the stored meta to write the conclusion into


def _proof_moved(row: Mapping, result: StatusResult, hits: list, moved: Collection[str],
                 moved_by: Mapping[str, Mapping] | None, mark: str) -> bool:
    """The stored `provenance.status` quotes a relation that was moved past the mark, or a decision that lapsed,
    while the same status stands on another ground: the proof has to be that of the other ground (FR-014)."""
    held = row["provenance"].get("status")
    if not held or not result.basis or result.basis[0].provenance() == held:
        return False
    return any(quotes(held, r) for r in hits if r["type"] == LAPSED or (
        r["type"] in _EFFECT_CHANGES and r["effective_from"] > mark
        and (r["source_doc_id"].partition("__pl")[0] in moved or r.get("relation_id") in (moved_by or {}))))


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
    hits = [r for r in relations if r["target_doc_id"] in targets and r["type"] in (*_CHANGING, LAPSED)]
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
    if why := moved_end_notice(row, hits, {*moved, *rescheduled(relations)}, moved_by, mark):
        # Nothing is written; the conclusion is kept only when it leaves the stored status as it is.
        kept = result if result.status == current else None
        return Outcome(current, kept, reason=why, undecided=kept is None, stale=True, notice=True)
    if result.status is None:
        moved = {*moved, *rescheduled(relations)}
        if not result.conflict and current in (EXPIRED, PARTLY):
            why = None
            if any(map(_ended_text, hits)):
                why = ("quyết định làm văn bản hết hiệu lực không còn tác dụng"
                       " vì thay đổi nó giải quyết đã sang ngày khác hoặc không còn trong kho")
            elif any(r["type"] in _EFFECT_CHANGES and r["effective_from"] > mark
                     and (r["source_doc_id"].partition("__pl")[0] in moved or r.get("relation_id") in (moved_by or {}))
                     for r in hits):
                why = "quan hệ làm văn bản hết hiệu lực đã được dời sang sau mốc xét"
            if why:
                return Outcome(current, undecided=True, stale=True,
                               reason=f"{why}, không đủ căn cứ để tự đổi status")
        return Outcome(current, reason=result.reason if hits or dropped else "", undecided=True,
                       conflict=result.conflict)
    differs = bool(row) and (
        result.status != row["status"] or (base is not row and result.status != EXPIRED)
        or _proof_moved(row, result, hits, {*moved, *rescheduled(relations)}, moved_by, mark)
        or (result.status == EXPIRED and row["valid_to"] != result.valid_to
            and not keeps_own_end(base, base["provenance"], base["file_name"], result)))
    if differs and result.valid_to_missing:
        return Outcome(current, reason="hết hiệu lực toàn bộ nhưng không suy ra được valid_to")
    catalog = tuple((p, c) for p, c in listed if result.status != (c["status"] or UNKNOWN))
    return Outcome(current, result, differs, catalog, base=base)
