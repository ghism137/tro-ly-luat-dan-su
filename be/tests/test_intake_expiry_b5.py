"""T078: `expiry_with_exception` and `own_expiry_missing` from B4 to B5. All data is made up."""

import json
import unittest

from intake.report_md import render_report
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, NUM

EXC = "expiry_with_exception"
OWN = "own_expiry_missing"
OTHER = "Nghị định số 09/2098/NĐ-CP hết hiệu lực"
SELF = "Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100."
BOTH = "Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100 trừ các trường hợp sau:"
LAST_DAY = "2100-02-28"
NOTE = "Điều 5 còn áp dụng cho hồ sơ đang giải quyết"


def quoted(evidence: str = SELF) -> dict:
    return b5.quote(evidence, NUM, "file_text")


def override(value: object = LAST_DAY, provenance: dict | None = None, **changes) -> dict:
    return {"key": "valid_to", "action": "override", "value": value, "provenance": provenance or quoted(), **changes}


class Case(b5.DataCase):
    def found(self) -> list[tuple]:
        return sorted((i["code"], i["key"]) for i in self.report()["items"] if i["severity"] == "block")

    def decide(self, *decisions: dict) -> None:
        self.review(decisions=[ACCEPT_STATUS, *decisions])

    def refuses(self, pattern: str, *decisions: dict) -> None:
        with self.subTest(decisions=decisions):
            self.decide(*decisions)
            self.refused(pattern)


class ExceptionTests(Case):
    def setUp(self):
        super().setUp()
        sentence = f"Bãi bỏ {OTHER.removesuffix(' hết hiệu lực')}, trừ Điều 5."
        self.item(extra=(sentence,), lines=(b5.relation("repeals", NUM, sentence, NUM, target_doc_id="09_2098_ND-CP"),))

    def key(self) -> str:
        [(_, key)] = [entry for entry in self.found() if entry[0] == EXC]
        return key

    def test_blocks_and_matches_the_schema(self):
        report = self.report()
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertFalse(report["passed"])
        self.assertIn("trừ Điều 5", render_report(report))

    def test_only_a_noted_drop_or_a_recorded_exception_settles_it(self):
        key = self.key()
        for action, changes in (("accept", {}), ("accept", {"note": NOTE}), ("drop", {}), ("drop", {"note": "  "}),
                                ("override", {"value": "x", "provenance": b5.human(), "note": NOTE})):
            self.refuses(key, {"key": key, "action": action, **changes})
        self.decide({"key": key, "action": "drop", "note": NOTE})
        self.assertTrue(self.approve().changed)
        stored = self.files()
        self.assertFalse(self.approve().changed)
        self.assertEqual(self.files(), stored)

    def test_the_same_bytes_again(self):
        path = self.folder("LD-01") / "report.json"
        first = path.read_bytes()
        self.b4()
        self.assertEqual(path.read_bytes(), first)

    def test_a_report_without_the_entry_does_not_let_it_through(self):
        path = self.folder("LD-01") / "report.json"
        report = json.loads(path.read_text(encoding="utf-8"))
        report["items"] = [i for i in report["items"] if i["code"] != EXC]
        path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        self.review()
        self.refused("chạy lại B4")


class OwnExpiryTests(Case):
    def test_blocks_and_matches_the_schema(self):
        self.item(extra=(SELF,))
        self.assertEqual(self.found(), [(OWN, "valid_to"), ("status_unconfirmed", "status")])
        report = self.report()
        self.assertEqual(validate("report.schema.json", report), [])
        self.assertIn(SELF, render_report(report))

    def test_an_override_with_a_quote_or_a_link_fills_it(self):
        for proof in (quoted(), b5.human()):
            with self.subTest(proof["method"]):
                self.setUp()
                self.item(extra=(SELF,))
                self.decide(override(provenance=proof))
                self.assertTrue(self.approve().changed)
                self.assertEqual((self.meta()["valid_to"], self.meta()["provenance"]["valid_to"]), (LAST_DAY, proof))
                self.assertFalse(self.approve().changed)

    def test_a_noted_drop_leaves_it_empty(self):
        self.item(extra=(SELF,))
        self.decide({"key": "valid_to", "action": "drop", "note": "câu nói về văn bản khác"})
        self.assertTrue(self.approve().changed)
        self.assertIsNone(self.meta()["valid_to"])

    def test_what_is_refused(self):
        self.item(extra=(SELF,))
        self.refuses("valid_to", {"key": "valid_to", "action": "accept", "note": NOTE})
        self.refuses("valid_to", {"key": "valid_to", "action": "drop"})
        self.refuses("valid_to", {"key": "valid_to", "action": "drop", "note": " "})
        self.refuses("valid_to", override(value=None, provenance=b5.human()))
        self.refuses("value_mismatch", override(value="2100-03-01"))

    def test_with_a_proven_valid_to_nothing_is_asked(self):
        value = {"value": LAST_DAY, "provenance": b5.quote(SELF, NUM)}
        self.item(extra=(SELF,), proposed={"valid_to": value})
        self.assertNotIn((OWN, "valid_to"), self.found())
        # Dropping that value is not a word on the sentence, which the reviewer was not shown.
        self.refuses("own_expiry_missing", {"key": "valid_to", "action": "drop", "note": "sai ngày"})

    def test_a_rejected_value_of_the_agent_under_the_same_key(self):
        value = {"value": "2100-03-01", "provenance": b5.quote(SELF, NUM)}
        self.item(extra=(SELF,), proposed={"valid_to": value})
        self.assertEqual([c for c, k in self.found() if k == "valid_to"], [OWN, "value_mismatch"])
        self.refuses("valid_to", {"key": "valid_to", "action": "accept", "note": NOTE})
        self.refuses("valid_to", {"key": "valid_to", "action": "drop"})
        for decision in (override(), {"key": "valid_to", "action": "drop", "note": "không phải văn bản này"}):
            with self.subTest(decision["action"]):
                self.setUp()
                self.item(extra=(SELF,), proposed={"valid_to": value})
                self.decide(decision)
                self.assertTrue(self.approve().changed)

    def test_an_expired_text_without_a_day_under_the_same_key(self):
        row = {"status": "het_hieu_luc_toan_bo"}
        self.item(extra=(SELF,), row=row)
        self.assertEqual([c for c, k in self.found() if k == "valid_to"], ["missing_required", OWN])
        self.refuses("missing_required", {"key": "valid_to", "action": "drop", "note": "không phải văn bản này"})
        self.refuses("valid_to", {"key": "valid_to", "action": "accept"})
        self.decide(override())
        self.assertTrue(self.approve().changed)
        self.assertEqual(self.meta()["valid_to"], LAST_DAY)

    def test_both_codes_at_once(self):
        self.item(extra=(BOTH,))
        codes = [code for code, _ in self.found()]
        self.assertTrue({EXC, OWN} <= set(codes))
        [(_, key)] = [entry for entry in self.found() if entry[0] == EXC]
        ov_exc = {
            "key": key, "action": "override",
            "value": {"locators": None, "condition": "trừ các trường hợp sau", "until": None},
            "provenance": quoted(BOTH),
        }
        self.refuses("valid_to", ov_exc)
        self.refuses(key, override(provenance=quoted(BOTH.removesuffix(" trừ các trường hợp sau:"))))
        self.decide(ov_exc, override(provenance=quoted(BOTH.removesuffix(" trừ các trường hợp sau:"))))
        self.assertTrue(self.approve().changed)


if __name__ == "__main__":
    unittest.main()
