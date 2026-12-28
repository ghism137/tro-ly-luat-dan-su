"""`python -m intake`: the command line of the import pipeline (spec 002 T022, contracts/cli.md).

Run from `be/`. Exit codes: 0 done, 1 a document stopped or an entry still blocks, 2 the command cannot run.
Results go to stdout, the log to stderr.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections.abc import Callable

from data_paths import data_root
from intake.cli_common import BLOCKED, USAGE, Env, UsageError, log
from intake.cli_review import step_approve, step_coverage, step_review
from intake.cli_status import step_status
from intake.cli_steps import step_b1, step_b2, step_b4, step_run

_BATCH = {"b1": step_b1, "b2": step_b2, "b4": step_b4, "run": step_run}
_HELP = {"b1": "nhận file từ nhap/", "b2": "trích chữ và cấu trúc", "b4": "kiểm đề xuất B3",
         "run": "B1, B2, rồi B4 nếu đã có proposed.*"}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m intake", description="Quy trình nhập văn bản (B1-B5).")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in _HELP.items():
        command = commands.add_parser(name, help=text)
        command.add_argument("ids", nargs="*", metavar="id")
        command.add_argument("--all", action="store_true")
    status = commands.add_parser("status", help="bảng trạng thái, không ghi gì")
    status.add_argument("--all", action="store_true", help="gồm cả văn bản đã duyệt")
    commands.add_parser("review", help="xem report, tạo review.json mẫu").add_argument("id")
    approve = commands.add_parser("approve", help="duyệt và ghi kho (B5)")
    approve.add_argument("id")
    approve.add_argument("--by", required=True, help="tên hoặc mã người duyệt, khác người tải (trừ khi --tu-duyet)")
    approve.add_argument("--tu-duyet", action="store_true", help="người duyệt cũng là người tải")
    commands.add_parser("coverage", help="độ phủ danh mục")
    return parser


def _dispatch(args: argparse.Namespace, env: Env) -> int:
    if args.command in _BATCH:
        if bool(args.ids) == args.all:
            raise UsageError("cần mã văn bản hoặc --all, không dùng cả hai")
        return _BATCH[args.command](env, None if args.all else args.ids)
    if args.command == "status":
        return step_status(env, args.all)
    if args.command == "review":
        return step_review(env, args.id)
    if args.command == "approve":
        return step_approve(env, args.id, args.by, args.tu_duyet)
    return step_coverage(env)


def main(argv: list[str] | None = None, *, today: dt.date | None = None, convert: Callable | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        args = _parser().parse_args(argv)
    except SystemExit as stop:  # argparse has already printed why
        return stop.code if isinstance(stop.code, int) else USAGE
    env = Env(data_root(), today or dt.date.today(), convert)
    try:
        if not env.root.is_dir():
            raise UsageError(f"không thấy thư mục dữ liệu {env.root} (đặt Data/ cạnh repo hoặc biến DATA_ROOT)")
        return _dispatch(args, env)
    except (UsageError, FileNotFoundError) as error:
        log(f"Không chạy được: {error}")
        return USAGE
    except (OSError, ValueError) as error:
        log(f"Không chạy được: {type(error).__name__}: {error}")
        return BLOCKED


if __name__ == "__main__":
    raise SystemExit(main())
