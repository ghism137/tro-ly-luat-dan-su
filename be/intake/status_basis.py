"""What a `status` conclusion rests on, and the conclusion itself (spec 002 research R19; FR-026, FR-027).

`intake.status_rules` applies the table; here are only the values it takes and gives.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from intake.html_text import SourcePage

IN_FORCE = "con_hieu_luc"
PARTLY = "het_hieu_luc_mot_phan"
EXPIRED = "het_hieu_luc_toan_bo"
NOT_YET = "chua_co_hieu_luc"
UNKNOWN = "chua_xac_dinh"


@dataclass(frozen=True)
class Basis:
    """One piece of evidence; `method`, `quote`, `evidence_file` are those of `provenance` (spec 001 FR-014)."""

    kind: str  # "relation", "reschedule", "valid_from", "valid_to", "effective_exception" or "source_page"
    method: str | None = None
    quote: str | None = None
    evidence_file: str | None = None
    source_doc_id: str | None = None
    proof: Mapping | None = None  # the provenance it was taken from, when that is stored as it is

    def provenance(self) -> dict:
        if self.proof:
            return dict(self.proof)
        return {"method": self.method, "evidence": self.quote, "evidence_file": self.evidence_file}


@dataclass(frozen=True)
class StatusResult:
    """`status` is the conclusion (`None`: none reached); `effective_status` falls back to the catalog value.

    `basis` holds the evidence of the conclusion, or the pieces that disagree when `conflict`. `valid_to` is filled
    only for `het_hieu_luc_toan_bo`; `valid_to_missing` then means B4 reports `missing_required` as `block`.
    """

    status: str | None
    effective_status: str
    status_as_of: str
    basis: tuple[Basis, ...] = ()
    conflict: bool = False
    reason: str = ""
    valid_to: str | None = None
    valid_to_basis: Basis | None = None
    valid_to_missing: bool = False


def relation_basis(relation: Mapping) -> Basis:
    proof = relation["provenance"]
    kind = "reschedule" if relation["type"] == "reschedules" else "relation"
    if not proof.get("evidence_file"):  # recorded from a link a person opened (FR-014)
        return Basis(kind, proof["method"], proof.get("evidence"), proof.get("source_url"),
                     relation["source_doc_id"], proof)
    return Basis(kind, "file_text", proof["evidence"], proof["evidence_file"], relation["source_doc_id"])


def quotes(proof: Mapping, relation: Mapping) -> bool:
    """Is `proof`, a stored `provenance` entry, the quote of `relation`: the one it was copied from?"""
    taken = relation_basis(relation).provenance()
    return all(proof.get(name) == taken.get(name) for name in ("evidence", "evidence_file", "source_url"))


def combine_pages(conclude: Callable[..., StatusResult], pages: Mapping[str, SourcePage],
                  catalog_status: str) -> StatusResult:
    """One conclusion from `conclude(page name)` over every saved page; pages that disagree give none."""
    results = [conclude(name) for name in sorted(pages)] or [conclude()]
    clashes = [r for r in results if r.conflict]
    reached = [r for r in results if r.status is not None]
    if clashes:
        return clashes[0]
    if len({(r.status, r.valid_to) for r in reached}) > 1:
        return StatusResult(None, catalog_status or UNKNOWN, results[0].status_as_of, conflict=True,
                            reason="Các bản lưu trang nguồn ghi tình trạng khác nhau")
    return reached[0] if reached else results[0]
