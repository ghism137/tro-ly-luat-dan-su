"""Which `guides` lines a change reaches, and which decisions clear a part again (spec 002 FR-041, R12)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from intake.b4_guidance_refs import article_of
from intake.locators import contains, overlaps

from .v2_guidance_dates import Change, Unit
from .v2_validity_dates import target_of


def _same_article(a: str, b: str) -> bool:
    if a.startswith("d") and b.startswith("d"):
        return article_of(a) == article_of(b)
    return overlaps(a, b)


def guide_src(guide: Mapping) -> str | None:
    _, _, appendix = guide["source_doc_id"].partition("__pl")
    return f"pl{appendix}" if appendix else guide.get("source_locator")


def matches_guides(guide: Mapping, ch: Change, has_per_article: bool) -> bool:
    """`has_per_article`: the guiding text has lines of one place for this law, so its line for the whole document
    counts only when the law ends whole."""
    g_loc = guide.get("target_locator")
    if g_loc is None and (guide_src(guide) or "").startswith("d"):
        return True  # one Điều guides the whole law: a change anywhere in it reaches that Điều
    if ch.is_minor:
        if g_loc is None:
            return not has_per_article or ch.locator is None
        return ch.locator is None or _same_article(g_loc, ch.locator)
    if g_loc is None:
        return (ch.locator is None and ch.is_whole_end) if has_per_article else True
    if ch.locator is None:
        return ch.is_whole_end or ch.unplaced
    return _same_article(g_loc, ch.locator)


def _decision_covers(dec: Mapping, ch: Change, part: str | None, g_src: str | None) -> bool:
    if dec.get("partial"):
        return False
    res = dec.get("resolves") or {}
    if res.get("change") != ch.change_id or res.get("from") != ch.from_date:
        return False
    _, d_loc = target_of(dec)
    if d_loc is None:
        return True
    if part is None:
        return g_src is not None and contains(d_loc, g_src)
    return contains(d_loc, part)


def is_resolved(unaffected_by: Iterable[Mapping], g_src: str | None, unit: Unit, ch: Change,
                decs: list[Mapping]) -> bool:
    """`unaffected_by`, `g_src`: of the line that reaches the unit; empty and `None` when no line names the unit."""
    for entry in unaffected_by:
        res = entry["resolves"]
        if res["change"] == ch.change_id and res["from"] == ch.from_date:
            return True
    parts = (None,) if unit.locator is None else (unit.parts or (unit.locator.split("~", 1)[0],))
    return all(any(_decision_covers(dec, ch, part, g_src) for dec in decs) for part in parts)


def line_key(rel: Mapping) -> str:
    return (f"{rel['type']}|{rel['source_doc_id']}#{rel.get('source_locator') or ''}|"
            f"{rel['target_doc_id']}#{rel.get('target_locator') or ''}")
