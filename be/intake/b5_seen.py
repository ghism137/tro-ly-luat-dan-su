"""B5: the reviewer saw every entry B4 gives today (spec 002 FR-017)."""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

from ingestion.v2_lapsed import CODE as LAPSED_DECISION
from intake.b4_affected import KEY_PREFIX, affected_items
from intake.b4_check import build_report, check_fields
from intake.b4_relations import check_relations
from intake.b5_review import ApproveError


def check_seen(inputs, lines: list[str], manifest: list[dict], report: Mapping, store: Path,
               cells: Mapping | None) -> None:
    """The reviewer saw every entry B4 gives today: a new one (a later run date, an edited report) needs B4 again.

    What the report says about other documents must still be exactly so: their status changes without a decision.
    So must the `decision_lapsed` entries: they say which stored rows a `drop` removes.
    """
    check = check_fields(inputs)
    items, relations = check_relations(inputs, lines, merged_meta=check.merged_meta, manifest=manifest)
    items += affected_items(inputs, relations, manifest, store, store.parent / "danh_muc", undo=cells,
                            meta=check.merged_meta)

    def others(entries: list) -> list[str]:
        return sorted(json.dumps(e, sort_keys=True) for e in entries
                      if e["key"].startswith(KEY_PREFIX) or e["code"] == LAPSED_DECISION)

    if others(items) != others(report["items"]):
        raise ApproveError("tình trạng văn bản bị tác động đã khác lúc chạy B4, chạy lại B4 rồi duyệt lại")
    now = build_report(inputs, relation_items=items, relations=relations, check=check)

    def keys(record: Mapping) -> set:
        return {(e["kind"], e["key"], e["code"], e["severity"]) for e in record["items"]}

    if keys(now) - keys(report):
        raise ApproveError("report.json thiếu mục mà B4 hiện ra, chạy lại B4 rồi duyệt lại")
