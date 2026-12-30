"""What the sentences of a clause say: do they only change other documents, and which (spec 002 FR-037, research R12).

A sentence counts as an amendment and nothing else only when each of its words is known to belong to one. Any other
word may be a rule that is still in force, so the clause is then left for a person.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from intake.b4_repeal import sentence_spans
from intake.b4_repeal_text import DATED, EXCEPT, HISTORY, KIND, read
from intake.evidence import _ANY_NUMBER
from intake.structure.amending import quote_spans

_VERB = r"(?:sửa\s+đổi|bổ\s+sung|thay\s+thế|thay|bãi\s+bỏ|bỏ)"
_UNITS = r"(?:điểm|khoản|điều(?!\s+(?:kiện|lệ|động|chỉnh))|chương|tiểu\s+mục|mục|phụ\s+lục|mẫu|đoạn|tiết|tên)\b"
# "Sửa đổi, bổ sung Điều 5 …": the verb opens the sentence and takes a unit, words or a document.
_IMPERATIVE = re.compile(
    rf"(?i:(?:đồng\s+thời\s+)?{_VERB}(?:(?:\s*,\s*(?:và\s+)?|\s+và\s+){_VERB})*)\s*"
    r"(?i:(?:toàn\s+bộ\s+)?(?:một\s+số\s+)?(?:các\s+)?(?:một\s+phần\s+)?)"
    rf"(?:(?i:{_UNITS}|(?:cụm\s+từ|từ\s+ngữ)\b|từ\s*§|(?:quy\s+định|nội\s+dung)\s+(?:tại|sau|về|của)\b|như\s+sau\b"
    rf"|vào\s+(?:(?:sau|trước|cuối)\s+)?{_UNITS})|{KIND.pattern}|$)")
_NUMBERED = r"(?:điểm\s+[a-zđ]\b|(?:khoản|điều|chương|mục|phụ\s+lục|mẫu)(?:\s+số)?\s+(?:\d+[a-zđ]?|(?-i:[IVXL]+))\b)"
# "Khoản 3 Điều 5 được sửa đổi …"
_PASSIVE = re.compile(
    rf"(?:(?i:các)\s+)?(?:(?i:{_NUMBERED}|(?:cụm\s+từ|từ)\s*§|tên\s+(?:điều|chương|mục|khoản)\b"
    rf"|một\s+số\s+(?:điều|khoản)\b|đoạn\b)|(?:{KIND.pattern})[^;]*?\bsố\b)"
    rf"[^;]*?(?<!đã )\b(?i:được\s+{_VERB})\b")
# A line of a list that takes its verb from the line above opens with a place or a document.
_ITEM = re.compile(rf"(?i:(?:các\s+)?)(?:(?i:{_NUMBERED})|(?:{KIND.pattern})[^;]*?\bsố\s+\d)")
# Words of a rule of its own. Read after dates and the titles of documents are taken out.
_OTHER = re.compile(
    r"(?i)\b(?:phải|không\s+được|được(?!\s+(?:sửa|bổ|thay|bãi|bỏ))|có\s+(?:quyền|trách\s+nhiệm|nghĩa\s+vụ|thể)"
    r"|chịu\s+trách\s+nhiệm|hướng\s+dẫn|quy\s+định\s+chi\s+tiết|tổ\s+chức\s+thực\s+hiện|thực\s+hiện\s+theo"
    r"|(?:có|hết)\s+hiệu\s+lực|hiệu\s+lực\s+thi\s+hành|tiếp\s+tục|áp\s+dụng|trường\s+hợp|chuyển\s+tiếp|nếu|khi"
    r"|đồng\s+thời(?!\s+(?:sửa|bổ|thay|bãi|bỏ))|giao\s+(?:Chính\s+phủ|Bộ))\b")
_DATE = re.compile(rf"(?:\b[Kk]ể\s+)?(?:{DATED.pattern})(?:\s+thi\s+hành)?")
# "… số 5 của Chính phủ quy định …": the title of the document, up to where the sentence goes on. A comma ends it:
# what follows may be a rule of its own.
_TITLE = re.compile(
    rf"({_ANY_NUMBER.pattern})(?:\s+ngày[^,;:]*?)??(?:\s+của\s+(?:Chính\s+phủ|Quốc\s+hội|Thủ\s+tướng\s+Chính\s+phủ"
    r"|Bộ\s+trưởng[^,;:]*?|Ủy\s+ban[^;:]*?))?\s+(?:quy\s+định|hướng\s+dẫn|về)\b.*?"
    r"(?=\bnhư\s+sau\b|\b(?:được|bị)\s+(?:sửa|bổ|thay|bãi|bỏ)|\bphải\b|\bđồng\s+thời\b"
    r"|\bcó\s+(?:trách\s+nhiệm|quyền|nghĩa\s+vụ|thể|hiệu\s+lực)|\bkhông\s+được\b|\bhết\s+hiệu\s+lực\b"
    r"|\btiếp\s+tục\b|\btrừ\b|\btrường\s+hợp\b|\bnếu\b"
    r"|\b(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)\s+(?:một\s+số\s+)?(?:các\s+)?(?:điểm|khoản|điều)\b"
    r"|\b(?:là|bằng|giữ)\b|[,;:]|$)")

# Content that opens with no quotation mark, and a change of this very text: neither is "only changes other laws".
_OWN_CONTENT = re.compile(rf":[\s§”\"“.]*[^\s§”\"“.:]|(?:{KIND.pattern})\s+này(?!\w)")

_NOT_A_NAME = re.compile(r"\s+(?:này|đó|trên|sau|nêu|dưới|khác|liên\s+quan|có\s+liên\s+quan)(?!\w)|\s*[:,;.§]|\s*$")
_NAMED_IN_PASSING = re.compile(  # before a name: a reference, or a title that says what a text details
    r"(?:\btheo|\bcăn\s+cứ)(?:\s+(?:quy\s+định\s+)?(?:tại|của))?(?:\s+các)?\s*$"
    r"|(?:hướng\s+dẫn|quy\s+định\s+chi\s+tiết|biện\s+pháp\s+thi\s+hành)(?:[^,;:]*?(?:thi\s+hành|của))?\s*$")
_NUMBERED_NAME = re.compile(rf"((?:{KIND.pattern})[^,;:.§]*?)\s+số\s+\d")

_STOP = r"(?!\b(?:là|bằng|giữ|phải)\b)"
# All an amending sentence is made of. A word outside this list may be a rule of its own (`only_changes`).
_GRAMMAR = re.compile(
    rf"[\s,.:;§”“\"()/-]+|(?:{KIND.pattern})(?:{_STOP}[^;:.§])*?\bsố\s+(?:{_ANY_NUMBER.pattern})"
    rf"|(?:{KIND.pattern})(?:{_STOP}(?!\bvà\b)[^,;:.§])*|(?:{_ANY_NUMBER.pattern})"
    rf"|(?i:{_VERB}|{_UNITS}|đồng\s+thời|như\s+sau|(?:sau|dưới)\s+đây|(?:có\s+)?liên\s+quan"
    r"|(?:ban\s+hành\s+)?kèm\s+theo"
    r"|quy\s+định|nội\s+dung|cụm\s+từ|từ\s+ngữ|một\s+số|một\s+phần|toàn\s+bộ|tiêu\s+đề|số\s+thứ\s+tự"
    r"|của\s+(?:Chính\s+phủ|Quốc\s+hội|Ủy\s+ban\s+Thường\s+vụ\s+Quốc\s+hội|Thủ\s+tướng\s+Chính\s+phủ"
    r"|Bộ\s+trưởng(?:(?!\bvà\s+(?-i:[a-zđăâêôơưáàéèíìóòúùý]))[^,;:.§])*)"
    r"|ngày\s+\d+\s+tháng\s+\d+\s+năm\s+\d+|đã|được|bị|và|hoặc|của|tại|vào|sau|trước|cuối|đầu|từ|đến|bằng|thành|theo"
    r"|trong|ở|các|những|số|\d+[a-zđ]?|[a-zđ]\d*|[IVXL]+)(?!\w)")


@dataclass
class Words:
    """What some sentences say."""
    amends: bool = False  # at least one amending sentence
    other: bool = False  # and at least one that is something else
    mixed: bool = False  # an amending sentence holds words that are no part of the amendment
    bare: bool = False  # the first amending sentence names no document: it acts on the one named above
    numbers: dict = field(default_factory=dict)  # official number -> True when it is what a verb acts on
    names: list = field(default_factory=list)  # documents named with no number
    named: set = field(default_factory=set)  # names that a number follows somewhere


def only_changes(text: str) -> bool:
    """Every word of `text` belongs to the grammar of an amending sentence."""
    at = 0
    while at < len(text):
        found = _GRAMMAR.match(text, at)
        if not found or not found[0]:
            return False
        at = found.end()
    return True


def _judge(segment: str) -> str:
    """"act", "mixed" (it amends and says more), an "item" of a list, "empty" or "other"."""
    text = _TITLE.sub(r"\1", _DATE.sub("", segment)).strip()
    if not text.strip(" .,:;§”“\"()"):
        return "empty"
    if _OTHER.search(text) or EXCEPT.search(text) or _OWN_CONTENT.search(text):
        return "other"
    if _IMPERATIVE.match(text) or _PASSIVE.match(text):
        return "act" if only_changes(text) else "mixed"
    return "item" if _ITEM.match(text) and only_changes(text) else "other"


def _unnumbered(segment: str) -> list[str]:
    """Documents `segment` names without a number."""
    out, kinds = [], list(KIND.finditer(segment))
    for at, kind in enumerate(kinds):
        before, after = segment[:kind.start()], segment[kind.end():]
        if _NOT_A_NAME.match(after) or re.match(r"\s+(?:sửa\s+đổi|bổ\s+sung)", after):
            continue  # "Luật này"; the title of an amending act, whose inner name is looked at
        if _ANY_NUMBER.search(segment, kind.start(), kinds[at + 1].start() if at + 1 < len(kinds) else len(segment)):
            continue
        history = HISTORY.search(before)
        if _NAMED_IN_PASSING.search(before) or (history and history[0].startswith("đã")
                                                and re.search(r"\b(?:theo|tại|bởi|bằng)\b", before[history.end():])):
            continue
        out.append(" ".join(re.split(r"[,;:.§]", segment[kind.start():])[0].split())[:80])
    return out


def words(masked: str, lines: list, led: bool = False) -> Words:
    """Read paragraphs of `masked`; `led`: the line above them amends, so a list under it needs no verb."""
    out = Words()
    for first, last in lines:
        for start, end in sentence_spans(masked, first, last):
            for segment in masked[start:end].replace("\n", " ").split(";"):
                said, mentions, names = _judge(segment), read(segment), _unnumbered(_DATE.sub("", segment))
                if said in ("act", "mixed") or (said == "item" and led):
                    if not out.amends:
                        out.bare = not names and all(mention.role != "target" for mention in mentions)
                    out.amends, led = True, said != "mixed"
                    out.mixed |= said == "mixed"
                elif said != "empty":
                    out.other, led = True, False
                for mention in mentions:
                    if mention.role not in ("history", "date"):
                        out.numbers[mention.number] = out.numbers.get(mention.number) or mention.role == "target"
                out.names += names
                out.named |= {" ".join(m[1].split()) for m in _NUMBERED_NAME.finditer(segment)}
    return out


def doubtful_quotes(text: str) -> list[int]:
    """Offsets where a quotation may hide words of the document itself, as a missing or stray mark makes it do:
    a quotation inside another ends a sentence, or a quoted line amends a numbered document."""
    out = []
    for start, end in quote_spans(text)[0]:
        inner = text[start + 1:end - 1]
        out += [start + 1 + m.start() for m in re.finditer(r"“[^“”]*[.;]”(?=\s+\S)", inner)]
        at = start + 1
        for line in inner.split("\n"):
            said = re.sub(r"^(?:\d+[a-zđ]?\.|[a-zđ]{1,2}\))\s*", "", line.strip())
            if at > start + 1 and _IMPERATIVE.match(said) and _ANY_NUMBER.search(said):
                out.append(at)
            at += len(line) + 1
    return out
