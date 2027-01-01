"""`report.json` → `report.md`: what the reviewer reads before `approve` (spec 002 T020, data-model §4).

Pure and deterministic. Every string that comes from the document or an agent goes into a code span, so it cannot
add links, HTML, headings or table cells. A report that does not match `report.schema.json` raises `ReportError`.
A code without a Vietnamese name and an unknown meta key are still printed.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from intake.b5_fields import blank_fields
from intake.ids import resolves_suffix
from intake.jsonio import write_bytes_atomic
from intake.report_codes import CODES, UNKNOWN_CODE, advice
from intake.schemas import validate

VALUE_LIMIT = 300
EVIDENCE_LIMIT = 2000  # the longest quote the data contract allows (that of `consolidated_through`)

_LINK_CODES = {"source_mismatch", "missing_required", "status_conflict", "status_unconfirmed", "suspension",
               "own_expiry_missing"}
# A decision on these covers every sentence their detail quotes, so none is cut off.
_WHOLE_DETAIL = {"expiry_with_exception", "own_expiry_missing"}
_OTHERS = "status|"  # keys of the other documents whose status approving would change (b4_affected)
_KINDS = {"field": "trường", "relation": "quan hệ", "document": "cả văn bản"}
_RELATIONS = {"amends": "sửa đổi", "supplements": "bổ sung", "repeals": "bãi bỏ", "replaces": "thay thế",
              "guides": "hướng dẫn", "consolidates": "hợp nhất", "suspends": "tạm ngưng",
              "reschedules": "đổi ngày hiệu lực", "ends_guidance": "hết hiệu lực theo văn bản được hướng dẫn",
              "continues": "tiếp tục có hiệu lực"}
_META = {
    "doc_id": "Mã văn bản", "official_number": "Số hiệu", "doc_type": "Loại", "issuer": "Cơ quan ban hành",
    "signers": "Người ký", "official_title": "Tên đầy đủ", "short_name": "Tên ngắn", "issued_date": "Ngày ban hành",
    "valid_from": "Hiệu lực từ", "valid_to": "Hiệu lực đến", "effective_exceptions": "Hiệu lực riêng",
    "expiry_exceptions": "Ngoại lệ hết hiệu lực", "retroactive": "Hiệu lực trở về trước",
    "status": "Tình trạng", "status_checked_at": "Ngày kiểm tình trạng", "domain": "Lĩnh vực", "groups": "Nhóm",
    "source_url": "Trang nguồn",
}
_URL = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")


class ReportError(ValueError):
    """The input is not a report of B4."""


def _flat(text: str) -> str:
    """One line; control and invisible characters are shown, not obeyed."""
    text = " ".join(text.split())
    return "".join(f"\\u{ord(c):04x}" if unicodedata.category(c) in ("Cc", "Cf", "Cs") else c for c in text)


def _code(value: object, limit: int | None = VALUE_LIMIT, cell: bool = False) -> str:
    if value is None or value == "":
        return "(để trống)"
    text = _flat(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True))
    note = ""
    if limit is not None and len(text) > limit:
        note = f" (đã cắt, còn {len(text) - limit} ký tự; xem report.json)"
        text = text[:limit] + "…"
    fence = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if not text or text.startswith("`") or text.endswith("`") else ""
    if cell:
        text = text.replace("|", "\\|")
    return f"{fence}{pad}{text}{pad}{fence}{note}"


def _link(url: str) -> str:
    """A clickable link only when no character can leave the angle brackets; never cut."""
    return f"<{url}>" if _URL.fullmatch(url) else _code(url, limit=None)


def _quote(source: dict) -> str:
    if not source.get("evidence") and not source.get("evidence_file"):
        return "không có câu trích"
    return f"trích {_code(source.get('evidence'), EVIDENCE_LIMIT)} trong file {_code(source.get('evidence_file'))}"


def _item(item: dict, meta: dict) -> list[str]:
    limit = None if item["code"] in _WHOLE_DETAIL else VALUE_LIMIT
    lines = [f"- {_code(item['key'], limit=None)} ({_KINDS[item['kind']]}): {_code(item['detail'], limit)}"]
    if "value" in item:
        lines.append(f"  - Giá trị: {_code(item['value'])}")
    if "catalog_value" in item:
        lines.append(f"  - Trong danh mục: {_code(item['catalog_value'])}")
    if "evidence" in item or "evidence_file" in item:
        lines.append(f"  - Bằng chứng: {_quote(item)}")
    if "method" in item:
        lines.append(f"  - Nguồn giá trị: {_code(item['method'])}")
    url = item.get("source_url")
    if not url and item["code"] in _LINK_CODES:
        url = meta.get("source_url")
        if not isinstance(url, str) or not url:
            lines.append("  - Mở link: báo cáo không có địa chỉ trang nguồn; tìm trong danh mục.")
    if isinstance(url, str) and url:
        lines.append(f"  - Mở link: {_link(url)}")
    return lines


def _by_target(items: list[dict]) -> list[str]:
    """`unknown_target`, one line per target document; every key stays, since `review.json` matches on it."""
    targets: dict[str, list[str]] = {}
    for item in items:
        parts = item["key"].split("|")
        targets.setdefault(parts[-1].split("#")[0], []).append(item["key"])
    return [f"- {_code(target, limit=None)}: {len(keys)} quan hệ; key: "
            + ", ".join(_code(key, limit=None) for key in keys) for target, keys in targets.items()]


def _section(title: str, items: list[dict], meta: dict, severity: str,
             blank: frozenset[str] = frozenset()) -> list[str]:
    if not items:
        return []
    order = list(CODES)
    codes = sorted({i["code"] for i in items}, key=lambda c: (order.index(c) if c in CODES else len(order), c))
    lines = ["", f"## {title} ({len(items)})"]
    for code in codes:
        group = [i for i in items if i["code"] == code]
        name, action = CODES.get(code, UNKNOWN_CODE)
        lines += ["", f"### {name} (mã `{code}`, {len(group)} mục)"]
        if code == "unknown_target":
            lines += ["", f"Việc cần làm: {action}", "", *_by_target(group)]
            continue
        said = None
        ordered = sorted(group, key=lambda i: advice(i, action, blank))  # stable: order within one action stays
        for item in ordered:
            if (todo := advice(item, action, blank)) != said:
                said = todo
                lines += ["", f"Việc cần làm: {todo}", ""]
            if code == "agent_value" and severity == "warn":  # value and quote are in the agent section
                url = item.get("source_url")
                link = f" Mở link: {_link(url)}" if url else ""
                lines.append(f"- {_code(item['key'], limit=None)}: {_code(item['detail'])}{link}")
            else:
                lines += _item(item, meta)
    return lines


def _others(items: list[dict]) -> list[str]:
    """Their own section, first: nothing has to be decided, yet approving rewrites those documents."""
    if not items:
        return []
    lines = ["", f"## Văn bản khác bị đổi trạng thái hoặc cần xem ({len(items)})", "",
             "Duyệt văn bản này thì máy ghi các thay đổi dưới đây; mục ghi \"giữ nguyên\" thì không đổi. Không cần "
             "quyết định, không `override` hay `drop` được. Thấy sai thì `drop` quan hệ gây ra nó, đừng duyệt khi chưa "
             "rõ.", ""]
    for item in items:
        lines += _item(item, {})
    return lines


def _provenance(meta: dict) -> dict:
    value = meta.get("provenance")
    return value if isinstance(value, dict) else {}


def _end(relation: dict, side: str) -> str:
    return f"{relation[f'{side}_doc_id']}#{relation[f'{side}_locator'] or ''}"


def _agent_rows(report: dict) -> list[str]:
    """Every value an agent read: from the merged meta, the relations and the queue (spec 001 FR-016)."""
    meta = report["merged_meta"]
    entries = [(name, meta.get(name), source) for name, source in sorted(_provenance(meta).items())]
    for field_name in ("effective_exceptions", "expiry_exceptions", "retroactive"):
        exceptions = meta.get(field_name)
        for index, row in enumerate(exceptions if isinstance(exceptions, list) else []):
            if isinstance(row, dict):
                value = {k: v for k, v in row.items() if k != "provenance"}
                entries.append((f"{field_name}[{index}]", value, row.get("provenance")))
    for relation in report["relations"]:
        key = (f"{relation['type']}|{_end(relation, 'source')}|{_end(relation, 'target')}"
               + resolves_suffix(relation["type"], relation.get("resolves")))
        entries.append((key, None, relation["provenance"]))
        if relation.get("effective_to_provenance"):
            entries.append((f"{key} (effective_to)", relation.get("effective_to"), relation["effective_to_provenance"]))
        for index, exc in enumerate(relation.get("exceptions") or ()):
            entries.append((f"{key}.exceptions[{index}]", {k: v for k, v in exc.items() if k != "provenance"},
                            exc.get("provenance")))
    entries = [e for e in entries if isinstance(e[2], dict) and e[2].get("method") == "agent"]
    for item in report["items"]:
        if item.get("method") != "agent" and item["code"] != "agent_value":
            continue
        if not any(e[0] == item["key"] and item.get("value") in (None, e[1]) for e in entries):
            entries.append((item["key"], item.get("value"), item))
    rows = []
    for key, value, source in entries:
        shown = f" = {_code(value)}" if value is not None else ""
        agent = f", agent {_code(source['agent'])}" if source.get("agent") else ""
        rows.append(f"- {_code(key, limit=None)}{shown}: {_quote(source)}{agent}")
    return rows


def _meta_table(meta: dict) -> list[str]:
    names = [n for n in _META if n in meta] + sorted(n for n in meta if n not in _META and n != "provenance")
    if not names:
        return ["(trống)"]
    lines = ["| Trường | Giá trị | Nguồn |", "|---|---|---|"]
    for name in names:
        label = f"{_META[name]} ({_code(name, cell=True)})" if name in _META else _code(name, cell=True)
        source = _provenance(meta).get(name)
        method = source.get("method") if isinstance(source, dict) else None
        url = meta[name] if name == "source_url" else None
        value = _link(url) if isinstance(url, str) and _URL.fullmatch(url) else _code(meta[name], cell=True)
        lines.append(f"| {label} | {value} | "
                     f"{_code(method, cell=True) if method else ''} |")
    return lines


def _relation_line(relation: dict) -> str:
    def place(side: str) -> str:
        locator = relation[f"{side}_locator"]
        where = _code(locator) if locator else "cả văn bản"
        return f"{_code(relation[f'{side}_doc_id'])} ({where})"

    since = _code(relation["effective_from"]) if relation["effective_from"] else "chưa có ngày"
    part = ", chỉ một phần chữ" if relation.get("partial") else ""
    return (f"- {_RELATIONS[relation['type']]}: {place('source')} → {place('target')}, từ {since}{part}; "
            f"nguồn {_code(relation['provenance']['method'])}")


def render_report(report: object) -> str:
    """The Markdown for one report; raises `ReportError` when it does not match the schema."""
    errors = validate("report.schema.json", report)
    if errors:
        raise ReportError("report.json không đúng schema: " + "; ".join(errors))
    meta, items = report["merged_meta"], report["items"]
    blocks = [i for i in items if i["severity"] == "block"]
    others = [i for i in items if i["key"].startswith(_OTHERS)]
    warns = [i for i in items if i["severity"] == "warn" and i not in others]
    if blocks:
        first = f"**CHƯA DUYỆT ĐƯỢC: còn {len(blocks)} mục chặn** ({len(warns)} mục cảnh báo)."
    elif not report["passed"]:
        first = "**CHƯA DUYỆT ĐƯỢC: còn 0 mục chặn nhưng báo cáo ghi là chưa đạt; hãy chạy lại bước kiểm B4.**"
    else:
        first = f"**DUYỆT ĐƯỢC: không còn mục chặn** ({len(warns)} mục cảnh báo cần xem)."
    if others:
        first += f" **{len(others)} văn bản khác bị đổi trạng thái hoặc cần xem.**"
    lines = [first, "", f"# Báo cáo kiểm: {_code(report['id'])}, văn bản {_code(report['doc_id'])}"]
    lines += _others(others)
    noted = [i["key"].split("|", 1) for i in items if i["key"].startswith("field_blank_in_text|")]
    blank = blank_fields({"code": code, "detail": detail} for code, detail in noted)
    lines += _section("Mục chặn: phải xử lý trước khi duyệt", blocks, meta, "block", blank)
    lines += _section("Cảnh báo: cần xem, không chặn", warns, meta, "warn", blank)
    if not items:
        lines += ["", "Không có mục nào trong hàng đợi duyệt."]
    else:
        lines += ["", "Ghi quyết định vào `review.json`, dùng đúng chuỗi đầu mỗi mục làm `key`: `accept` (chấp nhận), "
                  "`override` (sửa, kèm `value` và `provenance`), `drop` (bỏ)."]
    agent = _agent_rows(report)
    lines += ["", f"## Giá trị do agent đọc ({len(agent)})", ""] + (agent or ["Không có."])
    lines += ["", "## Thông tin văn bản sau khi ghép", ""] + _meta_table(meta)
    relations = report["relations"]
    lines += ["", f"## Quan hệ với văn bản khác ({len(relations)})", ""]
    lines += [_relation_line(r) for r in relations] or ["Không có."]
    return "\n".join(lines) + "\n"


def write_report_md(path: Path, report: object) -> None:
    """Render first, then replace `path` atomically: a bad report leaves the old file as it was."""
    write_bytes_atomic(path, render_report(report).encode("utf-8"))
