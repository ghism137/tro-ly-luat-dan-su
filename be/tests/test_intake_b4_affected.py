"""B4 flags the other documents whose `status` approving would change (spec 002 FR-026, FR-027, scenario 6)."""

import json
import unittest

from intake.report_md import render_report
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW_DOC, NUM

KEY = f"status|{DOC}"


class AffectedCase(b5.DataCase):
    def flags(self, catalog_id: str = "LD-02") -> list[dict]:
        return [i for i in self.report(catalog_id)["items"] if i["key"].startswith("status|")]

    def stored_first(self, **changes) -> None:
        """LD-01 approved and in the store, then the decree that replaces it goes through B4."""
        self.item(**changes)
        self.approved()
        self.newer()


class FlagTests(AffectedCase):
    def test_repealed_document_in_the_store(self):
        self.stored_first()
        [flag] = self.flags()
        self.assertEqual((flag["key"], flag["code"], flag["severity"], flag["kind"]),
                         (KEY, "status_conflict", "warn", "document"))
        self.assertEqual((flag["value"], flag["catalog_value"], flag["evidence"], flag["evidence_file"]),
                         ("het_hieu_luc_toan_bo", "con_hieu_luc", b5.REPLACES, b5.file_name(b5.NEW)))
        for wanted in (NUM, "LD-01", "con_hieu_luc → het_hieu_luc_toan_bo", "valid_to = 2099-05-14"):
            self.assertIn(wanted, flag["detail"])
        self.assertEqual(flag["source_url"], "https://vbpl.vn/x")
        self.assertTrue(self.report("LD-02")["passed"] is False)  # its own status, not this flag

    def test_only_in_the_catalog_and_nowhere(self):
        self.row("LD-01", NUM)
        self.newer()
        self.assertEqual([f["value"] for f in self.flags()], ["het_hieu_luc_toan_bo"])
        (self.root / "danh_muc" / "catalog.csv").unlink()
        self.rows = []
        self.newer()
        self.assertEqual(self.flags(), [])

    def test_already_right_and_skipped_rows_are_not_flagged(self):
        for changes in ({"status": "het_hieu_luc_toan_bo"}, {"download_status": "bo_qua"}):
            self.row("LD-01", NUM, **changes)
            self.newer()
            self.assertEqual(self.flags(), [], changes)

    def test_partial_change_and_the_consolidated_text(self):
        self.consolidated(lines=())
        line = b5.relation("amends", b5.NEW, b5.AMENDS, b5.NEW, "d1k1")
        self.item()
        self.approved()
        self.b4("LD-03")
        self.approved("LD-03", [ACCEPT_STATUS, {"key": f"amends|{NEW_DOC}#|{DOC}#d1k1", "action": "accept"}],
                      add_relations=[b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1")])
        self.item("LD-02", b5.NEW, extra=(b5.AMENDS,), lines=(line,))
        self.assertEqual(self.flags(), [])  # both are already `het_hieu_luc_mot_phan`
        self.row("LD-01", NUM, status="con_hieu_luc", download_status="da_duyet")
        self.b4("LD-02")
        [flag] = self.flags()
        self.assertEqual((flag["key"], flag["value"]), (KEY, "het_hieu_luc_mot_phan"))

    def test_consolidated_text_of_the_repealed_one(self):
        self.consolidated(lines=())
        self.item()
        self.approved()
        line = b5.relation("amends", b5.NEW, b5.NOTE, b5.VBHN, "d1k1")
        self.b4("LD-03")
        self.approved("LD-03", [ACCEPT_STATUS, {"key": f"amends|{NEW_DOC}#|{DOC}#d1k1", "action": "accept"}],
                      add_relations=[line])
        self.newer()
        self.assertEqual({f["key"].split("|")[1]: f["value"] for f in self.flags()},
                         dict.fromkeys((DOC, "10_2099_VBHN-BXX"), "het_hieu_luc_toan_bo"))

    def test_blocked_relation_is_not_flagged(self):
        self.item()
        self.newer(lines=(b5.relation("replaces", b5.NEW, "Câu không có trong file.", b5.NEW),))
        self.assertEqual(self.flags(), [])

    def test_disagreeing_evidence_keeps_the_status(self):
        page = b5.file_name(NUM).removesuffix(".docx") + "__nguon.html"
        self.item(snapshots={page: "<html><body><p>Tình trạng hiệu lực: Còn hiệu lực</p></body></html>"})
        self.approved(decisions=[])
        self.newer()
        [flag] = self.flags()
        self.assertEqual((flag["severity"], flag["catalog_value"]), ("warn", "con_hieu_luc"))
        self.assertNotIn("value", flag)
        self.assertIn("giữ nguyên, cần người xem", flag["detail"])
        result = self.approved("LD-02")
        self.assertEqual(self.meta()["status"], "con_hieu_luc")
        self.assertEqual([x.split(":")[0] for x in result.unconcluded], [DOC])

    def test_same_bytes_twice_and_shown_first(self):
        self.stored_first()
        first = (self.folder("LD-02") / "report.json").read_bytes()
        self.b4("LD-02")
        self.assertEqual((self.folder("LD-02") / "report.json").read_bytes(), first)
        text = render_report(self.report("LD-02"))
        self.assertIn("1 văn bản khác bị đổi trạng thái", text.split("\n")[0])
        section = text.index("## Văn bản khác bị đổi trạng thái")
        self.assertLess(section, text.index("## Mục chặn"))
        self.assertEqual(text.count(f"`{KEY}`"), 1)


class ApprovalTests(AffectedCase):
    def test_what_is_written_is_what_was_flagged(self):
        self.stored_first()
        [flag] = self.flags()
        result = self.approved("LD-02")
        self.assertEqual((self.meta()["status"], self.catalog()["status"]), (flag["value"],) * 2)
        self.assertEqual(result.status_changed, ["LD-01"])

    def test_the_other_document_changed_after_b4(self):
        self.stored_first()
        self.review("LD-02")
        for status in ("chua_xac_dinh", "het_hieu_luc_toan_bo", "het_hieu_luc_mot_phan"):
            self.row("LD-01", NUM, status=status, download_status="da_duyet")
            self.refused("chạy lại B4", catalog_id="LD-02")
        self.b4("LD-02")
        self.assertTrue(self.approved("LD-02").changed)

    def test_flag_removed_from_the_report_by_hand(self):
        self.stored_first()
        report = self.report("LD-02")
        report["items"] = [i for i in report["items"] if not i["key"].startswith("status|")]
        (self.folder("LD-02") / "report.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        self.review("LD-02")
        self.refused("chạy lại B4", catalog_id="LD-02")

    def test_reviewer_cannot_override_or_drop_it(self):
        self.stored_first()
        for extra in ({"action": "drop"}, {"action": "override", "value": "con_hieu_luc", "provenance": b5.human()}):
            self.review("LD-02", [ACCEPT_STATUS, {"key": KEY, **extra}])
            self.refused("status của văn bản khác", catalog_id="LD-02")
        self.assertTrue(self.approved("LD-02", [ACCEPT_STATUS, {"key": KEY, "action": "accept"}]).changed)


if __name__ == "__main__":
    unittest.main()
