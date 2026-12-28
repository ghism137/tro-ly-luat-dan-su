"""B2: text, structure and rule-based fields of a received legal text (spec 002 T017; FR-008, FR-014, FR-018,
FR-033).

Writes `xu_ly/{id}/text.md` and `structure.json` from the copy B1 made. Offsets of the tree refer to `text.md` as
written. A structure error does not stop: it goes to `errors` for B4. The same inputs give the same bytes (research R9).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

from data_paths import data_root, require_dir
from intake.b2_appendix import extract_appendices
from intake.b2_common import footnotes, read_json, warnings
from intake.b2_fields import extract_fields
from intake.docx_text import read_docx
from intake.jsonio import write_bytes_atomic, write_json
from intake.parts import file_list, read_parts
from intake.pdf_text import read_pdf
from intake.schemas import validate
from intake.structure import PARSER_VERSION, parse_document
from intake.textdoc import TextDoc
from intake.textjoin import join

VERSION = "b2-1"
_AMENDING_TITLE = re.compile(r"sửa đổi|bổ sung", re.I)
_AMENDING_CLAUSE = re.compile(r"(?:sửa đổi|bổ sung)[^.;\n]{0,200}như sau", re.I)
_NO_TEXT_STOPS = ("file_changed", "unreadable_file")


@dataclass
class Result:
    id: str
    status: str  # written, unchanged, stopped, not_run
    reason: str = ""
    notes: tuple[str, ...] = ()  # about separate appendices


@dataclass
class Run:
    results: list[Result] = field(default_factory=list)


def genre_of(intake: dict, text: str) -> str:
    """Genre for `parse_document`. It never changes the tree, only whether a lone quotation mark is a blocking error.
    Before relations exist, any sign of amendment counts, so that such an error reaches the review queue."""
    if intake.get("doc_type") == "vbhn":
        return "consolidated"
    row = intake.get("catalog_row") or {}
    if (row.get("role") == "Sửa đổi" or _AMENDING_TITLE.search(row.get("title", ""))
            or _AMENDING_CLAUSE.search(text)):
        return "amending"
    return "standard"


def _fingerprint(intake: dict, actual_sha256: str) -> str:
    row = intake.get("catalog_row") or {}
    inputs = [VERSION, PARSER_VERSION, intake["inputs_sha256"], actual_sha256, intake.get("doc_type"),
              intake.get("file_name"), row.get("role"), row.get("title")]
    return hashlib.sha256(json.dumps(inputs, ensure_ascii=False).encode("utf-8")).hexdigest()


def _structure(intake: dict, doc: TextDoc) -> dict:
    """The content of structure.json apart from `id`, `doc_id` and `inputs_sha256`."""
    parsed = parse_document(doc.text, genre_of(intake, doc.text), images=doc.images)
    errors, issues = warnings(doc)
    fields, field_issues = extract_fields(doc.text, parsed.excluded_ranges, intake["doc_type"], intake["file_name"])
    stopped = None
    if not any(node["level"] == "dieu" for node in parsed.nodes):
        stopped = {"code": "no_article", "detail": "không tìm thấy Điều nào trong văn bản"}
    out = {"parser_version": PARSER_VERSION, "stopped": stopped, "nodes": parsed.nodes,
           "excluded_ranges": parsed.excluded_ranges, "footnotes": footnotes(doc, parsed), "fields": fields,
           "errors": parsed.errors + errors, "issues": parsed.issues + issues + field_issues}
    if intake["text_source"] == "pdf_text" or intake.get("file_parts"):
        out["removed_lines"] = doc.removed_lines
    return out


def _write(out: Path, structure: dict, text: str | None) -> None:
    errors = validate("structure.schema.json", structure)
    if errors:
        raise ValueError(f"{structure['id']}: structure.json không đạt schema: {'; '.join(errors)}")
    # Drop the old result first: a crash between the two files must not leave a tree beside another text.
    (out / "structure.json").unlink(missing_ok=True)
    if text is None:
        (out / "text.md").unlink(missing_ok=True)
    else:
        write_bytes_atomic(out / "text.md", text.encode("utf-8"))
    write_json(out / "structure.json", structure)


def _stop(out: Path, base: dict, code: str, detail: str) -> Result:
    empty = {"parser_version": PARSER_VERSION, "nodes": [], "excluded_ranges": [], "footnotes": [], "fields": {},
             "errors": [], "issues": []}
    _write(out, {**base, **empty, "stopped": {"code": code, "detail": detail}}, None)
    return Result(out.name, "stopped", detail)


def _process(out: Path) -> Result:
    catalog_id = out.name
    intake = read_json(out / "intake.json")
    if not intake or validate("intake.schema.json", intake):
        return Result(catalog_id, "not_run", "intake.json thiếu hoặc không đạt schema, chạy lại B1")
    if intake["stopped"]:
        return Result(catalog_id, "not_run", f"B1 đã dừng: {intake['stopped']['code']}")
    if intake["text_source"] == "ocr":
        return Result(catalog_id, "not_run", "bản chữ cần OCR (spec 009)")
    datas, hashes = read_parts(out, intake)
    actual = "+".join(hashes)  # one part: the sha256 itself
    base = {"id": intake["id"], "doc_id": intake["doc_id"], "inputs_sha256": _fingerprint(intake, actual)}
    previous = read_json(out / "structure.json")
    if previous.get("inputs_sha256") == base["inputs_sha256"]:
        stop = previous.get("stopped") or {}
        if (out / "text.md").is_file() or stop.get("code") in _NO_TEXT_STOPS:
            return Result(catalog_id, "unchanged", stop.get("detail", ""))
    changed = [name for (name, sha), found in zip(file_list(intake), hashes) if sha != found]
    if changed:
        return _stop(out, base, "file_changed", f"file_sha256 của {', '.join(changed)} lệch intake.json, chạy lại B1")
    reader = read_docx if intake["file_format"] == "docx" else read_pdf
    try:
        doc = join([reader(data) for data in datas])
    except Exception as error:  # readers raise more than ValueError on a damaged file; the message may quote it
        return _stop(out, base, "unreadable_file", f"không đọc được file: {type(error).__name__}")
    structure = {**base, **_structure(intake, doc)}
    _write(out, structure, doc.text)
    stop = structure["stopped"]
    return Result(catalog_id, "stopped" if stop else "written", stop["detail"] if stop else "")


def extract(ids: Iterable[str] | None = None, *, root: Path | None = None) -> Run:
    """Run B2 for `ids`, or for every `xu_ly/` folder with an `intake.json`. An unknown id raises `ValueError`."""
    work = require_dir((Path(root) if root else data_root()) / "xu_ly", "xu_ly/")
    known = sorted(p.parent.name for p in work.glob("*/intake.json"))
    wanted = known if ids is None else list(dict.fromkeys(ids))
    unknown = [i for i in wanted if i not in known]
    if unknown:
        raise ValueError(f"chưa qua B1 (không có xu_ly/{{id}}/intake.json): {', '.join(unknown)}")
    return Run([_with_appendices(work / catalog_id) for catalog_id in wanted])


def _with_appendices(out: Path) -> Result:
    result = _process(out)
    intake = read_json(out / "intake.json")
    if intake and not validate("intake.schema.json", intake):
        result.notes = tuple(extract_appendices(out, intake))
    return result
