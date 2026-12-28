"""B1 on an approved row asked for by id (spec 002 FR-012, data-model §12): what the store and `xu_ly/` already hold.

Nothing is written here.
"""

from __future__ import annotations

import hashlib
import zipfile
from pathlib import Path

from intake.b1_files import Convert
from intake.b1_rows import Row
from intake.b5_store import read_keyed
from intake.cli_common import read_json
from intake.parts import file_list
from intake.replace import differs, files_of, of_document
from intake.status_affected import folder_of

_TEXT_KINDS = ("docx", "doc", "pdf", "appendix")


def stored_of(root: Path, doc_id: str | None) -> tuple:
    """The records of one document in `van_ban/manifest.jsonl`."""
    rows = read_keyed(root / "van_ban" / "manifest.jsonl", "doc_id")
    return of_document((record for record, _ in rows.values()), doc_id)


def retake(root: Path, folder: Path) -> bool | None:
    """Whether `xu_ly/{id}/` holds files other than the approved ones; `None`: nothing to compare."""
    intake = read_json(folder / "intake.json")
    return None if intake is None else differs(intake, stored_of(root, intake.get("doc_id")))


def _content(path: Path) -> dict[str, bytes] | None:
    """The parts of a docx without its properties, which a conversion stamps anew."""
    try:
        with zipfile.ZipFile(path) as archive:
            return {n: archive.read(n) for n in archive.namelist() if not n.startswith("docProps/")}
    except (OSError, zipfile.BadZipFile):
        return None


class Approved:
    """The approved version of one row and the work folder `out`."""

    def __init__(self, root: Path, mine: Row, out: Path):
        self.root, self.mine, self.out = root, mine, out
        self.stored = stored_of(root, mine.doc_id)

    def holds(self) -> bool:
        """`out` has exactly the approved files, as B1 left them."""
        previous = read_json(self.out / "intake.json")
        if not previous or previous.get("stopped") or differs(previous, self.stored) is not False:
            return False
        for name, sha in files_of(previous).values():
            path = self.out / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                return False
        return True

    def stranded(self) -> str:
        """What to tell when the inbox has nothing to read and `out` still holds another attempt than the approved."""
        if any(f.kind in _TEXT_KINDS for f in self.mine.files):
            return ""
        previous = read_json(self.out / "intake.json")
        if not previous or not differs(previous, self.stored):
            return ""
        return (f"nhap/ không còn file văn bản nào của mã này, xu_ly/ đang giữ lượt nhận lại khác bản đã duyệt; không "
                f"ghi gì. Muốn về bản cũ thì đặt lại file đã duyệt vào nhap/ rồi chạy b1 {self.mine.row['id']}")

    def nothing_new(self) -> bool:
        """No file to read, or the inbox is as it was when `out` got the approved files."""
        if not any(f.kind in _TEXT_KINDS for f in self.mine.files):
            return True
        if not self.holds():
            return False
        received = read_json(self.out / "intake.json")["received"]
        return sorted((e["inbox_name"], e["sha256"]) for e in received) == \
            sorted((f.name, f.sha256) for f in self.mine.files)

    def converter(self, convert: Convert) -> Convert:
        """`convert`, giving the stored bytes for a `.doc` that converts to the content already approved."""
        stored = [folder_of(self.root, row) / name for row in self.stored for name, _ in file_list(row)
                  if name.endswith(".docx")]

        def run(source: Path, out_dir: Path) -> Path:
            made = convert(source, out_dir)
            content = _content(made)
            for path in stored:
                if content is not None and _content(path) == content:
                    made.write_bytes(path.read_bytes())
                    break
            return made

        return run
