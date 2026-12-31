"""VBHN footnote repeals (FR-016 item 14): warn (`checklist`) when a footnote repeals another text."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from intake.b4_items import WARN, item
from intake.b4_repeal import ENDING, _Reader, _covered, _resolver, mask
from intake.b4_repeal_text import KIND
from intake.structure.amending import quote_spans

_COPIED_LEAD = re.compile(
    rf"(?:^|[\n.!?;])\s*(?:[-+–•]\s*|[a-zđ]\)\s*)?"
    rf"(?:(?:{KIND.pattern})\b|(?:các\s+)?(?:điều|khoản|điểm|mục|chương)\s+\d[^.!?;§]*?(?:\bcủa\b|{KIND.pattern}))"
    r"[^.!?;§]*?(?:có\s+căn\s+cứ\s+ban\s+hành|quy\s+định\s+như\s+sau)\s*:?\s*$",
    re.I,
)
_SHOWN = 300


def _unwrap_copied(note: str) -> str:
    """Expose only the quoted body immediately following a copied-rule lead-in, keeping other/nested quotes."""
    spans = quote_spans(note)[0]
    if not spans:
        return note
    masked = mask(note)
    chars = list(note)
    prev_end = 0
    for start, end in spans:
        matched = _COPIED_LEAD.search(masked[prev_end:start])
        prev_end = end
        if not matched:
            continue
        if chars[start] in ('“', '"'):
            chars[start] = " "
        if end > start and chars[end - 1] in ('”', '"'):
            chars[end - 1] = " "
    return "".join(chars)


def footnote_repeal_items(structure: Mapping, file_name: str, relations: Iterable[Mapping], *,
                          doc_id: str, original: str | None, catalog_rows: Iterable[Mapping]) -> list[dict]:
    """FR-016 item 14: warn (`checklist`) when a VBHN footnote repeals another text without a stored relation."""
    ending = [r for r in relations if r["type"] in ENDING]
    own = {doc_id, original} - {None}
    resolve = _resolver(catalog_rows)
    out = []
    seen: set[tuple[str, str]] = set()
    for fn in structure.get("footnotes", ()):
        name = fn["marker"].removeprefix("[^").removesuffix("]")
        unwrapped = _unwrap_copied(fn["text"])
        reader = _Reader(mask(unwrapped), own, resolve)
        reader.article(0, len(unwrapped))
        for claim in reader.claims:
            if all(_covered(claim.doc_id, part, ending) for part in claim.parts):
                continue
            if (name, claim.doc_id) in seen:
                continue
            seen.add((name, claim.doc_id))
            sentence = " ".join(unwrapped[claim.start:claim.end].split())
            shown = sentence if len(sentence) <= _SHOWN else sentence[:_SHOWN] + "…"
            out.append(item(
                "checklist", f"repeal|[^{name}]|{claim.doc_id}",
                f"Chú thích [^{name}] có câu “{shown}” làm {claim.number} hết hiệu lực nhưng kho chưa có quan hệ "
                "repeals, replaces tương ứng", severity=WARN, kind="document",
                evidence=unwrapped[claim.start:claim.end], evidence_file=file_name,
            ))
    return out
