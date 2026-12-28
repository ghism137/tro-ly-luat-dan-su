"""`contract_types` from `contract_requirements.json` on the chunks (spec 002 T038, FR-010, User Story 4)."""

import json
import os

from ingestion.v2_contract_types import tag
from ingestion.v2_manifest import load_manifest
from ingestion.v2_validity import Entry
from intake.schemas import validate
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC = "01_2099_ND-CP"
_VBHN = "04_VBHN-ABC"
_LEAD = "Hợp đồng mẫu phải có các nội dung sau đây do nhóm tự đặt:"
_ONE = "Tên của các bên trong hợp đồng mẫu do nhóm tự đặt ra."
_TWO = "Công việc mẫu và nơi làm việc mẫu do nhóm tự đặt ra."
_THREE = "Thời hạn của hợp đồng mẫu do nhóm tự đặt ra."
_LINES = ("Điều 1. Phạm vi mẫu", "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử.",
          "Điều 2. Nội dung mẫu", _LEAD, f"1. {_ONE}", f"2. {_TWO}", f"3. {_THREE}")


def row(locator="d2", quote=_LEAD, **changes):
    out = {"contract_type": "hd_mau", "doc_id": _DOC, "locator": locator, "loai": "noi_dung", "muc_do": "bat_buoc",
           "evidence": quote, "verified_by": "thanh-vien-gia", **changes}
    return {key: value for key, value in out.items() if value is not None}


class Case(BuildCase):
    def base(self, **changes):
        return self.add(_DOC, docx(*_LINES), **changes)

    def vbhn(self, lines=_LINES, **changes):
        return self.add(_VBHN, docx(*lines), is_consolidated=True, consolidates=_DOC, consolidated_through=["02_2099_ND-CP"], **changes)

    def run_rows(self, rows, *records, per_clause=False):
        if per_clause:
            os.environ.update(CHUNK_MAX_CHARS="120", CHUNK_MIN_CHARS="1", CHUNK_SOLID_MAX_CHARS="120")
        records = records or (self.base(),)
        self.manifest(*records)
        self.requirements(rows)
        from ingestion import v2_build
        from ingestion.v2_split import Options

        return v2_build.build(Options.from_env())

    def requirements(self, rows):
        text = rows if isinstance(rows, str) else json.dumps(rows, ensure_ascii=False)
        (self.folder / "contract_requirements.json").write_text(text, encoding="utf-8")

    def tagged(self, result):
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"]: c["contract_types"] for c in result.chunks if "contract_types" in c}

    def codes(self, result):
        return [(w["code"], w["doc_id"]) for w in result.warnings if w["code"].startswith("contract_type")]


class TagTests(Case):
    def test_whole_article_on_original_and_consolidated(self):
        result = self.run_rows([row()], self.base(), self.vbhn())
        self.assertEqual(self.tagged(result), {f"{_DOC}#d2": ["hd_mau"], f"{_VBHN}#d2": ["hd_mau"]})
        self.assertEqual(self.codes(result), [])

    def test_clause_chunks_of_a_long_article(self):
        result = self.run_rows([row("d2k2", _TWO)], per_clause=True)
        # The introduction of the article is a piece of its own, located at the article: it holds the clause (R14).
        self.assertEqual(list(self.tagged(result)), [f"{_DOC}#d2~1", f"{_DOC}#d2k2"])
        self.assertEqual(self.codes(result), [])

    def test_range_chunk(self):
        os.environ.update(CHUNK_MAX_CHARS="150", CHUNK_MIN_CHARS="100", CHUNK_SOLID_MAX_CHARS="150")
        result = self.run_rows([row("d2k2", _TWO)])
        ranged = [chunk_id for chunk_id in self.tagged(result) if "-k" in chunk_id]
        self.assertEqual(len(ranged), 1, [c["chunk_id"] for c in result.chunks])

    def test_article_row_reaches_every_piece(self):
        result = self.run_rows([row()], per_clause=True)
        self.assertEqual(set(self.tagged(result)),
                         {c["chunk_id"] for c in result.chunks if c["chunk_id"].startswith(f"{_DOC}#d2")})

    def test_tags_are_merged_sorted_and_without_repeats(self):
        rows = [row(contract_type="hd_z"), row(contract_type="hd_a"), row("d2k1", contract_type="hd_a")]
        result = self.run_rows(rows, self.base(contract_types=["hd_meta", "hd_z"]))
        self.assertEqual(self.tagged(result), {f"{_DOC}#d1": ["hd_meta", "hd_z"],
                                               f"{_DOC}#d2": ["hd_a", "hd_meta", "hd_z"]})

    def test_appendix_file_of_the_document(self):
        parent = self.base()
        appendix = self.appendix()
        result = self.run_rows([row("pl01", "Mục thử thứ nhất do nhóm tự đặt ra")], parent, appendix)
        self.assertEqual(self.tagged(result), {f"{_DOC}#pl01": ["hd_mau"]})

    def test_only_the_consolidated_text_in_the_run(self):
        result = self.run_rows([row()], self.vbhn())
        self.assertEqual(self.tagged(result), {f"{_VBHN}#d2": ["hd_mau"]})
        self.assertEqual(self.codes(result), [])

    def test_quote_is_checked_on_the_original_when_it_is_built(self):
        changed = tuple(line.replace("phải có", "có thể có") for line in _LINES)
        result = self.run_rows([row()], self.base(), self.vbhn(changed))
        self.assertEqual(sorted(self.tagged(result)), [f"{_DOC}#d2", f"{_VBHN}#d2"])
        result = self.run_rows([row(quote=_LEAD.replace("phải có", "có thể có"))], self.base(), self.vbhn(changed))
        self.assertEqual(self.tagged(result), {})
        self.assertEqual(self.codes(result), [("contract_type_evidence_not_found", _DOC)])


class RefusedRowTests(Case):
    def refused(self, result, code):
        self.assertEqual(self.tagged(result), {})
        self.assertEqual(self.codes(result), [(code, _DOC)])

    def test_row_without_verifier(self):
        self.refused(self.run_rows([row(verified_by=None)]), "contract_type_not_verified")

    def test_wrong_quote(self):
        self.refused(self.run_rows([row(quote="Câu không có trong văn bản mẫu.")]), "contract_type_evidence_not_found")

    def test_quote_in_the_introduction_of_the_parent(self):
        result = self.run_rows([row("d2k2")], per_clause=True)
        self.assertIn(f"{_DOC}#d2k2", self.tagged(result))
        self.assertEqual(self.codes(result), [])

    def test_quote_of_a_sibling_proves_nothing(self):
        self.refused(self.run_rows([row("d2k2", _ONE)], per_clause=True), "contract_type_evidence_not_found")

    def test_position_that_does_not_exist(self):
        for locator in ("d9", "d2k9", "pl01"):
            with self.subTest(locator=locator):
                self.refused(self.run_rows([row(locator)]), "contract_type_locator_not_found")

    def test_reversed_range(self):
        self.refused(self.run_rows([row("d2k3-k1")]), "contract_type_bad_locator")

    def test_document_not_in_the_run(self):
        result = self.run_rows([row(doc_id="09_2099_ND-CP")])
        self.assertEqual((self.tagged(result), self.codes(result)),
                         ({}, [("contract_type_document_not_built", "09_2099_ND-CP")]))

    def test_row_naming_a_consolidated_text(self):
        result = self.run_rows([row(doc_id=_VBHN)], self.base(), self.vbhn())
        self.assertEqual((self.tagged(result), self.codes(result)),
                         ({}, [("contract_type_doc_is_consolidated", _VBHN)]))


class PositionTests(Case):
    """Chunks made by hand: positions that the parser would not give in a short made-up document."""

    def run_tag(self, locator, chunk_locators, units=("d3", "d36")):
        text = "".join(f"{unit} phải có.\n" for unit in units)
        nodes, start = [], 0
        for unit in units:
            end = text.index("\n", start) + 1
            nodes.append({"level": "dieu", "locator": unit, "char_start": start, "char_end": end, "children": []})
            start = end
        chunks = [{"chunk_id": f"{_DOC}#{loc}"} for loc in chunk_locators]
        meta = {"doc_id": _DOC, "doc_type": "nghi_dinh"}
        warnings = tag([Entry(meta, chunks, nodes, text)], {_DOC: {"is_consolidated": False}},
                       [row(locator, "phải có")])
        return [c["chunk_id"].split("#")[1] for c in chunks if "contract_types" in c], [w["code"] for w in warnings]

    def test_d3_does_not_match_d36(self):
        self.assertEqual(self.run_tag("d3", ["d3", "d36", "d36k1"]), (["d3"], []))

    def test_range_chunk_and_pieces(self):
        self.assertEqual(self.run_tag("d36", ["d36k2-k4", "d36k5~2", "d3k1-k2"]), (["d36k2-k4", "d36k5~2"], []))

    def test_proven_row_without_a_chunk(self):
        self.assertEqual(self.run_tag("d3", ["d36"]), ([], ["contract_type_not_attached"]))


class FileTests(Case):
    def load(self, content):
        self.manifest(self.base())
        self.requirements(content)
        return load_manifest(self.folder)

    def test_missing_file_is_a_warning(self):
        self.manifest(self.base())
        (self.folder / "contract_requirements.json").unlink()
        result = load_manifest(self.folder)
        self.assertEqual((result.contract_requirements, result.blocked), ([], []))
        self.assertEqual(len(result.warnings), 1)
        self.assertIn("contract_requirements.json", result.warnings[0])

    def test_bad_rows_are_listed_and_the_others_kept(self):
        repeated_key = json.dumps(row("d1"), ensure_ascii=False)[:-1] + ', "muc_do": "cam"}'
        good = json.dumps(row(), ensure_ascii=False)
        wrong = json.dumps(row(muc_do="tuy_y"), ensure_ascii=False)
        blank = json.dumps(row(verified_by=""), ensure_ascii=False)
        result = self.load(f"[{wrong}, {good}, {repeated_key}, {good}, {blank}, 5]")
        self.assertEqual(result.contract_requirements, [row()])
        self.assertEqual([(b.file, b.line) for b in result.blocked],
                         [("contract_requirements.json", n) for n in (1, 3, 4, 5, 6)])
        self.assertEqual(result.blocked[0].doc_id, _DOC)
        self.assertIn("muc_do", result.blocked[0].reason)
        self.assertIn("khóa JSON lặp", result.blocked[1].reason)

    def test_unusable_file_gives_no_row(self):
        for content in ("[", json.dumps({"rows": [row()]}), "\ud7ff"):
            with self.subTest(content=content[:5]):
                result = self.load(content)
                self.assertEqual((result.contract_requirements, len(result.blocked)), ([], 1))
                self.assertIn("cả file", result.blocked[0].reason)
                self.assertEqual(len(result.documents), 1)

    def test_build_reports_blocked_rows(self):
        result = self.run_rows([row(), row(muc_do="tuy_y")])
        self.assertEqual([b.line for b in result.blocked_lines], [2])
        self.assertEqual(list(self.tagged(result)), [f"{_DOC}#d2"])
