"""Full names in the signature block (spec 001 FR-030: names only, no office; never guessed).

A name counts only after a mark of office ("TM.", "KT.", a title) and only when it opens with a Vietnamese family
name, so a title or a place in capitals is not taken for a person. A name that is not recognised is left out.
"""

from __future__ import annotations

import re

from intake.evidence import contains_quote
from intake.structure.common import MARK, Line
from intake.structure.tail import _OFFICE

_SURNAMES = frozenset("""
NGUYỄN TRẦN LÊ PHẠM HOÀNG HUỲNH PHAN VŨ VÕ ĐẶNG BÙI ĐỖ HỒ NGÔ DƯƠNG LÝ ĐÀO ĐOÀN ĐINH TRỊNH TRƯƠNG LƯƠNG LƯU MAI
LÂM CAO HÀ TÔ TẠ THÁI TÔN QUÁCH TRIỆU CHU CHÂU KIỀU NÔNG GIÀNG LÒ PHÙNG VƯƠNG KHUẤT DOÃN UÔNG ĐÀM BẾ HỨA TỪ TỐNG
NGHIÊM THÂN PHÍ NINH LỤC MA SÙNG THÀO VÀNG HẦU MÙA KSOR KPĂ CHẨU HẠ VI LỘC ÂU MÃ
""".split())
_PLACES = frozenset({"HÀ NỘI", "HÀ GIANG", "HÀ NAM", "HÀ TĨNH", "THÁI BÌNH", "THÁI NGUYÊN", "LÂM ĐỒNG", "CAO BẰNG",
                     "NINH BÌNH", "NINH THUẬN", "HỒ CHÍ MINH", "VĨNH PHÚC"})
# A family name in capitals glued to a title in the same table cell must follow the end of an office name.
_OFFICE_END = frozenset({"TRƯỞNG", "TỊCH", "TƯỚNG", "NHIỆM", "ĐỐC", "ÁN", "TOÁN", "PHỦ", "CAO"})
_MARKED = re.compile(rf"(?<!\w)(?:TM|KT|TL|TUQ|Q)\.|(?<!\w)(?:{_OFFICE})(?!\w)|XÁC THỰC")
_MARKS = re.compile(MARK)
_WORD = re.compile(r"[^\W\d_]+(?:['’-][^\W\d_]+)*")


def _name_at_end(segment: str) -> str | None:
    words = segment.split()
    if not words or not _WORD.fullmatch(words[-1]):
        return None
    upper = words[-1].isupper()
    start = len(words)
    while (start and _WORD.fullmatch(words[start - 1]) and words[start - 1][0].isupper()
           and words[start - 1].isupper() == upper):
        start -= 1
    for i in range(start, len(words) - 1):
        if words[i].upper() not in _SURNAMES or len(words) - i > 6:
            continue
        if upper and i > 0 and words[i - 1].isupper() and words[i - 1] not in _OFFICE_END:
            continue
        name = " ".join(words[i:])
        return None if name.upper() in _PLACES else name
    return None


def _cells(line: Line):
    """`(start, end, text)` of each cell of a table row, else of the whole line: a row may hold a long recipient list
    beside the signature, too long to quote."""
    if not line.text.startswith("|"):
        yield line.start, line.end, line.text
        return
    for match in re.finditer(r"[^|]+", line.text):
        cell = match[0].strip()
        if cell:
            start = line.start + match.start() + match[0].index(cell)
            yield start, start + len(cell), cell


def read_signers(text: str, lines: list[Line]) -> tuple[list[str], str] | None:
    """`(names, quote)` from the lines of the recipients and signature block, or `None`."""
    marked = None  # offset of the first line or cell with a mark of office
    names: list[str] = []
    spans: list[tuple[int, int]] = []
    for line in lines:
        for start, end, cell in _cells(line):
            cell = " ".join(_MARKS.sub("", cell).split()).rstrip(" .;")
            if "Nơi nhận" in cell or cell.startswith(("-", "+", "•", "–")):
                continue
            if marked is None and _MARKED.search(cell):
                marked = start
            name = _name_at_end(cell) if marked is not None else None
            if name and name not in names:
                names.append(name)
                spans.append((start, end))
    if not names:
        return None
    end = spans[-1][1]
    for start in (marked, spans[0][0]):  # the whole block when it fits, else the lines of the names
        quote = text[start:end]
        if len(quote) <= 500 and all(contains_quote(quote, name) for name in names):
            return names, quote
    return None
