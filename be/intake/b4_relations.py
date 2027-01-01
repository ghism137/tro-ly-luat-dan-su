"""B4, relations: check the lines of `proposed.relations.jsonl` and compute `relation_id` (spec 002 T019).

Pure: every input is a record already read. A line that fails never reaches `relations` and leaves a `block` entry.
`status` is not concluded from these lines: R19 takes the relations of other documents already in the store.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable, Mapping

from ingestion.v2_lapsed import on_original
from intake.b4_body_amend import said_by_body
from intake.b4_check import Inputs
from intake.b4_dates import date_failure, preamble_date, source_valid_from
from intake.b4_guidance import check_guidance_relation
from intake.b4_guidance_decisions import check_batch_guidance_decisions, dedupe_relations
from intake.b4_headings import renamed_targets
from intake.b4_items import WARN, item
from intake.b4_law_names import quote_names_law, resolve_named_laws
from intake.b4_lead import lead_names
from intake.b4_merge import walk
from intake.b4_phrases import phrase_only
from intake.b4_reschedule import extra_document_items, reschedules_failure
from intake.b4_suspension import check_human_link, suspended_ids, suspends_date_failure
from intake.b4_values import Files, _quoted_doc_ids, check_value, exception_failure
from intake.catalog import row_doc_id
from intake.check_catalog import NUMBER
from intake.evidence import _ANY_NUMBER, contains_number, contains_quote, join_numbers, normalize
from intake.html_text import read_snapshot
from intake.ids import doc_id_from_number, relation_id, resolves_suffix
from intake.legal_sources import has_link_flag, site_of
from intake.locators import position_unknown
from intake.schemas import validate
from intake.status_affected import own_file_names
from intake.status_rules import PARTLY

_CHANGES = ("amends", "supplements", "repeals", "replaces")
_DATED = (*_CHANGES, "suspends", "reschedules", "ends_guidance")
_LINKED = ("suspends", "reschedules", "ends_guidance", "continues")
_PERSON_METHODS = ("file_text", "source_page", "agent")


class _Context:
    def __init__(self, inputs: Inputs, meta: Mapping, manifest: Iterable[Mapping]):
        self.doc_id, self.meta, self.manifest = inputs.intake["doc_id"], meta, list(manifest)
        self.today, self.approved_relations = inputs.today, inputs.approved_relations
        self.is_vbhn = inputs.intake["doc_type"] == "vbhn"
        self.original = meta.get("consolidates") if self.is_vbhn else None
        rows = [*inputs.catalog_rows, inputs.catalog_row]
        self.numbers = {row_doc_id(r): r["official_number"] for r in rows
                        if row_doc_id(r) and r.get("official_number")}
        self.catalog = {row_doc_id(r) for r in rows} | {self.doc_id}
        self.tree = {node["locator"] for node in walk(inputs.structure["nodes"])}
        url = inputs.catalog_row.get("source_url")
        pages = {name: read_snapshot(html, site_of(url) or "") for name, html in inputs.snapshots.items()}
        flagged, name = has_link_flag(inputs.catalog_row), inputs.intake["file_name"]
        notes = tuple(f["text"] for f in inputs.structure["footnotes"])
        self.files = Files(name, inputs.text, pages, flagged, notes)
        self.nodes = inputs.structure["nodes"]
        self.named_laws = resolve_named_laws(inputs.text, self.nodes, rows, notes)
        self.preamble = "\n".join(inputs.text[n["char_start"]:n["char_end"]]
                                  for n in self.nodes if n["locator"] == "mo-dau")


def line_key(row: Mapping) -> str:
    def end(side: str) -> str:
        return f"{row.get(side + '_doc_id')}#{row.get(side + '_locator') or ''}"

    return f"{row.get('type')}|{end('source')}|{end('target')}" + resolves_suffix(row.get("type"), row.get("resolves"))


def _other_side(row: Mapping, context: _Context) -> tuple[str | None, str]:
    """`(doc_id the quote must name, "")`, or `(None, why the line does not belong to this work item)`."""
    source, target = row["source_doc_id"], row["target_doc_id"]
    if source == target:
        return None, "source và target là cùng một văn bản"
    if source == context.doc_id:
        if context.is_vbhn and row["type"] in ("amends", "supplements"):
            return None, "VBHN không tự sửa đổi, bổ sung văn bản khác: source phải là văn bản gốc (consolidates)"
        return target, ""
    if target == context.doc_id:
        return source, ""
    if context.is_vbhn and target == context.original:
        return source, ""
    # The body of a consolidated text acts for the text it consolidates (FR-016), never from a footnote.
    proof = row["provenance"]
    if (context.is_vbhn and source == context.original and said_by_body(row["type"], proof.get("evidence") or "")
            and target != context.doc_id and proof.get("evidence_file") == context.files.text_name
            and contains_quote(context.files.text, proof.get("evidence") or "")):
        return target, ""
    return None, "Quan hệ không gắn với văn bản đang xét (hoặc chưa kiểm được consolidates)"


def _names(text: str, doc_id: str, context: _Context, *, administrative: bool = False) -> bool:
    """`administrative`: the text need not be in the catalog, so its number may lack the year (spec 001 FR-036)."""
    number = context.numbers.get(doc_id)
    if (number and contains_number(text, number)) or doc_id in _quoted_doc_ids(text):
        return True
    if not administrative:
        return False
    parts = doc_id.split("_")
    year = int(parts[1]) if len(parts) >= 3 and parts[1].isdigit() else None
    for match in _ANY_NUMBER.finditer(join_numbers(normalize(text))):
        for candidate in (None, year):
            try:
                if doc_id_from_number(match[0], year=candidate) == doc_id:
                    return True
            except ValueError:
                continue
    return False


def _lead_proves(row: Mapping, other: str, context: _Context) -> bool:
    """FR-016 (a): a quote of `text.md` of the document under review, read under its titles and lead-ins."""
    proof = row["provenance"]
    if (row["source_doc_id"] not in (context.doc_id, context.original)
            or proof.get("evidence_file") != context.files.text_name
            or not contains_quote(context.files.text, proof["evidence"])):
        return False
    return lead_names(proof["evidence"], row["source_locator"], context.files.text, context.nodes,
                      lambda text: _names(text, other, context))


def _source_meta(source: str, context: _Context) -> Mapping:
    if source == context.doc_id:
        return context.meta
    if source == context.original:  # the consolidated text states the effective date of the text it consolidates
        return {key: context.meta.get(key) for key in ("valid_from", "effective_exceptions")}
    found = [row for row in context.manifest if row.get("doc_id") == source]
    return found[0] if len(found) == 1 else {}


def _from_preamble(row: Mapping, number: str | None, context: _Context) -> str | None:
    """FR-016 (b): a footnote of this consolidated text, about a source that is not in the store yet."""
    source, proof = row["source_doc_id"], row["provenance"]
    if (not context.is_vbhn or not number or source == context.doc_id
            or any(entry.get("doc_id") == source for entry in context.manifest)
            or proof.get("evidence_file") != context.files.text_name
            or not any(contains_quote(note, proof["evidence"]) for note in context.files.notes)):
        return None
    return preamble_date(context.preamble, number)


def _check_proof(proof: Mapping, context: _Context, by_person: bool, *,
                 allow_human_link: bool) -> tuple[str, str] | None:
    if by_person and allow_human_link and proof.get("method") == "human" and not proof.get("evidence_file"):
        return check_human_link(proof, context.today, link_flagged=context.files.link_flagged)
    method = proof.get("method") if by_person and proof.get("method") in _PERSON_METHODS else "agent"
    return check_value("relation", None, proof, context.files, method=method)


def _failure(row: Mapping, context: _Context, by_person: bool) -> tuple[str, str] | None:
    proof, row_type = row["provenance"], row["type"]
    if not by_person and (row_type in ("ends_guidance", "continues") or "unaffected_by" in row):
        return "value_mismatch", "Máy không được tự ghi ends_guidance, continues hay unaffected_by"
    human_link = by_person and row_type in _LINKED and proof.get("method") == "human" and not proof.get("evidence_file")
    if failure := _check_proof(proof, context, by_person, allow_human_link=(row_type in _LINKED)):
        return failure
    other, why = _other_side(row, context)
    if other is None:
        return "value_mismatch", why
    quote = proof["evidence"]
    if human_link:
        if not any(_names(quote, row[end], context, administrative=True) for end in ("source_doc_id", "target_doc_id")):
            return "value_mismatch", (
                f"Câu trích không chứa số hiệu của {row['source_doc_id']} hay {row['target_doc_id']}")
        if (row_type == "suspends" and not _names(quote, row["target_doc_id"], context, administrative=True)
                and suspended_ids(quote) - {row["source_doc_id"]}):
            return "value_mismatch", f"Câu trích nói ngưng văn bản khác, không phải {row['target_doc_id']}"
    elif (not _names(quote, other, context) and not _lead_proves(row, other, context)
          and not (row_type == "guides" and other == row["target_doc_id"]
                   and quote_names_law(quote, other, context.named_laws))):
        return "value_mismatch", f"Câu trích không chứa số hiệu của {other}"
    target, locator = row["target_doc_id"], row["target_locator"]
    for end, place in ((target, locator), (row["source_doc_id"], row["source_locator"])):
        if place and end in (context.doc_id, context.original) and place not in context.tree:
            return "value_mismatch", f"Văn bản không có vị trí {place}"
    to_proof = row.get("effective_to_provenance")
    if to_proof is not None and (failure := _check_proof(to_proof, context, by_person,
                                                         allow_human_link=(row_type == "suspends"))):
        return failure
    for exc in row.get("exceptions") or ():
        raw_method = exc["provenance"].get("method")
        exc_m = raw_method if by_person and raw_method in _PERSON_METHODS else "agent"
        if failure := exception_failure(exc, context.files, context.tree, method=exc_m,
                                       target_in_tree=(target in (context.doc_id, context.original))):
            return failure
    if row["effective_from"] is None and row_type in _DATED:
        return "schema", "Loại quan hệ này bắt buộc có effective_from"
    source = row["source_doc_id"]
    meta = _source_meta(source, context)
    named = next((n for n in NUMBER.findall(join_numbers(normalize(quote))) if _quoted_doc_ids(n) == {source}), None)
    number = context.numbers.get(source) or meta.get("official_number") or named
    source_from = source_valid_from(meta, row["source_locator"]) or _from_preamble(row, number, context)
    if row_type in ("ends_guidance", "continues") or "unaffected_by" in row:
        return check_guidance_relation(row, context, by_person, number, source_from, human_link)
    if row["effective_from"] is None:
        return None
    if row_type == "suspends":
        why = suspends_date_failure(row, quote, number, source_from, to_proof["evidence"] if to_proof else None)
    elif row_type == "reschedules":
        why = reschedules_failure(row, quote, number, source_from, human_link)
    else:
        why = date_failure(row["effective_from"], quote, number, source_from)
    return ("value_mismatch", why) if why else None


def _read(lines: Iterable[str], context: _Context, items: list[dict],
          by_person: Collection[int]) -> list[tuple[int, dict]]:
    """`(line number, relation with relation_id)` of the lines that pass every check."""
    out = []
    for number, line in enumerate(lines, 1):
        if not line.strip():
            continue
        where = f"proposed.relations.jsonl dòng {number}"
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if not isinstance(row, dict):
            items.append(item("schema", where, "Dòng không phải một đối tượng JSON", kind="relation"))
            continue
        errors = validate("proposed-relation.schema.json", row)
        if errors:
            items.append(item("schema", line_key(row), f"{where}: " + "; ".join(errors), kind="relation"))
            continue
        failure = _failure(row, context, number in by_person)
        if failure is None:
            row["relation_id"] = relation_id(row["type"], row["source_doc_id"], row["source_locator"],
                                             row["target_doc_id"], row["target_locator"], row.get("resolves"))
            if row["type"] in _CHANGES and phrase_only(row["provenance"]["evidence"]):
                row["partial"] = True
            errors = validate("relation.schema.json", row)
            failure = ("schema", "; ".join(errors)) if errors else None
        if failure:
            proof = row["provenance"]
            items.append(item(failure[0], line_key(row), f"{where}: {failure[1]}", kind="relation",
                              value=row["effective_from"], method=proof["method"],
                              evidence=proof.get("evidence"), evidence_file=proof.get("evidence_file")))
            continue
        out.append((number, row))
    return out


def _names_a_place(row: Mapping, ours: set) -> bool:
    """A change of one place of this document, so which part has ended is known (spec 001 FR-018). `ends_guidance`
    may name an appendix filed apart, which is a place of its parent."""
    if row["type"] == "ends_guidance":
        doc_id, _, appendix = row["target_doc_id"].partition("__pl")
        return doc_id in ours and bool(appendix or row["target_locator"])
    return row["type"] in ("repeals", "replaces", "amends") and bool(row["target_locator"]) \
        and row["target_doc_id"] in ours


def check_relations(inputs: Inputs, lines: Iterable[str], *, merged_meta: Mapping,
                    manifest: Iterable[Mapping] = (), by_person: Collection[int] = ()) -> tuple[list[dict], list[dict]]:
    """`(queue entries, relations that passed)`.

    `lines`: `proposed.relations.jsonl`; `merged_meta`: from `check_fields`; `manifest`: rows of `manifest.jsonl`,
    the approved meta of source documents other than this one. `by_person`: numbers (from 1) of a reviewer's lines.
    """
    context, items = _Context(inputs, merged_meta, manifest), []
    own = own_file_names((inputs.intake, *inputs.stored))  # its stored rows are replaced by the lines above
    stored = [r for r in inputs.approved_relations if r["provenance"].get("evidence_file") not in own]
    relations = dedupe_relations(_read(lines, context, items, by_person), items)
    relations = check_batch_guidance_decisions(context, relations, stored, items)
    if context.is_vbhn:  # a change of a Chương or Mục name only leaves the Điều under it in force
        renamed = renamed_targets(inputs.text, inputs.structure)
        for row in relations:
            if (row["type"] in _CHANGES and row["target_doc_id"] == context.original
                    and (row["source_doc_id"], row["target_locator"]) in renamed):
                row["partial"] = True
    for row in relations:
        key = line_key(row)
        items.append(item("agent_value", key, "Quan hệ do agent trích, người duyệt cần xem", severity=WARN,
                          kind="relation"))
        if position_unknown(row):
            items.append(item("amendment_without_position", key, f"{row['type']} không nêu vị trí: biết có sửa, "
                              "chưa rõ chỗ (FR-016)", kind="relation"))
        elif row["type"] in ("amends", "supplements") and row["target_locator"] is None and row.get("partial"):
            items.append(item("checklist", key, f"{row['type']} không nêu vị trí, chỉ đổi một phần chữ (cụm từ) "
                              "trong văn bản đích: cần kiểm", severity=WARN, kind="relation"))
        if row["target_doc_id"] not in context.catalog:
            items.append(item("unknown_target", key, "Văn bản đích không có trong danh mục", severity=WARN,
                              kind="relation"))
    ours = {context.doc_id, context.original}
    texts = {row.get("doc_id"): row for row in context.manifest}  # a decision on a consolidated text names a place
    if merged_meta.get("status") == PARTLY and not any(           # of the text it consolidates too
            _names_a_place(r, ours) for r in on_original([*relations, *inputs.approved_relations], texts)):
        items.append(item("partial_repeal_without_relation", "status",
                          "Hết hiệu lực một phần nhưng chưa biết vị trí nào", severity=WARN))
    items += extra_document_items(inputs, context, relations, stored, merged_meta)
    return items, relations
