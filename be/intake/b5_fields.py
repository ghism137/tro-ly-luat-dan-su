"""B5: apply the field decisions of a review to the merged meta (spec 001 FR-014, FR-015)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping

from intake.b4_check import same_number
from intake.b4_merge import walk
from intake.b4_values import Files, check_value, exception_failure, has_outer_space
from intake.b5_review import ApproveError, check_human
from intake.evidence import read_effective_date

# Fields a reviewer may set. The others are written by code from B1 and the catalog, and build the paths.
# `precedent`, `judgment` and `guidance` are left out: B4 has no check of their content to hold an override to.
EDITABLE = frozenset({
    "official_number", "issued_date", "issuer", "signers", "official_title", "short_name", "valid_from", "valid_to",
    "status", "consolidates", "consolidated_through", "parent_doc_id", "effective_exceptions", "expiry_exceptions",
})
BY_PERSON = frozenset({"status", "valid_from", "valid_to"})  # FR-014: may be checked by link instead of a quote
BY_PERSON_IF_BLANK = ("official_number", "issued_date")  # FR-014: by link only when the file left them empty
REJECTED = frozenset({"evidence_not_found", "value_mismatch", "schema"})
_DROPPABLE = REJECTED | {"doc_type_mismatch", "agent_conflict"}


def blank_fields(issues: Iterable[Mapping]) -> frozenset[str]:
    """The fields B2 reported as left empty by the file (`field_blank_in_text`)."""
    details = [issue["detail"] for issue in issues if issue["code"] == "field_blank_in_text"]
    return frozenset(name for name in BY_PERSON_IF_BLANK if any(d.startswith(f"{name}:") for d in details))


def _check_blank(name: str, value: object, blank: frozenset[str], current: object, catalog_number: str) -> None:
    """The extra conditions of `method=human` for the number and the issue date (FR-014)."""
    if name not in blank:
        raise ApproveError(f"override {name}: method=human chỉ dùng khi file để trống trường này "
                           "(B2 không báo field_blank_in_text), cần câu trích")
    if current is not None:
        raise ApproveError(f"override {name}: method=human không dùng được, meta ghép đã có giá trị từ câu trích")
    if name == "official_number" and not (
            isinstance(value, str) and catalog_number and same_number(value, catalog_number)):
        raise ApproveError(f"override {name}: method=human cần số hiệu trùng official_number của danh mục "
                           f"({catalog_number!r})")


def check_override(name: str, decision: Mapping, files: Files, *, today: dt.date, blank: frozenset[str] = frozenset(),
                   current: object = None, catalog_number: str = "", issued_date: str | None = None,
                   doc_type: str | None = None, official_number: str | None = None) -> None:
    """`blank`, `current` (merged value), `catalog_number` matter only for `BY_PERSON_IF_BLANK`."""
    value, proof = decision["value"], decision["provenance"]
    if has_outer_space(value):
        raise ApproveError(f"override {name}: giá trị có khoảng trắng hoặc xuống dòng ở đầu, cuối")
    if proof["method"] == "human":
        if name in BY_PERSON_IF_BLANK:
            _check_blank(name, value, blank, current, catalog_number)
        elif name not in BY_PERSON:
            raise ApproveError(f"override {name}: method=human chỉ dùng cho status, valid_from, valid_to, và "
                               "official_number, issued_date khi file để trống")
        check_human(proof, today=today, link_flagged=files.link_flagged)
        return
    method, source = proof["method"], proof.get("evidence_file")
    if (method == "file_text" and source != files.text_name) or (method == "source_page" and source not in files.pages):
        raise ApproveError(f"override {name}: evidence_file không đúng với method={method}")
    failure = check_value(name, value, proof, files, method=method, issued_date=issued_date, doc_type=doc_type,
                          official_number=official_number)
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


def check_expiry_exception(key: str, decision: Mapping, files: Files, nodes: list) -> dict:
    """Validate an `expiry_exceptions` item added via `override` on `expiry_with_exception`/`expiry_exceptions[i]`."""
    value, proof = decision["value"], decision["provenance"]
    if (not isinstance(value, Mapping) or not {"locators", "condition"} <= set(value)
            or not set(value) <= {"locators", "condition", "until", "provenance"}):
        raise ApproveError(f"override {key}: cần value {{locators, condition, until}}")
    item_proof = dict(value.get("provenance") or proof)
    if item_proof.get("method") == "human":
        raise ApproveError(f"override {key}: ngoại lệ hết hiệu lực cần câu trích trong file, không dùng method=human")
    entry = {"locators": value["locators"], "condition": value["condition"],
             "until": value.get("until"), "provenance": item_proof}
    tree = {node["locator"] for node in walk(nodes)}
    if failure := exception_failure(entry, files, tree, method=item_proof["method"], target_in_tree=True):
        raise ApproveError(f"override {key}: {failure[0]}: {failure[1]}")
    return entry


def _without(meta: dict, name: str, old: object) -> None:
    if name in ("effective_exceptions", "expiry_exceptions"):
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
                *, today: dt.date, blank: frozenset[str] = frozenset(), catalog_number: str = "") -> None:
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
        if name not in ("effective_exceptions", "expiry_exceptions", "yeu_to_quyet_dinh") or (
                action == "override" and name[0] == "y"):
            raise ApproveError(f"{action} {key}: chưa hỗ trợ, hãy sửa proposed.meta.json rồi chạy lại B4")
        if action == "override":
            new = (_check_exception(key, decision, files, nodes) if name == "effective_exceptions"
                   else check_expiry_exception(key, decision, files, nodes))
        else:
            new = None
        _without(meta, name, old)
        if new:
            meta.setdefault(name, []).append(new)
    elif action == "override" and name in ("effective_exceptions", "expiry_exceptions"):
        raise ApproveError(f"override {key}: sửa từng mục theo key {name}[i]")
    elif action == "drop":
        # A rejected value leaves alone the proven one another step put in the same field.
        if codes <= REJECTED and all("value" not in e or e["value"] != meta.get(name) for e in entries):
            return
        meta.pop(name, None)
        provenance.pop(name, None)
        if name in ("valid_to", "parent_doc_id"):
            meta[name] = None
    else:
        check_override(name, decision, files, today=today, blank=blank, current=meta.get(name),
                       catalog_number=catalog_number, issued_date=meta.get("issued_date"),
                       doc_type=meta.get("doc_type"), official_number=meta.get("official_number"))
        meta[name], provenance[name] = decision["value"], dict(decision["provenance"])
