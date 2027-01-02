"""B5: `resolves.change` names a relation of the store or of this approval (spec 002 FR-041 ý 3)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping

from intake.b4_relations import line_key
from intake.b5_review import ApproveError


def _resolved(row: Mapping) -> list[Mapping]:
    if row["type"] in ("ends_guidance", "continues"):
        return [row["resolves"]]
    return [entry["resolves"] for entry in row.get("unaffected_by") or ()]


def check_resolves(relations: Iterable[Mapping], stored: Iterable[Mapping], kept: Iterable[Mapping], *,
                   own: Collection[str], dropped: Collection[str] = (),
                   dropped_unaffected: Collection[str] = ()) -> tuple[str, ...]:
    """`ApproveError` for a newly recorded decision naming no relation; warnings for stored ones whose change is gone.

    `relations`: the lines of this approval; `stored`: the relations before it; `kept`: the stored rows it leaves
    in place; `own`: the documents under review. A `change` of null names no relation and is not looked up.
    """
    before = {r["relation_id"]: r for r in stored}
    written = {r["relation_id"] for r in relations}
    after = {r["relation_id"]: r for r in (*kept, *relations)}
    removed = before.keys() - after.keys()
    saved = {(rid, res["change"], res["from"]) for rid, row in before.items() if rid not in dropped
             for res in _resolved(row) if not ("unaffected_by" in row and rid in dropped_unaffected)}
    warnings = []
    for rid, row in sorted(after.items()):
        for res in _resolved(row):
            change = res["change"]
            if change is None or change in after:
                continue
            if rid in written and (rid, change, res["from"]) not in saved:
                raise ApproveError(f"resolves.change {change} không phải relation_id nào trong kho hay trong lượt "
                                   f"đang duyệt ({line_key(row)})")
            if rid in written or change in removed or {row["source_doc_id"], row["target_doc_id"]} & set(own):
                effect = ("mục unaffected_by này không còn tác dụng" if "unaffected_by" in row else
                          "quyết định đã lưu không còn hiệu lực (decision_lapsed): drop dòng này, rồi ghi quyết định "
                          "mới nếu có căn cứ")
                warnings.append(f"{line_key(row)}: resolves.change {change} không còn là quan hệ nào trong kho; "
                                f"{effect}")
    return tuple(warnings)
