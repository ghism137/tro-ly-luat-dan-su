"""`b1`, `b2`, `b4` and `run` of `python -m intake`: they call the step functions, one document's failure at a time."""

from __future__ import annotations

from intake.b1_receive import Run, receive
from intake.b1_replace import retake
from intake.b2_extract import extract
from intake.b4_run import run_b4
from intake.cli_common import BLOCKED, DONE, Env, approval_pending, check_ids, failure, read_json, say
from intake.report_md import write_report_md

_SKIP, _DONE_ROW = "bo_qua", "da_duyet"


def _targets(env: Env, ids: list[str] | None) -> list[str]:
    """Work items of B2 or B4. `--all` leaves approved ones; a `bo_qua` row never runs (FR-028)."""
    rows = env.rows()
    env.require("xu_ly")
    if ids is None:
        wanted = sorted(p.parent.name for p in env.work.glob("*/intake.json"))
    else:
        wanted = check_ids(ids, rows)
    out = []
    for catalog_id in wanted:
        status = rows.get(catalog_id, {}).get("download_status")
        if status == _SKIP:
            say(f"{catalog_id}: bỏ qua, dòng danh mục là bo_qua")
        elif status == _DONE_ROW and ids is None:
            say(f"{catalog_id}: đã duyệt, không chạy lại (nêu đúng mã nếu cần)")
        else:
            out.append(catalog_id)
    return out


def step_b1(env: Env, ids: list[str] | None) -> int:
    rows = env.rows()
    env.require("nhap")
    catalog = {r["id"]: r for i, r in rows.items() if env.catalog_path(i).name == "catalog.csv"}
    wanted = None if ids is None else check_ids(ids, catalog)
    extra = {} if env.convert is None else {"convert": env.convert}
    failed = False
    try:
        runs = [receive(wanted, root=env.root, **extra)]
    except Exception:  # one document stopped the batch: run them one by one so the others still go through
        runs = []
        for catalog_id in wanted or [i for i, r in catalog.items() if r["download_status"] == "da_tai"]:
            try:
                runs.append(receive([catalog_id], root=env.root, **extra))
            except Exception as error:
                failure(catalog_id, error)
                failed = True
    return max(_print_b1(runs), BLOCKED if failed else DONE)


def _print_b1(runs: list[Run]) -> int:
    code = DONE
    for run in runs:
        for result in run.results:
            stop = None if result.unchanged else result.item["stopped"]
            if result.unchanged:
                say(f"{result.id}: B1 {result.stranded or 'không có file mới so với bản đã duyệt, không ghi gì'}")
            elif stop:
                code = BLOCKED
                say(f"{result.id}: B1 DỪNG {stop['code']}: {stop['detail']}")
            else:
                say(f"{result.id}: B1 đã nhận {result.item['file_name']}")
            for notice in result.notices:
                say(f"{result.id}:   {notice}")
        for catalog_id in run.not_due:
            say(f"{catalog_id}: không nhận, download_status không phải da_tai hoặc da_duyet")
        for catalog_id in run.pending:
            code = BLOCKED
            say(f"{catalog_id}: B1 không chạy: lần duyệt đang ghi dở, chạy lại approve trước")
    if runs:  # the same for every run over one inbox
        say(f"Bỏ qua {runs[0].skipped} dòng bo_qua")
        for name in runs[0].extra_files:
            say(f"File thừa của dòng bo_qua: {name}")
        for name in runs[0].unmatched:
            say(f"File không khớp mã nào trong danh mục: {name}")
    return code


def step_b2(env: Env, ids: list[str] | None) -> int:
    code = DONE
    for catalog_id in _targets(env, ids):
        folder = env.folder(catalog_id)
        if not (folder / "intake.json").is_file():
            say(f"{catalog_id}: bỏ qua B2, chưa qua B1")
            code = BLOCKED
            continue
        try:
            [result] = extract([catalog_id], root=env.root).results
        except Exception as error:
            failure(catalog_id, error)
            code = BLOCKED
            continue
        stopped = (read_json(folder / "structure.json") or {}).get("stopped")
        if result.status == "not_run":
            say(f"{catalog_id}: bỏ qua B2: {result.reason}")
            code = BLOCKED
        elif stopped:
            say(f"{catalog_id}: B2 DỪNG {stopped['code']}: {stopped['detail']}")
            code = BLOCKED
        else:
            say(f"{catalog_id}: B2 {'không đổi' if result.status == 'unchanged' else 'đã ghi'}")
        for note in result.notes:
            say(f"{catalog_id}:   {note}")
    return code


def _not_ready(env: Env, catalog_id: str) -> str:
    """Why B4 cannot run on this work item, or an empty string."""
    folder = env.folder(catalog_id)
    for name, step in (("intake.json", "B1"), ("structure.json", "B2")):
        record = read_json(folder / name)
        if record is None:
            return f"chưa qua {step} (thiếu hoặc hỏng {name})"
        if record.get("stopped"):
            return f"{step} đã dừng: {record['stopped'].get('code')}"
    if approval_pending(folder):
        return "lần duyệt đang ghi dở, chạy lại approve trước"
    return ""


def step_b4(env: Env, ids: list[str] | None) -> int:
    code = DONE
    for catalog_id in _targets(env, ids):
        why = _not_ready(env, catalog_id)
        if why:
            say(f"{catalog_id}: bỏ qua B4: {why}")
            code = BLOCKED
            continue
        folder = env.folder(catalog_id)
        try:
            report = run_b4(folder, env.catalog_path(catalog_id), env.relations_path(), today=env.today)
            write_report_md(folder / "report.md", report)
        except Exception as error:
            failure(catalog_id, error)
            code = BLOCKED
            continue
        blocks = sum(e["severity"] == "block" for e in report["items"])
        say(f"{catalog_id}: B4 {'đạt' if report['passed'] else 'CÒN MỤC CHẶN'}: {blocks} block, "
            f"{len(report['items']) - blocks} warn")
        if blocks:
            code = BLOCKED
    return code


def step_run(env: Env, ids: list[str] | None) -> int:
    """B1, then B2, then B4 for the documents that already have `proposed.meta.json`.

    An approved row goes on only when it was asked for by id and its files differ from the approved ones.
    """
    code = step_b1(env, ids)
    rows = env.rows()
    env.work.mkdir(exist_ok=True)
    wanted = sorted(p.parent.name for p in env.work.glob("*/intake.json")) if ids is None else dict.fromkeys(ids)
    def goes_on(catalog_id: str) -> bool:
        folder, status = env.folder(catalog_id), rows.get(catalog_id, {}).get("download_status")
        if not (folder / "intake.json").is_file() or status == _SKIP or approval_pending(folder):
            return False
        return status != _DONE_ROW or (ids is not None and retake(env.root, folder) is not False)

    received = [i for i in wanted if goes_on(i)]
    if not received:
        return code
    code = max(code, step_b2(env, received))
    proposed = [i for i in received if (env.folder(i) / "proposed.meta.json").is_file()]
    return max(code, step_b4(env, proposed)) if proposed else code
