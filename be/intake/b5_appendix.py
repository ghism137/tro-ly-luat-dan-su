"""B5: the records of separate appendices (spec 002 FR-034, data-model §5). Pure: nothing is written here.

An appendix has no review of its own: its meta is the parent's, with its own file and accepted errors. It is made
again whenever the parent's meta changes, in the same approval.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping

from ingestion.v2_appendix import UNUSABLE
from intake.b4_appendix import FATAL, errors_of, unusable
from intake.b5_review import ApproveError

_ID = re.compile(r"__pl[0-9]{2}$")
_OWN = ("doc_id", "parent_doc_id", "file_name", "file_format", "file_sha256", "retrieved_at", "accepted_issues")
# Fields of the parent that say nothing about the appendix file.
_NOT_COPIED = frozenset({*_OWN, "doc_type", "is_consolidated", "consolidates", "consolidated_through",
                         "effective_exceptions", "file_parts", "original_pdf", "source_snapshot", "signers", "amends",
                         "amended_by", "replaces", "replaced_by", "guides"})


def appendix_meta(parent: Mapping, own: Mapping) -> dict:
    """`own`: the fields of `_OWN`. Not a consolidated text: it has no `consolidates` of its own."""
    out = {name: value for name, value in parent.items() if name not in _NOT_COPIED}
    out["provenance"] = {k: v for k, v in parent["provenance"].items() if k not in _NOT_COPIED}
    out |= {name: own[name] for name in _OWN if own.get(name) is not None}
    return {**out, "doc_type": "phu_luc", "is_consolidated": False, "original_pdf": None, "source_snapshot": []}


def is_separate(doc_id: str, row: Mapping) -> bool:
    """An appendix file of another record: `{parent}__plNN`."""
    found = _ID.search(doc_id)
    return bool(found) and row.get("doc_type") == "phu_luc" and doc_id == f"{row.get('parent_doc_id')}{found[0]}"


def settle(intake: Mapping, main_nodes: list, appendices: tuple, meta: Mapping,
           decisions: Mapping) -> tuple[list[dict], list[dict]]:
    """`(own fields of the appendices to store, `accepted_issues` of the parent)`, or `ApproveError`."""
    stored, parent_accepted, refused = [], [], []

    def note_of(key: str) -> str | None:
        decision = decisions.get(key)
        note = (decision or {}).get("note") or ""
        return note if decision and decision["action"] == "accept" and note.strip() else None

    for appendix in appendices:
        place = appendix.place
        if (reason := unusable(appendix)) is not None:
            note = note_of(f"{place}|{UNUSABLE}|{reason}")
            if note is None:
                refused.append(f"{place}: {UNUSABLE} cần accept kèm note")
            else:
                parent_accepted.append({"code": UNUSABLE, "detail": f"{place}: {reason}", "reason": note})
            continue
        accepted = []
        for code, detail in errors_of(appendix, intake["doc_id"], meta.get("consolidates"), main_nodes):
            note = note_of(f"{place}|{code}|{detail}")
            if code in FATAL:
                refused.append(f"{place}: {code} không cho qua được bằng accept ({detail}); sửa file trong nhap/ rồi "
                               "chạy lại B1, B2, B4")
            elif note is None:
                refused.append(f"{place}: {code} cần accept kèm note")
            else:
                accepted.append({"code": code, "detail": detail, "reason": note})
        entry = appendix.entry
        stored.append({"doc_id": entry["doc_id"], "parent_doc_id": intake["doc_id"], "file_name": entry["file_name"],
                       "file_format": entry["file_format"], "file_sha256": entry["file_sha256"],
                       "retrieved_at": entry["retrieved_at"], "accepted_issues": accepted or None})
    if refused:
        raise ApproveError("phụ lục chưa duyệt được: " + "; ".join(refused))
    return stored, parent_accepted


def place_appendices(after: dict, before: Mapping, doc_id: str, own: list[dict],
                     finish: Callable[[dict], dict]) -> None:
    """Change `after` (doc_id -> (record, stored line)) in place: the appendices of `doc_id` are exactly `own`, those
    of every other document whose meta changes are made again. `finish` adds generated fields and validates."""
    wanted = {o["doc_id"]: o for o in own}
    for key, (row, _) in list(after.items()):
        if not is_separate(key, row):
            continue
        parent = row["parent_doc_id"]
        if parent == doc_id:
            if key not in wanted:
                del after[key]
        elif parent in after and after[parent][0] != before.get(parent, (None,))[0]:
            after[key] = (finish(appendix_meta(after[parent][0], row)), None)
    for key, fields in wanted.items():
        after[key] = (finish(appendix_meta(after[doc_id][0], fields)), None)
    for key, (row, _) in list(after.items()):
        if key in before and before[key][0] == row:
            after[key] = before[key]  # an unchanged record keeps its line
