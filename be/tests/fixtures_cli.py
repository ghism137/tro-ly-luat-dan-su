"""Run `python -m intake` inside the test process, on the data folder of the test."""

from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
from unittest import mock

from intake.__main__ import main


def run_cli(root: Path, *argv: str, **options) -> tuple[int, str, str]:
    """`(exit code, stdout, stderr)` with `DATA_ROOT` set to `root`."""
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.dict(os.environ, {"DATA_ROOT": str(root)}), contextlib.redirect_stdout(out), \
            contextlib.redirect_stderr(err):
        code = main(list(argv), **options)
    return code, out.getvalue(), err.getvalue()
