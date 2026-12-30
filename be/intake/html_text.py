"""Visible text of a saved source page and the effect labels printed on it (spec 002 T014, research R6).

The saved page is optional (spec 001 FR-013) and only used to compare with other evidence. A label that is missing,
repeated with different values or followed by something unexpected gives `None`: nothing is guessed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser

from intake.evidence import normalize, read_date

_LABELS = {"status": "Tình trạng hiệu lực", "valid_from": "Ngày có hiệu lực", "valid_to": "Ngày hết hiệu lực"}
# Label table per `source_site` (codes of config/legal_sources.json). A site not listed here has no readable label.
SITE_LABELS = {site: _LABELS for site in ("vbpl", "phapluat", "vanban_chinhphu", "congbao")}
_STATUS_PHRASES = {"còn hiệu lực", "chưa có hiệu lực", "hết hiệu lực", "hết hiệu lực một phần", "hết hiệu lực toàn bộ"}
# "Ngưng hiệu lực" and the wordings that mean the same as a printed status (spec 002 FR-016 ý 9).
PAGE_SUSPENDED = re.compile(r"(?:tạm\s+)?(?:ngưng|ngừng|đình\s+chỉ)(?:\s+việc)?\s+(?:hiệu\s+lực|thi\s+hành|áp\s+dụng)"
                            r"(?:\s+(?:một\s+phần|toàn\s+bộ))?", re.IGNORECASE)
_DATE_ONLY = re.compile(r"(?:ngày \d{1,2} tháng \d{1,2} năm \d{4}|\d{1,2}/\d{1,2}/\d{4})", re.IGNORECASE)
_HIDDEN = {"script", "style", "template", "noscript", "title"}
_CELLS = {"td", "th"}
_BLOCKS = {
    "address", "article", "aside", "blockquote", "body", "br", "caption", "dd", "div", "dl", "dt", "fieldset",
    "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p",
    "pre", "section", "table", "tbody", "tfoot", "thead", "tr", "ul",
}
_SAVED_FROM = re.compile(r"\s*saved from url=\(\d+\)(\S+)\s*")


@dataclass
class SourcePage:
    """`text` is normalized as in research R7; the other values are pieces of it, as printed, or `None`."""

    text: str
    saved_from_url: str | None = None
    status: str | None = None
    valid_from: str | None = None
    valid_to: str | None = None


class _Page(HTMLParser):
    """Collects visible text as lines: one per block element or table cell. Empty cells stay as empty lines."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.lines: list[str] = []
        self.parts: list[str] = []
        self.hidden = 0
        self.started = False  # a tag other than <html> was seen
        self.saved_from: str | None = None

    def flush(self, keep_empty: bool = False) -> None:
        line = normalize("".join(self.parts))
        self.parts = []
        if line or keep_empty:
            self.lines.append(line)

    def handle_starttag(self, tag, attrs):
        self.started = self.started or tag != "html"
        if tag in _HIDDEN:
            self.hidden += 1
        elif tag in _BLOCKS or tag in _CELLS:
            self.flush()

    def handle_endtag(self, tag):
        if tag in _HIDDEN:
            self.hidden = max(self.hidden - 1, 0)
        elif tag in _CELLS:
            self.flush(keep_empty=True)
        elif tag in _BLOCKS:
            self.flush()

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def handle_comment(self, data):
        # The browser writes its comment before the page; one found further down is page content.
        match = _SAVED_FROM.fullmatch(data)
        if match and not self.started and self.saved_from is None:
            self.saved_from = match[1]


def _is_value(field: str, value: str) -> bool:
    if field == "status":
        return value.casefold() in _STATUS_PHRASES or bool(PAGE_SUSPENDED.fullmatch(value))
    return bool(_DATE_ONLY.fullmatch(value)) and read_date(value) is not None


def _label_value(lines: list[str], field: str, label: str) -> str | None:
    """Value after `label:` on the same line, or on the next line when the label stands alone."""
    pattern = re.compile(rf"{re.escape(label)}\s*(?::\s*(.*))?", re.IGNORECASE)
    found = []
    for i, line in enumerate(lines):
        match = pattern.fullmatch(line)
        if not match:
            continue
        value = match[1] or (lines[i + 1] if i + 1 < len(lines) else "")
        value = value.removeprefix(":").strip().rstrip(".")
        found.append(value if _is_value(field, value) else None)
    values = set(found)
    return values.pop() if len(values) == 1 else None


def read_snapshot(html: str, source_site: str) -> SourcePage:
    """Read one saved page. `source_site` is the catalog column that picks the label table."""
    page = _Page()
    page.feed(html.removeprefix("\ufeff"))
    page.close()
    page.flush()
    values = {
        field: _label_value(page.lines, field, label) for field, label in SITE_LABELS.get(source_site, {}).items()
    }
    text = normalize(" ".join(page.lines))
    return SourcePage(text=text, saved_from_url=page.saved_from, **values)
