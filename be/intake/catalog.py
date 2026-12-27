"""Read `danh_muc/catalog.csv` and change the two cells the pipeline owns (spec 002 T008; spec 001 FR-009).

The catalog is written by people, so an update rewrites only the characters of the changed cells. BOM, column and
row order, line ends, the quoting of other cells and cells that hold line breaks stay byte for byte. B5 uses it
for `download_status` and `status` (spec 002 FR-017, FR-027). A file that cannot be read exactly is not written.
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Mapping
from pathlib import Path

from intake.check_catalog import DOWNLOAD, STATUS
from intake.ids import doc_id_from_number
from intake.jsonio import write_bytes_atomic

COLUMNS = (
    "id", "title", "official_number", "doc_id", "domain", "groups", "role", "priority", "verify", "status",
    "download_status", "source_url", "source_site", "assignee", "notes",
)
_ALLOWED = {"download_status": DOWNLOAD, "status": STATUS - {""}}
_CELL = re.compile(r'("(?:[^"]|"")*"|(?!")[^,\r\n]*)(,|\r\n|\r|\n|\Z)')

Span = tuple[int, int]


def row_doc_id(row: Mapping[str, str]) -> str:
    """`doc_id` of a row: the cell, else built from `official_number` (people leave the cell blank); "" if neither."""
    if cell := (row.get("doc_id") or "").strip():
        return cell
    try:
        return doc_id_from_number(row.get("official_number") or "")
    except ValueError:
        return ""


def _records(text: str) -> list[list[Span]]:
    """Start and end of every cell of every record that is not an empty line."""
    records, cells, at = [], [], 0
    while at < len(text) or cells:
        match = _CELL.match(text, at)
        if not match:
            raise ValueError(f"catalog: dấu ngoặc kép sai ở dòng {text.count(chr(10), 0, at) + 1}")
        cells.append(match.span(1))
        at = match.end()
        if match[2] != ",":
            if len(cells) > 1 or cells[0][0] != cells[0][1]:
                records.append(cells)
            cells = []
    return records


def _value(text: str, span: Span) -> str:
    cell = text[span[0] : span[1]]
    return cell[1:-1].replace('""', '"') if cell.startswith('"') else cell


def _load(path: Path) -> tuple[str, str, list[str], list[tuple[dict[str, str], list[Span]]]]:
    """`(bom, text, header, rows)`; raises `ValueError` when the columns or a row cannot be trusted."""
    text = Path(path).read_bytes().decode("utf-8")
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    text = text.removeprefix(bom)
    records = _records(text)
    values = [[_value(text, span) for span in cells] for cells in records]
    # The standard reader must see the same table, otherwise the cell positions cannot be relied on.
    try:
        expected = [row for row in csv.reader(io.StringIO(text, newline=""), strict=True) if row]
    except csv.Error as error:
        raise ValueError(f"catalog: file CSV hỏng ({error})") from error
    if values != expected:
        raise ValueError("catalog: không đọc được chắc chắn các ô")
    header = values[0] if values else []
    missing = [name for name in COLUMNS if name not in header]
    if missing or len(set(header)) != len(header):
        raise ValueError(f"catalog: thiếu cột {missing} hoặc trùng tên cột")
    rows = []
    for row, spans in zip(values[1:], records[1:]):
        if not any(row):
            continue
        if len(row) != len(header):
            raise ValueError(f"catalog: dòng {row[0]!r} có {len(row)} ô, tiêu đề có {len(header)}")
        rows.append((dict(zip(header, row)), spans))
    return bom, text, header, rows


def read_catalog(path: Path) -> list[dict[str, str]]:
    """Rows as `column -> text`, in file order; extra columns are kept."""
    return [row for row, _ in _load(path)[3]]


def update_row(
    path: Path, catalog_id: str, *, download_status: str | None = None, status: str | None = None
) -> dict[str, str]:
    """Set the given cells of row `catalog_id` and return the row as it was before.

    `None` leaves a cell alone. An unknown or repeated id, or a value outside the allowed list, raises `ValueError`
    and nothing is written.
    """
    changes = {k: v for k, v in (("download_status", download_status), ("status", status)) if v is not None}
    for column, value in changes.items():
        if value not in _ALLOWED[column]:
            raise ValueError(f"catalog: giá trị {column} không hợp lệ: {value!r}")
    bom, text, header, rows = _load(path)
    found = [(row, spans) for row, spans in rows if row["id"] == catalog_id]
    if len(found) != 1:
        raise ValueError(f"catalog: mã {catalog_id!r} có {len(found)} dòng, cần đúng 1")
    row, spans = found[0]
    edits = [(spans[header.index(c)], v) for c, v in changes.items() if row[c] != v]
    for (start, end), value in sorted(edits, reverse=True):
        quote = '"' if text[start:end].startswith('"') else ""
        text = text[:start] + quote + value + quote + text[end:]
    if edits:
        write_bytes_atomic(path, (bom + text).encode("utf-8"))
    return row
