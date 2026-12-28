"""Citations in the text of a legal document -> `Chunk v2.cross_refs` (spec 002 FR-032, research R21).

    refs = CrossRefs(text, doc_id=..., nodes=..., known_doc_ids=...)   # once per document
    refs.between(start, end)                                           # once per chunk

Pure functions. A target the words and the position do not settle is `None`; nothing is guessed. Every citation of a
list or chain keeps the whole phrase as `van_ban`, one entry per target.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Collection
from dataclasses import dataclass

from . import cross_refs_names as names
from .cross_refs_text import ATOM_RE, RANGE, Atom, mask, read_chain
from .ids import locator
from .structure import flatten
from .structure.amending import quote_spans


@dataclass
class _Ref:
    start: int
    end: int
    doc_id: str | None
    locator: str | None


class CrossRefs:
    def __init__(self, text: str, *, doc_id: str, nodes: list[dict], known_doc_ids: Collection[str]):
        self.text, self.doc_id = text, doc_id
        self.articles = [n for n in nodes if n["level"] == "dieu"]
        self.article_starts = [n["char_start"] for n in self.articles]
        self.known = frozenset(known_doc_ids) | {doc_id}
        self.locators = {n["locator"] for n in flatten(nodes)}
        self.quotes = quote_spans(text)[0]
        self.quote_starts = [a for a, _ in self.quotes]
        self.clean = mask(text, nodes)
        self.aliases = names.aliases(self.clean, self._quoted)
        self.refs = self._scan()
        self.starts = [r.start for r in self.refs]

    def between(self, start: int, end: int) -> list[dict]:
        """Citations that begin in `[start, end)`, in text order."""
        out, seen = [], set()
        for ref in self.refs[bisect_left(self.starts, start):bisect_left(self.starts, end)]:
            key = (ref.start, ref.end, ref.doc_id, ref.locator)
            if key not in seen:
                seen.add(key)
                out.append({"van_ban": self.text[ref.start:ref.end], "doc_id": ref.doc_id, "locator": ref.locator,
                            "char_start": ref.start, "char_end": ref.end})
        return out

    def _quoted(self, at: int) -> bool:
        i = bisect_left(self.quote_starts, at + 1) - 1
        return i >= 0 and at < self.quotes[i][1]

    def _scan(self) -> list[_Ref]:
        refs: list[_Ref] = []
        pos = 0
        atom, doc = ATOM_RE.search(self.clean), names.KIND_RE.search(self.clean)
        while atom or doc:
            if atom and (not doc or atom.start() <= doc.start()):
                chain = read_chain(self.clean, atom.start())
                if chain:
                    atoms, start, end = chain
                    owner = names.owner(self.clean, end, self.aliases, self._quoted(start))
                    end = owner.end if owner else end
                    if owner or any(a.level == 3 for a in atoms) or not self._is_term(start):
                        refs += self._targets(atoms, start, end, owner)
                    pos = end
                else:
                    pos = atom.end()
            else:
                found = names.read(self.clean, doc.start(), self.aliases, self._quoted(doc.start()))
                # the document naming itself, with no article, is not a citation (FR-032: another document)
                if found and found.kind in ("numbered", "named") and found.doc_id != self.doc_id:
                    refs.append(_Ref(doc.start(), found.end, self._known(found.doc_id), None))
                pos = found.end if found else doc.end()
            if atom and atom.start() < pos:
                atom = ATOM_RE.search(self.clean, pos)
            if doc and doc.start() < pos:
                doc = names.KIND_RE.search(self.clean, pos)
        return refs

    def _is_term(self, at: int) -> bool:
        """"điều khoản 2" with no article and no document is a term of a contract, not a Khoản."""
        return self.clean[max(0, at - 8):at].rstrip().lower().endswith("điều")

    def _known(self, doc_id: str | None) -> str | None:
        return doc_id if doc_id in self.known else None

    def _targets(self, atoms: list[Atom], start: int, end: int, owner: names.Doc | None) -> list[_Ref]:
        parents = {a.parent for a in atoms}
        quoted = self._quoted(start)
        out = []
        for i, leaf in enumerate(atoms):
            if i in parents or leaf.value is None:  # a qualifier, or "Điều này" on its own
                continue
            path: dict[int, str | None] = {}
            node: int | None = i
            while node is not None:
                path[atoms[node].level] = atoms[node].value
                node = atoms[node].parent
            ranged = RANGE in path.values()
            here = None in path.values()
            doc_id, target = None, None
            if here:  # "khoản 2 Điều này", "điểm a khoản này": the place of the sentence says which
                if not quoted:
                    doc_id, target = self._here(path, start)
            elif owner is None:
                pass  # no document named: "Điều 5" alone is not certain
            elif owner.kind == "self":  # inside a quote "Nghị định này" is the amended document
                doc_id, target = None if quoted else self.doc_id, _locator(path)
            elif owner.kind != "unknown":
                doc_id, target = self._known(owner.doc_id), _locator(path)
            if doc_id == self.doc_id and target not in self.locators:
                target = None
            out.append(_Ref(start, end, doc_id, None if ranged else target))
        return out

    def _here(self, path: dict[int, str | None], at: int) -> tuple[str | None, str | None]:
        i = bisect_left(self.article_starts, at + 1) - 1
        article = self.articles[i] if i >= 0 and at < self.articles[i]["char_end"] else None
        if article is None:  # outside any article (a form in an appendix): "Điều này" is not ours to resolve
            return None, None
        if path.get(3) is not None and path[3] != article["label"].removeprefix("Điều "):
            return self.doc_id, None
        path = {**path, 3: article["label"].removeprefix("Điều ")}
        if 2 in path and path[2] is None:
            clause = next((n for n in article.get("children", []) if n["level"] == "khoan"
                           and n["char_start"] <= at < n["char_end"]), None)
            if clause is None:
                return self.doc_id, None
            path[2] = clause["label"]
        return self.doc_id, _locator(path)


def _locator(path: dict[int, str | None]) -> str | None:
    """`None` when the words do not name the article, or name a range."""
    if path.get(3) in (None, RANGE) or RANGE in path.values():
        return None
    try:
        return locator(article=path[3], clause=path.get(2), point=path.get(1))
    except ValueError:
        return None


def cross_refs(text: str, start: int, end: int, *, doc_id: str, nodes: list[dict],
               known_doc_ids: Collection[str]) -> list[dict]:
    """One-off form. For every chunk of a document build one `CrossRefs` and call `between`."""
    return CrossRefs(text, doc_id=doc_id, nodes=nodes, known_doc_ids=known_doc_ids).between(start, end)
