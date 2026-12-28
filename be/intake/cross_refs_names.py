"""Names and numbers of other documents ("Bộ luật Lao động", "Nghị định số …"), for `intake.cross_refs`."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from .ids import doc_id_from_number

_LAW = r"(?:Bộ\s+[Ll]uật|Luật|Pháp\s+lệnh)"
_OTHER = (r"(?:[Nn]ghị\s+định|[Tt]hông\s+tư(?:\s+liên\s+tịch)?|[Nn]ghị\s+quyết(?:\s+liên\s+tịch)?|[Qq]uyết\s+định"
          r"|[Cc]hỉ\s+thị|[Cc]ông\s+văn|[Vv]ăn\s+bản\s+hợp\s+nhất)")
_ANY = rf"(?:{_LAW}|[Bb]ộ\s+luật|luật|pháp\s+lệnh|{_OTHER}|Hiến\s+pháp)"
KIND_RE = re.compile(rf"(?<!\w)(?<![Pp]háp ){_ANY}(?!\w)")
# A PDF may break a number after a hyphen ("NĐ- CP"): what follows must then be a whole upper-case agency code.
_SPLIT = r"(?:[ \t\xa0]+|[ \t\xa0]*\n[ \t\xa0]*)(?=[A-ZĐ]{2}[A-ZĐ0-9]*(?!\w))"
_NUM = rf"(\d+\s*/\s*(?:\d{{4}}\s*/\s*)?[A-ZĐ][A-ZĐ0-9]*(?:-(?:{_SPLIT})?[A-ZĐ0-9]+(?!\w))*)(?![\w/]|-\w)"
_DIRECT = re.compile(rf"\s*(?:số\s*:?\s*)?{_NUM}")
# A law's name may stand between the kind and "số": no other kind, no word that starts a clause, no sentence break.
_NOT_NAME = rf"(?:(?:tại|theo|được|là|này|đó|của|thì|khi|phải|do|số|quy\s+định|hướng\s+dẫn)(?!\w)|{_LAW}|{_OTHER})"
_NAMED_NUMBER = re.compile(rf"((?:(?!(?<!\w){_NOT_NAME})[^.;:()\x01\d]){{1,200}}?)\s+số\s*:?\s*{_NUM}")
_AMENDED = re.compile(r"một\s+số\s+điều\s+(?:của\s+)?(?:các\s+)?$")
_SELF = re.compile(r"\s+này(?!\w)")
_THAT = re.compile(r"\s+(?:đó|nêu\s+trên|trên)(?!\w)")
_WORD = re.compile(r"(,?)(\s+)([^\W\d_]+)")
_AMENDS = re.compile(rf"\s+sửa\s+đổi(?:,\s*bổ\s+sung)?\s+một\s+số\s+điều\s+(?:của\s+)?(?:các\s+)?(?={_LAW})")
_LAW_RE = re.compile(_LAW)
_OF = re.compile(r"\s*(?:của\s+)?")
_YEAR = re.compile(r"\s+(?:ngày\s+\d{1,2}\s+tháng\s+\d{1,2}\s+)?năm\s+(\d{4})(?!\d)")
_STOP = frozenset("""này đó thì là được có của các những theo về tại khi phải không thuộc trong cho đối để do đã sẽ cũng
    nêu trên dưới ngày năm số người mà nhằm hiện khác với từ đến nếu trường hướng sau trước áp điều khoản điểm quy
    hoặc bị chưa vẫn như""".split())
_PROPER = frozenset("Việt Nam".split())
_BODIES = frozenset("Chính Quốc Tòa Toà Viện Ủy Uỷ".split())  # "Luật Tổ chức Chính phủ"


@dataclass
class Doc:
    end: int
    kind: str  # "self", "numbered", "named", "unknown"
    doc_id: str | None = None


def _number_id(number: str) -> str | None:
    try:
        return doc_id_from_number("".join(number.split()))
    except ValueError:
        return None


def _name_end(text: str, pos: int) -> int | None:
    """End of the name of a law whose kind word ends at `pos`; `None` when no name follows."""
    amends = _AMENDS.match(text, pos)
    if amends:
        inner = _LAW_RE.match(text, amends.end())
        return _name_end(text, inner.end())
    first = _WORD.match(text, pos)
    if not first or first[1] or not first[3][0].isupper():
        return None
    end, prev = first.end(), first[3]
    while m := _WORD.match(text, end):
        comma, word, extra = m[1], m[3], m.end()
        if word == "và" and not comma:
            m = _WORD.match(text, extra)
            if not m or m[1] or not m[3].islower() or m[3] in _STOP:
                break
            word, extra = m[3], m.end()
        elif word[0].isupper():
            if comma or not (word in _PROPER or (prev == "chức" and word in _BODIES)):
                break
        elif word in _STOP and not (word == "quy" and text[extra:].lstrip().startswith("phạm")):
            break
        end, prev = extra, word
    return end


def _named_number(text: str, pos: int) -> re.Match[str] | None:
    """"<name> số <number>" after a law's kind word; an amending law's name holds the kind of the law it amends."""
    amends = _AMENDS.match(text, pos)
    return _NAMED_NUMBER.match(text, _LAW_RE.match(text, amends.end()).end() if amends else pos)


def _key(name: str) -> str:
    return " ".join(name.split()).casefold()


def aliases(text: str, quoted: Callable[[int], bool]) -> dict[str, set[str]]:
    """Law names the document itself gives a number to: "bộ luật lao động" -> {"45/2019/QH14"}."""
    found: dict[str, set[str]] = {}
    for m in KIND_RE.finditer(text):
        if not _LAW_RE.match(m[0]) or quoted(m.start()):
            continue
        if _AMENDED.search(text, max(0, m.start() - 40), m.start()):
            continue  # "... một số điều của Bộ luật X số N": N may be the amending law's
        named = _NAMED_NUMBER.match(text, m.end())
        if named and named[1].lstrip()[:1].isupper():
            found.setdefault(_key(f"{m[0]} {named[1]}"), set()).add("".join(named[2].split()))
    return found


def read(text: str, pos: int, known_names: dict[str, set[str]], quoted: bool) -> Doc | None:
    """The document mention that starts with a kind word at `pos`."""
    kind = KIND_RE.match(text, pos)
    if not kind:
        return None
    end = kind.end()
    if m := _SELF.match(text, end):
        return Doc(m.end(), "self")
    if m := _THAT.match(text, end):
        return Doc(m.end(), "unknown")
    if m := _DIRECT.match(text, end):
        return Doc(m.end(), "numbered", _number_id(m[1]))
    if kind[0].startswith("Hiến"):
        return Doc(end, "named")
    if not _LAW_RE.match(kind[0]):
        return None
    name_end = _name_end(text, end)
    if name_end is None:
        return None
    if m := _named_number(text, end):
        return Doc(m.end(), "numbered", _number_id(m[2]))
    year = _YEAR.match(text, name_end)
    return Doc(year.end() if year else name_end, "named", _alias(text, pos, name_end, year, known_names, quoted))


def _alias(text: str, pos: int, end: int, year, known_names: dict[str, set[str]], quoted: bool) -> str | None:
    """The number the document wrote for this name, only when there is exactly one and no year disagrees."""
    numbers = known_names.get(_key(text[pos:end]))
    if quoted or not numbers or len(numbers) != 1:
        return None
    number = next(iter(numbers))
    if year and f"/{year[1]}/" not in number:
        return None
    return _number_id(number)


def owner(text: str, pos: int, known_names: dict[str, set[str]], quoted: bool) -> Doc | None:
    """The document an article phrase ending at `pos` belongs to: "... [của] Luật này"."""
    return read(text, _OF.match(text, pos).end(), known_names, quoted)
