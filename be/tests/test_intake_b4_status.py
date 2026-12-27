"""B4: the status of a document and the source link rule."""

import unittest

from intake.legal_sources import has_link_flag, is_allowed_source, site_of
from tests.fixtures_b4 import URL, codes, proposed, quote, relation, report, row

BLOCK, WARN = "block", "warn"


def page(status="Còn hiệu lực", valid_from="01/05/2099", saved=URL, extra=""):
    return (f"<!-- saved from url=(0014){saved} -->\n<html><body><p>Tình trạng hiệu lực: {status}</p>"
            f"<p>Ngày có hiệu lực: {valid_from}</p>{extra}</body></html>")


SNAP = "05_2099_ND-CP__thu__nguon.html"


class LinkTests(unittest.TestCase):
    def test_hosts(self):
        for url in ("http://thuvienphapluat.vn/x", "https://vbpl.vn.evil.com/x", "https://vbpl.vn@evil.com/x",
                    "https://xtapchitoaan.vn/x"):
            self.assertFalse(is_allowed_source(url, link_flagged=True), url)
        for url in ("https://vbpl.vn/x", "https://congbao.chinhphu.vn/x", "https://tapchitoaan.vn/x"):
            self.assertTrue(is_allowed_source(url), url)
        self.assertFalse(is_allowed_source("http://toaandaklak.gov.vn/x"))
        self.assertTrue(is_allowed_source("http://toaandaklak.gov.vn/x", link_flagged=True))

    def test_flag_and_site(self):
        self.assertTrue(has_link_flag({"notes": "KIỂM LINK"}))
        self.assertFalse(has_link_flag({"notes": "kiểm sau"}))
        self.assertEqual((site_of("https://anle.toaan.gov.vn/a"), site_of("https://x.toaan.gov.vn/a"),
                          site_of("https://toaandaklak.gov.vn/a"), site_of("https://evil.com/a")),
                         ("anle_toaan", "toaan", "gov_khac", None))

    def test_report_applies_the_flag_of_the_row(self):
        url = "http://toaandaklak.gov.vn/x"
        out = report(catalog_row=row(source_url=url))
        self.assertIn(("schema", BLOCK), codes(out, "source_url"))
        self.assertNotIn("source_url", out["merged_meta"])
        out = report(catalog_row=row(source_url=url, notes="KIỂM LINK"))
        self.assertEqual(out["merged_meta"]["source_url"], url)
        self.assertEqual(codes(out, "source_url"), set())


class StatusTests(unittest.TestCase):
    def test_page_confirms_the_status(self):
        out = report(snapshots={SNAP: page()})
        self.assertTrue(out["passed"], out["items"])
        self.assertEqual(out["merged_meta"]["provenance"]["status"],
                         {"method": "source_page", "evidence": "Còn hiệu lực", "evidence_file": SNAP})

    def test_reader_conclusion_replaces_the_catalog_and_warns(self):
        out = report(approved_relations=(relation("amends", "2099-05-10", "d1"),))
        self.assertEqual(out["merged_meta"]["status"], "het_hieu_luc_mot_phan")
        [entry] = [i for i in out["items"] if i["code"] == "status_conflict"]
        self.assertEqual((entry["severity"], entry["catalog_value"]), (WARN, "con_hieu_luc"))
        self.assertIn("STATUS_AS_OF", entry["detail"])
        self.assertTrue(out["passed"], out["items"])

    def test_whole_repeal_sets_the_end_date(self):
        out = report(approved_relations=(relation("replaces", "2099-05-10"),))
        meta = out["merged_meta"]
        self.assertEqual((meta["status"], meta["valid_to"]), ("het_hieu_luc_toan_bo", "2099-05-09"))
        self.assertIn("valid_to", meta["provenance"])
        self.assertTrue(out["passed"], out["items"])

    def test_expired_without_a_date_is_missing(self):
        out = report(catalog_row=row(status="het_hieu_luc_toan_bo"))
        self.assertIn(("missing_required", BLOCK), codes(out, "valid_to"))

    def test_disagreeing_evidence_blocks_and_keeps_the_catalog(self):
        for given in ({"snapshots": {SNAP: page("Còn hiệu lực")},
                       "approved_relations": (relation("repeals", "2099-05-10"),)},
                      {"snapshots": {SNAP: page(), "b__nguon-2.html": page("Hết hiệu lực một phần")}}):
            out = report(**given)
            self.assertIn(("status_conflict", BLOCK), codes(out, "status"))
            self.assertEqual(out["merged_meta"]["status"], "con_hieu_luc")
            self.assertNotIn("status", out["merged_meta"]["provenance"])
            self.assertFalse(out["passed"])

    def test_consolidated_text_sees_relations_on_its_base(self):
        from tests.fixtures_b4 import intake, TEXT
        line = "hợp nhất Nghị định số 01/2099/NĐ-CP"
        out = report(intake=intake(doc_type="vbhn"), text=TEXT + "\n" + line,
                     proposed=proposed({"consolidates": {"value": "01_2099_ND-CP", "provenance": quote(line)}}),
                     approved_relations=(relation("repeals", "2099-05-10", target_doc_id="01_2099_ND-CP"),))
        self.assertEqual(out["merged_meta"]["status"], "het_hieu_luc_toan_bo")

    def test_agent_status_needs_the_saved_page(self):
        entry = {"value": "con_hieu_luc", "provenance": quote("Còn hiệu lực")}
        out = report(proposed=proposed({"status": entry}))
        self.assertIn(("evidence_not_found", BLOCK), codes(out, "status"))
        entry = {"value": "het_hieu_luc_toan_bo", "provenance": quote("Còn hiệu lực", file=SNAP)}
        out = report(proposed=proposed({"status": entry}), snapshots={SNAP: page()})
        self.assertIn(("value_mismatch", BLOCK), codes(out, "status"))

    def test_page_that_differs_blocks(self):
        out = report(snapshots={SNAP: page(valid_from="02/05/2099", saved="https://vbpl.vn/khac")})
        self.assertIn(("source_mismatch", BLOCK), codes(out, "valid_from"))
        self.assertIn(("source_mismatch", BLOCK), codes(out, "source_url"))


if __name__ == "__main__":
    unittest.main()
