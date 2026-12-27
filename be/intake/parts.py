"""The files of one document published in several parts (spec 002 FR-012), and files that tie (data-model §12).

A record (`intake.json` or a meta) names part 1 in `file_name`, `file_sha256` and the others in `file_parts`.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path

from intake.b4_items import item


def file_list(record: Mapping) -> list[tuple[str, str]]:
    """(file name, sha256) of every part, in joining order."""
    return [(record["file_name"], record["file_sha256"]),
            *((p["file_name"], p["file_sha256"]) for p in record.get("file_parts", ()))]


def read_parts(folder: Path, record: Mapping) -> tuple[list[bytes | None], list[str]]:
    """Bytes and actual sha256 of each part; `None` and an empty string for a file that cannot be read."""
    datas, hashes = [], []
    for name, _ in file_list(record):
        try:
            data = (folder / name).read_bytes() if Path(name).name == name else None
        except OSError:
            data = None
        datas.append(data)
        hashes.append(hashlib.sha256(data).hexdigest() if data is not None else "")
    return datas, hashes


def tie_items(intake: Mapping) -> list[dict]:
    """Two files of one rank and different content: nothing may choose silently."""
    tied = intake.get("tied_files")
    if not tied:
        return []
    detail = (f"Nhiều file ngang hạng, khác nội dung: {', '.join(tied)}. accept để dùng file đã chọn ({tied[0]}); "
              "nếu đó là hai phần của một văn bản thì đổi tên thành _p1, _p2 rồi chạy lại B1, B2, B4")
    return [item("duplicate_document", f"{intake['doc_id']}|tied_files", detail, kind="document")]
