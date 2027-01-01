"""What B4 adds to the waiting list of `v2_guidance`: the appendices filed apart, and what to tell the reviewer
(spec 002 FR-041 items 3, 4)."""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping

from intake.b4_items import WARN, item

from .v2_guidance_dates import Unit, family_root, fallback_units
from .v2_guidance_summary import PendingHit


def appendix_units(parent_id: str, metas: Mapping[str, Mapping], relations: list[dict], under_review: Iterable,
                   in_text: Collection[str]) -> list[Unit]:
    """Units of the appendices of `parent_id` that are files of their own: those stored (their own dates, as the
    IngestReport has them) and those of the work item (`b4_appendix.Appendix`). `in_text`: places of the main file."""
    parent = metas[parent_id]
    records = {f"pl{doc_id.partition('__pl')[2]}": meta for doc_id, meta in metas.items()
               if meta.get("doc_type") == "phu_luc" and meta.get("parent_doc_id") == parent_id}
    for appendix in under_review:
        if not appendix.entry.get("stopped"):
            records.setdefault(appendix.place, {})
    out: list[Unit] = []
    for place, record in sorted(records.items()):
        if place in in_text:
            continue
        dates = {key: record.get(key) or parent.get(key) for key in ("valid_from", "valid_to")}
        out += fallback_units({**parent, **dates}, relations, [{"level": "phu-luc", "locator": place}])
    return out


def _ways(hits: list[PendingHit], metas: Mapping[str, Mapping], own_id: str, checked_ids: Collection[str],
          resolves: str) -> str:
    """The decisions that clear exactly the places of one entry: which can be recorded in this very review, where
    the others are (data-model §4, §5), and for which places `unaffected_by` does not work."""
    hit = hits[0]
    # An appendix filed apart is approved with its parent.
    line_of = hit.guides_key.split("|")[1].split("#")[0].partition("__pl")[0]
    here = hit.guides_id in checked_ids  # an override can only add to a line of this review
    if here or family_root(hit.doc_id, metas) == family_root(own_id, metas):
        ways = f"thêm ends_guidance hoặc continues {resolves}"
    else:
        ways = (f"khi duyệt văn bản này chỉ thêm được ends_guidance có source là văn bản này {resolves}; continues "
                f"ghi khi duyệt {hit.doc_id}")
    named = sorted({h.locator for h in hits if h.locator and not h.unlined})
    unnamed = sorted({h.locator for h in hits if h.locator and h.unlined} - set(named))
    if not named and any(h.unlined for h in hits):
        return f"{ways}; chưa có dòng guides riêng cho phần này nên không gỡ được bằng unaffected_by"
    only = f" cho {', '.join(named)}" if unnamed else ""
    ways += f"; hoặc override thêm unaffected_by{only}" if here else f"; unaffected_by{only} ghi khi duyệt {line_of}"
    if unnamed:
        ways += (f". {', '.join(unnamed)} chưa có dòng guides riêng nên không gỡ được bằng unaffected_by, chỉ bằng "
                 "ends_guidance hoặc continues")
    return ways


def waiting_items(by_key: Mapping[tuple, list[PendingHit]], metas: Mapping[str, Mapping], own_id: str,
                  checked_ids: Collection[str]) -> list[dict]:
    """`guidance_affected` (`warn`), one per (guides line, change, day)."""
    out = []
    for (gkey, change_id, day), hits in sorted(by_key.items(), key=lambda p: (p[0][2], p[0][0], p[0][1] or "")):
        locs = sorted({h.locator for h in hits if h.locator})
        where = f"tại {', '.join(locs)}" if locs else "cả văn bản"
        change_txt = change_id or "tự hết hiệu lực"
        if hits[0].unplaced:
            change_txt += " (chưa rõ vị trí sửa)"
        resolves = f"(resolves change={change_id or 'null'}, from={day})"
        detail = (f"Hướng dẫn {hits[0].doc_id} ({where}) chờ xác nhận từ {day} do thay đổi {change_txt}: "
                  f"{_ways(hits, metas, own_id, checked_ids, resolves)}")
        out.append(item("guidance_affected", gkey, detail, severity=WARN, kind="relation"))
    return out
