"""`status_outdated` of the IngestReport (spec 002 T075, FR-026, research R19). Documents and numbers are made up."""

import json
import unittest
from datetime import date

from ingestion import v2_report
from ingestion.v2_split import Options
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase

_DOC, _NEW, _VBHN = "01_2099_ND-CP", "09_2099_ND-CP", "04_VBHN-ABC"
_PAGE = f"{_DOC}__gia_lap__nguon.html"
_URL = "https://vbpl.vn/mau"
_BEFORE, _AFTER = date(2099, 6, 30), date(2099, 7, 1)


def link(type_="replaces", target=_DOC, day="2099-07-01", locator=None, **changes):
    return fm.relation("a" * 16, type=type_, source_doc_id=_NEW, target_doc_id=target, target_locator=locator,
                       effective_from=day, **changes)


class StatusCase(BuildCase):
    def stored(self, status, doc_id=_DOC, **changes):
        meta = self.add(doc_id, **changes)
        meta["status"] = status
        meta["provenance"]["status"] = meta["provenance"]["valid_from"]
        if meta["valid_to"]:
            meta["provenance"]["valid_to"] = meta["provenance"]["valid_from"]
        return meta

    def report(self, *metas, relations=(), day=_AFTER):
        result = self.build(*metas, relations=list(relations))
        self.assertEqual(result.blocked_lines, [])
        return v2_report.build_report(result, catalog=[], as_of=day, chunks_sha256="0", options=Options())

    def found(self, *metas, **options):
        return [(e["doc_id"], e["status"], e["concluded"], e["valid_to"])
                for e in self.report(*metas, **options)["status_outdated"]]

    def page(self, text):
        meta = self.stored("con_hieu_luc", source_url=_URL, source_snapshot=[_PAGE])
        path = self.folder / meta["domain"] / meta["doc_type"] / _PAGE
        path.write_text(f"<table><tr><td>Tình trạng hiệu lực</td><td>{text}</td></tr></table>", encoding="utf-8")
        return meta, path


class DayTests(StatusCase):
    def test_a_day_that_has_come(self):
        doc = self.stored("chua_co_hieu_luc")
        self.assertEqual(self.found(doc, day=date(2099, 2, 28)), [])
        self.assertEqual(self.found(doc, day=date(2099, 3, 1)), [(_DOC, "chua_co_hieu_luc", "con_hieu_luc", None)])

    def test_a_replacement_that_has_started(self):
        doc = self.stored("con_hieu_luc")
        self.assertEqual(self.found(doc, relations=[link()], day=_BEFORE), [])
        self.assertEqual(self.found(doc, relations=[link()]),
                         [(_DOC, "con_hieu_luc", "het_hieu_luc_toan_bo", "2099-06-30")])

    def test_a_change_of_one_article(self):
        doc = self.stored("con_hieu_luc")
        relation = link("amends", locator="d1")
        self.assertEqual(self.found(doc, relations=[relation], day=_BEFORE), [])
        self.assertEqual(self.found(doc, relations=[relation]),
                         [(_DOC, "con_hieu_luc", "het_hieu_luc_mot_phan", None)])

    def test_the_mark_is_never_before_the_launch(self):
        doc = self.stored("chua_co_hieu_luc", valid_from="2027-01-01", issued_date="2026-01-01")
        [entry] = self.report(doc, day=date(2026, 6, 1))["status_outdated"]
        self.assertEqual((entry["status_as_of"], entry["concluded"]), ("2027-01-01", "con_hieu_luc"))


class NotListedTests(StatusCase):
    def test_a_status_that_still_holds_or_has_no_evidence(self):
        ended = self.stored("het_hieu_luc_toan_bo", valid_to="2099-06-30")
        self.assertEqual(self.found(ended, relations=[link()]), [])
        for status in ("con_hieu_luc", "chua_xac_dinh", "het_hieu_luc_mot_phan"):
            with self.subTest(status=status):
                self.assertEqual(self.found(self.stored(status)), [])

    def test_a_separate_appendix_follows_its_parent(self):
        doc, appendix = self.stored("con_hieu_luc"), self.appendix(status="chua_co_hieu_luc")
        appendix["provenance"]["status"] = appendix["provenance"]["valid_from"]
        self.assertEqual(self.found(doc, appendix), [])


class SourceTests(StatusCase):
    def test_a_consolidated_text_goes_with_its_original(self):
        text = self.stored("con_hieu_luc", _VBHN, doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                           consolidated_through=[_NEW])
        self.assertEqual(self.found(text, relations=[link("amends", locator="d1")]), [])  # folded in already
        self.assertEqual(self.found(text, relations=[link()]),
                         [(_VBHN, "con_hieu_luc", "het_hieu_luc_toan_bo", "2099-06-30")])

    def test_the_saved_page_counts(self):
        meta, _ = self.page("Hết hiệu lực một phần")
        self.assertEqual(self.found(meta), [(_DOC, "con_hieu_luc", "het_hieu_luc_mot_phan", None)])

    def test_evidence_that_disagrees_concludes_nothing(self):
        meta, _ = self.page("Còn hiệu lực")
        self.assertEqual(self.found(meta, relations=[link()]), [])

    def test_a_page_that_cannot_be_read_is_said(self):
        meta, path = self.page("Hết hiệu lực một phần")
        path.unlink()
        report = self.report(meta, relations=[link()])
        self.assertEqual(report["status_outdated"], [])
        self.assertEqual([w["doc_id"] for w in report["warnings"] if w["code"] == "status_not_checked"], [_DOC])


class ReportTests(StatusCase):
    def test_only_reported_and_counted(self):
        doc = self.stored("con_hieu_luc")
        report = self.report(doc, relations=[link()])
        self.assertEqual(report["warning_counts"]["status_outdated"], 1)
        json.dumps(report, ensure_ascii=False)
        before = (self.folder / "manifest.jsonl").read_bytes()
        code, said = self.run_main()
        self.assertEqual((code, (self.folder / "manifest.jsonl").read_bytes()), (0, before))
        self.assertIn("status_outdated", said)  # by today the made-up decree has not started


if __name__ == "__main__":
    unittest.main()
