"""B4: example paragraphs ("Ví dụ:", "Ví dụ 1:", "Thí dụ:") say nothing about the text itself (FR-016 ý 12)."""

from __future__ import annotations

import re

_EXAMPLE = re.compile(r"[ \t]*(?:ví\s+dụ|thí\s+dụ)(?:[ \t]+\d+)?[ \t]*:", re.I)
_BULLET = re.compile(r"[ \t]*[-–+•]\s")  # never "2." or "a)": those can be a real Khoản or điểm of the text


def example_ranges(text: str) -> list[tuple[int, int]]:
    """Character ranges of the example paragraphs: the line, and its bullets when the line ends with a colon."""
    out: list[tuple[int, int]] = []
    start, colon = 0, False
    for line in text.split("\n"):
        end = start + len(line)
        if _EXAMPLE.match(line):
            colon = line.rstrip().endswith(":")
            out.append((start, end))
        elif colon and _BULLET.match(line):
            out[-1] = (out[-1][0], end)
        else:
            colon = False
        start = end + 1
    return out


def in_example(ranges: list[tuple[int, int]], at: int) -> bool:
    return any(start <= at < end for start, end in ranges)
