"""Official legal sources (spec 001 FR-003, spec 008 FR-002). The only reader of `config/legal_sources.json`."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import urlsplit

CONFIG = json.loads((Path(__file__).resolve().parents[1] / "config" / "legal_sources.json").read_text(encoding="utf-8"))
DOMAINS = (*CONFIG["domains"], *CONFIG["approved_domains"])
SOURCE_SITES = CONFIG["source_sites"]


def _host(url: str | None) -> tuple[str, str]:
    """`(scheme, host)`; both empty when the link cannot be trusted to name its host."""
    try:
        parts = urlsplit(url or "")
        host = parts.hostname or ""
    except ValueError:
        return "", ""
    # Browsers read `evil.com\.vbpl.vn` as host evil.com, so a host with any other character is refused.
    if not re.fullmatch(r"[a-z0-9.-]+", host):
        return "", ""
    return parts.scheme, host


def _within(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def is_allowed_source(url: str | None, *, link_flagged: bool = False) -> bool:
    """A link whose host is an official domain or a subdomain of one: https, or http when the catalog row carries
    the approved "KIỂM LINK" flag (spec 001 FR-003). B4 and B5 both use this."""
    scheme, host = _host(url)
    if scheme != "https" and not (scheme == "http" and link_flagged):
        return False
    return any(_within(host, d) for d in DOMAINS)


def is_official(url: str | None) -> bool:
    """True for an https link whose host is an official domain or one of its subdomains."""
    return is_allowed_source(url)


def has_link_flag(row: Mapping[str, str]) -> bool:
    """The "KIỂM LINK" flag of a catalog row; it is written by hand in `verify` or `notes`."""
    return any("KIỂM LINK" in unicodedata.normalize("NFC", row.get(c) or "") for c in ("verify", "notes"))


def site_of(url: str | None) -> str | None:
    """`source_site` code of a link's host, from the longest matching entry of `site_hosts`; `None` when unknown."""
    host = _host(url)[1]
    found = [d for d in CONFIG["site_hosts"] if _within(host, d)]
    return CONFIG["site_hosts"][max(found, key=len)] if found else None


def source_tier(source_site: str, doc_type: str | None = None) -> int | None:
    """1 or 2; None when the source code is not in the list."""
    site = SOURCE_SITES.get(source_site)
    return site and site.get("tier_by_doc_type", {}).get(doc_type, site["tier"])
