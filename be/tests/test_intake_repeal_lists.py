"""T073: lists, lead-ins and amending articles that end other texts (spec 002 FR-016). All data is made up."""

import unittest

from tests.fixtures_repeal import A, A_ID, B, B_ID, article, asked, stored, warned

CIRCULAR = "Thông tư số 11/2098/TT-BXX"
AMENDING = f"Sửa đổi, bổ sung một số điều của {A}"


class ListTests(unittest.TestCase):
    def test_each_item_of_a_list_is_one_text(self):
        text = article("1. Các văn bản sau đây hết hiệu lực kể từ ngày Nghị định này có hiệu lực:",
                       f"a) {A} của Chính phủ quy định mẫu;", f"b) {CIRCULAR} quy định chi tiết {A};",
                       "c) Pháp lệnh Thử nghiệm.", "2. Nội dung khác.")
        self.assertEqual(asked(text), [f"d1k1pa|{A_ID}", "d1k1pb|11_2098_TT-BXX"])
        self.assertIn("Pháp lệnh Thử nghiệm", warned(text)[0])

    def test_items_under_the_title_and_dashes(self):
        clauses = article(f"1. {A};", f"2. {B}.", title="Bãi bỏ các văn bản sau đây")
        self.assertEqual(asked(clauses), [f"d1k1|{A_ID}", f"d1k2|{B_ID}"])
        self.assertEqual(asked(article(f"1. {A};", f"2. {B}.", title="Danh sách văn bản")), [])  # no verb
        led = article("Bãi bỏ toàn bộ các văn bản sau:", f"- {A};", f"- {B}.")
        self.assertEqual(asked(led), [f"d1|{A_ID}", f"d1|{B_ID}"])

    def test_places_listed_under_the_text_they_belong_to(self):
        text = article(f"1. Bãi bỏ các quy định sau đây của {A}:", "a) Điều 5;", "b) Khoản 2 Điều 7.")
        self.assertEqual(asked(text), [f"d1k1pa|{A_ID}", f"d1k1pb|{A_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d5"),)), [f"d1k1pb|{A_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d5"), stored(A_ID, "d7k2"))), [])

    def test_some_articles_with_no_item_placing_them(self):
        text = article(f"1. Bãi bỏ một số điều của {A}:")
        self.assertEqual(asked(text), [f"d1k1|{A_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID),)), [f"d1k1|{A_ID}"])

    def test_exceptions_listed_under_a_repeal_are_not_texts_that_end(self):
        text = article(f"1. {A} hết hiệu lực, trừ các trường hợp sau đây:", f"a) Hợp đồng ký theo {B};",
                       f"b) {CIRCULAR} còn được dùng.")
        self.assertEqual(asked(text), [f"d1k1|{A_ID}"])


class AmendingTests(unittest.TestCase):
    def test_a_repeal_in_an_amending_article_takes_the_number_of_its_title(self):
        text = article("1. Sửa đổi khoản 1 Điều 3 như sau:", "“1. Nội dung mới của khoản.”",
                       "2. Bãi bỏ khoản 2 Điều 5.", "3. Thay thế cụm từ “A” bằng cụm từ “B” tại Điều 6.",
                       "4. Bổ sung Điều 7a sau Điều 7.", title=AMENDING)
        self.assertEqual(asked(text), [f"d1k2|{A_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID),)), [f"d1k2|{A_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d5k2"),)), [])

    def test_the_lead_of_a_clause(self):
        text = article(f"1. Sửa đổi, bổ sung một số điều của {B} như sau:", "a) Điều 9 được bãi bỏ.",
                       title="Sửa đổi các văn bản có liên quan")
        self.assertEqual(asked(text), [f"d1k1pa|{B_ID}"])

    def test_a_heading_that_amends_and_repeals_asks_nothing_by_itself(self):
        text = article("1. Sửa đổi khoản 1 Điều 3.", title=f"Sửa đổi, bổ sung, bãi bỏ một số điều của {A}")
        self.assertEqual(asked(text), [])

    def test_a_place_of_this_text_or_of_one_named_otherwise_takes_no_number(self):
        for clause in ("2. Bãi bỏ khoản 2 Điều 5 của Nghị định này.", "2. Khoản 2 Điều này hết hiệu lực.",
                       "2. Bãi bỏ Điều 5 của Pháp lệnh Thử nghiệm."):
            with self.subTest(clause):
                self.assertEqual(asked(article(clause, title=AMENDING)), [])

    def test_without_an_amending_lead_there_is_no_number_to_take(self):
        self.assertEqual(asked(article("2. Bãi bỏ khoản 2 Điều 5.", title=f"Áp dụng {A}")), [])


if __name__ == "__main__":
    unittest.main()
