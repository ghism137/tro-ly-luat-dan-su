"""B5: the stored decisions that B4 flagged `decision_lapsed` (spec 002 FR-041 item 4, data-model §4).

A row recorded by a link is dropped in any review that shows its warning, also when neither of its ends is the text
under review. A row quoted from a file is dropped only in the review of that file; elsewhere the `drop` is refused.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping

from ingestion.v2_lapsed import CODE, DECISIONS, LAPSED, on_original
from intake.b4_lapsed import owner_of
from intake.b4_relations import line_key
from intake.b5_review import ApproveError


def _flagged(approved: Iterable[Mapping], items: Iterable[Mapping]) -> dict[str, Mapping]:
    """`{key: stored row}` of the `decision_lapsed` entries."""
    keys = {entry["key"] for entry in items if entry["code"] == CODE}
    return {key: row for row in approved if (key := line_key(row)) in keys}


def flagged_links(approved: Iterable[Mapping], items: Iterable[Mapping]) -> dict[str, str]:
    """`{key: relation_id}` of the flagged rows recorded by a link."""
    return {key: row["relation_id"] for key, row in _flagged(approved, items).items()
            if not row["provenance"].get("evidence_file")}


def without_line(approved: Iterable[Mapping], items: Iterable[Mapping], decisions: Mapping[str, Mapping],
                 own_files: Collection[str], manifest: Iterable[Mapping]) -> set[str]:
    """Keys a `drop` removes although no proposed line has them; `ApproveError` for a `drop` that cannot remove."""
    out = set()
    for key, row in sorted(_flagged(approved, items).items()):
        file_name = row["provenance"].get("evidence_file")
        if not file_name or file_name in own_files:
            out.add(key)
        elif decisions.get(key, {}).get("action") == "drop":
            raise ApproveError(f"drop {key}: dòng ghi từ file của văn bản {owner_of(file_name, manifest)}, review này "
                               "không bỏ được: duyệt lại văn bản đó rồi drop")
    return out


def retired(metas: Mapping[str, Mapping], gone: Iterable[Mapping], items: Iterable[Mapping],
            kept: Collection[str]) -> list[dict]:
    """The flagged decisions that this approval removes, as lapsed rows: the row goes, and what an earlier approval
    wrote into the store from it has to be taken back. `metas`: as stored before; `gone`: the rows removed; `kept`:
    `relation_id` of the rows stored afterwards."""
    rows = {row["relation_id"]: row for row in _flagged(gone, items).values()
            if row["type"] in DECISIONS and row["relation_id"] not in kept}
    return [{**row, "type": LAPSED, "was": row["type"]}
            for row in on_original([rows[rid] for rid in sorted(rows)], metas)]
