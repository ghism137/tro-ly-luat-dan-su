"""B4: `checklist` for a sentence with the signs of an end of validity that no entry of the report and no record
answers (spec 002 FR-016 ý 12, data-model §4).

    unread_sentences(text, nodes=()) -> [(locator, sentence, the sentence with the line that leads it)]
    unread_items(text, nodes, meta, items, relations, own) -> the entries of the queue

A plain scan, apart from the reading of subjects (`b4_expiry_subject`): it only asks whether the words of an end,
a day and a place are there. It never blocks.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Iterator, Mapping

from intake.b4_expiry_examples import one_sentence_ranges
from intake.b4_items import WARN, item
from intake.b4_repeal import mask
from intake.b4_sentences import flat, introduces, place, sentences, words
from intake.evidence import contains_quote, normalize

PREFIX = "expiry_unread|"

_VERB = re.compile(r"(?<!\w)(?:hết|chấm\s+dứt|không\s+còn)\s+hiệu\s+lực(?!\w)"
                   r"|(?<!\w)(?:hiệu\s+lực|áp\s+dụng|thực\s+hiện|có\s+giá\s+trị)(?!\w).*?"
                   r"(?<!\w)đến\s+(?:(?:hết|trước)\s+)?(?:ngày|tháng|năm)(?!\w)", re.I)
# A day, a month or a year written in figures.
_DATE = re.compile(r"(?<!\w)(?:ngày|tháng)\s+\d|(?<!\w)năm\s+\d{4}(?!\d)|\d{1,2}\s*[/-]\s*\d{1,2}\s*[/-]\s*\d{4}",
                   re.I)
_PLACE = re.compile(r"(?<!\w)này(?!\w)|(?<!\w)(?:điều|khoản)\s+(?:số\s+)?(?:\d|đó|trên|sau(?!\w)|còn\s+lại)"
                    r"|(?<!\w)(?:các|những)\s+(?:điều|khoản)(?!\w)(?!\s+(?:kiện|khoản))", re.I)
# A quote shorter than the sentence stands for it only when it says something of an end.
_OF_AN_END = re.compile(r"hiệu\s+lực|bãi\s+bỏ|thay\s+thế|(?<!\w)(?:đến|trừ|giá\s+trị)(?!\w)", re.I)
_CUT = re.compile(r"“([^“”]{100,})…”")  # an entry that shows only the start of a long sentence
_NOT_OF_A_SENTENCE = ("agent_value", "structure_error")  # their words do not answer what the sentence says


def _signs(*lines: str) -> bool:
    """`lines`: those that lead a sentence, then the sentence. The words of an end stand whole in one of them, so that
    "thực hiện như sau:" and a "đến ngày …" below it are not one; the day and the place may come from any."""
    joined = " ".join(lines)
    return bool(any(map(_VERB.search, lines)) and _DATE.search(joined) and _PLACE.search(joined))


def unread_sentences(text: str, nodes: Iterable[dict] = ()) -> list[tuple[str, str, str]]:
    """`(locator, sentence, the sentence with the line that leads it)` of every sentence with the signs, outside
    quotes, footnote marks and examples. A line of a list is read with the lines that lead it."""
    nodes, masked = list(nodes), mask(text)
    plain = list(masked)
    for start, end in one_sentence_ranges(masked):
        plain[start:end] = ["\n" if char == "\n" else " " for char in plain[start:end]]
    plain = "".join(plain)
    out = []
    for above, span in sentences(masked, nodes):
        own = normalize(flat(plain, span))
        leads = [lead for lead in above if introduces(flat(masked, lead))]
        said = [normalize(flat(plain, lead)) for lead in leads]
        # A lead with the signs is reported itself; its lines then count only for what they say themselves.
        if own and (_signs(own) or _signs(*said, own) and not any(map(_signs, said))):
            out.append((place(span[0], nodes), words(text, [span]), words(text, [*leads, span])))
    return out


def _evidence(value: object) -> Iterator[str]:
    """Every quote a record holds."""
    if isinstance(value, Mapping):
        if isinstance(value.get("evidence"), str):
            yield value["evidence"]
        value = list(value.values())
    if isinstance(value, (list, tuple)):
        for child in value:
            yield from _evidence(child)


def _answered(sentence: str, entries: list[str], quotes: list[str]) -> bool:
    """An entry shows the sentence, or a record quotes it: all of it, more, or the part that says of the end."""
    part = sentence.rstrip(" .;:,")
    return any(contains_quote(shown, part) or any(contains_quote(part, cut) for cut in _CUT.findall(shown))
               for shown in entries) \
        or any(contains_quote(q, part) or _OF_AN_END.search(q) and contains_quote(part, q) for q in quotes)


def unread_items(text: str, nodes: Iterable[dict], meta: Mapping, items: Iterable[Mapping],
                 relations: Iterable[Mapping], own: Collection[str]) -> list[dict]:
    """One `checklist` entry for each position with unanswered sentences. `items`: the other entries of the report;
    `relations`: those of this work item and the approved ones; `own`: the text under review."""
    items = [entry for entry in items if entry["code"] not in _NOT_OF_A_SENTENCE]
    entries = [entry["detail"] for entry in items]
    held = [r for r in relations if {str(r.get(end)).partition("__pl")[0]
                                     for end in ("source_doc_id", "target_doc_id")} & set(own)]
    records = [held, (meta.get("provenance") or {}).get("valid_to"), meta.get("effective_exceptions"),
               meta.get("expiry_exceptions")]
    quotes = [*_evidence(records), *(entry["evidence"] for entry in items if entry.get("evidence"))]
    found: dict[str, list[str]] = {}
    for loc, sentence, led in unread_sentences(text, nodes):
        if not _answered(sentence, entries, quotes):
            found.setdefault(loc, []).append(led)
    out = []
    for loc, shown in found.items():
        listed = " | ".join(f"“{sentence}”" for sentence in dict.fromkeys(shown))
        out.append(item(
            "checklist", PREFIX + loc, f"Câu có dấu hiệu hết hiệu lực mà chưa có mục hay quan hệ nào ứng với nó (vị "
            f"trí {loc}): {listed}. Nếu câu làm văn bản này, một phần của nó hay văn bản khác hết hiệu lực thì ghi "
            "ngày vào bản ghi hoặc thêm quan hệ; không thì accept hoặc drop", severity=WARN, kind="document"))
    return out
