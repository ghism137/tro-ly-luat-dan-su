"""B1: receive the hand-downloaded files of legal texts (spec 002 T016, FR-012, FR-013, FR-028).

For each catalog row with `download_status = da_tai`, and for an approved one asked for by id (`b1_replace`), writes
`xu_ly/{id}/intake.json` and the named copies beside it. The inbox is only read; `van_ban/` is written by B5 alone
(FR-017). The same inputs give the same bytes and a file that is already right is not written again (research R9).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from data_paths import data_root, require_dir
from intake import b1_appendix
from intake import b1_replace
from intake.b1_doc import resolve_type, short_name, soffice_convert
from intake.b1_files import Convert, convert_doc, retrieved_at
from intake.b1_rows import (Row, Stop, find_duplicates, find_rival, notices_for, prepare, read_checks,
                            received_files, select_text)
from intake.catalog import read_catalog
from intake.cli_common import approval_pending
from intake.html_text import read_snapshot
from intake.inbox import choose_text, part_number, scan_folder
from intake.jsonio import write_bytes_atomic, write_json
from intake.parts import file_list
from intake.schemas import validate

VERSION = "b1-1"
_DOMAINS = {"lao_dong", "hon_nhan_gia_dinh", "dat_dai", "chung"}


@dataclass
class Result:
    id: str
    item: dict
    notices: list[str] = field(default_factory=list)  # for the person running B1, not stored
    unchanged: bool = False  # an approved document without a new file: nothing written


@dataclass
class Run:
    results: list[Result] = field(default_factory=list)
    skipped: int = 0  # rows `bo_qua` (FR-028)
    extra_files: list[str] = field(default_factory=list)  # files of `bo_qua` rows
    unmatched: list[str] = field(default_factory=list)
    not_due: list[str] = field(default_factory=list)  # asked for by id, but neither `da_tai` nor `da_duyet`
    pending: list[str] = field(default_factory=list)  # an approval stopped while writing: B1 leaves them alone


def _build(mine: Row, others: list[Row], checks: dict, out: Path, convert: Convert) -> tuple[Result, dict[str, bytes]]:
    """The work item and the files it owns in `xu_ly/{id}/`, nothing written yet."""
    row, catalog_id = mine.row, mine.row["id"]
    best, tie = choose_text(mine.candidates)
    pdfs = [f for f in mine.files
            if f.kind == "pdf" and f.name not in mine.duplicates and not part_number(f, catalog_id)]
    original = sorted(pdfs, key=lambda f: f.order)[0] if pdfs and best and best.file.kind != "pdf" else None
    inputs = {
        "version": VERSION,
        "row": row,
        "files": [[f.name, f.sha256] for f in mine.files],
        "duplicates": mine.duplicates,
        "checks": [sorted(checks.get(f.sha256, ())) for f in mine.files],
        "mtime": retrieved_at(best.file.path) if best else None,
        "rival": find_rival(mine, best, others) if best and mine.doc_id else None,
    }
    if separate := b1_appendix.groups(mine):  # no new key for a document without them: its bytes stay
        inputs["appendices"] = [[f.name, retrieved_at(f.path)] for found in separate.values() for f in found]
    fingerprint = hashlib.sha256(json.dumps(inputs, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()
    item = {"id": catalog_id, "inputs_sha256": fingerprint, "stopped": None, "catalog_row": row}
    if row["official_number"].strip():
        item["official_number"] = row["official_number"].strip()
    if mine.doc_id:
        item["doc_id"] = mine.doc_id
    files: dict[str, bytes] = {}
    chosen, appendices = None, []
    try:
        chosen = select_text(mine, others)
        item["text_source"] = "docx" if chosen.file.kind != "pdf" else "pdf_text"
        if not mine.doc_id:
            raise Stop("doc_id", f"không dựng được doc_id từ số hiệu {row['official_number']!r} (thiếu năm hoặc sai dạng)")
        if row["domain"] not in _DOMAINS:
            raise Stop("domain", "cột domain của danh mục không hợp lệ")
        crawler = row["assignee"].strip()
        if not crawler or "@" in crawler or len(crawler) > 50:
            raise Stop("assignee", "cột assignee trống hoặc không phải tên hay mã (không ghi email)")
        base = f"{mine.doc_id}__{short_name(row['title'])}"
        file_format = "pdf" if chosen.file.kind == "pdf" else "docx"
        file_name = f"{base}.{file_format}"
        previous = _previous(out)
        same_inputs = previous.get("inputs_sha256") == fingerprint
        before = dict(file_list(previous)) if same_inputs and previous.get("file_name") else {}
        copies = []  # (name, bytes) of part 1, 2, …
        for number, member in enumerate(chosen.members, 1):
            name = file_name if number == 1 else f"{base}__p{number}.{file_format}"
            if member.file.kind == "doc":
                kept = out / name if name in before else None
                if kept and kept.is_file() and hashlib.sha256(kept.read_bytes()).hexdigest() != before[name]:
                    kept = None
                copies.append((name, convert_doc(member.file.path, kept, convert)))
            else:
                copies.append((name, member.file.path.read_bytes()))
        data = copies[0][1]
        resolved = resolve_type(row["official_number"], data, file_format)
        if not resolved:
            raise Stop("doc_type", "không xác định được loại văn bản từ số hiệu hay dòng tên loại")
        files.update(copies)
        if original:
            files[f"{base}.pdf"] = original.path.read_bytes()
        appendices, extra = b1_appendix.build(mine, checks, base, out, previous, same_inputs, convert)
        files |= extra
        snapshots, snapshot_hashes, saved_at, saved_from = [], {}, {}, None
        received = received_files(mine, chosen, original, {a["inbox_name"] for a in appendices})
        kept_pages = {e["inbox_name"] for e in received if e["role"] == "source_snapshot"}
        for file in sorted((f for f in mine.files if f.name in kept_pages), key=lambda f: f.order):
            name = f"{base}__nguon{f'-{len(snapshots) + 1}' if snapshots else ''}.html"
            raw = file.path.read_bytes()
            files[name] = raw
            snapshot_hashes[name] = hashlib.sha256(raw).hexdigest()
            saved_at[name] = retrieved_at(file.path)
            page = read_snapshot(raw.decode("utf-8", errors="replace"), row["source_site"])
            saved_from = saved_from or page.saved_from_url
            snapshots.append(name)
        item |= {
            "domain": row["domain"], "doc_type": resolved[0], "doc_type_basis": resolved[1], "file_name": file_name,
            "file_path": f"xu_ly/{catalog_id}/{file_name}", "file_format": file_format,
            "file_sha256": hashlib.sha256(data).hexdigest(), "original_pdf": f"{base}.pdf" if original else None,
            "source_snapshot": snapshots, "saved_from_url": saved_from,
            "retrieved_at": inputs["mtime"], "crawler": crawler,
        }
        if snapshot_hashes:
            item["source_snapshot_sha256"] = snapshot_hashes
            item["source_snapshot_saved_at"] = saved_at
        if len(copies) > 1:
            item["file_parts"] = [{"file_name": name, "file_sha256": hashlib.sha256(part).hexdigest()}
                                  for name, part in copies[1:]]
        if tie and len(tied := mine.tied(chosen)) > 1:
            item["tied_files"] = tied
        if appendices:
            item["appendices"] = appendices
    except Stop as stop:
        item["stopped"], files, appendices = stop.stopped, {}, []
        if chosen is None and best and stop.stopped["code"] == "ocr":
            chosen, item["text_source"] = best, "ocr"
        received = received_files(mine, chosen, None)
    item["received"] = received
    notices = notices_for(mine, tie, received) + b1_appendix.notices(appendices)
    return Result(catalog_id, item, notices), files


def _previous(out: Path) -> dict:
    try:
        value = json.loads((out / "intake.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _write(out: Path, item: dict, files: dict[str, bytes]) -> None:
    """Write what differs; drop the copies an earlier run made that the item no longer names."""
    errors = validate("intake.schema.json", item)
    if errors:
        raise ValueError(f"{item['id']}: intake.json không đạt schema: {'; '.join(errors)}")
    previous = _previous(out)
    for name, data in files.items():
        path = out / name
        if not path.is_file() or path.read_bytes() != data:
            write_bytes_atomic(path, data)
    if previous != item:
        write_json(out / "intake.json", item)
    owned = [previous.get("file_name"), previous.get("original_pdf"), *previous.get("source_snapshot", []),
             *(a.get("file_name") for a in previous.get("appendices", ())),
             *(a["file_name"] for a in previous.get("file_parts", ()))]
    for name in owned:
        if name and name not in files and Path(name).name == name and "__" in name:
            (out / name).unlink(missing_ok=True)


def _again(root: Path, mine: Row, checks: dict, out: Path, convert: Convert) -> Result:
    """An approved row asked for by id (data-model §12). No other row competes with it for a file."""
    approved = b1_replace.Approved(root, mine, out)
    if approved.nothing_new():
        return Result(mine.row["id"], {}, unchanged=True)
    result, owned = _build(mine, [], checks, out, approved.converter(convert))
    changed = approved.another(result.item)
    if changed is False and approved.holds():
        result.unchanged = True
        return result
    _write(out, result.item, owned)
    if approved.emptied():
        result.notices.append("nhap/ không còn file văn bản nào của mã này, xu_ly/ đang giữ lượt khác bản đã duyệt. "
                              f"Muốn về bản cũ thì đặt lại file đã duyệt vào nhap/ rồi chạy b1 {mine.row['id']}")
    elif changed:
        result.notices.append("văn bản đã duyệt: kho và danh mục giữ nguyên tới khi approve lại; muốn thôi thì bỏ "
                              "file mới khỏi nhap/ rồi chạy lại b1")
    else:
        result.notices.append("văn bản đã duyệt, file không đổi: đã ghi lại xu_ly/. Muốn duyệt lại thì chạy b2, b4")
    return result


def receive(ids: Iterable[str] | None = None, *, root: Path | None = None, convert: Convert = soffice_convert) -> Run:
    """Run B1 for `ids`, or for every row due when `ids` is `None`. An unknown id raises `ValueError`."""
    root = Path(root) if root else data_root()
    inbox = require_dir(root / "nhap", "nhap/")
    rows = read_catalog(require_dir(root / "danh_muc", "danh_muc/") / "catalog.csv")
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise ValueError("catalog: có mã bị lặp")
    wanted = None if ids is None else list(dict.fromkeys(ids))
    unknown = [i for i in wanted or [] if i not in by_id]
    if unknown:
        raise ValueError(f"không có mã trong catalog.csv: {', '.join(unknown)}")
    files, unmatched = scan_folder(inbox / "quy_pham", set(by_id))
    skipped = [r for r in rows if r["download_status"] == "bo_qua"]
    run = Run(skipped=len(skipped), unmatched=unmatched)
    run.extra_files = [f.name for r in skipped for f in files.get(r["id"], [])]
    checks = read_checks(root / "xu_ly" / "kiem_dang_file.csv")
    stored = b1_replace.approved_shas(root) if any(r["download_status"] == "da_duyet" for r in rows) else set()
    duplicates = find_duplicates(rows, files, stored)
    due = {
        r["id"]: prepare(r, files.get(r["id"], []), duplicates.get(r["id"], {}), checks)
        for r in rows if r["download_status"] == "da_tai"
    }
    approved = {
        r["id"]: prepare(r, files.get(r["id"], []), duplicates.get(r["id"], {}), checks)
        for r in rows if r["download_status"] == "da_duyet" and r["id"] in (wanted or ())
    }
    run.not_due = [i for i in wanted or [] if i not in due and i not in approved]
    for catalog_id in (r["id"] for r in rows):
        mine = due.get(catalog_id) or approved.get(catalog_id)
        if mine is None or (wanted is not None and catalog_id not in wanted):
            continue
        out = root / "xu_ly" / catalog_id
        if approval_pending(out):
            run.pending.append(catalog_id)
            continue
        if catalog_id in approved:
            run.results.append(_again(root, mine, checks, out, convert))
            continue
        others = [other for other_id, other in due.items() if other_id != catalog_id]
        result, owned = _build(mine, others, checks, out, convert)
        _write(out, result.item, owned)
        run.results.append(result)
    return run
