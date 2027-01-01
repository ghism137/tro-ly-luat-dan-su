"""Which `guides` lines a change reaches, and which decisions clear a part again (spec 002 FR-041, R12)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from intake.b4_guidance_refs import article_of
from intake.locators import contains, depth, overlaps

from .v2_guidance_dates import Change, Unit, family_root
from .v2_validity_dates import day_after, target_of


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


def newer(unit: Unit, day: str) -> bool:
    """Do the records show a place of `unit` that starts on `day` or later? The text then does not wait as a whole
    (FR-041 item 2)."""
    return any(start >= day for _, start in unit.later)


def pointed_at(relations: Iterable[Mapping], root: str, metas: Mapping[str, Mapping], unit: Unit, day: str
               ) -> list[str]:
    """Places of the text `root` that `guides` lines of other texts point at, an appendix filed apart included, less
    those in a Điều or appendix that starts on `day` or later as a whole (a newer Khoản leaves the rest of its Điều):
    the only Điều known of a text that was not read, when what is below it is looked at Điều by Điều."""
    places = {position for r in relations if r["type"] == "guides" for doc_id, position in (target_of(r),)
              if position and family_root(doc_id, metas) == root}
    newer_wholes = [held for held, start in unit.later if start >= day and depth(held) == 1]
    return sorted(p for p in places if not any(contains(held, p) for held in newer_wholes))


def says_whole(doc_id: str, metas: Mapping[str, Mapping], units_by_doc: Mapping[str, list[Unit]]) -> bool:
    """May `doc_id` say that its text waits as a whole? Where consolidated texts are stored, the newest one with Điều
    does: the original holds no new wording of a rewritten Điều, only its end, so what is left of it looks like all
    of it (FR-041 item 2). An older consolidated text is behind in the same way."""
    root = family_root(doc_id, metas)
    merged = sorted(((meta.get("issued_date") or "", key) for key, meta in metas.items()
                     if meta.get("doc_type") != "phu_luc" and meta.get("is_consolidated")
                     and meta.get("consolidates") == root), reverse=True)
    newest = next((key for _, key in merged if any(unit.locator for unit in units_by_doc[key])), None)
    return newest in (None, doc_id)


def joint_end(waits: Mapping[str, Mapping[Unit, set[Change]]], units_by_doc: Mapping[str, list[Unit]],
              whole_from: Mapping[str, str], metas: Mapping[str, Mapping], changes: Iterable[Change]
              ) -> tuple[str, list[Change]] | None:
    """The earliest text all of whose parts still in force wait, each for a text that ended whole, though that was
    not seen in one step: several ended texts together, or a part that did not wait is gone by now. Its day is the
    first on which that is so (FR-041 item 2), and the changes returned are those of that day that a decision can
    name: the ones the parts wait for, else the ones that took the other part away.

    `waits`: part -> the changes it waits for; `whole_from`: texts already passed on whole, and since when."""
    found = []
    for doc_id, by_unit in waits.items():
        if not says_whole(doc_id, metas, units_by_doc):
            continue
        units = units_by_doc[doc_id]
        first = {unit: min(seen, key=change_order) for unit, seen in by_unit.items()}
        start = min(ch.from_date for ch in first.values())
        gone = {after for u in units if u.valid_to and (after := day_after(u.valid_to))}
        for day in sorted({ch.from_date for ch in first.values()} | {d for d in gone if d > start}):
            if whole_from.get(doc_id, "9999-12-31") <= day:
                break
            live = [u for u in units if u.valid_to is None or u.valid_to >= day]
            if not live or any(newer(u, day) for u in live) \
                    or not all(u in first and first[u].from_date <= day for u in live):
                continue
            because = [ch for ch in first.values() if ch.from_date == day] or _ending(
                family_root(doc_id, metas), day, units, changes)
            if because:  # else no change has that day: no decision could name what is listed
                last = min(because, key=change_order)
                if last.change_id is None:  # each text that expires that day is reported by its own B4
                    every = [ch for seen in by_unit.values() for ch in seen] + because
                    same = {ch.root_doc_id: ch for ch in sorted(every, key=change_order)
                            if ch.change_id is None and ch.from_date == day}
                    found.append((day, doc_id, [same[root] for root in sorted(same)]))
                else:
                    found.append((day, doc_id, [last]))
                break
    if not found:
        return None
    day, doc_id, because = min(found, key=lambda f: f[:2])
    return doc_id, [Change(family_root(doc_id, metas), None, ch.change_id, day, False, True, ch.root_change_id,
                           ch.root_doc_id, from_end=True, joint=True) for ch in because]


def _ending(root: str, day: str, units: list[Unit], changes: Iterable[Change]) -> list[Change]:
    """The changes of `root` from `day` that take away a part of the guiding text that expires the day before."""
    expired = [u.locator.split("~", 1)[0] for u in units
               if u.locator and u.valid_to and day_after(u.valid_to) == day]
    return [ch for ch in changes if ch.target_root == root and ch.from_date == day and not ch.is_minor
            and any(ch.locator is None or overlaps(ch.locator, loc) for loc in expired)]


def change_order(ch: Change) -> tuple[str, str, str]:
    return ch.from_date, ch.change_id or "", ch.root_doc_id


def matches_guides(guide: Mapping, ch: Change, has_per_article: bool) -> bool:
    """`has_per_article`: the guiding text has lines of one place for this law, so its line for the whole document
    counts only when the law ends whole."""
    g_loc = target_of(guide)[1]  # an appendix of the law filed apart is a place of it
    if g_loc is None and (guide_src(guide) or "").startswith(("d", "pl")):
        return True  # one Điều or appendix guides the whole law: a change anywhere in it reaches that part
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
    if dec.get("partial") or not _names_change(dec, ch):
        return False
    _, d_loc = target_of(dec)
    if d_loc is None:
        return True
    if part is None:
        return g_src is not None and contains(d_loc, g_src)
    return contains(d_loc, part)


def _names_change(entry: Mapping, ch: Change) -> bool:
    res = entry.get("resolves") or {}
    return res.get("change") == ch.change_id and res.get("from") == ch.from_date


def released_places(ch: Change, decs: Iterable[Mapping], lines: Iterable[Mapping]) -> set[str]:
    """Places of a guiding text that a decision, or the `unaffected_by` of its line, clears of a text that ended
    whole: all that can be taken off a guiding text that was not read (FR-041 item 3)."""
    if not ch.is_whole_end:
        return set()
    out = {loc for dec in decs if not dec.get("partial") and _names_change(dec, ch) and (loc := target_of(dec)[1])}
    return out | {src for line in lines if (src := guide_src(line))
                  and any(_names_change(entry, ch) for entry in line.get("unaffected_by") or ())}


def is_resolved(unaffected_by: Iterable[Mapping], g_src: str | None, unit: Unit, ch: Change,
                decs: list[Mapping]) -> bool:
    """`unaffected_by`, `g_src`: of the line that reaches the unit; empty and `None` when no line names the unit.

    A text that was not read is one unit: when the guided text ends whole, what is said of one of its places leaves
    the others waiting (`released_places` takes that place off what is passed on)."""
    if unit.locator is None and ch.is_whole_end and g_src is not None:
        unaffected_by, g_src = (), None
    if any(_names_change(entry, ch) for entry in unaffected_by):
        return True
    parts = (None,) if unit.locator is None else (unit.parts or (unit.locator.split("~", 1)[0],))
    return all(any(_decision_covers(dec, ch, part, g_src) for dec in decs) for part in parts)


def line_key(rel: Mapping) -> str:
    return (f"{rel['type']}|{rel['source_doc_id']}#{rel.get('source_locator') or ''}|"
            f"{rel['target_doc_id']}#{rel.get('target_locator') or ''}")
