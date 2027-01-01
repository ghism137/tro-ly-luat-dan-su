"""What the subject of an expiry verb is: the text itself, one of its parts, or something else (FR-016 ý 12)."""

from __future__ import annotations

import re
from collections.abc import Collection

from intake.b4_expiry_dates import numbered_own
from intake.b4_repeal_text import _PAPER, KIND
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
# "… đến hết ngày X": the verbs by which a text, or a part of it, says until when it lasts. Every reading of such a
# sentence takes them from here (`intake.b4_expiry`).
_HOW = r"(?:(?<!\w)(?:chỉ|còn|vẫn|sẽ|cũng|được|tiếp\s+tục|thí\s+điểm)\s+)*"  # before the verb
_LENGTH = (r"(?:\s+(?:trong\s+)?(?:vòng\s+|(?:thời\s+hạn|thời\s+gian)\s+(?:là\s+)?)?\d+(?:\s*\([^)]*\))?"
           r"\s+(?:năm|tháng|ngày)(?:\s*,)?)?")  # "05 năm, kể từ ngày …"
_APPLY = _HOW + r"(?:áp\s+dụng|thực\s+hiện)(?:\s+thí\s+điểm)?(?!\w)"
UNTIL = (_HOW + r"có\s+hiệu\s+lực(?:\s+thi\s+hành)?" + _LENGTH + r"(?:\s+(?:(?:kể\s+)?từ|trong)[^,;.]*)?"
         r"(?:\s*,)?\s*(?:cho\s+)?đến(?:\s+hết|\s+trước)?\s+(?:ngày|khi)(?!\w)"
         r"|" + _APPLY + _LENGTH + r"(?:\s*,?\s+(?:(?:bắt\s+đầu\s+)?(?:kể\s+)?từ|trong)\s[^;.]*?)?"
         r"(?:\s*,)?\s*(?:cho\s+)?đến\s+hết\s+ngày(?!\w)")
ENDED = re.compile(r"hết\s+hiệu\s+lực|" + UNTIL, re.I)  # every verb by which a text says it ends
_APPLIED = re.compile(_APPLY, re.I)
_GOES_ON = re.compile(r"(?:,|(?<!\w)(?:và|nhưng|rồi|thì|sau\s+đó|đồng\s+thời))\s*$")
_YEAR = re.compile(r"\d{4}\s*$")  # "… đến ngày 01/3/2100 hết hiệu lực"; after a number it dates that other text
# A part after ";" that opens with the verb: its subject is that of the sentence.
_NO_SUBJECT = re.compile(r"\s*(?:(?:và|nhưng|sau\s+đó|đồng\s+thời)\s+)?(?:(?:sẽ|cũng|chỉ)\s+)?"
                         rf"(?:hết\s+hiệu\s+lực|{UNTIL})", re.I)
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
            if _APPLIED.match(verb) and (_regulated(between)
                                         or _MADE_UNDER.search(clause) and not _PROVISIONS.match(clause)):
                return None
            return "part"
    if _REFERS.search(prefix) and not _WHOLE_BEFORE.search(prefix):
        return None
    between = _ADVERBS.sub("", before[end:])
    said = _PREDICATE.search(between)
    if _APPLIED.match(verb) and _regulated(between):
        return None
    if not said and not _PAPER.search(between):
        return "whole"
    if not between.strip():
        return "whole"
    goes_on = _GOES_ON.search(between) or (_YEAR.search(between) and not _ANY_NUMBER.search(between))
    if goes_on and not _NEW_SUBJECT.search(between[said.start() if said else 0:]):
        return "whole"
    return None
