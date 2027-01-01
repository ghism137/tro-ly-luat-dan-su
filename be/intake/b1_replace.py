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
from intake.replace import differs, files_of, of_document, undecided
from intake.snapshots import snapshot_problems
from intake.status_affected import folder_of

_TEXT_KINDS = ("docx", "doc", "pdf", "appendix")


def stored_of(root: Path, doc_id: str | None) -> tuple:
    """The records of one document in `van_ban/manifest.jsonl`."""
    rows = read_keyed(root / "van_ban" / "manifest.jsonl", "doc_id")
    return of_document((record for record, _ in rows.values()), doc_id)


def approved_shas(root: Path) -> set[str]:
    """sha256 of every file of the store that B1 chose: main files, parts, separate appendices."""
    rows = read_keyed(root / "van_ban" / "manifest.jsonl", "doc_id")
    return {sha for record, _ in rows.values() for _, sha in file_list(record)}


def _last_approval(folder: Path) -> dict:
    """The finished approval of this work folder; empty when there is none."""
    journal = read_json(folder / "approval.json")
    return journal if journal and journal.get("done") is True else {}


def _another(intake: dict, stored: tuple, approval: dict) -> bool | None:
    """Whether `intake` brings something the approval did not settle; `None`: the store lacks the document."""
    changed = differs(intake, stored, approval.get("left_out"))
    return changed if changed is None else changed or undecided(intake, approval)


def retake(root: Path, folder: Path) -> bool | None:
    """Whether `xu_ly/{id}/` holds another thing than what was approved; `None`: nothing to compare."""
    intake = read_json(folder / "intake.json")
    if intake is None:
        return None
    return _another(intake, stored_of(root, intake.get("doc_id")), _last_approval(folder))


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
        self.approval = _last_approval(out)

    def another(self, intake: dict) -> bool | None:
        return _another(intake, self.stored, self.approval)

    def holds(self) -> bool:
        """`out` has exactly the approved files, as B1 left them, under the downloader the catalog names now."""
        previous = read_json(self.out / "intake.json")
        if not previous or previous.get("stopped") or self.another(previous) is not False:
            return False
        assignee = self.mine.row["assignee"].strip()
        if assignee and assignee != previous.get("crawler"):  # B5 refuses a `crawler` that is not the `assignee`
            return False
        for name, sha in files_of(previous).values():
            path = self.out / name
            if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != sha:
                return False
        return not snapshot_problems(self.out, previous)  # B5 refuses a broken page and sends the reviewer here

    def emptied(self) -> bool:
        """The inbox has no file to read."""
        return not any(f.kind in _TEXT_KINDS for f in self.mine.files)

    def nothing_new(self) -> bool:
        """The inbox is as it was when `out` got the approved files, or it is empty and `out` holds nothing else."""
        if self.emptied():
            previous = read_json(self.out / "intake.json")
            return not previous or not self.another(previous)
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
