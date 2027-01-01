"""Chunk every document of `van_ban/` in manifest order (spec 002 T012; FR-001, FR-008, FR-033, FR-034).

    build(opts) -> BuildResult

A document that cannot be trusted (source file, structure, schema, identifiers, a blocked relation line) gives no
chunk and is listed in `blocked` with the reason; the others are still built (constitution V). Order of the output:
documents in manifest order, then appendix files in manifest order, so that on a repeated `chunk_id` the appendix
file is the one blocked, not its parent. An appendix file is blocked along with its parent. Effective dates are set
once every document has its chunks (`v2_validity`, `v2_amending`). The command line is in `v2_chunker`; source
files are read by `v2_sources`.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from data_paths import docs_dir
from intake.cross_refs import CrossRefs
from intake.locators import depth
from intake.schemas import validate
from intake.structure.common import ARTICLE_RE, split_lines

from .v2_amending import amending_clauses, outcomes
from .v2_appendix import UNUSABLE, content_errors
from .v2_chunker import chunk_document
from .v2_contract_types import tag as tag_contract_types
from .v2_dedupe import Dropped, dedupe, duplicate_files
from .v2_guidance import apply_guidance_pending, guidance_date_relations_on, summarize_guidance
from .v2_manifest import BlockedLine, Manifest, load_manifest
from .v2_redate import lapse_warnings, redate
from .v2_sources import Blocked, read_source
from .v2_split import Options
from .v2_validity import Entry, apply, relations_on, reschedules_on, suspends_on, target_of

_OTHER_TASKS = ("an_le", "ban_an", "giai_dap", "bieu_mau")  # judicial documents and forms have their own chunkers
_APPENDIX_NUMBER = re.compile(r"__pl([0-9]{2})$")


@dataclass
class BlockedDocument:
    doc_id: str
    reason: str


@dataclass
class BuildResult:
    documents: int = 0  # valid manifest lines: built, blocked or skipped
    chunks: list[dict] = field(default_factory=list)
    blocked: list[BlockedDocument] = field(default_factory=list)
    blocked_lines: list[BlockedLine] = field(default_factory=list)  # manifest.jsonl, relations.jsonl
    skipped: list[dict] = field(default_factory=list)  # {"doc_id", "doc_type"}
    warnings: list[dict] = field(default_factory=list)  # {"code", ...}
    dropped: list[Dropped] = field(default_factory=list)  # repeats of another document, not in `chunks` (FR-007)
    repeated: list[list[str]] = field(default_factory=list)  # chunk_ids of equal text in one document, all kept
    cross_family_groups: int = 0  # content_hash groups shared across unrelated document families (FR-007)
    folder: Path | None = None  # `van_ban/` that was read
    manifest: Manifest = field(default_factory=Manifest)  # for the report, as are the next two
    built: set[str] = field(default_factory=set)  # doc_id of the manifest lines that gave chunks
    dated: list[dict] = field(default_factory=list)  # `chunks` before deduplication
    amending_expired: list[dict] = field(default_factory=list)  # FR-037, as in the report
    amending_unresolved: list[dict] = field(default_factory=list)
    guidance_pending: list[dict] = field(default_factory=list)  # FR-041, sorted by `from`
    guidance_minor_changes_count: int = 0


def build(opts: Options, folder: Path | None = None) -> BuildResult:
    """Chunks of `folder` (default `docs_dir()`) in manifest order. Raises `FileNotFoundError` without a manifest."""
    folder = Path(folder) if folder is not None else docs_dir()
    manifest = load_manifest(folder)
    out = BuildResult(documents=len(manifest.documents), blocked_lines=manifest.blocked, folder=folder,
                      manifest=manifest)
    out.warnings = [{"code": "manifest", "detail": text} for text in manifest.warnings]
    # An amender that was moved takes effect on its new day: everything below reads that day (R12).
    stored = {meta["doc_id"]: meta for meta in manifest.documents}
    out.warnings += lapse_warnings(stored, manifest.relations)  # read before `redate` retires those rows
    known, manifest.relations = redate(stored, manifest.relations)
    manifest.documents = [known[meta["doc_id"]] for meta in manifest.documents]
    amending = {r["source_doc_id"] for r in manifest.relations if r["type"] in ("amends", "supplements")}
    unsure: dict[str, list[str]] = {}  # doc_id -> blocked relation lines it is the source of
    for line in manifest.blocked:
        if line.source_doc_id:
            unsure.setdefault(line.source_doc_id, []).append(str(line.line))
    entries: list[Entry] = []
    seen: dict[str, str] = {}  # chunk_id -> doc_id of the manifest line that produced it
    copies = duplicate_files(manifest.documents)
    for meta in sorted(manifest.documents, key=lambda record: record["doc_type"] == "phu_luc"):
        doc_id = meta["doc_id"]
        if meta["doc_type"] in _OTHER_TASKS:
            out.skipped.append({"doc_id": doc_id, "doc_type": meta["doc_type"]})
            continue
        genre = "consolidated" if meta["is_consolidated"] else \
            "amending" if doc_id in amending or meta.get("amends") else "standard"
        parent = known.get(meta["parent_doc_id"]) if meta["doc_type"] == "phu_luc" else None
        try:
            if doc_id in copies:
                raise Blocked(copies[doc_id])
            if parent and any(b.doc_id == parent["doc_id"] for b in out.blocked):
                raise Blocked(f"văn bản mẹ {parent['doc_id']} bị chặn")
            if doc_id in unsure:
                raise Blocked(f"dòng quan hệ bị chặn (relations.jsonl dòng {', '.join(unsure[doc_id])}): "
                              "không biết chắc là văn bản sửa đổi hay văn bản thường")
            entry = _document(folder, meta, genre, known, manifest.relations, opts)
            _check_ids(entry.chunks, seen)
        except Blocked as reason:
            out.blocked.append(BlockedDocument(doc_id, str(reason)))
        except Exception as error:  # one unforeseen file must not stop the batch; the message may quote the text
            out.blocked.append(BlockedDocument(doc_id, f"lỗi khi xử lý: {type(error).__name__}"))
        else:
            seen.update((chunk["chunk_id"], doc_id) for chunk in entry.chunks)
            entries.append(entry)
    dated_out, dated_warnings = apply(entries, known, manifest.relations)
    out.blocked += [BlockedDocument(doc_id, reason) for doc_id, reason in sorted(dated_out.items())]
    built = out.built
    for entry in entries:
        doc_id = entry.meta["doc_id"]
        if doc_id not in dated_out:
            built.add(doc_id)
            out.chunks += entry.chunks
            out.warnings += [{**warning, "doc_id": doc_id} for warning in entry.warnings]
    out.warnings += dated_warnings
    built_entries = [e for e in entries if e.meta["doc_id"] in built]
    out.amending_expired, out.amending_unresolved = outcomes(built_entries)
    pending_hits, minor_hits = apply_guidance_pending(built_entries, known, manifest.relations)
    # From here on `out.chunks` holds every built document with its final dates: steps over the whole set go here.
    # Must stay before deduplication, which hands the tags of a dropped chunk to the one that is kept (FR-007).
    out.warnings += tag_contract_types(built_entries, known, manifest.contract_requirements)
    out.warnings += [{"code": "appendix_blocked", "detail": b.doc_id, "doc_id": known[b.doc_id]["parent_doc_id"]}
                     for b in out.blocked if known[b.doc_id]["parent_doc_id"] in built]
    out.warnings += _left_out(known, built)
    out.dated = out.chunks
    unique = dedupe(out.chunks, manifest.documents)  # last: it reads the final dates and tags
    out.chunks, out.dropped, out.repeated = unique.chunks, unique.dropped, unique.repeated
    out.cross_family_groups = unique.cross_family_groups
    out.guidance_pending, out.guidance_minor_changes_count = summarize_guidance(pending_hits, minor_hits, out.chunks)
    return out


def _left_out(known: dict[str, dict], built: set[str]) -> list[dict]:
    """Appendices a person left out at approval: the parent says so in `accepted_issues` (FR-034)."""
    out = []
    for doc_id, meta in known.items():
        if doc_id in built:
            places = [i["detail"].split(":")[0] for i in meta.get("accepted_issues") or () if i["code"] == UNUSABLE]
            out += [{"code": "appendix_blocked", "detail": f"{doc_id}__{place}", "doc_id": doc_id} for place in places]
    return out


def _document(folder: Path, meta: dict, genre: str, known: dict[str, dict], relations: list[dict],
              opts: Options) -> Entry:
    appendix, parents = meta["doc_type"] == "phu_luc", None
    if appendix:
        _check_appendix_id(meta, known)
        parents = {meta["parent_doc_id"], known[meta["parent_doc_id"]].get("consolidates")}
    text_source, doc = read_source(folder, meta)
    # Chunks of an appendix file belong to the parent document (data-model §6).
    used = {**meta, "text_source": text_source, "doc_id": meta["parent_doc_id"] if appendix else meta["doc_id"]}
    home = known[meta["parent_doc_id"]] if appendix else meta
    amended = []
    for relation in [*relations_on(home, relations), *suspends_on(home, relations),
                     *guidance_date_relations_on(home, relations)]:
        locs = [target_of(relation)[1], *(loc for exc in relation.get("exceptions") or ()
                                           for loc in exc.get("locators") or ())]
        for loc in locs:
            amended.append(loc)
            try:
                depth(loc or "mo-dau")
            except ValueError as error:  # the schema lets through a reversed range
                raise Blocked(f"quan hệ {relation['relation_id']}: {error}") from None
    exact_extra: list[str] = []
    for relation in reschedules_on(home, relations):
        loc = target_of(relation)[1]
        try:
            depth(loc or "mo-dau")
        except ValueError as error:
            raise Blocked(f"quan hệ {relation['relation_id']}: {error}") from None
        if loc:
            exact_extra.append(loc)
    for entry in meta.get("retroactive") or ():
        for loc in entry.get("locators") or ():
            exact_extra.append(loc)
    if appendix:
        for entry in home.get("retroactive") or ():
            for loc in entry.get("locators") or ():
                if loc.startswith("pl"):
                    exact_extra.append(loc)
    if exact_extra:
        used["effective_exceptions"] = [*(used.get("effective_exceptions") or ()), {"locators": exact_extra}]
    chunker = partial(chunk_document, doc.text, meta=used, opts=opts, genre=genre, footnotes=doc.footnotes,
                      images=doc.images, appendix_of=parents, amended=amended)
    return _entry(chunker, meta, doc, known, relations)


def _entry(chunker: partial, meta: dict, doc, known: dict[str, dict], relations: list[dict],
           cuts: frozenset[int] = frozenset()) -> Entry:
    """Chunks of one source that was read, checked. `cuts`: see `chunk_document`."""
    appendix, used_id = meta["doc_type"] == "phu_luc", chunker.keywords["meta"]["doc_id"]
    result = chunker(cuts=cuts)
    errors = [w for w in result.warnings if w["code"] == "blocked"]
    if errors:
        raise Blocked("lỗi cấu trúc: " + "; ".join(f"{w['cause']}: {w['detail']}" for w in errors))
    # FR-032: one scan per document. An appendix file cites as its parent; `__plNN` files are not citation targets.
    refs = CrossRefs(doc.text, doc_id=used_id, nodes=result.nodes,
                     known_doc_ids=[i for i in known if not _APPENDIX_NUMBER.search(i)])
    for chunk in result.chunks:
        chunk["cross_refs"] = refs.between(chunk["char_start"], chunk["char_end"])
    if appendix:
        if problems := content_errors(meta["doc_id"], doc.text, result.nodes):
            raise Blocked(problems[0][1])
    else:
        if not any(chunk["chunk_id"].split("#")[1].startswith("d") for chunk in result.chunks):
            raise Blocked("không tìm thấy Điều nào")
        _check_swallowed(doc.text, result.nodes)
    amending = [] if appendix else amending_clauses(meta, result.nodes, doc.text, known, relations)
    if apart := [clause.locator for clause in amending if clause.last_day]:  # a chunk of its own (data-model §6)
        result = chunker(cuts=cuts, amended=[*chunker.keywords["amended"], *apart])
        for chunk in result.chunks:
            chunk["cross_refs"] = refs.between(chunk["char_start"], chunk["char_end"])
    found = [(chunk["chunk_id"], error) for chunk in result.chunks for error in validate("chunk.schema.json", chunk)]
    if found:
        raise Blocked(f"sai chunk.schema.json, {len(found)} lỗi, đầu tiên ở {found[0][0]}: {found[0][1]}")
    warnings = [dict(zip(("code", "detail"), text.split(":", 1))) for text in doc.warnings] + result.warnings
    if meta["is_consolidated"]:
        dated = {r["source_doc_id"] for r in relations_on({"doc_id": meta["consolidates"]}, relations)}
        if missing := sorted(set(meta["consolidated_through"]) - dated):
            warnings.append({"code": "consolidated_dates_not_applied",
                             "detail": "không có quan hệ sửa đổi nào từ " + ", ".join(missing)
                                       + ": phần đã gộp vẫn mang ngày của cả văn bản"})
    return Entry(meta, result.chunks, result.nodes, doc.text, warnings,
                 recut=partial(_entry, chunker, meta, doc, known, relations), amending=amending)


def _check_appendix_id(meta: dict, known: Collection[str]) -> None:
    """`doc_id` of an appendix file is its parent plus `__plNN` (common.schema.json)."""
    parent = meta["parent_doc_id"]
    number = _APPENDIX_NUMBER.search(meta["doc_id"])
    if not number or meta["doc_id"] != parent + number[0]:
        raise Blocked(f"doc_id của phụ lục phải là parent_doc_id + __plNN, parent_doc_id đang là {parent}")
    if parent not in known:
        raise Blocked(f"văn bản mẹ {parent} của phụ lục không có trong manifest")


def _check_swallowed(text: str, nodes: list[dict]) -> None:
    """A cited "Phụ lục …" alone on its line opens an appendix there: the next article of the body ends up in it."""
    articles = [node for node in nodes if node["level"] == "dieu"]
    if not articles:
        return
    following = int(re.match(r"d([0-9]+)", articles[-1]["locator"])[1]) + 1
    for node in nodes:
        if node["level"] != "phu-luc":
            continue
        lines = split_lines(text[node["char_start"]:node["char_end"]])
        first = next((match for line in lines if (match := ARTICLE_RE.match(line.text))), None)
        if first and int(first[1]) == following and not first[2]:
            raise Blocked(f"nghi dòng mở {node['locator']} là viện dẫn phụ lục: Điều {following} của thân văn bản "
                          "nằm trong phụ lục")


def _check_ids(chunks: list[dict], seen: dict[str, str]) -> None:
    own: set[str] = set()
    for chunk in chunks:
        chunk_id = chunk["chunk_id"]
        if chunk_id in seen or chunk_id in own:
            raise Blocked(f"chunk_id trùng: {chunk_id}, đã có ở {seen.get(chunk_id, 'chính văn bản này')}")
        own.add(chunk_id)
