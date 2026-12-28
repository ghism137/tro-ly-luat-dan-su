"""One entry of the B4 review queue (spec 002 data-model §4, contracts/report.schema.json)."""

from __future__ import annotations

from collections.abc import Mapping

BLOCK = "block"
WARN = "warn"


def item(code: str, key: str, detail: str, *, severity: str = BLOCK, kind: str = "field", **extra) -> dict:
    """A queue entry; `extra` entries that are `None` are left out."""
    out = {"kind": kind, "key": key, "code": code, "severity": severity, "detail": detail}
    out.update({name: value for name, value in extra.items() if value is not None})
    return out


def proof_extra(value: object, provenance: Mapping | None) -> dict:
    """`value`, `method`, `evidence`, `evidence_file` of an entry."""
    proof = provenance or {}
    return {"value": value, "method": proof.get("method"), "evidence": proof.get("evidence"),
            "evidence_file": proof.get("evidence_file")}


def structure_key(error: Mapping) -> str:
    """Key of a `structure_error` entry; B5 matches it with `accepted_issues` (`code`, `detail`)."""
    return f"{error['code']}|{error['detail']}"


def sort_items(items: list[dict]) -> list[dict]:
    return sorted(items, key=lambda i: (i["kind"], i["key"], i["code"], i["severity"], i["detail"]))
