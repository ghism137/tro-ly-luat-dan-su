"""B5: put the review on top of what B4 merged, then check the result again (data-model §5 step 1).

`accept` never removes an error the machine can still show: the checks of B4 run again on the merged values and on
the changed relation lines, and what they still find stops the approval.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace

from ingestion.v2_manifest import _date_errors
from intake.b4_affected import KEY_PREFIX
from intake.b5_appendix import settle
from intake.b4_check import Inputs, apply_status, catalog_checks, merge_fields, schema_items
from intake.b4_expiry import EXCEPTION, OWN, expiry_items, has_self_expiry, settled_exception_keys
from intake.b4_expiry_unread import PREFIX as UNREAD
from intake.b4_expiry_dates import extra_date_errors, vbhn_original_expiry_items
from intake.b4_guidance import GUIDES_MISSING, GUIDES_UNLISTED
from intake.b4_items import BLOCK, structure_key
from intake.b4_merge import Merge
from intake.b4_relations import check_relations, line_key
from intake.b4_repeal import CODE as REPEAL
from intake.b4_reschedule import RESCHEDULE, reschedule_items
from intake.b4_retro_resched import RETROACTIVE, check_retroactive_vs_valid_from, retroactive_items
from intake.b4_suspension import CODE as SUSPENSION, KEY as SUSPENDS, settle_suspensions
from intake.b4_values import Files
from intake.b5_fields import apply_field, apply_special_override, blank_fields, check_override
from intake.b5_lapsed import flagged_links, without_line
from intake.b5_relation_lines import preserve_unaffected, relation_lines
from intake.b5_resolves import check_resolves
from intake.b5_review import ApproveError, Review, check_human
from intake.html_text import SourcePage
from intake.legal_sources import has_link_flag
from intake.status_reschedule import has_own_end, with_reviewed
from intake.status_rules import EXPIRED

_UNPLACED = "amendment_without_position"
_STATUS_CODES = ("status_conflict", "status_unconfirmed")
_FROM_META = "Meta ghép không đạt schema"

_DROPPABLE = frozenset({SUSPENSION, REPEAL, OWN, EXCEPTION, RETROACTIVE, RESCHEDULE, GUIDES_MISSING})
_ACCEPT_ONLY = frozenset({"structure_error", "duplicate_document", "amendment_without_relation", "checklist",
                          GUIDES_UNLISTED})


@dataclass(frozen=True)
class Merged:
    meta: dict
    relations: list[dict]  # the lines that passed, with `relation_id`
    accepted: list[dict]  # `accepted_issues`
    status_by_person: bool
    pages: Mapping[str, SourcePage]
    appendices: tuple = ()  # own fields of each separate appendix to store
    dropped: frozenset = frozenset()  # `relation_id` of the stored relations recorded by a link to remove
    warnings: tuple = ()  # stored guidance decisions whose change is gone


def _own_docs(inputs: Inputs) -> set[str]:
    return {inputs.intake["doc_id"], *(row.get("consolidates") for row in inputs.stored)} - {None}


def linked_rows(inputs: Inputs, items: Iterable[Mapping]) -> dict[str, str]:
    """`{key: relation_id}` of link-recorded rows and `unaffected_by` decisions for this document, and of the
    link-recorded decisions that `items` flags `decision_lapsed`."""
    own = _own_docs(inputs)
    out = {line_key(r): r["relation_id"] for r in inputs.approved_relations
           if not r["provenance"].get("evidence_file") and {r["source_doc_id"], r["target_doc_id"]} & own}
    for r in inputs.approved_relations:
        if r.get("unaffected_by") and {r["source_doc_id"], r["target_doc_id"]} & own:
            out[f"{line_key(r)}|unaffected_by"] = r["relation_id"]
    return out | flagged_links(inputs.approved_relations, items)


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
    if code == OWN:  # a day, an `effective_exceptions` item, or "the sentence does not say that"
        if entry["key"].startswith("valid_to|"):
            return action == "drop" and _noted(decision)
        return _noted(decision) if action == "drop" else action == "override" and decision["value"] is not None
    if code == RETROACTIVE:
        return (action == "drop" and _noted(decision)) or (action == "override" and decision["value"] is not None)
    if code == RESCHEDULE or code == GUIDES_MISSING:
        return action == "drop" and _noted(decision)
    if code == GUIDES_UNLISTED:
        return action == "accept" and _noted(decision)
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


def _held_settled(entry: Mapping, decision: Mapping, meta: Mapping, shown: set) -> bool:
    if entry["code"] == RETROACTIVE:
        return decision.get("action") == "drop" and _noted(decision)
    return _settled(entry, decision, meta) and (entry["code"] != OWN or (entry["key"], entry["code"]) in shown)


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
        if decision["value"] != EXPIRED and not has_own_end(out.meta, out.provenance, files.text_name):
            out.meta["valid_to"] = None
            out.provenance.pop("valid_to", None)
    elif decision and decision["action"] == "accept" and pending:
        proof = decision.get("provenance") or {}
        if proof and proof.get("method") != "human":
            raise ApproveError("accept status: provenance phải có method=human")
        if not proof.get("checked_at"):  # the day the link was opened, never the approval day (data-model §4)
            raise ApproveError("accept status: cần provenance kèm checked_at là ngày mở link source_url")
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
             and not (e["code"] in (REPEAL, SUSPENSION, EXCEPTION, RESCHEDULE, GUIDES_MISSING, GUIDES_UNLISTED)
                      and e["key"] not in review.decisions)
             and not _settled(e, review.decisions[e["key"]], meta)]
    _refuse(open_)
    notes = tuple(f["text"] for f in inputs.structure["footnotes"])
    files = Files(inputs.intake["file_name"], inputs.text, pages, has_link_flag(inputs.catalog_row), notes)
    nodes = inputs.structure["nodes"]
    # Signing date first, then `valid_from`, so `kể từ ngày ký` and `retroactive` compare against the right date.
    order = lambda p: (0 if p[0] == "issued_date" else 1 if p[0] == "valid_from" else 2, p[0])
    for key, decision in sorted(review.decisions.items(), key=order):
        entries = by_key.get(key, ())
        codes = {e["code"] for e in entries}
        if key.startswith(KEY_PREFIX) and decision["action"] != "accept":
            raise ApproveError(f"{decision['action']} {key}: status của văn bản khác không sửa hay bỏ được trong "
                               "review này; nếu sai thì drop quan hệ, hoặc duyệt lại chính văn bản đó")
        if (decision["action"] == "accept" or key == "status"
                or any(e["kind"] == "relation" for e in entries) or not entries):
            continue
        if apply_special_override(meta, key, codes, decision, files, nodes, inputs.text):
            continue
        if decision["action"] == "drop" and (codes <= _DROPPABLE or key.startswith(UNREAD)):
            continue
        if codes & _ACCEPT_ONLY:
            raise ApproveError(f"{decision['action']} {key}: mục này chỉ nhận accept")
        apply_field(meta, provenance, decision, entries, files, nodes, today=today,
                    blank=blank_fields(inputs.structure["issues"]),
                    catalog_number=inputs.catalog_row.get("official_number") or "")
    all_linked = linked_rows(inputs, items)
    unlinked = {k: rid for k, rid in all_linked.items() if review.decisions.get(k, {}).get("action") == "drop"}
    dropped_links = frozenset(rid for k, rid in unlinked.items() if not k.endswith("|unaffected_by"))
    dropped_unaffected = frozenset(rid for k, rid in unlinked.items() if k.endswith("|unaffected_by"))
    reviewed = replace(inputs, approved_relations=with_reviewed(inputs.approved_relations, review.add_relations,
                                                                dropped_links))
    still_open, by_person = _status(out, reviewed, pages, review.decisions.get("status"), files, today)
    # A `valid_to` the reviewer set stands over the one the status step derived.
    if (decision := review.decisions.get("valid_to")) and decision["action"] == "override":
        apply_field(meta, provenance, decision, by_key["valid_to"], files, nodes, today=today)
    if bad_retro := check_retroactive_vs_valid_from(out):
        raise ApproveError(bad_retro[0]["detail"])
    meta["provenance"] = provenance

    raw_lines = list(lines)
    if any(e["code"] == GUIDES_UNLISTED for e in items):
        pre_checked, _ = check_relations(inputs, raw_lines, merged_meta=meta, manifest=manifest)
        now_unlisted = {e["key"]: e.get("value") for e in pre_checked if e["code"] == GUIDES_UNLISTED}
        seen_unlisted = {e["key"]: e.get("value") for e in items if e["code"] == GUIDES_UNLISTED}
        if now_unlisted != seen_unlisted:
            raise ApproveError("danh sách Điều chưa có guides đã đổi so với report.json, chạy lại B4 rồi accept lại")
    bare = without_line(inputs.approved_relations, items, review.decisions, own_files, manifest)
    new_lines, written = relation_lines(raw_lines, review, items, today=today, files=files, bare=bare)
    ours = replace(inputs, approved_relations=tuple(
        r for r in inputs.approved_relations
        if r["provenance"].get("evidence_file") not in own_files and r["relation_id"] not in dropped_links))
    checked, relations = check_relations(ours, new_lines, merged_meta=meta, manifest=manifest, by_person=written)
    relations = preserve_unaffected(relations, inputs.approved_relations, dropped_unaffected, own_files)

    # Held against today's entries too, whatever the report said.
    shown = {(e["key"], e["code"]) for e in items}
    today_ = ([e for e in out.items if e["code"] == SUSPENSION] + expiry_items(inputs.text, nodes, meta)
              + retroactive_items(inputs.text, nodes, meta))
    today_, all_rels = settle_suspensions(today_, meta, ours, relations)
    today_ += reschedule_items(
        inputs.text, nodes, inputs.intake["file_name"], all_rels, doc_id=inputs.intake["doc_id"],
        original=meta.get("consolidates"), consolidated=(inputs.intake["doc_type"] == "vbhn"),
        catalog_rows=(*inputs.catalog_rows, inputs.catalog_row))
    if inputs.intake["doc_type"] == "vbhn":
        today_ += vbhn_original_expiry_items(meta, manifest, has_self_expiry(inputs.text, nodes, meta))
    settled_exc = settled_exception_keys(inputs.text, nodes, meta, all_rels, doc_id=inputs.intake["doc_id"],
                                         original=meta.get("consolidates"))
    today_ = [e for e in today_ if not (e["code"] == EXCEPTION and e["key"] in settled_exc)]
    held = [e for e in today_ if e["severity"] == BLOCK
            and not _held_settled(e, review.decisions.get(e["key"], {"action": None}), meta, shown)]

    check = Merge(meta=meta, provenance=provenance)
    catalog_checks(check, inputs)
    still_open += [e for e in check.items if e["severity"] == BLOCK and not (
        e["code"] == "duplicate_document" and review.decisions.get(e["key"], {}).get("action") == "accept")]
    still_open += held
    still_open += schema_items(meta, status_pending=False)
    if meta.get("status") == EXPIRED and meta.get("valid_to") is None:
        still_open.append({"key": "valid_to", "code": "missing_required"})
    still_open += [{"key": error, "code": "schema"} for error in _date_errors(meta) + extra_date_errors(meta)]

    unplaced = {e["key"] for e in items if e["code"] == _UNPLACED
                and review.decisions.get(e["key"], {}).get("action") == "accept"}
    accepted_unlisted = {e["key"] for e in items if e["code"] == GUIDES_UNLISTED
                         and review.decisions.get(e["key"], {}).get("action") == "accept"
                         and _noted(review.decisions[e["key"]])}
    dropped = {e["key"] for e in items if e["key"] in review.decisions
               and (e["code"] in (REPEAL, RESCHEDULE, GUIDES_MISSING)
                    or (e["code"] == OWN and e["key"].startswith("valid_to|")))}
    still_open += [e for e in checked if e["severity"] == BLOCK
                   and not (e["code"] == _UNPLACED and e["key"] in unplaced)
                   and not (e["code"] == GUIDES_UNLISTED and e["key"] in accepted_unlisted)
                   and not (e["code"] in (REPEAL, RESCHEDULE, OWN, GUIDES_MISSING) and e["key"] in dropped)]
    _refuse(still_open)
    warnings = check_resolves(relations, inputs.approved_relations, ours.approved_relations, own=_own_docs(inputs),
                              dropped=dropped_links, dropped_unaffected=dropped_unaffected)

    errors = {structure_key(e): e for e in inputs.structure["errors"]}
    accepted = [{"code": errors[k]["code"], "detail": errors[k]["detail"], "reason": d["note"]}
                for k, d in sorted(review.decisions.items()) if k in errors]
    stored, left_out = settle(inputs.intake, nodes, inputs.appendices, meta, review.decisions)
    return Merged(meta, relations, accepted + left_out, by_person, pages, tuple(stored), dropped_links, warnings)


def _format_refusal(entry: Mapping) -> str:
    if entry["code"] == RETROACTIVE:
        detail = entry.get("detail", "")
        dates = detail.split("(", 1)[1].split(")", 1)[0] if "(" in detail and ")" in detail else detail
        return (f"{entry['key']} ({entry['code']}: còn thiếu {dates}; ghi thêm mục vào proposed.meta.json "
                "rồi chạy lại B4, hoặc drop kèm note)")
    if entry.get("kind") == "relation" and entry.get("detail"):
        return f"{entry['key']} ({entry['code']}: {entry['detail']})"
    return f"{entry['key']} ({entry['code']})"


def _refuse(entries: list[dict]) -> None:
    if entries:
        listed = sorted({_format_refusal(e) for e in entries})
        raise ApproveError("còn mục block chưa được xử lý: " + "; ".join(listed))
