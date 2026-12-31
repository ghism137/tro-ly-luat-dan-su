"""Conclude the effect status of a document from checked evidence (spec 002 T057, research R19; FR-026, FR-027).

`conclude_status` is pure: it never reads the clock. The rows of the R19 table are tried top down. Evidence that
disagrees gives no conclusion and `conflict`; so does no evidence, and then the catalog value stays. `record_status`
writes a changed conclusion to the catalog and to `xu_ly/bao_cao_hieu_luc.csv` (data-model §5).
"""

from __future__ import annotations

import csv
import datetime as dt
import io
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from intake.catalog import read_catalog, update_row
from intake.check_catalog import MILESTONE, STATUS
from intake.evidence import read_date
from intake.html_text import SourcePage
from intake.jsonio import write_bytes_atomic
from intake.locators import position_unknown
from intake.status_reschedule import apply_reschedules, collect_part_ends

IN_FORCE = "con_hieu_luc"
PARTLY = "het_hieu_luc_mot_phan"
EXPIRED = "het_hieu_luc_toan_bo"
NOT_YET = "chua_co_hieu_luc"
UNKNOWN = "chua_xac_dinh"
# Phrases of `html_text`. "Ngưng hiệu lực" has no value in spec 001 FR-029: B4 blocks it (`b4_suspension`).
_PAGE_STATUS = {
    "còn hiệu lực": IN_FORCE,
    "chưa có hiệu lực": NOT_YET,
    "hết hiệu lực": EXPIRED,
    "hết hiệu lực một phần": PARTLY,
    "hết hiệu lực toàn bộ": EXPIRED,
}
_ENDING = ("repeals", "replaces", "ends_guidance")
_EFFECT_CHANGES = ("repeals", "replaces", "amends", "ends_guidance")
_CHANGING = (*_EFFECT_CHANGES, "reschedules", "continues")
REPORT_COLUMNS = ("id", "official_number", "old_status", "new_status", "evidence", "evidence_file", "date")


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


def status_as_of(today: dt.date, override: str | None = None) -> str:
    """`STATUS_AS_OF`: `override` when given, else the later of 2027-01-01 and the run date `today` (R19)."""
    if override:
        return _day(override).isoformat()
    return max(_day(MILESTONE), today).isoformat()


def _day(text: str) -> dt.date:
    if len(text) != 10:
        raise ValueError(f"status: ngày phải có dạng YYYY-MM-DD: {text!r}")
    return dt.date.fromisoformat(text)


def _relation_basis(relation: Mapping) -> Basis:
    proof = relation["provenance"]
    kind = "reschedule" if relation["type"] == "reschedules" else "relation"
    if not proof.get("evidence_file"):  # recorded from a link a person opened (FR-014)
        return Basis(kind, proof["method"], proof.get("evidence"), proof.get("source_url"),
                     relation["source_doc_id"], proof)
    return Basis(kind, "file_text", proof["evidence"], proof["evidence_file"], relation["source_doc_id"])


def _order(relation: Mapping) -> tuple[str, ...]:
    keys = ("effective_from", "source_doc_id", "source_locator", "target_locator", "type")
    return tuple(relation.get(key) or "" for key in keys)


def conclude_status(
    *,
    status_as_of: str,
    catalog_status: str,
    valid_from: str | None = None,
    valid_from_provenance: Mapping | None = None,
    valid_to: str | None = None,
    valid_to_provenance: Mapping | None = None,
    effective_exceptions: Iterable[Mapping] = (),
    relations: Iterable[Mapping] = (),
    consolidated_through: Collection[str] = (),
    page: SourcePage | None = None,
    page_file: str | None = None,
) -> StatusResult:
    """Apply research R19 to one document.

    `relations` are the checked relations that target this document, shaped as `relation.schema.json`;
    `consolidated_through` is that of a consolidated text. `valid_from` is the checked general date of the text.
    """
    if catalog_status not in STATUS:
        raise ValueError(f"status: giá trị danh mục không hợp lệ: {catalog_status!r}")
    mark = _day(status_as_of)
    if valid_to is not None:
        _day(valid_to)
    catalog = catalog_status or UNKNOWN
    relations = sorted((r for r in relations if r["type"] in _CHANGING), key=_order)
    for relation in relations:
        if relation["type"] != "continues":
            if not relation.get("effective_from"):
                raise ValueError("status: quan hệ bãi bỏ, thay thế, sửa đổi phải có effective_from")
            _day(relation["effective_from"])

    own = valid_from_provenance or {}
    own_end = valid_to_provenance or {}
    started = Basis("valid_from", own.get("method"), own.get("evidence"), own.get("evidence_file"), proof=own)
    ended_own = Basis("valid_to", own_end.get("method"), own_end.get("evidence"),
                      own_end.get("evidence_file") or own_end.get("source_url"), proof=own_end)
    part_ends = collect_part_ends(effective_exceptions, Basis)

    reschedules = [r for r in relations if r["type"] == "reschedules"]
    eff_vf, vf_basis, eff_vt, vt_basis, resched_clash = apply_reschedules(
        reschedules, valid_from, started, valid_to, ended_own, part_ends, day_fn=_day, relation_basis=_relation_basis)
    for rel in (r for r in relations if r["type"] == "continues" and r.get("effective_to") is not None):
        end = _day(rel["effective_to"])
        if not rel.get("target_locator") and "__pl" not in rel["target_doc_id"]:
            if eff_vt is None or end < _day(eff_vt):
                eff_vt, vt_basis = rel["effective_to"], _relation_basis(rel)
        elif (loc := rel.get("target_locator") or rel["target_doc_id"]) not in part_ends or end < _day(
                part_ends[loc][0]):
            part_ends[loc] = (rel["effective_to"], _relation_basis(rel))

    changes = [r for r in relations if r["type"] in _EFFECT_CHANGES]
    ending = [r for r in changes if r["type"] in _ENDING and not r.get("target_locator") and not r.get("partial")]
    ended = [r for r in ending if _day(r["effective_from"]) <= mark]
    changed = [
        r for r in changes
        if (r.get("target_locator") or position_unknown(r)) and _day(r["effective_from"]) <= mark
        and r["source_doc_id"] not in consolidated_through
    ]
    part_expired = sorted(
        ((v_to, loc, basis) for loc, (v_to, basis) in part_ends.items() if _day(v_to) < mark),
        key=lambda item: (item[0], item[1]),
    )

    printed = page.status if page else None
    shown = _PAGE_STATUS.get(printed.casefold()) if printed else None
    page_end = read_date(page.valid_to) if page and page.valid_to else None
    if (printed or page_end) and not page_file:
        raise ValueError("status: thiếu tên file của trang nguồn đã lưu")
    said = Basis("source_page", "source_page", printed, page_file) if printed else None
    until = Basis("source_page", "source_page", page.valid_to, page_file) if page_end else None

    def result(status, basis=(), reason="", valid_to=None, valid_to_basis=None, conflict=False) -> StatusResult:
        effective = status or catalog
        if effective != EXPIRED:
            valid_to = valid_to_basis = None
        return StatusResult(
            status, effective, status_as_of, tuple(basis), conflict, reason, valid_to, valid_to_basis,
            effective == EXPIRED and valid_to is None,
        )

    def clash(reason, *basis) -> StatusResult:
        return result(None, [b for b in basis if b], reason, conflict=True)

    if resched_clash:
        return clash("Các quan hệ đổi ngày hiệu lực cùng ngày ghi ngày mới khác nhau", *resched_clash)

    if printed and shown is None:
        return clash(f"Trang nguồn ghi {printed!r}, không có giá trị status tương ứng", said)

    if ended:  # row 1
        proofs = [_relation_basis(r) for r in ended]
        if len({r["effective_from"] for r in ended}) > 1:
            return clash("Các quan hệ bãi bỏ, thay thế toàn văn bản ghi ngày khác nhau", *proofs)
        effect = _day(ended[0]["effective_from"])
        last = effect - dt.timedelta(days=1)
        # A portal may print either the last day in force or the day the replacement takes effect.
        if shown and (shown != EXPIRED or page_end not in (None, last, effect)):
            return clash("Trang nguồn trái với quan hệ bãi bỏ, thay thế toàn văn bản", proofs[0], said, until)
        return result(EXPIRED, proofs[:1], "Bị bãi bỏ, thay thế toàn văn bản", last.isoformat(), proofs[0])

    if eff_vt is not None and _day(eff_vt) < mark:  # row 2
        last = _day(eff_vt)
        if shown and (shown != EXPIRED or page_end not in (None, last, last + dt.timedelta(days=1))):
            return clash("Trang nguồn trái với ngày hết hiệu lực của văn bản", vt_basis, said, until)
        return result(EXPIRED, [vt_basis], "Văn bản đã hết hiệu lực theo thời hạn quy định", eff_vt, vt_basis)

    if eff_vf is not None and _day(eff_vf) > mark:  # row 3
        if shown and shown != NOT_YET:
            return clash("Trang nguồn trái với ngày có hiệu lực của văn bản", vf_basis, said)
        return result(NOT_YET, [vf_basis], "Ngày có hiệu lực sau mốc xét")

    if changed:  # row 4
        proofs = [_relation_basis(changed[0])]
        if shown and shown != PARTLY:
            return clash("Trang nguồn trái với quan hệ sửa đổi, bãi bỏ một phần", proofs[0], said)
        return result(PARTLY, proofs, "Một số vị trí bị sửa đổi, bãi bỏ, thay thế")

    if part_expired:  # row 5
        proof = part_expired[0][2]
        if shown and shown != PARTLY:
            return clash("Trang nguồn trái với mục hết hiệu lực riêng của văn bản", proof, said)
        return result(PARTLY, [proof], "Một số vị trí của văn bản đã hết hiệu lực")

    if shown:  # row 6
        if shown == NOT_YET and eff_vf is not None:
            return clash("Trang nguồn trái với ngày có hiệu lực của văn bản", vf_basis, said)
        if shown == EXPIRED:
            # A whole repeal that has not taken effect yet, while the page says the text has already expired.
            for relation in ending:
                effect = _day(relation["effective_from"])
                if page_end not in (effect - dt.timedelta(days=1), effect):
                    return clash("Trang nguồn trái ngày với quan hệ bãi bỏ, thay thế", _relation_basis(relation),
                                 said, until)
            if eff_vt is not None:
                last = _day(eff_vt)
                if page_end not in (last, last + dt.timedelta(days=1)):
                    return clash("Trang nguồn trái ngày với ngày hết hiệu lực của văn bản", vt_basis, said, until)
        end = page_end.isoformat() if page_end else None
        return result(shown, [said], "Theo trang nguồn đã lưu", end, until)

    if catalog == NOT_YET and eff_vf is not None:  # row 7
        return result(IN_FORCE, [vf_basis], "Danh mục ghi chưa có hiệu lực nhưng đã đến ngày có hiệu lực")

    end = page_end.isoformat() if page_end else None
    return result(None, reason="Không có căn cứ, giữ giá trị danh mục", valid_to=end, valid_to_basis=until)


def _append_report(path: Path, row: dict[str, str]) -> None:
    """Add `row` unless the last row of the same id already says the same (the date aside)."""
    old = path.read_bytes() if path.exists() else b""
    out = io.StringIO()
    writer = csv.DictWriter(out, REPORT_COLUMNS, lineterminator="\n")
    if old:
        reader = csv.DictReader(io.StringIO(old.decode("utf-8-sig"), newline=""))
        if tuple(reader.fieldnames or ()) != REPORT_COLUMNS:
            raise ValueError(f"{path.name}: tiêu đề cột không đúng")
        same_id = [line for line in reader if line["id"] == row["id"]]
        if same_id and all(same_id[-1][name] == row[name] for name in REPORT_COLUMNS if name != "date"):
            return
    else:
        out.write("\ufeff")
        writer.writeheader()
    writer.writerow(row)
    gap = b"" if not old or old.endswith((b"\n", b"\r")) else b"\n"
    write_bytes_atomic(path, old + gap + out.getvalue().encode("utf-8"))


def record_status(
    catalog_path: Path, report_path: Path, catalog_id: str, result: StatusResult, *, date: str
) -> bool:
    """Put a conclusion that differs from the catalog into both files; `True` when the catalog changed.

    No conclusion changes nothing (FR-027). The report is written first, so a stopped run cannot leave a changed
    value unreported, and running it again adds no second row.
    """
    if result.status is None:
        return False
    _day(date)
    rows = [row for row in read_catalog(catalog_path) if row["id"] == catalog_id]
    if len(rows) != 1:
        raise ValueError(f"catalog: mã {catalog_id!r} có {len(rows)} dòng, cần đúng 1")
    old = rows[0]["status"]
    if result.status == (old or UNKNOWN):
        return False
    proof = result.basis[0]
    values = (catalog_id, rows[0]["official_number"], old, result.status, proof.quote, proof.evidence_file, date)
    _append_report(Path(report_path), {name: value or "" for name, value in zip(REPORT_COLUMNS, values)})
    update_row(catalog_path, catalog_id, status=result.status)
    return True
