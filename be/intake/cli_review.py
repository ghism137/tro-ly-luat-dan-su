"""`review`, `approve` and `coverage` of `python -m intake`."""

from __future__ import annotations

from collections import Counter

from intake.b5_approve import ApproveError, approve
from intake.b5_fields import blank_fields
from intake.b5_review import read_record
from intake.cli_common import BLOCKED, DONE, Env, UsageError, approval_pending, check_ids, failure, log, say
from intake.jsonio import write_json

_DOWNLOAD = ("chua_tim", "da_tim_link", "da_tai", "da_duyet", "bo_qua")
_SHOWN = (("value", "giá trị"), ("catalog_value", "danh mục"), ("evidence", "câu trích"),
          ("evidence_file", "file"), ("source_url", "link"))


def _blank_missing(items: list[dict]) -> list[str]:
    """The missing fields a link check may fill because the file left them empty (spec 001 FR-014)."""
    noted = [e["key"].split("|", 1) for e in items if e["key"].startswith("field_blank_in_text|")]
    blank = blank_fields({"code": code, "detail": detail} for code, detail in noted)
    return sorted({e["key"] for e in items if e["code"] == "missing_required" and e["key"] in blank})


def _sample(key: str, by_link: list[str]) -> dict:
    """One decision of the sample, no action filled in; a blank field also shows what a link check needs."""
    out = {"key": key, "action": ""}
    if key in by_link:
        out |= {"value": "", "provenance": {"method": "human", "source_url": "", "checked_at": ""}}
    return out


def step_review(env: Env, catalog_id: str) -> int:
    """Print the entries of `report.json`; write an empty `review.json` when there is none."""
    check_ids([catalog_id], env.rows())
    env.require("xu_ly")
    folder = env.folder(catalog_id)
    if not (folder / "report.json").is_file():
        log(f"{catalog_id}: chưa có report.json, chạy B4 trước (xem lệnh status)")
        return BLOCKED
    try:
        report, sha = read_record(folder / "report.json", "report.schema.json")
    except (ApproveError, OSError) as error:
        failure(catalog_id, error)
        return BLOCKED
    say(f"{catalog_id} ({report['doc_id']}): {len(report['items'])} mục")
    for entry in report["items"]:
        say(f"[{entry['severity']}] {entry['code']} | key: {entry['key']} | {entry['detail']}")
        for name, label in _SHOWN:
            if entry.get(name) not in (None, ""):
                say(f"    {label}: {entry[name]}")
    blocking = list(dict.fromkeys(e["key"] for e in report["items"] if e["severity"] == "block"))
    by_link = _blank_missing(report["items"])
    if by_link:
        say(f"File để trống {', '.join(by_link)}: điền override, value, và provenance gồm method=human, source_url "
            "(trang đã mở), checked_at (ngày mở); official_number phải trùng danh mục")
    target = folder / "review.json"
    if not target.exists():
        # No action is filled in: the schema refuses "" until a person chooses one.
        write_json(target, {"id": catalog_id, "report_sha256": sha,
                            "decisions": [_sample(key, by_link) for key in blocking]})
        say(f"Đã tạo mẫu {target}: điền action (accept, override, drop) cho từng mục")
    else:
        say(f"Đã có {target}, giữ nguyên")
        try:
            if read_record(target, "review.schema.json")[0]["report_sha256"] != sha:
                say("CẢNH BÁO: review.json thuộc report.json cũ, cần duyệt lại và ghi report_sha256 mới: " + sha)
        except (ApproveError, OSError) as error:
            say(f"review.json chưa dùng được: {error}")
    return BLOCKED if blocking else DONE


def step_approve(env: Env, catalog_id: str, by: str, self_approve: bool = False) -> int:
    if not by.strip():
        raise UsageError("--by trống")
    check_ids([catalog_id], env.rows())
    env.require("xu_ly")
    again = f'python -m intake approve {catalog_id} --by "{by}"' + (" --tu-duyet" if self_approve else "")
    mark = " (tự duyệt)" if self_approve else ""
    if not env.folder(catalog_id).is_dir():
        log(f"{catalog_id}: không duyệt: chưa có xu_ly/{catalog_id}/, chạy B1 trước")
        return BLOCKED
    try:
        done = approve(catalog_id, by, root=env.root, today=env.today, self_approve=self_approve)
    except ApproveError as error:
        log(f"{catalog_id}: không duyệt, chưa ghi gì: {error}")
        return BLOCKED
    except Exception as error:  # while writing: the journal keeps what was done
        failure(catalog_id, error)
        if approval_pending(env.folder(catalog_id)):
            log(f"Lần ghi còn dở: chạy lại đúng lệnh cũ: {again}")
        return BLOCKED
    if not done.changed:
        say(f"{catalog_id}: đã duyệt trước đó{mark}, không ghi gì")
        return DONE
    say(f"{catalog_id}: đã duyệt {done.doc_id}{mark}")
    for title, values in (("Đã ghi", done.written), ("Đổi status trong danh mục", done.status_changed),
                          ("CẦN LÀM TAY, chưa kết luận được status", done.unconcluded),
                          ("CẦN LÀM TAY, quan hệ cùng nguồn do văn bản khác ghi, giữ nguyên", done.kept_foreign),
                          ("CẦN LÀM TAY, file của bản cũ chưa xóa", done.leftover),
                          ("CẢNH BÁO, quyết định đã lưu không còn thay đổi tương ứng", done.warnings)):
        if values:
            say(f"{title}:")
            for value in values:
                say(f"  {value}")
    return DONE


def step_coverage(env: Env) -> int:
    """Catalog coverage by domain, group and `download_status` (spec 001 FR-009). A row counts in each group."""
    rows = env.rows().values()
    groups, domains = Counter(), Counter()
    for row in rows:
        status = row.get("download_status") if row.get("download_status") in _DOWNLOAD else "khac"
        domain = row.get("domain") or "(trống)"
        domains[domain, status] += 1
        for group in (row.get("groups") or "").split() or ["(không nhóm)"]:
            groups[domain, group, status] += 1
    columns = [*_DOWNLOAD, *(["khac"] if any(k[-1] == "khac" for k in domains) else [])]
    say(" | ".join(["lĩnh vực", "nhóm", *columns, "tổng"]))
    for domain in sorted({k[0] for k in domains}):
        for group in sorted({k[1] for k in groups if k[0] == domain}):
            counts = [groups[domain, group, c] for c in columns]
            say(" | ".join([domain, group, *map(str, counts), str(sum(counts))]))
        counts = [domains[domain, c] for c in columns]
        say(" | ".join([domain, "(cả lĩnh vực)", *map(str, counts), str(sum(counts))]))
    say(f"Tổng: {len(rows)} dòng")
    return DONE
