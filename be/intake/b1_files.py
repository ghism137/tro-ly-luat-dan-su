"""Turning one inbox file into the copy B1 keeps (spec 002 T016)."""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

from intake.b1_doc import ConvertError, SofficeMissing
from intake.b1_rows import Stop
from intake.file_kind import inspect

VIETNAM = timezone(timedelta(hours=7))  # one fixed zone, so every machine writes the same `retrieved_at`

Convert = Callable[[Path, Path], Path]


def retrieved_at(path: Path) -> str:
    return datetime.fromtimestamp(int(path.stat().st_mtime), VIETNAM).isoformat()


def convert_doc(source: Path, target: Path | None, convert: Convert) -> bytes:
    """Bytes of the docx made from `source`; `target` is an earlier conversion of the same input, kept as is."""
    if target and target.is_file():
        return target.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        try:
            converted = convert(source, Path(tmp))
        except SofficeMissing:
            raise Stop("soffice_missing", "không có soffice (LibreOffice). Mở file .doc bằng Word, lưu thành .docx "
                        "vào cùng thư mục trong nhap/ rồi chạy lại") from None
        except ConvertError as error:
            raise Stop("convert_failed", f"không chuyển được .doc sang .docx ({error}). Mở bằng Word, lưu thành "
                        ".docx vào nhap/ rồi chạy lại") from None
        kind = inspect(converted)["ket_qua"]
        if kind != "chu":
            raise Stop("unusable_file", f"file .doc sau khi chuyển docx có kết quả kiểm '{kind}', không dùng được")
        return converted.read_bytes()
