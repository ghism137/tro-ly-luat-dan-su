"""Shared pieces of `python -m intake` (spec 002 T022, contracts/cli.md): data folder, ids, output."""

from __future__ import annotations

import datetime as dt
import json
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from intake.b5_store import CATALOGS, catalog_name
from intake.catalog import read_catalog

DONE, BLOCKED, USAGE = 0, 1, 2  # exit codes of contracts/cli.md
_DETAIL_LIMIT = 300


class UsageError(Exception):
    """The command cannot run: exit code 2."""


@dataclass
class Env:
    root: Path
    today: dt.date
    convert: Callable | None = None  # `.doc` -> `.docx`; `None`: soffice

    @property
    def work(self) -> Path:
        return self.root / "xu_ly"

    def folder(self, catalog_id: str) -> Path:
        return self.work / catalog_id

    def catalog_path(self, catalog_id: str) -> Path:
        return self.root / "danh_muc" / catalog_name(catalog_id)

    def relations_path(self) -> Path:
        return self.root / "van_ban" / "relations.jsonl"

    def require(self, name: str) -> None:
        if not (self.root / name).is_dir():
            raise UsageError(f"thiếu thư mục {name}/ trong {self.root} (đặt Data/ cạnh repo hoặc biến DATA_ROOT)")

    def rows(self) -> dict[str, dict]:
        """Every catalog row by id: `catalog.csv`, then the court catalogs that exist."""
        self.require("danh_muc")
        out: dict[str, dict] = {}
        for name in ("catalog.csv", *CATALOGS.values()):
            path = self.root / "danh_muc" / name
            if name != "catalog.csv" and not path.exists():
                continue
            try:
                for row in read_catalog(path):
                    if row["id"] in out:
                        raise UsageError(f"mã {row['id']} lặp trong danh mục")
                    out[row["id"]] = row
            except (OSError, ValueError) as error:
                raise UsageError(f"không đọc được danh_muc/{name}: {error}") from None
        return out


def check_ids(ids: Iterable[str], known: Iterable[str]) -> list[str]:
    wanted, known = list(dict.fromkeys(ids)), set(known)
    unknown = [i for i in wanted if i not in known]
    if unknown:
        raise UsageError(f"mã không có trong danh mục: {', '.join(unknown)}")
    return wanted


def say(line: str = "") -> None:
    print(line)


def log(line: str) -> None:
    print(line, file=sys.stderr)


def failure(catalog_id: str, error: Exception) -> None:
    """One document failed; the others go on. No traceback."""
    log(f"{catalog_id}: LỖI {type(error).__name__}: {str(error)[:_DETAIL_LIMIT]}")


def read_json(path: Path) -> dict | None:
    """A JSON object written by an earlier step; `None` when it is missing or unreadable."""
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def approval_pending(folder: Path) -> bool:
    """`approve` stopped while writing: only running it again may change this work item."""
    path = folder / "approval.json"
    if not path.exists():
        return False
    journal = read_json(path)
    return journal is None or journal.get("done") is not True
