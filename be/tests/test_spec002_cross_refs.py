"""Independent check of `cross_refs` (spec 002 FR-032, research R21) on made-up sentences."""

import unittest

from intake.cross_refs import cross_refs
from intake.structure import parse_document

OWN, A, B = "99_2099_ND-CP", "145_2099_ND-CP", "45_2099_QH14"
KNOWN = {OWN, A, B}


def make(sentence, genre="standard"):
    """A decree of 9 articles; `sentence` is Khoản 2 of Điều 6 (which has Khoản 1–3, points a, b, đ)."""
    body = []
    for number in range(1, 10):
        body.append(f"Điều {number}. Tên mẫu")
        if number == 5:
            body += ["1. Câu mẫu một gồm:", "a) ý mẫu;", "b) ý mẫu;", "đ) ý mẫu.", "1a. Câu mẫu thêm.",
                     "2. Câu mẫu hai.", "3. Câu mẫu ba."]
        elif number == 6:
            body += ["1. Câu mẫu một gồm:", "a) ý mẫu;", "b) ý mẫu;", "c) ý mẫu.", f"2. {sentence}", "3. Câu mẫu ba."]
        else:
            body.append("Nội dung mẫu do nhóm tự đặt.")
    text = "\n".join(body)
    start = text.index(f"2. {sentence}") + 3
    return text, start, start + len(sentence), parse_document(text, genre).nodes


class Case(unittest.TestCase):
    def refs(self, sentence, genre="standard"):
        text, start, end, nodes = make(sentence, genre)
        found = cross_refs(text, start, end, doc_id=OWN, nodes=nodes, known_doc_ids=KNOWN)
        for ref in found:
            self.assertEqual(text[ref["char_start"]:ref["char_end"]], ref["van_ban"])
        return [(r["doc_id"], r["locator"]) for r in found]

    def expect(self, table, genre="standard"):
        for sentence, targets in table:
            with self.subTest(sentence=sentence):
                self.assertEqual(self.refs(sentence, genre), targets)


class TableTests(Case):
    """One case for each row of the table of R21, and the two rules under it."""

    def test_rows(self):
        self.expect([
            ("Thực hiện theo khoản 1 Điều này.", [(OWN, "d6k1")]),
            ("Áp dụng Điều 7 của Nghị định này.", [(OWN, "d7")]),
            ("Áp dụng Điều 7 Nghị định này.", [(OWN, "d7")]),
            ("Theo khoản 1 Điều 10 Nghị định số 145/2099/NĐ-CP.", [(A, "d10k1")]),
            ("Theo các điều 3, 4 và 7 của Nghị định này.", [(OWN, "d3"), (OWN, "d4"), (OWN, "d7")]),
            ("Theo quy định từ Điều 5 đến Điều 8 của Nghị định này.", [(OWN, None)]),
            ("Theo quy định của pháp luật.", []),
            ("Theo quy định tại Điều này.", []),
            ("Theo quy định tại khoản này.", []),
        ])

    def test_point_of_this_clause(self):
        text = "Điều 1. Tên mẫu\n1. Gồm:\na) ý mẫu;\nb) ý khác theo điểm a khoản này.\n2. Câu mẫu."
        start = text.index("b) ý khác")
        found = cross_refs(text, start, text.index("2. Câu"), doc_id=OWN, nodes=parse_document(text).nodes,
                           known_doc_ids=KNOWN)
        self.assertEqual([(r["doc_id"], r["locator"]) for r in found], [(OWN, "d1k1pa")])

    def test_name_without_a_number(self):
        found = self.refs("Theo Điều 36 của Bộ luật Giả Lập.")
        self.assertEqual([doc for doc, _ in found], [None])

    def test_position_not_in_the_tree(self):
        self.expect([("Áp dụng Điều 40 Nghị định này.", [(OWN, None)]),
                     ("Theo khoản 9 Điều 5 Nghị định này.", [(OWN, None)])])

    def test_unknown_number(self):
        self.assertEqual([doc for doc, _ in self.refs("Theo Điều 5 Thông tư số 10/2099/TT-BXD.")], [None])

    def test_quoted_part_of_an_amending_text(self):
        quote = "Sửa đổi như sau: “Theo khoản 1 Điều này và Điều 7 Nghị định này.”"
        self.assertEqual([doc for doc, _ in self.refs(quote, "amending")], [None, None])


class WordingTests(Case):
    """Other common ways Vietnamese legal texts cite."""

    def test_lists(self):
        self.expect([
            ("Theo điểm a, điểm b khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1pa"), (OWN, "d5k1pb")]),
            ("Theo các điểm a, b và đ khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1pa"), (OWN, "d5k1pb"), (OWN, "d5k1pdd")]),
            ("Theo điểm a và điểm b khoản 1 Điều này.", [(OWN, "d6k1pa"), (OWN, "d6k1pb")]),
            ("Theo khoản 1 và khoản 2 Điều 5 Nghị định này.", [(OWN, "d5k1"), (OWN, "d5k2")]),
            ("Theo các khoản 1, 2 và 3 Điều 5 của Nghị định này.", [(OWN, "d5k1"), (OWN, "d5k2"), (OWN, "d5k3")]),
            ("Theo khoản 1 hoặc khoản 3 Điều này.", [(OWN, "d6k1"), (OWN, "d6k3")]),
            ("Theo Điều 3, Điều 4 và Điều 7 Nghị định này.", [(OWN, "d3"), (OWN, "d4"), (OWN, "d7")]),
            ("Theo khoản 1 Điều 5 và khoản 3 Điều 6 Nghị định này.", [(OWN, "d5k1"), (OWN, "d6k3")]),
            ("Theo điểm a khoản 1 và khoản 3 Điều 5 Nghị định này.", [(OWN, "d5k1pa"), (OWN, "d5k3")]),
            ("Theo khoản 2, khoản 3 Điều 5, Điều 7 Nghị định này.", [(OWN, "d5k2"), (OWN, "d5k3"), (OWN, "d7")]),
        ])

    def test_forms(self):
        self.expect([
            ("Khoản 2 Điều 5 Nghị định này được áp dụng.", [(OWN, "d5k2")]),
            ("Theo khoản 2, Điều 5 Nghị định này.", [(OWN, "d5k2")]),
            ("Theo khoản 1a Điều 5 Nghị định này.", [(OWN, "d5k1a")]),
            ("Theo điểm đ khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1pdd")]),
            ("Theo khoản 3 của Điều này.", [(OWN, "d6k3")]),
            ("Theo khoản 2 Điều 5 của Nghị định số 145/2099/NĐ-CP ngày 14 tháng 12 năm 2099 của Chính phủ.",
             [(A, "d5k2")]),
            ("Theo Điều 5 và Điều 6 của Nghị định số 145/2099/NĐ-CP.", [(A, "d5"), (A, "d6")]),
            ("Theo Điều 5 Luật Giả Lập số 45/2099/QH14.", [(B, "d5")]),
            ("Theo Nghị định số 145/2099/NĐ-CP.", [(A, None)]),
            ("Theo khoản 1\nĐiều 5 Nghị định này.", [(OWN, "d5k1")]),
        ])

    def test_numbers_that_are_not_citations(self):
        self.expect([(sentence, []) for sentence in (
            "Mức tiền là 1.000.000 đồng đến 2.000.000 đồng.",
            "Hạn là ngày 05 tháng 6 năm 2099 hoặc 05/6/2099.",
            "Phạt 3 lần, giữ 2 bản, trong 30 ngày.",
            "Khoản tiền 5 triệu đồng được trả sau.",
            "Các khoản 500.000 đồng được trả sau.",
            "Theo Mẫu số 01 kèm theo.",
            "Điều kiện 2 bên cùng đồng ý.",
        )])

    def test_a_citation_without_a_document_name_is_not_aimed(self):
        """R21 has no row for it; the safe reading keeps the entry with a null target."""
        self.expect([("Thực hiện theo khoản 2 Điều 5.", [(None, None)])])

    def test_account_number_is_not_a_clause(self):
        self.expect([("Hạch toán vào tài khoản 112.", [])])

    def test_upper_case_article(self):
        self.expect([("Theo ĐIỀU 7 Nghị định này.", [(OWN, "d7")])])

    def test_compound_words_are_not_citations(self):
        self.expect([(sentence, []) for sentence in (
            "Hạch toán vào tài khoản 112.", "Theo dõi các tài khoản 111, 112.", "Ghi vào tiểu khoản 1.",
            "TÀI KHOẢN 112", "Ghi vào tài\nkhoản 112.", "Theo quan điểm y tế.", "Tại thời điểm a và đặc điểm b.",
            "Theo điều khoản 2 của hợp đồng mẫu.",
        )])

    def test_words_that_only_look_compound_still_cite(self):
        self.expect([
            ("Áp dụng chế tài khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1")]),
            ("Theo điều khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1")]),
            ("Theo điều khoản 1 Điều này.", [(OWN, "d6k1")]),
            ("Căn cứ điểm a khoản 1 Điều 5 Nghị định này.", [(OWN, "d5k1pa")]),
        ])

    def test_upper_case_phrases_and_headings(self):
        self.expect([("THEO KHOẢN 1 ĐIỀU 5 Nghị định này.", [(OWN, "d5k1")])])
        self.expect([(sentence, []) for sentence in (
            "Mẫu gồm:\nĐIỀU 7. NỘI DUNG MẪU", "Mẫu gồm:\nĐIỀU 1\nCÔNG VIỆC", "| ĐIỀU 2 | Nội dung |",
            "Mẫu gồm:\n“ĐIỀU 3: Nội dung", "KHOẢN 5 TRIỆU ĐỒNG",
        )])

    def test_the_document_naming_itself_is_not_a_citation(self):
        self.expect([("Ban hành kèm theo Nghị định số 99/2099/NĐ-CP.", [])])

    def test_number_broken_after_a_hyphen(self):
        self.expect([("Theo Điều 5 Nghị định số 145/2099/NĐ- CP.", [(A, "d5")]),
                     ("Theo Nghị định số 145/2099/NĐ-\nCP.", [(A, None)])])

    def test_article_heading_of_a_form_is_not_a_citation(self):
        self.expect([("Mẫu hợp đồng gồm các bên\nĐiều 1: Ông, bà giả lập", []),
                     ("Mẫu hợp đồng gồm các bên\nĐiều 2. …", [])])

    def test_external_document_then_this_document(self):
        self.expect([("Theo Điều 5 Nghị định số 145/2099/NĐ-CP và Điều 7 Nghị định này.", [(A, "d5"), (OWN, "d7")])])

    def test_said_document_is_not_this_document(self):
        found = self.refs("Theo Nghị định số 145/2099/NĐ-CP và Điều 5 Nghị định đó.")
        self.assertNotIn(OWN, [doc for doc, _ in found])


if __name__ == "__main__":
    unittest.main()
