"""Deterministic JSON and JSONL output, replaced atomically (spec 002 T005, research R9).

The same data gives the same bytes: sorted keys, UTF-8, `\n` line ends and no run time added. A file is written
beside its target and then renamed over it, so a failure leaves the old file as it was.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections.abc import Iterable
from pathlib import Path

# Legal inside a JSON string, but `str.splitlines` would cut a JSONL line at them.
_LINE_BREAKS = str.maketrans({c: f"\\u{ord(c):04x}" for c in "\x85\u2028\u2029"})


def _encode(value: object, indent: int | None = None) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=indent)


def write_bytes_atomic(path: Path, data: bytes) -> None:
    """Write `data` to a temporary file in the target folder, then `os.replace` it over `path`."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        if path.exists():
            shutil.copymode(path, temporary)
        else:
            temporary.chmod(0o644)  # mkstemp makes the file private
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def write_json(path: Path, value: object) -> None:
    write_bytes_atomic(path, encode_json(value))


def encode_line(row: object) -> str:
    """One JSONL line, without the line end."""
    return _encode(row).translate(_LINE_BREAKS)


def encode_json(value: object) -> bytes:
    """The bytes `write_json` writes."""
    return (_encode(value, indent=2) + "\n").encode("utf-8")


def write_jsonl(path: Path, rows: Iterable[object]) -> None:
    """One line per row, in the order given: sorting by key is up to the caller."""
    text = "".join(encode_line(row) + "\n" for row in rows)
    write_bytes_atomic(path, text.encode("utf-8"))


def inputs_sha256(paths: Iterable[Path]) -> str:
    """Fingerprint of a step's input files: each file name and its content.

    Folders and the order of `paths` do not count, so moving the data root or listing files differently does not
    make a result stale. A missing file raises.
    """
    entries = sorted((Path(p).name, hashlib.sha256(Path(p).read_bytes()).hexdigest()) for p in paths)
    return hashlib.sha256(_encode(entries).encode("utf-8")).hexdigest()
