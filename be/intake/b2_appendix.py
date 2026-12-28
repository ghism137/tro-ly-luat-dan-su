"""B2 for separate appendices: `text__plNN.md` and `structure__plNN.json` (spec 002 FR-034, data-model §2).

No article is asked for. What depends on the parent document (`appendix_preface`, `appendix_parent_mismatch`) is
checked by B4, which knows the checked `consolidates`.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ingestion.v2_appendix import empty_picture_pages
from intake.b2_common import footnotes, read_json, warnings
from intake.docx_text import read_docx
from intake.jsonio import write_bytes_atomic, write_json
from intake.pdf_text import read_pdf
from intake.schemas import validate
from intake.structure import PARSER_VERSION, parse_document

VERSION = "b2-pl-1"
_EMPTY = {"parser_version": PARSER_VERSION, "nodes": [], "excluded_ranges": [], "footnotes": [], "fields": {},
          "errors": [], "issues": []}


def names(entry: dict) -> tuple[str, str]:
    """(text file, structure file) of one appendix entry."""
    place = entry["doc_id"].rsplit("__", 1)[1]
    return f"text__{place}.md", f"structure__{place}.json"


def fingerprint(intake: dict, entry: dict, actual_sha256: str) -> str:
    inputs = [VERSION, PARSER_VERSION, intake["inputs_sha256"], actual_sha256, entry["doc_id"], entry["file_name"]]
    return hashlib.sha256(json.dumps(inputs, ensure_ascii=False).encode("utf-8")).hexdigest()


def read_file(folder: Path, entry: dict) -> tuple[bytes | None, str]:
    name = entry["file_name"]
    try:
        data = (folder / name).read_bytes() if Path(name).name == name else None
    except OSError:
        data = None
    return data, hashlib.sha256(data).hexdigest() if data is not None else ""


def _structure(entry: dict, data: bytes) -> tuple[dict, str | None]:
    try:
        doc = read_docx(data) if entry["file_format"] == "docx" else read_pdf(data)
        parsed = parse_document(doc.text, "standard", images=doc.images)
        errors, issues = warnings(doc)
        if entry["file_format"] == "pdf" and (pages := empty_picture_pages(data, doc)):
            errors.append({"code": "page_needs_ocr", "detail": f"trang {' '.join(pages)} không có chữ nhưng có ảnh"})
    except Exception as error:  # readers raise more than ValueError on a damaged file
        stop = {"code": "unreadable_file", "detail": f"không đọc được {entry['file_name']}: {type(error).__name__}"}
        return {**_EMPTY, "stopped": stop}, None
    out = {"parser_version": PARSER_VERSION, "stopped": None, "nodes": parsed.nodes,
           "excluded_ranges": parsed.excluded_ranges, "footnotes": footnotes(doc, parsed), "fields": {},
           "errors": parsed.errors + errors, "issues": parsed.issues + issues}
    if entry["file_format"] == "pdf":
        out["removed_lines"] = doc.removed_lines
    return out, doc.text


def extract_appendices(folder: Path, intake: dict) -> list[str]:
    """Write the two files of every usable appendix, drop those of the others. Returns what a person should know."""
    notes, keep = [], set()
    for entry in intake.get("appendices", ()):
        if entry["stopped"]:
            continue
        text_name, structure_name = names(entry)
        keep |= {text_name, structure_name}
        data, actual = read_file(folder, entry)
        base = {"id": intake["id"], "doc_id": entry["doc_id"], "inputs_sha256": fingerprint(intake, entry, actual)}
        previous = read_json(folder / structure_name)
        if previous.get("inputs_sha256") == base["inputs_sha256"] and \
                (previous.get("stopped") or (folder / text_name).is_file()):
            structure, text = previous, None
        else:
            if actual != entry["file_sha256"]:
                stop = {"code": "file_changed", "detail": f"file_sha256 của {entry['file_name']} lệch intake.json, "
                        "chạy lại B1"}
                structure, text = {**_EMPTY, "stopped": stop}, None
            else:
                structure, text = _structure(entry, data)
            structure = {**base, **structure}
            errors = validate("structure.schema.json", structure)
            if errors:
                raise ValueError(f"{structure_name}: không đạt schema: {'; '.join(errors)}")
            # As for the document: never leave a tree beside another text.
            (folder / structure_name).unlink(missing_ok=True)
            if text is None:
                (folder / text_name).unlink(missing_ok=True)
            else:
                write_bytes_atomic(folder / text_name, text.encode("utf-8"))
            write_json(folder / structure_name, structure)
        if stop := structure.get("stopped"):
            notes.append(f"phụ lục {entry['doc_id']}: B2 không đọc được: {stop['detail']}")
    for pattern in ("text__pl[0-9][0-9].md", "structure__pl[0-9][0-9].json"):  # names only B2 writes
        for path in folder.glob(pattern):
            if path.name not in keep:
                path.unlink()
    return notes
