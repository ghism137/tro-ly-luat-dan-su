"""B5: apply the field decisions of a review to the merged meta (spec 001 FR-014, FR-015)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping

from intake.b4_check import same_number
from intake.b4_expiry import EXCEPTION, OWN, ends_own_part, has_self_expiry
from intake.b4_expiry_dates import effective_exception_failure
from intake.b4_merge import walk
from intake.b4_retro_resched import RETROACTIVE, retroactive_failure
from intake.b4_values import Files, check_value, exception_failure, has_outer_space
from intake.b5_review import ApproveError, check_human
from intake.locators import contains

# Fields a reviewer may set. The others are written by code from B1 and the catalog, and build the paths.
# `precedent`, `judgment` and `guidance` are left out: B4 has no check of their content to hold an override to.
EDITABLE = frozenset({
    "official_number", "issued_date", "issuer", "signers", "official_title", "short_name", "valid_from", "valid_to",
    "status", "consolidates", "consolidated_through", "parent_doc_id", "effective_exceptions", "expiry_exceptions",
    "retroactive",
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


def _check_file_proof(key: str, item_proof: Mapping, files: Files) -> None:
    method, source = item_proof.get("method"), item_proof.get("evidence_file")
    if method == "human":
        raise ApproveError(f"override {key}: mục này cần câu trích trong file, không dùng method=human")
    if (method == "file_text" and source != files.text_name) or (method == "source_page" and source not in files.pages):
        raise ApproveError(f"override {key}: evidence_file không đúng với method={method}")


def check_effective_exception(key: str, decision: Mapping, files: Files, nodes: list,
                              *, meta_valid_from: str | None = None, require_valid_to: bool = True) -> dict:
    """Validate an `effective_exceptions` item added via `override` (spec 001 FR-031)."""
    value, proof = decision["value"], decision["provenance"]
    if (not isinstance(value, Mapping) or not {"locators", "valid_from"} <= set(value)
            or not set(value) <= {"locators", "valid_from", "valid_to", "provenance"}):
        raise ApproveError(f"override {key}: cần value {{locators, valid_from[, valid_to]}}")
    if require_valid_to and value.get("valid_to") is None:
        raise ApproveError(f"override {key}: cần valid_to cho mục effective_exceptions")
    if "|" in key:
        target_loc = key.split("|", 1)[1]
        locs = value.get("locators") or ()
        if not any(contains(p, target_loc) for p in locs):
            raise ApproveError(f"override {key}: locators phải chứa vị trí {target_loc}")
    item_proof = dict(value.get("provenance") or proof)
    _check_file_proof(key, item_proof, files)
    entry = {"locators": value["locators"], "valid_from": value["valid_from"], "provenance": item_proof,
             **({"valid_to": value["valid_to"]} if value.get("valid_to") is not None else {})}
    tree = {node["locator"] for node in walk(nodes)}
    if failure := effective_exception_failure(entry, files, tree, method=item_proof["method"],
                                             meta_valid_from=meta_valid_from):
        raise ApproveError(f"override {key}: {failure[0]}: {failure[1]}")
    return entry


def check_retroactive(key: str, decision: Mapping, files: Files, nodes: list, *, valid_from: str | None) -> dict:
    """Validate a `retroactive` item added via `override` (spec 001 FR-035)."""
    value, proof = decision["value"], decision["provenance"]
    if (not isinstance(value, Mapping) or not {"locators", "applies_from", "condition"} <= set(value)
            or not set(value) <= {"locators", "applies_from", "condition", "provenance"}):
        raise ApproveError(f"override {key}: cần value {{locators, applies_from, condition}}")
    item_proof = dict(value.get("provenance") or proof)
    _check_file_proof(key, item_proof, files)
    entry = {"locators": value["locators"], "applies_from": value["applies_from"],
             "condition": value["condition"], "provenance": item_proof}
    tree = {node["locator"] for node in walk(nodes)}
    if failure := retroactive_failure(entry, files, tree, method=item_proof["method"], valid_from=valid_from):
        raise ApproveError(f"override {key}: {failure[0]}: {failure[1]}")
    return entry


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
    if name in ("effective_exceptions", "expiry_exceptions", "retroactive"):
        kept = [entry for entry in meta.get(name, ()) if entry != old]
        meta.pop(name, None)
        if kept:
            meta[name] = kept
    else:
        kept = [e for e in meta.get("precedent", {}).get(name, ()) if e != old]
        meta.pop("precedent", None)
        if kept:
            meta["precedent"] = {name: kept}


def apply_special_override(meta: dict, key: str, codes: set[str], decision: Mapping, files: Files,
                           nodes: list, text: str) -> bool:
    """Apply `override` on `effective_exceptions|{loc}`, `expiry_with_exception`, or `retroactive_missing`."""
    if decision["action"] != "override":
        return False
    if codes == {OWN} and key.startswith("effective_exceptions|"):
        meta.setdefault("effective_exceptions", []).append(
            check_effective_exception(key, decision, files, nodes, meta_valid_from=meta.get("valid_from")))
        return True
    if (EXCEPTION in codes and isinstance(decision["value"], Mapping) and "condition" in decision["value"]):
        if meta.get("valid_to") is None and not (has_self_expiry(text, nodes, meta)
                                                 or ends_own_part(text, nodes, meta, key)):
            raise ApproveError(f"override {key}: câu không nói chính văn bản này hết hiệu lực; thêm exceptions "
                               "vào quan hệ repeals/replaces")
        meta.setdefault("expiry_exceptions", []).append(check_expiry_exception(key, decision, files, nodes))
        return True
    if RETROACTIVE in codes:
        meta.setdefault("retroactive", []).append(
            check_retroactive(key, decision, files, nodes, valid_from=meta.get("valid_from")))
        return True
    return False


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
        if name not in ("effective_exceptions", "expiry_exceptions", "retroactive", "yeu_to_quyet_dinh") or (
                action == "override" and name[0] == "y"):
            raise ApproveError(f"{action} {key}: chưa hỗ trợ, hãy sửa proposed.meta.json rồi chạy lại B4")
        if action == "override":
            if name == "effective_exceptions":
                new = check_effective_exception(key, decision, files, nodes,
                                              meta_valid_from=meta.get("valid_from"), require_valid_to=False)
            elif name == "retroactive":
                new = check_retroactive(key, decision, files, nodes, valid_from=meta.get("valid_from"))
            else:
                new = check_expiry_exception(key, decision, files, nodes)
        else:
            new = None
        _without(meta, name, old)
        if new:
            meta.setdefault(name, []).append(new)
    elif action == "override" and name in ("effective_exceptions", "expiry_exceptions", "retroactive"):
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
