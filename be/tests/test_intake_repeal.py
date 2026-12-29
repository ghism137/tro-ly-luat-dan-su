"""T073: which numbers of a sentence need a `repeals` or `replaces` relation (spec 002 FR-016). All data is made up."""

import unittest

from tests.fixtures_repeal import (A, A_ID, B, B_ID, CODE, article, asked, left, run, stored, targets, warned)

LAW = "Luật Thử nghiệm số 58/2090/QH13"
HISTORY = ("đã được sửa đổi, bổ sung một số điều theo Luật số 84/2092/QH13, "
           "Bộ luật số 45/2093/QH14 ngày 02 tháng 3 năm 2093")
RESOLUTION = ("Nghị quyết số 93/2092/QH13 ngày 02 tháng 3 năm 2092 của Quốc hội về việc thực hiện chính sách mẫu")
LAW_ID, RES_ID = "58_2090_QH13", "93_2092_QH13"


class SentenceTests(unittest.TestCase):
    def test_any_article_is_read_labelled_or_not(self):
        text = article(f"1. Bãi bỏ {A}.", title="Sửa đổi, bổ sung một số luật có liên quan")
        [entry] = [i for i in run(text) if i["code"] == CODE]
        self.assertEqual((entry["key"], entry["kind"], entry["severity"]), (f"d1k1|{A_ID}", "document", "block"))
        self.assertIn("09/2098/NĐ-CP", entry["detail"])
        self.assertIn(f"Bãi bỏ {A}.", entry["detail"])
        self.assertEqual(asked(article(f"1. Thực hiện theo quy định tại {A}.", title="Áp dụng")), [])

    def test_each_verb(self):
        for sentence in (f"{A} hết hiệu lực kể từ ngày 01 tháng 5 năm 2099.", f"Bãi bỏ {A}.",
                         f"Nghị định này thay thế {A}.", f"{A} được thay thế bằng Nghị định này."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [A_ID])

    def test_one_entry_per_number(self):
        self.assertEqual(targets(f"{A} và {B} hết hiệu lực."), [A_ID, B_ID])
        self.assertEqual(targets("Bãi bỏ các Nghị định số 09/2098/NĐ-CP, số 10/2098/NĐ-CP."), [A_ID, B_ID])

    def test_the_text_replaced_not_the_text_replacing_it(self):
        for sentence in (f"{A} được thay thế bằng {B}.", f"{A} được thay thế bởi {B} của Chính phủ.",
                         f"Thay thế {A} bằng {B}.", f"{B} thay thế {A}.", f"{B} của Chính phủ bãi bỏ {A}."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [A_ID])

    def test_a_text_that_ends_although_its_title_says_it_replaced_another(self):
        title = f"{B} quy định mẫu thay thế {A} hết hiệu lực."
        self.assertEqual(targets(title), [A_ID, B_ID])  # in doubt both are asked
        self.assertEqual(targets(f"Trường hợp {A} được thay thế thì áp dụng theo văn bản mới."), [])

    def test_places_written_before_a_semicolon(self):
        sentence = f"Bãi bỏ khoản 2 Điều 5; khoản 3 Điều 7 của {A}."
        self.assertEqual(left(sentence, stored(A_ID, "d7k3")), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, "d7k3"), stored(A_ID, "d5k2")), [])

    def test_a_reference_is_not_a_text_that_ends(self):
        for sentence in (f"Hợp đồng ký theo {B} hết hiệu lực.",
                         f"Kể từ ngày {B} có hiệu lực thi hành, {A} hết hiệu lực.",
                         f"{A} hết hiệu lực, trừ trường hợp quy định tại Điều 5 của {B}.",
                         f"Bãi bỏ {A}; {B} tiếp tục được áp dụng.",
                         f"{A} hết hiệu lực theo quy định tại Điều 5 {B}."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [] if sentence.startswith("Hợp") else [A_ID])

    def test_a_number_inside_the_title_of_the_repealed_text(self):
        circular = "Thông tư số 11/2098/TT-BXX"
        for sentence in (f"Bãi bỏ {circular} quy định chi tiết {A} và {B}.",
                         f"{circular} ngày 02 tháng 3 năm 2098 hướng dẫn thi hành {A} hết hiệu lực.",
                         f"Thông tư này thay thế {circular} sửa đổi, bổ sung một số điều của {A}."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), ["11_2098_TT-BXX"])
        other = "Thông tư số 12/2098/TT-BXX"
        self.assertEqual(targets(f"Bãi bỏ {circular} hướng dẫn {A}, {other} hướng dẫn {B}."),
                         ["11_2098_TT-BXX", "12_2098_TT-BXX"])

    def test_its_own_number_is_not_asked_for(self):
        self.assertEqual(targets("Nghị định số 05/2099/NĐ-CP hết hiệu lực kể từ ngày 01 tháng 5 năm 2100."), [])

    def test_quoted_text_and_footnotes_are_not_read(self):
        quoted = article("1. Sửa đổi Điều 3 như sau:", f"“Điều 3. Bãi bỏ {A}.", f"Bãi bỏ {B}.”",
                         f"2. Ghi cụm “bãi bỏ {B}” vào mẫu.")
        self.assertEqual(asked(quoted), [])
        self.assertEqual(asked(article("1. Nội dung thử.[^1]"), footnotes=(f"Bãi bỏ {A}.",)), [])
        self.assertEqual(asked(article(f"1. Bãi bỏ[^1] {A}[^1].")), [f"d1k1|{A_ID}"])

    def test_words_replaced_or_removed_end_nothing(self):
        for sentence in (f"Thay thế cụm từ “A” bằng cụm từ “B” tại Điều 5 của {A}.",
                         f"Bãi bỏ cụm từ “A” tại khoản 1 Điều 5 của {A}.", f"Thay thế một số cụm từ tại {A}.",
                         f"Cụm từ “A” tại Điều 5 của {A} được thay thế bằng cụm từ “B”.",
                         f"Thay thế từ “A” bằng từ “B” trong {A}."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [])
        both = f"Bãi bỏ cụm từ “A” tại khoản 1 và bãi bỏ khoản 2 Điều 5 của {A}."
        self.assertEqual(targets(both), [A_ID])
        self.assertEqual(left(both, stored(A_ID, "d5k2")), [])

    def test_a_name_without_a_number_only_warns(self):
        for sentence in ("Bãi bỏ Pháp lệnh Thử nghiệm.", f"Bãi bỏ {A} và Pháp lệnh Thử nghiệm."):
            with self.subTest(sentence):
                [detail] = warned(article("1. " + sentence))
                self.assertIn("Pháp lệnh Thử nghiệm", detail)
        circular = article(f"1. Bãi bỏ Thông tư hướng dẫn {A}.")
        self.assertEqual(asked(circular), [])
        self.assertIn("Thông tư hướng dẫn", warned(circular)[0])
        for sentence in (f"Bãi bỏ {A}.", "Nghị định này thay thế các quy định trước đây trái với Nghị định này.",
                         f"Bãi bỏ Luật sửa đổi, bổ sung một số điều của Luật Mẫu số 12/2098/QH20."):
            with self.subTest(sentence):
                self.assertEqual(warned(article("1. " + sentence)), [])


class HistoryTests(unittest.TestCase):
    def test_amending_texts_are_not_asked_and_the_repealed_one_after_them_is(self):
        for sentence in (
                f"{LAW} {HISTORY}, {RESOLUTION} hết hiệu lực kể từ ngày Nghị định này có hiệu lực.",
                f"{LAW} {HISTORY} và {RESOLUTION} hết hiệu lực.",
                f"Bãi bỏ {LAW} (đã được sửa đổi, bổ sung theo Luật số 84/2092/QH13) và {RESOLUTION}."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [LAW_ID, RES_ID])

    def test_the_repealed_one_before_them(self):
        for sentence in (f"{RESOLUTION}, {LAW} {HISTORY} hết hiệu lực.",
                         f"{RESOLUTION} và {LAW} {HISTORY} hết hiệu lực."):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [LAW_ID, RES_ID])

    def test_history_ends_the_list_cannot_have_amended_it(self):
        older = "Luật Mẫu số 12/2080/QH11"
        self.assertEqual(targets(f"{LAW} {HISTORY} và {older} hết hiệu lực."), ["12_2080_QH11", LAW_ID])
        own = "Luật Mẫu số 12/2095/QH14 đã được sửa đổi, bổ sung theo Luật số 13/2096/QH14"
        self.assertEqual(targets(f"{LAW} {HISTORY} và {own} hết hiệu lực."), ["12_2095_QH14", LAW_ID])
        decree = f"{A} đã được sửa đổi, bổ sung bởi {B} và Thông tư số 11/2098/TT-BXX hết hiệu lực."
        self.assertEqual(targets(decree), [A_ID, "11_2098_TT-BXX"])

    def test_history_with_places(self):
        sentence = (f"Bãi bỏ khoản 2 Điều 5 của {A} đã được sửa đổi, bổ sung tại khoản 3 Điều 1 của {B}.")
        self.assertEqual(targets(sentence), [A_ID])
        self.assertEqual(left(sentence, stored(A_ID, "d5k2")), [])
        before = f"Bãi bỏ khoản 2 Điều 5 đã được sửa đổi tại khoản 3 Điều 1 của {B} của {A}."
        self.assertEqual(targets(before), [A_ID])
        self.assertEqual(left(before, stored(A_ID, "d5k2")), [])


class MatchTests(unittest.TestCase):
    def test_some_articles_need_a_relation_with_that_place(self):
        sentence = f"Bãi bỏ Điều 5 và khoản 2 Điều 7 của {A}."
        self.assertEqual(left(sentence), [f"d1k1|{A_ID}"])
        for held in ((stored(A_ID),), (stored(A_ID, "d5"),), (stored(A_ID, "d5"), stored(A_ID, "d7")),
                     (stored(A_ID, "d5"), stored(A_ID, "d7k2", partial=True)),
                     (stored(A_ID, "d5"), stored(A_ID, "d7k2", type_="amends")),
                     (stored(A_ID, "d5"), stored(B_ID, "d7k2"))):
            with self.subTest(held=[(r["target_doc_id"], r["target_locator"]) for r in held]):
                self.assertEqual(left(sentence, *held), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, "d5"), stored(A_ID, "d7k2", type_="replaces")), [])

    def test_a_whole_text_is_not_covered_by_one_place(self):
        sentence = f"Bãi bỏ {A}."
        self.assertEqual(left(sentence, stored(A_ID, "d5")), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, partial=True)), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, source_doc_id=B_ID)), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID)), [])

    def test_a_part_that_cannot_be_placed_takes_any_place(self):
        for part in ("một số điều", "Chương III", "một số quy định tại", "Mẫu số 01 của"):
            with self.subTest(part):
                sentence = f"Bãi bỏ {part} {A}."
                self.assertEqual(left(sentence, stored(A_ID)), [f"d1k1|{A_ID}"])
                self.assertEqual(left(sentence, stored(A_ID, "d9")), [])

    def test_points_and_appendices(self):
        sentence = f"Bãi bỏ điểm a, điểm đ khoản 1 Điều 5 và Phụ lục II của {A}."
        held = (stored(A_ID, "d5k1pa"), stored(A_ID, "d5k1pdd"))
        self.assertEqual(left(sentence, *held), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, *held, stored(A_ID, "pl02")), [])
        self.assertEqual(left(sentence, *held, stored(f"{A_ID}__pl02")), [])

    def test_places_written_after_the_number(self):
        sentence = f"Tại {A}, bãi bỏ Điều 5 và Điều 6."
        self.assertEqual(left(sentence, stored(A_ID, "d5")), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, "d5"), stored(A_ID, "d6")), [])

    def test_one_relation_answers_every_sentence_about_the_same_place(self):
        texts = (article(f"1. Bãi bỏ {A}.", f"2. {A} hết hiệu lực."),
                 article(f"1. {A} hết hiệu lực.", number=2, title="Điều khoản khác"))
        self.assertEqual(asked(*texts), [f"d1k1|{A_ID}", f"d1k2|{A_ID}", f"d2k1|{A_ID}"])
        self.assertEqual(asked(*texts, approved_relations=(stored(A_ID),)), [])

    def test_d_typed_for_the_vietnamese_letter(self):
        self.assertEqual(left("Bãi bỏ Nghị định số 09/2098/ND-CP.", stored(A_ID)), [])


if __name__ == "__main__":
    unittest.main()
