"""Kiểm thử độc lập T079 cho B4 và B5: tạm ngưng, ngoại lệ hết hiệu lực, status_checked_at."""

from __future__ import annotations

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests import fixtures_b4 as f
from tests import fixtures_b5 as b5
from tests.fixtures_b4_relations import vbhn_text
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM, VBHN

OLD1, OLD1_DOC, OLD2, OLD2_DOC = "08/2097/NĐ-CP", "08_2097_ND-CP", "09/2098/NĐ-CP", "09_2098_ND-CP"
ADMIN, ADMIN_DOC, OTHER_ADMIN, OTHER_ADMIN_DOC = "12/2099/QĐ-TTg", "12_2099_QD-TTG", "99/2097/QĐ-TTg", "99_2097_QD-TTG"
PAGE1, PAGE2 = "05_2099_ND-CP__thu__nguon.html", "05_2099_ND-CP__thu__nguon-2.html"
COND = "trường hợp quy định tại Điều 1"


def _human(day: str = "2099-05-20", url: str = "https://vbpl.vn/x", evidence: str | None = None) -> dict:
    return {"method": "human", "source_url": url, "checked_at": day, **({"evidence": evidence} if evidence else {})}


def _susp_link(source: str, target: str, quote: str, end: str | None = None, loc: str | None = None, **extra) -> dict:
    return {"type": "suspends", "source_doc_id": source, "source_locator": None, "target_doc_id": target,
            "target_locator": loc, "effective_from": "2099-06-01", "effective_to": end,
            "provenance": _human(evidence=quote), **extra}


def _set_conflicts(folder: Path, conflicts: list[dict]) -> None:
    rec = json.loads((folder / "proposed.meta.json").read_text(encoding="utf-8")) | {"conflicts": conflicts}
    (folder / "proposed.meta.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")


class OmissionB4B5Tests(b5.DataCase):
    def test_two_suspension_sentences_with_only_one_suspends_relation_still_blocks(self):
        s1 = f"Ngưng hiệu lực Nghị định số {OLD1} kể từ ngày 01 tháng 6 năm 2099."
        s2 = f"Ngưng hiệu lực Nghị định số {OLD2} kể từ ngày 01 tháng 6 năm 2099."
        self.item(extra=(s1, s2), check=False)
        _set_conflicts(self.folder("LD-01"), [
            {"field": "suspends", "detail": s1, "evidence": [b5.quote(s1, NUM)]},
            {"field": "suspends", "detail": s2, "evidence": [b5.quote(s2, NUM)]}])
        self.b4()
        self.assertEqual([i["code"] for i in self.report()["items"]].count("suspension"), 2)
        only_first = b5.relation("suspends", NUM, s1, NUM, source_locator="d2", target_doc_id=OLD1_DOC,
                                 effective="2099-06-01", effective_to=None)
        self.review(decisions=[ACCEPT_STATUS], add_relations=[only_first])
        self.refused("suspension")

    def test_b3_suspension_conflict_not_settled_by_unrelated_document_suspends(self):
        s1 = f"Ngưng hiệu lực Nghị định số {OLD1} kể từ ngày 01 tháng 6 năm 2099."
        self.item(extra=(s1,), check=False)
        _set_conflicts(self.folder("LD-01"), [{"field": "suspends", "detail": s1, "evidence": [b5.quote(s1, NUM)]}])
        self.b4()
        unrelated_q = f"Quyết định số {OTHER_ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099."
        self.review(decisions=[ACCEPT_STATUS], add_relations=[_susp_link(OTHER_ADMIN_DOC, DOC, unrelated_q)])
        self.refused("suspension")

    def test_except_clause_for_multi_document_list_requires_exceptions_on_every_relation(self):
        lead = f"Các văn bản sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực, trừ {COND}:"
        i1, i2 = f"1. Nghị định số {OLD1};", f"2. Nghị định số {OLD2}."
        body = "\n".join(["Điều 1. Phạm vi", "Nội dung mẫu.", "Điều 2. Hiệu lực", f.EFFECT, lead, i1, i2])
        r1 = b5.relation("repeals", NUM, f"{lead} {i1}", NUM, source_locator="d2", target_doc_id=OLD1_DOC,
                         exceptions=[{"locators": None, "condition": COND, "until": None,
                                      "provenance": b5.quote(lead, NUM)}])
        r2 = b5.relation("repeals", NUM, f"{lead} {i1} {i2}", NUM, source_locator="d2", target_doc_id=OLD2_DOC)
        self.item(body=body, lines=(r1, r2))
        self.review(decisions=[ACCEPT_STATUS])
        self.refused("expiry_with_exception")

    def test_vbhn_with_except_in_body_blocks_until_recorded_unlike_footnote(self):
        orig_line = f"Văn bản này hợp nhất Nghị định số {NUM} và Nghị định số {NEW}."
        rep_exc = f"Nghị định số {OLD1} hết hiệu lực kể từ ngày Nghị định này có hiệu lực, trừ {COND}."
        props = {"consolidates": {"value": DOC, "provenance": b5.quote(orig_line, VBHN)},
                 "consolidated_through": {"value": [NEW_DOC], "provenance": b5.quote(orig_line, VBHN)}}
        am = b5.relation("amends", NEW, b5.NOTE, VBHN, "d1k1")
        self.item("LD-03", VBHN, doc_type="vbhn", body=f"{orig_line}\n{vbhn_text('', '', '[^1]')}",
                  notes={"1": f"{b5.NOTE} Bãi bỏ {OLD1}, trừ {COND}."}, lines=(am,), proposed=props)
        self.assertNotIn("expiry_with_exception", {i["code"] for i in self.report("LD-03")["items"]})

        self.setUp()
        rep = {"type": "repeals", "source_doc_id": DOC, "source_locator": "d2", "target_doc_id": OLD1_DOC,
               "target_locator": None, "effective_from": "2099-05-01", "provenance": b5.quote(rep_exc, VBHN)}
        self.item("LD-03", VBHN, doc_type="vbhn", body=f"{orig_line}\n{vbhn_text('', '', '[^1]')}\n{rep_exc}",
                  notes={"1": b5.NOTE}, lines=(am, rep), proposed=props)
        self.assertIn("expiry_with_exception", {i["code"] for i in self.report("LD-03")["items"]})
        self.review("LD-03", decisions=[ACCEPT_STATUS])
        self.refused("expiry_with_exception", "LD-03")
        self.approved("LD-03", decisions=[
            ACCEPT_STATUS, {"key": f"repeals|{DOC}#d2|{OLD1_DOC}#", "action": "override", "value": {
                "exceptions": [{"locators": None, "condition": COND, "until": None}]},
                "provenance": b5.quote(rep_exc, VBHN, "file_text")}])


class InvalidDataB4B5Tests(b5.DataCase):
    def test_effective_to_before_effective_from_and_off_by_one_wordings(self):
        self.item()
        open_q = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099."
        back_end = _human("2099-05-30", evidence=f"Tiếp tục có hiệu lực Nghị định số {NUM} từ ngày 01/06/2099.")
        self.review(decisions=[ACCEPT_STATUS], add_relations=[
            _susp_link(ADMIN_DOC, DOC, open_q, "2099-05-31", effective_to_provenance=back_end)])
        self.refused("value_mismatch")

        head = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099"
        tails = (" đến hết ngày 31/12/2099.", " đến ngày 31/12/2099.", "; tiếp tục có hiệu lực từ ngày 01/01/2100.")
        for tail in tails:
            q = head + tail
            for bad in ("2099-12-30", "2100-01-01"):
                self.setUp()
                self.item()
                self.review(decisions=[ACCEPT_STATUS], add_relations=[_susp_link(ADMIN_DOC, DOC, q, bad)])
                self.refused("value_mismatch")
            self.setUp()
            self.item()
            self.assertTrue(self.approved(decisions=[ACCEPT_STATUS],
                                          add_relations=[_susp_link(ADMIN_DOC, DOC, q, "2099-12-31")]).changed)

    def test_until_off_by_one_shortened_condition_missing_locators_and_bad_link_or_date(self):
        sent = ("Nghị định này hết hiệu lực kể từ ngày 01/03/2100, "
                "trừ hợp đồng lao động đã ký được thực hiện đến hết ngày 31/12/2100.")
        self.item(extra=(sent,))
        v_to = {"key": "valid_to", "action": "override", "value": "2100-02-28",
                "provenance": b5.quote(sent, NUM, "file_text")}
        c_ok, c_short = "hợp đồng lao động đã ký", "hợp đồng đã ký"
        for loc, cond, until in (("d1", c_ok, "2100-12-30"), ("d1", c_ok, "2101-01-01"),
                                 ("d1", c_short, "2100-12-31"), ("d99", c_ok, "2100-12-31")):
            bad_exc = {"locators": [loc], "condition": cond, "until": until}
            self.review(decisions=[ACCEPT_STATUS, v_to, {
                "key": "d2", "action": "override", "value": bad_exc, "provenance": b5.quote(sent, NUM, "file_text")}])
            self.refused("value_mismatch")

        self.setUp()
        self.item()
        q = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099."
        for bad_proof, err in ((_human("2099-05-20", "https://thuvienphapluat.vn/x", q), "schema"),
                               (_human("2099-05-20", "http://vbpl.vn/x", q), "schema"),
                               (_human("2099-06-02", "https://vbpl.vn/x", q), "value_mismatch")):
            self.review(decisions=[ACCEPT_STATUS],
                        add_relations=[_susp_link(ADMIN_DOC, DOC, q) | {"provenance": bad_proof}])
            self.refused(err)
        self.review(decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-06-02")}])
        self.refused("checked_at sau ngày duyệt")
        self.review(decisions=[{"key": "status", "action": "accept",
                                "provenance": _human("2099-05-20", "https://thuvienphapluat.vn/x")}])
        self.refused("nguồn chính thống")

    def test_until_off_by_one_with_truoc_ngay_must_be_rejected(self):
        sent = f"Bãi bỏ Nghị định số {OLD2}, trừ Điều 5 được tiếp tục áp dụng trước ngày 01/01/2100."
        self.item(extra=(sent,), lines=(b5.relation("repeals", NUM, sent, NUM, source_locator="d2",
                                                    target_doc_id=OLD2_DOC),))
        self.review(decisions=[ACCEPT_STATUS, {
            "key": f"repeals|{DOC}#d2|{OLD2_DOC}#", "action": "override",
            "value": {"exceptions": [{"locators": None, "condition": "Điều 5 được tiếp tục áp dụng",
                                      "until": "2100-01-01"}]},
            "provenance": b5.quote(sent, NUM, "file_text")}])
        self.refused("value_mismatch")

    def test_nonexistent_source_locator_in_current_document_must_be_rejected(self):
        s1 = f"Ngưng hiệu lực Nghị định số {OLD1} kể từ ngày 01 tháng 6 năm 2099."
        bad_loc = b5.relation("suspends", NUM, s1, NUM, source_locator="d99", target_doc_id=OLD1_DOC,
                              effective="2099-06-01", effective_to=None)
        self.item(extra=(s1,), lines=(bad_loc,))
        self.assertIn("value_mismatch", {i["code"] for i in self.report()["items"] if i["severity"] == "block"})

    def test_human_link_suspends_quote_naming_different_target_must_be_rejected(self):
        self.item()
        wrong_q = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {OLD2} từ ngày 01/06/2099."
        self.review(decisions=[ACCEPT_STATUS], add_relations=[_susp_link(ADMIN_DOC, DOC, wrong_q)])
        self.refused("value_mismatch")


class DatesAndReapproveB5Tests(b5.DataCase):
    def _triple(self) -> tuple[tuple, tuple, str]:
        [path] = list((self.root / "van_ban").rglob(f"{DOC}*.meta.json"))
        disk, mf = json.loads(path.read_text(encoding="utf-8")), self.meta(DOC)
        return ((disk["valid_from"], disk["valid_to"], disk["status"]),
                (mf["valid_from"], mf["valid_to"], mf["status"]), self.catalog("LD-01")["status"])

    def test_dates_status_identical_and_link_relation_kept_and_idempotent_bytes(self):
        self.item("LD-01", NUM)
        self.approved("LD-01", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-10")}])
        plain_1 = self._triple()
        rep_p = f"Bãi bỏ Nghị định số {NUM}."
        self.item("LD-02", NEW, extra=(rep_p,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("repeals", NEW, rep_p, NEW, source_locator="d2", effective="2099-05-15"),))
        self.approved("LD-02", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-20")}])
        plain_2 = self._triple()

        self.setUp()
        self.item("LD-01", NUM)
        sq = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099 đến hết ngày 31/12/2099."
        self.approved("LD-01", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-10")}],
                      add_relations=[_susp_link(ADMIN_DOC, DOC, sq, "2099-12-31", loc="d1")])
        snap = self.files()
        self.assertFalse(self.approve("LD-01").changed)
        self.assertEqual((self.files(), self._triple()), (snap, plain_1))

        rep_e = f"Bãi bỏ Nghị định số {NUM}, trừ {COND} được áp dụng đến hết ngày 31/12/2100."
        self.item("LD-02", NEW, extra=(rep_e,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("repeals", NEW, rep_e, NEW, source_locator="d2", effective="2099-05-15"),))
        self.review("LD-02", decisions=[ACCEPT_STATUS])
        self.refused("expiry_with_exception", "LD-02")
        self.approved("LD-02", decisions=[
            {"key": "status", "action": "accept", "provenance": _human("2099-05-20")},
            {"key": f"repeals|{NEW_DOC}#d2|{DOC}#", "action": "override",
             "value": {"exceptions": [{"locators": ["d1"], "condition": f"{COND} được áp dụng",
                                       "until": "2100-12-31"}]},
             "provenance": b5.quote(rep_e, NEW, "file_text")}])
        self.assertIn("suspends", {r["type"] for r in self.lines("relations.jsonl")})
        self.assertEqual(self._triple(), plain_2)

    def test_link_recorded_suspends_can_be_dropped_via_review_on_reapprove(self):
        self.item("LD-01", NUM)
        sq = f"Quyết định số {ADMIN} ngưng hiệu lực Nghị định số {NUM} từ ngày 01/06/2099."
        self.approved("LD-01", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-10")}],
                      add_relations=[_susp_link(ADMIN_DOC, DOC, sq, loc="d1")])
        self.item("LD-01", NUM, content=b"reapprove docx", row={"download_status": "da_duyet"})
        self.approved("LD-01", decisions=[
            {"key": "status", "action": "accept", "provenance": _human("2099-05-12")}, {"key": DOC, "action": "accept"},
            {"key": f"suspends|{ADMIN_DOC}#|{DOC}#d1", "action": "drop", "note": "bỏ nhầm"}])
        self.assertEqual(self.lines("relations.jsonl"), [])


class StatusCheckedAtPathsTests(b5.DataCase):
    # Bug: accept status_unconfirmed không có provenance tự điền ngày duyệt vào status_checked_at (FR-034).
    @unittest.expectedFailure
    def test_accept_without_provenance_must_never_fill_approval_date(self):
        self.item()
        self.review(decisions=[{"key": "status", "action": "accept"}])
        try:
            self.approve(today=dt.date(2099, 6, 1))
        except b5.ApproveError:
            return
        self.assertIsNone(self.meta()["status_checked_at"])

    def test_accept_with_provenance_on_status_conflict_records_checked_at(self):
        fut = "Nghị định này có hiệu lực kể từ ngày 01 tháng 5 năm 2100."
        self.item(effect=fut, day="2100-05-01", row={"status": "con_hieu_luc"})
        self.approved(decisions=[{"key": "status", "action": "accept", "note": "đã mở link đối chiếu",
                                  "provenance": _human("2099-05-22")}])
        self.assertEqual(self.meta()["status_checked_at"], "2099-05-22")

    def test_override_snapshots_old_intake_same_day_link_and_affected_null(self):
        fut = "Nghị định này có hiệu lực kể từ ngày 01 tháng 5 năm 2100."
        self.item(effect=fut, day="2100-05-01", row={"status": "con_hieu_luc"})
        self.approved(decisions=[{"key": "status", "action": "accept", "note": "theo văn bản"}])
        self.assertIsNone(self.meta()["status_checked_at"])
        self.setUp()
        html = "<html><body><p>Tình trạng hiệu lực: Còn hiệu lực</p></body></html>"
        self.item(snapshots={PAGE1: html, PAGE2: html}, row={"status": "het_hieu_luc_mot_phan"}, intake={
            "source_snapshot_saved_at": {PAGE1: "2099-05-10T08:00:00+07:00", PAGE2: "2099-05-24T09:00:00+07:00"}})
        self.assertEqual(self.report()["merged_meta"]["status_checked_at"], "2099-05-24")
        self.approved(decisions=[{"key": "status", "action": "override", "value": "het_hieu_luc_mot_phan",
                                  "provenance": _human("2099-05-18")}])
        self.assertEqual(self.meta()["status_checked_at"], "2099-05-24")
        self.setUp()
        self.item()
        self.approved(decisions=[{"key": "status", "action": "override", "value": "con_hieu_luc",
                                  "provenance": _human("2099-06-01")}])
        self.assertEqual(self.meta()["status_checked_at"], "2099-06-01")
        self.setUp()
        self.item(snapshots={PAGE1: html})
        self.assertIsNone(self.report()["merged_meta"]["status_checked_at"])
        self.approved(decisions=[])
        self.assertIsNone(self.meta()["status_checked_at"])
        self.setUp()
        self.item("LD-01", NUM, row={"status": "chua_xac_dinh"})
        self.approved("LD-01", decisions=[])
        self.item("LD-02", NEW, extra=(b5.AMENDS,), effect=b5.LATER, day="2099-05-15",
                  lines=(b5.relation("amends", NEW, b5.AMENDS, NEW, "d1", effective="2099-05-15"),))
        self.approved("LD-02", decisions=[{"key": "status", "action": "accept", "provenance": _human("2099-05-29")}])
        doc_m = self.meta(DOC)
        self.assertEqual((doc_m["status"], doc_m["status_checked_at"]), ("het_hieu_luc_mot_phan", None))


if __name__ == "__main__":
    unittest.main()
