"""Files of the inbox: match them to catalog rows and choose the one to read (spec 002 T016, data-model §12).

Pure reading: nothing in the inbox is ever changed. A file that matches no catalog id is returned apart, never
guessed.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from intake.file_kind import inspect, match_id

_SUFFIXES = {".docx": "docx", ".doc": "doc", ".pdf": "pdf", ".html": "html", ".htm": "html"}
# `{id}_pl01.docx`, `{id}_mau02.docx`: a separate appendix or form, never the text of the document itself.
_APPENDIX = re.compile(r"[ _.\-]*(pl|mau)[ _\-]*[0-9]+", re.IGNORECASE)
# `{id}_p1.docx`, `{id}_p2.docx`: one document published in several files (FR-012).
_PART = re.compile(r"[ _.\-]+p[ _\-]*([0-9]+)(?![A-Za-z0-9])", re.IGNORECASE)
# Ranks of data-model §12; a converted `.doc` counts as docx but a real docx goes first.
DOCX, DOC, PDF, MIXED, SCAN = range(5)


@dataclass(frozen=True)
class InboxFile:
    path: Path
    name: str  # relative to the group folder, with `/`
    sha256: str
    kind: str  # docx, doc, pdf, html, appendix, other

    @property
    def order(self) -> tuple[str, str]:
        return self.path.name, self.name


@dataclass(frozen=True)
class Candidate:
    """A file that could hold the text. `result` is the agreed file kind (FR-025), `None` when there is none."""

    file: InboxFile
    result: str | None
    parts: tuple[Candidate, ...] = ()  # parts 2.. of a document in several files; `file` is part 1

    @property
    def members(self) -> tuple[Candidate, ...]:
        return (self, *self.parts)

    @property
    def rank(self) -> int | None:
        """The rank of the worst part; `None` when one of them cannot be used."""
        ranks = [member.own_rank() for member in self.members]
        return None if None in ranks else max(ranks)

    def own_rank(self) -> int | None:
        if self.file.kind == "doc":
            return DOC
        if self.result == "chu":
            return DOCX if self.file.kind == "docx" else PDF
        return {"lan_lon": MIXED, "scan": SCAN, "scan_co_chu": SCAN}.get(self.result)


def scan_folder(folder: Path, ids: set[str]) -> tuple[dict[str, list[InboxFile]], list[str]]:
    """`(files by catalog id, names that match no id)`, both sorted by file name."""
    found: dict[str, list[InboxFile]] = {}
    unmatched: list[str] = []
    paths = [p for p in folder.rglob("*") if p.is_file()] if folder.is_dir() else []
    for path in sorted(paths, key=lambda p: (p.name, p.as_posix())):
        relative = path.relative_to(folder)
        # Lock files, hidden files and the asset folder a browser saves beside a page.
        if path.name.startswith(("~$", ".")) or any(part.endswith("_files") for part in relative.parts[:-1]):
            continue
        catalog_id = match_id(path.name, ids)
        if not catalog_id:
            unmatched.append(relative.as_posix())
            continue
        kind = _SUFFIXES.get(path.suffix.lower(), "other")
        if kind in ("docx", "doc", "pdf") and _APPENDIX.match(path.stem[len(catalog_id) :]):
            kind = "appendix"
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        found.setdefault(catalog_id, []).append(InboxFile(path, relative.as_posix(), sha256, kind))
    return found, unmatched


def candidate(file: InboxFile, checks: dict[str, set[tuple[str, str]]]) -> Candidate:
    """Apply the file check. `checks`: sha256 -> {(code result, model result)} from `kiem_dang_file.csv`.

    A PDF needs a row where both agree. A docx is measured here by code; a model result that differs cancels it.
    A `.doc` is measured after conversion.
    """
    rows = checks.get(file.sha256, set())
    if file.kind == "doc":
        return Candidate(file, "doc_cu")
    if file.kind == "docx":
        code = inspect(file.path)["ket_qua"]
        agreed = all(model in ("", code) for _, model in rows)
        return Candidate(file, code if agreed else None)
    results = {code if code == model else None for code, model in rows}
    return Candidate(file, results.pop() if len(results) == 1 else None)


def part_number(file: InboxFile, catalog_id: str) -> int | None:
    found = _PART.match(file.path.stem[len(catalog_id):]) if file.kind in ("docx", "doc", "pdf") else None
    return int(found[1]) if found and int(found[1]) else None


def assemble(candidates: list[Candidate], catalog_id: str) -> tuple[list[Candidate], str]:
    """`(candidates, what is missing)`: the files `_pN` of one extension become one candidate, complete when they run
    from 1 to the highest number seen under any extension. A second file of a number gives a second candidate."""
    singles, sets = [], {}
    for one in candidates:
        number = part_number(one.file, catalog_id)
        if number is None:
            singles.append(one)
        else:
            sets.setdefault(one.file.kind, {}).setdefault(number, []).append(one)
    highest = max((number for found in sets.values() for number in found), default=0)
    missing = []
    for kind, found in sorted(sets.items()):
        absent = [str(number) for number in range(1, highest + 1) if number not in found]
        if absent:
            missing.append(f"bộ {kind} thiếu phần {', '.join(absent)}")
            continue
        choices = [sorted(found[n], key=lambda c: (c.rank is None, c.rank or 0, c.file.order)) for n in sorted(found)]
        first = [options[0] for options in choices]
        picks = [first] + [[*first[:at], other, *first[at + 1:]]
                           for at, options in enumerate(choices) for other in options[1:]]
        singles += [Candidate(pick[0].file, pick[0].result, tuple(pick[1:])) for pick in picks]
    return singles, "; ".join(missing)


def choose_text(candidates: list[Candidate]) -> tuple[Candidate | None, bool]:
    """`(best candidate, tie)` by data-model §12: rank, then file name. Unusable files are never chosen.
    """
    usable = sorted((c for c in candidates if c.rank is not None), key=lambda c: (c.rank, c.file.order))
    if not usable:
        return None, False
    return usable[0], len(usable) > 1 and usable[1].rank == usable[0].rank


def unchecked_blocks(candidates: list[Candidate], best: Candidate | None) -> list[str]:
    """Names of files without an agreed check that could have been the text: only a docx or `.doc` outranks them."""
    if best is not None and best.rank in (DOCX, DOC):
        return []
    return list(dict.fromkeys(m.file.name for c in candidates for m in c.members if m.result is None))
