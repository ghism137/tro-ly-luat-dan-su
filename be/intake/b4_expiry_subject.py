"""What the subject of an expiry verb is: the text itself, one of its parts, or something else (FR-016 ý 12)."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterator

from intake.b4_expiry_dates import numbered_own
from intake.b4_repeal_text import _PAPER, KIND
from intake.cross_refs_text import ATOM_RE, Atom, read_chain
from intake.evidence import _ANY_NUMBER

_UNIT = r"(?i:điểm|khoản|điều|chương|mục|phụ\s+lục|mẫu)(?!\w)"
_DOCUMENT = re.compile(rf"{KIND.pattern}|(?<!\w)(?i:văn\s+bản)(?!\w)")
_A_PART = re.compile(rf"(?<!\w)(?:{_UNIT}\s+(?:số\s+)?(?:\d|[IVX]+(?!\w)|[a-zđ](?!\w)|này|đó|trên|sau)"
                     rf"|(?i:các|một\s+số)\s+{_UNIT}|(?i:quy\s+định)(?!\w))")
# The text itself as a subject.
_SELF = re.compile(rf"(?:{KIND.pattern}|(?<!\w)(?i:văn\s+bản))\s+này(?!\w)")
_NUMBERED = re.compile(rf"(?:{KIND.pattern})\s+(?:số\s+)?$")
_PART_BEFORE = re.compile(rf"(?<!\w){_UNIT}(?:\s*(?:(?:số\s+)?(?:\d+[a-zđ]?|[IVX]+|[a-zđ])(?!\w)|,|và(?!\w)|{_UNIT}))*"
                          r"\s*(?:(?:của|tại|trong|thuộc|(?:ban\s+hành\s+)?kèm\s+theo)\s+)?$")
_WHOLE_BEFORE = re.compile(r"(?:(?:^|,)\s*(?:(?i:toàn\s+bộ|các|những|mọi)\s+)*(?i:quy\s+định|nội\s+dung)"
                           r"(?:\s+(?i:nêu\s+)?(?i:tại|của|trong))?"
                           r"|(?<!\w)(?i:quy\s+chế|quy\s+định|quy\s+trình|danh\s+mục)"
                           r"\s+(?i:ban\s+hành\s+)?(?i:kèm\s+theo))"
                           r"\s*$")
# What stands before the name of a text that is only referred to.
_REFERS = re.compile(r"(?<!\w)(?i:theo|tại|của|với|về|thi\s+hành|hướng\s+dẫn|thực\s+hiện|kèm\s+theo|ban\s+hành"
                     r"|căn\s+cứ|ngày|khi|thời\s+điểm|nếu|hợp|trong|bởi|bằng)\s*$")
_ADVERBS = re.compile(r"(?:(?<!\w)(?:sẽ|cũng|đã|chỉ|còn|vẫn|tiếp\s+tục|đương\s+nhiên|mặc\s+nhiên|tự\s+động|tự"
                      r"|chính\s+thức|(?:được|bị)\s+(?:coi|xem)\s+là)\s*)+$")
# Between the text and "hết hiệu lực": another thing said about it, after which the verb may have another subject.
_PREDICATE = re.compile(r"có\s+hiệu\s+lực|(?<!\w)(?:được|bị|thay\s+thế|bãi\s+bỏ)(?!\w)"
                        # "Nghị định này quy định trường hợp quyết định xử phạt hết hiệu lực"
                        r"|^\s*(?:quy\s+định|hướng\s+dẫn)\s+(?:về\s+)?(?:(?:các|những)\s+)?"
                        r"(?:trường\s+hợp|thời\s+điểm|điều\s+kiện|việc)(?!\w)")
# "Nghị định này quy định mức hỗ trợ được áp dụng đến …": what is applied is the thing it regulates. Not when the
# text goes on about itself ("…, và được áp dụng …") or says it regulates in detail.
_REGULATED = re.compile(r"^\s*(?:quy\s+định|hướng\s+dẫn)\s+(?!chi\s+tiết(?!\w))(?:về\s+)?\w")
# "… đến hết ngày X", "… đến hết năm N": the verbs by which a text, or a part of it, says until when it lasts. Every
# reading of such a sentence takes them from here (`intake.b4_expiry`).
_HOW = r"(?:(?<!\w)(?:chỉ|còn|vẫn|sẽ|cũng|được|tiếp\s+tục|thí\s+điểm)\s+)*"  # before the verb
_LENGTH = (r"(?:\s+(?:trong\s+)?(?:vòng\s+|(?:thời\s+hạn|thời\s+gian)\s+(?:là\s+)?)?\d+(?:\s*\([^)]*\))?"
           r"\s+(?:năm|tháng|ngày)(?:\s*,)?)?")  # "05 năm, kể từ ngày …"
_APPLY = _HOW + r"(?:áp\s+dụng|thực\s+hiện)(?:\s+thí\s+điểm)?(?!\w)"
_FROM = r"(?:\s*,?\s+(?:(?:bắt\s+đầu\s+)?(?:kể\s+)?từ|trong)\s[^;.]*?)?"  # "… từ ngày A", before "đến"
_TO_END = r"(?:\s*,)?\s*(?:cho\s+)?đến"
_YEAR_END = r"\s+hết\s+năm\s+\d{4}(?!\d)"
_LAST_DAY = rf"(?:\s+hết\s+ngày(?!\w)|{_YEAR_END})"
_HAS_VALUE = _HOW + r"có\s+giá\s+trị(?!\w)"
# "được áp dụng đến ngày X": only so, with "được"; without it the sentence needs "đến hết".
_IS_APPLIED = _HOW + r"(?<!\w)được\s+(?:(?:tiếp\s+tục|thí\s+điểm)\s+)?áp\s+dụng(?:\s+thí\s+điểm)?(?!\w)"
UNTIL = (_HOW + r"có\s+hiệu\s+lực(?:\s+thi\s+hành)?" + _LENGTH + r"(?:\s+(?:(?:kể\s+)?từ|trong)[^,;.]*)?"
         + _TO_END + rf"(?:(?:\s+hết|\s+trước)?\s+(?:ngày|khi)(?!\w)|{_YEAR_END})"
         r"|" + _APPLY + _LENGTH + _FROM + _TO_END + _LAST_DAY
         + r"|" + _IS_APPLIED + _LENGTH + _FROM + _TO_END + r"\s+ngày(?!\w)"
         r"|" + _HAS_VALUE + _LENGTH + _FROM + _TO_END + _LAST_DAY)
# "chấm dứt hiệu lực từ ngày X", "không còn hiệu lực từ ngày X". Only so: "… hiệu lực của Thông tư …" ends another
# text, and without the day the words say nothing of when.
_GONE = (r"(?:chấm\s+dứt|không\s+còn)\s+hiệu\s+lực(?:\s+thi\s+hành)?"
         r"(?=\s*,?\s*(?:kể\s+)?từ\s+ngày(?!\w))")
ENDED = re.compile(rf"hết\s+hiệu\s+lực|{_GONE}|{UNTIL}", re.I)  # every verb by which a text says it ends
BEYOND_HET = re.compile(rf"{_GONE}|{UNTIL}", re.I)  # those that `b4_repeal_text.triggers` does not know
# Verbs also said of a thing the text regulates: "… quy định mức hỗ trợ được áp dụng đến …".
_OF_THINGS = re.compile(rf"{_APPLY}|{_HAS_VALUE}|(?:chấm\s+dứt|không\s+còn)(?!\w)", re.I)
_GOES_ON = re.compile(r"(?:,|(?<!\w)(?:và|nhưng|rồi|thì|sau\s+đó|đồng\s+thời))\s*$")
_YEAR = re.compile(r"\d{4}\s*$")  # "… đến ngày 01/3/2100 hết hiệu lực"; after a number it dates that other text
# A part after ";" that opens with the verb: its subject is that of the sentence.
_NO_SUBJECT = re.compile(r"\s*(?:(?:và|nhưng|sau\s+đó|đồng\s+thời)\s+)?(?:(?:sẽ|cũng|chỉ)\s+)?"
                         rf"(?:hết\s+hiệu\s+lực|{_GONE}|{UNTIL})", re.I)
_NEW_SUBJECT = re.compile(r"(?:,|(?<!\w)và(?!\w))\s*(?:(?:các|những|mọi|toàn\s+bộ)\s+)?(?:(?i:quy\s+định|hợp\s+đồng"
                          rf"|giấy|chứng|thẻ|thỏa\s+ước|văn\s+bản)(?!\w)|{_UNIT}|{KIND.pattern})")

# An exception or a reference that opens a sentence: "Trừ Điều 1, …", "Sau thời hạn quy định tại Điều 1, …".
_LEAD_IN = re.compile(r"\s*(?i:ngoại\s+trừ|trừ|ngoài|sau|trước|theo|căn\s+cứ|khi|hết\s+thời\s+hạn)(?!\w)")
_THE_REST = re.compile(r"(?<!\w)(?i:quy\s+định|nội\s+dung|điều\s+khoản|điều)\s+(?i:còn\s+lại|khác)(?!\w)")
# "Hồ sơ theo Điều 1 …": another thing, made under that place. "Các quy định theo …" is the place itself.
_MADE_UNDER = re.compile(r"\w\s+(?<!kèm )(?i:theo)(?:\s+(?i:quy\s+định)(?:\s+(?i:tại|của))?)?\s*$")
_PROVISIONS = re.compile(r"\s*(?:(?i:riêng|toàn\s+bộ|các|những|mọi)\s+)*(?i:quy\s+định|nội\s+dung)(?!\w)")
# "Trong trường hợp đó, hợp đồng … hết hiệu lực": the clause before the subject.
_INTRODUCTORY = re.compile(r"\s*(?:trong|trừ|khi|nếu|đối\s+với|sau|trước|(?:kể\s+)?từ|trường\s+hợp|theo)(?!\w)", re.I)


def _paper_lapses(before: str) -> bool:
    """`before` the verb: its subject is a permit or a contract, at the start or after an introductory clause."""
    if _PAPER.match(before):
        return True
    first, *others = before.split(",")
    return bool(others and _INTRODUCTORY.match(first) and _PAPER.match(others[-1].lstrip())
                and not any(_DOCUMENT.match(clause.lstrip()) for clause in others))


def _mentions(before: str, own: Collection):
    """Spans of `before` that name this very text."""
    yield from (found.span() for found in _SELF.finditer(before))
    for number in _ANY_NUMBER.finditer(before):
        kind = _NUMBERED.search(before[:number.start()])
        if kind and numbered_own(number[0], own):
            yield kind.start(), number.end()


def _regulated(between: str) -> bool:
    """The verb is said of what the text, or the place, regulates, not of itself."""
    return bool(_REGULATED.match(between) and not _GOES_ON.search(between))


def _subject(before: str, start: int, end: int, verb: str = "") -> str | None:
    """What `before[start:end]` is to `verb`, which follows `before`: "whole", "part" of this text, or neither."""
    prefix = before[:start]
    if matched := _PART_BEFORE.search(prefix):
        head = prefix[:matched.start()]
        clause = head.rsplit(",", 1)[-1]
        lead_in = _LEAD_IN.match(clause)
        # "Trừ Điều 1, Nghị định này …": the places are only referred to, the text itself is the subject.
        if not (lead_in and matched[0].rstrip().endswith(",")):
            after = before[end:]
            if lead_in and "," in after:
                if _SELF.search(after):  # "Trừ Điều 1 Nghị định này, Nghị định này …"
                    return None
                if _THE_REST.search(after):  # "Trừ Điều 1 Nghị định này, các quy định còn lại …"
                    return "whole"
            if (_paper_lapses(head) or _PAPER.search(head)
                    or re.search(r"(?:(?:kể\s+)?từ\s+ngày|khi|thời\s+điểm|nếu|trường\s+hợp)\s*$", head, re.I)):
                return None
            between = _ADVERBS.sub("", after)
            if _PREDICATE.search(between) or _PAPER.search(between):
                return None
            if _OF_THINGS.match(verb) and (_regulated(between)
                                           or _MADE_UNDER.search(clause) and not _PROVISIONS.match(clause)):
                return None
            return "part"
    if _REFERS.search(prefix) and not _WHOLE_BEFORE.search(prefix):
        return None
    return "whole" if _said_of(before[end:], verb) else None


def _said_of(after: str, verb: str) -> bool:
    """`after`: what stands between the subject and `verb`. Is the verb still said of that subject?"""
    between = _ADVERBS.sub("", after)
    said = _PREDICATE.search(between)
    if _OF_THINGS.match(verb) and _regulated(between):
        return False
    if not said and not _PAPER.search(between):
        return True
    if not between.strip():
        return True
    goes_on = _GOES_ON.search(between) or (_YEAR.search(between) and not _ANY_NUMBER.search(between))
    return bool(goes_on and not _NEW_SUBJECT.search(between[said.start() if said else 0:]))


# "khoản 1 Điều này", "Khoản này", "Điều này" with no other text named: a place of this text (FR-016 ý 12).
_ELSEWHERE = re.compile(rf"\s*,?\s*(?:(?:của|tại|trong|thuộc)\s+)?(?:{KIND.pattern}|(?i:văn\s+bản))(?!\s+này(?!\w))")
# What may stand before such a place, in its clause, when it is the subject: the place itself or its provisions,
# not something made under it ("Hợp đồng quy định tại khoản này …").
_OPENS = re.compile(r"\s*(?:(?:\d+[a-zđ]?[.)]|[a-zđ]\)|[-+–•])\s*)?"
                    r"(?:(?:và|còn|riêng|nhưng|đồng\s+thời|sau\s+đó|thì)\s+)*"
                    r"(?:(?:kể\s+)?từ\s+ngày\s[^;]*?\d{4}\s+)?(?:(?:toàn\s+bộ|các|những|mọi)\s+)*"
                    r"(?:(?:(?:quy\s+định|nội\s+dung)\s+)*(?:(?:nêu\s+)?(?:tại|của|trong))?)?\s*", re.I)
# "…, riêng khoản 1 Điều này …", "…, trong đó khoản 1 Điều này …": the words set apart what comes right after.
_SET_APART = re.compile(r".*,\s*(?:riêng|trong\s+đó)(?!\w)\s*,?(?P<rest>[^,]*)", re.I | re.S)


def _opens(head: str) -> bool:
    if (apart := _SET_APART.fullmatch(head)) and _OPENS.fullmatch(apart["rest"]):
        return True
    *above, clause = head.split(",")
    return bool(_OPENS.fullmatch(clause)) and all(
        _OPENS.fullmatch(part) or _INTRODUCTORY.match(part) for part in above)


def _here_places(text: str) -> Iterator[tuple[int, int, list[Atom]]]:
    """`(start, end, atoms)` of each phrase of `text` that names a place as "Khoản này" or "Điều này"."""
    at = 0
    while found := ATOM_RE.search(text, at):
        chain = read_chain(text, found.start())
        if not chain:
            at = found.end()
            continue
        atoms, start, at = chain
        if any(atom.value is None and atom.level > 1 for atom in atoms) and not _ELSEWHERE.match(text, at):
            yield start, at, atoms


def _here_ends(sentence: str) -> Iterator[list[Atom]]:
    """The atoms of every "… này" place of `sentence` that an ending verb is said of."""
    opening: list[list[Atom]] = []
    for number, clause in enumerate(sentence.split(";")):
        if not number:
            opening = [atoms for start, _, atoms in _here_places(clause) if _opens(clause[:start])]
        elif _NO_SUBJECT.match(clause):  # "Khoản này có hiệu lực từ …; hết hiệu lực từ …"
            yield from opening
        for verb in ENDED.finditer(clause):
            before = clause[:verb.start()]
            yield from (atoms for start, end, atoms in _here_places(before)
                        if _opens(before[:start]) and _said_of(before[end:], verb[0]))
