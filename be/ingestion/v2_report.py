"""IngestReport of one run of `v2_chunker` (spec 002 T032, T075, T077; FR-007, FR-026, FR-035, FR-037,
data-model §9).

    report = build_report(result, catalog=rows_or_None, as_of=day, chunks_sha256=digest, options=opts)
    write_report(path, report)

The same input on the same day gives the same bytes. Names and numbers of documents are listed; long text (reasons
may quote a document) is cut.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict
from datetime import date
from pathlib import Path

from intake.jsonio import write_json
from intake.structure import PARSER_VERSION

from .v2_gaps import find_gaps
from .v2_guidance import with_days_remaining
from .v2_split import Options
from .v2_status import outdated_statuses

REPORT_NAME = "ingestion_v2_report.json"
GAP_WARNINGS = ("amender_not_ingested", "current_text_missing", "possible_replacement", "amendment_position_unknown",
                "amending_clause_expired", "amending_clause_unresolved", "status_outdated", "guidance_pending")
_MAX_TEXT = 300
_LEVELS = re.compile(r"d[0-9]+(?:dd|[a-z])?(?P<khoan>k[0-9]+(?:dd|[a-z])?(?:-k[0-9]+(?:dd|[a-z])?)?)?"
                     r"(?P<diem>p[a-z]{1,2}(?:-p[a-z]{1,2})?)?")


def build_report(result, *, catalog: list[dict] | None, as_of: date, chunks_sha256: str, options: Options) -> dict:
    """`result`: a `v2_build.BuildResult`; `catalog`: rows of `catalog.csv`, `None` when it cannot be read."""
    warnings = list(result.warnings)
    if catalog is None:
        warnings.append({"code": "catalog_unavailable",
                         "detail": "không đọc được catalog.csv: FR-035 chỉ xét relations.jsonl"})
    outdated, unchecked = outdated_statuses(result, as_of)
    warnings += unchecked
    guidance_pending = with_days_remaining(getattr(result, "guidance_pending", ()), as_of)
    minor_count = getattr(result, "guidance_minor_changes_count", 0)
    gaps = {**find_gaps(result, catalog, as_of), "status_outdated": outdated, "guidance_pending": guidance_pending}
    counts = Counter(warning["code"] for warning in warnings)
    counts.update({code: len(gaps[code]) for code in GAP_WARNINGS if gaps[code]})
    return _cut({
        "as_of": as_of.isoformat(),
        "chunks_sha256": chunks_sha256,
        "settings": {"strategy": options.strategy, "max_chars": options.max_chars, "min_chars": options.floor,
                     "solid_max_chars": options.solid_max, "parser_version": PARSER_VERSION},
        "documents": {"read": result.documents, "built": len(result.built), "blocked": len(result.blocked),
                      "skipped": len(result.skipped)},
        "blocked_documents": [asdict(item) for item in result.blocked],
        "blocked_lines": [asdict(item) for item in result.blocked_lines],
        "skipped_documents": result.skipped,
        "chunks": _chunks(result),
        "duplicates": {"dropped_count": len(result.dropped), "dropped": [asdict(item) for item in result.dropped],
                       "repeated_in_document_count": sum(map(len, result.repeated)),
                       "repeated_in_document": result.repeated,
                       "cross_family_group_count": result.cross_family_groups},
        "warning_counts": dict(counts),
        "warnings": warnings,
        "guidance_minor_changes_count": minor_count,
        **gaps,
    })


def write_report(path: Path, report: dict) -> None:
    write_json(path, report)


def _chunks(result) -> dict:
    urls = {meta["doc_id"]: meta.get("source_url") for meta in result.manifest.documents}
    levels = dict.fromkeys(("dieu", "khoan", "diem", "phu_luc"), 0)
    merged, untitled = 0, []
    for chunk in result.chunks:
        position = chunk["chunk_id"].split("#", 1)[1].split("~")[0]
        match = _LEVELS.fullmatch(position)
        if not match:
            levels["phu_luc"] += 1
            continue
        level = "diem" if match["diem"] else "khoan" if match["khoan"] else "dieu"
        levels[level] += 1
        # A unit below the article that opens with the heading line took the title-only piece with it (FR-005).
        merged += level != "dieu" and chunk["content"].startswith("Điều ")
        if not chunk.get("article_title"):
            untitled.append(chunk["chunk_id"])
    return {"total": len(result.chunks), "by_level": levels, "heading_merged": merged,
            "with_table": sum(chunk["has_table"] for chunk in result.chunks),
            "missing_article_title": untitled,
            "missing_source_url": [c["chunk_id"] for c in result.chunks if not urls.get(c["doc_id"])]}


def _cut(value):
    if isinstance(value, str):
        value = value.encode("utf-8", "backslashreplace").decode("utf-8")  # a blocked line may hold a lone surrogate
        return value if len(value) <= _MAX_TEXT else value[:_MAX_TEXT] + "…"
    if isinstance(value, dict):
        return {key: _cut(item) for key, item in value.items()}
    return [_cut(item) for item in value] if isinstance(value, list) else value
