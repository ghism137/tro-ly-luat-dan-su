"""Helpers for locating own-document parts in expiry clauses and colon lists (FR-016 ý 12)."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from intake.b4_merge import walk
from intake.b4_repeal_text import KEPT, parts_of
from intake.cross_refs_text import RANGE, Atom
from intake.evidence import _ANY_NUMBER
from intake.ids import locator


def colon_expiry_lead(lead: str, ended_re: re.Pattern[str], except_re: re.Pattern[str], paper_fn) -> bool:
    """True when `lead` ends with `:` and states expiry (not a permit/contract, and not ending in `, trừ …:`)."""
    if not lead.rstrip(" §”\"").endswith(":"):
        return False
    ended = list(ended_re.finditer(lead))
    if not ended or any(paper_fn(lead[:m.start()]) for m in ended):
        return False
    excepts = list(except_re.finditer(lead))
    return not (excepts and excepts[-1].start() > ended[-1].end())


def here_locators(chains: Iterable[list[Atom]], span: tuple[int, int], masked: str, nodes: list[dict]) -> set[str]:
    """Locators of the "Khoản này", "Điều này" places of the sentence at `span`: the Điều and Khoản that hold it say
    which. A range, or a place the position does not settle, gives none (the caller reports it as not placed)."""
    text = masked[span[0]:span[1]]
    at = span[0] + len(text) - len(text.lstrip())
    held = {n["level"]: n["label"] for n in walk(nodes) if n["char_start"] <= at < n["char_end"]}
    out: set[str] = set()
    for atoms in chains:
        parents = {a.parent for a in atoms}
        for number, leaf in enumerate(atoms):
            path, node = {}, None if number in parents else number
            while node is not None:
                path[atoms[node].level] = atoms[node].value
                node = atoms[node].parent
            if None not in path.values() or RANGE in path.values() or path.get(3) is not None or "dieu" not in held:
                continue
            clause, point = path.get(2), path.get(1)
            if 2 in path and clause is None and not (clause := held.get("khoan")):
                continue
            if 1 in path and point is None:  # "Điểm này": the điểm holding the sentence, never the Điều or Khoản
                if not (point := held.get("diem")):
                    continue
                clause = clause or held.get("khoan")
            try:
                out.add(locator(article=held["dieu"].removeprefix("Điều "), clause=clause, point=point))
            except ValueError:
                continue
    return out


def own_part_locators(flat: str, own: Collection, ended_re: re.Pattern[str], mentions_fn, subject_fn, *,
                      leads: Collection[str] = (), except_re: re.Pattern[str] | None = None,
                      paper_fn=None, has_doc_or_paper=None) -> set[str]:
    """Return locators of parts of `own` whose expiry is stated in `flat` or inherited from `leads`."""
    out: set[str] = set()
    for clause in flat.split(";"):
        for verb in ended_re.finditer(clause):
            before, since = clause[:verb.start()], 0
            for s, e in sorted(mentions_fn(before, own)):
                if subject_fn(before, s, e, verb[0]) == "part":  # its places stand after the name before it
                    out |= {loc for loc in parts_of(before[since:s]) if loc != "?"}
                since = e
    if not ended_re.search(flat) and not KEPT.search(flat) and except_re and paper_fn:
        matching_leads = [l for l in leads if colon_expiry_lead(l, ended_re, except_re, paper_fn)]
        if matching_leads:
            lead_self = any(any(mentions_fn(l, own)) for l in matching_leads)
            for clause in flat.split(";"):
                mentions = list(mentions_fn(clause, own))
                for s, e in mentions:
                    if subject_fn(clause, s, e) == "part":
                        out |= {loc for loc in parts_of(clause[:s]) if loc != "?"}
                if (not mentions and lead_self and has_doc_or_paper and not has_doc_or_paper(clause)
                        and not _ANY_NUMBER.search(clause)):
                    out |= {loc for loc in parts_of(clause) if loc != "?"}
    return out
