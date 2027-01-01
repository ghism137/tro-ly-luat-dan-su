"""The sentences of a text and where each stands, for the checks of FR-016 ý 12."""

from __future__ import annotations

from intake.b4_merge import walk
from intake.b4_repeal import outline


def sentences(masked: str, nodes: list[dict]):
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


def flat(masked: str, span: tuple[int, int]) -> str:
    return " ".join(masked[span[0]:span[1]].split())


def words(text: str, spans) -> str:
    return " ".join(" ".join(text[a:b] for a, b in sorted(spans)).split())


def place(at: int, nodes: list[dict]) -> str:
    inside = [n for n in walk(nodes) if n["char_start"] <= at < n["char_end"]]
    return min(inside, key=lambda n: n["char_end"] - n["char_start"])["locator"] if inside else "van-ban"


def introduces(sentence: str) -> bool:
    return sentence.rstrip(" §”\"").endswith((":", "như sau."))
