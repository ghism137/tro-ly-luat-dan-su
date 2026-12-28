"""Footnote numbers typed by hand in superscript next to a note mark (spec 002 research R3).

Some consolidated texts print their own note number beside the mark: "7." + superscript "2" + Word reference, or
superscript "3" + typed "[3]". Left in, the line reads "7.2[^1]..." and the clause is lost. The number is taken out of
the XML before the text is read, only on proof that it is the number of that note; otherwise it stays and is counted.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from intake.docx_numbering import SKIP, W, val

_M_T = "{http://schemas.openxmlformats.org/officeDocument/2006/math}t"
_BREAKS = {W + name for name in ("tab", "br", "cr", "noBreakHyphen", "sym", "drawing", "pict", "object")} | {_M_T}
_TYPED = re.compile(r"\[([0-9]+)\]")
_NUMBER = re.compile(r"[0-9]+")
# A unit or a bare ten before a superscript digit is a power ("m2", "10 to the 3"), whatever the note says.
_POWER_BASE = re.compile(r"(?:(?<![^\W\d_])(?:mm|cm|dm|km|m)|(?<![\d.,])10)$")


class _Line:
    """Characters of one paragraph; each knows its `w:t`, its place there and whether it is superscript."""

    def __init__(self):
        self.text = ""
        self.at: list[tuple[ET.Element | None, int, bool]] = []
        self.refs: list[tuple[int, str]] = []  # (position in `text`, Word footnote id)

    def add(self, chars: str, element: ET.Element | None = None, superscript: bool = False) -> None:
        self.text += chars
        self.at += [(element, i, superscript) for i in range(len(chars))]

    def numbers(self, skip: list[tuple[int, int]]) -> list[tuple[int, int]]:
        """Spans of superscript digits outside the `skip` spans."""
        mask = "".join(
            c if self.at[i][2] and c in "0123456789" and not any(a <= i < b for a, b in skip) else " "
            for i, c in enumerate(self.text))
        return [m.span() for m in _NUMBER.finditer(mask)]


class PrintedNumbers:
    """Find and remove the printed numbers of one document. `apply` edits the tree, `undo` puts it back."""

    def __init__(self, body: ET.Element | None, notes: ET.Element | None, styles: ET.Element | None):
        self.styles = {s.get(W + "styleId", ""): s for s in (styles.findall(W + "style") if styles is not None else [])}
        self.removed = self.kept = 0
        self.typed: set[str] = set()  # numbers of the typed "[n]" notes something was removed for
        self._edits: dict[ET.Element, dict[int, str]] = {}
        self._old: dict[ET.Element, str | None] = {}
        lines = self._lines(body) if body is not None else []
        if any(line.refs for line in lines):
            self._word_notes(lines, notes)
        else:
            self._typed_notes(lines)

    def apply(self) -> None:
        for element, changes in self._edits.items():
            self._old[element] = element.text
            element.text = "".join(changes.get(i, c) for i, c in enumerate(element.text or ""))

    def undo(self) -> None:
        for element, text in self._old.items():
            element.text = text
        self.kept, self.removed = self.kept + self.removed, 0

    def warnings(self) -> list[str]:
        counts = (("printed_note_number_removed", self.removed), ("printed_note_number_kept", self.kept))
        return [f"{code}:{count}" for code, count in counts if count]

    def _superscript(self, run: ET.Element) -> bool:
        """`w:vertAlign` of the run itself, else of its character style and the styles that one is based on."""
        align, style_id, seen = val(run, "rPr/vertAlign"), val(run, "rPr/rStyle"), set()
        while align is None and style_id in self.styles and style_id not in seen:
            seen.add(style_id)
            align = val(self.styles[style_id], "rPr/vertAlign")
            style_id = val(self.styles[style_id], "basedOn")
        return align == "superscript"

    def _lines(self, root: ET.Element) -> list[_Line]:
        """One `_Line` per paragraph, in the order the reader writes them."""
        lines: list[_Line] = []

        def walk(element: ET.Element, line: _Line | None, superscript: bool) -> None:
            for child in element:
                tag = child.tag
                if tag in SKIP:
                    continue
                if tag == W + "p":
                    lines.append(_Line())
                    walk(child, lines[-1], False)
                elif line is None:
                    walk(child, None, False)
                elif tag == W + "t":
                    line.add(child.text or "", child, superscript)
                elif tag == W + "footnoteReference":
                    line.refs.append((len(line.text), child.get(W + "id", "")))
                    line.add("\0")
                else:
                    if tag in _BREAKS:
                        line.add("\n")
                    walk(child, line, self._superscript(child) if tag == W + "r" else superscript)

        walk(root, None, False)
        return lines

    def _cut(self, line: _Line, span: tuple[int, int], instead: str = "") -> None:
        for i in range(*span):
            element, index, _ = line.at[i]
            self._edits.setdefault(element, {})[index] = instead if i == span[0] else ""
        self.removed += 1

    def _word_notes(self, lines: list[_Line], notes: ET.Element | None) -> None:
        """Proof: the note of an adjacent reference opens with the same superscript number."""
        openings: dict[str, tuple[_Line, tuple[int, int]]] = {}
        for note in notes.findall(W + "footnote") if notes is not None else []:
            line = next((line for line in self._lines(note) if line.text.strip()), None)
            if line:
                first = len(line.text) - len(line.text.lstrip())
                span = next((s for s in line.numbers([]) if s[0] == first), None)
                if span:
                    openings[note.get(W + "id", "")] = (line, span)
        proved: set[str] = set()
        for line in lines:
            for start, end in line.numbers([]):
                ids = [note_id for at, note_id in line.refs if at in (start - 1, end)]
                if not ids:
                    continue
                number = line.text[start:end]
                match = next((i for i in ids if i in openings and openings[i][0].text[slice(*openings[i][1])] == number), None)
                if match is None or _POWER_BASE.search(line.text[:start]):
                    self.kept += 1
                else:
                    self._cut(line, (start, end))
                    proved.add(match)
        for note_id in sorted(proved):
            self._cut(*openings[note_id])

    def _typed_notes(self, lines: list[_Line]) -> None:
        """Proof: the same number in an adjacent "[n]". In the closing block a note may also open with its superscript
        number alone, which then is written "[n]": it must be the next one and "[n]" must be referenced before."""
        opens: list[tuple[str, str]] = []  # per line: its text once cleaned, and the bare superscript number opening it
        for line in lines:
            marks = list(_TYPED.finditer(line.text))
            cut: set[int] = set()
            for start, end in line.numbers([m.span() for m in marks]):
                near = [m[1] for m in marks if m.start() == end or m.end() == start]
                if not near:
                    continue
                number = line.text[start:end]
                if number not in near or _POWER_BASE.search(line.text[:start]):
                    self.kept += 1
                else:
                    self._cut(line, (start, end))
                    self.typed.add(number)
                    cut.update(range(start, end))
            text = "".join(c for i, c in enumerate(line.text) if i not in cut)
            bare = next((line.text[:e] for s, e in line.numbers([m.span() for m in marks]) if s == 0 and 0 not in cut), "")
            opens.append((text, bare))
        first = [i for i, (text, _) in enumerate(opens) if re.match(r"\[1\](?!\d)", text)]
        if not first:
            return
        before = "\n".join(text for text, _ in opens[: first[-1]])
        expected = 2
        for line, (text, bare) in zip(lines[first[-1] + 1 :], opens[first[-1] + 1 :]):
            mark = f"[{expected}]"
            if text.startswith(mark):
                expected += 1
            elif bare == str(expected) and mark in before:
                self._cut(line, (0, len(bare)), mark)
                self.typed.add(bare)
                expected += 1
            elif bare and not line.text.startswith("[", len(bare)):  # "3[5]" is already counted above
                self.kept += 1
