"""VBHN body amendments (FR-016 item 17): warn (`checklist`) when a VBHN body amends another text."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from intake.b4_amend import amendment_items
from intake.b4_expiry import has_self_expiry
from intake.b4_expiry_dates import vbhn_original_expiry_items
from intake.b4_items import WARN, item
from intake.b4_phrases import phrase_only
from intake.b4_repeal import ENDING, _place, _resolver, mask, outline
from intake.b4_repeal_text import (_AGENT, _BY, _DESC, _HISTORY, _IF, _JOINED, _REF, _head, _can_amend,
                                   _title_of_unnamed, KIND, Mention, parts_of, triggers as repeal_triggers)
from intake.b4_vbhn_repeal import footnote_repeal_items
from intake.evidence import _ANY_NUMBER
from intake.locators import overlaps, position_unknown

_PHRASE_VERB = r"(?:thay\s+thế|thay|bãi\s+bỏ|bỏ)\s+(?:một\s+số\s+)?(?:các\s+)?(?:cụm\s+từ|từ\s+ngữ|từ(?=\s*§))"
_AMEND_VERB = re.compile(rf"sửa\s+đổi(?:\s*,\s*bổ\s+sung)?|bổ\s+sung|{_PHRASE_VERB}", re.I)
_PASSIVE_OPEN = re.compile(r"\s*(?:,\s*bổ\s+sung)?\s+như\s+sau(?:\s*[:.]|$)", re.I)
_INSERT = re.compile(r"bổ\s+sung\b.*?\b(?:vào\s+)?(?:sau|trước)\b", re.I)
_ONLY_REPEAL = re.compile(r"bãi\s+bỏ|thay\s+thế|hết\s+hiệu\s+lực", re.I)
_TRAILING_REF = re.compile(r"\b(?:theo|căn\s+cứ)\b[^,;:]*$", re.I)
_SHOWN = 300


@dataclass
class _AmendClaim:
    doc_id: str
    number: str
    parts: set
    start: int
    end: int
    insert: bool = False


@dataclass
class _AmendLead:
    level: float
    trigger: bool
    has_repeal: bool
    docs: dict
    deferred: list = field(default_factory=list)
    used: bool = False


def said_by_body(relation_type: str, quote: str) -> bool:
    """May a sentence of a consolidated body give this relation to the original (FR-016)? A sentence that only ends
    a text is no amendment of it, whatever the line says."""
    if relation_type in ("amends", "supplements"):
        return bool(_AMEND_VERB.search(quote) or phrase_only(quote) or not repeal_triggers(quote))
    return relation_type in (*ENDING, "suspends", "reschedules")


def _amend_triggers(segment: str) -> list[re.Match[str]]:
    """Active `sửa đổi` / `bổ sung` verbs of `segment`, excluding history, doc titles, and conditions."""
    if_spans = [m.span() for m in _IF.finditer(segment)]
    out = []
    for match in _AMEND_VERB.finditer(segment):
        if any(a <= match.start() < b for a, b in if_spans):
            continue
        before, after = segment[:match.start()], segment[match.end():]
        if re.search(r"\bđã\s+(?:được\s+)?$", before, re.I):
            continue
        if re.search(r"\b(?:được|bị)\s+$", before, re.I):
            if not _PASSIVE_OPEN.match(after) or _BY.search(after):
                continue
        elif re.search(rf"(?:{KIND.pattern})\s+$", before, re.I):
            continue
        elif re.search(r"\d[^\s,;:/]*\s+$", before) and not re.search(r"[,;:]\s*$", before):
            continue  # "Nghị định số 10/... sửa đổi ..." is the title of that decree
        if _TRAILING_REF.search(before):
            continue
        out.append(match)
    return out


def _read_amends(segment: str, verbs: list[re.Match[str]]) -> list[Mention]:
    """Classify each official number in `segment` when amending/supplementing."""
    verb_ends = [m.end() for m in verbs]
    repeal_ends = [m.end() for m in repeal_triggers(segment)]
    numbers = list(_ANY_NUMBER.finditer(segment))
    out: list[Mention] = []
    mode: str | None = None
    head = None
    kind, pending, plural, prev, inside, repealing = None, "", False, 0, 0, False
    for at, found in enumerate(numbers):
        number = "".join(found[0].split()).rstrip("-/")
        gap, prev = segment[prev:found.start()], found.end()
        gap_start = found.start() - len(gap)
        cut = max((end - gap_start for end in verb_ends if gap_start < end <= found.start()), default=0)
        rcut = max((end - gap_start for end in repeal_ends if gap_start < end <= found.start()), default=0)
        if rcut > cut and not cut:
            mode, repealing = None, True  # preceded by "bãi bỏ"/"thay thế", not by an amendment verb
            fresh = gap[rcut:]
        else:
            fresh = gap[cut:]
            if cut:
                mode, pending, repealing = None, "", False
        if kinds := list(KIND.finditer(gap)):
            kind = kinds[-1][0]
        here = _head(kind, number)
        after = segment[found.end():numbers[at + 1].start() if at + 1 < len(numbers) else len(segment)]
        history = _HISTORY.search(fresh)
        if history and _BY.search(fresh, history.end()):
            mode, pending = "history", pending + fresh[:history.start()]
            inside = segment[:found.start() - len(fresh) + history.start()].count("(") - segment[
                :found.start() - len(fresh) + history.start()].count(")")
        elif _AGENT.search(fresh):
            mode = "agent"
        elif reference := _REF.search(fresh):
            mode, pending = "ref", pending + fresh[:reference.start()]
        elif mode == "history":
            own = _HISTORY.search(after) and not re.match(r"\s*(?:,|và\b)", after)
            closed = inside and (segment[:found.start()].count("(") - segment[:found.start()].count(")")) < inside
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
                plural = plural or bool(re.search(rf"\bcác\s+(?:{KIND.pattern})", fresh))
                mode = "desc"
            else:
                mode = None
        role = mode or ("ref" if repealing else "target")
        mention = Mention(number, role)
        if role == "target":
            zone = pending + fresh
            if not at == 0 and (joint := _JOINED.search(zone)):
                zone = zone[joint.end():]
            mention.parts = parts_of(zone) or parts_of(after if not _ANY_NUMBER.search(after) else "")
            pending, plural = "", False
            head = here
        out.append(mention)
    return out


class _AmendReader:
    def __init__(self, masked: str, own: set[str], resolve: Callable[[str], str | None]):
        self.masked, self.own, self.resolve = masked, own, resolve
        self.claims: list[_AmendClaim] = []

    def article(self, start: int, end: int) -> None:
        stack: list[_AmendLead] = []
        leads: list[_AmendLead] = []
        for level, sentences, leading in outline(self.masked, start, end):
            stack = [lead for lead in stack if lead.level < level]
            for at, (a, b) in enumerate(sentences):
                made = len(self.claims)
                docs, has_verb = self.sentence(a, b, stack)
                if at + 1 < len(sentences) or not leading:
                    continue
                text = self.masked[a:b]
                mine = self.claims[made:]
                open_ = [c for c in mine if c.parts == {"?"}]
                self.claims[made:] = [c for c in mine if c.parts != {"?"}]
                lead = _AmendLead(level, has_verb, bool(_ONLY_REPEAL.search(text)),
                                  {doc: number for doc, (number, _) in docs.items()}, open_)
                stack.append(lead)
                leads.append(lead)
        self.claims += [claim for lead in leads if not lead.used and not (lead.level == 0 and lead.has_repeal)
                        for claim in lead.deferred]

    def sentence(self, start: int, end: int, stack: Sequence[_AmendLead]) -> tuple[dict, bool]:
        sentence = self.masked[start:end].replace("\n", " ")
        above = next((lead for lead in reversed(stack) if lead.trigger), None)
        any_verb = bool(_amend_triggers(sentence))
        docs: dict = {}
        for segment in sentence.split(";"):
            verbs = _amend_triggers(segment)
            mentions = _read_amends(segment, verbs)
            found = [(doc, m) for m in mentions if (doc := self.resolve(m.number)) and doc not in self.own
                     and m.role == "target"]
            docs.update({doc: (m.number, m.parts) for doc, m in found})
            if not (verbs or above or phrase_only(segment)):
                continue
            if not verbs and _ONLY_REPEAL.search(segment) and not phrase_only(segment):
                continue
            insert = bool(_INSERT.search(segment))
            for doc, mention in found:
                parts = mention.parts or {"?"}
                self.claims.append(_AmendClaim(doc, mention.number, set(parts), start, end, insert=insert))
                if above is not None and doc in above.docs:
                    above.used = True
            if not found and verbs and above is not None and len(above.docs) == 1:
                [(doc, number)] = above.docs.items()
                parts = parts_of(segment) or {"?"}
                above.used = True
                self.claims.append(_AmendClaim(doc, number, parts, start, end, insert=insert))
        return docs, any_verb


def _amend_covered(claim: _AmendClaim, relations: Sequence[Mapping]) -> bool:
    usable = [r for r in relations if r["target_doc_id"] == claim.doc_id and not position_unknown(r)]
    if not usable:
        return False
    if claim.insert:
        for rel in usable:
            place = rel["target_locator"]
            if place is None or any(
                overlaps(p, place) or p.split("p")[0] == place.split("p")[0]
                for p in claim.parts if p not in (None, "?")
            ) or (any(p and p.startswith("d") and "k" not in p for p in claim.parts) and place.startswith("d")):
                return True
        return False
    for part in claim.parts:
        if part in (None, "?"):
            continue
        if not any(rel["target_locator"] is None or overlaps(part, rel["target_locator"]) for rel in usable):
            return False
    return True


def body_amendment_items(text: str, nodes: list[dict], file_name: str, relations: Iterable[Mapping], *,
                         doc_id: str, original: str | None, catalog_rows: Iterable[Mapping]) -> list[dict]:
    """FR-016 item 17: warn (`checklist`) when a VBHN body amends/supplements another text without a relation."""
    usable = [r for r in relations if r["type"] in ("amends", "supplements") and r["source_doc_id"] == original]
    reader = _AmendReader(mask(text), {doc_id, original} - {None}, _resolver(catalog_rows))
    for node in nodes:
        if node["level"] == "dieu":
            reader.article(node["char_start"], node["char_end"])
    open_: dict[str, list[tuple[_AmendClaim, list]]] = {}
    for claim in reader.claims:
        if not _amend_covered(claim, usable):
            key = f"amends|{_place(claim.start, nodes)}|{claim.doc_id}"
            open_.setdefault(key, []).append((claim, list(claim.parts)))
    hint = " VBHN chưa kiểm được consolidates nên chưa quan hệ nào được tính." if original is None else ""
    out = []
    for key, entries in open_.items():
        claim = entries[0][0]
        sentence = " ".join(text[claim.start:claim.end].split())
        shown = sentence if len(sentence) <= _SHOWN else sentence[:_SHOWN] + "…"
        out.append(item(
            "checklist", key,
            f"Thân VBHN có câu “{shown}” sửa đổi, bổ sung {claim.number} nhưng chưa có quan hệ amends, supplements "
            f"tương ứng.{hint}", severity=WARN, kind="document", evidence=text[claim.start:claim.end],
            evidence_file=file_name,
        ))
    return out


def vbhn_extra_items(text: str, structure: Mapping, file_name: str, relations: Iterable[Mapping],
                     stored: Iterable[Mapping], all_approved: Iterable[Mapping], *,
                     doc_id: str, original: str | None, catalog_rows: Iterable[Mapping],
                     merged_meta: Mapping | None = None, manifest: Iterable[Mapping] = ()) -> list[dict]:
    """Combined VBHN footnote amendments/repeals (items 6, 14), body amendments (item 17), and orig expiry."""
    rels = list(relations)
    extra = (vbhn_original_expiry_items(merged_meta, manifest, has_self_expiry(text, structure["nodes"], merged_meta))
             if merged_meta is not None else [])
    return [
        *amendment_items(text, structure, original, [*rels, *all_approved]),
        *footnote_repeal_items(structure, file_name, [*rels, *all_approved], doc_id=doc_id, original=original,
                               catalog_rows=catalog_rows),
        *body_amendment_items(text, structure["nodes"], file_name, [*rels, *stored], doc_id=doc_id, original=original,
                              catalog_rows=catalog_rows),
        *extra,
    ]
