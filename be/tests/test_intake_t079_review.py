"""T079: what the review of the code found (spec 001 FR-032 to FR-034, spec 002 FR-016 ý 9, 11). All data is made up."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NUM
from tests.fixtures_cli import run_cli
from tests.test_ingestion_v2_build import BuildCase, docx

FIRST, SECOND = "09/2098/NĐ-CP", "08/2097/NĐ-CP"
QUOTES = [f"Nghị định số {n} hết hiệu lực kể từ ngày Nghị định này có hiệu lực, trừ {c}." for n, c in (
    (FIRST, "trường hợp quy định tại Điều 5"), (SECOND, "trường hợp quy định tại Điều 7"))]
ADMIN = "12/2099/QĐ-TTg"
PAGE = "05_2099_ND-CP__thu__nguon.html"
TEXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."


def repeal(number: str, quote: str, condition: str | None) -> dict:
    row = b5.relation("repeals", NUM, quote, NUM, source_locator="d2",
                      target_doc_id=number.replace("/", "_").replace("NĐ", "ND"))
    if condition:
        row["exceptions"] = [{"locators": None, "condition": condition, "until": None,
                              "provenance": b5.quote(quote, NUM)}]
    return row


class TwoSentencesTests(b5.DataCase):
    def test_the_exception_of_one_text_does_not_settle_the_other(self):
        first = repeal(FIRST, QUOTES[0], "trường hợp quy định tại Điều 5")
        for other, settled in ((None, False), ("trường hợp quy định tại Điều 7", True)):
            with self.subTest(settled=settled):
                self.setUp()
                self.item(extra=(" ".join(QUOTES),), lines=(first, repeal(SECOND, QUOTES[1], other)))
                codes = {i["code"] for i in self.report()["items"] if i["severity"] == "block"}
                self.assertEqual("expiry_with_exception" not in codes, settled)
                self.review(decisions=[ACCEPT_STATUS])
                if settled:
                    self.assertTrue(self.approve().changed)
                else:
                    self.refused("expiry_with_exception")


class NumberTests(b5.DataCase):
    def test_a_number_without_its_year_does_not_name_a_text_that_ends(self):
        quote = "Bãi bỏ Nghị định số 09/NĐ-CP."
        self.item(extra=(quote,), lines=(b5.relation("repeals", NUM, quote, NUM, source_locator="d2",
                                                     target_doc_id="09_2098_ND-CP"),))
        self.assertIn("value_mismatch", {i["code"] for i in self.report()["items"] if i["severity"] == "block"})


class SuspendedPageTests(b5.DataCase):
    def test_the_page_is_no_proof_of_an_expired_status(self):
        html = "<html><body><p>Tình trạng hiệu lực: Ngưng hiệu lực</p></body></html>"
        quote = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01 tháng 6 năm 2099."
        row = {"type": "suspends", "source_doc_id": "12_2099_QD-TTG", "source_locator": None, "target_doc_id": DOC,
               "target_locator": None, "effective_from": "2099-06-01", "effective_to": None,
               "provenance": {**b5.human(), "evidence": quote}}
        for status, ok in (("con_hieu_luc", True), ("het_hieu_luc_toan_bo", False), ("chua_co_hieu_luc", False)):
            with self.subTest(status=status):
                self.setUp()
                self.item(snapshots={PAGE: html}, row={"status": status}, check=False)
                self.b4()
                self.review(decisions=[], add_relations=[row])
                if ok:
                    self.assertTrue(self.approve().changed)
                else:
                    self.refused("")


class SavedDayTests(unittest.TestCase):
    def test_the_day_the_page_was_saved_goes_from_b1_to_the_store(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            e.make_inbox(root)
            page = root / "nhap" / "quy_pham" / "LD" / f"{e.DECREE}.html"
            page.write_text(fx.source_page_html(url=f"https://vbpl.vn/trang-mau-{e.DECREE}", status="Còn hiệu lực",
                                                valid_from="01/03/2020"), encoding="utf-8")
            os.utime(page, (2_000_000_000, 2_000_000_000))  # 2033-05-18 in Vietnam
            for step in ("b1", "b2"):
                self.assertEqual(run_cli(root, step, e.DECREE, today=b5.TODAY)[0], 0)
            e.propose(root, e.DECREE)
            run_cli(root, "b4", e.DECREE, today=b5.TODAY)
            folder = root / "xu_ly" / e.DECREE
            intake = json.loads((folder / "intake.json").read_text("utf-8"))
            self.assertEqual(validate("intake.schema.json", intake), [])
            self.assertEqual([day[:10] for day in intake["source_snapshot_saved_at"].values()], ["2033-05-18"])
            merged = json.loads((folder / "report.json").read_text("utf-8"))["merged_meta"]
            self.assertEqual(merged["status_checked_at"], "2033-05-18")

    def test_an_older_intake_has_no_such_day(self):
        self.assertEqual(validate("intake.schema.json", f.intake(source_snapshot=[PAGE])), [])


class ExceptionPlaceTests(BuildCase):
    def test_an_exception_without_a_place_stays_where_the_relation_is(self):
        exception = {"locators": None, "condition": "hợp đồng đã ký", "until": None,
                     "provenance": fm._quote("trừ hợp đồng đã ký", "02.docx")}
        row = fm.relation("b" * 16, type="repeals", target_locator="d2", effective_from="2099-09-01",
                          exceptions=[exception])
        result = self.build(self.add("01_2099_ND-CP", docx("Điều 1. Phạm vi mẫu", TEXT, "Điều 2. Đối tượng", TEXT)),
                            relations=[row])
        refs = {c["chunk_id"].split("#")[1]: c["effect_refs"] for c in result.chunks}
        self.assertEqual(refs, {"d1": [], "d2": ["b" * 16]})


if __name__ == "__main__":
    unittest.main()
