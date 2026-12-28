"""B1: separate appendix files `{id}_plNN` of a document (spec 002 FR-034, data-model §2).

An appendix that cannot be used gets `stopped` with a reason; it never stops the parent document.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from intake.b1_files import Convert, convert_doc, retrieved_at
from intake.b1_rows import Row, Stop
from intake.ids import appendix_locator
from intake.inbox import MIXED, Candidate, InboxFile, candidate, choose_text, unchecked_blocks

_NUMBER = re.compile(r"[ _.\-]*pl[ _\-]*([0-9]+)", re.IGNORECASE)


def appendix_number(file: InboxFile, catalog_id: str) -> int | None:
    """Number of an appendix file (`pl1` and `pl01` are the same); `None` for a form or an invalid number."""
    found = _NUMBER.match(file.path.stem[len(catalog_id):]) if file.kind == "appendix" else None
    return int(found[1]) if found and 0 < int(found[1]) < 100 else None


def groups(mine: Row) -> dict[int, list[InboxFile]]:
    out: dict[int, list[InboxFile]] = {}
    for file in sorted(mine.files, key=lambda f: f.order):
        number = appendix_number(file, mine.row["id"])
        if number is not None:
            out.setdefault(number, []).append(file)
    return dict(sorted(out.items()))


def _choose(mine: Row, files: list[InboxFile], checks: dict) -> tuple[InboxFile, Candidate | None, Stop | None]:
    """`(file named in the entry, chosen candidate, why none can be used)`, by the ranks of data-model §12."""
    own = [f for f in files if f.name not in mine.duplicates]
    if not own:
        return files[0], None, Stop("duplicate_file", f"{files[0].name} trùng hẳn với file đã nhận "
                                    f"{mine.duplicates[files[0].name]}")
    candidates = [candidate(replace(f, kind=f.path.suffix.lower()[1:]), checks) for f in own]
    best, tie = choose_text(candidates)
    unchecked = unchecked_blocks(candidates, best)
    if unchecked:
        return own[0], None, Stop("file_check", "chưa có kết quả kiểm dạng file, hoặc code và model khác nhau: "
                                  + ", ".join(sorted(unchecked)))
    if best is None:
        return own[0], None, Stop("unusable_file", ", ".join(f.name for f in own)
                                  + ": file hỏng, vỡ font hoặc không có chữ")
    named = next(f for f in own if f.name == best.file.name)
    if best.rank >= MIXED:
        return named, None, Stop("ocr", f"{named.name} cần OCR (spec 009)")
    if tie:
        ties = sorted(c.file.name for c in candidates if c.rank == best.rank)
        return named, None, Stop("duplicate_document", "nhiều file ngang hạng, khác nội dung: " + ", ".join(ties)
                                 + "; chỉ giữ một file đúng trong nhap/")
    return named, best, None


def build(mine: Row, checks: dict, base: str, out: Path, previous: Mapping, same_inputs: bool,
          convert: Convert) -> tuple[list[dict], dict[str, bytes]]:
    """`(entries of `appendices`, the copies to write)`. `previous`: the last `intake.json` of this document."""
    entries, copies = [], {}
    old = {e["doc_id"]: e for e in previous.get("appendices", ())}
    for number, files in groups(mine).items():
        place = appendix_locator(number)
        doc_id = f"{mine.doc_id}__{place}"
        named, chosen, stop = _choose(mine, files, checks)
        entry = {"doc_id": doc_id, "inbox_name": named.name, "stopped": None}
        entries.append(entry)
        try:
            if stop:
                raise stop
            file_format = "pdf" if chosen.file.kind == "pdf" else "docx"
            name = f"{base}__{place}.{file_format}"
            if chosen.file.kind == "doc":
                before = old.get(doc_id, {})
                kept = out / name if same_inputs and before.get("file_name") == name else None
                if kept and kept.is_file() and \
                        hashlib.sha256(kept.read_bytes()).hexdigest() != before.get("file_sha256"):
                    kept = None
                data = convert_doc(chosen.file.path, kept, convert)
            else:
                data = chosen.file.path.read_bytes()
            copies[name] = data
            entry |= {"file_name": name, "file_format": file_format, "file_sha256": hashlib.sha256(data).hexdigest(),
                      "retrieved_at": retrieved_at(chosen.file.path)}
        except Stop as error:
            entry["stopped"] = error.stopped
    return entries, copies


def notices(entries: list[dict]) -> list[str]:
    """What the person running B1 has to do about each separate appendix."""
    out = []
    for entry in entries:
        place = entry["doc_id"].rsplit("__", 1)[1]
        stop = entry["stopped"]
        if stop:
            out.append(f"phụ lục {place} KHÔNG dùng được ({stop['code']}): {stop['detail']}. Thay file trong nhap/ rồi "
                       "chạy lại B1; hoặc khi duyệt accept kèm note để nhập văn bản không có phụ lục này")
        else:
            out.append(f"phụ lục {place}: đã nhận {entry['inbox_name']}")
    return out
