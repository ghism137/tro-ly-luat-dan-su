"""What an approval has settled stays settled (spec 002 T068, data-model §12): the chosen files are the stored ones
and only `approval.json` tells whether the rest of `nhap/` was looked at."""

import unittest
from unittest import mock

from intake import b2_appendix
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import PL, appendix_docx
from tests.test_intake_replace import ReplaceCase


class SettledTests(ReplaceCase):
    """The stored files are the chosen ones; what else was in `nhap/` was settled by an approval, or not yet."""

    def settled(self, catalog_id: str) -> None:
        self.assertNotIn(f"{catalog_id} |", self.cli("status")[1])
        before = self.stamps()
        self.assertIn("không có file mới", self.cli("b1", catalog_id)[1])
        self.assertEqual(self.stamps(), before)

    def test_a_tie_is_new_until_it_is_accepted(self):
        self.approve(e.DECREE)
        self.put(f"{e.DECREE}_2.docx", fx.make_docx("".join(fx.paragraph(x) for x in (
            *e.head(e.NUMBERS[e.DECREE], "10 tháng 01 năm 2020"), "Điều 1. Phạm vi", "Bản thứ hai mới thêm.",
            "Điều 2. Hiệu lực", e.DECREE_EFFECT, *e.SIGNATURE))))
        self.cli("run", e.DECREE)
        self.assertIn(f"{e.DECREE} |", self.cli("status")[1])
        code, _, err = self.decide(e.DECREE)
        self.assertEqual(code, 0, err)
        self.settled(e.DECREE)

    def test_an_unusable_appendix_is_new_until_it_is_accepted(self):
        self.approve()
        scan = b"%PDF-1.4 phu luc quet thu"
        self.put(f"{e.PDF}_pl01.pdf", scan)
        self.check(scan, "scan")
        self.cli("run", e.PDF)
        code, _, err = self.decide(e.PDF, note="bỏ phụ lục quét")
        self.assertEqual(code, 0, err)
        self.assertNotIn(PL, self.manifest())
        self.settled(e.PDF)
        self.put(f"{e.PDF}_pl01.pdf", scan + b" khac")
        self.check(scan + b" khac", "scan")
        self.assertIn("B1 đã nhận", self.cli("b1", e.PDF)[1])

    def test_an_appendix_b2_could_not_read_stays_settled(self):
        self.put(f"{e.PDF}_pl01.docx", appendix_docx())
        with mock.patch.object(b2_appendix, "read_docx", side_effect=ValueError("hỏng")):
            self.prepare(e.PDF)
            code, _, err = self.decide(e.PDF, note="bỏ phụ lục hỏng")
        self.assertEqual(code, 0, err)
        self.assertNotIn(PL, self.manifest())
        self.settled(e.PDF)
        self.cli("b4", e.PDF)
        self.assertNotIn("duplicate_document", [i["code"] for i in self.work(e.PDF, "report.json")["items"]])


if __name__ == "__main__":
    unittest.main()
