"""The saved source pages of a work item, held against what B1 recorded (spec 002 FR-017)."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from pathlib import Path


def snapshot_problems(folder: Path, intake: Mapping) -> list[str]:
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
