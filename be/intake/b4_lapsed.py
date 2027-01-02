"""`decision_lapsed` in B4: a reviewer decision that no longer acts, or that cannot be checked (spec 002 FR-041
item 4, data-model §4).

    lapsed_items(inputs, checked, stored, manifest, merged_meta) -> entries of the queue

An entry is given for a decision on the text under review, one that the text under review records, and one that
stops acting or gets another new day because of it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from ingestion.v2_lapsed import CODE, DECISIONS, detail_of
from ingestion.v2_redate import lapse_notes
from ingestion.v2_validity_dates import family_root, target_of
from intake.b4_items import WARN, item
from intake.b4_relations import line_key
from intake.b5_appendix import is_separate
from intake.status_affected import own_file_names


def owner_of(file_name: str, manifest: Iterable[Mapping]) -> str:
    """The stored document whose files hold the quotes of a relation; an appendix is reviewed with its parent."""
    for row in sorted(manifest, key=lambda r: r["doc_id"]):
        if file_name in own_file_names((row,)):
            return row.get("parent_doc_id") or row["doc_id"]
    return f"giữ file {file_name}"


def _where_to_drop(row: Mapping, here: bool, manifest: Iterable[Mapping]) -> str:
    file_name = row["provenance"].get("evidence_file")
    if not file_name or here:
        return "Cảnh báo hết khi drop dòng này, được ngay trong review này."
    return (f"Dòng ghi từ file của văn bản {owner_of(file_name, manifest)}: duyệt lại văn bản đó rồi drop; review này "
            "không bỏ được.")


def lapsed_items(inputs, checked: list[dict], stored: list[dict], manifest: Iterable[Mapping],
                 merged_meta: Mapping) -> list[dict]:
    """`checked`: the lines of this work item that passed; `stored`: the stored relations that are not its own."""
    own_id = inputs.intake["doc_id"]
    own_files = own_file_names((inputs.intake, *inputs.stored))
    checked_ids = {r["relation_id"] for r in checked}
    # A stored decision of this document that no line states again goes with the approval; it is still named here, as
    # a `drop` needs its key.
    kept = [r for r in inputs.approved_relations if r["type"] in DECISIONS
            and r.get("relation_id") not in checked_ids and r["provenance"].get("evidence_file") in own_files]
    rows = {r.get("relation_id") or line_key(r): r for r in (*stored, *kept, *checked)}
    if not any(r["type"] in DECISIONS and r.get("resolves") for r in rows.values()):
        return []
    manifest = list(manifest)
    metas = {r["doc_id"]: r for r in manifest if r.get("doc_id") and r["doc_id"] != own_id}
    without = {doc_id: r for doc_id, r in metas.items()
               if not (is_separate(doc_id, r) and r.get("parent_doc_id") == own_id)}
    metas[own_id] = {"doc_id": own_id, **merged_meta}
    notes = lapse_notes(metas, list(rows.values()))
    if not notes:
        return []
    before = lapse_notes(without, [r for r in stored if r["source_doc_id"].partition("__pl")[0] != own_id])
    # As the store stands today. `before` has no row of this document, so a change it records would look gone there
    # also when this approval is what takes it away, or gives it another id.
    held = lapse_notes({r["doc_id"]: r for r in manifest if r.get("doc_id")}, list(inputs.approved_relations))
    own_root = family_root(own_id, metas)
    out = []
    for rid, note in notes.items():
        row = rows[rid]
        here = rid in checked_ids or row["provenance"].get("evidence_file") in own_files
        if not (here or family_root(target_of(row)[0], metas) == own_root
                or note != before.get(rid) or note != held.get(rid)):
            continue
        detail = f"{detail_of(rid, *note)}. {_where_to_drop(row, here, manifest)}"
        out.append(item(CODE, line_key(row), detail, severity=WARN, kind="relation"))
    return out
