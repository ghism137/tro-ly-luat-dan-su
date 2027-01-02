"""B5 helper: apply reviewer decisions and additions to `proposed.relations.jsonl` lines."""

from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Collection, Iterable, Mapping

from intake.b4_relations import line_key
from intake.b4_suspension import check_human_link
from intake.b4_values import check_value
from intake.b5_review import ApproveError, Review
from intake.schemas import validate

_WHERE = "proposed.relations.jsonl dòng "
_HEX16 = re.compile(r"^[0-9a-f]{16}$")


def _check_override_proof(key: str, proof: Mapping, today: dt.date | None, files) -> None:
    method = proof.get("method")
    if method == "human":
        if today is not None:
            failure = check_human_link(proof, today, link_flagged=bool(files and files.link_flagged))
            if failure:
                raise ApproveError(f"override {key}: {failure[0]}: {failure[1]}")
    elif method in ("file_text", "source_page"):
        if files is not None:
            failure = check_value("", "", proof, files, method=method)
            if failure:
                raise ApproveError(f"override {key}: {failure[0]}: {failure[1]}")
    else:
        raise ApproveError(f"override {key}: unaffected_by do người duyệt ghi, không dùng method={method}")


def _validate_unaffected(key: str, added: object, today: dt.date | None) -> list[dict]:
    if not isinstance(added, list) or not added or not all(isinstance(x, Mapping) for x in added):
        raise ApproveError(f"override {key}: unaffected_by phải là danh sách khác rỗng")
    out = []
    for entry in added:
        if set(entry) != {"resolves", "note", "checked_at"}:
            raise ApproveError(f"override {key}: mỗi mục unaffected_by cần resolves, note, checked_at")
        res = entry["resolves"]
        if not isinstance(res, Mapping) or set(res) != {"change", "from"}:
            raise ApproveError(f"override {key}: resolves phải gồm change và from")
        if res["change"] is not None and (not isinstance(res["change"], str) or not _HEX16.fullmatch(res["change"])):
            raise ApproveError(f"override {key}: resolves.change phải là relation_id 16 ký tự hex hoặc null")
        try:
            dt.date.fromisoformat(res["from"] or "")
        except ValueError:
            raise ApproveError(f"override {key}: resolves.from không phải ngày có thật") from None
        note = entry["note"]
        if not isinstance(note, str) or not note.strip():
            raise ApproveError(f"override {key}: unaffected_by.note không được trống")
        try:
            checked = dt.date.fromisoformat(entry["checked_at"] or "")
        except ValueError:
            raise ApproveError(f"override {key}: unaffected_by.checked_at không phải ngày có thật") from None
        if today is not None and checked > today:
            raise ApproveError(f"override {key}: unaffected_by.checked_at sau ngày kiểm")
        out.append({"resolves": {"change": res["change"], "from": res["from"]}, "note": note,
                    "checked_at": entry["checked_at"]})
    return out


def relation_lines(lines: list[str], review: Review, items: list[dict], *, today: dt.date | None = None,
                   files=None, bare: Collection[str] = ()) -> tuple[list[str], set[int]]:
    """The lines after the decisions, and the numbers (from 1) of those a reviewer wrote. `bare`: keys of stored rows
    that a `drop` removes although no line proposes them."""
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
        if not found and action == "drop" and key in bare:
            continue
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
            elif set(decision["value"]) == {"unaffected_by"}:
                if existing.get("type") != "guides":
                    raise ApproveError(f"override {key}: chỉ thêm unaffected_by cho quan hệ guides")
                _check_override_proof(key, decision["provenance"], today, files)
                added_un = _validate_unaffected(key, decision["value"].get("unaffected_by"), today)
                row = {**existing, "unaffected_by": [*(existing.get("unaffected_by") or []), *added_un]}
                row.pop("relation_id", None)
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


def preserve_unaffected(relations: list[dict], approved: Iterable[Mapping],
                        dropped_unaffected: Collection[str], own_files: Collection[str] = ()) -> list[dict]:
    """Keep stored `unaffected_by` on re-approved `guides` rows unless explicitly dropped; merge new ones."""
    stored = {r["relation_id"]: r for r in approved if r.get("type") == "guides" and r.get("unaffected_by")}
    if not stored:
        return relations
    kept_ids = {rel["relation_id"] for rel in relations}
    for rid, old_rel in stored.items():
        if (old_rel["provenance"].get("evidence_file") in own_files
                and rid not in kept_ids and rid not in dropped_unaffected):
            key = line_key(old_rel)
            raise ApproveError(
                f"dòng {key} đang giữ unaffected_by không còn trong bản mới: giữ lại dòng đó, "
                f"hoặc drop bằng key {key}|unaffected_by"
            )
    out = []
    for rel in relations:
        rid = rel["relation_id"]
        if rel["type"] != "guides" or rid in dropped_unaffected or rid not in stored:
            out.append(rel)
            continue
        old_list = stored[rid]["unaffected_by"]
        merged: list[dict] = [dict(x) for x in old_list]
        by_res = {(x["resolves"]["change"], x["resolves"]["from"]): x for x in merged}
        for entry in rel.get("unaffected_by") or ():
            rkey = (entry["resolves"]["change"], entry["resolves"]["from"])
            if rkey in by_res:
                if by_res[rkey] != entry:
                    raise ApproveError(f"unaffected_by trên {line_key(rel)} cho {rkey} khác bản đang lưu; "
                                       "drop trước khi ghi lại")
            else:
                merged.append(dict(entry))
                by_res[rkey] = entry
        updated = {**rel, "unaffected_by": merged}
        if errors := validate("relation.schema.json", updated):
            raise ApproveError("unaffected_by không đạt schema: " + "; ".join(errors))
        out.append(updated)
    return out
