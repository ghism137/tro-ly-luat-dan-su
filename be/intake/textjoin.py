"""Join the text of a document published in several files (spec 002 FR-012). Pure; B2 and ingestion v2 share it.

Only two things are removed: "(Xem tiếp Công báo số …)" as the last line of a part, and the short head of a later
part up to "(Tiếp theo Công báo số …)". Anything that does not match both the words and the place stays as it is.
"""

from __future__ import annotations

import re

from ingestion.v2_appendix import LOST_TEXT
from intake.structure.common import ARTICLE_RE, CLAUSE_RE, MARK, POINT_RE
from intake.textdoc import TextDoc

_SEE_NEXT = re.compile(r"\(\s*Xem tiếp Công báo số[^()]*\)")
_CONTINUED = re.compile(r"\(\s*Tiếp theo Công báo số[^()]*\)")
_NOTE = re.compile(r"\[\^(\d+)\]")
_HEAD_LINES, _HEAD_CHARS = 12, 600  # a gazette page head is never longer
_SHOWN = 80


def _lines(text: str) -> list[tuple[int, int, str]]:
    """(start, end, bare text) of the lines that are not blank."""
    out, pos = [], 0
    for raw in text.split("\n"):
        if raw.strip():
            out.append((pos, pos + len(raw), re.sub(MARK, "", raw).strip()))
        pos += len(raw) + 1
    return out


def _head_end(text: str) -> int:
    """Where the body of a later part starts: 0 when it has no head of the expected form."""
    seen = []
    for _, end, line in _lines(text)[:_HEAD_LINES]:
        if _CONTINUED.fullmatch(line):
            return end if end <= _HEAD_CHARS else 0
        seen.append(line)
        if ARTICLE_RE.match(line) or CLAUSE_RE.match(line) or POINT_RE.match(line):
            break
    return 0


def _tail_start(text: str) -> int:
    lines = _lines(text)
    return lines[-1][0] if lines and _SEE_NEXT.fullmatch(lines[-1][2]) else len(text)


def _shown(text: str) -> str:
    return " ".join(text.split())


def _warnings(docs: list[TextDoc]) -> list[str]:
    """Counts of unread content are added up; other warnings are kept once."""
    counts: dict[str, int] = {}
    out: dict[str, None] = {}
    for doc in docs:
        for warning in doc.warnings:
            code, _, detail = warning.partition(":")
            if code in LOST_TEXT:
                counts[code] = counts.get(code, 0) + int(detail or 1)
            else:
                out[warning] = None
    return [*out, *(f"{code}:{count}" for code, count in counts.items())]


def join(docs: list[TextDoc]) -> TextDoc:
    """One `TextDoc` of the parts in order; a single part is returned as it is."""
    if len(docs) == 1:
        return docs[0]
    text, footnotes, removed, images, joins = "", [], [], [], []
    number = 0
    for part, doc in enumerate(docs, 1):
        start = _head_end(doc.text) if part > 1 else 0
        stop = _tail_start(doc.text) if part < len(docs) else len(doc.text)
        removed += [{**entry, "part": part} for entry in doc.removed_lines]
        removed += [{"text": line.strip(), "reason": "noi_phan", "part": part}
                    for line in (doc.text[:start] + "\n" + doc.text[stop:]).split("\n") if line.strip()]
        kept = doc.text[start:stop]
        start += len(kept) - len(kept.lstrip("\n"))
        kept = kept.strip("\n")

        # Every file counts its notes from 1 again: renumber those of the later parts.
        found = dict.fromkeys([n["marker"] for n in doc.footnotes] + [m[0] for m in _NOTE.finditer(doc.text)])
        if part == 1:
            names = {marker: marker for marker in found}
            number = max((int(m[1]) for marker in found if (m := _NOTE.fullmatch(marker))), default=0)
        else:
            names = {}
            for marker in found:
                number += 1
                names[marker] = f"[^{number}]"
        footnotes += [{**note, "marker": names.get(note["marker"], note["marker"])} for note in doc.footnotes]
        renamed = _NOTE.sub(lambda m: names.get(m[0], m[0]), kept)

        base = len(text) + 1 if text else 0
        for at in doc.images:  # an offset inside a removed line moves to the nearest kept character
            inside = min(max(at - start, 0), max(len(kept) - 1, 0))
            images.append(base + len(_NOTE.sub(lambda m: names.get(m[0], m[0]), kept[:inside])))
        if part > 1:
            joins.append(f"part_join:phần {part - 1} kết thúc \"{_shown(text[-_SHOWN:])}\", phần {part} bắt đầu "
                         f"\"{_shown(renamed[:_SHOWN])}\"")
        text = f"{text}\n{renamed}" if text else renamed
    return TextDoc(text, footnotes, removed, _warnings(docs) + joins, images)
