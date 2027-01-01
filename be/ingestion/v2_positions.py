"""Which units of one document a position names (spec 002 research R12, R14).

    places = Positions(nodes)
    places.named("d2k1-k2")   the Khoản of the range
    places.unit("d2k1pa")     "d2k1": where a relation aimed there is applied
    places.marked("d2k1pa", touched)   the chunks that carry a label of that point

The index is built once and every answer is remembered: `v2_validity` asks for the same positions again and again.
"""

from __future__ import annotations

from collections.abc import Callable

from intake.locators import clause_of, contains, depth


class Positions:
    def __init__(self, nodes: list[dict]):
        self.index = _index(nodes)
        self._named: dict[str, list[dict]] = {}
        self._units: dict[str, str] = {}

    def named(self, position: str) -> list[dict]:
        """Units of the document a position names, at its own level (the clauses of a range, not the points in them)."""
        if position not in self._named:
            level = depth(position)
            self._named[position] = [node for loc, node in self.index.items()
                                     if depth(loc) == level and contains(position, loc)]
        return self._named[position]

    def unit(self, position: str) -> str:
        """The unit a relation is applied to: the Khoản, or the Điều when it has no Khoản (R12)."""
        if position not in self._units:
            self._units[position] = self._unit(position)
        return self._units[position]

    def marked(self, position: str, touched: Callable[[list[dict]], list[int]]) -> list[int]:
        """Chunks that carry the label of a suspension or exception at `position` (R12). A point marks only the
        chunks holding it; when none can be told, every chunk of its unit does: better a label too many than one lost.
        `touched`: the chunks of the given units."""
        if position.startswith("d") and clause_of(position) != position:
            if hit := touched(self.named(position)):
                return hit
        return touched(self.named(self.unit(position)))

    def _unit(self, position: str) -> str:
        unit = clause_of(position)
        for loc, node in self.index.items():
            if node["level"] == "dieu" and contains(loc, unit):
                return unit if any(kid["level"] == "khoan" for kid in node.get("children") or []) else loc
        return unit


def _index(nodes: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for node in nodes:
        if node["level"] != "mo-dau":
            out[node["locator"]] = node
            out.update(_index(node.get("children") or []))
    return out
