"""Per-document helpers of B1: names, document type and `.doc` conversion (spec 002 T016, research R4, R10)."""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from intake.check_catalog import slug
from intake.docx_text import read_docx
from intake.ids import doc_id_from_number, doc_type_from_number

_HEADING = re.compile(r"(BỘ LUẬT|LUẬT|NGHỊ QUYẾT|HIẾN PHÁP)(?!\w)")
_BODY_START = re.compile(r"(Căn cứ|Điều \d)")
_SHORT_MAX = 60


class SofficeMissing(Exception):
    pass


class ConvertError(Exception):
    pass


def soffice_convert(source: Path, out_dir: Path) -> Path:
    """`.doc` -> `.docx` in `out_dir`. Works on a copy so LibreOffice never writes beside the inbox file."""
    program = shutil.which("soffice")
    if not program:
        raise SofficeMissing
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "van_ban.doc"
        shutil.copyfile(source, copy)
        command = [program, "--headless", "--convert-to", "docx", "--outdir", str(out_dir), str(copy)]
        try:
            subprocess.run(command, check=True, capture_output=True, timeout=180)
        except (OSError, subprocess.SubprocessError) as error:
            raise ConvertError(type(error).__name__) from error
    converted = out_dir / "van_ban.docx"
    if not converted.is_file():
        raise ConvertError("soffice không tạo file docx")
    return converted


def document_id(official_number: str) -> str:
    """`doc_id` of a legal text. A number without a year needs the issue year, which B1 does not know."""
    number = official_number.strip()
    parts = number.split("/")
    if len(parts) == 2 and not parts[1].upper().startswith("VBHN"):
        raise ValueError(f"số hiệu {number!r} không có năm: chưa dựng được doc_id ở B1")
    return doc_id_from_number(number)


def short_name(title: str) -> str:
    """ASCII short name for the file name, cut at a word boundary."""
    text = slug(title)
    if len(text) > _SHORT_MAX:
        text = text[: _SHORT_MAX + 1].rsplit("-", 1)[0][:_SHORT_MAX]
    return text or "van-ban"


def heading_type(text: str, official_number: str) -> str | None:
    """Type of a National Assembly document from the type line above the body; `None` when it cannot be told.

    A gazette may print another text first (the order that promulgates a law), so the search starts at the number
    line of this document when the file has one, else at the top."""
    suffix = official_number.strip().rsplit("/", 1)[-1].upper()
    if not re.fullmatch(r"(UBTV)?QH[0-9]+", suffix):
        return None
    standing = suffix.startswith("UBTV")
    lines = [re.sub(r"\[\^\d+\]", "", line).strip() for line in text.split("\n")]
    own = re.compile(rf"(?:^|\|)\s*(?:[-_*]{{2,}}\s*)?(?:(?:Bộ luật|Luật|Nghị quyết)\s+)?[Ss]ố\s*:\s*"
                     rf"{re.escape(official_number.strip())}(?![\w/-])")
    start = next((i for i, line in enumerate(lines) if own.search(line)), 0)
    for line in lines[start:]:
        if _BODY_START.match(line):
            break
        match = _HEADING.match(line)
        if match and line == line.upper():
            if match[1] == "NGHỊ QUYẾT":
                return "nghi_quyet_ubtvqh" if standing else "nghi_quyet_qh"
            return None if standing else {"BỘ LUẬT": "bo_luat", "LUẬT": "luat", "HIẾN PHÁP": "hien_phap"}[match[1]]
    return None


def resolve_type(official_number: str, data: bytes, file_format: str) -> tuple[str, str] | None:
    """`(doc_type, basis)` from the number's suffix, else from the heading of the text."""
    doc_type = doc_type_from_number(official_number)
    if doc_type:
        return doc_type, "suffix"
    try:
        if file_format == "docx":
            text = read_docx(data).text
        else:
            from intake.pdf_text import read_pdf

            text = read_pdf(data).text
    except ValueError:
        return None
    doc_type = heading_type(text, official_number)
    return (doc_type, "heading") if doc_type else None
