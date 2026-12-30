"""B5: what an approval writes to `van_ban/` and the catalog (spec 002 T021, data-model §5, §12)."""

import csv
import datetime as dt
import unittest
from unittest import mock

from ingestion.v2_manifest import load_manifest
from intake import b5_approve
from intake.schemas import validate
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW_DOC, NUM, quote

FOLDER = "van_ban/lao_dong/nghi_dinh"


class WriteTests(b5.DataCase):
    def assert_loads(self):
        store = load_manifest(self.root / "van_ban")
        self.assertEqual(store.blocked, [])
        return store

    def report_rows(self) -> list[dict]:
        path = self.root / "xu_ly" / "bao_cao_hieu_luc.csv"
        if not path.exists():
            return []
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))

    def test_files_meta_and_catalog(self):
        page = "<html><body>trang thử</body></html>"
        name = b5.file_name(NUM).removesuffix(".docx") + "__nguon.html"
        self.item(snapshots={name: page})
        before = (self.root / "danh_muc" / "catalog.csv").read_bytes()
        result = self.approved()
        self.assertTrue(result.changed)
        document = f"{FOLDER}/{b5.file_name(NUM)}"
        for path in (document, f"{document}.meta.json", f"{FOLDER}/{name}", "van_ban/manifest.jsonl",
                     "van_ban/relations.jsonl", "danh_muc/catalog.csv"):
            self.assertIn(path, result.written)
        meta = self.meta()
        self.assertEqual(validate("document-meta.schema.json", meta), [])
        self.assertEqual((meta["verified_by"], meta["status"], meta["status_checked_at"]),
                         ("m2", "con_hieu_luc", "2099-06-01"))
        self.assertEqual(meta["provenance"]["status"],
                         {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-06-01"})
        self.assertNotIn("accepted_issues", meta)
        after = (self.root / "danh_muc" / "catalog.csv").read_bytes()
        self.assertEqual(after, before.replace(b",da_tai,", b",da_duyet,"))
        self.assertEqual(self.report_rows(), [])
        self.assert_loads()

    def test_accepted_structure_error(self):
        self.item(structure={"errors": [{"code": "article_gap", "detail": "d1, d3"}]})
        note = "  Văn bản gốc đánh số như vậy.  "
        self.approved(decisions=[ACCEPT_STATUS, {"key": "article_gap|d1, d3", "action": "accept", "note": note}])
        self.assertEqual(self.meta()["accepted_issues"],
                         [{"code": "article_gap", "detail": "d1, d3", "reason": note}])

    def test_override_of_status_reaches_meta_catalog_and_report(self):
        self.item()
        proof = b5.human()
        self.approved(decisions=[{"key": "status", "action": "override", "value": "het_hieu_luc_mot_phan",
                                  "provenance": proof}])
        self.assertEqual((self.meta()["status"], self.meta()["provenance"]["status"]),
                         ("het_hieu_luc_mot_phan", proof))
        self.assertEqual(self.catalog()["status"], "het_hieu_luc_mot_phan")
        [row] = self.report_rows()
        self.assertEqual((row["id"], row["old_status"], row["new_status"], row["date"]),
                         ("LD-01", "con_hieu_luc", "het_hieu_luc_mot_phan", "2099-06-01"))

    def test_override_of_a_date_concludes_the_status_again(self):
        later = "Nghị định này có hiệu lực kể từ ngày 01 tháng 9 năm 2099."
        self.item(extra=(later,), row={"status": "chua_xac_dinh"})
        self.approved(decisions=[{"key": "valid_from", "action": "override", "value": "2099-09-01",
                                  "provenance": quote(later, NUM, "file_text")}])
        self.assertEqual((self.meta()["valid_from"], self.meta()["status"]), ("2099-09-01", "chua_co_hieu_luc"))

    def test_running_again_changes_nothing(self):
        self.item()
        self.newer()
        self.approved()
        self.b4("LD-02")
        self.approved("LD-02")
        before = self.files()
        for catalog_id in ("LD-01", "LD-02"):
            result = self.approve(catalog_id, today=dt.date(2099, 8, 1))
            self.assertEqual((result.changed, result.written), (False, []))
        self.assertEqual(self.files(), before)

    def test_repealed_document_in_the_store(self):
        self.item()
        self.newer()
        self.approved()
        self.b4("LD-02")
        first = self.files()[f"{FOLDER}/{b5.file_name(NUM)}.meta.json"]
        self.review("LD-02")
        result = self.approve("LD-02")
        old, new = self.meta(), self.meta(NEW_DOC)
        self.assertEqual((old["status"], old["valid_to"], old["replaced_by"]),
                         ("het_hieu_luc_toan_bo", "2099-05-14", [NEW_DOC]))
        self.assertEqual(old["provenance"]["status"]["evidence"], b5.REPLACES)
        self.assertEqual(new["replaces"], [DOC])
        self.assertNotEqual(self.files()[f"{FOLDER}/{b5.file_name(NUM)}.meta.json"], first)
        self.assertEqual((self.catalog()["status"], self.catalog()["download_status"]),
                         ("het_hieu_luc_toan_bo", "da_duyet"))
        self.assertEqual(result.status_changed, ["LD-01"])
        self.assertEqual([r["id"] for r in self.report_rows()], ["LD-01"])
        self.assert_loads()

    def test_repealed_document_not_in_the_store(self):
        self.row("LD-01", NUM)
        self.newer()
        self.approved("LD-02")
        self.assertEqual((self.catalog()["status"], self.catalog()["download_status"]),
                         ("het_hieu_luc_toan_bo", "da_tai"))
        self.assertEqual([r["doc_id"] for r in self.lines("manifest.jsonl")], [NEW_DOC])
        self.assertEqual(len(self.report_rows()), 1)

    def test_dropped_relation_takes_the_generated_fields_with_it(self):
        self.item()
        self.newer()
        self.approved()
        self.b4("LD-02")
        self.approved("LD-02")
        self.b4("LD-02")
        [entry] = [i for i in self.report("LD-02")["items"] if i["code"] == "agent_value" and i["kind"] == "relation"]
        # The sentence stays in the text, so dropping the line alone is refused (FR-016 item 7): the line leaves
        # B3's file, B4 lists the sentence and the reviewer says why it needs no relation.
        self.review("LD-02", [ACCEPT_STATUS, {"key": entry["key"], "action": "drop"}])
        self.refused("repeal_without_relation", catalog_id="LD-02")
        (self.folder("LD-02") / "proposed.relations.jsonl").write_bytes(b"")
        self.b4("LD-02")
        result = self.approved("LD-02", [ACCEPT_STATUS, {"key": f"d2|{DOC}", "action": "drop", "note": "Câu thử."}])
        # Nothing concludes the old status again, so it stays and the person is told to look.
        self.assertEqual(self.meta()["status"], "het_hieu_luc_toan_bo")
        self.assertEqual([x.split(":")[0] for x in result.unconcluded], [DOC])
        self.assertEqual(self.lines("relations.jsonl"), [])
        self.assertNotIn("replaced_by", self.meta())
        self.assertNotIn("replaces", self.meta(NEW_DOC))

    def test_replacing_an_approved_file(self):
        self.item()
        self.approved()
        self.item(content=b"a newer scan", row={"download_status": "da_duyet"})
        self.review()
        self.refused("duplicate_document")
        self.review(decisions=[ACCEPT_STATUS, {"key": DOC, "action": "drop"}])
        self.refused("duplicate_document")
        self.approved(decisions=[ACCEPT_STATUS, {"key": DOC, "action": "accept"}])
        self.assertEqual(self.files()[f"{FOLDER}/{b5.file_name(NUM)}"], b"a newer scan")
        self.assertEqual(len(self.lines("manifest.jsonl")), 1)

    def test_bad_report_file_is_found_before_writing(self):
        self.item()
        (self.root / "xu_ly" / "bao_cao_hieu_luc.csv").write_text("a,b\n", encoding="utf-8")
        self.review()
        self.refused("tiêu đề cột")


class OwnershipTests(b5.DataCase):
    """A change stated in a footnote of a consolidated text belongs to that file, with the amending law as source."""

    def setUp(self):
        super().setUp()
        self.row("LD-02", b5.NEW)

    def amending(self, **changes):
        line = b5.relation("amends", b5.NEW, b5.AMENDS, b5.NEW, "d1k1", **changes)
        self.item("LD-02", b5.NEW, extra=(b5.AMENDS,), lines=(line,))

    def evidence(self) -> list[tuple]:
        return [(r["source_doc_id"], r["provenance"]["evidence"]) for r in self.lines("relations.jsonl")]

    def test_consolidated_text_first(self):
        self.consolidated()
        self.assertEqual(self.approved("LD-03").unconcluded, [])  # its reviewer has just confirmed the status
        self.item("LD-02", b5.NEW)
        result = self.approved("LD-02")
        self.assertEqual(self.evidence(), [(NEW_DOC, b5.NOTE)])
        self.assertEqual(result.kept_foreign, [self.lines("relations.jsonl")[0]["relation_id"]])
        self.amending()
        self.b4("LD-02")
        self.approved("LD-02")
        self.assertEqual(self.evidence(), [(NEW_DOC, b5.NOTE)])  # the same relation: the stored row stays

    def test_amending_law_first(self):
        self.amending()
        self.approved("LD-02")
        self.consolidated()
        self.approved("LD-03")
        self.assertEqual(self.evidence(), [(NEW_DOC, b5.AMENDS)])

    def test_disagreeing_relations_refuse(self):
        self.consolidated()
        self.approved("LD-03")
        self.amending(partial=True)
        self.review("LD-02")
        message = self.refused("partial khác", catalog_id="LD-02")
        self.assertIn(b5.NOTE, message)
        self.assertIn(b5.AMENDS, message)

    def test_original_and_its_consolidated_texts_are_affected(self):
        self.consolidated(lines=())
        self.item()
        self.approved()
        [entry] = [i for i in self.report("LD-03")["items"] if i["code"] == "amendment_without_relation"]
        self.consolidated()
        self.approved("LD-03")
        self.assertEqual((self.meta()["status"], self.meta()["amended_by"]), ("het_hieu_luc_mot_phan", [NEW_DOC]))
        self.assertEqual(self.catalog()["status"], "het_hieu_luc_mot_phan")
        self.assertIn("vbhn", [r["doc_type"] for r in self.lines("manifest.jsonl")])
        self.assertIn(NEW_DOC, entry["key"])


class StoppedRunTests(b5.DataCase):
    """A write that fails at any step, then the same call again, ends like a run that never failed."""

    STEPS = ("write_json", "write_bytes_atomic", "record_status", "update_row")

    def build(self) -> b5.DataCase:
        case = b5.DataCase()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.item(row={"status": "chua_co_hieu_luc"})
        case.newer()
        case.approved()
        case.b4("LD-02")
        case.review("LD-02")
        return case

    def test_every_step(self):
        clean = self.build()
        clean.approve("LD-02")
        expected = clean.files()
        real = {name: getattr(b5_approve, name) for name in self.STEPS}
        for stop_at in range(1, 50):
            case, calls = self.build(), []

            def failing(name):
                def call(*args, **kwargs):
                    calls.append(name)
                    if len(calls) == stop_at:
                        raise OSError("disk full")
                    return real[name](*args, **kwargs)
                return call

            with mock.patch.multiple(b5_approve, **{name: failing(name) for name in self.STEPS}):
                try:
                    case.approve("LD-02")
                except OSError:
                    pass
                else:
                    break
            with self.subTest(stop_at=stop_at, step=calls[-1]):
                # Once the journal stands, a later day changes nothing: it holds the day of the approval.
                started = (case.folder("LD-02") / "approval.json").exists()
                case.approve("LD-02", today=dt.date(2099, 7, 1) if started else b5.TODAY)
                self.assertEqual(case.files(), expected)
        self.assertGreater(stop_at, 8)

    def test_another_approval_waits_for_the_stopped_one(self):
        case = self.build()
        with mock.patch.object(b5_approve, "update_row", side_effect=OSError("x")), self.assertRaises(OSError):
            case.approve("LD-02")
        case.refused("đang ghi dở", catalog_id="LD-01")


if __name__ == "__main__":
    unittest.main()
