"""Which words make a clause more than an amendment (spec 002 T075, FR-037). Texts and numbers are made up."""

import unittest

from tests import test_ingestion_v2_amending as base

_DOC, _NA, _LEAD, _TAIL = base._DOC, base._NA, base._LEAD, base._TAIL


class WordTests(base.Case):
    def check(self, clause):
        return self.run_on(_LEAD, clause, *_TAIL, relations=[base.linked(), base.ended()])

    def test_any_word_that_is_no_part_of_an_amendment_keeps_the_clause(self):
        act = f"1. Sửa đổi Điều 5 của Nghị định số {_NA}"
        for text in (f"{act} và hồ sơ mẫu nộp một lần.", f"{act}, mức mẫu tăng 5%.",
                     f"{act} quy định về mẫu thử, mẫu này giữ nguyên.", f"{act} quy định về mẫu thử là mười ngày.",
                     f"{act} của Bộ trưởng Bộ Mẫu và hồ sơ mẫu nộp một lần."):
            with self.subTest(text=text):
                self.assert_kept(self.check(text), "nội dung khác")
        for text in (f"{act} của Bộ trưởng Bộ Mẫu Thử và Giả Lập.", f"{act}, Điều 6 và Phụ lục II ban hành kèm theo"
                     f" Nghị định số {_NA}.",
                     f"{act} và bổ sung khoản 2a vào sau khoản 2 Điều 6 của Nghị định số {_NA} như sau: “2a. Mẫu.”"):
            with self.subTest(text=text):
                self.assertEqual(self.expired(self.check(text)), [(_DOC, "d1k1", "2099-06-30")])

    def test_quotation_inside_a_quotation(self):
        act = f"1. Sửa đổi Điều 5 của Nghị định số {_NA} như sau: “Điều 5. Người thử gọi là “người mẫu” phải ký."
        self.assertEqual(self.expired(self.check(f"{act}”")), [(_DOC, "d1k1", "2099-06-30")])


if __name__ == "__main__":
    unittest.main()
