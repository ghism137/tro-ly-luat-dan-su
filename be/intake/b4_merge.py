"""Merge the B2 and B3 values that pass their check; a value that fails never reaches `merged_meta`."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace

from intake.b4_dates import signing_valid_from
from intake.b4_expiry_dates import effective_exception_failure
from intake.b4_items import WARN, item, proof_extra
from intake.b4_retro_resched import check_retroactive_vs_valid_from, retroactive_failure
from intake.b4_suspension import is_suspension
from intake.b4_values import Files, check_value, exception_failure, has_outer_space
from intake.evidence import contains_quote
from intake.schemas import validate

_B2_FIELDS = ("official_number", "issued_date", "issuer", "signers")
# Proposed values that are compared with code's own value and never merged from B3.
_COMPARED = ("doc_type", "is_consolidated", "status")
_HOLDING_SECTIONS = ("al-khai-quat", "al-noi-dung")


@dataclass
class Merge:
    meta: dict = field(default_factory=dict)
    provenance: dict = field(default_factory=dict)
    items: list[dict] = field(default_factory=list)


def walk(nodes: Iterable[Mapping]):
    for node in nodes:
        yield node
        yield from walk(node.get("children", ()))


def _reject(out: Merge, key: str, value: object, proof: Mapping | None, failure: tuple[str, str]) -> None:
    out.items.append(item(failure[0], key, failure[1], **proof_extra(value, proof)))


def _agent_value(out: Merge, key: str, value: object, proof: Mapping) -> None:
    out.items.append(item("agent_value", key, "Giá trị do agent trích, người duyệt cần xem", severity=WARN,
                          **proof_extra(value, proof)))


def merge_b2(out: Merge, fields: Mapping, files: Files) -> None:
    files = replace(files, notes=())  # B2 reads `text.md` only
    for name in _B2_FIELDS:
        entry = fields.get(name)
        if not entry or entry["value"] is None:
            continue
        value, proof = entry["value"], entry.get("provenance")
        failure = check_value(name, value, proof, files, method="file_text")
        if failure is None and proof["evidence_file"] != files.text_name:
            failure = "evidence_not_found", "B2 chỉ được trích từ file văn bản"
        if failure:
            _reject(out, name, value, proof, failure)
        else:
            out.meta[name], out.provenance[name] = value, dict(proof)


def merge_b3(out: Merge, proposed: Mapping, files: Files, nodes: list[dict], doc_type: str) -> None:
    """Fields B2 already proved are kept; `proposed` has passed `proposed-meta.schema.json`."""
    ordered = sorted(proposed["fields"].items(), key=lambda pair: (pair[0] != "valid_from", pair[0]))
    for name, entry in ordered:
        value, proof = entry["value"], entry.get("provenance")
        if name == "effective_exceptions":
            _exceptions(out, value, files, nodes)
        elif name == "expiry_exceptions":
            _expiry_exceptions(out, value, files, nodes)
        elif name == "retroactive":
            _retroactive(out, value, files, nodes)
        elif name == "yeu_to_quyet_dinh":
            _holdings(out, value, files, nodes, doc_type)
        elif value is None:
            continue
        else:
            failure = check_value(name, value, proof, files, method="agent",
                                  issued_date=out.meta.get("issued_date"), doc_type=doc_type,
                                  official_number=out.meta.get("official_number"))
            if not failure and name == "is_consolidated" and value is not (doc_type == "vbhn"):
                failure = "value_mismatch", "is_consolidated trái với doc_type của B1"
            if failure:
                _reject(out, name, value, proof, failure)
            if name == "doc_type" and value != doc_type:
                out.items.append(item("doc_type_mismatch", name, f"B1 suy ra {doc_type}, giữ giá trị của B1",
                                      severity=WARN, **proof_extra(value, proof)))
            if not failure and name not in _COMPARED and name not in out.meta:
                out.meta[name], out.provenance[name] = value, dict(proof)
                _agent_value(out, name, value, proof)
    for conflict in proposed["conflicts"]:
        if is_suspension(conflict):
            continue  # it blocks, and is queued even when the proposal is unusable (`b4_suspension`)
        out.items.append(item("agent_conflict", conflict["field"], conflict["detail"], severity=WARN))


def _exceptions(out: Merge, entries: list, files: Files, nodes: list[dict]) -> None:
    locators = {node["locator"] for node in walk(nodes)}
    kept = []
    for i, entry in enumerate(entries or []):
        key, proof = f"effective_exceptions[{i}]", entry["provenance"]
        failure = effective_exception_failure(entry, files, locators, method="agent",
                                              meta_valid_from=out.meta.get("valid_from"))
        if failure:
            _reject(out, key, entry, proof, failure)
        else:
            kept.append(entry)
            _agent_value(out, key, entry, proof)
    if kept:
        out.meta["effective_exceptions"] = kept


def _retroactive(out: Merge, entries: list, files: Files, nodes: list[dict]) -> None:
    locators = {node["locator"] for node in walk(nodes)}
    kept = []
    for i, entry in enumerate(entries or []):
        key, proof = f"retroactive[{i}]", entry["provenance"]
        failure = retroactive_failure(entry, files, locators, method="agent", valid_from=out.meta.get("valid_from"))
        if failure:
            _reject(out, key, entry, proof, failure)
        else:
            kept.append(entry)
            _agent_value(out, key, entry, proof)
    if kept:
        out.meta["retroactive"] = kept


def _expiry_exceptions(out: Merge, entries: list, files: Files, nodes: list[dict]) -> None:
    locators = {node["locator"] for node in walk(nodes)}
    kept = []
    for i, entry in enumerate(entries or []):
        key, proof = f"expiry_exceptions[{i}]", entry["provenance"]
        failure = exception_failure(entry, files, locators, method="agent", target_in_tree=True)
        if failure:
            _reject(out, key, entry, proof, failure)
        else:
            kept.append(entry)
            _agent_value(out, key, entry, proof)
    if kept:
        out.meta["expiry_exceptions"] = kept


def _holdings(out: Merge, entries: list, files: Files, nodes: list[dict], doc_type: str) -> None:
    """`yeu_to_quyet_dinh` of an án lệ: each quote stands in "Khái quát" or "Nội dung án lệ" (data-model §10)."""
    if not entries:
        return
    if doc_type != "an_le":
        out.items.append(item("schema", "yeu_to_quyet_dinh", "Chỉ án lệ mới có yếu tố quyết định"))
        return
    sections = [files.text[n["char_start"]:n["char_end"]] for n in walk(nodes) if n["locator"] in _HOLDING_SECTIONS]
    kept = []
    for i, entry in enumerate(entries):
        key, quote = f"yeu_to_quyet_dinh[{i}]", entry["evidence"]
        proof = {"method": "agent", "evidence": quote, "evidence_file": files.text_name}
        if has_outer_space(entry["yeu_to"]):
            _reject(out, key, entry, proof, ("schema", "Giá trị có khoảng trắng ở đầu, cuối"))
        elif not any(contains_quote(section, quote) for section in sections):
            _reject(out, key, entry, proof, ("evidence_not_found", "Câu trích không có trong mục Khái quát, Nội dung án lệ"))
        else:
            kept.append(entry)
            _agent_value(out, key, entry, proof)
    if kept:
        out.meta["precedent"] = {"yeu_to_quyet_dinh": kept}


def usable_proposal(out: Merge, proposed: Mapping | None) -> Mapping | None:
    """`proposed` when it passes its schema; else queue the errors and use none of it."""
    if proposed is None:
        return None
    errors = validate("proposed-meta.schema.json", proposed)
    for error in errors:
        path, _, rule = error.partition(": ")
        out.items.append(item("schema", path, f"proposed.meta.json: {rule}"))
    return None if errors else proposed


def merge_sources(out: Merge, fields: Mapping, proposed: Mapping | None, files: Files, nodes: list[dict],
                  doc_type: str) -> None:
    """Merge B2, B3, and signing-date `valid_from` when `issued_date` is proven (spec 002 FR-016 item 13)."""
    merge_b2(out, fields, files)
    if proposed:
        # parent_doc_id has a code default of None, which a proven value replaces.
        del out.meta["parent_doc_id"]
        merge_b3(out, proposed, files, nodes, doc_type)
        out.meta.setdefault("parent_doc_id", None)
    if "valid_from" not in out.meta and out.meta.get("issued_date") and "issued_date" in out.provenance:
        if quote := signing_valid_from(files.text, nodes, doc_type, out.meta.get("official_number")):
            out.meta["valid_from"] = out.meta["issued_date"]
            out.provenance["valid_from"] = {"method": "file_text", "evidence": quote,
                                              "evidence_file": files.text_name}
    out.items += check_retroactive_vs_valid_from(out)
