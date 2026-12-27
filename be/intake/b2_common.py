"""Helpers B2 shares between a document and its separate appendices."""

from __future__ import annotations

import json
from pathlib import Path

from ingestion.v2_appendix import LOST_TEXT
from intake.structure import Parsed, flatten
from intake.textdoc import TextDoc


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def footnotes(doc: TextDoc, parsed: Parsed) -> list[dict]:
    nodes = flatten(parsed.nodes)
    out = []
    for note in doc.footnotes:
        at = doc.text.find(note["marker"])
        inside = [n for n in nodes if at >= 0 and n["char_start"] <= at < n["char_end"]]
        out.append({**note, "anchor": inside[-1]["locator"] if inside else None})
    return out


def warnings(doc: TextDoc) -> tuple[list[dict], list[dict]]:
    """(errors, issues) of the reader's warnings `code[:detail]`."""
    errors, issues = [], []
    for warning in doc.warnings:
        code, _, detail = warning.partition(":")
        if code in LOST_TEXT:  # the chunker blocks on these too
            errors.append({"code": code, "detail": f"{detail or 1} chỗ có nội dung không đọc được thành chữ"})
        else:
            issues.append({"code": code, "detail": detail})
    return errors, issues
