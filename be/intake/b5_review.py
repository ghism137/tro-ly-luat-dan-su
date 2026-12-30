"""B5: read `review.json` and hold it against the report the reviewer saw (spec 002 FR-017, data-model §5).

Every refusal raises `ApproveError`; nothing is written here.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from intake.b4_items import BLOCK
from intake.b4_repeal import CODE as REPEAL
from intake.catalog import read_catalog
from intake.legal_sources import is_allowed_source
from intake.schemas import validate


class ApproveError(ValueError):
    """The approval is refused and nothing was written."""


@dataclass(frozen=True)
class Review:
    decisions: dict[str, dict]  # by `items[].key`
    add_relations: list[dict]


def _no_repeats(pairs: list[tuple[str, object]]) -> dict:
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ApproveError("JSON có khóa lặp trong cùng một đối tượng")
    return out


def read_record(path: Path, schema: str) -> tuple[dict, str]:
    """`(record, sha256 of the file)` of a JSON file that passes `schema`."""
    path = Path(path)
    if not path.is_file():
        raise ApproveError(f"thiếu file {path.name}")
    data = path.read_bytes()
    try:
        record = json.loads(data.decode("utf-8-sig"), object_pairs_hook=_no_repeats)
    except ApproveError:
        raise
    except ValueError as error:
        raise ApproveError(f"{path.name} không đọc được: {error}") from None
    errors = validate(schema, record)
    if errors:
        raise ApproveError(f"{path.name} không đạt schema: " + "; ".join(errors))
    return record, hashlib.sha256(data).hexdigest()


def check_review(review: Mapping, report: Mapping, report_sha: str, catalog_id: str) -> Review:
    """The decisions by key: one per key, every key in the report, every `block` entry decided.

    A `repeal_without_relation` entry needs none when `add_relations` settles it: B5 checks it again.
    """
    if review["id"] != catalog_id or report["id"] != catalog_id:
        raise ApproveError(f"id trong review.json hoặc report.json khác {catalog_id}")
    if review["report_sha256"] != report_sha:
        raise ApproveError("report_sha256 không khớp report.json hiện tại, cần duyệt lại")
    decisions: dict[str, dict] = {}
    keys = {entry["key"] for entry in report["items"]}
    for decision in review["decisions"]:
        key = decision["key"]
        if key in decisions:
            raise ApproveError(f"hai quyết định cùng key {key!r}")
        if key not in keys:
            raise ApproveError(f"quyết định có key {key!r} không có trong report.json")
        decisions[key] = decision
    open_ = sorted({f"{e['key']} ({e['code']})" for e in report["items"]
                    if e["severity"] == BLOCK and e["code"] != REPEAL and e["key"] not in decisions})
    if open_:
        raise ApproveError("mục block chưa có quyết định: " + "; ".join(open_))
    return Review(decisions, list(review.get("add_relations", ())))


def _plain(name: str) -> str:
    return unicodedata.normalize("NFC", name or "").strip().casefold()


def tidy_name(name: str) -> str:
    return unicodedata.normalize("NFC", name).strip()


def check_approver(by: str, assignee: str, self_approve: bool = False, *, crawler: str) -> str:
    """The name to store as `verified_by`. The reviewer is someone else than the downloader, or says that they are
    the same person (`self_approve`, spec 002 FR-017); the flag is refused for two different people.

    `crawler`: the downloader B1 recorded, which the meta stores; it must still be the `assignee` of the catalog, or
    the comparison would not be against the person the store names (spec 001 FR-011)."""
    if not _plain(by):
        raise ApproveError("--by trống")
    if not _plain(assignee):
        raise ApproveError("cột assignee trống, không kiểm được người duyệt khác người tải")
    if _plain(crawler) != _plain(assignee):
        raise ApproveError("cột assignee đã đổi so với người tải ghi trong intake.json, chạy lại từ B1 rồi duyệt lại")
    same = _plain(by) == _plain(assignee)
    if same and not self_approve:
        raise ApproveError("người duyệt trùng người tải (assignee): nếu tự duyệt thì chạy lại với --tu-duyet")
    if self_approve and not same:
        raise ApproveError("--tu-duyet chỉ dùng khi --by là người tải (assignee); bỏ cờ này")
    return tidy_name(by)


def _snapshot_problems(folder: Path, intake: Mapping) -> list[str]:
    """Issues with source pages named in `intake.json`: missing, empty, or sha256 mismatch against B1."""
    names = intake.get("source_snapshot") or ()
    hashes = intake.get("source_snapshot_sha256")
    has_hashes = isinstance(hashes, Mapping)
    problems = []
    for name in names:
        if not name or Path(name).name != name or name in (".", "..") or "\\" in name:
            problems.append(f"tên file không hợp lệ: {name}")
            continue
        path = folder / name
        if not path.is_file():
            problems.append(f"bị mất: {name}")
            continue
        data = path.read_bytes()
        if not data.strip():
            problems.append(f"rỗng: {name}")
            continue
        if has_hashes:
            expected = hashes.get(name)
            if expected is None:
                problems.append(f"thiếu mã băm trong intake.json: {name}")
            elif hashlib.sha256(data).hexdigest() != expected:
                problems.append(f"khác mã băm đã ghi ở B1: {name}")
    if has_hashes:
        for extra in sorted(set(hashes) - set(names)):
            problems.append(f"thừa mã băm không có trong source_snapshot: {extra}")
    return problems


def check_source_page(folder: Path, intake: Mapping, row: Mapping, *, self_approve: bool) -> None:
    """Any recorded source page must still match B1's file for every reviewer; P0 self-approval also requires one
    (spec 001 FR-011, FR-013; spec 002 FR-017)."""
    names = intake.get("source_snapshot") or ()
    problems = _snapshot_problems(folder, intake)
    is_p0_self = self_approve and (row.get("priority") or "").strip().upper() == "P0"
    if problems:
        prefix = (
            f"văn bản P0 tự duyệt phải có bản lưu trang nguồn trong xu_ly/{intake['id']}/"
            if is_p0_self
            else f"bản lưu trang nguồn của {intake['id']} trong xu_ly/{intake['id']}/ không dùng được"
        )
        raise ApproveError(
            f"{prefix} ({'; '.join(problems)}): "
            f"đặt lại đúng file cũ vào xu_ly/{intake['id']}/, không còn file cũ thì chạy lại từ B1"
        )
    if is_p0_self and not names:
        raise ApproveError(
            f"văn bản P0 tự duyệt phải có bản lưu trang nguồn trong xu_ly/{intake['id']}/ "
            "(thiếu bản lưu trong intake.json): lưu trang nguồn vào nhap/ rồi chạy lại từ B1, "
            "hoặc nhờ người khác duyệt"
        )


def check_missing_snapshot(folder: Path, catalog_path: Path, catalog_id: str, by: str, intake: Mapping,
                           self_approve: bool) -> None:
    """Fail with the source-page reason before `prepare` raises `FileNotFoundError` or `inputs_sha256` mismatch."""
    if intake.get("id") != catalog_id or not _snapshot_problems(folder, intake):
        return
    if not catalog_path.is_file():
        return
    found = [r for r in read_catalog(catalog_path) if r["id"] == catalog_id]
    if len(found) != 1 or found[0]["download_status"] not in ("da_tai", "da_duyet"):
        return
    check_approver(by, found[0].get("assignee") or "", self_approve, crawler=intake.get("crawler") or "")
    check_source_page(folder, intake, found[0], self_approve=self_approve)


def check_human(proof: Mapping, *, today: dt.date, link_flagged: bool) -> None:
    """A value checked by opening a link (spec 001 FR-014): an allowed source and a day not after the approval."""
    url, day = proof.get("source_url"), proof.get("checked_at")
    if not url or not is_allowed_source(url, link_flagged=link_flagged):
        raise ApproveError("provenance method=human cần source_url thuộc nguồn chính thống")
    try:
        checked = dt.date.fromisoformat(day or "")
    except ValueError:
        raise ApproveError("provenance method=human cần checked_at là ngày có thật") from None
    if checked > today:
        raise ApproveError("checked_at sau ngày duyệt")
