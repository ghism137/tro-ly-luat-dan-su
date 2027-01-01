"""Reviewer decisions whose change now takes effect on another day (spec 002 FR-041 item 3).

    on_original(relations, metas)             -> decisions on a consolidated text read as on the text it consolidates
    lapsed_decisions(metas, relations, moved) -> {relation_id: the `reschedules` behind the new day, or None}
    notes(metas, relations, lapsed)           -> {relation_id: (old day, new day, texts with no record)} to report
    retire(metas, relations, lapsed) -> (metas, relations) as they count from now on

A decision (`ends_guidance`, `continues`) resolves one change on one day. When that change has moved, it no longer
ends or keeps anything: its part waits again from the new day. `retire` turns such a row into type `lapsed` (its type
before in `was`), which no date or list step reads, and takes from a meta the `valid_to` copied from it. The
`status` step alone reads those rows, to take back the label it had drawn from them (R19). `unaffected_by` needs
nothing: it is matched on the day.

A decision with `change` null resolved the day a guided text expired by itself. It stops acting when a
`reschedules` or a lapsed `continues` took that day away, or when no guided text expires on it any more and every
guided text has a record in the store; with a record missing it stays, and a person is told (FR-041 item 3).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping
from datetime import date, timedelta

from intake.status_basis import quotes

from .v2_validity_dates import family_root, reschedules_on, target_of

LAPSED = "lapsed"
CODE = "decision_lapsed"  # the warning of B4 and of the IngestReport (data-model §4, §9)
DECISIONS = ("ends_guidance", "continues")
_CHANGE = ("amends", "repeals", "replaces", "ends_guidance")


def _shift(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def on_original(relations: Iterable[Mapping], metas: Mapping[str, Mapping]) -> list[Mapping]:
    """A decision recorded on a consolidated text counts for its whole family: read as one on the text it
    consolidates, so it sets the end days, the waiting list and the `status` of both (FR-041 item 3). A copy:
    `relations.jsonl` keeps the row as written."""
    out = []
    for rel in relations:
        if rel.get("type") in DECISIONS:
            base, mark, appendix = rel["target_doc_id"].partition("__pl")
            if (root := family_root(base, metas)) != base:
                rel = {**rel, "target_doc_id": root + mark + appendix}
        out.append(rel)
    return out


def dates_record(rel: Mapping, meta: Mapping, metas: Mapping[str, Mapping]) -> bool:
    """`rel` acts on all that the record `meta` holds: its text or the one it consolidates; for an appendix filed
    apart, that appendix or the whole text of its parent, whose days it takes."""
    doc_id, position = target_of(rel)
    if parent := meta.get("parent_doc_id"):
        family = {parent, metas.get(parent, {}).get("consolidates")}
        return doc_id in family and position in (None, f"pl{meta['doc_id'].partition('__pl')[2]}")
    return position is None and doc_id in (meta.get("doc_id"), meta.get("consolidates"))


def guided_texts(doc_id: str, metas: Mapping[str, Mapping], relations: Iterable[Mapping]) -> set[str]:
    """Texts that `doc_id` guides, directly or through the texts it guides (family roots)."""
    roots: set[str] = set()
    frontier = [family_root(doc_id, metas)]
    seen = set(frontier)
    relations = list(relations)
    while frontier:
        cur = frontier.pop()
        for rel in relations:
            if rel.get("type") == "guides" and family_root(rel["source_doc_id"], metas) == cur:
                target = family_root(rel["target_doc_id"], metas)
                roots.add(target)
                if target not in seen:
                    seen.add(target)
                    frontier.append(target)
    return roots


def _expiry_days(meta: Mapping, reschedules: list[Mapping]) -> tuple[set[str], set[str]]:
    """(days on which `meta` or a part of it expires by itself as things stand, days it was ever said to)."""
    ends = {None: meta.get("valid_to")}
    for entry in meta.get("effective_exceptions") or ():
        if entry.get("valid_to"):
            ends.update({loc: entry["valid_to"] for loc in entry.get("locators") or ()})
    said = {day for day in ends.values() if day}
    for rel in sorted(reschedules_on(meta, reschedules), key=lambda r: (r["effective_from"], r.get("relation_id", ""))):
        if day := rel.get("new_valid_to"):
            ends[target_of(rel)[1]] = day
            said.add(day)
    return {_shift(day, 1) for day in ends.values() if day}, {_shift(day, 1) for day in said}


def _self_expiry(rel: Mapping, metas: Mapping[str, Mapping], relations: list[Mapping],
                 lapsed: Collection[str]) -> tuple[bool, set[str], list[str]]:
    """`change` null: `(the decision no longer acts, the days guided texts expire now, guided texts with no record
    when the day it resolved is none of those)`. The `continues` in `lapsed` give no last day any more."""
    day = rel["resolves"]["from"]
    reschedules = [r for r in relations if r["type"] == "reschedules"]
    dead = [r for r in relations if r.get("relation_id") in lapsed]
    guided = guided_texts(target_of(rel)[0], metas, relations)
    now: set[str] = set()
    before: set[str] = set()
    for doc_id, meta in metas.items():  # the record of a text and those of its consolidated texts state its days
        if meta.get("doc_type") != "phu_luc" and family_root(doc_id, metas) in guided:
            before |= _expiry_days(meta, reschedules)[1]
            now |= _expiry_days(_copied_end(meta, dead, metas), reschedules)[0]
    for other in relations:
        if other["type"] == "continues" and other.get("effective_to") \
                and family_root(target_of(other)[0], metas) in guided:
            expired = _shift(other["effective_to"], 1)
            before.add(expired)
            if other.get("relation_id") not in lapsed:
                now.add(expired)
    if day in now:
        return False, now, []
    records = {family_root(doc_id, metas) for doc_id, meta in metas.items() if meta.get("doc_type") != "phu_luc"}
    missing = sorted(guided - records)
    return day in before or bool(guided) and not missing, now, missing


def lapsed_decisions(metas: Mapping[str, Mapping], relations: list[Mapping], moved: Mapping[str, Mapping]
                     ) -> dict[str, Mapping | None]:
    """`relations` on the days `moved` gives them."""
    by_id = {r["relation_id"]: r for r in relations if r.get("relation_id")}
    decisions = [r for r in by_id.values() if r["type"] in DECISIONS and r.get("resolves")]
    out: dict[str, Mapping | None] = {}
    grown = True
    while grown:  # a decision on a lapsed `ends_guidance`, or on the end a lapsed `continues` gave, lapses with it
        grown = False
        for rel in sorted(decisions, key=lambda r: r["relation_id"]):
            if rel["relation_id"] in out:
                continue
            change, day = rel["resolves"]["change"], rel["resolves"]["from"]
            if change is None:
                gone, why = _self_expiry(rel, metas, relations, out)[0], None
            else:
                hit = by_id.get(change)
                gone = bool(hit) and (change in out or (hit["type"] in _CHANGE and hit.get("effective_from") != day))
                why = out.get(change) or moved.get(change)
            if gone:
                out[rel["relation_id"]] = why
                grown = True
    return out


def notes(metas: Mapping[str, Mapping], relations: list[Mapping], lapsed: Mapping[str, object]
          ) -> dict[str, tuple[str, str, list[str]]]:
    """The decisions to report: those of `lapsed`, and those kept only because a guided text has no record. The new
    day is empty when the change has no day left. `relations` and `metas` as given to `lapsed_decisions`."""
    by_id = {r["relation_id"]: r for r in relations if r.get("relation_id")}
    out = {}
    for rid, rel in sorted(by_id.items()):
        if rel["type"] not in DECISIONS or not rel.get("resolves"):
            continue
        change, day = rel["resolves"]["change"], rel["resolves"]["from"]
        if change is None:
            _, now, missing = _self_expiry(rel, metas, relations, lapsed)
            if rid in lapsed or missing:
                out[rid] = (day, ", ".join(sorted(now)), [] if rid in lapsed else missing)
        elif rid in lapsed:
            hit = by_id[change]
            moved_to = hit.get("effective_from") if change not in lapsed and hit["type"] in _CHANGE else None
            out[rid] = (day, moved_to or "", [])
    return out


def detail_of(relation_id: str, old: str, new: str, missing: list[str]) -> str:
    """The words of one entry of `notes`."""
    days = f"ngày cũ {old}, ngày mới {new or '(trống: thay đổi không còn ngày nào)'}"
    if missing:
        return (f"Quyết định {relation_id} chưa đối chiếu được: {days}; thiếu bản ghi của {', '.join(missing)} trong "
                "kho, quyết định vẫn giữ")
    return f"Quyết định {relation_id} không còn hiệu lực: {days}"


def _copied_end(meta: Mapping, ended: list[Mapping], metas: Mapping[str, Mapping]) -> Mapping:
    proof = (meta.get("provenance") or {}).get("valid_to")
    if not meta.get("valid_to") or not proof:
        return meta
    for rel in ended:
        if not dates_record(rel, meta, metas):
            continue
        last = _shift(rel["effective_from"], -1) if rel["type"] == "ends_guidance" else rel.get("effective_to")
        if meta["valid_to"] == last and quotes(proof, rel):
            return {**meta, "valid_to": None,
                    "provenance": {k: v for k, v in meta["provenance"].items() if k != "valid_to"}}
    return meta


def retire(metas: Mapping[str, Mapping], relations: list[dict], lapsed: Mapping[str, object]
           ) -> tuple[dict[str, Mapping], list[dict]]:
    ended = [r for r in relations if r.get("relation_id") in lapsed]
    out = [{**r, "type": LAPSED, "was": r["type"]} if r.get("relation_id") in lapsed else r for r in relations]
    return {doc_id: _copied_end(meta, ended, metas) for doc_id, meta in metas.items()}, out
