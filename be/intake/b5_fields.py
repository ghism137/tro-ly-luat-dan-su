"""B5: apply the field decisions of a review to the merged meta (spec 001 FR-014, FR-015)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping

from intake.b4_merge import walk
from intake.b4_values import Files, check_value, has_outer_space
from intake.b5_review import ApproveError, check_human
from intake.evidence import read_effective_date

# Fields a reviewer may set. The others are written by code from B1 and the catalog, and build the paths.
# `precedent`, `judgment` and `guidance` are left out: B4 has no check of their content to hold an override to.
EDITABLE = frozenset({
    "official_number", "issued_date", "issuer", "signers", "official_title", "short_name", "valid_from", "valid_to",
    "status", "consolidates", "consolidated_through", "parent_doc_id", "effective_exceptions",
})
BY_PERSON = frozenset({"status", "valid_from", "valid_to"})  # FR-014: may be checked by link instead of a quote
REJECTED = frozenset({"evidence_not_found", "value_mismatch", "schema"})
_DROPPABLE = REJECTED | {"doc_type_mismatch", "agent_conflict"}


def check_override(name: str, decision: Mapping, files: Files, *, today: dt.date) -> None:
    value, proof = decision["value"], decision["provenance"]
    if has_outer_space(value):
        raise ApproveError(f"override {name}: giá trị có khoảng trắng hoặc xuống dòng ở đầu, cuối")
    if proof["method"] == "human":
        if name not in BY_PERSON:
            raise ApproveError(f"override {name}: method=human chỉ dùng cho status, valid_from, valid_to")
        check_human(proof, today=today, link_flagged=files.link_flagged)
        return
    method, source = proof["method"], proof.get("evidence_file")
    if (method == "file_text" and source != files.text_name) or (method == "source_page" and source not in files.pages):
        raise ApproveError(f"override {name}: evidence_file không đúng với method={method}")
    failure = check_value(name, value, proof, files, method=method)
    if failure:
        raise ApproveError(f"override {name}: {failure[0]}: {failure[1]}")


def _check_exception(key: str, decision: Mapping, files: Files, nodes: list) -> dict:
    """The entry an override of `effective_exceptions[i]` puts in; checked like B4 checks B3's."""
    value, proof = decision["value"], decision["provenance"]
    if not isinstance(value, Mapping) or set(value) != {"locators", "valid_from"} or proof["method"] == "human":
        raise ApproveError(f"override {key}: cần value {{locators, valid_from}} và câu trích trong văn bản")
    check_override("", {"value": value["valid_from"], "provenance": proof}, files, today=dt.date.max)
    read = read_effective_date(proof["evidence"])
    locators = {node["locator"] for node in walk(nodes)}
    if (read is None or read.isoformat() != value["valid_from"]
            or not all(place in locators for place in value["locators"])):
        raise ApproveError(f"override {key}: ngày hoặc vị trí không khớp câu trích, cấu trúc")
    return {**value, "provenance": dict(proof)}


def _without(meta: dict, name: str, old: object) -> None:
    if name == "effective_exceptions":
        kept = [entry for entry in meta.get(name, ()) if entry != old]
        meta.pop(name, None)
        if kept:
            meta[name] = kept
    else:
        kept = [e for e in meta.get("precedent", {}).get(name, ()) if e != old]
        meta.pop("precedent", None)
        if kept:
            meta["precedent"] = {name: kept}


def apply_field(meta: dict, provenance: dict, decision: Mapping, entries: list, files: Files, nodes: list,
                *, today: dt.date) -> None:
    """One `override` or `drop` on a field key other than `status`; `entries`: the report entries of that key."""
    key, action = decision["key"], decision["action"]
    name, indexed = key.partition("[")[0], "[" in key
    codes = {entry["code"] for entry in entries}
    old = next((entry["value"] for entry in entries if "value" in entry), None)
    if name not in EDITABLE and name != "yeu_to_quyet_dinh":
        if action == "drop" and codes <= _DROPPABLE:
            return  # the value was never merged
        raise ApproveError(f"{action} {key}: trường này do code ghi, không sửa trong review.json ({sorted(codes)})")
    if indexed:
        if name not in ("effective_exceptions", "yeu_to_quyet_dinh") or (action == "override" and name[0] == "y"):
            raise ApproveError(f"{action} {key}: chưa hỗ trợ, hãy sửa proposed.meta.json rồi chạy lại B4")
        new = _check_exception(key, decision, files, nodes) if action == "override" else None
        _without(meta, name, old)
        if new:
            meta.setdefault(name, []).append(new)
    elif action == "override" and name == "effective_exceptions":
        raise ApproveError(f"override {key}: sửa từng mục theo key effective_exceptions[i]")
    elif action == "drop":
        # A rejected value leaves alone the proven one another step put in the same field.
        if codes <= REJECTED and all("value" not in e or e["value"] != meta.get(name) for e in entries):
            return
        meta.pop(name, None)
        provenance.pop(name, None)
        if name in ("valid_to", "parent_doc_id"):
            meta[name] = None
    else:
        check_override(name, decision, files, today=today)
        meta[name], provenance[name] = decision["value"], dict(decision["provenance"])
