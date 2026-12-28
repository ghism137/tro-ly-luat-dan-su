"""Which catalog row gets which inbox file, and why a row stops at B1 (spec 002 T016, data-model §12)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from intake.b1_doc import document_id
from intake.inbox import MIXED, Candidate, InboxFile, assemble, candidate, choose_text, part_number, unchecked_blocks

_RECEIVED = {"da_tai", "da_duyet"}


class Stop(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.stopped = {"code": code, "detail": detail}


@dataclass
class Row:
    row: dict[str, str]
    files: list[InboxFile]
    duplicates: dict[str, str]  # inbox name -> name of the same file received earlier
    candidates: list[Candidate]
    doc_id: str | None
    missing: str = ""  # part sets that lack a part

    def tied(self, best: Candidate) -> list[str]:
        """Files of the candidates as good as `best`, the chosen ones first."""
        same = sorted((c for c in self.candidates if c.rank == best.rank), key=lambda c: (c.rank, c.file.order))
        return list(dict.fromkeys(m.file.name for c in same for m in c.members))


def read_checks(path: Path) -> dict[str, set[tuple[str, str]]]:
    checks: dict[str, set[tuple[str, str]]] = {}
    if path.is_file():
        with path.open(encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle):
                pair = tuple((row.get(k) or "").strip().lower() for k in ("ket_qua", "model_ket_qua"))
                checks.setdefault(row.get("sha256") or "", set()).add(pair)
    return checks


def find_duplicates(rows: list[dict], files: dict[str, list[InboxFile]],
                    approved: set[str]) -> dict[str, dict[str, str]]:
    """Identical files. The approved rows were received first, then catalog order, then file name.

    An approved row counts for the others only with its files of the store (`approved`, sha256): what was put in
    `nhap/` for it since then changes nothing for them.
    """
    received = [r for r in rows if r["download_status"] in _RECEIVED]
    first: dict[str, str] = {}
    out: dict[str, dict[str, str]] = {}
    for row in sorted(received, key=lambda r: r["download_status"] != "da_duyet"):
        own: dict[str, str] = {}  # files of an approved row that only that row knows
        for file in files.get(row["id"], []):
            earlier = first.get(file.sha256) or own.get(file.sha256)
            if earlier:
                out.setdefault(row["id"], {})[file.name] = earlier
            elif row["download_status"] == "da_duyet" and file.sha256 not in approved:
                own[file.sha256] = file.name
            else:
                first[file.sha256] = file.name
    return out


def prepare(row: dict, files: list[InboxFile], duplicates: dict[str, str], checks: dict) -> Row:
    candidates = [
        candidate(f, checks) for f in files if f.kind in ("docx", "doc", "pdf") and f.name not in duplicates
    ]
    try:
        doc_id = document_id(row["official_number"])
    except ValueError:
        doc_id = None
    candidates, missing = assemble(candidates, row["id"])
    return Row(row, files, duplicates, candidates, doc_id, missing)


def find_rival(mine: Row, best: Candidate, others: list[Row]) -> str | None:
    """Id of another row of the same `doc_id` whose file goes before ours (data-model §12)."""
    ahead = []
    for other in others:
        theirs = choose_text(other.candidates)[0]
        if other.doc_id == mine.doc_id and theirs and (theirs.rank, theirs.file.order) < (best.rank, best.file.order):
            ahead.append((theirs.rank, theirs.file.order, other.row["id"]))
    return min(ahead)[2] if ahead else None


def received_files(mine: Row, chosen: Candidate | None, pdf: InboxFile | None,
                   appendices: frozenset[str] | set[str] = frozenset()) -> list[dict]:
    out, seen, original_doc = [], {}, False
    later = {m.file.name for m in chosen.parts} if chosen else set()
    for file in sorted(mine.files, key=lambda f: f.order):
        same = mine.duplicates.get(file.name) or seen.get(file.sha256)
        seen.setdefault(file.sha256, file.name)
        role = "ignored"
        if same:
            pass
        elif file.name in appendices:
            role = "appendix"
        elif file.name in later:
            role = "text_part"
        elif chosen and file == chosen.file:
            role = "original_doc" if file.kind == "doc" else "text"
            original_doc = original_doc or file.kind == "doc"
        elif file.kind == "html":
            role = "source_snapshot"
        elif file == pdf:
            role = "original_pdf"
        elif file.kind == "doc" and not original_doc:
            role, original_doc = "original_doc", True
        entry = {"inbox_name": file.name, "sha256": file.sha256, "role": role}
        out.append(entry | ({"duplicate_of": same} if same else {}))
    return out


def notices_for(mine: Row, tie: bool, received: list[dict]) -> list[str]:
    out = []
    if tie:
        out.append("duplicate_document: nhiều file ngang hạng, khác nội dung, đang dùng file đầu theo tên. B4 sẽ chặn "
                   "duyệt: accept để giữ, hoặc đổi tên thành _p1, _p2 nếu là hai phần của một văn bản")
    if mine.missing:
        out.append(f"{mine.missing}: các file phần đó không được đọc")
    kinds = {f.name: f.kind for f in mine.files}
    for entry in received:
        if entry["role"] != "ignored":
            continue
        name = entry["inbox_name"]
        if "duplicate_of" in entry:
            reason = f"trùng nội dung với {entry['duplicate_of']}"
        elif kinds[name] == "appendix":
            reason = ("phụ lục hoặc mẫu ở file riêng không được đọc: mẫu hay file số sai thì kiểm xem nội dung đã có "
                      "trong văn bản chưa; phụ lục thì đặt tên {id}_plNN, chỉ được đọc khi văn bản chính không dừng")
        elif part_number(next(f for f in mine.files if f.name == name), mine.row["id"]):
            reason = "phần của một bộ không đủ hoặc không được chọn"
        elif kinds[name] == "other":
            reason = "đuôi file không nhận"
        else:
            reason = "không được chọn làm bản chữ"
        out.append(f"bỏ qua {name}: {reason}")
    return out


def select_text(mine: Row, others: list[Row]) -> Candidate:
    """The file to read, or `Stop` with the reason there is none."""
    if not mine.row["source_url"].strip():
        raise Stop("missing_source_url", "dòng danh mục thiếu source_url")
    if mine.missing and not any(c.rank is not None or None in (m.result for m in c.members) for c in mine.candidates):
        raise Stop("missing_part", f"{mine.missing}. Thêm đủ các phần (_p1, _p2, …, cùng đuôi file) rồi chạy lại B1")
    if not mine.candidates:
        if any(f.name in mine.duplicates and f.kind in ("docx", "doc", "pdf") for f in mine.files):
            raise Stop("duplicate_file", "file văn bản trùng hẳn với file đã nhận: "
                        + ", ".join(sorted(set(mine.duplicates.values()))))
        raise Stop("missing_file", "không có file docx, doc hoặc pdf của mã này trong nhap/quy_pham/")
    best = choose_text(mine.candidates)[0]
    unchecked = unchecked_blocks(mine.candidates, best)
    if unchecked:
        raise Stop("file_check", "chưa có kết quả kiểm dạng file, hoặc code và model khác nhau: "
                    + ", ".join(sorted(unchecked)))
    if best is None:
        raise Stop("unusable_file", "file hỏng, vỡ font hoặc không có chữ; không file nào dùng được")
    if best.rank >= MIXED:
        worst = max(best.members, key=lambda m: m.own_rank())
        raise Stop("ocr", f"{worst.file.name} cần OCR (spec 009)")
    rival = find_rival(mine, best, others) if mine.doc_id else None
    if rival:
        raise Stop("duplicate_document", f"cùng doc_id với dòng {rival}, file của dòng đó được chọn (data-model §12)")
    return best
