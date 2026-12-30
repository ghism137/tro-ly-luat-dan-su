"""Stored `status` values that time has overtaken (spec 002 FR-026, research R19). Reported only; nothing is changed.

    outdated_statuses(result, as_of) -> (status_outdated lines, warnings)

`status` in a meta is what was concluded on one day. Here the rule of B4 and B5 (`intake.status_affected.judge`) runs
again on the approved relations and the saved source pages, at the `STATUS_AS_OF` mark of this run. A document whose
evidence gives no conclusion is not listed: that says nothing against its status.
"""

from __future__ import annotations

from datetime import date

from intake.b5_review import ApproveError
from intake.status_affected import judge, saved_pages
from intake.status_rules import status_as_of


def outdated_statuses(result, as_of: date) -> tuple[list[dict], list[dict]]:
    """`result`: a `v2_build.BuildResult`; `as_of`: the day of the run. Lines are in order of `doc_id`."""
    mark, out, warnings = status_as_of(as_of), [], []
    for meta in sorted(result.manifest.documents, key=lambda record: record["doc_id"]):
        if meta["doc_type"] == "phu_luc":  # a separate appendix follows its parent
            continue
        try:
            pages = saved_pages(result.folder.parent, meta) if meta.get("source_snapshot") else {}
        except (OSError, ApproveError) as error:  # without its page the conclusion could be wrong
            warnings.append({"code": "status_not_checked", "doc_id": meta["doc_id"],
                             "detail": f"không đọc được bản lưu trang nguồn: {type(error).__name__}"})
            continue
        concluded = judge(meta["doc_id"], meta, [], result.manifest.relations, lambda: pages, mark).result
        if concluded and concluded.status != meta["status"]:
            out.append({"doc_id": meta["doc_id"], "status": meta["status"], "concluded": concluded.status,
                        "valid_to": concluded.valid_to, "status_as_of": mark, "reason": concluded.reason})
    return out, warnings
