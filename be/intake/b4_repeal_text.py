"""Which documents one ";" part of a sentence names, and what each number is there (spec 002 FR-016, research R24).

Pure. Every official number gets a role from the words since the number before it: `target`, or a reason it is not
asked for a relation (`history` of amendments, the replacing text `agent`, a `ref`erence, part of another title
`desc`, the `date` of effect, an `except`ion, a text `kept` in force). In doubt a number is a target: a reviewer can
drop an entry, a repeal nobody is told about is never seen again. The text given here has its quotations masked.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from intake.cross_refs_text import ATOM_RE, RANGE, read_chain
from intake.evidence import _ANY_NUMBER
from intake.ids import locator
from intake.structure.tail import roman

_KIND = (r"(?<!\w)(?<![Pp]háp )(?:Bộ\s+[Ll]uật|Luật|Hiến\s+pháp|Quyết\s+định|Chỉ\s+thị"
         r"|(?i:pháp\s+lệnh|nghị\s+quyết|nghị\s+định|thông\s+tư)(?:\s+(?i:liên\s+tịch))?)(?!\w)")
KIND = re.compile(_KIND)
_UNIT = r"(?i:điểm|khoản|điều|chương|mục|phụ\s+lục|mẫu)"
_TRIGGER = re.compile(r"hết\s+hiệu\s+lực|bãi\s+bỏ|thay\s+thế", re.I)
_VERB = r"(?:sửa\s+đổi|bổ\s+sung|thay\s+thế|bãi\s+bỏ)"
_AND = r"(?:\s*,\s*(?:và\s+)?|\s+(?:và\s+)?)"
_HISTORY = re.compile(rf"(?:(?:đã\s+)?được\s+(?:sửa\s+đổi|bổ\s+sung)|đã\s+(?:được|bị)\s+{_VERB})(?:{_AND}{_VERB})*",
                      re.I)
_BY = re.compile(r"\b(?:theo|tại|bởi|bằng)\b")
# Verbs that are part of a heading ("sửa đổi, bổ sung, bãi bỏ một số …") or that take words away, not units.
_HEADING = re.compile(rf"(?:sửa\s+đổi|bổ\s+sung)(?:{_AND}{_VERB})*\s+một\s+số", re.I)
_PHRASE = re.compile(rf"(?:thay\s+thế|bãi\s+bỏ)(?:{_AND}(?:thay\s+thế|bãi\s+bỏ))?\s+(?:một\s+số\s+)?(?:các\s+)?"
                     r"(?:cụm\s+từ|từ\s+ngữ|từ\s*§)", re.I)
_AGENT = re.compile(rf"\b(?:bằng|bởi)\s+(?:quy\s+định\s+(?:tại\s+)?)?(?:các\s+)?(?:{_KIND}|{_UNIT}\b)")
# Not any "theo": names of laws hold it ("… theo hợp đồng").
_REF = re.compile(rf"(?<!kèm )\b[Tt]heo\s+(?:(?:các\s+)?(?:(?i:quy\s+định)|{_UNIT})\b|(?:các\s+)?(?:{_KIND}))"
                  r"|\b[Cc]ăn\s+cứ\b|\b(?:trường\s+hợp|đối\s+tượng)\s+quy\s+định\s+tại\b")
# Words that open the title of the document already named: what follows belongs to that title.
_DESC = re.compile(r"\b(?:quy\s+định|hướng\s+dẫn|sửa\s+đổi|bổ\s+sung|về|(?<!lực )thi\s+hành|thực\s+hiện)\b")
_DATED = re.compile(r"\b(?:[Tt]ừ|[Tt]rước|[Ss]au)\s+(?:ngày|khi|thời\s+điểm)\s+[^,;]*?(?<!hết )\bcó\s+hiệu\s+lực")
# "Trường hợp Nghị định số … được thay thế thì …" ends nothing by itself.
_IF = re.compile(r"\b(?:[Kk]hi|[Nn]ếu|[Tt]rường\s+hợp)\b[^;.]*?\bthì\b")
DATED, HISTORY = _DATED, _HISTORY  # also read by ingestion (FR-037)
_ENDED = re.compile(r"hết\s+hiệu\s+lực|(?:được|bị)\s+(?:bãi\s+bỏ|thay\s+thế)")
# Between A and B in "A … thay thế số B".
_ACTS = re.compile(r"(?:(?!\b(?:được|bị)\b)[^,;])*?\s+(?:đã\s+)?(?:thay\s+thế|bãi\s+bỏ)\s+(?:(?!\bsố\b)[^,;])*?\bsố\b")
# What ends here is a paper, not the text it was issued under.
_PAPER = re.compile(r"\s*(?:(?i:các|những)\s+)?(?i:giấy\s+(?:phép|chứng\s+nhận|xác\s+nhận)|chứng\s+chỉ|văn\s+bằng|thẻ"
                    r"|hợp\s+đồng|thỏa\s+ước)(?!\w)")
# "Bãi bỏ một số điều của các văn bản sau đây": a part of each text listed below, not placed.
_SOME_OF = re.compile(r"(?i:một\s+phần|một\s+số\s+(?:điều|khoản|điểm|quy\s+định|nội\s+dung)[^:]*?"
                      r"\b(?:của|tại|trong|thuộc))(?!\w)")
KEPT = re.compile(r"tiếp\s+tục|vẫn\s+còn|(?<!hết )còn\s+hiệu\s+lực")
EXCEPT = re.compile(r"(?<!khấu )(?<!giảm )(?<!loại )(?<!bù )(?<!\w)trừ(?!\w)")
# A new member of a list: "…, Luật số", "và khoản 2 …", "và số".
_JOINED = re.compile(r"(?:,|(?<!\w)(?:và|cùng(?:\s+với)?)(?!\w))\s*(?=(?:(?i:quy\s+định)\s+(?:tại\s+)?)?"
                     rf"(?:(?i:các)\s+)?(?:{_KIND}|{_UNIT}\b|số\b)|$)")
_SELF = re.compile(rf"\s*,?\s*(?:của\s+|tại\s+|ban\s+hành\s+kèm\s+theo\s+)?(?:(?:{_KIND})\s+)?này(?!\w)")
_APPENDIX = re.compile(r"(?i:phụ\s+lục)(?:\s+(?i:số))?\s+([IVXL]+|\d+)(?!\w)")
_SOME = re.compile(r"(?i:một\s+số|một\s+phần|đoạn|(?:điểm|khoản|điều)(?:\s*,\s*(?:điểm|khoản|điều))*\s+sau"
                   r"|phụ\s+lục(?!\s+(?:số\s+)?(?:[IVXL]+|\d+))"
                   r"|(?:quy\s+định|nội\s+dung)\s+(?:tại|về|liên\s+quan|của|đối\s+với|sau))(?!\w)")
_DIVISION = re.compile(r"(?i:chương|tiểu\s+mục|mục)\s+(?:[IVXL]+|\d+|này|sau)(?!\w)")
_FORM = re.compile(r"(?i:mẫu)(?:\s+(?i:số))?\s+\d")
_NOT_NAME = re.compile(r"\s+(?:này|đó|trên|sau|nêu|dưới|khác|số)(?!\w)|\s*[:,;.]|\s*$")
_NAME_PLACE = re.compile(r"(?:^|[:,;]|\bvà|(?i:bãi\s+bỏ|thay\s+thế)(?:\s+(?i:toàn\s+bộ))?|\b(?i:các)"
                         r"|(?i:điều|khoản)\s+\d+[a-zđ]?\s+của)$")
_LEVEL = {"hiến pháp": 7, "bộ luật": 6, "luật": 6, "pháp lệnh": 5, "nghị định": 4, "quyết định": 3, "thông tư": 2,
          "chỉ thị": 1}


@dataclass
class Mention:
    number: str
    role: str
    parts: set = field(default_factory=set)  # locators, "?" (a part not placed); empty: the whole text


@dataclass(frozen=True)
class _Head:
    level: int
    resolution: bool  # a Nghị quyết
    year: int


def triggers(segment: str) -> list[re.Match[str]]:
    """The verbs of `segment` that end the effect of something."""
    skipped = [m.span() for pattern in (_HISTORY, _HEADING, _PHRASE) for m in pattern.finditer(segment)]
    return [m for m in _TRIGGER.finditer(segment) if not any(a <= m.start() < b for a, b in skipped)]


def _head(kind: str | None, number: str) -> _Head:
    suffix = number.upper().rsplit("/", 1)[-1]
    name = " ".join((kind or "").casefold().split()).removesuffix(" liên tịch")
    resolution = name == "nghị quyết" or (not name and suffix.startswith("NQ"))
    if resolution:
        level = 2 if "HĐTP" in suffix else 5 if "UBTVQH" in suffix else 6
    elif name in _LEVEL:
        level = _LEVEL[name]
    else:
        level = 6 if "QH" in suffix else 4 if suffix.startswith(("NĐ", "ND")) else 3 if suffix.startswith("Q") else 2
    year = re.match(r"\d+/(\d{4})/", number)
    return _Head(level, resolution, int(year[1]) if year else 0)


def _can_amend(head: _Head, other: _Head) -> bool:
    """A text is amended only by a later one of its own rank or higher; a Nghị quyết amends only a Nghị quyết."""
    if other.resolution != head.resolution and other.resolution:
        return False
    return other.level >= head.level and not (head.year and other.year and other.year < head.year)


def parts_of(zone: str) -> set:
    """The places `zone` names in the other document: locators and "?"; empty when it names none."""
    out: set = set()
    unknown, pos = False, 0
    while found := ATOM_RE.search(zone, pos):
        chain = read_chain(zone, found.start())
        if not chain:
            pos = found.end()
            continue
        atoms, _, pos = chain
        if _SELF.match(zone, pos):
            continue  # a place of this very text
        parents = {a.parent for a in atoms}
        for at, leaf in enumerate(atoms):
            if at in parents:
                continue
            path, node = {}, at
            while node is not None:
                path[atoms[node].level] = atoms[node].value
                node = atoms[node].parent
            if None in path.values():
                continue  # "Điều này"
            if RANGE in path.values() or 3 not in path:
                unknown = True
                continue
            try:
                out.add(locator(article=path[3], clause=path.get(2), point=path.get(1)))
            except ValueError:
                unknown = True
    for found in _APPENDIX.finditer(zone):
        if not _SELF.match(zone, found.end()):
            number = roman(found[1])
            out |= {f"pl{number:02d}"} if number and number < 100 else {"?"}
    if _FORM.search(zone):
        return {"?"}  # a form is less than the appendix or article holding it
    if _DIVISION.search(zone) or (not out and (unknown or _SOME.search(zone))):
        out.add("?")
    return out


def own_units(segment: str, *, passive: bool) -> set:
    """Places a verb of `segment` takes: what follows "bãi bỏ", "thay thế"; with `passive`, also what precedes."""
    out: set = set()
    for verb in triggers(segment):
        before = segment[:verb.start()]
        if verb[0].casefold().startswith("hết") or re.search(r"\b(?:được|bị)\s+$", before):
            if passive:
                out |= parts_of(before)
            continue
        after = re.match(rf"\s+(?:(?i:toàn\s+bộ)\s+)?(?:(?i:các|một\s+số)\s+)?(?={_UNIT}\b)", segment[verb.end():])
        if after:
            rest = segment[verb.end():]
            stop = re.search(r"\bbằng\b|" + EXCEPT.pattern, rest)
            rest = rest[:stop.start()] if stop else rest
            if not _ANY_NUMBER.search(rest):  # else the places are of the text numbered after them
                out |= parts_of(rest)
    return out


def lead_units(segment: str) -> set:
    """Places a lead-in names for every text listed under it: "Bãi bỏ Điều 5 của các văn bản sau đây:"."""
    placed = own_units(segment, passive=True) - {"?"}
    return placed or ({"?"} if _SOME_OF.search(segment) else set())


def listed_units(segment: str) -> set:
    """Places of an item of a list that names no verb: what stands before any history or reference."""
    cues = [m.start() for p in (_HISTORY, _REF, _AGENT) if (m := p.search(segment))]
    return parts_of(segment[:min(cues, default=len(segment))])


def _zone(fresh: str, first: bool) -> str:
    """The words before the name of the document a number stands for: where its places are written."""
    if not first and (joint := _JOINED.search(fresh)):
        fresh = fresh[joint.end():]
    kind = next((m for m in KIND.finditer(fresh) if not re.match(r"\s+này(?!\w)", fresh[m.end():])), None)
    return fresh[:kind.start()] if kind else fresh


def _title_of_unnamed(fresh: str) -> bool:
    """"Thông tư hướng dẫn Nghị định số …": the number is of the second text; the first is only named."""
    kinds = list(KIND.finditer(fresh))
    if len(kinds) < 2 or re.match(r"\s+(?:này(?!\w)|sửa\s+đổi|bổ\s+sung)", fresh[kinds[0].end():]):
        return False
    return bool(_DESC.search(fresh, kinds[0].end(), kinds[1].start()))


def _open(text: str) -> int:
    return text.count("(") - text.count(")")


def read(segment: str) -> list[Mention]:
    """One `Mention` per official number of `segment`, in order."""
    verbs = [m.end() for m in triggers(segment)]
    numbers = list(_ANY_NUMBER.finditer(segment))
    dated = [m.span() for pattern in (_DATED, _IF) for m in pattern.finditer(segment)]
    out: list[Mention] = []
    mode: str | None = None
    head: _Head | None = None
    kind, pending, excepted, plural, prev = None, "", False, False, 0
    inside = 0  # brackets open where the history began: it ends with them
    paper = verbs[0] if verbs and _PAPER.match(segment) and segment[:verbs[0]].endswith("lực") else 0
    for at, found in enumerate(numbers):
        number = "".join(found[0].split()).rstrip("-/")
        gap, prev = segment[prev:found.start()], found.end()
        cut = max((end - (found.start() - len(gap)) for end in verbs
                   if found.start() - len(gap) < end <= found.start()), default=0)
        fresh = gap[cut:]
        if cut:
            mode, pending = None, ""
        if kinds := list(KIND.finditer(gap)):
            kind = kinds[-1][0]
        here = _head(kind, number)
        after = segment[found.end():numbers[at + 1].start() if at + 1 < len(numbers) else len(segment)]
        history = _HISTORY.search(fresh)
        if history and _BY.search(fresh, history.end()):
            mode, pending = "history", pending + fresh[:history.start()]
            inside = _open(segment[:found.start() - len(fresh) + history.start()])
        elif _AGENT.search(fresh):
            mode = "agent"
        elif reference := _REF.search(fresh):
            mode, pending = "ref", pending + fresh[:reference.start()]
        elif mode == "history":
            own = _HISTORY.search(after)  # "… và Luật Y số 3 đã được sửa đổi": Y is one more subject
            own = own and not re.match(r"\s*(?:,|và\b)", after)
            closed = inside and _open(segment[:found.start()]) < inside
            if closed or own or not _JOINED.search(fresh) or not (head is None or _can_amend(head, here)):
                mode = None
        elif mode in ("agent", "ref") and not (re.search(r"\bvà\b", fresh) and _JOINED.search(fresh)):
            mode = None
        if mode in (None, "desc"):
            member = bool(_JOINED.search(fresh)) and head is not None and here.level <= head.level
            if head is None:
                mode = "desc" if _title_of_unnamed(fresh) else mode
            elif (mode == "desc" and plural and _JOINED.search(fresh)) or (
                    (mode == "desc" or _DESC.search(fresh)) and not member):
                plural = plural or bool(re.search(rf"\bcác\s+(?:{_KIND})", fresh))
                mode = "desc"
            else:
                mode = None
        role = mode or "target"
        if mode is None:
            next_verb = next((end for end in verbs if end > found.end()), len(segment))
            later = at + 1 < len(numbers)
            if any(a <= found.start() < b for a, b in dated):
                role = "date"
            elif found.start() < paper or _PHRASE.search(fresh):
                role = "ref"
            elif excepted or (EXCEPT.search(fresh) and any(m.role == "target" for m in out)):
                role, excepted = "except", True
            elif KEPT.search(segment[found.end():min(next_verb, numbers[at + 1].start() if later else next_verb)]):
                role = "kept"
            elif (later and not any(end <= found.start() for end in verbs) and not _ENDED.search(segment, found.end())
                    and _ACTS.match(segment[found.end():numbers[at + 1].start()])):
                role = "agent"  # "A … thay thế B": A does it
        mention = Mention(number, role)
        if role == "target":
            mention.parts = parts_of(pending + _zone(fresh, at == 0))
            pending, plural = "", False
        if role in ("target", "kept"):
            head = here
        out.append(mention)
    return out


def names_without_number(segment: str) -> list[str]:
    """Documents `segment` acts on by name only (FR-016: a warning)."""
    out = []
    pieces = [0, *(m.end() for m in _ANY_NUMBER.finditer(segment))]
    ends = [*(m.start() for m in _ANY_NUMBER.finditer(segment)), len(segment)]
    for start, end in zip(pieces, ends):
        gap = segment[start:end]
        kinds = list(KIND.finditer(gap))
        for at, kind in enumerate(kinds):
            before = gap[:kind.start()]
            if _NOT_NAME.match(gap, kind.end()) or not _NAME_PLACE.search(before.rstrip()):
                continue
            if any(p.search(before) for p in (_REF, _AGENT, _HISTORY, _DESC, _DATED)):
                continue
            # Before a number, the last name is the name of that number; so is the name of an amending text.
            if end < len(segment) and (at == len(kinds) - 1
                                       or re.match(r"\s+(?:sửa\s+đổi|bổ\s+sung)", gap[kind.end():])):
                continue
            stop = re.compile(r"[,;:]").search(gap, kind.end())
            out.append(" ".join(gap[kind.start():stop.start() if stop else len(gap)].split())[:80])
    return out
