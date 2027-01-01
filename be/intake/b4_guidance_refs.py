"""Load approved law structure and find article/chapter/section citations to a guided law (FR-041 ý 7)."""

from __future__ import annotations

import io
import re
import unicodedata
import zipfile
from collections.abc import Collection, Iterable, Mapping
from functools import lru_cache
from pathlib import Path

from intake import cross_refs_names as names
from intake.b4_law_names import NamedLaw, owner_named_law, resolve_named_laws
from intake.cross_refs import CrossRefs
from intake.cross_refs_text import ATOM_RE, RANGE, read_chain
from intake.docx_text import read_docx
from intake.ids import doc_id_from_number, locator
from intake.locators import _ARTICLE
from intake.parts import file_list
from intake.pdf_text import read_pdf
from intake.structure import parse_document
from intake.structure.tail import roman
from intake.textjoin import join

_ART_HEAD = re.compile(r"^d[0-9]+(?:dd|[a-z])?")
_DIV_NUM = r"(?:[IVXLC]+|\d+[a-zđ]?)"
_CHAP = rf"Ch(?:ương|ƯƠNG)\s+({_DIV_NUM})"
_SEC = rf"(?:Tiểu\s+mục|TIỂU\s+MỤC|M(?:ục|ỤC))\s+({_DIV_NUM})"
_DIV_PHRASE = re.compile(
    rf"(?<!\w)(?:{_SEC}(?:\s*(?:,|và)\s*{_SEC})*(?:\s*(?:,|của|thuộc|trong)?\s*{_CHAP})?"
    rf"|{_CHAP}(?:\s*(?:,|và)\s*{_CHAP})?)(?!\w)",
)
_PRECEDED_BY_ART = re.compile(r"(?<!\w)Điều\s+\d+\s?[a-zđ]?\s*(?:,|của|thuộc|trong)?\s*$", re.I)
_RANGE_RE = re.compile(
    r"(?<!\w)từ\s+Điều\s+(\d+[a-zđ]?)\s+đến(?:\s+hết)?\s+Điều\s+(\d+[a-zđ]?)(?!\w)", re.I,
)
_SELF_WORD = re.compile(r"^\s*(?:của\s+)?(?:Chương|Mục|Tiểu\s+mục)\s+này(?!\w)", re.I)
_SUB_DIV = re.compile(rf"(?<!\w)(?:{_SEC}|{_CHAP})(?!\w)")


def article_of(locator: str) -> str:
    """Return the article locator (`d10`, `d10a`) of `locator`, or `locator` itself for non-article locators."""
    match = _ARTICLE.fullmatch(locator.split("~", 1)[0])
    return f"d{match[1]}{match[2] or ''}" if match else locator


def _norm_div(label: str | None) -> tuple[str, int | str, str] | None:
    if not label:
        return None
    text = " ".join(label.split())
    m = re.match(r"^(Chương|Mục|Tiểu\s+mục)\s+([IVXLC]+|\d+)([a-zđ]?)$", text, re.I)
    if not m:
        return None
    kind = "chương" if m[1].lower().startswith("ch") else ("tiểu mục" if m[1].lower().startswith("ti") else "mục")
    num = roman(m[2].upper())
    suffix = "dd" if m[3].lower() == "đ" else m[3].lower()
    return kind, (num if num is not None else m[2].casefold()), suffix


def load_law_nodes(store: Path | None, manifest: Iterable[Mapping], law_doc_id: str) -> list[dict] | None:
    """Parse `dieu` nodes of the law from `van_ban/`: its newest readable consolidated text, else the law itself.

    A law is often stored only as consolidated texts; `None` when nothing readable is there."""
    if store is None:
        return None
    rows = list(manifest)
    merged = sorted((r for r in rows if r.get("is_consolidated") and r.get("consolidates") == law_doc_id),
                    key=lambda r: (r.get("issued_date") or "", r["doc_id"]), reverse=True)
    for row in (*merged, *(r for r in rows if r.get("doc_id") == law_doc_id)):
        if nodes := _articles_of(store, row):
            return nodes
    return None


def _articles_of(store: Path, row: Mapping) -> list[dict] | None:
    return [n for n in _stored_nodes(store, row) if n.get("level") == "dieu"] or None


def _stored_nodes(store: Path, row: Mapping) -> list[dict]:
    """Top-level nodes of a stored text; none when its files cannot be read."""
    from intake.status_affected import folder_of

    try:
        folder = folder_of(store.parent, row)
        files = tuple((folder / name).read_bytes() for name, _ in file_list(row))
        genre = "consolidated" if row.get("is_consolidated") else "standard"
        return _parsed_nodes(files, row["file_format"], genre)
    except Exception:
        return []


@lru_cache(maxsize=64)
def _parsed_nodes(files: tuple[bytes, ...], file_format: str, genre: str) -> list[dict]:
    """Same bytes, same nodes: B4 and B5 ask for one text several times. Callers must not change the result."""
    docs = []
    for data in files:
        if file_format == "docx" and zipfile.is_zipfile(io.BytesIO(data)):
            docs.append(read_docx(data))
        elif file_format == "pdf" and data.lstrip().startswith(b"%PDF"):
            docs.append(read_pdf(data))
        else:
            return []
    return parse_document(join(docs).text, genre).nodes


def _owner_id(clean: str, end: int, aliases: dict[str, set[str]], known: Collection[str],
              named: Mapping[str, NamedLaw]) -> str | None:
    if by_name := owner_named_law(clean, end, named):
        return by_name if by_name in known else None
    doc = names.owner(clean, end, aliases, False)
    if doc and doc.kind in ("numbered", "named") and doc.doc_id in known:
        return doc.doc_id
    m = re.match(r"\s*(?:của\s+)?(?:(?:văn\s+bản|tài\s+liệu)\s+)?số\s*:?\s*(\d+/\S+)", clean[end:], re.I)
    if m:
        try:
            found = doc_id_from_number(m[1].rstrip(".,;:"))
            return found if found in known else None
        except ValueError:
            return None
    return None


def _named_article_citations(segment: str, law_id: str, named: Mapping[str, NamedLaw]) -> set[str]:
    if not any(item.doc_id == law_id for item in named.values()):
        return set()
    cited: set[str] = set()
    pos = 0
    while atom := ATOM_RE.search(segment, pos):
        chain = read_chain(segment, atom.start())
        if not chain:
            pos = atom.end()
            continue
        atoms, _, end = chain
        pos = end
        if owner_named_law(segment, end, named) != law_id:
            continue
        parents = {a.parent for a in atoms}
        for idx, leaf in enumerate(atoms):
            if idx in parents or leaf.value is None:
                continue
            path: dict[int, str | None] = {}
            cur: int | None = idx
            while cur is not None:
                path[atoms[cur].level] = atoms[cur].value
                cur = atoms[cur].parent
            if None in path.values() or path.get(3) in (None, RANGE) or RANGE in path.values():
                continue
            try:
                cited.add(article_of(locator(article=path[3], clause=path.get(2), point=path.get(1))))
            except ValueError:
                continue
    return cited


def _expand_division(chap_label: str | None, sec_label: str | None, law_nodes: list[dict]
                     ) -> tuple[set[str], bool]:
    """Match `dieu` nodes in `law_nodes`; returns `(locators, resolved)`."""
    chap = _norm_div(chap_label)
    sec = _norm_div(sec_label)
    if chap is not None and sec is not None:
        hits = {n["locator"] for n in law_nodes
                if _norm_div(n.get("chapter")) == chap and _norm_div(n.get("section")) == sec}
        return hits, bool(hits)
    if chap is not None:
        hits = {n["locator"] for n in law_nodes if _norm_div(n.get("chapter")) == chap}
        return hits, bool(hits)
    if sec is not None:
        by_chap: dict[str | None, set[str]] = {}
        for n in law_nodes:
            if _norm_div(n.get("section")) == sec:
                by_chap.setdefault(n.get("chapter"), set()).add(n["locator"])
        if len(by_chap) == 1:
            return next(iter(by_chap.values())), True
        return set(), False
    return set(), False


def _expand_range(start_num: str, end_num: str, law_nodes: list[dict] | None) -> tuple[set[str], bool]:
    s_loc = f"d{start_num.replace('đ', 'dd').lower()}"
    e_loc = f"d{end_num.replace('đ', 'dd').lower()}"
    if law_nodes is not None:
        locs = [n["locator"] for n in law_nodes]
        if s_loc in locs and e_loc in locs:
            i, j = locs.index(s_loc), locs.index(e_loc)
            if i <= j:
                return set(locs[i:j + 1]), True
        return set(), False
    if start_num.isdigit() and end_num.isdigit():
        a, b = int(start_num), int(end_num)
        if a <= b <= a + 50:
            return {f"d{k}" for k in range(a, b + 1)}, True
    return set(), False


def _mask_quotes(text: str, quotes: list[tuple[int, int]]) -> str:
    chars = list(text)
    for start, end in quotes:
        chars[start:end] = ["\n" if c == "\n" else " " for c in chars[start:end]]
    return "".join(chars)


def law_citations(text: str, nodes: list[dict], *, doc_id: str, known_doc_ids: Collection[str],
                  law_id: str, law_nodes: list[dict] | None,
                  catalog_rows: Iterable[Mapping] = (), notes: Iterable[str] = (),
                  named_laws: Mapping[str, NamedLaw] | None = None) -> dict[str, tuple[set[str], list[str]]]:
    """Return `{art_locator: (cited_article_locators, unknown_division_labels)}` for `law_id`."""
    known = frozenset(known_doc_ids) | {doc_id, law_id}
    named = resolve_named_laws(text, nodes, catalog_rows, notes) if named_laws is None else named_laws
    xrefs = CrossRefs(text, doc_id=doc_id, nodes=nodes, known_doc_ids=known)
    masked = _mask_quotes(xrefs.clean, xrefs.quotes)
    out: dict[str, tuple[set[str], list[str]]] = {}
    for art in (n for n in nodes if n.get("level") == "dieu"):
        loc = art["locator"]
        cited: set[str] = set()
        unknown_divs: list[str] = []
        for ref in xrefs.between(art["char_start"], art["char_end"]):
            if ref["doc_id"] == law_id and ref["locator"]:
                cited.add(article_of(ref["locator"]))
        segment = unicodedata.normalize("NFC", masked[art["char_start"]:art["char_end"]])
        cited |= _named_article_citations(segment, law_id, named)
        for m in _RANGE_RE.finditer(segment):
            if _owner_id(segment, m.end(), xrefs.aliases, known, named) == law_id:
                expanded, ok = _expand_range(m[1], m[2], law_nodes)
                if ok:
                    cited |= expanded
                else:
                    unknown_divs.append(" ".join(m[0].split()))
        for m in _DIV_PHRASE.finditer(segment):
            if _PRECEDED_BY_ART.search(segment[:m.start()]) or _SELF_WORD.match(segment[m.start():]):
                continue
            if _owner_id(segment, m.end(), xrefs.aliases, known, named) != law_id:
                continue
            parts = [" ".join(sub[0].split()) for sub in _SUB_DIV.finditer(m[0])]
            chaps = [p for p in parts if p.lower().startswith("ch")]
            secs = [p for p in parts if not p.lower().startswith("ch")]
            chap = chaps[-1] if chaps else None
            if secs:
                for sec in secs:
                    if law_nodes is None:
                        unknown_divs.append(f"{sec} {chap}" if chap else sec)
                    else:
                        hits, ok = _expand_division(chap, sec, law_nodes)
                        if ok:
                            cited |= hits
                        else:
                            unknown_divs.append(f"{sec} {chap}" if chap else sec)
            elif chap:
                if law_nodes is None:
                    unknown_divs.append(chap)
                else:
                    hits, ok = _expand_division(chap, None, law_nodes)
                    if ok:
                        cited |= hits
                    else:
                        unknown_divs.append(chap)
        if cited or unknown_divs:
            out[loc] = (cited, list(dict.fromkeys(unknown_divs)))
    return out
