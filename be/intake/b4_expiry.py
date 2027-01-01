"""B4: `expiry_with_exception` and `own_expiry_missing` (spec 002 FR-016 ý 11, 12, data-model §4).

Sentences that end a text "trừ …" or state that the text itself ends while `valid_to` is empty block approval until
exceptions (`exceptions` on `repeals`/`replaces`, or `expiry_exceptions` on meta) or `valid_to` are recorded.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable, Mapping

from intake.b4_expiry_dates import build_own_items, excepted_targets, numbered_own
from intake.b4_expiry_examples import example_ranges, in_example
from intake.b4_expiry_parts import colon_expiry_lead, here_locators, own_part_locators
from intake.b4_expiry_subject import BEYOND_HET, ENDED, _A_PART, _DOCUMENT, _NO_SUBJECT, _PAPER
from intake.b4_expiry_subject import _here_ends, _mentions, _paper_lapses, _subject
from intake.b4_items import item
from intake.b4_merge import walk
from intake.b4_repeal import mask, outline
from intake.b4_repeal_text import EXCEPT, KEPT, triggers
from intake.b4_values import _quoted_doc_ids
from intake.evidence import _ANY_NUMBER
from intake.locators import overlaps

EXCEPTION = "expiry_with_exception"
OWN = "own_expiry_missing"
_EXCEPT = re.compile(EXCEPT.pattern, re.I)  # "Trừ" also opens a sentence or a list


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


def _ends(sentence: str, own: Collection, leads: Collection[str] = ()) -> bool:
    """One of the ";" parts ends a text or a part of one; a permit or a contract that lapses is neither."""
    if BEYOND_HET.search(sentence) and _said_of_self(sentence, leads, own):  # "… được áp dụng đến hết ngày …"
        return True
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


def _exception_spans(masked: str, nodes: list[dict], own: Collection) -> dict[str, list[tuple[str, str]]]:
    """`place -> [(raw_span_text, masked_span_text)]` grouped as `_exceptions` does."""
    found: dict[tuple[int, int], set] = {}
    examples = example_ranges(masked)
    for above, span in _sentences(masked, nodes):
        flat, over = _flat(masked, span), [_flat(masked, lead) for lead in above]
        leads = [sentence for sentence in over if _ends(sentence, own)]
        ends = _ends(flat, own, () if in_example(examples, span[0]) else over)
        if not (ends or any(map(_introduces, leads)) or (leads and _EXCEPT.search(flat) and _names(flat))):
            continue
        chain = [lead for lead in above if _ends(said := _flat(masked, lead), own) or _introduces(said)
                 or _EXCEPT.search(said)] + [span]
        for anchor in chain:
            if _EXCEPT.search(_flat(masked, anchor)):
                found.setdefault(anchor, set()).update(chain)
    return found


def _exceptions(text: str, masked: str, nodes: list[dict], own: Collection) -> list[dict]:
    found = _exception_spans(masked, nodes, own)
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


def _said_of_self(sentence: str, leads: list[str], own: Collection) -> set:
    out = {"part"} if any(_here_ends(sentence)) else set()
    opens = any(start == 0 for start, _ in _mentions(sentence, own))
    for at, clause in enumerate(sentence.split(";")):
        if at and opens and _NO_SUBJECT.match(clause):
            out.add("whole")  # "Nghị định này có hiệu lực từ …; hết hiệu lực từ …"
        for verb in ENDED.finditer(clause):
            before = clause[:verb.start()]
            out |= {_subject(before, start, end, verb[0]) for start, end in _mentions(before, own)}
    for lead in (lead for lead in leads if _introduces(lead)):
        named = [start for start, _ in _mentions(sentence, own)]
        if ENDED.search(lead) and not ENDED.search(sentence) and 0 in named:
            out.add("whole")  # "Các văn bản sau đây hết hiệu lực:" then "a) Nghị định này;"
        if any(start == 0 for start, _ in _mentions(lead, own)) and _NO_SUBJECT.match(sentence):
            out.add("whole")  # "Nghị định này:" then "a) Hết hiệu lực …", "b) Được áp dụng đến hết ngày …"
        if colon_expiry_lead(lead, ENDED, _EXCEPT, _paper_lapses) and not ENDED.search(sentence):
            if not KEPT.search(sentence):
                for clause in sentence.split(";"):
                    if any(_subject(clause, s, e) == "part" for s, e in _mentions(clause, own)):
                        out.add("part")
                    elif (any(_mentions(lead, own)) and not _DOCUMENT.search(clause)
                          and not _ANY_NUMBER.search(clause) and not _PAPER.search(clause)):
                        out.add("part")
    return out - {None}


def _own(text: str, masked: str, nodes: list[dict], meta: Mapping, source_url: str | None) -> list[dict]:
    own = {meta.get("doc_id"), meta.get("consolidates")} - {None}  # a consolidated text speaks as its original
    examples = example_ranges(masked)
    whole, by_loc, unplaced = {}, {}, {}
    for above, span in _sentences(masked, nodes):
        if in_example(examples, span[0]):
            continue
        leads, flat = [_flat(masked, lead) for lead in above], _flat(masked, span)
        if not (what := _said_of_self(flat, leads, own)):
            continue
        named = any(_mentions(flat, own)) or any(_here_ends(flat))
        spans = [span] + (above[-1:] if not ENDED.search(flat) or not named else [])
        raw, place = _words(text, spans), _place(span[0], nodes)
        if "whole" in what:
            whole.setdefault(place, []).append(raw)
        if "part" in what:
            locs = own_part_locators(flat, own, ENDED, _mentions, _subject, leads=leads,
                                     except_re=_EXCEPT, paper_fn=_paper_lapses,
                                     has_doc_or_paper=lambda c: bool(_DOCUMENT.search(c) or _PAPER.search(c)))
            locs |= here_locators(_here_ends(flat), span, masked, nodes)
            for loc in sorted(locs):
                by_loc.setdefault(loc, []).append(raw)
            if not locs:
                unplaced.setdefault(place, []).append(raw)
    return build_own_items(whole, by_loc, unplaced, meta, source_url)


def expiry_items(text: str, nodes: list[dict], meta: Mapping, source_url: str | None = None) -> list[dict]:
    """Queue entries of one document; `meta`: the merged values, with the `valid_to` that stands."""
    masked = mask(text)
    own = {meta.get("doc_id"), meta.get("consolidates")} - {None}
    return [*_exceptions(text, masked, nodes, own), *_own(text, masked, nodes, meta, source_url)]


def has_self_expiry(text: str, nodes: list[dict], meta: Mapping) -> bool:
    """True when `text` has any sentence saying the document itself (or its original) expires."""
    own = {meta.get("doc_id"), meta.get("consolidates")} - {None}
    masked = mask(text)
    examples = example_ranges(masked)
    return any("whole" in _said_of_self(_flat(masked, span), [_flat(masked, l) for l in above], own)
               for above, span in _sentences(masked, nodes) if not in_example(examples, span[0]))


def settled_exception_keys(text: str, nodes: list[dict], meta: Mapping, relations: Iterable[Mapping],
                           *, doc_id: str, original: str | None = None) -> set[str]:
    """Keys (`place`) of `expiry_with_exception` already settled by `expiry_exceptions` or relation `exceptions`."""
    own = {doc_id, original} - {None}
    masked = mask(text)
    has_meta = bool(meta.get("expiry_exceptions"))
    by_place: dict[str, list[bool]] = {}
    for anchor, spans in sorted(_exception_spans(masked, nodes, own).items()):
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
