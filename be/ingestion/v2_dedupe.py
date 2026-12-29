"""Remove text repeated within one document family (spec 002 T034, T077; FR-007, SC-001, data-model §6, §12). Pure.

    dedupe(chunks, metas)     -> DedupeResult
    duplicate_files(metas)    -> {doc_id: reason} of documents whose file another document already brought

`metas` are the manifest records in manifest order. Chunks of an appendix file carry the `doc_id` of the parent, so
they belong to the parent document.

Only chunks of two different documents in the same family with the same `content_hash` are compared: one document is
`consolidates` of the other, or both share a non-empty `consolidates`. A chunk goes when a chunk that stays, of another
document in the same family, is valid during its whole period; with equal periods the older `issued_date` goes, then the
later manifest line. Periods that only partly overlap keep both. Repeats inside one document and across unrelated
families all stay; cross-family groups are counted in `cross_family_groups`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

_NO_END = "9999-99-99"  # `valid_to = null`: sorts after every ISO date


@dataclass
class Dropped:
    chunk_id: str
    kept_chunk_id: str


@dataclass
class DedupeResult:
    chunks: list[dict] = field(default_factory=list)  # input order; a chunk that gains tags is a copy
    dropped: list[Dropped] = field(default_factory=list)  # by chunk_id
    repeated: list[list[str]] = field(default_factory=list)  # chunk_ids of equal text in one document, all kept
    cross_family_groups: int = 0  # content_hash groups shared across unrelated document families, all kept


def dedupe(chunks: list[dict], metas: Iterable[dict]) -> DedupeResult:
    """Raises `ValueError` on a repeated `chunk_id`, a repeated manifest `doc_id` or a chunk without a manifest line."""
    ranks, families = _ranks_and_families(metas)
    groups: dict[str, list[dict]] = {}
    seen: set[str] = set()
    for chunk in chunks:
        if chunk["chunk_id"] in seen:
            raise ValueError(f"chunk_id trùng: {chunk['chunk_id']}")
        if chunk["doc_id"] not in ranks:
            raise ValueError(f"chunk {chunk['chunk_id']}: doc_id {chunk['doc_id']} không có trong manifest")
        seen.add(chunk["chunk_id"])
        groups.setdefault(chunk["content_hash"], []).append(chunk)

    out = DedupeResult()
    gone: set[str] = set()
    tags: dict[str, set[str]] = {}  # kept chunk_id -> contract_types of the chunks it stands for
    for group in groups.values():
        kept: list[dict] = []
        for chunk in _covering_first(group, ranks):
            family = families[chunk["doc_id"]]
            covers = [other for other in kept
                      if other["doc_id"] != chunk["doc_id"] and families[other["doc_id"]] == family
                      and _within(chunk, other)]
            if not covers:
                kept.append(chunk)
                continue
            # `kept` holds only chunks that stay, so the one named here is in the result (no chain to follow).
            winner = max(sorted(covers, key=lambda c: c["chunk_id"]), key=lambda c: ranks[c["doc_id"]])
            gone.add(chunk["chunk_id"])
            out.dropped.append(Dropped(chunk["chunk_id"], winner["chunk_id"]))
            tags.setdefault(winner["chunk_id"], set()).update(chunk.get("contract_types") or ())
        same_doc: dict[str, list[str]] = {}
        for chunk in kept:
            same_doc.setdefault(chunk["doc_id"], []).append(chunk["chunk_id"])
        out.repeated += [sorted(ids) for ids in same_doc.values() if len(ids) > 1]
        if len({families[chunk["doc_id"]] for chunk in kept}) > 1:
            out.cross_family_groups += 1

    out.dropped.sort(key=lambda item: item.chunk_id)
    out.repeated.sort()
    for chunk in chunks:
        if chunk["chunk_id"] in gone:
            continue
        own = set(chunk.get("contract_types") or ())
        extra = tags.get(chunk["chunk_id"], set())
        out.chunks.append({**chunk, "contract_types": sorted(own | extra)} if extra - own else chunk)
    return out


def duplicate_files(metas: Iterable[dict]) -> dict[str, str]:
    """Documents to block: same `file_sha256` as an earlier manifest line of another document (data-model §12)."""
    first: dict[str, str] = {}
    out: dict[str, str] = {}
    for meta in metas:
        doc_id = meta["doc_id"]
        for sha256 in (meta["file_sha256"], *(p["file_sha256"] for p in meta.get("file_parts") or ())):
            earlier = first.setdefault(sha256, doc_id)
            if earlier != doc_id:
                out[doc_id] = f"file trùng (cùng file_sha256) với văn bản {earlier} đã nhận trước"
    return out


def _ranks_and_families(metas: Iterable[dict]) -> tuple[dict[str, tuple[str, int]], dict[str, str]]:
    """doc_id -> preference (newer `issued_date`, then earlier manifest line), and doc_id -> family root."""
    ranks: dict[str, tuple[str, int]] = {}
    families: dict[str, str] = {}
    for line, meta in enumerate(metas):
        doc_id = meta["doc_id"]
        if doc_id in ranks:
            raise ValueError(f"manifest có hai dòng cùng doc_id {doc_id}")
        ranks[doc_id] = (meta["issued_date"], -line)
        families[doc_id] = meta.get("consolidates") or doc_id
    return ranks, families


def _end(chunk: dict) -> str:
    return chunk["valid_to"] or _NO_END


def _within(chunk: dict, other: dict) -> bool:
    return other["valid_from"] <= chunk["valid_from"] and _end(chunk) <= _end(other)


def _covering_first(group: list[dict], ranks: dict[str, tuple[str, int]]) -> list[dict]:
    """Every chunk comes after all the chunks that could remove it: wider period first, equal periods by rank."""
    # Stable sorts, least significant key first.
    ordered = sorted(group, key=lambda c: ranks[c["doc_id"]], reverse=True)
    ordered.sort(key=_end, reverse=True)
    ordered.sort(key=lambda c: c["valid_from"])
    return ordered
