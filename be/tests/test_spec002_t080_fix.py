"""T080 after reading the code: whose effect "kể từ ngày ký" is, and which body sentences amend another text."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.b4_body_amend import said_by_body
from intake.evidence import from_signing_date

NUM = "05/2099/NĐ-CP"
SIGNED = "Nghị định này có hiệu lực kể từ ngày ký."


class SubjectTests(unittest.TestCase):
    def test_only_the_whole_text_takes_the_day_of_signing(self):
        for quote, expected in (
                (SIGNED, True), (f"2. {SIGNED}", True), (f"Điều 9. Hiệu lực thi hành {SIGNED}", True),
                ("Nghị định này có hiệu lực kể từ ngày ký và thay thế Nghị định số 08/2097/NĐ-CP.", True),
                ("Nghị định này có hiệu lực kể từ ngày ký đến hết ngày 31/12/2099.", True),
                ("Khoản 2 Điều 5 của Nghị định này có hiệu lực kể từ ngày ký.", False),
                ("Quy định tại Điều 5 Nghị định này có hiệu lực kể từ ngày ký.", False),
                ("Hợp đồng theo mẫu của Nghị định này có hiệu lực kể từ ngày ký.", False),
                ("Mẫu ban hành kèm theo Nghị định này có hiệu lực kể từ ngày ký.", False),
                ("Nghị định này có hiệu lực kể từ ngày ký hợp đồng.", False)):
            with self.subTest(quote):
                self.assertEqual(from_signing_date(quote, doc_type="nghi_dinh"), expected)


class BodyTests(unittest.TestCase):
    def test_a_sentence_that_only_ends_a_text_is_no_amendment(self):
        for quote, expected in ((f"Sửa đổi khoản 1 Điều 5 của Nghị định số {NUM} như sau:", True),
                                (f"Bãi bỏ Nghị định số {NUM}.", False),
                                (f"Nghị định số {NUM} hết hiệu lực kể từ ngày Nghị định này có hiệu lực.", False),
                                (f"Bãi bỏ cụm từ “mẫu” tại Điều 5 của Nghị định số {NUM}.", True),
                                ("a) Khoản 2 Điều 7 như sau:", True)):
            for relation_type in ("amends", "supplements"):
                with self.subTest(quote, type=relation_type):
                    self.assertEqual(said_by_body(relation_type, quote), expected)
        self.assertTrue(said_by_body("repeals", f"Bãi bỏ Nghị định số {NUM}."))
        self.assertFalse(said_by_body("guides", f"Hướng dẫn Nghị định số {NUM}."))


if __name__ == "__main__":
    unittest.main()
