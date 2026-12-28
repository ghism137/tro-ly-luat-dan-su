"""`contract_types` of each chunk (spec 002 T038; FR-010, data-model §6 and §8, research R15).

    tag(entries, known, rows) -> warnings; sets `contract_types` on the chunks of `entries`

A row of `contract_requirements.json` names a position of an original document. It is used only when a person verified
it and its quote stands in the unit at that position, or in the introduction of the unit holding it (the sibling units
prove nothing). The quote is checked on the original; when the original gave no chunk, on each consolidated text by
itself. A used row tags every chunk that overlaps the position (research R14) in the original and in the consolidated
texts of it. The tags of the meta are kept. A row that tags nothing is warned about.
"""

from __future__ import annotations

from collections.abc import Iterator

from intake.evidence import contains_quote
from intake.locators import contains, depth, overlaps

from .v2_validity import Entry

_NO_UNIT, _NO_QUOTE, _OK = 0, 1, 2  # the higher value is the closer to a proof


def tag(entries: list[Entry], known: dict[str, dict], rows: list[dict]) -> list[dict]:
    """`entries`: the built documents. `known`: manifest records by `doc_id`. `rows`: schema-valid requirements."""
    documents: dict[str, list[Entry]] = {}  # document -> its own entry and those of its appendix files
    for entry in entries:
        meta = entry.meta
        owner = meta["parent_doc_id"] if meta["doc_type"] == "phu_luc" else meta["doc_id"]
        documents.setdefault(owner, []).append(entry)
    found = [set(chunk.get("contract_types") or ()) | set(entry.meta.get("contract_types") or ())
             for entry in entries for chunk in entry.chunks]
    chunks = [chunk for entry in entries for chunk in entry.chunks]
    tags = {chunk["chunk_id"]: own for chunk, own in zip(chunks, found)}

    warnings = []
    for row in sorted(rows, key=lambda r: (r["doc_id"], r["locator"], r["contract_type"], r["evidence"])):
        def warn(code: str, about: str = row["doc_id"]) -> None:
            warnings.append({"code": code, "detail": f"{row['contract_type']} {row['locator']}", "doc_id": about})

        doc_id = row["doc_id"]
        if not row.get("verified_by"):
            warn("contract_type_not_verified")
            continue
        if known.get(doc_id, {}).get("is_consolidated"):
            warn("contract_type_doc_is_consolidated")
            continue
        try:
            depth(row["locator"])
        except ValueError:  # the schema lets through a reversed range
            warn("contract_type_bad_locator")
            continue
        consolidated = sorted(other for other in documents
                              if known[other]["is_consolidated"] and known[other].get("consolidates") == doc_id)
        versions = ([doc_id] if doc_id in documents else []) + consolidated
        if not versions:
            warn("contract_type_document_not_built")
            continue
        checked = versions[:1] if doc_id in documents else consolidated
        proof = {other: max(_proof(entry, row) for entry in documents[other]) for other in checked}
        for other, result in proof.items():
            if result != _OK:
                warn("contract_type_evidence_not_found" if result == _NO_QUOTE else "contract_type_locator_not_found",
                     other)
        if doc_id in documents:
            targets = versions if proof[doc_id] == _OK else []
        else:
            targets = [other for other in checked if proof[other] == _OK]
        if not targets:
            continue
        hit = [chunk["chunk_id"] for other in targets for entry in documents[other] for chunk in entry.chunks
               if overlaps(row["locator"], chunk["chunk_id"].split("#")[1])]
        for chunk_id in hit:
            tags[chunk_id].add(row["contract_type"])
        if not hit:
            warn("contract_type_not_attached")

    for chunk in chunks:
        if tags[chunk["chunk_id"]]:
            chunk["contract_types"] = sorted(tags[chunk["chunk_id"]])
    return warnings


def _units(nodes: list[dict], parent: dict | None = None) -> Iterator[tuple[dict, dict | None]]:
    for node in nodes:
        if node["level"] != "mo-dau":
            yield node, parent
            yield from _units(node.get("children") or [], node)


def _proof(entry: Entry, row: dict) -> int:
    """Is the quote of `row` in the unit at its position, or in the introduction of the parent unit?"""
    position = row["locator"]
    named = [(node, parent) for node, parent in _units(entry.nodes)
             if depth(node["locator"]) == depth(position) and contains(position, node["locator"])]
    if not named:
        return _NO_UNIT
    spans = [(named[0][0]["char_start"], named[-1][0]["char_end"])]  # the units of a range stand side by side
    parent = named[0][1]
    if parent:
        spans.append((parent["char_start"], parent["children"][0]["char_start"]))
    return _OK if any(contains_quote(entry.text[a:b], row["evidence"]) for a, b in spans) else _NO_QUOTE
