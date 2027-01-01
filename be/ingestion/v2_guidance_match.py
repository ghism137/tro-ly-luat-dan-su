"""Which `guides` lines a change reaches, and which decisions clear a part again (spec 002 FR-041, R12)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from intake.b4_guidance_refs import article_of
from intake.locators import contains, overlaps

from .v2_guidance_dates import Change, Unit, family_root
from .v2_validity_dates import target_of


def _same_article(a: str, b: str) -> bool:
    if a.startswith("d") and b.startswith("d"):
        return article_of(a) == article_of(b)
    return overlaps(a, b)


def guide_src(guide: Mapping) -> str | None:
    _, _, appendix = guide["source_doc_id"].partition("__pl")
    return f"pl{appendix}" if appendix else guide.get("source_locator")


def only_elsewhere(units: Iterable[Unit], here: list[str], elsewhere: list[str]) -> set[Unit]:
    """Units of a Điều (or appendix) whose `guides` lines all go to other texts: the end of this one does not list
    them (FR-041 item 2). `here`, `elsewhere`: places of the guiding text that have a line to it, or to others."""
    out = set()
    for unit in units:
        if unit.locator is None:
            continue
        article = article_of(unit.locator.split("~", 1)[0])
        if any(overlaps(p, article) for p in elsewhere) and not any(overlaps(p, article) for p in here):
            out.add(unit)
    return out


def joint_end(waits: Mapping[str, Mapping[Unit, Change]], units_by_doc: Mapping[str, list[Unit]],
              whole_from: Mapping[str, str], metas: Mapping[str, Mapping]) -> tuple[str, Change] | None:
    """The earliest text all of whose parts wait, each for a text that ended whole, though no single ended text
    makes all of them wait. Its day is the first on which every part waits (FR-041 item 2).

    `waits`: part -> the earliest change it waits for; `whole_from`: texts already passed on whole, and since when."""
    found = []
    for doc_id, by_unit in waits.items():
        for day in sorted({ch.from_date for ch in by_unit.values()}):
            if whole_from.get(doc_id, "9999-12-31") <= day:
                break
            live = [u for u in units_by_doc[doc_id] if u.valid_to is None or u.valid_to >= day]
            if all(u in by_unit and by_unit[u].from_date <= day for u in live):
                last = min((ch for ch in by_unit.values() if ch.from_date == day), key=change_order)
                found.append((day, doc_id, last))
                break
    if not found:
        return None
    day, doc_id, last = min(found, key=lambda f: f[:2])
    return doc_id, Change(family_root(doc_id, metas), None, last.change_id, day, False, True, last.root_change_id,
                          last.root_doc_id, from_end=True, joint=True)


def change_order(ch: Change) -> tuple[str, str, str]:
    return ch.from_date, ch.change_id or "", ch.root_doc_id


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
