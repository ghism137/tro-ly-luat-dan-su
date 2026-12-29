"""Where the store lacks support (spec 002 FR-035, research R14). Pure functions; nothing here blocks a document.

    find_gaps(result, catalog, as_of) -> {"amender_not_ingested": [...], "current_text_missing": [...],
                                          "possible_replacement": [...], "amending_rows_without_target": [...],
                                          "amendment_position_unknown": [...],
                                          "amending_clause_expired": [...], "amending_clause_unresolved": [...]}

    amending_clause_expired      {"doc_id", "locator", "valid_to", "targets": [doc_id], "relation_ids"}
    amending_clause_unresolved   {"doc_id", "locator", "reason"}

The last two are the clauses that only change other laws (FR-037), found by `v2_amending` while the chunks were dated.
`result` is a `v2_build.BuildResult`; `catalog` the rows of `catalog.csv`, or `None` when it cannot be read (then only
`relations.jsonl` is looked at). Rows marked `bo_qua` do not count (FR-028). `as_of` is the day of the run.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from intake.catalog import row_doc_id
from intake.check_catalog import NUMBER
from intake.ids import doc_id_from_number, doc_type_from_number
from intake.locators import depth, overlaps, position_unknown

from .v2_validity import CHANGES, target_of

_RELATED = "Liên quan:"
_AMENDING = "Sửa đổi"
_YEAR = re.compile(r"/([0-9]{4})/")


def find_gaps(result, catalog: list[dict] | None, as_of: date) -> dict[str, list[dict]]:
    metas = {meta["doc_id"]: meta for meta in result.manifest.documents}
    rows = [row for row in catalog or [] if row["download_status"] != "bo_qua"]
    missing, replaced, unnamed = _amenders(result, metas, catalog, rows)
    return {"amender_not_ingested": missing, "current_text_missing": _current_text(result, metas, as_of),
            "possible_replacement": replaced, "amending_rows_without_target": unnamed,
            "amendment_position_unknown": _unplaced(result),
            "amending_clause_expired": result.amending_expired,
            "amending_clause_unresolved": result.amending_unresolved}


def _unplaced(result) -> list[dict]:
    """Approved changes whose place is unknown: they dated no chunk (FR-016)."""
    out = [{"doc_id": r["target_doc_id"], "relation_id": r["relation_id"], "effective_from": r["effective_from"]}
           for r in result.manifest.relations if position_unknown(r)]
    return sorted(out, key=lambda r: (r["doc_id"], r["relation_id"]))


def _consolidations(result, metas: dict, target: str) -> list[dict]:
    """Metas of the consolidated texts of `target` that give chunks."""
    return [metas[d] for d in sorted(result.built) if metas[d]["is_consolidated"] and metas[d]["consolidates"] == target]


def _related(row: dict) -> list[tuple[str, str]]:
    """(official number, doc_id) of every number after "Liên quan:" in `notes`, the row's own left out."""
    _, found, tail = unicodedata.normalize("NFC", row["notes"]).partition(_RELATED)
    out = {}
    for match in NUMBER.finditer(tail if found else ""):
        try:
            doc_id = doc_id_from_number(match[0])
        except ValueError:
            continue
        if doc_id != row_doc_id(row):
            out[doc_id] = match[0]
    return [(number, doc_id) for doc_id, number in out.items()]


def _why_absent(result, doc_id: str | None, row: dict | None, catalog: list[dict] | None) -> str:
    for blocked in result.blocked:
        if blocked.doc_id == doc_id:
            return f"bị chặn: {blocked.reason}"
    for skipped in result.skipped:
        if skipped["doc_id"] == doc_id:
            return f"loại {skipped['doc_type']} chưa chia ở bước này"
    for line in result.manifest.blocked:
        if doc_id and line.doc_id == doc_id and line.file == "manifest.jsonl":
            return f"dòng {line.line} của {line.file} bị chặn: {line.reason}"
    if row:
        return f"chưa có trong manifest (danh mục: download_status = {row['download_status']})"
    return "chưa có trong manifest" + ("" if catalog is None else ", không có dòng danh mục")


def _amenders(result, metas: dict, catalog: list[dict] | None, rows: list[dict]):
    by_id = {row_doc_id(row): row for row in catalog or [] if row_doc_id(row)}
    found: dict[tuple[str, str], dict] = {}

    def present(target: str) -> bool:
        return target in result.built or bool(_consolidations(result, metas, target))

    def number_of(doc_id: str | None, row: dict | None) -> str | None:
        source = metas.get(doc_id) or row or by_id.get(doc_id) or {}
        return source.get("official_number") or None

    def add(source: str | None, target: str, row: dict | None) -> dict | None:
        if source in result.built or not present(target) or any(
                source in meta["consolidated_through"] for meta in _consolidations(result, metas, target)):
            return None
        row = row or by_id.get(source)
        name = source or row["id"]
        return found.setdefault((target, name), {
            "amender": {"doc_id": source, "official_number": number_of(source, row)},
            "amended": {"doc_id": target, "official_number": number_of(target, None)},
            "reason": _why_absent(result, source, row, catalog),
            "effective_from": [metas[source]["valid_from"]] if source in metas else [],
            "relation_ids": [], "catalog_id": row["id"] if row else None})

    for relation in sorted(result.manifest.relations, key=lambda r: r["relation_id"]):
        if relation["type"] not in CHANGES:
            continue
        entry = add(relation["source_doc_id"], target_of(relation)[0], None)
        if entry:
            if not entry["relation_ids"]:
                entry["effective_from"] = []  # the date the relation takes effect says more than the amender's own
            entry["relation_ids"].append(relation["relation_id"])
            entry["effective_from"] = sorted({*entry["effective_from"], relation["effective_from"]})

    replaced, unnamed = [], []
    for row in rows:
        related, doc_id = _related(row), row_doc_id(row) or None
        if row["role"] == _AMENDING:
            if not related:
                unnamed.append({"catalog_id": row["id"], "official_number": row["official_number"]})
            for _, target in related:
                add(doc_id, target, row)
        elif doc_id not in result.built:
            replaced += [{"catalog_id": row["id"], "official_number": row["official_number"], "related": number}
                         for number, target in related if _may_replace(row, metas.get(doc_id), target, result, metas)]
    return ([found[key] for key in sorted(found)],
            sorted(replaced, key=lambda r: (r["catalog_id"], r["related"])),
            sorted(unnamed, key=lambda r: r["catalog_id"]))


def _row_type(row: dict) -> str | None:
    """`doc_type` of a catalog row: from the number, and for the National Assembly from the kind that opens the title."""
    found = doc_type_from_number(row["official_number"])
    if found or "QH" not in row["official_number"]:
        return found
    title = unicodedata.normalize("NFC", row["title"]).strip().lower()
    for opening, doc_type in (("bộ luật", "bo_luat"), ("luật", "luat"), ("hiến pháp", "hien_phap")):
        if title.startswith(opening):
            return doc_type
    if title.startswith("nghị quyết"):
        return "nghi_quyet_ubtvqh" if "UBTVQH" in row["official_number"] else "nghi_quyet_qh"
    return None


def _may_replace(row: dict, meta: dict | None, target: str, result, metas: dict) -> bool:
    """The related document has chunks, is of the same kind and its number's year is not after the row's."""
    if target not in result.built:
        return False
    own, other = _YEAR.search(row["official_number"]), _YEAR.search(metas[target]["official_number"])
    kind = meta["doc_type"] if meta else _row_type(row)
    return bool(own and other) and kind == metas[target]["doc_type"] and int(other[1]) <= int(own[1])


def _current_text(result, metas: dict, as_of: date) -> list[dict]:
    """Approved `amends`/`replaces` whose new text is not in force yet, with no chunk that holds the text in force.

    Read before deduplication: a dropped repeat is still in the store, for at least the same period."""
    day, out = as_of.isoformat(), []
    for relation in sorted(result.manifest.relations, key=lambda r: r["relation_id"]):
        if relation["type"] not in ("amends", "replaces") or relation["effective_from"] <= day:
            continue
        target, position = target_of(relation)
        # A change at an unknown place re-dates nothing, so a text that folded it in still looks in force.
        family = {target, *(meta["doc_id"] for meta in _consolidations(result, metas, target)
                            if not (position_unknown(relation)
                                    and relation["source_doc_id"] in meta["consolidated_through"]))}
        in_force = (chunk for chunk in result.dated if chunk["doc_id"] in family and chunk["valid_from"] <= day
                    and (chunk["valid_to"] is None or day <= chunk["valid_to"]))
        if any(_meets(position, chunk) for chunk in in_force):
            continue
        out.append({"relation_id": relation["relation_id"], "source_doc_id": relation["source_doc_id"],
                    "target_doc_id": target, "locator": position, "effective_from": relation["effective_from"]})
    return out


def _meets(position: str | None, chunk: dict) -> bool:
    if position is None:
        return True
    try:
        depth(position)
    except ValueError:  # a position that cannot be read proves nothing
        return False
    return overlaps(position, chunk["chunk_id"].split("#", 1)[1])
