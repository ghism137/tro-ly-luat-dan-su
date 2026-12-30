"""B5: every refusal leaves the data folder byte for byte as it was (spec 002 T021, FR-017)."""

import json
import unicodedata
import unittest

from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM, human, quote


def override(key: str, value: object, provenance: dict) -> dict:
    return {"key": key, "action": "override", "value": value, "provenance": provenance}


class ReviewFileTests(b5.DataCase):
    def setUp(self):
        super().setUp()
        self.item()

    def test_review_missing_broken_or_for_another_item(self):
        self.refused("review.json")
        (self.folder("LD-01") / "review.json").write_text("{", encoding="utf-8")
        self.refused("review.json")
        self.review(extra=1)
        self.refused("schema")
        self.review()
        path = self.folder("LD-01") / "review.json"
        path.write_text(path.read_text(encoding="utf-8").replace("LD-01", "LD-09"), encoding="utf-8")
        self.refused("id trong review.json")

    def test_report_hash_differs(self):
        self.review(report_sha256="0" * 64)
        self.refused("report_sha256")

    def test_report_is_stale(self):
        self.review()
        with (self.folder("LD-01") / "text.md").open("ab") as handle:
            handle.write(b"\n x")
        self.refused("đã cũ")

    def test_entry_removed_from_the_report_by_hand(self):
        path = self.folder("LD-01") / "report.json"
        report = self.report()
        report["items"] = [i for i in report["items"] if i["code"] != "status_unconfirmed"]
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        self.review(decisions=[])
        self.refused("thiếu mục")

    def test_approver(self):
        name = unicodedata.normalize("NFC", "Bạn Một")
        self.item(row={"assignee": name}, intake={"crawler": name})  # as B1 writes them
        self.review()
        for by, why in (("  ", "trống"), (" " + unicodedata.normalize("NFD", "BẠN MỘT") + " ", "trùng")):
            self.refused(why, by=by)
        self.row("LD-01", NUM, assignee=" ")
        self.b4()
        self.review()
        self.refused("assignee trống")

    def test_decisions(self):
        self.review(decisions=[])
        self.assertIn("status_unconfirmed", self.refused("chưa có quyết định"))
        self.review(decisions=[ACCEPT_STATUS, {"key": "khong_co", "action": "accept"}])
        self.refused("không có trong report")
        self.review(decisions=[ACCEPT_STATUS, ACCEPT_STATUS])
        self.refused("cùng key")
        self.review(decisions=[{"key": "status", "action": "drop"}])
        self.refused("status")

    def test_row_not_due(self):
        self.row("LD-01", NUM, download_status="bo_qua")
        self.b4()
        self.review()
        self.refused("bo_qua")

    def test_bad_catalog_id(self):
        self.refused("mã danh mục", catalog_id="../LD-01")

    def test_stopped_at_b2(self):
        self.review()
        path = self.folder("LD-01") / "structure.json"
        tree = json.loads(path.read_text(encoding="utf-8"))
        tree["stopped"] = {"code": "no_article", "detail": "x"}
        path.write_text(json.dumps(tree), encoding="utf-8")
        (self.folder("LD-01") / "text.md").unlink()
        self.refused("no_article")

    def test_work_file_differs_from_intake(self):
        self.review()
        (self.folder("LD-01") / b5.file_name(NUM)).write_bytes(b"other")
        self.refused("file_sha256")

    def test_file_name_with_a_path(self):
        path = self.folder("LD-01") / "intake.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["original_pdf"] = "../../danh_muc/catalog.csv"
        path.write_text(json.dumps(record), encoding="utf-8")
        self.b4()
        self.review()
        self.refused("tên file")


class ProvenanceTests(b5.DataCase):
    def setUp(self):
        super().setUp()
        self.item()

    def test_link_check_only_for_status_and_dates(self):
        self.review(decisions=[ACCEPT_STATUS, override("official_title", "Một tên khác hẳn đi", human())])
        self.refused("method=human")

    def test_link_must_be_official_and_not_later_than_the_approval(self):
        for proof, why in ((human(source_url="https://vbpl.vn.evil.com/x"), "chính thống"),
                           (human(checked_at="2099-06-02"), "sau ngày duyệt"),
                           (human(source_url="http://vbpl.vn/x"), "chính thống")):
            self.review(decisions=[override("status", "con_hieu_luc", proof)])
            self.refused(why)
        self.review(decisions=[{**ACCEPT_STATUS, "provenance": quote(f.TITLE, NUM)}])
        self.refused("method=human")

    def test_quoted_override_must_pass_the_check_of_b4(self):
        for value, evidence, why in (("2099-05-02", b5.EFFECT, "value_mismatch"),
                                     ("2099-05-01", "Câu này không có trong file.", "evidence_not_found")):
            self.review(decisions=[ACCEPT_STATUS, override("valid_from", value, quote(evidence, NUM))])
            self.refused(why)

    def test_method_must_match_the_file_quoted(self):
        proof = quote(b5.EFFECT, NUM, "source_page")
        self.review(decisions=[ACCEPT_STATUS, override("valid_from", "2099-05-01", proof)])
        self.refused("evidence_file không đúng")

    def test_code_owned_field(self):
        self.review(decisions=[ACCEPT_STATUS, override("signers", " x ", quote(f.SIGNER, NUM))])
        self.refused("key 'signers'")


class BlockedCodeTests(b5.DataCase):
    def test_accept_does_not_keep_a_value_the_machine_shows_wrong(self):
        cases = {
            "value_mismatch": {"value": "2099-05-09", "provenance": quote(b5.EFFECT, NUM)},
            "evidence_not_found": {"value": "2099-05-01", "provenance": quote("Không có câu này.", NUM)},
        }
        for code, entry in cases.items():
            self.item(proposed={"valid_from": entry})
            self.review(decisions=[ACCEPT_STATUS, {"key": "valid_from", "action": "accept", "note": "ổn"}])
            self.assertIn(code, self.refused("còn mục block"))
            self.review(decisions=[ACCEPT_STATUS, {"key": "valid_from", "action": "drop"}])
            self.assertIn("valid_from", self.refused("còn mục block"))  # dropped, so now it is missing

    def test_catalog_mismatch(self):
        self.item()
        self.row("LD-01", "06/2099/NĐ-CP", doc_id=DOC)
        self.b4()
        self.review(decisions=[ACCEPT_STATUS, {"key": "official_number", "action": "accept", "note": "ổn"}])
        self.assertIn("catalog_mismatch", self.refused("còn mục block"))

    def test_missing_required_and_schema(self):
        self.item(proposed={"official_title": None})
        self.review(decisions=[ACCEPT_STATUS, {"key": "official_title", "action": "accept"}])
        self.assertIn("official_title", self.refused("còn mục block"))

    def test_repealed_needs_an_end_date(self):
        self.item(row={"status": "het_hieu_luc_toan_bo"})
        self.review(decisions=[ACCEPT_STATUS, {"key": "valid_to", "action": "accept"}])
        self.assertIn("valid_to", self.refused("còn mục block"))

    def test_source_mismatch_needs_a_note(self):
        self.item(intake={"saved_from_url": "https://vbpl.vn/khac"})
        self.review(decisions=[ACCEPT_STATUS, {"key": "source_url", "action": "accept", "note": " "}])
        self.assertIn("source_mismatch", self.refused("còn mục block"))
        self.review(decisions=[ACCEPT_STATUS, {"key": "source_url", "action": "accept", "note": "cùng trang"}])
        self.assertTrue(self.approve().changed)

    def test_structure_error_takes_only_accept_with_a_note(self):
        error = {"code": "article_gap", "detail": "d1, d3"}
        self.item(structure={"errors": [error]})
        key = "article_gap|d1, d3"
        for decision in ({"key": key, "action": "accept"}, {"key": key, "action": "accept", "note": "  "},
                         {"key": key, "action": "drop", "note": "n"},
                         {**override(key, 1, human()), "note": "n"}):
            self.review(decisions=[ACCEPT_STATUS, decision])
            self.assertIn("structure_error", self.refused("còn mục block"))

    def test_footnote_change_without_relation(self):
        self.row("LD-02", b5.NEW)
        self.consolidated(lines=())
        [entry] = [i for i in self.report("LD-03")["items"] if i["code"] == "amendment_without_relation"]
        decisions = [ACCEPT_STATUS, {"key": entry["key"], "action": "accept", "note": "n"}]
        self.review("LD-03", decisions)
        self.assertIn("amendment_without_relation", self.refused("còn mục block", catalog_id="LD-03"))
        self.review("LD-03", [ACCEPT_STATUS, {"key": entry["key"], "action": "drop"}])
        self.refused("LD-03|không có dòng", catalog_id="LD-03")
        # The missing relation added by the reviewer settles it; a wrong one is still checked.
        line = b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1", effective="2099-05-02")
        self.review("LD-03", decisions, add_relations=[line])
        self.refused("value_mismatch", catalog_id="LD-03")
        line["effective_from"] = "2099-05-01"
        line["provenance"] = quote(b5.NOTE, b5.VBHN, "file_text")
        self.review("LD-03", decisions, add_relations=[line])
        self.assertTrue(self.approve("LD-03").changed)

    def test_failed_relation_line_stays_until_dropped(self):
        bad = b5.relation("replaces", b5.NEW, "Câu không có trong file.", b5.NEW)
        self.row("LD-01", NUM)
        # No repealing sentence in this text: the line is made up, so dropping it leaves nothing to record.
        self.item("LD-02", b5.NEW, lines=(bad,), effect=b5.LATER, day="2099-05-15")
        [entry] = [i for i in self.report("LD-02")["items"] if i["code"] == "evidence_not_found"]
        self.review("LD-02", [ACCEPT_STATUS, {"key": entry["key"], "action": "accept", "note": "n"}])
        self.refused("evidence_not_found", catalog_id="LD-02")
        self.review("LD-02", [ACCEPT_STATUS, {"key": entry["key"], "action": "drop"}])
        self.assertTrue(self.approve("LD-02").changed)
        self.assertEqual(self.lines("relations.jsonl"), [])


if __name__ == "__main__":
    unittest.main()
