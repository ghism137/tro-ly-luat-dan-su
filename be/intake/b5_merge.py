"""B5: put the review on top of what B4 merged, then check the result again (data-model §5 step 1).

`accept` never removes an error the machine can still show: the checks of B4 run again on the merged values and on
the changed relation lines, and what they still find stops the approval.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from ingestion.v2_manifest import _date_errors
from intake.b4_affected import KEY_PREFIX
from intake.b5_appendix import settle
from intake.b4_check import Inputs, apply_status, catalog_checks, merge_fields, schema_items
from intake.b4_expiry import EXCEPTION, OWN, expiry_items, has_self_expiry, settled_exception_keys
from intake.b4_items import BLOCK, structure_key
from intake.b4_merge import Merge
from intake.b4_relations import check_relations, line_key
from intake.b4_repeal import CODE as REPEAL
from intake.b4_suspension import CODE as SUSPENSION, KEY as SUSPENDS, settle_suspensions
from intake.b4_values import Files
from intake.b5_fields import apply_field, blank_fields, check_expiry_exception, check_override
from intake.b5_review import ApproveError, Review, check_human
from intake.html_text import SourcePage
from intake.legal_sources import has_link_flag
from intake.status_rules import EXPIRED

_WHERE = "proposed.relations.jsonl dòng "
_UNPLACED = "amendment_without_position"
_STATUS_CODES = ("status_conflict", "status_unconfirmed")
_FROM_META = "Meta ghép không đạt schema"


@dataclass(frozen=True)
class Merged:
    meta: dict
    relations: list[dict]  # the lines that passed, with `relation_id`
    accepted: list[dict]  # `accepted_issues`
    status_by_person: bool
    pages: Mapping[str, SourcePage]
    appendices: tuple = ()  # own fields of each separate appendix to store
    dropped: frozenset = frozenset()  # `relation_id` of the stored relations recorded by a link to remove


def linked_rows(inputs: Inputs) -> dict[str, str]:
    """`{key: relation_id}` of the stored relations of this document a person recorded by a link (data-model §5)."""
    own = {inputs.intake["doc_id"], *(row.get("consolidates") for row in inputs.stored)} - {None}
    return {line_key(r): r["relation_id"] for r in inputs.approved_relations
            if not r["provenance"].get("evidence_file") and {r["source_doc_id"], r["target_doc_id"]} & own}


def _noted(decision: Mapping) -> bool:
    return bool((decision.get("note") or "").strip())


def _settled(entry: Mapping, decision: Mapping, meta: Mapping) -> bool:
    """Whether the decision can settle a `block` entry. Entries the second check finds again need no rule here."""
    code, action = entry["code"], decision["action"]
    if code == SUSPENSION:  # only a B3 entry that is not about a suspension can go by `drop`; else `add_relations`
        return action == "drop" and entry["key"] == SUSPENDS and _noted(decision)
    if code == REPEAL:  # "this sentence does not end that text"; a relation is added by `add_relations`
        return action == "drop" and _noted(decision)
    if code == EXCEPTION:  # `override` adds `expiry_exceptions`, or `drop` with note; `accept` is refused
        return (action == "drop" and _noted(decision)) or action == "override"
    if code == OWN:  # a day, or "the sentence does not say that"
        return _noted(decision) if action == "drop" else action == "override" and decision["value"] is not None
    if code == "structure_error":
        return action == "accept" and _noted(decision)
    if entry["kind"] == "relation" or code in ("catalog_mismatch", "missing_required", "amendment_without_relation"):
        return True  # decided by the second check
    if code == "source_mismatch" or code == "status_conflict":
        return action == "override" or (action == "accept" and _noted(decision))
    if code == "status_unconfirmed":
        return action in ("accept", "override")
    if code == "duplicate_document":  # the block kind: two files of one rank, the chosen one is confirmed
        return action == "accept"
    if code in ("evidence_not_found", "value_mismatch"):
        return action != "accept" or meta.get(entry["key"]) is not None
    if code == "schema":
        return action != "accept" or entry["detail"].startswith(_FROM_META)
    return False  # stale_input and anything new: only running the earlier step again helps


def _relation_lines(lines: list[str], review: Review, items: list[dict]) -> tuple[list[str], set[int]]:
    """The lines after the decisions, and the numbers (from 1) of those a reviewer wrote."""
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


def _status(out: Merge, inputs: Inputs, pages: Mapping, decision: Mapping | None, files: Files,
            today: dt.date) -> tuple[list[dict], bool]:
    """Conclude `status` again on the merged values, then the reviewer's word. Returns (open entries, by person)."""
    before = len(out.items)
    _, pending = apply_status(out, inputs, pages)
    if any(e["code"] == SUSPENSION for e in out.items[before:]):
        if decision is not None:
            raise ApproveError(f"{decision['action']} status: suspension trên trang nguồn chỉ hết khi add_relations "
                               "có suspends")
        return [], False
    found = [e for e in out.items[before:] if e["severity"] == BLOCK and e["code"] in (*_STATUS_CODES, "schema")]
    checked_at: str | None = None
    if decision and decision["action"] == "override":
        check_override("status", decision, files, today=today)
        out.meta["status"], out.provenance["status"] = decision["value"], dict(decision["provenance"])
        if decision["provenance"]["method"] == "human":
            checked_at = decision["provenance"]["checked_at"]
        if decision["value"] != EXPIRED:
            out.meta["valid_to"] = None
            out.provenance.pop("valid_to", None)
    elif decision and decision["action"] == "accept" and pending:
        proof = decision.get("provenance") or {
            "method": "human", "source_url": inputs.catalog_row.get("source_url"), "checked_at": today.isoformat()}
        if proof["method"] != "human":
            raise ApproveError("accept status: provenance phải có method=human")
        check_human(proof, today=today, link_flagged=files.link_flagged)
        if any(e["code"] == "status_conflict" for e in found) and not _noted(decision):
            raise ApproveError("accept status (status_conflict): cần note")
        out.provenance["status"] = dict(proof)
        checked_at = proof["checked_at"]
    else:
        proof = (decision or {}).get("provenance") or {}
        if not found and not pending and proof.get("method") == "human":  # `accept`: `override` is above
            check_human(proof, today=today, link_flagged=files.link_flagged)  # the reader's status, held to the link
            days = (out.meta.get("status_checked_at"), proof["checked_at"])
            out.meta["status_checked_at"] = max(d for d in days if d)
        missing = found or ([{"code": "status_unconfirmed"}] if pending else [])
        return [{"key": "status", "code": e["code"]} for e in missing], False
    snap_dates = [d for d in (inputs.snapshot_dates.get(n) for n in pages) if d]
    dates = [d for d in (checked_at, *snap_dates) if d]
    out.meta["status_checked_at"] = max(dates) if dates else None
    return [], True


def merge_review(inputs: Inputs, lines: Iterable[str], manifest: list[dict], report: Mapping, review: Review,
                 own_files: set[str], *, today: dt.date) -> Merged:
    """The meta and relations to store, or `ApproveError` naming what the review leaves open."""
    out, pages = merge_fields(inputs)
    meta, provenance = out.meta, out.provenance
    items = report["items"]
    by_key: dict[str, list[dict]] = {}
    for entry in items:
        by_key.setdefault(entry["key"], []).append(entry)
    open_ = [e for e in items if e["severity"] == BLOCK
             and not (e["code"] in (REPEAL, SUSPENSION, EXCEPTION) and e["key"] not in review.decisions)
             and not _settled(e, review.decisions[e["key"]], meta)]
    _refuse(open_)
    notes = tuple(f["text"] for f in inputs.structure["footnotes"])
    files = Files(inputs.intake["file_name"], inputs.text, pages, has_link_flag(inputs.catalog_row), notes)
    nodes = inputs.structure["nodes"]
    # The day of signing first: a `valid_from` read from "kể từ ngày ký" is held to it.
    for key, decision in sorted(review.decisions.items(), key=lambda pair: pair[0] != "issued_date"):
        entries = by_key.get(key, ())
        codes = {e["code"] for e in entries}
        if key.startswith(KEY_PREFIX) and decision["action"] != "accept":
            raise ApproveError(f"{decision['action']} {key}: status của văn bản khác không sửa hay bỏ được trong "
                               "review này; nếu sai thì drop quan hệ, hoặc duyệt lại chính văn bản đó")
        if (decision["action"] == "accept" or key == "status"
                or any(e["kind"] == "relation" for e in entries) or not entries):
            continue
        if codes == {EXCEPTION} and decision["action"] == "override":
            if not has_self_expiry(inputs.text, nodes, meta) and meta.get("valid_to") is None:
                raise ApproveError(f"override {key}: câu không nói chính văn bản này hết hiệu lực; thêm exceptions "
                                   "vào quan hệ repeals/replaces")
            meta.setdefault("expiry_exceptions", []).append(check_expiry_exception(key, decision, files, nodes))
            continue
        if codes in ({SUSPENSION}, {REPEAL}, {OWN}, {EXCEPTION}):  # a noted `drop` (`_settled`): no field to change
            continue
        if codes & {"structure_error", "duplicate_document", "amendment_without_relation", "checklist"}:
            raise ApproveError(f"{decision['action']} {key}: mục này chỉ nhận accept")
        apply_field(meta, provenance, decision, entries, files, nodes, today=today,
                    blank=blank_fields(inputs.structure["issues"]),
                    catalog_number=inputs.catalog_row.get("official_number") or "")
    still_open, by_person = _status(out, inputs, pages, review.decisions.get("status"), files, today)
    # A `valid_to` the reviewer set stands over the one the status step derived.
    if (decision := review.decisions.get("valid_to")) and decision["action"] == "override":
        apply_field(meta, provenance, decision, by_key["valid_to"], files, nodes, today=today)
    meta["provenance"] = provenance

    new_lines, written = _relation_lines(list(lines), review, items)
    dropped_links = frozenset(relation_id for key, relation_id in linked_rows(inputs).items()
                              if review.decisions.get(key, {}).get("action") == "drop")
    ours = replace(inputs, approved_relations=tuple(
        r for r in inputs.approved_relations
        if r["provenance"].get("evidence_file") not in own_files and r["relation_id"] not in dropped_links))
    checked, relations = check_relations(ours, new_lines, merged_meta=meta, manifest=manifest, by_person=written)

    # Held against today's entries too, whatever the report said. A decision settles `own_expiry_missing` only when
    # the reviewer saw it: a `drop` of an agent's `valid_to` is not a word on the sentence.
    shown = {(e["key"], e["code"]) for e in items}
    today_ = [e for e in out.items if e["code"] == SUSPENSION] + expiry_items(inputs.text, nodes, meta)
    today_, all_rels = settle_suspensions(today_, meta, ours, relations)
    settled_exc = settled_exception_keys(inputs.text, nodes, meta, all_rels, doc_id=inputs.intake["doc_id"],
                                         original=meta.get("consolidates"))
    today_ = [e for e in today_ if not (e["code"] == EXCEPTION and e["key"] in settled_exc)]
    held = [e for e in today_ if e["severity"] == BLOCK
            and not (_settled(e, review.decisions.get(e["key"], {"action": None}), meta)
                     and (e["code"] != OWN or (e["key"], e["code"]) in shown))]

    check = Merge(meta=meta, provenance=provenance)
    catalog_checks(check, inputs)
    # Replacing the approved files stays an entry of the merged values; `accept` is the confirmation it asks for.
    still_open += [e for e in check.items if e["severity"] == BLOCK and not (
        e["code"] == "duplicate_document" and review.decisions.get(e["key"], {}).get("action") == "accept")]
    still_open += held
    still_open += schema_items(meta, status_pending=False)
    if meta.get("status") == EXPIRED and meta.get("valid_to") is None:
        still_open.append({"key": "valid_to", "code": "missing_required"})
    still_open += [{"key": error, "code": "schema"} for error in _date_errors(meta)]

    # "Changed, place unknown" is the one relation entry `accept` settles; the second check finds it again.
    unplaced = {e["key"] for e in items if e["code"] == _UNPLACED
                and review.decisions.get(e["key"], {}).get("action") == "accept"}
    dropped = {e["key"] for e in items if e["code"] == REPEAL and e["key"] in review.decisions}  # noted `drop`
    still_open += [e for e in checked if e["severity"] == BLOCK
                   and not (e["code"] == _UNPLACED and e["key"] in unplaced)
                   and not (e["code"] == REPEAL and e["key"] in dropped)]
    _refuse(still_open)

    errors = {structure_key(e): e for e in inputs.structure["errors"]}
    accepted = [{"code": errors[k]["code"], "detail": errors[k]["detail"], "reason": d["note"]}
                for k, d in sorted(review.decisions.items()) if k in errors]
    stored, left_out = settle(inputs.intake, nodes, inputs.appendices, meta, review.decisions)
    return Merged(meta, relations, accepted + left_out, by_person, pages, tuple(stored), dropped_links)


def _refuse(entries: list[dict]) -> None:
    if entries:
        listed = sorted({f"{e['key']} ({e['code']})" for e in entries})
        raise ApproveError("còn mục block chưa được xử lý: " + "; ".join(listed))
