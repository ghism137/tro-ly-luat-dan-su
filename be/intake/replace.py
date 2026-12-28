"""A new file for an approved document (spec 002 FR-012, data-model §12): the one comparison B1, B4, B5 and `status`
share.

"The same file" is the same sha256 for every file B1 chose: the main file or its parts, and the separate appendices.
The other side is the records of the document in `van_ban/manifest.jsonl`. What an approval looked at and did not
store is kept in its `approval.json` (`considered`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from intake.b4_appendix import Appendix, unusable
from intake.b4_items import BLOCK, WARN, item
from intake.b5_appendix import is_separate
from intake.catalog import row_doc_id
from intake.parts import file_list


def of_document(rows: Iterable[Mapping], doc_id: str | None) -> tuple[Mapping, ...]:
    """The stored records of one document: its own and those of its separate appendices."""
    found = [r for r in rows if r.get("doc_id") == doc_id
             or (is_separate(str(r.get("doc_id")), r) and r.get("parent_doc_id") == doc_id)]
    return tuple(sorted(found, key=lambda r: r["doc_id"]))


def files_of(record: Mapping) -> dict[str, tuple[str, str]]:
    """Place (part number or appendix `doc_id`) -> (file name, sha256) of an `intake.json`. A stopped one is empty."""
    out = {f"p{n}": pair for n, pair in enumerate(file_list(record), 1)} if record.get("file_name") else {}
    out |= {a["doc_id"]: (a["file_name"], a["file_sha256"])
            for a in record.get("appendices", ()) if not a.get("stopped")}
    return out


def stored_files(stored: Iterable[Mapping]) -> dict[str, tuple[str, str]]:
    out = {}
    for row in stored:
        if is_separate(row["doc_id"], row):
            out[row["doc_id"]] = (row["file_name"], row["file_sha256"])
        else:
            out |= {f"p{n}": pair for n, pair in enumerate(file_list(row), 1)}
    return out


def differs(intake: Mapping, stored: tuple, left_out: Mapping[str, str] | None = None) -> bool | None:
    """Whether the files of `intake` are not those of `stored`; `None`: the store does not have the document.

    `left_out`: appendix files (`doc_id` -> sha256) that cannot enter the store, so their absence there says nothing.
    """
    if not stored:
        return None
    theirs = {place: sha for place, (_, sha) in stored_files(stored).items()}
    mine = {place: sha for place, (_, sha) in files_of(intake).items()
            if place in theirs or (left_out or {}).get(place) != sha}
    return mine != theirs


def unreadable(appendices: Iterable[Appendix]) -> dict[str, str]:
    """`left_out` of the appendices B1 or B2 could not read."""
    return {a.entry["doc_id"]: a.entry.get("file_sha256") for a in appendices if unusable(a) is not None}


def _left_to_decide(intake: Mapping) -> bool:
    """A tie or an unusable appendix: something a person has to look at besides the chosen files."""
    return bool(intake.get("tied_files")) or any(a.get("stopped") for a in intake.get("appendices", ()))


def considered(intake: Mapping, kept: Iterable[Mapping]) -> dict:
    """What `approval.json` adds about an approved work item; `kept`: the appendices it stores. Empty for most."""
    out = {}
    if _left_to_decide(intake):
        out["seen"] = sorted({e["sha256"] for e in intake.get("received", ())})
    ids = {a["doc_id"] for a in kept}
    left = {a["doc_id"]: a["file_sha256"]
            for a in intake.get("appendices", ()) if not a.get("stopped") and a["doc_id"] not in ids}
    return out | ({"left_out": left} if left else {})


def undecided(intake: Mapping, approval: Mapping) -> bool:
    """A tie or an unusable appendix with a file the last approval did not see (data-model §12)."""
    seen = set(approval.get("seen", ()))
    return _left_to_decide(intake) and any(
        e["sha256"] not in seen for e in intake.get("received", ())
        if e["role"] not in ("source_snapshot", "original_pdf"))


def _listed(files: Mapping) -> str:
    return ", ".join(f"{name} (sha256 {sha[:12]})" for _, (name, sha) in sorted(files.items())) or "không có"


def duplicate_items(intake: Mapping, stored: tuple, catalog_rows: Iterable[Mapping],
                    appendices: Iterable[Appendix] = ()) -> list[dict]:
    """`duplicate_document` of an approved document (data-model §4): `block` when the files differ, or when another
    row than the approved one brings the same files."""
    doc_id = intake["doc_id"]
    changed = differs(intake, stored, unreadable(appendices))
    if changed:
        detail = (f"Văn bản đã duyệt, file khác bản trong kho. File cũ: {_listed(stored_files(stored))}. File mới: "
                  f"{_listed(files_of(intake))}. accept để ghi đè bản đã duyệt")
        return [item("duplicate_document", doc_id, detail, severity=BLOCK, kind="document")]
    approved = [r["id"] for r in catalog_rows
                if row_doc_id(r) == doc_id and r.get("download_status") == "da_duyet"]
    detail = "Văn bản đã được duyệt ở dòng " + ", ".join(approved)
    if changed is None and approved:
        return [item("duplicate_document", doc_id, detail, severity=WARN, kind="document")]
    if approved and intake["id"] not in approved:
        detail += ", cùng file. accept để duyệt thêm từ dòng này"
        return [item("duplicate_document", doc_id, detail, severity=BLOCK, kind="document")]
    return []
