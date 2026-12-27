"""B5: status conflicts, court documents, copies and a damaged store (spec 002 T021)."""

import json
import unittest
from pathlib import Path

from intake.b5_approve import ApproveError
from intake.b5_store import catalog_name, folder_of
from tests import fixtures_b5 as b5
from tests.fixtures_b5 import ACCEPT_STATUS, NUM, human

FOLDER = "van_ban/lao_dong/nghi_dinh"
PAGE = b5.file_name(NUM).removesuffix(".docx") + "__nguon.html"


class ConflictTests(b5.DataCase):
    def setUp(self):
        super().setUp()
        # A saved page that says the text expired while its own date lies ahead.
        later = "Nghị định này có hiệu lực kể từ ngày 01 tháng 9 năm 2099."
        self.item(effect=later, day="2099-09-01",
                  snapshots={PAGE: "<html><body><p>Tình trạng hiệu lực: Còn hiệu lực</p></body></html>"})
        [self.entry] = [i for i in self.report()["items"] if i["code"] == "status_conflict"]

    def test_block_conflict_needs_a_note_or_an_override(self):
        self.assertEqual(self.entry["severity"], "block")
        self.review()
        self.assertIn("status_conflict", self.refused("còn mục block"))
        note = {**ACCEPT_STATUS, "note": "đã mở trang"}
        result = self.approved(decisions=[note])
        self.assertEqual(self.meta()["provenance"]["status"]["method"], "human")
        self.assertIn(f"{FOLDER}/{PAGE}", result.written)

    def test_override(self):
        self.approved(decisions=[{"key": "status", "action": "override", "value": "chua_co_hieu_luc",
                                  "provenance": human()}])
        self.assertEqual((self.meta()["status"], self.catalog()["status"]), ("chua_co_hieu_luc",) * 2)


class CopyTests(b5.DataCase):
    def test_original_pdf_is_copied_and_old_files_are_listed(self):
        self.item()
        self.approved()
        pdf = b5.file_name(NUM).removesuffix(".docx") + ".pdf"
        (self.folder("LD-01") / pdf).write_bytes(b"%PDF made up")
        renamed = b5.file_name(NUM).replace("__thu", "__moi")
        (self.folder("LD-01") / renamed).write_bytes(b"made-up docx")
        for name in ("intake.json", "structure.json", "proposed.meta.json"):
            path = self.folder("LD-01") / name
            text = path.read_text(encoding="utf-8").replace(b5.file_name(NUM), renamed)
            if name == "intake.json":
                text = json.dumps(json.loads(text) | {"original_pdf": pdf}, ensure_ascii=False)
            path.write_text(text, encoding="utf-8")
        self.b4()
        result = self.approved()
        self.assertEqual(self.files()[f"{FOLDER}/{pdf}"], b"%PDF made up")
        old = f"{FOLDER}/{b5.file_name(NUM)}"
        self.assertEqual(result.leftover, [old, f"{old}.meta.json"])
        self.assertIn(old, self.files())

    def test_damaged_store_is_refused(self):
        self.item()
        self.review()
        for text in ("{x\n", '{"a": 1}\n', '{"doc_id": "1_A"}\n{"doc_id": "1_A"}\n'):
            (self.root / "van_ban" / "manifest.jsonl").write_text(text, encoding="utf-8")
            with self.assertRaises(ApproveError):
                self.approve()
            self.assertFalse((self.folder("LD-01") / "approval.json").exists())


class PlaceTests(unittest.TestCase):
    def test_court_documents_are_not_split_by_domain(self):
        root = Path(".").resolve()
        for doc_type, parts in (("an_le", ("an_le",)), ("ban_an", ("ban_an",)), ("giai_dap", ("giai_dap",)),
                                ("luat", ("dat_dai", "luat"))):
            row = {"doc_type": doc_type, "domain": "dat_dai"}
            self.assertEqual(folder_of(root, row), root.joinpath("van_ban", *parts))
        with self.assertRaises(ApproveError):
            folder_of(root, {"doc_type": "luat", "domain": "../.."})

    def test_catalog_by_id_prefix(self):
        self.assertEqual([catalog_name(i) for i in ("LD-01", "AL-04-2016", "GD-196-2023", "BA-HN3-01")],
                         ["catalog.csv", "an_le.csv", "giai_dap.csv", "ban_an.csv"])


if __name__ == "__main__":
    unittest.main()
