"""B4, fields: merge the meta from B1, B2, B3 and the catalog, check it and build the report (spec 002 T018).

Pure: every input is a record already read (`intake.b4_run` reads them). Relations are checked elsewhere (T019) and
given to `build_report`. The run date enters only through `today`, which sets the `STATUS_AS_OF` mark (R19).
`status_checked_at` is the later of the reviewer's link check or saved source page date, else `None` (spec 001 FR-034).
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from ingestion.v2_redate import movers, redate
from intake.b4_appendix import appendix_items
from intake.b4_expiry import EXCEPTION, expiry_items, settled_exception_keys
from intake.b4_expiry_unread import unread_items
from intake.b4_items import BLOCK, WARN, item, proof_extra, sort_items, structure_key
from intake.b4_merge import Merge, merge_sources, usable_proposal
from intake.b4_retro_resched import retroactive_items
from intake.b4_suspension import page_items, settle_suspensions, text_items
from intake.b4_values import Files, has_outer_space, unlisted_numbers
from intake.check_catalog import STATUS
from intake.evidence import normalize, read_date
from intake.html_text import SourcePage, read_snapshot
from intake.legal_sources import has_link_flag, is_allowed_source, site_of, source_tier
from intake.parts import tie_items
from intake.replace import duplicate_items
from intake.schemas import validate
from intake.status_basis import combine_pages
from intake.status_reschedule import keeps_own_end, own_dates
from intake.status_rules import UNKNOWN, StatusResult, conclude_status, status_as_of

_MISSING = "thiếu trường bắt buộc"
# B2's notes on an empty field: a blank in the file, or a value the code could not settle. Its words are kept.
_FIELD_ISSUES = ("field_blank_in_text", "field_ambiguous", "number_unreadable", "field_unproven")
_NO_SIGNERS = ("an_le", "ban_an", "giai_dap")  # spec 001 FR-030 asks only normative texts
_FROM_INTAKE = ("doc_id", "doc_type", "domain", "retrieved_at", "file_name", "file_format", "file_sha256",
                "crawler", "original_pdf", "source_snapshot", "file_parts")


@dataclass(frozen=True)
class Inputs:
    """What B4 reads. `snapshots`: file name -> HTML. `approved_relations`: rows of `van_ban/relations.jsonl`."""

    intake: Mapping
    structure: Mapping
    text: str
    catalog_row: Mapping[str, str]
    today: dt.date
    inputs_sha256: str
    proposed: Mapping | None = None
    snapshots: Mapping[str, str] = field(default_factory=dict)
    approved_relations: tuple = ()
    catalog_rows: tuple = ()
    status_override: str | None = None
    appendices: tuple = ()  # separate appendix files (`b4_appendix`)
    stored: tuple = ()  # this document's rows of `van_ban/manifest.jsonl` (`replace`)
    snapshot_dates: Mapping[str, str] = field(default_factory=dict)  # saved source page -> YYYY-MM-DD
    store: Path | None = None  # `van_ban/` folder, for reading approved law structure
    manifest: tuple = ()  # every row of `van_ban/manifest.jsonl`: a source's dates decide its relations (R12)


@dataclass(frozen=True)
class FieldCheck:
    items: list[dict]
    merged_meta: dict
    status: StatusResult
    status_pending: bool  # the status still waits for a person, so `provenance.status` may be absent


def _from_catalog(out: Merge, row: Mapping[str, str], doc_type: str) -> None:
    url, flagged = row.get("source_url") or "", has_link_flag(row)
    if url:
        if has_outer_space(url) or not is_allowed_source(url, link_flagged=flagged):
            out.items.append(item("schema", "source_url", "Link không thuộc nguồn chính thống", value=url))
        else:
            out.meta["source_url"] = url
    site = site_of(out.meta.get("source_url"))
    if site == "gov_khac" and row.get("source_site") == "bo_nganh":
        site = "bo_nganh"  # ministry portals have no host list; the catalog names them
    if site:
        out.meta["source_site"], out.meta["source_tier"] = site, source_tier(site, doc_type)
    groups = (row.get("groups") or "").split()
    if groups:
        out.meta["groups"] = groups


def same_number(number: str, expected: str) -> bool:
    """A number of the document against the catalog cell; `Đ` and `D` are the same letter."""
    plain = str.maketrans("Đđ", "Dd")
    return normalize(number).translate(plain) == normalize(expected).translate(plain)


def catalog_checks(out: Merge, inputs: Inputs) -> None:
    row = inputs.catalog_row
    number, expected = out.meta.get("official_number"), row.get("official_number") or ""
    if number and not same_number(number, expected):
        out.items.append(item("catalog_mismatch", "official_number", "Lệch danh mục: số hiệu trong văn bản khác",
                              catalog_value=expected, **proof_extra(number, out.provenance["official_number"])))
    out.items += duplicate_items(inputs.intake, inputs.stored, inputs.catalog_rows, inputs.appendices)


def _page_checks(out: Merge, inputs: Inputs, pages: Mapping[str, SourcePage]) -> None:
    url = inputs.catalog_row.get("source_url") or ""
    saved = {inputs.intake.get("saved_from_url")} | {page.saved_from_url for page in pages.values()}
    for link in sorted(saved - {None, url}):
        out.items.append(item("source_mismatch", "source_url", "URL của bản lưu khác source_url trong danh mục",
                              value=link, catalog_value=url))
    valid_from = out.meta.get("valid_from")
    for name, page in sorted(pages.items()):
        day = read_date(page.valid_from) if page.valid_from else None
        if day and valid_from and day.isoformat() != valid_from:
            out.items.append(item("source_mismatch", "valid_from", f"Trang nguồn {name} ghi ngày hiệu lực khác",
                                  value=valid_from, evidence=page.valid_from, evidence_file=name))


def _conclude(out: Merge, inputs: Inputs, pages: Mapping[str, SourcePage], catalog_status: str) -> StatusResult:
    doc_id = inputs.intake["doc_id"]
    targets = {doc_id, out.meta.get("consolidates")} - {None}
    metas = {**{row["doc_id"]: row for row in inputs.manifest}, doc_id: out.meta}
    relations = redate(metas, inputs.approved_relations)[1]
    moved_by = movers(metas, inputs.approved_relations)
    held = next((row for row in inputs.stored if row["doc_id"] == doc_id), {})

    def conclude(name: str | None = None) -> StatusResult:
        return conclude_status(
            status_as_of=status_as_of(inputs.today, inputs.status_override), catalog_status=catalog_status,
            **own_dates(out.meta, out.provenance, inputs.intake["file_name"]),
            relations=[r for r in relations if r["target_doc_id"] in targets],
            consolidated_through=out.meta.get("consolidated_through") or (),
            page=pages.get(name), page_file=name, held_status=held.get("status"),
            held_proof=(held.get("provenance") or {}).get("status"), moved_by=moved_by,
        )

    return combine_pages(conclude, pages, catalog_status)


def apply_status(out: Merge, inputs: Inputs, pages: Mapping[str, SourcePage]) -> tuple[StatusResult, bool]:
    catalog = inputs.catalog_row.get("status") or ""
    if catalog not in STATUS:
        out.items.append(item("schema", "status", "Giá trị status trong danh mục không hợp lệ", value=catalog))
        catalog = ""
    result = _conclude(out, inputs, pages, catalog)
    url = inputs.catalog_row.get("source_url") or None
    mark = f"mốc STATUS_AS_OF = {result.status_as_of}"
    out.meta["status"] = result.effective_status
    snap_dates = [d for d in (inputs.snapshot_dates.get(n) for n in pages) if d]
    out.meta["status_checked_at"] = max(snap_dates) if snap_dates else None
    pending = result.status is None and result.effective_status != UNKNOWN
    if suspended := page_items(pages, url):
        out.items += suspended  # instead of `status_conflict`: such a page always leaves the status open
    elif result.conflict:
        proof = result.basis[0] if result.basis else None
        out.items.append(item(
            "status_conflict", "status", f"Căn cứ trái nhau, không kết luận: {result.reason} ({mark})",
            value=result.effective_status, catalog_value=catalog, source_url=url,
            evidence=proof and proof.quote, evidence_file=proof and proof.evidence_file))
    elif result.status is None:
        if pending:
            out.items.append(item("status_unconfirmed", "status", "Cần người mở link xác nhận tình trạng hiệu lực",
                                  value=result.effective_status, source_url=url))
    else:
        proof = result.basis[0]
        out.provenance["status"] = proof.provenance()  # that of a date of the text stays as it is (may name an agent)
        if proof.kind == "valid_to" and (opened := out.provenance["status"].get("checked_at")):  # a person's link
            out.meta["status_checked_at"] = max([opened, *snap_dates])
        if result.status != (catalog or UNKNOWN):
            out.items.append(item(
                "status_conflict", "status", f"{result.reason} ({mark})", severity=WARN, value=result.status,
                catalog_value=catalog, method=proof.method, evidence=proof.quote,
                evidence_file=proof.evidence_file))
    if result.valid_to and not keeps_own_end(out.meta, out.provenance, inputs.intake["file_name"], result):
        if out.meta.get("valid_to") not in (None, result.valid_to):
            out.items.append(item("agent_conflict", "valid_to", "valid_to của B3 khác kết luận của bộ đọc",
                                  severity=WARN, value=out.meta["valid_to"]))
        out.meta["valid_to"] = result.valid_to
        out.provenance["valid_to"] = result.valid_to_basis.provenance()
    out.meta.setdefault("valid_to", None)
    if result.valid_to_missing and out.meta["valid_to"] is None:
        out.items.append(item("missing_required", "valid_to", "Hết hiệu lực toàn bộ nhưng chưa có ngày hết hiệu lực",
                              source_url=url))
    return result, pending or result.conflict


def schema_items(meta: Mapping, *, status_pending: bool, source_url: str | None = None) -> list[dict]:
    """Queue entries for `meta` against `document-meta.schema.json`. A missing or empty field is `missing_required`.

    `verified_by` is optional in the schema; `provenance.status` is excused only while the status waits for a person.
    """
    errors = [e.partition(": ")[::2] for e in validate("document-meta.schema.json", meta)]
    missing = {path for path, rule in errors if rule == _MISSING or (path in meta and meta[path] is None)}
    if "valid_to" in missing:
        missing.discard("valid_to")  # reported by the status step, which knows why
        errors = [(p, r) for p, r in errors if p != "valid_to"]
    out, listed = [], set()
    for path, rule in errors:
        parent, _, name = path.partition(".")
        if parent == "provenance" and (name in missing or (name == "status" and status_pending)):
            continue
        if path not in missing:
            out.append(item("schema", path, f"Meta ghép không đạt schema: {rule}"))
        elif path not in listed:
            listed.add(path)
            out.append(item("missing_required", path, "Trường bắt buộc còn trống", source_url=source_url))
    return out


def merge_fields(inputs: Inputs) -> tuple[Merge, dict[str, SourcePage]]:
    """The merged values before `status` is concluded, and the saved source pages."""
    intake, structure = inputs.intake, inputs.structure
    for name, record in (("intake.json", intake), ("structure.json", structure)):
        if record.get("stopped"):
            raise ValueError(f"b4: {name} đang ở trạng thái dừng ({record['stopped']['code']})")
    out = Merge()
    stale = [name for name, record in (("structure.json", structure), ("proposed.meta.json", inputs.proposed))
             if record and (record.get("id"), record.get("doc_id")) != (intake["id"], intake["doc_id"])]
    for name in stale:
        out.items.append(item("stale_input", name, "id hoặc doc_id khác intake.json, cần chạy lại", kind="document"))
    out.meta.update({name: intake[name] for name in _FROM_INTAKE if intake.get(name) not in (None, [])})
    doc_type = intake["doc_type"]
    out.meta["is_consolidated"] = doc_type == "vbhn"
    out.meta["parent_doc_id"] = None
    _from_catalog(out, inputs.catalog_row, doc_type)
    pages = {name: read_snapshot(html, site_of(inputs.catalog_row.get("source_url")) or "")
             for name, html in inputs.snapshots.items()}
    notes = () if "structure.json" in stale else tuple(f["text"] for f in structure["footnotes"])
    files = Files(intake["file_name"], inputs.text, pages, has_link_flag(inputs.catalog_row), notes)
    proposed = None if "proposed.meta.json" in stale else usable_proposal(out, inputs.proposed)
    merge_sources(out, {} if "structure.json" in stale else structure["fields"], proposed, files,
                  structure["nodes"], doc_type)
    catalog_checks(out, inputs)
    _page_checks(out, inputs, pages)
    said = None if "proposed.meta.json" in stale else inputs.proposed
    out.items += text_items(said, (inputs.text, *notes, *(a.text for a in inputs.appendices)))
    return out, pages


def check_fields(inputs: Inputs) -> FieldCheck:
    """Queue entries of the fields and the document, and the merged meta without the rejected values."""
    out, pages = merge_fields(inputs)
    intake, structure, doc_type = inputs.intake, inputs.structure, inputs.intake["doc_type"]
    status, pending = apply_status(out, inputs, pages)
    url = inputs.catalog_row.get("source_url") or None
    out.items += [*expiry_items(inputs.text, structure["nodes"], out.meta, url),
                  *retroactive_items(inputs.text, structure["nodes"], out.meta, url)]
    out.meta["provenance"] = out.provenance
    out.items += unlisted_numbers(out.meta, out.provenance)
    out.items += schema_items(out.meta, status_pending=pending, source_url=url)
    if "signers" not in out.meta and doc_type not in _NO_SIGNERS:
        out.items.append(item("signer_missing", "signers", "Không đọc được người ký", severity=WARN))
    for error in structure["errors"]:
        out.items.append(item("structure_error", structure_key(error), error["detail"], severity=BLOCK,
                              kind="document"))
    for issue in structure["issues"]:
        if issue["code"] == "pdf_table_raw":
            out.items.append(item("checklist", structure_key(issue), "Bảng lấy từ PDF, cần so với bản PDF",
                                  severity=WARN, kind="document"))
        elif issue["code"] in (*_FIELD_ISSUES, "part_join"):
            out.items.append(item("checklist", structure_key(issue), issue["detail"], severity=WARN, kind="document"))
    for entry in intake.get("received", ()):  # e.g. an annex in its own file
        if entry["role"] == "ignored" and "duplicate_of" not in entry:
            name = entry["inbox_name"]
            out.items.append(item("checklist", f"file|{name}", f"File {name} đã tải nhưng không được đọc: kiểm xem "
                                  "văn bản có thiếu phụ lục, mẫu hay phần nào không", severity=WARN, kind="document"))
    out.items += [*appendix_items(intake, structure, inputs.appendices, out.meta), *tie_items(intake)]
    return FieldCheck(out.items, out.meta, status, pending)


def build_report(inputs: Inputs, *, relation_items: Iterable[dict] = (), relations: Iterable[Mapping] = (),
                 check: FieldCheck | None = None) -> dict:
    """`report.json`. `relation_items` and `relations` come from the relation checks (T019); `passed` counts all."""
    check = check or check_fields(inputs)
    checked_relations = sorted((dict(r) for r in relations), key=lambda r: r["relation_id"])
    base_items, all_rels = settle_suspensions(check.items, check.merged_meta, inputs, checked_relations)
    settled_exc = settled_exception_keys(inputs.text, inputs.structure["nodes"], check.merged_meta, all_rels,
                                         doc_id=inputs.intake["doc_id"], original=check.merged_meta.get("consolidates"))
    base_items = [i for i in base_items if not (i["code"] == EXCEPTION and i["key"] in settled_exc)]
    found = [*base_items, *relation_items]
    found += unread_items(inputs.text, inputs.structure["nodes"], check.merged_meta, found,
                          [*all_rels, *inputs.approved_relations],
                          {inputs.intake["doc_id"], check.merged_meta.get("consolidates")} - {None})
    items = sort_items(found)
    report = {
        "id": inputs.intake["id"],
        "doc_id": inputs.intake["doc_id"],
        "inputs_sha256": inputs.inputs_sha256,
        "passed": not any(i["severity"] == BLOCK for i in items),
        "items": items,
        "merged_meta": check.merged_meta,
        "relations": checked_relations,
    }
    errors = validate("report.schema.json", report)
    if errors:
        raise ValueError("b4: report không đạt schema: " + "; ".join(errors))
    return report
