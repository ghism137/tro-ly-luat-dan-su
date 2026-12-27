"""Where the letterhead of the document stands (data-model §3).

A gazette prints other texts first (a table of contents, the order that promulgates a law). The document's own
letterhead is therefore the one around the last number line before its first chapter or article.
"""

from __future__ import annotations

import re

from intake.structure.common import ARTICLE_RE, MARK, Line, heading

_HEAD_LINES = 30  # without a number line
_BACK = 8  # lines of agency names and national title above a number line
_FORWARD = 10
_TITLE = re.compile(r"(?:BỘ LUẬT|LUẬT(?! SỐ)|NGHỊ ĐỊNH|THÔNG TƯ|NGHỊ QUYẾT|QUYẾT ĐỊNH|HIẾN PHÁP|PHÁP LỆNH|LỆNH|"
                    r"VĂN BẢN HỢP NHẤT)(?![\w:])")
MARKS = re.compile(MARK)
NATION = re.compile(r"CỘNG\s+H(?:ÒA|OÀ)\s+XÃ\s+HỘI\s+CHỦ\s+NGHĨA(?:\s+VIỆT\s+NAM)?")
MOTTO = re.compile(r"Độc lập\s*[-–—]\s*Tự do\s*[-–—]\s*Hạnh phúc", re.I)
DATE = re.compile(r"(?<![^\W\d_])([^\W\d_][^,;:\d|]{0,40}),\s*ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+\d{4}(?!\d)")
# "Số:", "Luật số:", ... only where a line or a table cell begins, or after a rule of dashes.
NUMBER_LEAD = re.compile(r"(?:^|(?<=\|)|(?<=--)|(?<=__)|(?<=\*\*))[ \t]*"
                         r"(?:(?:Bộ luật|Luật|Nghị quyết|Pháp lệnh|Lệnh)\s+)?[Ss]ố\s*:\s*", re.M)


def _bare(line: Line) -> str:
    return MARKS.sub("", line.text).strip()


def _opens_body(bare: str) -> bool:
    upper = not any(c.islower() for c in bare)
    return bool(bare.startswith("Căn cứ") or ARTICLE_RE.match(bare) or heading(bare) or (upper and _TITLE.match(bare)))


def _is_letterhead(line: Line) -> bool:
    bare = _bare(line)
    for pattern in (NATION, MOTTO, DATE):
        bare = pattern.sub("", bare)
    return not any(c.islower() for c in bare) and not _TITLE.match(bare)


def letterhead(lines: list[Line]) -> list[Line]:
    """The lines that may hold the number, date and agency of this document."""
    first_unit = next((i for i, ln in enumerate(lines) if ARTICLE_RE.match(_bare(ln))
                       or ((head := heading(_bare(ln))) and head[0] in ("part", "chapter"))), len(lines))
    anchor = next((i for i in range(first_unit - 1, -1, -1) if NUMBER_LEAD.search(_bare(lines[i]))), None)
    if anchor is None:
        end = next((i for i, ln in enumerate(lines[:_HEAD_LINES]) if _opens_body(_bare(ln))), None)
        return lines[:min(len(lines), _HEAD_LINES) if end is None else end]
    start = anchor
    while start and anchor - start < _BACK and _is_letterhead(lines[start - 1]):
        start -= 1
    end = anchor + 1
    while end < len(lines) and end - anchor <= _FORWARD and not _opens_body(_bare(lines[end])):
        end += 1
    return lines[start:end]
