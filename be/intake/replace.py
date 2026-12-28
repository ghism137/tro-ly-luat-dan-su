"""A new file for an approved document (spec 002 FR-012, data-model §12): the one comparison B1, B4, B5 and `status`
share.

"The same file" is the same sha256 for every file B1 chose: the main file or its parts, and the separate appendices.
The other side is the records of the document in `van_ban/manifest.jsonl`.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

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


def differs(intake: Mapping, stored: tuple) -> bool | None:
    """Whether the files of `intake` are not those of `stored`; `None`: the store does not have the document."""
    if not stored:
        return None

    def shas(files: Mapping) -> dict:
        return {place: sha for place, (_, sha) in files.items()}

    return shas(files_of(intake)) != shas(stored_files(stored))


def _listed(files: Mapping) -> str:
    return ", ".join(f"{name} (sha256 {sha[:12]})" for _, (name, sha) in sorted(files.items())) or "không có"


def duplicate_items(intake: Mapping, stored: tuple, catalog_rows: Iterable[Mapping]) -> list[dict]:
    """`duplicate_document` of an approved document (data-model §4): `block` when the files differ."""
    doc_id = intake["doc_id"]
    changed = differs(intake, stored)
    if changed:
        detail = (f"Văn bản đã duyệt, file khác bản trong kho. File cũ: {_listed(stored_files(stored))}. File mới: "
                  f"{_listed(files_of(intake))}. accept để ghi đè bản đã duyệt")
        return [item("duplicate_document", doc_id, detail, severity=BLOCK, kind="document")]
    approved = [r["id"] for r in catalog_rows
                if row_doc_id(r) == doc_id and r.get("download_status") == "da_duyet"]
    if changed is None and approved:
        return [item("duplicate_document", doc_id, "Văn bản đã được duyệt ở dòng " + ", ".join(approved),
                     severity=WARN, kind="document")]
    return []
