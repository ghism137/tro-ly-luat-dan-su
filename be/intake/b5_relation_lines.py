"""B5 helper: apply reviewer decisions and additions to `proposed.relations.jsonl` lines."""

from __future__ import annotations

import json
from collections.abc import Mapping

from intake.b4_relations import line_key
from intake.b5_review import ApproveError, Review

_WHERE = "proposed.relations.jsonl dòng "


def relation_lines(lines: list[str], review: Review, items: list[dict]) -> tuple[list[str], set[int]]:
    """The lines after the decisions, and the numbers (from 1) of those a reviewer wrote."""
    out: list[str | None] = list(lines)
    written: set[int] = set()
    rows: dict[int, dict] = {}
    for at, line in enumerate(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            rows[at] = row
    for key, decision in review.decisions.items():
        entries = [e for e in items if e["key"] == key and e["kind"] == "relation"]
        action = decision["action"]
        has_rel = bool(entries) or (action == "override" and any(line_key(r) == key for r in rows.values()))
        if not has_rel or action == "accept":
            continue
        if key.startswith(_WHERE):
            found = [int(key.removeprefix(_WHERE)) - 1]
        else:
            found = [at for at, row in rows.items() if line_key(row) == key]
        if not found or (action == "override" and not isinstance(decision["value"], Mapping)):
            raise ApproveError(f"{action} {key}: không có dòng quan hệ để sửa, hoặc value không phải một quan hệ "
                               "(thêm quan hệ mới bằng add_relations)")
        for at in found:
            out[at] = None
        if action == "override":
            existing = rows.get(found[0], {})
            if set(decision["value"]) == {"exceptions"}:
                if existing.get("type") not in ("repeals", "replaces"):
                    raise ApproveError(f"override {key}: chỉ thêm exceptions cho quan hệ repeals hoặc replaces")
                added_exc = decision["value"].get("exceptions")
                if not isinstance(added_exc, list) or not added_exc or not all(
                        isinstance(item, Mapping) for item in added_exc):
                    raise ApproveError(f"override {key}: exceptions phải là danh sách khác rỗng")
                enriched = [{**item, "provenance": dict(item.get("provenance") or decision["provenance"])}
                            for item in added_exc]
                row = {**existing, "exceptions": [*(existing.get("exceptions") or []), *enriched]}
            else:
                row = {**existing, **decision["value"], "provenance": dict(decision["provenance"])}
            out[found[0]] = json.dumps(row, ensure_ascii=False)
            written.add(found[0])
    kept, numbers = [], set()
    for at, line in enumerate(out):
        if line is None or not line.strip():
            continue
        kept.append(line)
        if at in written:
            numbers.add(len(kept))
    for row in review.add_relations:
        kept.append(json.dumps(row, ensure_ascii=False))
        numbers.add(len(kept))
    return kept, numbers
