"""`amendment_without_relation`: every change a footnote of a consolidated text records has its relation
(spec 002 FR-016, data-model §4). Fail-closed: a footnote that cannot be placed or read is queued too.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from intake.b4_headings import heading_units, renames_only
from intake.b4_items import item
from intake.b4_merge import walk
from intake.b4_phrases import amendments
from intake.ids import doc_id_from_number
from intake.locators import contains, position_unknown

_MARK = re.compile(r"\[\^([^\]\s]+)\]")
_CHANGES = ("amends", "supplements", "repeals", "replaces")
_CODE = "amendment_without_relation"


def _marker(footnote: Mapping) -> str:
    return footnote["marker"].removeprefix("[^").removesuffix("]")


def _places(at: int, text: str, structure: Mapping, note: str) -> list[tuple[str | None, str]]:
    """`(unit, "")` of a mark: the smallest unit holding it. A mark in a heading gives `(None, Điều)` for the first
    Điều under it when the note only renames, else for each of them (`(None, "")` when there is none).
    """
    inside = [n for n in walk(structure["nodes"]) if n["char_start"] <= at < n["char_end"]]
    if inside:
        return [(min(inside, key=lambda n: n["char_end"] - n["char_start"])["locator"], "")]
    under = heading_units(at, text, structure)
    if renames_only(note):
        under = under[:1]
    return [(None, article) for article in under] or [(None, "")]


def _covered(source: str, unit: str | None, article: str, relations: list[Mapping]) -> bool:
    for relation in relations:
        if relation["source_doc_id"] != source or position_unknown(relation):
            continue  # a change at an unknown place does not account for the one a footnote places
        target = relation["target_locator"]
        if target is None:
            return True
        if (unit or article) and contains(target, unit or article):
            return True
    return False


def amendment_items(text: str, structure: Mapping, target_doc_id: str | None,
                    relations: Iterable[Mapping]) -> list[dict]:
    """Queue entries of a consolidated text; `target_doc_id` is its `consolidates`.

    `relations`: those proposed that passed, and those already approved.
    """
    footnotes = {_marker(f): f["text"] for f in structure["footnotes"]}
    lost = [i for i in structure["issues"] if i["code"] in ("typed_footnotes_unmatched", "footnote_missing")]
    out = []
    if not footnotes or lost:
        out.append(item(_CODE, "footnotes", "Không đọc được (đủ) chú thích của VBHN, không kiểm được phần sửa đổi",
                        kind="document"))
    relations = [r for r in relations if r["type"] in _CHANGES and r["target_doc_id"] == target_doc_id]
    marks: dict[str, list[int]] = {}
    for found in _MARK.finditer(text):
        marks.setdefault(found[1], []).append(found.start())
    for name in sorted(set(marks) - set(footnotes)):
        out.append(item(_CODE, f"[^{name}]", "Dấu chú thích không có nội dung, không kiểm được", kind="document"))
    missing: dict[tuple[str, str], list[str]] = {}
    for name, note in footnotes.items():
        for number in amendments(note):
            try:
                source = doc_id_from_number(number) if number else None
            except ValueError:
                source = None
            if source is None or target_doc_id is None or name not in marks:
                why = ("chú thích không nêu số hiệu văn bản sửa đổi" if source is None
                       else "chưa kiểm được văn bản gốc (consolidates)" if target_doc_id is None
                       else "không thấy dấu chú thích trong text.md")
                out.append(item(_CODE, f"[^{name}]", f"Chú thích ghi sửa đổi nhưng {why}", kind="document"))
                continue
            for at in marks[name]:
                for unit, article in _places(at, text, structure, note):
                    if _covered(source, unit, article, relations):
                        continue
                    key = f"amends|{source}#|{target_doc_id}#{unit or article}"
                    missing.setdefault((key, source), []).append(name)
    for (key, source), names in missing.items():
        listed = ", ".join(f"[^{n}]" for n in dict.fromkeys(names))
        out.append(item(_CODE, key, f"Chú thích {listed} ghi sửa đổi theo {source} nhưng chưa có quan hệ tương ứng",
                        kind="relation"))
    return out
