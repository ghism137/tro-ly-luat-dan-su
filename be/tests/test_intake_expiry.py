"""T078: sentences that end a text "trừ …" and texts that say when they end (spec 002 FR-016 ý 11, 12).

All sentences and numbers are made up.
"""

import unittest

from intake.b4_expiry import EXCEPTION, OWN, expiry_items
from tests.fixtures_repeal import A, B, OWN as OWN_DOC, article, ready

LEAD = "Các văn bản sau đây hết hiệu lực:"


def run(*articles: str, meta: dict | None = None, **changes) -> list[dict]:
    inputs = ready(*articles, **changes)
    return expiry_items(inputs.text, inputs.structure["nodes"], meta or {"doc_id": OWN_DOC})


def entries(code: str, *articles: str, **changes) -> list[dict]:
    return [i for i in run(*articles, **changes) if i["code"] == code]


def excepted(sentence: str, **changes) -> list[str]:
    return [i["key"] for i in entries(EXCEPTION, article("1. " + sentence), **changes)]


def own(sentence: str, **changes) -> list[str]:
    return [i["key"] for i in entries(OWN, article("1. " + sentence), **changes)]


def partial(sentence: str) -> list[str]:
    found = run(article("1. " + sentence))
    return [i["key"] for i in found if i["key"].startswith("own_expiry|") and i["severity"] == "warn"]


class ExceptionTests(unittest.TestCase):
    def test_another_text_or_itself_with_an_exception(self):
        for sentence in (f"{A} hết hiệu lực, trừ trường hợp quy định tại Điều 5.",
                         f"Trừ trường hợp quy định tại khoản 2, {A} hết hiệu lực.",
                         f"Bãi bỏ {A}, ngoại trừ Điều 5.",
                         f"Bãi bỏ Điều 3 của {A}, trừ khoản 2.",
                         f"Nghị định này thay thế {A}, trừ Điều 5.",
                         "Luật Mẫu thử hết hiệu lực, trừ Điều 5.",
                         "Nghị định này hết hiệu lực kể từ ngày 01/3/2100, trừ trường hợp đang giải quyết.",
                         "Điều này hết hiệu lực, trừ trường hợp đang giải quyết."):
            with self.subTest(sentence):
                self.assertEqual(excepted(sentence), ["d1k1"])

    def test_without_an_exception(self):
        for sentence in (f"{A} hết hiệu lực.", f"Bãi bỏ {A}.",
                         f"Bãi bỏ {A} về việc khấu trừ, giảm trừ và loại trừ tiền thử."):
            with self.subTest(sentence):
                self.assertEqual(excepted(sentence), [])

    def test_words_that_end_no_text(self):
        for sentence in ("Hợp đồng lao động hết hiệu lực, trừ trường hợp hai bên thỏa thuận khác.",
                         f"Giấy phép cấp theo {A} hết hiệu lực, trừ trường hợp được gia hạn.",
                         "Phải bố trí người thay thế theo quy định, trừ trường hợp bất khả kháng.",
                         f"Người lao động được nghỉ, trừ trường hợp {A} quy định khác.",
                         f"Bãi bỏ cụm từ “mẫu cũ” tại Điều 3 của {A}, trừ Điều 5."):
            with self.subTest(sentence):
                self.assertEqual(excepted(sentence), [])

    def test_the_exception_of_another_sentence_of_the_paragraph(self):
        self.assertEqual(excepted(f"{A} hết hiệu lực. Trừ trường hợp khác, người lao động được nghỉ."), [])
        self.assertEqual(excepted(f"Người lao động được nghỉ, trừ ngày lễ. {A} hết hiệu lực."), [])

    def test_the_exception_on_the_next_line_of_the_sentence(self):
        for first in ("kể từ ngày 01/3/2100,", "kể từ ngày 01/3/2100"):
            with self.subTest(first):
                text = article(f"1. {A} hết hiệu lực {first}", "trừ trường hợp quy định tại Điều 5.")
                [entry] = entries(EXCEPTION, text)
                self.assertIn("trừ trường hợp quy định tại Điều 5", entry["detail"])

    def test_lists(self):
        item = article(f"1. {LEAD}", f"a) {A};", f"b) {B}, trừ Điều 5.")
        self.assertEqual([i["key"] for i in entries(EXCEPTION, item)], ["d1k1pb"])
        lead = article(f"1. Trừ trường hợp quy định tại khoản 2, {LEAD.lower()}", f"a) {A};", f"b) {B}.")
        [entry] = entries(EXCEPTION, lead)
        self.assertEqual(entry["key"], "d1k1")
        self.assertTrue("09/2098" in entry["detail"] and "10/2098" in entry["detail"])
        after = article("1. Các văn bản sau đây hết hiệu lực, trừ các trường hợp sau:", "a) Trường hợp thử.")
        [entry] = entries(EXCEPTION, after)
        self.assertEqual(entry["key"], "d1k1")
        self.assertIn("Trường hợp thử.", entry["detail"])
        titled = article(f"1. {A}, trừ Điều 5.", title="Bãi bỏ văn bản")
        self.assertEqual([i["key"] for i in entries(EXCEPTION, titled)], ["d1k1"])
        self.assertEqual(entries(EXCEPTION, article("1. Được nghỉ, trừ ngày lễ.", title="Bãi bỏ văn bản")), [])

    def test_all_sentences_of_a_place_are_in_one_entry(self):
        sentence = f"{A} hết hiệu lực, trừ Điều 5. {B} hết hiệu lực, trừ Điều 6."
        [entry] = entries(EXCEPTION, article("1. " + sentence))
        self.assertEqual((entry["kind"], entry["key"], entry["severity"]), ("document", "d1k1", "block"))
        self.assertTrue("trừ Điều 5" in entry["detail"] and "trừ Điều 6" in entry["detail"])

    def test_quoted_text_and_footnotes_are_not_read(self):
        quoted = f"Sửa đổi Điều 2 như sau: “Điều 2. {A} hết hiệu lực, trừ Điều 5.”"
        self.assertEqual(excepted(quoted), [])
        note = f"{A} hết hiệu lực, trừ Điều 5."
        self.assertEqual(excepted("Nội dung thử.[^1]", footnotes=(note,)), [])


class OwnExpiryTests(unittest.TestCase):
    def test_the_text_says_when_it_ends(self):
        for sentence in ("Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100.",
                         "Kể từ ngày 01/3/2100, Nghị định này sẽ hết hiệu lực.",
                         "Nghị định này có hiệu lực từ ngày 01/7/2099 và hết hiệu lực kể từ ngày 01/3/2100.",
                         "Nghị định này có hiệu lực đến ngày 01/3/2100 thì hết hiệu lực.",
                         "Nghị định này có hiệu lực từ ngày 01/7/2099; hết hiệu lực từ ngày 01/3/2100.",
                         "Nghị định này được áp dụng trong 05 năm, sau đó hết hiệu lực.",
                         "Nghị định này có hiệu lực đến ngày 01/3/2100 hết hiệu lực.",
                         "Nghị định này và các văn bản hướng dẫn thi hành hết hiệu lực.",
                         "Nghị định số 05/2099/NĐ-CP hết hiệu lực kể từ ngày 01/3/2100.",
                         "Toàn bộ quy định tại Nghị định này hết hiệu lực từ ngày 01/3/2100.",
                         "Văn bản này tự động hết hiệu lực từ ngày 01/3/2100.",
                         "Quy chế ban hành kèm theo Quyết định này hết hiệu lực từ ngày 01/3/2100."):
            with self.subTest(sentence):
                self.assertEqual(own(sentence), ["valid_to"])

    def test_with_a_valid_to_nothing_is_asked(self):
        text = article("1. Nghị định này hết hiệu lực kể từ ngày 01/3/2100.")
        self.assertEqual(run(text, meta={"doc_id": OWN_DOC, "valid_to": "2100-02-28"}), [])

    def test_the_entry_is_the_field(self):
        [entry] = entries(OWN, article("1. Nghị định này hết hiệu lực từ ngày 01/3/2100."))
        self.assertEqual((entry["kind"], entry["key"], entry["severity"]), ("field", "valid_to", "block"))
        self.assertIn("(d1k1)", entry["detail"])

    def test_in_a_list(self):
        self.assertEqual([i["key"] for i in entries(OWN, article(f"1. {LEAD}", "a) Nghị định này;", f"b) {B}."))],
                         ["valid_to"])
        self.assertEqual(len(entries(OWN, article("1. Nghị định này:", "a) Hết hiệu lực từ ngày 01/3/2100."))), 1)

    def test_what_is_not_this_text(self):
        for sentence in ("Hợp đồng lao động hết hiệu lực khi người lao động chết.",
                         "Giấy phép này hết hiệu lực sau 12 tháng.",
                         "Giấy phép cấp theo Nghị định này hết hiệu lực.",
                         "Giấy phép cấp theo quy định tại Nghị định này hết hiệu lực.",
                         f"Kể từ ngày Nghị định này có hiệu lực, {A} hết hiệu lực.",
                         "Nghị định này có hiệu lực từ ngày ký, các quy định trái với Nghị định này hết hiệu lực.",
                         f"Nghị định này thay thế {A}, {B} hết hiệu lực.",
                         f"Nghị định này thay thế {A} ngày 01 tháng 3 năm 2098 hết hiệu lực.",
                         "Nghị định này quy định trường hợp giấy phép lao động hết hiệu lực.",
                         "Hợp đồng ký trước ngày Nghị định này hết hiệu lực được tiếp tục thực hiện.",
                         f"Nghị định này quy định thử; {A} hết hiệu lực.",
                         "Nội dung “Nghị định này hết hiệu lực từ ngày 01/3/2100” được giữ."):
            with self.subTest(sentence):
                self.assertEqual(own(sentence), [])
        self.assertEqual(own("Nội dung thử.[^1]", footnotes=("Nghị định này hết hiệu lực.",)), [])

    def test_this_dieu_and_this_khoan_are_places_of_this_text(self):
        """Ignored until the owner's decision of 2027-01-02 (FR-016 ý 12)."""
        for sentence, place in (("Điều này hết hiệu lực từ ngày 01/3/2100.", "d1"),
                                ("Quy định tại khoản này hết hiệu lực từ ngày 01/3/2100.", "d1k1")):
            with self.subTest(sentence):
                self.assertEqual(own(sentence), [f"effective_exceptions|{place}"])

    def test_a_part_of_the_text_only_warns(self):
        for sentence, exp_own, exp_warn in (
            ("Điều 5 Nghị định này hết hiệu lực.", ["effective_exceptions|d5"], []),
            ("Khoản 2 Điều 3 của Nghị định này hết hiệu lực.", ["effective_exceptions|d3k2"], []),
            ("Một số điều của Nghị định này hết hiệu lực.", [], ["own_expiry|d1k1"]),
            ("Mẫu số 01 ban hành kèm theo Nghị định này hết hiệu lực.", [], ["own_expiry|d1k1"]),
        ):
            with self.subTest(sentence):
                self.assertEqual((own(sentence), partial(sentence)), (exp_own, exp_warn))

    def test_a_consolidated_text_speaks_as_its_original(self):
        inputs = ready(article("1. Nghị định này hết hiệu lực từ ngày 01/3/2100."))
        meta = {"doc_id": "10_2099_VBHN-BXX", "consolidates": OWN_DOC}
        for text in (inputs.text, inputs.text.replace("Nghị định này", "Nghị định số 05/2099/NĐ-CP")):
            found = expiry_items(text, [], meta)
            self.assertEqual([i["code"] for i in found], [OWN])


if __name__ == "__main__":
    unittest.main()
