"""B4: `expiry_with_exception` and `own_expiry_missing` (spec 002 FR-016 ý 11, 12, data-model §4).

Sentences that end a text "trừ …" or state that the text itself ends while `valid_to` is empty block approval until
exceptions (`exceptions` on `repeals`/`replaces`, or `expiry_exceptions` on meta) or `valid_to` are recorded.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping

from intake.b4_expiry_dates import build_own_items, excepted_targets, numbered_own
from intake.b4_expiry_examples import example_ranges, in_example
from intake.b4_expiry_parts import colon_expiry_lead, own_part_locators
from intake.b4_items import item
from intake.b4_merge import walk
from intake.b4_repeal import mask, outline
from intake.b4_repeal_text import _PAPER, EXCEPT, KEPT, KIND, triggers
from intake.b4_values import _quoted_doc_ids
from intake.evidence import _ANY_NUMBER
from intake.locators import overlaps

EXCEPTION = "expiry_with_exception"
OWN = "own_expiry_missing"
_EXCEPT = re.compile(EXCEPT.pattern, re.I)  # "Trừ" also opens a sentence or a list
_ENDED = re.compile(
    r"hết\s+hiệu\s+lực"
    r"|có\s+hiệu\s+lực(?:\s+thi\s+hành)?(?:\s+(?:(?:kể\s+)?từ|trong)[^,;.]*)?"
    r"(?:\s*,)?\s*(?:cho\s+)?đến(?:\s+hết|\s+trước)?\s+(?:ngày|khi)(?!\w)"
    r"|(?:(?<!\w)được\s+)?(?:áp\s+dụng|thực\s+hiện)\s+đến\s+hết\s+ngày(?!\w)", re.I)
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
_ADVERBS = re.compile(r"(?:(?<!\w)(?:sẽ|cũng|đã|đương\s+nhiên|mặc\s+nhiên|tự\s+động|tự|chính\s+thức"
                      r"|(?:được|bị)\s+(?:coi|xem)\s+là)\s*)+$")
# Between the text and "hết hiệu lực": another thing said about it, after which the verb may have another subject.
_PREDICATE = re.compile(r"có\s+hiệu\s+lực|(?<!\w)(?:được|bị|thay\s+thế|bãi\s+bỏ)(?!\w)"
                        # "Nghị định này quy định trường hợp quyết định xử phạt hết hiệu lực"
                        r"|^\s*(?:quy\s+định|hướng\s+dẫn)\s+(?:về\s+)?(?:(?:các|những)\s+)?"
                        r"(?:trường\s+hợp|thời\s+điểm|điều\s+kiện|việc)(?!\w)")
_GOES_ON = re.compile(r"(?:,|(?<!\w)(?:và|nhưng|rồi|thì|sau\s+đó|đồng\s+thời))\s*$")
_YEAR = re.compile(r"\d{4}\s*$")  # "… đến ngày 01/3/2100 hết hiệu lực"; after a number it dates that other text
# A part after ";" that opens with the verb: its subject is that of the sentence.
_NO_SUBJECT = re.compile(r"\s*(?:(?:và|sau\s+đó|đồng\s+thời)\s+)?(?:(?:sẽ|cũng)\s+)?hết\s+hiệu\s+lực", re.I)
_NEW_SUBJECT = re.compile(r"(?:,|(?<!\w)và(?!\w))\s*(?:(?:các|những|mọi|toàn\s+bộ)\s+)?(?:(?i:quy\s+định|hợp\s+đồng"
                          rf"|giấy|chứng|thẻ|thỏa\s+ước|văn\s+bản)(?!\w)|{_UNIT}|{KIND.pattern})")

# "Trong trường hợp đó, hợp đồng … hết hiệu lực": the clause before the subject.
_INTRODUCTORY = re.compile(r"\s*(?:trong|trừ|khi|nếu|đối\s+với|sau|trước|(?:kể\s+)?từ|trường\s+hợp|theo)(?!\w)", re.I)


def _sentences(masked: str, nodes: list[dict]):
    """`(the leading sentences above, sentence)` of every sentence, inside the Điều and outside them, as spans."""
    edges, at = [], 0
    for node in sorted((n for n in nodes if n["level"] == "dieu"), key=lambda n: n["char_start"]):
        edges += [(at, node["char_start"]), (node["char_start"], node["char_end"])]
        at = max(at, node["char_end"])
    for start, end in [*edges, (at, len(masked))]:
        above: list[tuple[float, tuple[int, int]]] = []
        for level, spans, leads in outline(masked, start, end):
            above = [entry for entry in above if entry[0] < level]
            for span in spans:
                yield [lead for _, lead in above], span
            if leads:
                above.append((level, spans[-1]))


def _flat(masked: str, span: tuple[int, int]) -> str:
    return " ".join(masked[span[0]:span[1]].split())


def _words(text: str, spans) -> str:
    return " ".join(" ".join(text[a:b] for a, b in sorted(spans)).split())


def _place(at: int, nodes: list[dict]) -> str:
    inside = [n for n in walk(nodes) if n["char_start"] <= at < n["char_end"]]
    return min(inside, key=lambda n: n["char_end"] - n["char_start"])["locator"] if inside else "van-ban"


def _introduces(sentence: str) -> bool:
    return sentence.rstrip(" §”\"").endswith((":", "như sau."))


def _names(sentence: str) -> bool:
    return bool(_DOCUMENT.search(sentence) or _ANY_NUMBER.search(sentence) or _A_PART.search(sentence))


def _paper_lapses(before: str) -> bool:
    """`before` the verb: its subject is a permit or a contract, at the start or after an introductory clause."""
    if _PAPER.match(before):
        return True
    first, *others = before.split(",")
    return bool(others and _INTRODUCTORY.match(first) and _PAPER.match(others[-1].lstrip())
                and not any(_DOCUMENT.match(clause.lstrip()) for clause in others))


def _ends(sentence: str) -> bool:
    """One of the ";" parts ends a text or a part of one; a permit or a contract that lapses is neither."""
    named = bool(_DOCUMENT.search(sentence) or _ANY_NUMBER.search(sentence))
    for segment in sentence.split(";"):
        for verb in triggers(segment):
            word = verb[0].casefold()
            if word.startswith("hết"):
                if _names(sentence) and not _paper_lapses(segment[:verb.start()]):
                    return True
            elif word.startswith("bãi") or re.search(r"(?<!\w)(?:được|bị)\s+$", segment[:verb.start()]):
                if _names(sentence):
                    return True
            elif named:  # "thay thế" of a person or a device is not an end of a text
                return True
    return False


def _exception_spans(masked: str, nodes: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """`place -> [(raw_span_text, masked_span_text)]` grouped as `_exceptions` does."""
    found: dict[tuple[int, int], set] = {}
    for above, span in _sentences(masked, nodes):
        own = _flat(masked, span)
        leads = [sentence for lead in above if _ends(sentence := _flat(masked, lead))]
        if not (_ends(own) or any(map(_introduces, leads)) or (leads and _EXCEPT.search(own) and _names(own))):
            continue
        chain = [lead for lead in above if _ends(said := _flat(masked, lead)) or _introduces(said)
                 or _EXCEPT.search(said)] + [span]
        for anchor in chain:
            if _EXCEPT.search(_flat(masked, anchor)):
                found.setdefault(anchor, set()).update(chain)
    return found


def _exceptions(text: str, masked: str, nodes: list[dict]) -> list[dict]:
    found = _exception_spans(masked, nodes)
    places: dict[str, list[str]] = {}
    for anchor, spans in sorted(found.items()):
        places.setdefault(_place(anchor[0], nodes), []).append(_words(text, spans))
    out = []
    for place, sentences in places.items():
        listed = " | ".join(f"“{sentence}”" for sentence in dict.fromkeys(sentences))
        out.append(item(
            EXCEPTION, place, "Câu làm hết hiệu lực có phần ngoại lệ “trừ” (một quyết định cho mọi câu nêu ở "
            f"đây): {listed}. Ghi bằng override (expiry_exceptions hoặc exceptions trên quan hệ), thêm quan hệ "
            "có exceptions, hoặc drop kèm note khi câu không phải ngoại lệ",
            kind="document"))
    return out


def _mentions(before: str, own: Collection):
    """Spans of `before` that name this very text."""
    yield from (found.span() for found in _SELF.finditer(before))
    for number in _ANY_NUMBER.finditer(before):
        kind = _NUMBERED.search(before[:number.start()])
        if kind and numbered_own(number[0], own):
            yield kind.start(), number.end()


def _subject(before: str, start: int, end: int) -> str | None:
    """What `before[start:end]` is to the verb that follows `before`: "whole", "part" of this text, or neither."""
    prefix = before[:start]
    if matched := _PART_BEFORE.search(prefix):
        head = prefix[:matched.start()]
        if (_paper_lapses(head) or _PAPER.search(head)
                or re.search(r"(?:(?:kể\s+)?từ\s+ngày|khi|thời\s+điểm|nếu|trường\s+hợp)\s*$", head, re.I)):
            return None
        between = _ADVERBS.sub("", before[end:])
        if _PREDICATE.search(between) or _PAPER.search(between):
            return None
        return "part"
    if _REFERS.search(prefix) and not _WHOLE_BEFORE.search(prefix):
        return None
    between = _ADVERBS.sub("", before[end:])
    said = _PREDICATE.search(between)
    if not said and not _PAPER.search(between):
        return "whole"
    if not between.strip():
        return "whole"
    goes_on = _GOES_ON.search(between) or (_YEAR.search(between) and not _ANY_NUMBER.search(between))
    if goes_on and not _NEW_SUBJECT.search(between[said.start() if said else 0:]):
        return "whole"
    return None


def _said_of_self(sentence: str, leads: list[str], own: Collection) -> set:
    out = set()
    opens = any(start == 0 for start, _ in _mentions(sentence, own))
    for at, clause in enumerate(sentence.split(";")):
        if at and opens and _NO_SUBJECT.match(clause):
            out.add("whole")  # "Nghị định này có hiệu lực từ …; hết hiệu lực từ …"
        for verb in _ENDED.finditer(clause):
            before = clause[:verb.start()]
            out |= {_subject(before, start, end) for start, end in _mentions(before, own)}
    for lead in (lead for lead in leads if _introduces(lead)):
        named = [start for start, _ in _mentions(sentence, own)]
        if _ENDED.search(lead) and not _ENDED.search(sentence) and 0 in named:
            out.add("whole")  # "Các văn bản sau đây hết hiệu lực:" then "a) Nghị định này;"
        if any(start == 0 for start, _ in _mentions(lead, own)) and re.match(r"(?:sẽ\s+)?hết\s+hiệu\s+lực", sentence,
                                                                             re.I):
            out.add("whole")  # "Nghị định này:" then "a) Hết hiệu lực …"
        if colon_expiry_lead(lead, _ENDED, _EXCEPT, _paper_lapses) and not _ENDED.search(sentence):
            if not KEPT.search(sentence):
                for clause in sentence.split(";"):
                    if any(_subject(clause, s, e) == "part" for s, e in _mentions(clause, own)):
                        out.add("part")
                    elif (any(_mentions(lead, own)) and not _DOCUMENT.search(clause)
                          and not _ANY_NUMBER.search(clause) and not _PAPER.search(clause)):
                        out.add("part")
    return out - {None}


def _in_example(examples: list[tuple[int, int]], above: list, span: tuple[int, int]) -> bool:
    return any(in_example(examples, at[0]) for at in (span, *above))


def _own(text: str, masked: str, nodes: list[dict], meta: Mapping, source_url: str | None) -> list[dict]:
    own = {meta.get("doc_id"), meta.get("consolidates")} - {None}  # a consolidated text speaks as its original
    examples = example_ranges(masked)
    whole, by_loc, unplaced = {}, {}, {}
    for above, span in _sentences(masked, nodes):
        if _in_example(examples, above, span):
            continue
        leads, flat = [_flat(masked, lead) for lead in above], _flat(masked, span)
        if not (what := _said_of_self(flat, leads, own)):
            continue
        spans = [span] + (above[-1:] if not _ENDED.search(flat) or not list(_mentions(flat, own)) else [])
        raw, place = _words(text, spans), _place(span[0], nodes)
        if "whole" in what:
            whole.setdefault(place, []).append(raw)
        if "part" in what:
            locs = own_part_locators(flat, own, _ENDED, _mentions, _subject, leads=leads,
                                     except_re=_EXCEPT, paper_fn=_paper_lapses,
                                     has_doc_or_paper=lambda c: bool(_DOCUMENT.search(c) or _PAPER.search(c)))
            for loc in sorted(locs):
                by_loc.setdefault(loc, []).append(raw)
            if not locs:
                unplaced.setdefault(place, []).append(raw)
    return build_own_items(whole, by_loc, unplaced, meta, source_url)


def expiry_items(text: str, nodes: list[dict], meta: Mapping, source_url: str | None = None) -> list[dict]:
    """Queue entries of one document; `meta`: the merged values, with the `valid_to` that stands."""
    masked = mask(text)
    return [*_exceptions(text, masked, nodes), *_own(text, masked, nodes, meta, source_url)]


def has_self_expiry(text: str, nodes: list[dict], meta: Mapping) -> bool:
    """True when `text` has any sentence saying the document itself (or its original) expires."""
    own = {meta.get("doc_id"), meta.get("consolidates")} - {None}
    masked = mask(text)
    examples = example_ranges(masked)
    return any("whole" in _said_of_self(_flat(masked, span), [_flat(masked, l) for l in above], own)
               for above, span in _sentences(masked, nodes) if not _in_example(examples, above, span))


def settled_exception_keys(text: str, nodes: list[dict], meta: Mapping, relations: Iterable[Mapping],
                           *, doc_id: str, original: str | None = None) -> set[str]:
    """Keys (`place`) of `expiry_with_exception` already settled by `expiry_exceptions` or relation `exceptions`."""
    own = {doc_id, original} - {None}
    masked = mask(text)
    has_meta = bool(meta.get("expiry_exceptions"))
    by_place: dict[str, list[bool]] = {}
    for anchor, spans in sorted(_exception_spans(masked, nodes).items()):
        place = _place(anchor[0], nodes)
        sentence = _words(masked, spans)
        is_self = bool(_said_of_self(sentence, [], own) & {"whole"})
        other_num = any(not numbered_own(m[0], own) for m in _ANY_NUMBER.finditer(sentence))
        named = _quoted_doc_ids(sentence) - own
        rel_match = [r for r in relations if r.get("type") in ("repeals", "replaces")
                     and r.get("source_doc_id") in own
                     and (r.get("source_locator") is None or overlaps(r["source_locator"], place))
                     and (not named or r.get("target_doc_id") in named)]  # two sentences may share a place
        having = {r["target_doc_id"] for r in rel_match if r.get("exceptions")}
        needed = excepted_targets(sentence, {r["target_doc_id"] for r in rel_match}, _EXCEPT) if named else set()
        has_rel = bool(having) and needed <= having
        if is_self and not (other_num or rel_match):
            ok = has_meta
        elif is_self and (other_num or rel_match):
            ok = has_meta or has_rel
        else:
            ok = has_rel
        by_place.setdefault(place, []).append(ok)
    return {place for place, checks in by_place.items() if all(checks)}
