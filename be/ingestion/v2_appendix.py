"""What makes ingestion block an appendix file that `accepted_issues` cannot let through (spec 002 FR-034).

Ingestion v2 and the intake steps (B2, B4) use these same checks, so a reviewer sees before approving every reason
that would block the file later. The errors of `parse_document` are the other reasons; a person can explain those.
"""

from __future__ import annotations

import io
import re

from intake.file_kind import image_pixels_of
from intake.textdoc import TextDoc

LOST_TEXT = ("formula_not_read", "object_not_read", "endnotes_not_read")
UNUSABLE = "appendix_unusable"  # `accepted_issues` of the parent: a separate appendix that was left out
_NUMBER = re.compile(r"__pl([0-9]{2})$")


def empty_picture_pages(data: bytes, doc: TextDoc) -> list[str]:
    """PDF pages without text but with a picture: `file_kind` calls it a scan only when the picture is large."""
    empty = [int(warning.split(":")[1]) for warning in doc.warnings if warning.startswith("page_without_text:")]
    if not empty:
        return []
    from pypdf import PdfReader

    pages = PdfReader(io.BytesIO(data)).pages
    return [str(number) for number in empty if image_pixels_of(pages[number - 1].get("/Resources"))]


def content_errors(doc_id: str, text: str, nodes: list[dict]) -> list[tuple[str, str]]:
    """An appendix file holds nothing but the appendix its `__plNN` names and what `check_preface` let through."""
    outside, end = [], 0
    for node in nodes:
        if node["level"] in ("mo-dau", "phu-luc"):
            outside.append(text[end:node["char_start"]])
            end = node["char_end"]
    out = []
    size = len("".join("".join([*outside, text[end:]]).split()))
    if size:
        out.append(("appendix_outside_text", f"file phụ lục có {size} ký tự nằm ngoài phụ lục"))
    found = sorted({node["locator"] for node in nodes if node["level"] in ("dieu", "phu-luc")})
    number = _NUMBER.search(doc_id)[1]
    if found != [f"pl{number}"]:
        out.append(("appendix_number_mismatch",
                    f"số phụ lục lệch: doc_id ghi pl{number}, đọc được {', '.join(found) or 'không có'}"))
    return out
