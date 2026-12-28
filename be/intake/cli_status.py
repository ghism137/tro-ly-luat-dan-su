"""`python -m intake status`: where each document stands, from its files (data-model §2). Writes nothing.

"cần chạy lại" compares the fingerprint each step stored with the one its inputs give today. For B1 only the
catalog row and the inbox files can be compared, so a B1 stop whose cause is elsewhere (file check, soffice) shows
as unknown.
"""

from __future__ import annotations

from intake import b2_appendix
from intake.b1_replace import retake
from intake.b2_extract import _fingerprint
from intake.b4_run import prepare
from intake.b5_store import read_keyed
from intake.catalog import row_doc_id
from intake.cli_common import BLOCKED, DONE, Env, approval_pending, read_json, say
from intake.inbox import scan_folder
from intake.parts import read_parts

UNKNOWN = "không rõ"
# Cells that approving changes and that B1 and B2 do not read.
_OWNED = ("status", "download_status")


def _b1_stale(env: Env, catalog_id: str, intake: dict, row: dict, files: dict) -> str | None:
    """"b1" when B1's inputs surely changed, `UNKNOWN` when that cannot be told, `None` when they did not."""
    old = intake.get("catalog_row") or {}
    if {k: v for k, v in old.items() if k not in _OWNED} != {k: v for k, v in row.items() if k not in _OWNED}:
        return "b1"
    if env.catalog_path(catalog_id).name == "catalog.csv":
        now = sorted((f.name, f.sha256) for f in files.get(catalog_id, []))
        if now != sorted((e["inbox_name"], e["sha256"]) for e in intake.get("received", [])):
            return "b1"
    return UNKNOWN if intake.get("stopped") else None


def _rerun(env: Env, catalog_id: str, intake: dict, structure: dict | None, report: dict | None, row: dict,
           files: dict) -> str:
    folder = env.folder(catalog_id)
    try:
        stale = _b1_stale(env, catalog_id, intake, row, files)
        if stale:
            return stale
        if structure is not None:
            actual = "+".join(read_parts(folder, intake)[1]) if intake.get("file_name") else ""
            if structure.get("inputs_sha256") != _fingerprint(intake, actual):
                return "b2"
            for entry in intake.get("appendices", ()):
                if not entry["stopped"]:
                    made = read_json(folder / b2_appendix.names(entry)[1]) or {}
                    current = b2_appendix.read_file(folder, entry)[1]
                    if made.get("inputs_sha256") != b2_appendix.fingerprint(intake, entry, current):
                        return "b2"
        if report is not None:
            if structure is None or structure.get("stopped"):
                return "b2"
            inputs, _, _ = prepare(folder, env.catalog_path(catalog_id), env.relations_path(), today=env.today)
            if report.get("inputs_sha256") != inputs.inputs_sha256:
                return "b4"
    except Exception:  # a damaged file: say so rather than guess
        return UNKNOWN
    return "không"


def _line(env: Env, catalog_id: str, row: dict, files: dict) -> tuple[list[str], bool]:
    """The five cells of one document and whether it is stopped or blocked."""
    folder = env.folder(catalog_id)
    approved = row.get("download_status") == "da_duyet" and not _again(env, catalog_id, row)
    intake, structure, report = (read_json(folder / n) for n in ("intake.json", "structure.json", "report.json"))
    if intake is None:
        broken = (folder / "intake.json").exists()
        step = "đã duyệt" if approved else UNKNOWN if broken else "inbox"
        return [catalog_id, step, "intake.json hỏng" if broken else "", "", "-" if approved else UNKNOWN
                if broken else "không"], broken
    stopped, step = "", "received"
    for name, record in (("B1", intake), ("B2", structure)):
        if record and record.get("stopped"):
            stopped, step = f"{name} {record['stopped'].get('code')}", f"dừng {name}"
            break
    counts, blocks = "", 0
    if report:
        items = report.get("items") or []
        blocks = sum(e.get("severity") == "block" for e in items)
        counts = f"{blocks}/{len(items) - blocks}"
    if not stopped:
        if report:
            step = "needs_review" if blocks else "checked"
        elif (folder / "proposed.meta.json").is_file():
            step = "proposed"
        elif structure:
            step = "structured"
    if approved:
        step = "approved"
    if approval_pending(folder):
        return [catalog_id, step, "duyệt ghi dở", counts, "approve"], True
    rerun = "-" if approved else _rerun(env, catalog_id, intake, structure, report, row, files)
    return [catalog_id, step, stopped, counts, rerun], bool(stopped or (blocks and not approved))


def _again(env: Env, catalog_id: str, row: dict) -> bool:
    """A row `da_duyet` whose work folder is not what the store approved (data-model §2, §12)."""
    folder = env.folder(catalog_id)
    return row.get("download_status") == "da_duyet" and (folder / "intake.json").is_file() \
        and retake(env.root, folder) is not False


def _stored(env: Env) -> dict[str, dict]:
    """`manifest.jsonl` by `doc_id`."""
    rows = read_keyed(env.root / "van_ban" / "manifest.jsonl", "doc_id")
    return {doc_id: record for doc_id, (record, _) in rows.items()}


def step_status(env: Env, everything: bool) -> int:
    """Rows still to do (`da_tai`, or approved and received again); with `everything` also the other approved ones and
    every work folder."""
    rows = env.rows()
    started = {p.parent.name for p in env.work.glob("*/intake.json")} if env.work.is_dir() else set()
    wanted, stored, lost = [], _stored(env), set()
    for catalog_id, row in sorted(rows.items()):
        status = row.get("download_status")
        if status == "da_duyet" and env.catalog_path(catalog_id).name == "catalog.csv":
            intake = read_json(env.folder(catalog_id) / "intake.json") or {}
            if (intake.get("doc_id") or row_doc_id(row)) not in stored:
                lost.add(catalog_id)
        unfinished = status == "da_duyet" and (
            catalog_id in lost or _again(env, catalog_id, row) or approval_pending(env.folder(catalog_id)))
        if status == "da_tai" or unfinished or (
                everything and status != "bo_qua" and (status == "da_duyet" or catalog_id in started)):
            wanted.append(catalog_id)
    files = scan_folder(env.root / "nhap" / "quy_pham", set(rows))[0]
    # spec 001 FR-011: nobody else has reviewed these
    own = {doc_id for doc_id, record in stored.items() if record.get("self_approved")} if everything else set()
    say("id | bước | dừng vì | block/warn | cần chạy lại")
    code = DONE
    for catalog_id in wanted:
        cells, bad = _line(env, catalog_id, rows[catalog_id], files)
        if rows[catalog_id].get("download_status") == "da_duyet" and row_doc_id(rows[catalog_id]) in own:
            cells[1] += " (tự duyệt)"
        if catalog_id in lost:
            cells[2], bad = cells[2] or "manifest thiếu văn bản", True
        say(" | ".join(cells))
        for entry in (read_json(env.folder(catalog_id) / "intake.json") or {}).get("appendices", ()):
            if entry["stopped"] and (rows[catalog_id].get("download_status") != "da_duyet"
                                     or _again(env, catalog_id, rows[catalog_id])):
                say(f"  phụ lục {entry['doc_id']} không dùng được ({entry['stopped']['code']}): thay file trong nhap/ "
                    "rồi chạy B1, hoặc accept kèm note khi duyệt")
        if bad:
            code = BLOCKED
    skipped = sum(r.get("download_status") == "bo_qua" for r in rows.values())
    if skipped:
        say(f"Bỏ qua {skipped} dòng bo_qua")
    return code
