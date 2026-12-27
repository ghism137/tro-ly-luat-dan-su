"""Phrases that cite articles, clauses and points ("điểm a, b khoản 1 Điều 10"), for `intake.cross_refs`."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .structure.checks import flatten
from .structure.common import MARK

RANGE = "range"
_BLOCK = "\x01"  # a label that is not a citation; no pattern below crosses it
_LEVEL = {"điểm": 1, "khoản": 2, "điều": 3}
_MARKS = re.compile(MARK)
_LABEL = re.compile(r"^[ \t\xa0]*([“\"]?(?:Điều\s+\d+\s?[a-zđ]?\s*[.:]|\d+[a-zđ]?\.(?=\s)|[a-zđ]\)))", re.M)
_AFTER_HEAD = re.compile(r"[ \t\xa0]+(\S\.?)")  # what follows "Điều N." on its line
# An upper-case keyword that opens a line or a table cell is a heading (the parser reads only "Điều" as an article).
_CAPS_HEAD = re.compile(r"(?:^|\|)[ \t\xa0]*([“\"]?(?:ĐIỀU|KHOẢN|ĐIỂM)\s+(?:\d+[a-zđA-ZĐ]?|[a-zđ])(?!\w))", re.M)
_NODE_LABEL = re.compile(r"Điều\s+\d+\s?[a-zđ]?\s*[.:]|\d+[a-zđ]?\.|[a-zđ]\)")

# Compounds that only look like a unit: "tài khoản" (account, but "chế tài khoản 2" cites), "thời điểm", "quan điểm" …
_COMPOUNDS = ("tiểu", "thanh", "chuyển", "ngân", "địa", "thời", "đặc", "quan", "ưu", "nhược", "khuyết", "cao",
              "trọng", "giao")
_NOT_COMPOUND = "".join(rf"(?<!(?i:{word})\s)" for word in _COMPOUNDS) + r"(?:(?<!(?i:tài)\s)|(?<=(?i:chế\stài)\s))"
ATOM_RE = re.compile(rf"(?<!\w){_NOT_COMPOUND}(?:(?:[Cc]ác|[Tt]ừ)\s+){{0,2}}(?<!\w)"
                     r"([Đđ]iều|[Kk]hoản|[Đđ]iểm|ĐIỀU|KHOẢN|ĐIỂM)(?=\s)")
_NOT_MONEY = r"(?![\w/])(?![.,]\d)(?!\s*(?:%|(?:đồng|triệu|tỷ|tỉ|nghìn|ngàn|ĐỒNG|TRIỆU|TỶ|TỈ|NGHÌN|NGÀN)(?!\s+(?:thời|ý|loạt|THỜI|Ý|LOẠT))(?!\w)))"
_NOT_COUNT = r"(?!\s*(?:ngày|tháng|năm|giờ|tuổi|người|lần|tuần)(?!\w))"
_VALUE = {level: re.compile(rf"\s*(?:từ\s+)?(\d+(?:đ|[a-z])?){_NOT_MONEY}") for level in (2, 3)}
_VALUE[1] = re.compile(r"\s*(đ|[a-z])(?![\w/])")
_MORE = {level: re.compile(rf"\s*(,\s*(?:và\s|hoặc\s)?|và\s|hoặc\s|đến\s+(?:hết\s+)?)\s*(\d+(?:đ|[a-z])?){_NOT_MONEY}{_NOT_COUNT}")
         for level in (2, 3)}
_MORE[1] = re.compile(r"\s*(,\s*(?:và\s|hoặc\s)?|và\s|hoặc\s|đến\s+(?:hết\s+)?)\s*(đ|[a-z])(?![\w/)])")
_HERE = re.compile(r"\s+này(?!\w)")
_LINK = re.compile(r"\s*(,\s*(?:và(?!\w)|hoặc(?!\w))?|và(?!\w)|hoặc(?!\w)|đến(?:\s+hết)?(?!\w)|của(?!\w))?\s*")


@dataclass
class Atom:
    level: int
    value: str | None  # `None`: "này"; `RANGE`: "5 đến 8"
    link: str  # how it follows the previous one: "", ",", "và", "đến"
    parent: int | None = None


def mask(text: str, nodes: list[dict]) -> str:
    """Same length as `text`: footnote markers become spaces, heading and list labels become `_BLOCK`."""
    spans = []
    for node in flatten(nodes):
        m = _NODE_LABEL.match(text, node["char_start"])
        if m:
            spans.append(m.span())
    clean = _MARKS.sub(lambda m: " " * len(m[0]), text)
    for m in _LABEL.finditer(clean):  # quoted units and appendix forms are not in the tree
        before = clean[max(0, m.start() - 200):m.start()].rstrip()
        if not before or before[-1] in ".:;”\"" or m[1][0] in "“\"" or _heads_article(clean, m):
            spans.append(m.span(1))
    spans += [m.span(1) for m in _CAPS_HEAD.finditer(clean)]
    chars = list(clean)
    for start, end in spans:
        chars[start:end] = _BLOCK * (end - start)
    return "".join(chars)


def _heads_article(text: str, label: re.Match[str]) -> bool:
    """"Điều 1: Ông, bà …" in a form is a label whatever the line above ends with."""
    after = _AFTER_HEAD.match(text, label.end())
    return label[1].startswith("Điều") and bool(after) and (after[1][0].isupper() or after[1][0] == "…" or after[1] == "..")


def _read_atom(text: str, pos: int, link: str) -> tuple[list[Atom], int] | None:
    """The atoms of one keyword and its list ("khoản 1, 2 và 3") starting at `pos`."""
    m = ATOM_RE.match(text, pos)
    if not m:
        return None
    level = _LEVEL[m[1].lower()]
    here = _HERE.match(text, m.end())
    if here:
        return [Atom(level, None, link)], here.end()
    value = _VALUE[level].match(text, m.end())
    if not value:
        return None
    atoms, end = [Atom(level, value[1], link)], value.end()
    while more := _MORE[level].match(text, end):
        word = more[1].strip()
        if word.startswith("đến"):
            atoms[-1].value = RANGE
        else:
            atoms.append(Atom(level, more[2], "," if word == "," else "và"))
        end = more.end()
    return atoms, end


def read_chain(text: str, start: int) -> tuple[list[Atom], int, int] | None:
    """(atoms with their parents, start, end) of the whole phrase beginning at `start`."""
    first = _read_atom(text, start, "")
    if not first:
        return None
    atoms, end = first
    while True:
        link = _LINK.match(text, end)
        word = (link[1] or "").strip()
        kind = "" if word in ("", "của") else "đến" if word.startswith("đến") else "," if word == "," else "và"
        found = _read_atom(text, link.end(), kind) if link.end() > end else None
        if not found:
            break
        atoms += found[0]
        end = found[1]
    _merge_ranges(atoms)
    _attach(atoms)
    return atoms, start, end


def _merge_ranges(atoms: list[Atom]) -> None:
    """"từ Điều 5 đến Điều 8" is one target. Ends of different levels or depths make the whole phrase one range."""
    i = 1
    while i < len(atoms):
        if atoms[i].link != "đến":
            i += 1
        elif atoms[i].level == atoms[i - 1].level:
            atoms[i - 1].value = RANGE
            del atoms[i]
        else:
            top = max(a.level for a in atoms)
            atoms[:] = [Atom(top, RANGE, "")]
            return


def _attach(atoms: list[Atom]) -> None:
    """Right to left. A higher unit written after a lower one owns it ("khoản 1 Điều 5", "khoản 1, Điều 5"), but not
    across "và"; a list member shares the owner of the next member of its level."""
    for i in range(len(atoms) - 2, -1, -1):
        atom, after = atoms[i], atoms[i + 1]
        if after.level > atom.level:
            if after.link in ("", ","):
                atom.parent = i + 1
            continue
        for j in range(i + 1, len(atoms)):
            if atoms[j].level >= atom.level:
                if atoms[j].level == atom.level:
                    atom.parent = atoms[j].parent
                break
