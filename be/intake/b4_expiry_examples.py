"""B4: example paragraphs ("Ví dụ:", "Ví dụ 1:", "Thí dụ:") say nothing about the text itself (FR-016 ý 12)."""

from __future__ import annotations

import re

# The label may stand behind the number of a Khoản, the letter of a điểm or a dash.
_EXAMPLE = re.compile(r"[ \t]*(?:(?P<mark>\d+(?:\.\d+)*[.)]|[a-zđ]\)|[-–+•])[ \t]+)?"
                      r"(?:ví\s+dụ|thí\s+dụ)(?:[ \t]+\d+)?[ \t]*:", re.I)
# A label after a sentence of the same line: the example is the sentence it opens, what follows is read again.
_INLINE = re.compile(r"(?<=[.!?])[ \t]+\(?(?:ví\s+dụ|thí\s+dụ)(?:[ \t]+\d+)?[ \t]*:", re.I)
_NEXT = re.compile(r"(?<=[.!?])[ \t]+(?=(\S))")
_BRACKETED = re.compile(r"\(\s*(?:ví\s+dụ|thí\s+dụ)(?!\w)(?:[^()\n]|\([^()\n]*\))*\)", re.I)
_BULLET = re.compile(r"[ \t]*([-–+•])\s")  # never "2." or "a)": those can be a real Khoản or điểm of the text
# A line that opens a unit of the text, whatever stands above it.
_UNIT_LINE = re.compile(r"[ \t]*(?:\d+(?:\.\d+)*[.)]|[a-zđ]\)|(?:Điều|Chương|Mục|Phụ\s+lục)[ \t]+[\dIVX])", re.I)


def _sentence_end(line: str, at: int) -> int:
    """Where the sentence going on at `at` ends, cut as `b4_repeal` cuts sentences."""
    return next((m.start() for m in _NEXT.finditer(line, at)
                 if m.start() > at and (m[1].isupper() or m[1] in "§(")), len(line))


def example_ranges(text: str) -> list[tuple[int, int]]:
    """Character ranges of the examples. An example is one sentence: what follows it on its line is read. With it go
    the line right below a label that stands alone, and the bullets of one that ends its line with a colon. A numbered
    or lettered line after those is read again, and so is a bullet like the one the label stands behind: it may be the
    next item."""
    out: list[tuple[int, int]] = []
    start, colon, bare, mark = 0, False, False, None
    for line in text.split("\n"):
        end = start + len(line)
        found, bullet = _EXAMPLE.match(line), _BULLET.match(line)
        sibling = bullet is not None and bullet[1] == mark
        stop = _sentence_end(line, found.end()) if found else 0
        if found and stop == len(line):
            colon = line.rstrip().endswith(":")
            bare, mark = not line[found.end():].strip(), found["mark"]
            out.append((start, end))
        elif not found and bare and not line.strip():
            pass  # the sentence is still to come
        elif not found and ((colon and bullet and not sibling)
                            or (bare and not sibling and not _UNIT_LINE.match(line))):
            out[-1] = (out[-1][0], end)
            colon = colon if bullet else line.rstrip().endswith(":")
            bare = False
        else:
            colon = bare = False
            if found:
                out.append((start, start + stop))
            for label in _INLINE.finditer(line):
                stop = _sentence_end(line, label.end())
                out.append((start + label.start(), start + stop))
                if stop == len(line):  # it may go on below, like a label that opens its line
                    colon = line.rstrip().endswith(":")
                    bare, mark = not line[label.end():].strip(), None
        start = end + 1
    return out


def one_sentence_ranges(text: str) -> list[tuple[int, int]]:
    """`example_ranges`, narrowed for the scan of `b4_expiry_unread`: under a label alone on its line only the first
    sentence is the example, and "(ví dụ: …)" inside a sentence is one too."""
    out = []
    for start, end in example_ranges(text):
        first, *below = text[start:end].split("\n")
        found = _EXAMPLE.match(first)
        if found and not first[found.end():].strip():
            at = start + len(first) + 1
            for line in below:
                if line.strip():
                    end = at + _sentence_end(line, 0)
                    break
                at += len(line) + 1
        out.append((start, end))
    return out + [found.span() for found in _BRACKETED.finditer(text)]


def in_example(ranges: list[tuple[int, int]], at: int) -> bool:
    return any(start <= at < end for start, end in ranges)
