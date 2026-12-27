"""End to end through the command line: B1, B2, B4, review, approve, ingestion v2 (spec 002 T023, User Story 0)."""

import contextlib
import datetime as dt
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ingestion.v2_chunker import main as chunker
from intake.b1_doc import SofficeMissing
from intake.catalog import read_catalog
from intake.schemas import validate
from tests import fixtures_e2e as e
from tests.fixtures_cli import run_cli

TODAY = dt.date(2027, 1, 10)


def no_soffice(source, out_dir):
    raise SofficeMissing


class BatchCase(unittest.TestCase):
    """The inbox after `run --all`; B3 has not run yet."""

    convert = staticmethod(no_soffice)

    def setUp(self):
        for _ in range(2):
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.__dict__.setdefault("folders", []).append(Path(temporary.name))
        self.root, self.out = self.folders
        e.make_inbox(self.root)
        self.inbox = self.files("nhap")
        self.first_run = self.cli("run", "--all")

    # --- helpers
    def cli(self, *argv):
        code, out, err = run_cli(self.root, *argv, today=TODAY, convert=self.convert)
        self.assertNotIn("Traceback", err)
        return code, out, err

    def files(self, folder: str = "") -> dict[str, bytes]:
        base = self.root / folder
        return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}

    def work(self, catalog_id: str, name: str) -> dict:
        return json.loads((self.root / "xu_ly" / catalog_id / name).read_text(encoding="utf-8"))

    def entries(self, catalog_id: str) -> list[tuple[str, str, str]]:
        return [(i["code"], i["severity"], i["key"]) for i in self.work(catalog_id, "report.json")["items"]]

    def store(self, name: str) -> list[dict]:
        text = (self.root / "van_ban" / name).read_text(encoding="utf-8")
        return [json.loads(line) for line in text.split("\n") if line]

    def row(self, catalog_id: str) -> dict:
        return {r["id"]: r for r in read_catalog(self.root / "danh_muc" / "catalog.csv")}[catalog_id]

    def b3(self, *ids: str) -> None:
        for catalog_id in ids or (e.VBHN, e.DECREE, e.PDF):
            e.propose(self.root, catalog_id)

    def decide(self, catalog_id: str):
        """What the reviewer does: `review`, then fill the sample with `accept`."""
        self.cli("review", catalog_id)
        path = self.root / "xu_ly" / catalog_id / "review.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["report_sha256"] = hashlib.sha256((path.parent / "report.json").read_bytes()).hexdigest()
        record["decisions"] = [{"key": d["key"], "action": "accept"} for d in record["decisions"]]
        path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
        return self.cli("approve", catalog_id, "--by", "m2")

    def approve_batch(self) -> None:
        self.b3()
        self.cli("b4", "--all")
        for catalog_id in (e.DECREE, e.PDF):
            code, _, err = self.decide(catalog_id)
            self.assertEqual(code, 0, err)
        self.cli("b4", e.VBHN)  # approving the PDF decree added a relation to the store
        code, _, err = self.decide(e.VBHN)
        self.assertEqual(code, 0, err)

    def chunks(self) -> list[dict]:
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"DATA_ROOT": str(self.root)}), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = chunker(["--out", str(self.out / "chunks.json"), "--as-of", TODAY.isoformat()])
        self.assertEqual(code, 0, err.getvalue())
        return json.loads((self.out / "chunks.json").read_text(encoding="utf-8"))


class ReceiveAndExtractTests(BatchCase):
    def test_duplicate_is_left_out_and_doc_without_soffice_is_skipped(self):
        code, out, _ = self.first_run
        self.assertEqual(code, 1)
        self.assertIn(f"{e.DOC}: B1 DỪNG soffice_missing", out)
        self.assertIn(f"{e.COPY}: B1 DỪNG duplicate_file", out)
        self.assertEqual(self.work(e.COPY, "intake.json")["received"][0]["duplicate_of"], f"LD/{e.DECREE}.docx")
        for catalog_id in (e.DOC, e.COPY):
            self.assertFalse((self.root / "xu_ly" / catalog_id / "structure.json").exists())

    def test_copy_is_renamed_and_the_inbox_is_not_touched(self):  # scenario 1
        intake = self.work(e.DECREE, "intake.json")
        self.assertEqual(intake["doc_id"], "901_2020_ND-CP")
        self.assertRegex(intake["file_name"], r"^901_2020_ND-CP__.+\.docx$")
        self.assertTrue((self.root / "xu_ly" / e.DECREE / intake["file_name"]).is_file())
        self.assertEqual(self.files("nhap"), self.inbox)

    def test_pdf_with_text_layer_is_read_without_ocr(self):
        self.assertEqual(self.work(e.PDF, "intake.json")["text_source"], "pdf_text")
        self.assertIn(e.REPEAL, (self.root / "xu_ly" / e.PDF / "text.md").read_text(encoding="utf-8"))

    def test_footnote_is_apart_from_the_text(self):
        text = (self.root / "xu_ly" / e.VBHN / "text.md").read_text(encoding="utf-8")
        self.assertNotIn("Khoản này được sửa đổi", text)
        [note] = self.work(e.VBHN, "structure.json")["footnotes"]
        self.assertEqual((note["anchor"], note["text"]), ("d1k2", e.NOTE))

    def test_appendix_in_the_same_file_is_a_node(self):
        self.assertIn("pl01", [n["locator"] for n in self.work(e.DECREE, "structure.json")["nodes"]])

    def test_bo_qua_row_never_runs(self):  # scenario 8
        self.assertIn(f"File thừa của dòng bo_qua: LD/{e.SKIPPED}.docx", self.first_run[1])
        code, out, err = self.cli("approve", e.SKIPPED, "--by", "m2")
        self.assertEqual(code, 1, out + err)
        self.assertFalse((self.root / "xu_ly" / e.SKIPPED).exists())


class DocConversionTests(BatchCase):
    @staticmethod
    def convert(source, out_dir):
        """Stands in for soffice, which the test machine need not have."""
        target = out_dir / "van_ban.docx"
        target.write_bytes(e.converted_docx())
        return target

    def test_doc_is_converted_and_read(self):
        intake = self.work(e.DOC, "intake.json")
        self.assertIsNone(intake["stopped"])
        self.assertEqual(intake["file_format"], "docx")
        self.assertEqual([r["role"] for r in intake["received"]], ["original_doc"])
        self.assertIn("Nội dung từ file doc.", (self.root / "xu_ly" / e.DOC / "text.md").read_text(encoding="utf-8"))
        self.assertEqual(self.files("nhap"), self.inbox)


class CheckTests(BatchCase):
    def test_no_saved_page_does_not_stop_and_asks_to_open_the_link(self):  # scenario 2
        self.b3()
        self.cli("b4", "--all")
        [entry] = [i for i in self.work(e.PDF, "report.json")["items"] if i["code"] == "status_unconfirmed"]
        self.assertEqual(entry["source_url"], self.row(e.PDF)["source_url"])

    def test_agent_quotes_are_checked_and_listed(self):
        self.b3()
        self.cli("b4", "--all")
        agent = {key for code, _, key in self.entries(e.VBHN) if code == "agent_value"}
        self.assertLessEqual({"valid_from", "consolidates", "consolidated_through", "official_title"}, agent)
        self.assertIn("amends|902_2021_ND-CP#d1|900_2019_ND-CP#d1k2", agent)

    def test_wrong_quote_rejects_the_value(self):  # scenario 3
        self.b3()
        e.propose(self.root, e.DECREE, valid_from={"value": "2020-03-01", "provenance": {
            "method": "agent", "agent": "sonnet", "evidence": e.DECREE_EFFECT.replace("hiệu lực", "hiệu lực cả"),
            "evidence_file": self.work(e.DECREE, "intake.json")["file_name"]}})
        self.assertEqual(self.cli("b4", e.DECREE)[0], 1)
        report = self.work(e.DECREE, "report.json")
        self.assertIn(("evidence_not_found", "block", "valid_from"), self.entries(e.DECREE))
        self.assertNotIn("valid_from", report["merged_meta"])
        self.assertIn(f"{e.DECREE} | needs_review", self.cli("status")[1])
        code, _, err = self.decide(e.DECREE)  # `accept` cannot bring the value back
        self.assertEqual(code, 1)
        self.assertIn("không duyệt", err)
        self.assertFalse((self.root / "van_ban" / "manifest.jsonl").exists())

    def test_number_that_differs_from_the_catalog_is_flagged(self):  # scenario 4
        self.b3()
        path = self.root / "danh_muc" / "catalog.csv"
        path.write_bytes(path.read_bytes().replace("901/2020/NĐ-CP".encode(), "999/2020/NĐ-CP".encode()))
        self.cli("b4", e.DECREE)
        self.assertIn(("catalog_mismatch", "block", "official_number"), self.entries(e.DECREE))

    def test_unknown_status_stays_and_does_not_block(self):  # scenario 7
        self.b3()
        self.cli("b4", e.DECREE)
        report = self.work(e.DECREE, "report.json")
        self.assertEqual(report["merged_meta"]["status"], "chua_xac_dinh")
        self.assertTrue(report["passed"])
        self.assertFalse([i for i in report["items"] if i["key"] == "status"])


class ApproveTests(BatchCase):
    def test_report_goes_stale_when_another_approval_adds_relations(self):
        self.b3()
        self.cli("b4", "--all")
        self.assertEqual(self.decide(e.PDF)[0], 0)
        row = [line for line in self.cli("status")[1].splitlines() if line.startswith(e.VBHN)]
        self.assertTrue(row[0].endswith("| b4"), row)
        code, _, err = self.decide(e.VBHN)
        self.assertEqual(code, 1)
        self.assertIn("đã cũ", err)
        self.cli("b4", e.VBHN)
        self.assertEqual(self.decide(e.VBHN)[0], 0)

    def test_approved_batch_is_stored_with_checked_proof(self):
        self.approve_batch()
        manifest = {m["doc_id"]: m for m in self.store("manifest.jsonl")}
        self.assertEqual(sorted(manifest), ["10_2022_VBHN-BXX", "901_2020_ND-CP", "903_2021_ND-CP"])
        for meta in manifest.values():
            self.assertEqual(validate("document-meta.schema.json", meta), [])
            self.assertEqual(meta["verified_by"], "m2")
        decree = manifest["901_2020_ND-CP"]
        self.assertTrue((self.root / "van_ban" / "lao_dong" / "nghi_dinh" / decree["file_name"]).is_file())
        self.assertEqual({r["type"] for r in self.store("relations.jsonl")}, {"amends", "repeals"})
        for catalog_id in (e.VBHN, e.DECREE, e.PDF):
            self.assertEqual(self.row(catalog_id)["download_status"], "da_duyet")

    def test_repeal_changes_the_catalog_status_of_the_other_document(self):  # scenario 6, the writes
        self.approve_batch()
        self.assertEqual(self.row(e.A)["status"], "het_hieu_luc_toan_bo")
        report = (self.root / "xu_ly" / "bao_cao_hieu_luc.csv").read_text(encoding="utf-8-sig")
        [line] = [line for line in report.splitlines() if line.startswith(e.A)]
        for wanted in ("con_hieu_luc", "het_hieu_luc_toan_bo", e.REPEAL):
            self.assertIn(wanted, line)

    # FR-026, FR-027, scenario 6: B4 of the repealing text must re-conclude the repealed one and flag
    # `status_conflict` with the old value, the new one and the quote. B4 only concludes its own document, and
    # B5 changes the catalog without any `report.json` carrying the flag.
    @unittest.expectedFailure
    def test_repeal_is_flagged_in_a_b4_report(self):
        self.b3()
        self.cli("b4", "--all")
        flags = [i for i in self.work(e.PDF, "report.json")["items"]
                 if i["code"] == "status_conflict" and i.get("catalog_value") == "con_hieu_luc"]
        self.assertTrue(flags)

    def test_chunks_carry_the_dates_of_the_approved_relations(self):
        self.approve_batch()
        chunks = self.chunks()
        by_doc: dict[str, list[dict]] = {}
        for chunk in chunks:
            by_doc.setdefault(chunk["doc_id"], []).append(chunk)
        self.assertEqual(sorted(by_doc), ["10_2022_VBHN-BXX", "901_2020_ND-CP", "903_2021_ND-CP"])
        vbhn = by_doc["10_2022_VBHN-BXX"]
        amended = [c for c in vbhn if "Khoản hai" in c["content"]]
        others = [c for c in vbhn if "Khoản hai" not in c["content"]]
        self.assertTrue(amended and others)
        self.assertEqual({c["valid_from"] for c in amended}, {"2021-03-01"})
        self.assertEqual({c["valid_from"] for c in others}, {"2019-05-01"})
        self.assertEqual({c["valid_from"] for c in by_doc["901_2020_ND-CP"]}, {"2020-03-01"})
        self.assertEqual({c["valid_from"] for c in by_doc["903_2021_ND-CP"]}, {"2021-06-01"})
        self.assertTrue(any("Mẫu số một" in c["content"] for c in by_doc["901_2020_ND-CP"]))
        self.assertFalse(any("TM. CHÍNH PHỦ" in c["content"] for c in chunks))


class RerunTests(BatchCase):  # scenario 5, FR-018
    def test_b1_to_b4_again_gives_the_same_bytes(self):
        self.b3()
        self.cli("b4", "--all")
        before = self.files()
        for argv in (("run", "--all"), ("b1", "--all"), ("b2", "--all"), ("b4", "--all"), ("status", "--all"),
                     ("coverage",)):
            self.cli(*argv)
        self.assertEqual(self.files(), before)

    def test_the_whole_run_again_adds_nothing(self):
        self.approve_batch()
        self.chunks()
        before = self.files()
        outputs = {p.name: p.read_bytes() for p in self.out.iterdir()}
        for argv in (("run", "--all"), ("b1", "--all"), ("b2", "--all"), ("b4", "--all")):
            self.cli(*argv)
        for catalog_id in (e.VBHN, e.DECREE, e.PDF):
            code, out, err = self.cli("approve", catalog_id, "--by", "m2")
            self.assertEqual(code, 0, err)
            self.assertIn("không ghi gì", out)
        self.chunks()
        self.assertEqual(self.files(), before)
        self.assertEqual({p.name: p.read_bytes() for p in self.out.iterdir()}, outputs)


if __name__ == "__main__":
    unittest.main()
