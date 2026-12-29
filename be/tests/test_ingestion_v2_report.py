"""T032: IngestReport (spec 002 FR-007, FR-035, data-model §9). Documents, numbers and catalog rows are made up."""

import contextlib
import csv
import hashlib
import io
import json
import unittest
from datetime import date
from types import SimpleNamespace

from ingestion import v2_build, v2_chunker, v2_report
from ingestion.v2_dedupe import Dropped
from ingestion.v2_gaps import find_gaps
from ingestion.v2_split import Options
from intake.catalog import COLUMNS
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx
from tests.test_ingestion_v2_gates import scanned_pdf

_DOC, _LAW, _VBHN = "01_2099_ND-CP", "02_2099_ND-CP", "04_VBHN-ABC"
_NUMBER, _LAW_NUMBER = "01/2099/NĐ-CP", "02/2099/NĐ-CP"
_TODAY = date(2099, 4, 1)
_TEXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TEXT, "Điều 2. Đối tượng mẫu", f"1. {_TEXT}", f"2. {_TEXT}")


def row(catalog_id="LD-02", number=_LAW_NUMBER, role="Sửa đổi", notes=f"Liên quan: {_NUMBER}", **changes):
    doc_id = number.replace("Đ", "D").replace("/", "_")
    out = dict.fromkeys(COLUMNS, "")
    out.update(id=catalog_id, official_number=number, doc_id=doc_id, role=role, notes=notes, download_status="da_tai")
    return out | changes


class Case(BuildCase):
    def base(self, **changes):
        return self.add(_DOC, docx(*_LINES), **changes)

    def vbhn(self, through=(_LAW,), **changes):
        return self.add(_VBHN, docx(*_LINES), is_consolidated=True, consolidates=_DOC,
                        consolidated_through=list(through), doc_type="vbhn", **changes)

    def gaps(self, *records, catalog=(), relations=(), as_of=_TODAY):
        return find_gaps(self.build(*records, relations=relations), list(catalog), as_of)


class AmenderTests(Case):
    def test_amending_document_waiting_for_ocr(self):
        scan = self.add(_LAW, scanned_pdf(), file_format="pdf", file_name="mau.pdf")
        [found] = self.gaps(self.base(), scan, relations=[fm.relation()], catalog=[row()])["amender_not_ingested"]
        self.assertEqual((found["amender"]["official_number"], found["amended"]["doc_id"]), ("02/2099/ND-CP", _DOC))
        self.assertIn("bị chặn", found["reason"])
        self.assertIn("scan", found["reason"])
        self.assertEqual((found["effective_from"], found["relation_ids"], found["catalog_id"]),
                         (["2099-06-01"], ["0123456789abcdef"], "LD-02"))

    def test_amender_missing_from_the_manifest(self):
        for catalog, relations in ([row()], []), ([row()], [fm.relation()]), ([], [fm.relation()]):
            with self.subTest(catalog=len(catalog), relations=len(relations)):
                found = self.gaps(self.base(), catalog=catalog, relations=relations)["amender_not_ingested"]
                self.assertEqual([f["amender"]["doc_id"] for f in found], [_LAW])
                self.assertIn("da_tai" if catalog else "không có dòng danh mục", found[0]["reason"])
                self.assertEqual(found[0]["effective_from"], ["2099-06-01"] if relations else [])

    def test_only_a_blocked_manifest_line_explains_the_absence(self):
        base = self.base()
        self.manifest(base, fm.document_meta(_LAW, issued_date="hỏng"), relations=[fm.relation()])
        rows = json.dumps([{"doc_id": _LAW}])  # a broken requirements row names the same document
        (self.folder / "contract_requirements.json").write_text(rows, encoding="utf-8")
        found = find_gaps(v2_build.build(Options.from_env()), [], _TODAY)["amender_not_ingested"]
        self.assertIn("manifest.jsonl", found[0]["reason"])
        self.manifest(base, relations=[fm.relation()])
        (self.folder / "contract_requirements.json").write_text(rows, encoding="utf-8")
        found = find_gaps(v2_build.build(Options.from_env()), [], _TODAY)["amender_not_ingested"]
        self.assertNotIn("contract_requirements", found[0]["reason"])

    def test_no_warning_when_nothing_is_missing(self):
        relations = [fm.relation()]
        cases = {"amender has chunks": ([self.base(), self.add(_LAW)], relations, [row()]),
                 "merged consolidated text": ([self.base(), self.vbhn()], relations, [row()]),
                 "target not in the store": ([self.add(_LAW)], [], [row(number="03/2099/NĐ-CP")]),
                 "bo_qua row": ([self.base()], [], [row(download_status="bo_qua")]),
                 "guidance does not amend": ([self.base()], [fm.relation(type="guides")], [])}
        for name, (records, approved, catalog) in cases.items():
            with self.subTest(name):
                found = self.gaps(*records, relations=approved, catalog=catalog)
                self.assertEqual(found["amender_not_ingested"], [])

    def test_consolidated_text_that_has_not_merged_or_has_no_chunk(self):
        for record in (self.vbhn(through=("03_2099_ND-CP",)), self.vbhn(file_sha256="1" * 64)):
            found = self.gaps(self.base(), record, catalog=[row()])["amender_not_ingested"]
            self.assertEqual([f["amender"]["doc_id"] for f in found], [_LAW])

    def test_amending_row_without_a_target_is_only_listed(self):
        rows = [row(notes="Chưa rõ"), row("LD-03", "03/2099/NĐ-CP", notes=f"Xem {_NUMBER}"),
                row("LD-04", "04/2099/NĐ-CP", notes="", download_status="bo_qua")]
        found = self.gaps(self.base(), catalog=rows)
        self.assertEqual([r["catalog_id"] for r in found["amending_rows_without_target"]], ["LD-02", "LD-03"])
        self.assertEqual(found["amender_not_ingested"], [])


class ReplacementTests(Case):
    def listed(self, *rows):
        return [r["catalog_id"] for r in self.gaps(self.base(), catalog=rows)["possible_replacement"]]

    def test_later_row_of_the_same_kind_is_listed_for_a_person(self):
        self.assertEqual(self.listed(row(number="09/2100/NĐ-CP", role="Hướng dẫn")), ["LD-02"])
        self.assertEqual(self.listed(row(number="09/2099/NĐ-CP", role="Gốc")), ["LD-02"])

    def test_not_listed(self):
        older = row(number="09/2098/NĐ-CP", role="Hướng dẫn")
        other_kind = row(number="09/2100/TT-BNV", role="Hướng dẫn")
        no_year = row(number="09/VBHN-BNV", role="Hợp nhất")
        has_chunks = row(number="01/2099/NĐ-CP", role="Gốc", notes="Liên quan: 01/2099/NĐ-CP")
        skipped = row(number="09/2100/NĐ-CP", role="Gốc", download_status="bo_qua")
        amending = row(number="09/2100/NĐ-CP")
        self.assertEqual(self.listed(older, other_kind, no_year, has_chunks, skipped, amending), [])

    def test_kind_of_a_national_assembly_number_comes_from_the_title(self):
        law = self.add("10_2099_QH99", docx(*_LINES), doc_type="luat")
        new = row(number="20/2100/QH99", role="Gốc", notes="Liên quan: 10/2099/QH99")
        for title, expected in (("Luật Mẫu", 1), ("Bộ luật Mẫu", 0), ("Văn bản mẫu", 0)):
            found = self.gaps(law, catalog=[{**new, "title": title}])["possible_replacement"]
            self.assertEqual(len(found), expected, title)


class CurrentTextTests(Case):
    def missing(self, *records, as_of=_TODAY, **changes):
        relations = [fm.relation(**{"target_locator": "d2k2", **changes})]
        return self.gaps(*records, relations=relations, as_of=as_of)["current_text_missing"]

    def test_consolidated_text_alone_holds_only_the_new_words(self):
        [found] = self.missing(self.vbhn())
        self.assertEqual((found["target_doc_id"], found["locator"], found["effective_from"]),
                         (_DOC, "d2k2", "2099-06-01"))
        self.assertEqual(len(self.missing(self.vbhn(), type="replaces")), 1)
        self.assertEqual(len(self.missing(self.vbhn(), target_locator=None)), 1)

    def test_not_missing(self):
        self.assertEqual(self.missing(self.base(), self.vbhn()), [])  # the original holds the words in force
        self.assertEqual(self.missing(self.base()), [])
        self.assertEqual(self.missing(self.vbhn(), type="supplements"), [])  # nothing came before
        self.assertEqual(self.missing(self.vbhn(), as_of=date(2099, 6, 1)), [])  # the new words apply
        self.assertEqual(self.missing(self.vbhn(through=("03_2099_ND-CP",))), [])  # it holds the old words

    def test_text_of_another_position_does_not_count(self):
        short = self.add(_DOC, docx("Điều 1. Phạm vi mẫu", _TEXT))
        self.assertEqual(len(self.missing(short)), 1)

    def test_a_dropped_repeat_is_still_in_the_store(self):
        result = self.build(self.base(), relations=[fm.relation(target_locator="d2k2")])
        result.chunks = []  # as if every chunk repeated another document
        self.assertEqual(find_gaps(result, [], _TODAY)["current_text_missing"], [])


class ReportTests(Case):
    def run_report(self, *extra):
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = v2_chunker.main(["--out", str(self.out), *extra])
        return code, self.out.with_name(v2_report.REPORT_NAME).read_bytes(), stderr.getvalue()

    def catalog(self, *rows):
        folder = self.root / "danh_muc"
        folder.mkdir(exist_ok=True)
        with (folder / "catalog.csv").open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS)
            writer.writeheader()
            writer.writerows(rows)

    def test_counts_hash_and_day(self):
        self.manifest(self.base(), self.vbhn(), self.add("05_2099_ND-CP", b"broken"), relations=[fm.relation()])
        self.catalog(row(), row("LD-03", "03/2099/NĐ-CP", notes=""))
        code, data, printed = self.run_report("--as-of", "2099-04-01")
        report = json.loads(data)
        self.assertEqual((code, report["as_of"]), (1, "2099-04-01"))
        self.assertEqual(report["documents"], {"read": 3, "built": 2, "blocked": 1, "skipped": 0})
        self.assertEqual(report["blocked_documents"][0]["doc_id"], "05_2099_ND-CP")
        self.assertEqual(report["chunks_sha256"], hashlib.sha256(self.out.read_bytes()).hexdigest())
        self.assertEqual(report["chunks"]["total"], len(json.loads(self.out.read_bytes())))
        self.assertNotIn("catalog_unavailable", report["warning_counts"])
        self.assertEqual([r["catalog_id"] for r in report["amending_rows_without_target"]], ["LD-03"])
        self.assertEqual(report["settings"]["max_chars"], 2000)
        self.assertEqual(report["duplicates"]["cross_family_group_count"], 0)
        self.assertNotIn(_TEXT, data.decode("utf-8"))  # no text of the documents
        self.assertNotIn("catalog_unavailable", printed)

    def test_same_day_same_bytes_and_chunks_do_not_depend_on_the_day(self):
        self.manifest(self.vbhn(), relations=[fm.relation()])
        self.catalog()
        _, first, printed = self.run_report("--as-of", "2099-04-01")
        chunks = self.out.read_bytes()
        self.assertIn("CẢNH BÁO current_text_missing: 1", printed)
        self.assertEqual(self.run_report("--as-of", "2099-04-01")[1], first)
        _, later, _ = self.run_report("--as-of", "2099-07-01")
        self.assertEqual(self.out.read_bytes(), chunks)
        self.assertEqual(json.loads(later)["current_text_missing"], [])
        self.assertEqual(json.loads(self.run_report()[1])["as_of"], date.today().isoformat())

    def test_without_a_catalog_the_report_is_still_written(self):
        self.manifest(self.base(), relations=[fm.relation()])
        code, data, printed = self.run_report()
        report = json.loads(data)
        self.assertEqual((code, report["warning_counts"]["catalog_unavailable"]), (0, 1))
        self.assertEqual(report["warning_counts"]["amender_not_ingested"], 1)
        self.assertIn("CẢNH BÁO catalog_unavailable", printed)

    def test_bad_day_or_report_name_as_output(self):
        self.manifest(self.base())
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertRaises(SystemExit, v2_chunker.main, ["--out", str(self.out), "--as-of", "2099-13-01"])
            self.assertEqual(v2_chunker.main(["--out", str(self.root / v2_report.REPORT_NAME)]), 2)
        self.assertFalse((self.root / v2_report.REPORT_NAME).exists())


class CountTests(unittest.TestCase):
    def test_levels_titles_tables_sources_and_cut_text(self):
        def chunk(position, content="x", title="Tên", doc_id=_DOC, table=False):
            out = {"chunk_id": f"{doc_id}#{position}", "doc_id": doc_id, "content": content, "has_table": table}
            return out | ({"article_title": title} if title else {})

        chunks = [chunk("d1"), chunk("d5k", title=None), chunk("d2k1-k2", "Điều 2. Tên\n1. a"), chunk("d2k3~1"),
                  chunk("d2k3pb"), chunk("d7pa", "Điều 7. Tên\na) b"), chunk("d8~1", "Điều 8. Tên"),
                  chunk("pl01~2", title=None, table=True), chunk("d9", doc_id=_LAW)]
        result = SimpleNamespace(
            documents=1, built=set(), blocked=[v2_build.BlockedDocument(_LAW, "a" * 1000)], blocked_lines=[],
            skipped=[], warnings=[], chunks=chunks, dropped=[Dropped("a", "b")],
            repeated=[["a", "b"], ["c", "d", "e"]], cross_family_groups=3, dated=[],
            amending_expired=[], amending_unresolved=[],
            manifest=SimpleNamespace(documents=[fm.document_meta()], relations=[], blocked=[]))
        report = v2_report.build_report(result, catalog=[], as_of=_TODAY, chunks_sha256="0",
                                        options=v2_report.Options())
        counts = report["chunks"]
        self.assertEqual(counts["by_level"], {"dieu": 4, "khoan": 2, "diem": 2, "phu_luc": 1})
        self.assertEqual((counts["heading_merged"], counts["with_table"]), (2, 1))
        self.assertEqual(counts["missing_article_title"], [f"{_DOC}#d5k"])
        self.assertEqual(counts["missing_source_url"], [f"{_LAW}#d9"])
        self.assertEqual(report["duplicates"]["repeated_in_document_count"], 5)
        self.assertEqual(report["duplicates"]["cross_family_group_count"], 3)
        self.assertEqual((report["duplicates"]["dropped_count"], report["duplicates"]["dropped"]),
                         (1, [{"chunk_id": "a", "kept_chunk_id": "b"}]))
        self.assertEqual(len(report["blocked_documents"][0]["reason"]), 301)


if __name__ == "__main__":
    unittest.main()
