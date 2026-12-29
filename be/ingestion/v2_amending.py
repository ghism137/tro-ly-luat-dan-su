"""Clauses that only change other laws, all of them gone (spec 002 FR-037, research R12).

    amending_clauses(meta, nodes, text, known, relations) -> [Finding]   one per clause that changes another text
    outcomes(entries)                                     -> (expired, unresolved) lines of the IngestReport

A unit is a Khoản, or a Điều without Khoản. It gets a last day only when its words, quotations left out, are nothing
but amending sentences, approved relations from this text at this unit reach every document it names, and every
document they act on has an approved `repeals`/`replaces` of the whole text. In any doubt no day is given: ending a
text that is in force is worse than keeping one that is spent. Catalog and meta `status` are never read.

A unit that does nothing but end whole texts (the effect clause of a law) changes no law and is left alone.
Sentences and the numbers in them are read by `intake.b4_repeal` and `intake.b4_repeal_text`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, timedelta

from intake.b4_repeal import mask, paragraphs, sentence_spans
from intake.b4_repeal_text import DATED, EXCEPT, HISTORY, KIND, read
from intake.evidence import _ANY_NUMBER
from intake.ids import doc_id_from_number
from intake.locators import contains

from .v2_positions import Positions
from .v2_validity import CHANGES, Entry, target_of

_ENDING = ("repeals", "replaces")

_VERB = r"(?:sửa\s+đổi|bổ\s+sung|thay\s+thế|thay|bãi\s+bỏ|bỏ)"
_UNITS = r"(?:điểm|khoản|điều(?!\s+(?:kiện|lệ|động|chỉnh))|chương|tiểu\s+mục|mục|phụ\s+lục|mẫu|đoạn|tiết|tên)\b"
# "Sửa đổi, bổ sung Điều 5 …": the verb opens the sentence and takes a unit, words or a document.
_IMPERATIVE = re.compile(
    rf"(?i:(?:đồng\s+thời\s+)?{_VERB}(?:(?:\s*,\s*(?:và\s+)?|\s+và\s+){_VERB})*)\s*"
    r"(?i:(?:toàn\s+bộ\s+)?(?:một\s+số\s+)?(?:các\s+)?(?:một\s+phần\s+)?)"
    rf"(?:(?i:{_UNITS}|(?:cụm\s+từ|từ\s+ngữ)\b|từ\s*§|(?:quy\s+định|nội\s+dung)\s+(?:tại|sau|về)\b|như\s+sau\b"
    rf"|vào\s+(?:(?:sau|trước|cuối)\s+)?{_UNITS})|{KIND.pattern}|$)")
_NUMBERED = r"(?:điểm\s+[a-zđ]\b|(?:khoản|điều|chương|mục|phụ\s+lục|mẫu)(?:\s+số)?\s+(?:\d+[a-zđ]?|(?-i:[IVXL]+))\b)"
# "Khoản 3 Điều 5 được sửa đổi …"
_PASSIVE = re.compile(
    rf"(?:(?i:các)\s+)?(?:(?i:{_NUMBERED}|(?:cụm\s+từ|từ)\s*§|tên\s+(?:điều|chương|mục|khoản)\b"
    rf"|một\s+số\s+(?:điều|khoản)\b|đoạn\b)|(?:{KIND.pattern})[^;]*?\bsố\b)"
    rf"[^;]*?(?<!đã )\b(?i:được\s+{_VERB})\b")
# A line of a list that takes its verb from the line above: places, then whose they are.
_ITEM = re.compile(
    rf"(?i:(?:các\s+)?)(?:(?i:{_NUMBERED})(?:(?:\s*,\s*|\s+và\s+|\s+)(?i:{_NUMBERED}))*"
    rf"(?:\s+(?:(?:của|tại)\s+)?(?:{KIND.pattern}).*|\s+(?:của|tại)\s+.*)?[\s§]*$"
    rf"|(?:{KIND.pattern})[^;]*?\bsố\s+\d)")
# Words of a rule of its own. Read after dates and the titles of documents are taken out.
_OTHER = re.compile(
    r"(?i)\b(?:phải|không\s+được|được(?!\s+(?:sửa|bổ|thay|bãi|bỏ))|có\s+(?:quyền|trách\s+nhiệm|nghĩa\s+vụ|thể)"
    r"|chịu\s+trách\s+nhiệm|hướng\s+dẫn|quy\s+định\s+chi\s+tiết|tổ\s+chức\s+thực\s+hiện|thực\s+hiện\s+theo"
    r"|(?:có|hết)\s+hiệu\s+lực|hiệu\s+lực\s+thi\s+hành|tiếp\s+tục|áp\s+dụng|trường\s+hợp|chuyển\s+tiếp|nếu|khi"
    r"|đồng\s+thời(?!\s+(?:sửa|bổ|thay|bãi|bỏ))|giao\s+(?:Chính\s+phủ|Bộ))\b")
_DATE = re.compile(rf"(?:\b[Kk]ể\s+)?(?:{DATED.pattern})(?:\s+thi\s+hành)?")
# "… số 5 của Chính phủ quy định …": the title of the document, up to where the sentence goes on.
_TITLE = re.compile(
    rf"({_ANY_NUMBER.pattern})(?:\s+ngày[^,;:]*?)??(?:\s+của\s+(?:Chính\s+phủ|Quốc\s+hội|Thủ\s+tướng\s+Chính\s+phủ"
    r"|Bộ\s+trưởng[^,;:]*?|Ủy\s+ban[^;:]*?))?\s+(?:quy\s+định|hướng\s+dẫn|về)\b.*?"
    r"(?=\bnhư\s+sau\b|\b(?:được|bị)\s+(?:sửa|bổ|thay|bãi|bỏ)|\bphải\b|\bđồng\s+thời\b"
    r"|\bcó\s+(?:trách\s+nhiệm|quyền|nghĩa\s+vụ|thể|hiệu\s+lực)|\bkhông\s+được\b|\bhết\s+hiệu\s+lực\b"
    r"|\btiếp\s+tục\b|\btrừ\b|\btrường\s+hợp\b|\bnếu\b"
    r"|\b(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)\s+(?:một\s+số\s+)?(?:các\s+)?(?:điểm|khoản|điều)\b|[;:]|$)")

# Content that opens with no quotation mark, and a change of this very text: neither is "only changes other laws".
_OWN_CONTENT = re.compile(rf":[\s§”\"“.]*[^\s§”\"“.:]|(?:{KIND.pattern})\s+này(?!\w)")

_NOT_A_NAME = re.compile(r"\s+(?:này|đó|trên|sau|nêu|dưới|khác|liên\s+quan|có\s+liên\s+quan)(?!\w)|\s*[:,;.§]|\s*$")
_NAMED_IN_PASSING = re.compile(  # before a name: a reference, or a title that says what a text details
    r"(?:\btheo|\bcăn\s+cứ)(?:\s+(?:quy\s+định\s+)?(?:tại|của))?(?:\s+các)?\s*$"
    r"|(?:hướng\s+dẫn|quy\s+định\s+chi\s+tiết|biện\s+pháp\s+thi\s+hành)(?:[^,;:]*?(?:thi\s+hành|của))?\s*$")
_NUMBERED_NAME = re.compile(rf"((?:{KIND.pattern})[^,;:.§]*?)\s+số\s+\d")


@dataclass
class Finding:
    locator: str
    reason: str | None  # why no day is given; `None` when `last_day` is
    last_day: str | None = None  # last day on which one of the documents changed is in force
    targets: list[str] = field(default_factory=list)
    relation_ids: list[str] = field(default_factory=list)  # that link the unit to the targets and that end them


@dataclass
class _Words:
    """What some sentences say."""
    amends: bool = False  # at least one amending sentence
    other: bool = False  # and at least one that is something else
    bare: bool = False  # the first amending sentence names no document: it acts on the one named above
    numbers: dict = field(default_factory=dict)  # official number -> True when it is what a verb acts on
    names: list = field(default_factory=list)  # documents named with no number
    named: set = field(default_factory=set)  # names that a number follows somewhere


def _judge(segment: str) -> str:
    """"act", an "item" of a list, "empty" or "other"."""
    text = _TITLE.sub(r"\1", _DATE.sub("", segment)).strip()
    if not text.strip(" .,:;§”“\"()"):
        return "empty"
    if _OTHER.search(text) or EXCEPT.search(text) or _OWN_CONTENT.search(text):
        return "other"
    if _IMPERATIVE.match(text) or _PASSIVE.match(text):
        return "act"
    return "item" if _ITEM.match(text) else "other"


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


def _words(masked: str, lines: list, led: bool = False) -> _Words:
    """Read paragraphs of `masked`; `led`: the line above them amends, so a list under it needs no verb."""
    out = _Words()
    for first, last in lines:
        for start, end in sentence_spans(masked, first, last):
            for segment in masked[start:end].replace("\n", " ").split(";"):
                said, mentions, names = _judge(segment), read(segment), _unnumbered(_DATE.sub("", segment))
                if said == "act" or (said == "item" and led):
                    if not out.amends:
                        out.bare = not names and all(mention.role != "target" for mention in mentions)
                    out.amends = led = True
                elif said != "empty":
                    out.other, led = True, False
                for mention in mentions:
                    if mention.role not in ("history", "date"):
                        out.numbers[mention.number] = out.numbers.get(mention.number) or mention.role == "target"
                out.names += names
                out.named |= {" ".join(m[1].split()) for m in _NUMBERED_NAME.finditer(segment)}
    return out


def _units(masked: str, nodes: list[dict]):
    """(node, its paragraphs, words of the article above it) of every Khoản, and of every Điều without one."""
    for article in (node for node in nodes if node["level"] == "dieu"):
        clauses = [kid for kid in article.get("children") or [] if kid["level"] == "khoan"]
        if not clauses:
            lines = paragraphs(masked, article["char_start"], article["char_end"])
            yield article, lines[1:] or lines, _words(masked, lines[:1])  # the title is no content, but it names
            continue
        lines = paragraphs(masked, article["char_start"], clauses[0]["char_start"])
        above, body = _words(masked, lines), _words(masked, lines[1:] or lines)
        above.amends, above.other = body.amends, body.other
        for clause in clauses:
            yield clause, paragraphs(masked, clause["char_start"], clause["char_end"]), above


def _inside(unit: str, position: str | None) -> bool:
    try:
        return bool(position) and contains(unit, position)
    except ValueError:  # a position that cannot be read links nothing
        return False


def _home(doc_id: str, known: dict[str, dict]) -> str:
    """The original a consolidated text or a separately filed appendix stands for."""
    doc_id = doc_id.partition("__pl")[0]
    meta = known.get(doc_id)
    return meta["consolidates"] if meta and meta["is_consolidated"] and meta.get("consolidates") else doc_id


def _whole_end(relation: dict) -> bool:
    return relation["type"] in _ENDING and target_of(relation)[1] is None and not relation.get("partial")


def _doc_of(number: str, listed: dict[str, str]) -> str:
    try:
        doc_id = doc_id_from_number(number)
    except ValueError:
        return number  # matches no relation: the unit stays unresolved
    return listed.get(doc_id, doc_id)


def _listed(known: dict[str, dict]) -> dict[str, str]:
    """doc_id as built from the number -> `doc_id` of the manifest."""
    out = {}
    for doc_id, meta in known.items():
        try:
            out[doc_id_from_number(meta["official_number"])] = doc_id
        except ValueError:
            continue
    return out


def amending_clauses(meta: dict, nodes: list[dict], text: str, known: dict[str, dict],
                     relations: list[dict]) -> list[Finding]:
    """The units of the document `meta` that change another document, each with its last day or why it has none."""
    source = meta.get("consolidates") if meta["is_consolidated"] else meta["doc_id"]
    own = _home(meta["doc_id"], known)
    from_here = [r for r in relations if r["type"] in CHANGES and r["source_doc_id"] == source]
    ends: dict[str, list[tuple[str, str]]] = {}  # document -> (effective_from, relation_id) of what ends it whole
    for relation in relations:
        target = _home(target_of(relation)[0], known)
        if _whole_end(relation) and _home(relation["source_doc_id"], known) != target:
            ends.setdefault(target, []).append((relation["effective_from"], relation["relation_id"]))
    listed, masked, out = _listed(known), mask(text), []
    for node, lines, above in _units(masked, nodes):
        links = [r for r in from_here if _inside(node["locator"], r.get("source_locator"))]
        said = _words(masked, lines, led=above.amends and not above.other)
        numbers, names, named = set(said.numbers), list(said.names), set(said.named)
        if said.bare or (not any(said.numbers.values()) and not names):  # it acts on what the article above names
            numbers |= set(above.numbers)
            names, named = [*names, *above.names], named | above.named
        names = list(dict.fromkeys(n for n in names if not any(n == x or n.startswith(x + " ") for x in named)))
        changed = {_doc_of(number, listed): number for number in numbers}
        changed = {doc: number for doc, number in changed.items() if _home(doc, known) != own}
        # With no relation, a number that is only referred to does not make the unit one that changes a law.
        acted = {number for number, is_target in {**above.numbers, **said.numbers}.items() if is_target}
        if not links and not (said.amends and (names or acted & set(changed.values()))):
            continue
        targets = sorted({_home(target_of(r)[0], known) for r in links})
        missing = sorted(number for doc, number in changed.items() if _home(doc, known) not in targets)
        if links and all(map(_whole_end, links)) and not missing and not names:
            continue
        out.append(_conclude(node["locator"], said, links, targets, missing, names, own, ends))
    return out


def _conclude(locator: str, said: _Words, links: list[dict], targets: list[str], missing: list[str],
              names: list[str], own: str, ends: dict) -> Finding:
    alive = [t for t in targets if t not in ends]
    reason = (
        "Khoản còn nội dung khác ngoài câu sửa đổi, bổ sung, thay thế, bãi bỏ" if said.other or not said.amends else
        "chưa có quan hệ đã duyệt nối Khoản với văn bản bị sửa" if not links else
        "chưa có quan hệ đã duyệt nối tới văn bản nêu trong Khoản: " + ", ".join(missing) if missing else
        "có văn bản được nêu tên không kèm số hiệu, không đối chiếu được: " + "; ".join(names) if names else
        "Khoản có quan hệ tới chính văn bản này" if own in targets else
        "chưa biết văn bản bị sửa đã hết hiệu lực toàn bộ: " + ", ".join(alive) if alive else None)
    if reason:
        return Finding(locator, reason)
    firsts = [min(ends[t]) for t in targets]  # a document ends at the first thing that ends it whole
    day = date.fromisoformat(max(day for day, _ in firsts)) - timedelta(days=1)
    ids = sorted({r["relation_id"] for r in links} | {relation_id for _, relation_id in firsts})
    return Finding(locator, None, day.isoformat(), targets, ids)


def outcomes(entries: list[Entry]) -> tuple[list[dict], list[dict]]:
    """(`amending_clause_expired`, `amending_clause_unresolved`) once the chunks of `entries` carry their dates."""
    expired, unresolved = [], []
    for entry in sorted(entries, key=lambda e: e.meta["doc_id"]):
        places = Positions(entry.nodes)
        for found in entry.amending:
            line = {"doc_id": entry.meta["doc_id"], "locator": found.locator}
            units = places.named(found.locator)
            chunks = [c for c in entry.chunks
                      if any(c["char_start"] < u["char_end"] and c["char_end"] > u["char_start"] for u in units)]
            start = max((c["valid_from"] for c in chunks), default=None)
            if found.reason:
                unresolved.append({**line, "reason": found.reason})
            elif start and start > found.last_day:  # `v2_validity` left the dates alone
                unresolved.append({**line, "reason": f"Khoản có hiệu lực từ {start}, sau ngày cuối còn hiệu lực của "
                                                     f"văn bản bị sửa ({found.last_day})"})
            elif chunks:
                expired.append({**line, "valid_to": max(c["valid_to"] for c in chunks), "targets": found.targets,
                                "relation_ids": found.relation_ids})
    return expired, unresolved
