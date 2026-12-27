"""B4 and B5 on separate appendices: every reason ingestion would block one shows before approval (spec 002 FR-034).

An error a person can explain has the key `plNN|code|detail`; `appendix_unusable` stands for a file that cannot be
read at all. Errors in `FATAL` block ingestion whatever `accepted_issues` says, so B5 refuses them.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from ingestion.v2_appendix import LOST_TEXT, UNUSABLE, content_errors
from intake.b2_appendix import names
from intake.b4_items import BLOCK, WARN, item
from intake.structure import parse_document

FATAL = frozenset({*LOST_TEXT, "page_needs_ocr", "appendix_outside_text", "appendix_number_mismatch",
                   "appendix_duplicate_locator"})


@dataclass(frozen=True)
class Appendix:
    entry: Mapping  # of `intake.json` `appendices`
    structure: Mapping | None
    text: str

    @property
    def place(self) -> str:
        return self.entry["doc_id"].rsplit("__", 1)[1]


def load(folder: Path, intake: Mapping) -> tuple[Appendix, ...]:
    out = []
    for entry in intake.get("appendices", ()):
        structure, text = None, ""
        if not entry["stopped"]:
            text_name, structure_name = names(entry)
            if (folder / structure_name).is_file():
                structure = json.loads((folder / structure_name).read_text(encoding="utf-8-sig"))
            if (folder / text_name).is_file():
                text = (folder / text_name).read_bytes().decode("utf-8")
        out.append(Appendix(entry, structure, text))
    return tuple(out)


def work_files(intake: Mapping) -> list[str]:
    """Files of B2 for the appendices: inputs of B4 and B5."""
    return [name for entry in intake.get("appendices", ()) if not entry["stopped"] for name in names(entry)]


def unusable(appendix: Appendix) -> str | None:
    """Why the appendix cannot enter the store at all."""
    stop = appendix.entry["stopped"] or (appendix.structure or {}).get("stopped")
    return stop["detail"] if stop else None


def _stale(appendix: Appendix, catalog_id: str) -> bool:
    record = appendix.structure
    return record is None or (record.get("id"), record.get("doc_id")) != (catalog_id, appendix.entry["doc_id"])


def errors_of(appendix: Appendix, parent: str, consolidates: str | None, main_nodes: list) -> list[tuple[str, str]]:
    """(code, detail) of a readable appendix, with the details ingestion compares to `accepted_issues`."""
    record, doc_id = appendix.structure, appendix.entry["doc_id"]
    found = [(e["code"], e["detail"]) for e in record["errors"]]
    parsed = parse_document(appendix.text, "standard", appendix_of={parent, consolidates} - {None})
    found += [(e["code"], e["detail"]) for e in parsed.errors]
    found += content_errors(doc_id, appendix.text, record["nodes"])
    if any(node["locator"] == appendix.place for node in main_nodes):
        found.append(("appendix_duplicate_locator",
                      f"{appendix.place} đã có ngay trong file văn bản chính, chunk_id sẽ trùng"))
    return list(dict.fromkeys(found))


def appendix_items(intake: Mapping, main_structure: Mapping, appendices: tuple, meta: Mapping) -> list[dict]:
    out = []
    for appendix in appendices:
        place = appendix.place
        if (reason := unusable(appendix)) is not None:
            out.append(item(
                "structure_error", f"{place}|{UNUSABLE}|{reason}", f"Phụ lục {place} "
                f"({appendix.entry['inbox_name']}) không dùng được: {reason}. Thay file trong nhap/ rồi chạy lại B1, "
                "B2, B4; hoặc accept kèm note để nhập văn bản mà không có phụ lục này", kind="document"))
            continue
        if _stale(appendix, intake["id"]):
            out.append(item("stale_input", f"{place}|structure", f"Phụ lục {place} chưa qua B2, chạy lại B2 rồi B4",
                            kind="document"))
            continue
        for code, detail in errors_of(appendix, intake["doc_id"], meta.get("consolidates"), main_structure["nodes"]):
            todo = ". Không cho qua bằng accept được: sửa file trong nhap/ rồi chạy lại B1, B2, B4" \
                if code in FATAL else ""
            out.append(item("structure_error", f"{place}|{code}|{detail}", f"Phụ lục {place}: {detail}{todo}",
                            severity=BLOCK, kind="document"))
        if any(i["code"] == "pdf_table_raw" for i in appendix.structure["issues"]):
            out.append(item("checklist", f"{place}|pdf_table_raw", f"Phụ lục {place}: bảng lấy từ PDF, cần so với bản "
                            "PDF", severity=WARN, kind="document"))
    return out
