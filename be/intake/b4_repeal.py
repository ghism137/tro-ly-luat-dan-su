"""`repeal_without_relation`: every sentence of a Điều that ends another text has its relation (spec 002 FR-016,
data-model §4). Without it the text that is gone is still served as in force.

Each Điều is read line by line: a title or a line ending in ":" leads what stands under it, so a list takes its verb,
its document or its places from there. Quoted text and footnotes are not read. `intake.b4_repeal_text` reads one
sentence.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field

from intake.b4_items import WARN, item
from intake.b4_merge import walk
from intake.b4_phrases import phrase_only
from intake.b4_repeal_text import (EXCEPT, lead_units, listed_units, names_without_number, own_units, read, triggers)
from intake.catalog import row_doc_id
from intake.ids import doc_id_from_number
from intake.locators import contains
from intake.structure.amending import quote_spans

CODE = "repeal_without_relation"
ENDING = ("repeals", "replaces")
_SAME_LENGTH = re.compile(r'\[\^[^\]\s]+\]|"[^"\n]*"')
_LEVELS = ((0, re.compile(r"Điều\s+\d")), (1, re.compile(r"\d+[a-zđ]?\.")), (2, re.compile(r"[a-zđ]{1,2}\)")),
           (3, re.compile(r"[-+–•|]|\d+\)|\([a-z0-9]+\)")))
_LABEL = re.compile(r"(?:Điều\s+\d+\s?[a-zđ]?\s*[.:]|\d+[a-zđ]?\.|[a-zđ]{1,2}\)|\d+\)|[-+–•|])\s*")
_NOTHING = re.compile(r"[§\s.;,:/”\"-]*")
_AMENDING = re.compile(r"sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế", re.I)
_IN_FORCE = re.compile(r"(?<!hết )có\s+hiệu\s+lực(?:\s+thi\s+hành)?\s*(?:(?:kể\s+)?từ(?!\w)|sau(?!\w)|[.,]|$)")
_ENDED = re.compile(r"hết\s+hiệu\s+lực", re.I)
_TITLE = _LEVELS[0][1]
# A line that ends so goes on in the next one, also when that opens with a capital.
_UNFINISHED = re.compile(r"(?:,|/[^\W\d_][\w-]*-|(?<!\w)(?i:của|và|hoặc|tại|theo|bởi|bằng|số|ngày|các|toàn\s+bộ"
                         r"|bãi\s+bỏ|thay\s+thế|sửa\s+đổi|bổ\s+sung))$")
_SHOWN = 300


@dataclass
class _Claim:
    """A sentence ends `parts` of the text `number`; `None` in `parts` is the whole text, "?" a part not placed."""

    doc_id: str
    number: str
    parts: set
    start: int
    end: int


@dataclass
class _Lead:
    level: float
    trigger: bool
    excepts: bool
    amending: bool
    docs: dict  # doc_id -> number
    partial: bool
    units: set  # places it names for each text listed below
    deferred: list = field(default_factory=list)  # claims of "some articles of X" that no item has placed
    used: bool = False


def _mask(text: str) -> str:
    """Same length as `text`: a quoted part is `§` and spaces, footnote marks are spaces."""
    chars = list(text)
    for start, end in quote_spans(text)[0]:
        chars[start:end] = ["\n" if c == "\n" else " " for c in chars[start:end]]
        chars[start] = "§"
    return _SAME_LENGTH.sub(lambda m: ("§" if m[0][0] == '"' else " ").ljust(len(m[0])), "".join(chars))


def _lines(masked: str, start: int, end: int) -> list[list]:
    """`[start, end]` of each paragraph of `[start, end)`; a wrapped line is joined to the one it continues."""
    out: list[list] = []
    at = start
    for raw in masked[start:end].split("\n"):
        body = raw.strip()
        if body and not _NOTHING.fullmatch(body):
            first = at + raw.index(body)
            open_ = out and not re.search(r"[.;:!?][§\s”\"]*$", masked[out[-1][0]:out[-1][1]])
            goes_on = body[0].islower() and not _LEVELS[2][1].match(body)
            if open_ and not goes_on and not any(pattern.match(body) for _, pattern in _LEVELS):
                line = masked[out[-1][0]:out[-1][1]]
                goes_on = bool(_UNFINISHED.search(line)) and not _TITLE.match(line)
            if open_ and goes_on:
                out[-1][1] = first + len(body)
            else:
                out.append([first, first + len(body)])
        at += len(raw) + 1
    return out


def _sentences(masked: str, start: int, end: int) -> list[tuple[int, int]]:
    label = _LABEL.match(masked, start, end)
    start = label.end() if label else start
    cuts = [m for m in re.finditer(r"(?<=[.!?])\s+", masked[start:end])
            if (after := masked[start + m.end():start + m.end() + 1]).isupper() or after in ("§", "(")]
    edges = [start, *(start + at for m in cuts for at in (m.start(), m.end())), end]
    return [(a, b) for a, b in zip(edges[::2], edges[1::2]) if a < b]


def _outline(masked: str, start: int, end: int):
    """`(level, sentences, leads)` of each paragraph; `leads`: its last sentence leads what stands under it, that
    is every later paragraph until one of the same or a higher level (a smaller number)."""
    levels: list[float] = []  # of the paragraphs that lead the one being read
    before, level = "", 0.0
    for first, last in _lines(masked, start, end):
        line = masked[first:last]
        marked = next((depth for depth, pattern in _LEVELS if pattern.match(line)), None)
        if marked is not None:
            level = marked
        elif before.endswith(":") and levels:
            level = levels[-1] + 0.5
        elif not before.endswith(";"):
            level = 0.5  # a plain paragraph stands under the title only
        levels = [above for above in levels if above < level]
        before = line.rstrip(" §”\"")
        sentences = _sentences(masked, first, last)
        leads = bool(sentences) and (level == 0 or before.endswith(":") or before.endswith("như sau."))
        if leads:
            levels.append(level)
        yield level, sentences, leads


# The same reading serves the amending clauses of ingestion (FR-037) and `intake.b4_expiry`.
mask, paragraphs, sentence_spans, outline = _mask, _lines, _sentences, _outline


class _Reader:
    def __init__(self, masked: str, own: set[str], resolve: Callable[[str], str | None]):
        self.masked, self.own, self.resolve = masked, own, resolve
        self.claims: list[_Claim] = []
        self.names: list[tuple[int, str]] = []  # (offset, words): documents acted on by name only

    def article(self, start: int, end: int) -> None:
        stack: list[_Lead] = []
        leads: list[_Lead] = []
        for level, sentences, leading in _outline(self.masked, start, end):
            stack = [lead for lead in stack if lead.level < level]
            for at, (a, b) in enumerate(sentences):
                made = len(self.claims)
                docs = self.sentence(a, b, stack)
                if at + 1 < len(sentences) or not leading:
                    continue
                text = self.masked[a:b]
                mine = self.claims[made:]
                open_ = [c for c in mine if c.parts == {"?"}]
                self.claims[made:] = [c for c in mine if c.parts != {"?"}]
                lead = _Lead(level, bool(triggers(text)), bool(EXCEPT.search(text)), bool(_AMENDING.search(text)),
                             {doc: number for doc, (number, _) in docs.items()},
                             any("?" in parts for _, parts in docs.values()),
                             set() if docs else lead_units(text), open_)
                stack.append(lead)
                leads.append(lead)
        self.claims += [claim for lead in leads if not lead.used for claim in lead.deferred]

    def sentence(self, start: int, end: int, stack: Sequence[_Lead]) -> dict:
        """Add the claims of one sentence; return the documents it names: doc_id -> (number, places)."""
        sentence = self.masked[start:end].replace("\n", " ")
        above = next((lead for lead in reversed(stack) if lead.trigger), None)
        own_verb = bool(triggers(sentence))
        excepted = above is not None and above.excepts and above.docs and not own_verb  # items are the exceptions
        docs: dict = {}
        carried: set = set()  # places written before a ";" whose number comes after it
        for segment in sentence.split(";"):
            found = [(doc, m) for m in read(segment) if (doc := self.resolve(m.number)) and doc not in self.own
                     and m.role == "target"]
            docs.update({doc: (m.number, m.parts) for doc, m in found})
            verb = bool(triggers(segment))
            if excepted or not (own_verb or above) or (phrase_only(segment) and not _ENDED.search(segment)) or (
                    not verb and _IN_FORCE.search(segment)):
                continue
            if carried and found and not verb:
                found[0][1].parts |= carried
            carried = own_units(segment, passive=False) if not read(segment) else set()
            names = names_without_number(segment)
            self.names += [(start, name) for name in names]
            for doc, mention in found:
                parts = mention.parts or own_units(segment, passive=False) or (
                    above.units if above is not None and not verb else None) or {None}
                self.claims.append(_Claim(doc, mention.number, set(parts), start, end))
                if above is not None and doc in above.docs:
                    above.used = True
            if not found and not names:
                self.unnumbered(segment, verb, stack, above, start, end)
        return docs

    def unnumbered(self, segment: str, verb: bool, stack: Sequence[_Lead], above: _Lead | None, start: int,
                   end: int) -> None:
        """Places named without a number: they are of the document the list or the amending article names."""
        units = own_units(segment, passive=True) if verb else set()
        lead = above if above is not None and above.partial and above.docs else None
        if lead is not None and not verb:
            units = listed_units(segment)
        if lead is None:
            lead = next((entry for entry in reversed(stack) if entry.amending and entry.docs), None)
        if not units or lead is None:
            return
        if len(lead.docs) > 1:
            self.names.append((start, " ".join(segment.split())[:80]))
            return
        [(doc, number)] = lead.docs.items()
        lead.used = True
        self.claims.append(_Claim(doc, number, units, start, end))


def _covered(doc_id: str, part: str | None, relations: Sequence[Mapping]) -> bool:
    for relation in relations:
        target, place, whole = relation["target_doc_id"], relation["target_locator"], not relation.get("partial")
        if target == doc_id:
            if part is None:
                if place is None and whole:
                    return True
            elif part == "?":
                if place:
                    return True
            elif place and whole and contains(part, place) and contains(place, part):
                return True
        elif target.startswith(f"{doc_id}__pl"):  # an appendix filed on its own is a place of its parent
            if part == "?" or (part == target.rsplit("__", 1)[1] and place is None and whole):
                return True
    return False


def _resolver(catalog_rows: Iterable[Mapping]) -> Callable[[str], str | None]:
    """Number -> `doc_id`, as the catalog writes it when it lists the number; `None` when it is not one."""
    listed: dict[str, str] = {}
    for row in catalog_rows:
        try:
            if row.get("official_number") and row_doc_id(row):
                listed[doc_id_from_number(row["official_number"])] = row_doc_id(row)
        except ValueError:
            continue

    def resolve(number: str) -> str | None:
        try:
            doc_id = doc_id_from_number(number)
        except ValueError:
            return None
        return listed.get(doc_id, doc_id)

    return resolve


def _place(at: int, nodes: list[dict]) -> str:
    inside = [n for n in walk(nodes) if n["char_start"] <= at < n["char_end"]]
    return min(inside, key=lambda n: n["char_end"] - n["char_start"])["locator"]


def repeal_items(text: str, nodes: list[dict], file_name: str, relations: Iterable[Mapping], *,
                 doc_id: str, original: str | None, consolidated: bool,
                 catalog_rows: Iterable[Mapping]) -> list[dict]:
    """Queue entries of one document. `relations`: those that passed and those of other files already approved.

    A consolidated text acts through the text it consolidates: `original` is then the only source that counts.
    """
    source = original if consolidated else doc_id
    usable = [r for r in relations if r["type"] in ENDING and r["source_doc_id"] == source]
    reader = _Reader(_mask(text), {doc_id, original} - {None}, _resolver(catalog_rows))
    for node in nodes:
        if node["level"] == "dieu":
            reader.article(node["char_start"], node["char_end"])
    open_: dict[str, list[tuple[_Claim, list]]] = {}
    for claim in reader.claims:
        missing = [part for part in claim.parts if not _covered(claim.doc_id, part, usable)]
        if missing:
            open_.setdefault(f"{_place(claim.start, nodes)}|{claim.doc_id}", []).append((claim, missing))
    hint = " VBHN chưa kiểm được consolidates nên chưa quan hệ nào được tính." if source is None else ""
    out = []
    for key, entries in open_.items():
        places = {part for _, missing in entries for part in missing}
        said = [("cả văn bản" if None in places else ""), ", ".join(sorted(p for p in places if p not in (None, "?"))),
                ("một phần chưa rõ chỗ" if "?" in places else "")]
        claim = entries[0][0]
        sentence = " ".join(text[claim.start:claim.end].split())
        shown = sentence if len(sentence) <= _SHOWN else sentence[:_SHOWN] + "…"
        out.append(item(
            CODE, key, f"Câu “{shown}” làm {claim.number} hết hiệu lực ({'; '.join(filter(None, said))}) nhưng chưa "
            f"có quan hệ repeals, replaces tương ứng.{hint} Thêm bằng add_relations, hoặc drop kèm note nếu câu không "
            "làm văn bản đó hết hiệu lực", kind="document", evidence=text[claim.start:claim.end],
            evidence_file=file_name))
    named: dict[str, list[str]] = {}
    for at, name in reader.names:
        named.setdefault(_place(at, nodes), []).append(name)
    for place, names in named.items():
        listed = "; ".join(dict.fromkeys(names))
        out.append(item("checklist", f"repeal|{place}", f"Câu làm hết hiệu lực mà không nêu rõ số hiệu: “{listed}”. "
                        "Cần xem có phải thêm quan hệ repeals, replaces", severity=WARN, kind="document"))
    return out
