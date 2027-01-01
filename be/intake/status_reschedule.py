"""Helper for applying `reschedules` and `effective_exceptions.valid_to` in `intake.status_rules` (FR-031, FR-036)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Collection, Iterable, Mapping


def has_own_end(meta: Mapping, provenance: Mapping, file_name: str) -> bool:
    """`valid_to` is a day the text states or a person set, not one an earlier status step took from a relation."""
    proof = provenance.get("valid_to") or {}
    return meta.get("valid_to") is not None and proof.get("evidence_file") in (None, file_name)


def own_dates(meta: Mapping, provenance: Mapping, file_name: str) -> dict:
    """The dates of the text itself, as arguments of `conclude_status`. A derived `valid_to` is left out: it would
    outlive the relation it came from."""
    own_end = has_own_end(meta, provenance, file_name)
    return {
        "valid_from": meta.get("valid_from"), "valid_from_provenance": provenance.get("valid_from"),
        "valid_to": meta["valid_to"] if own_end else None,
        "valid_to_provenance": provenance.get("valid_to") if own_end else None,
        "effective_exceptions": meta.get("effective_exceptions") or (),
    }


def keeps_own_end(meta: Mapping, provenance: Mapping, file_name: str, result) -> bool:
    """A rescheduled text keeps the day it states (spec 001 FR-036); the new day stays in the relation."""
    end = result.valid_to_basis
    return bool(end and end.kind == "reschedule" and has_own_end(meta, provenance, file_name))


def _real_days(row: Mapping) -> bool:
    days = [row.get(name) for name in ("effective_from", "new_valid_from", "new_valid_to")]
    try:
        return bool(days[0] and any(days[1:]) and [dt.date.fromisoformat(day) for day in days if day])
    except ValueError:
        return False


def with_reviewed(relations: Iterable[Mapping], added: Iterable[Mapping], dropped: Collection[str]) -> tuple:
    """Stored relations as this review leaves them, for the status step: it runs before the added rows are checked,
    and one that turns out wrong refuses the whole approval."""
    return (*(r for r in relations if r["relation_id"] not in dropped),
            *(r for r in added if r["type"] == "reschedules" and _real_days(r)))


def _resched_conflict(items: Iterable[Mapping], key_fn, relation_basis: Callable) -> list | None:
    grouped: dict[tuple, list[Mapping]] = {}
    for item in items:
        grouped.setdefault(key_fn(item), []).append(item)
    for group in grouped.values():
        starts = {r["new_valid_from"] for r in group if r.get("new_valid_from") is not None}
        ends = {r["new_valid_to"] for r in group if r.get("new_valid_to") is not None}
        if len(starts) > 1 or len(ends) > 1:
            return [relation_basis(r) for r in group]
    return None


def collect_part_ends(effective_exceptions: Iterable[Mapping], basis_cls) -> dict[str, tuple[str, object]]:
    """Map each locator with an explicit `valid_to` in `effective_exceptions` to `(valid_to, Basis)`."""
    part_ends: dict[str, tuple[str, object]] = {}
    for entry in effective_exceptions:
        if (v_to := entry.get("valid_to")) is not None:
            dt.date.fromisoformat(v_to)
            proof = entry.get("provenance") or {}
            basis = basis_cls("effective_exception", proof.get("method"), proof.get("evidence"),
                              proof.get("evidence_file"), proof=proof)
            for loc in entry.get("locators") or ():
                part_ends[loc] = (v_to, basis)
    return part_ends


def apply_reschedules(
    reschedules: list[Mapping], valid_from: str | None, vf_basis,
    valid_to: str | None, vt_basis, part_ends: dict[str, tuple[str, object]],
    *, day_fn: Callable[[str], dt.date], relation_basis: Callable,
) -> tuple[str | None, object, str | None, object, list | None]:
    """Apply `reschedules` before R19 rows; later `effective_from` wins, same-day differences conflict."""
    for rel in reschedules:
        nvf, nvt = rel.get("new_valid_from"), rel.get("new_valid_to")
        if nvf is None and nvt is None:
            raise ValueError("status: quan hệ reschedules phải có new_valid_from hoặc new_valid_to")
        for day in (nvf, nvt):
            if day is not None:
                day_fn(day)
    whole = [r for r in reschedules if not r.get("target_locator") and "__pl" not in r["target_doc_id"]]
    parts = [r for r in reschedules if r.get("target_locator") or "__pl" in r["target_doc_id"]]
    if conflict := (
        _resched_conflict(whole, lambda r: (r["effective_from"],), relation_basis)
        or _resched_conflict(parts, lambda r: (r.get("target_locator") or r["target_doc_id"],
                                               r["effective_from"]), relation_basis)
    ):
        return valid_from, vf_basis, valid_to, vt_basis, conflict
    for rel in whole:
        proof = relation_basis(rel)
        if rel.get("new_valid_from") is not None:
            valid_from, vf_basis = rel["new_valid_from"], proof
        if rel.get("new_valid_to") is not None:
            valid_to, vt_basis = rel["new_valid_to"], proof
    for rel in parts:
        if rel.get("new_valid_to") is not None:
            part_ends[rel.get("target_locator") or rel["target_doc_id"]] = (
                rel["new_valid_to"], relation_basis(rel)
            )
    return valid_from, vf_basis, valid_to, vt_basis, None
