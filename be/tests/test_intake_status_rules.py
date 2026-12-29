"""Spec 002 T057, research R19: the status conclusion and the two files it changes."""

import csv
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake import status_rules
from intake.catalog import COLUMNS, read_catalog
from intake.html_text import SourcePage
from intake.schemas import validate
from intake.status_rules import conclude_status, record_status, status_as_of
from tests import fixtures_manifest as fm

MARK = "2099-03-01"
PAGE = "trang__nguon.html"


def relation(kind="repeals", effective="2099-02-01", target=None, source="02_2099_ND-CP", **more) -> dict:
    proof = {"method": "agent", "evidence": f"câu của {source} từ {effective}", "evidence_file": f"{source}.docx"}
    return {"type": kind, "source_doc_id": source, "source_locator": "d1", "target_doc_id": "01_2099_ND-CP",
            "target_locator": target, "effective_from": effective, "provenance": proof} | more


def run(catalog="chua_xac_dinh", relations=(), page=None, mark=MARK, **more):
    return conclude_status(status_as_of=mark, catalog_status=catalog, relations=relations, page=page,
                           page_file=PAGE if page else None, **more)


def page(status=None, valid_to=None):
    return SourcePage(text="", status=status, valid_to=valid_to)


class TableTests(unittest.TestCase):
    def test_row1_whole_repeal(self):
        for kind in ("repeals", "replaces"):
            out = run("con_hieu_luc", [relation(kind)])
            self.assertEqual((out.status, out.valid_to, out.conflict), ("het_hieu_luc_toan_bo", "2099-01-31", False))
            self.assertFalse(out.valid_to_missing)
            self.assertEqual(out.basis[0].method, "file_text")
            self.assertEqual(out.basis[0].evidence_file, "02_2099_ND-CP.docx")
            self.assertEqual(out.valid_to_basis, out.basis[0])

    def test_row1_wins_over_row2(self):
        self.assertEqual(run(relations=[relation()], valid_from="2099-06-01").status, "het_hieu_luc_toan_bo")

    def test_row2_not_yet_in_force(self):
        proof = {"method": "file_text", "evidence": "có hiệu lực từ 1/6/2099", "evidence_file": "a.docx"}
        out = run("con_hieu_luc", [relation("amends", target="d2")], valid_from="2099-06-01",
                  valid_from_provenance=proof)
        self.assertEqual((out.status, out.basis[0].quote), ("chua_co_hieu_luc", proof["evidence"]))

    def test_row3_specific_position(self):
        for kind in ("repeals", "replaces", "amends"):
            out = run("con_hieu_luc", [relation(kind, target="d5k1")])
            self.assertEqual((out.status, out.valid_to), ("het_hieu_luc_mot_phan", None), kind)
        self.assertEqual(run("con_hieu_luc", [relation("amends")]).status, "het_hieu_luc_mot_phan")  # FR-016, R19

    def test_relations_that_do_not_count(self):
        cases = {
            "supplements": relation("supplements", target="d5"),
            "guides": relation("guides", effective=None),
            "partial cả văn bản": relation(partial=True),
        }
        for name, item in cases.items():
            with self.subTest(name):
                self.assertIsNone(run("con_hieu_luc", [item]).status)

    def test_merged_amendment_does_not_count_for_vbhn(self):
        merged = relation("amends", target="d5", source="02_2099_ND-CP")
        later = relation("amends", target="d6", source="03_2099_ND-CP")
        through = ["02_2099_ND-CP"]
        self.assertIsNone(run(relations=[merged], consolidated_through=through).status)
        out = run(relations=[merged, later], consolidated_through=through)
        self.assertEqual((out.status, out.basis[0].source_doc_id), ("het_hieu_luc_mot_phan", "03_2099_ND-CP"))

    def test_row4_source_page(self):
        cases = {
            "Còn hiệu lực": "con_hieu_luc", "hết hiệu lực một phần": "het_hieu_luc_mot_phan",
            "Hết hiệu lực": "het_hieu_luc_toan_bo", "hết hiệu lực toàn bộ": "het_hieu_luc_toan_bo",
            "chưa có hiệu lực": "chua_co_hieu_luc",
        }
        for printed, expected in cases.items():
            out = run(page=page(printed, "15/1/2099"))
            self.assertEqual((out.status, out.basis[0].quote, out.basis[0].method), (expected, printed, "source_page"))
            self.assertEqual(out.valid_to, "2099-01-15" if expected == "het_hieu_luc_toan_bo" else None)

    def test_row4_expired_page_without_date_is_missing_valid_to(self):
        out = run(page=page("hết hiệu lực toàn bộ"))
        self.assertEqual((out.status, out.valid_to, out.valid_to_missing), ("het_hieu_luc_toan_bo", None, True))

    def test_row5_catalog_is_stale(self):
        out = run("chua_co_hieu_luc", valid_from="2099-02-01")
        self.assertEqual((out.status, out.basis[0].kind), ("con_hieu_luc", "valid_from"))
        self.assertIsNone(run("chua_co_hieu_luc").status)

    def test_row6_keeps_catalog(self):
        for catalog, kept in (("con_hieu_luc", "con_hieu_luc"), ("", "chua_xac_dinh")):
            out = run(catalog, valid_from="2099-01-01")
            self.assertEqual((out.status, out.effective_status, out.conflict), (None, kept, False))
            self.assertFalse(out.valid_to_missing)

    def test_catalog_expired_without_conclusion(self):
        out = run("het_hieu_luc_toan_bo")
        self.assertEqual((out.status, out.valid_to, out.valid_to_missing), (None, None, True))
        out = run("het_hieu_luc_toan_bo", page=page(valid_to="15/1/2099"))
        self.assertEqual((out.status, out.valid_to, out.valid_to_missing), (None, "2099-01-15", False))


class ConflictTests(unittest.TestCase):
    def check(self, out, pieces):
        self.assertEqual((out.status, out.conflict, out.effective_status), (None, True, "con_hieu_luc"))
        self.assertEqual(len(out.basis), pieces, out.reason)

    def test_page_against_evidence(self):
        cases = {
            "toàn bộ / còn": ([relation()], "còn hiệu lực", None, None, 2),
            "toàn bộ / ngày khác": ([relation()], "hết hiệu lực", "1/3/2099", None, 3),
            "một phần / còn": ([relation(target="d5")], "còn hiệu lực", None, None, 2),
            "một phần / hết toàn bộ": ([relation(target="d5")], "hết hiệu lực", None, None, 2),
            "chưa hiệu lực / còn": ([], "còn hiệu lực", None, "2099-06-01", 2),
            "trang cũ ghi chưa hiệu lực": ([], "chưa có hiệu lực", None, "2099-01-01", 2),
            "bãi bỏ sắp tới / trang ghi đã hết": ([relation(effective="2099-09-01")], "hết hiệu lực", None, None, 2),
            "ngưng hiệu lực": ([], "ngưng hiệu lực", None, None, 1),
        }
        for name, (relations, printed, end, start, pieces) in cases.items():
            with self.subTest(name):
                self.check(run("con_hieu_luc", relations, page(printed, end), valid_from=start), pieces)

    def test_page_that_agrees(self):
        for end in (None, "31/1/2099", "1/2/2099"):
            out = run(relations=[relation()], page=page("hết hiệu lực toàn bộ", end))
            self.assertEqual((out.status, out.valid_to, out.conflict), ("het_hieu_luc_toan_bo", "2099-01-31", False))

    def test_two_repeals_with_different_dates(self):
        other = relation(effective="2099-02-15", source="03_2099_ND-CP")
        self.check(run("con_hieu_luc", [relation(), other]), 2)

    def test_conflict_with_expired_catalog_misses_valid_to(self):
        out = run("het_hieu_luc_toan_bo", [relation(target="d5")], page("còn hiệu lực"))
        self.assertEqual((out.conflict, out.valid_to_missing), (True, True))

    def test_result_does_not_depend_on_relation_order(self):
        items = [relation("amends", target="d5"), relation("amends", target="d6", source="03_2099_ND-CP")]
        self.assertEqual(run(relations=items), run(relations=items[::-1]))


class DateTests(unittest.TestCase):
    def test_valid_from_boundary(self):
        for mark, expected in (("2099-05-31", "chua_co_hieu_luc"), ("2099-06-01", "con_hieu_luc"),
                               ("2099-06-02", "con_hieu_luc")):
            out = run("chua_co_hieu_luc", mark=mark, valid_from="2099-06-01")
            self.assertEqual(out.status, expected, mark)

    def test_expiry_boundary(self):
        for mark, expected in (("2099-01-31", None), ("2099-02-01", "het_hieu_luc_toan_bo"),
                               ("2099-02-02", "het_hieu_luc_toan_bo")):
            self.assertEqual(run(relations=[relation()], mark=mark).status, expected, mark)
        for mark, expected in (("2099-01-31", None), ("2099-02-01", "het_hieu_luc_mot_phan")):
            self.assertEqual(run(relations=[relation(target="d5")], mark=mark).status, expected, mark)

    def test_status_as_of(self):
        self.assertEqual(status_as_of(dt.date(2026, 12, 31)), "2027-01-01")
        self.assertEqual(status_as_of(dt.date(2027, 1, 2)), "2027-01-02")
        self.assertEqual(status_as_of(dt.date(2030, 1, 1), "2027-05-05"), "2027-05-05")
        with self.assertRaises(ValueError):
            status_as_of(dt.date(2027, 1, 1), "20270505")

    def test_bad_input_raises(self):
        for change in ({"catalog": "sai"}, {"relations": [relation(effective=None)]}, {"mark": "hôm nay"}):
            with self.subTest(change), self.assertRaises(ValueError):
                run(**change)
        with self.assertRaises(ValueError):
            conclude_status(status_as_of=MARK, catalog_status="", page=page("còn hiệu lực"))


class SchemaTests(unittest.TestCase):
    def test_expired_meta_needs_valid_to(self):
        meta = fm.document_meta() | {"status": "het_hieu_luc_toan_bo", "valid_to": None}
        meta["provenance"]["status"] = {"method": "file_text", "evidence": "câu trích mẫu", "evidence_file": "a.docx"}
        meta["provenance"]["valid_to"] = dict(meta["provenance"]["status"])
        self.assertTrue(any(e.startswith("valid_to") for e in validate("document-meta.schema.json", meta)))
        meta["valid_to"] = "2099-01-31"
        self.assertFalse(any(e.startswith("valid_to") for e in validate("document-meta.schema.json", meta)))


class RecordTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.catalog = Path(folder.name) / "catalog.csv"
        self.report = Path(folder.name) / "xu_ly" / "bao_cao_hieu_luc.csv"
        self.set_status("con_hieu_luc")

    def set_status(self, status):
        row = {"id": "LD-01", "official_number": "01/2099/NĐ-CP", "status": status, "download_status": "da_tai"}
        text = ",".join(COLUMNS) + "\n" + ",".join(row.get(c, "") for c in COLUMNS) + "\n"
        self.catalog.write_bytes(text.encode("utf-8"))

    def record(self, result, date="2099-03-01"):
        return record_status(self.catalog, self.report, "LD-01", result, date=date)

    def rows(self):
        with self.report.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_change_is_written_once(self):
        out = run("con_hieu_luc", [relation()])
        self.assertTrue(self.record(out))
        self.assertEqual(read_catalog(self.catalog)[0]["status"], "het_hieu_luc_toan_bo")
        self.assertEqual(self.rows(), [{
            "id": "LD-01", "official_number": "01/2099/NĐ-CP", "old_status": "con_hieu_luc",
            "new_status": "het_hieu_luc_toan_bo", "evidence": "câu của 02_2099_ND-CP từ 2099-02-01",
            "evidence_file": "02_2099_ND-CP.docx", "date": "2099-03-01"}])
        before = self.report.read_bytes()
        self.assertFalse(self.record(out, "2099-03-02"))
        self.assertEqual(self.report.read_bytes(), before)

    def test_rerun_after_a_stopped_run_adds_no_second_row(self):
        out = run("con_hieu_luc", [relation()])
        with mock.patch.object(status_rules, "update_row", side_effect=OSError), self.assertRaises(OSError):
            self.record(out)
        self.assertEqual(len(self.rows()), 1)
        self.assertTrue(self.record(out, "2099-03-02"))
        self.assertEqual(len(self.rows()), 1)

    def test_a_later_change_back_and_again_is_reported_each_time(self):
        partly = run("con_hieu_luc", [relation(target="d5")])
        for out in (partly, run("het_hieu_luc_mot_phan", page=page("còn hiệu lực")), partly):
            self.assertTrue(self.record(out))
        self.assertEqual([r["new_status"] for r in self.rows()],
                         ["het_hieu_luc_mot_phan", "con_hieu_luc", "het_hieu_luc_mot_phan"])

    def test_nothing_to_record(self):
        before = self.catalog.read_bytes()
        for out in (run("con_hieu_luc"), run("con_hieu_luc", [relation()], page("còn hiệu lực")),
                    run("con_hieu_luc", page=page("còn hiệu lực"))):
            self.assertFalse(self.record(out))
        self.assertEqual(self.catalog.read_bytes(), before)
        self.assertFalse(self.report.exists())

    def test_wrong_report_header_or_id_changes_nothing(self):
        out, before = run("con_hieu_luc", [relation()]), self.catalog.read_bytes()
        with self.assertRaises(ValueError):
            record_status(self.catalog, self.report, "LD-99", out, date=MARK)
        self.report.parent.mkdir()
        self.report.write_text("a,b\n1,2\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            self.record(out)
        self.assertEqual(self.catalog.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
