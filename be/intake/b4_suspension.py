"""B4: suspension of effect, "ngưng hiệu lực" and the wordings that mean the same (spec 002 FR-016 ý 9,
data-model §4, spec 001 FR-029).

It is temporary: a suspended text is neither expired nor in force. Nothing stores that yet, so a text that records
one is not approved. It is recorded by B3 (`conflicts`, `field = suspends`) or printed on a saved source page.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from intake.b4_items import WARN, item
from intake.evidence import normalize
from intake.html_text import PAGE_SUSPENDED, SourcePage

CODE = "suspension"
KEY = "suspends"
# Stopping the enforcement of a judgment is court procedure, not a suspension of a text ("án lệ" is a text).
_JUDGMENT = r"(?!\s+(?:bản\s+)?án(?!\w)(?!\s+lệ))"
# "ngưng" counts before any object. "ngừng" and "đình chỉ" also stop measures and duties, which are not texts.
_PHRASE = re.compile(
    rf"(?:tạm\s+)?(?:ngưng(?:\s+việc)?\s+(?:hiệu\s+lực|(?:thi\s+hành|áp\s+dụng){_JUDGMENT})"
    rf"|(?<!\w)(?:ngừng|đình\s+chỉ)(?:\s+việc)?\s+(?:hiệu\s+lực|(?:thi\s+hành|áp\s+dụng){_JUDGMENT}"
    r"(?!\s+(?:biện\s+pháp|công\s+vụ|nhiệm\s+vụ))))", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.;!?]) ")
_AROUND = 100  # characters kept on each side of the phrase
_SHOWN = 3


def is_suspension(conflict: object) -> bool:
    """An entry of B3's `conflicts` about a suspension; a slightly wrong spelling of the field counts too."""
    return isinstance(conflict, Mapping) and str(conflict.get("field")).strip().casefold().startswith("suspend")


def _recorded(proposed: object) -> list[dict]:
    """Read without the schema: a proposal that fails it must not lose what it says about a suspension."""
    conflicts = proposed.get("conflicts") if isinstance(proposed, Mapping) else None
    out = []
    for conflict in filter(is_suspension, conflicts if isinstance(conflicts, list) else []):
        proofs = conflict.get("evidence")
        proof = proofs[0] if isinstance(proofs, list) and proofs and isinstance(proofs[0], Mapping) else {}
        shown = {name: str(proof[name]) for name in ("evidence", "evidence_file") if proof.get(name)}
        out.append(item(CODE, KEY, str(conflict.get("detail") or "B3 ghi có ngưng hiệu lực"), **shown))
    return out


def _sentences(texts: Iterable[str]) -> list[str]:
    out = []
    for text in texts:
        for sentence in _SENTENCE_END.split(normalize(text)):
            if found := _PHRASE.search(sentence):
                start, end = max(found.start() - _AROUND, 0), found.end() + _AROUND
                out.append(("…" if start else "") + sentence[start:end] + ("…" if end < len(sentence) else ""))
    return list(dict.fromkeys(out))


def text_items(proposed: object, texts: Iterable[str]) -> list[dict]:
    """B3's entries; with none, a warning when the document itself speaks of a suspension."""
    if out := _recorded(proposed):
        return out
    found = _sentences(texts)
    if not found:
        return []
    listed = " | ".join(f"“{sentence}”" for sentence in found[:_SHOWN])
    more = f" (và {len(found) - _SHOWN} câu khác)" if len(found) > _SHOWN else ""
    return [item("checklist", KEY, f"Văn bản có cụm ngưng hiệu lực mà B3 không ghi suspends, cần đọc: {listed}{more}",
                 severity=WARN, kind="document")]


def page_items(pages: Mapping[str, SourcePage], url: str | None) -> list[dict]:
    """The entry of the first saved page that prints a suspension; its key is `status`, which nothing settles."""
    for name, page in sorted(pages.items()):
        if page.status and PAGE_SUSPENDED.fullmatch(page.status):
            return [item(CODE, "status", f"Trang nguồn {name} ghi {page.status!r}, không kết luận status",
                         method="source_page", evidence=page.status, evidence_file=name, source_url=url)]
    return []
