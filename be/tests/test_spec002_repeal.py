"""Independent tests for T073: sentence reading for `repeal_without_relation` (spec 002 FR-016, R7, R24)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.fixtures_repeal import A, A_ID, B, B_ID, CODE, article, asked, left, run, stored, targets, warned

C = "Nghị định số 11/2098/NĐ-CP"
C_ID = "11_2098_ND-CP"
TT = "Thông tư số 12/2098/TT-BXX"
TT_ID = "12_2098_TT-BXX"
LAW = "Luật Thử nghiệm số 58/2090/QH13"
LAW_ID = "58_2090_QH13"
LAW_NEW = "Luật Mẫu mới số 99/2095/QH15"
LAW_NEW_ID = "99_2095_QH15"
HIST = "đã được sửa đổi, bổ sung một số điều theo Luật số 84/2092/QH13"


class MissingRepealTests(unittest.TestCase):
    def test_mixed_whole_doc_and_specific_articles_in_one_sentence(self):
        for sentence in (
            f"{A} và Điều 3, Điều 4 {B} hết hiệu lực kể từ ngày Nghị định này có hiệu lực.",
            f"Bãi bỏ Điều 3, Điều 4 của {B} và {A}.",
        ):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [A_ID, B_ID])
                self.assertEqual(left(sentence, stored(A_ID), stored(B_ID)), [f"d1k1|{B_ID}"])
                self.assertEqual(left(sentence, stored(A_ID), stored(B_ID, "d3")), [f"d1k1|{B_ID}"])
                self.assertEqual(left(sentence, stored(A_ID), stored(B_ID, "d3"), stored(B_ID, "d4")), [])

    def test_point_list_with_mixed_whole_partial_and_unnamed(self):
        text = article(
            "1. Các quy định sau đây hết hiệu lực kể từ ngày 01 tháng 5 năm 2099:",
            f"a) {A};",
            f"b) Điều 2, khoản 1 Điều 4 của {B};",
            "c) Nghị định quy định về tiền lương mẫu.",
        )
        self.assertEqual(asked(text), [f"d1k1pa|{A_ID}", f"d1k1pb|{B_ID}"])
        self.assertIn("Nghị định quy định về tiền lương mẫu", warned(text)[0])
        self.assertEqual(
            asked(text, approved_relations=(stored(A_ID), stored(B_ID, "d2"), stored(B_ID, "d4k1"))),
            [],
        )

    def test_lead_article_with_document_list(self):
        text = article(
            "1. Bãi bỏ Điều 5 của các văn bản sau đây:",
            f"a) {A};",
            f"b) {B}.",
        )
        self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d5"), stored(B_ID, "d5"))), [])

    def test_lead_naming_some_articles_needs_a_position_for_each_document(self):
        text = article("1. Bãi bỏ một số điều của các văn bản sau đây:", f"a) {A};", f"b) Điều 2 của {B}.")
        whole = (stored(A_ID), stored(B_ID))
        self.assertEqual(asked(text, approved_relations=whole), [f"d1k1pa|{A_ID}", f"d1k1pb|{B_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d7"), stored(B_ID, "d2"))), [])

    def test_history_in_brackets_with_a_short_name_inside(self):
        sentence = (f"{LAW} đã được sửa đổi, bổ sung một số điều theo Luật số 84/2092/QH13, Luật số 85/2094/QH14 "
                    "(sau đây gọi là Luật số 58/2090/QH13) và Nghị quyết số 93/2091/QH13 hết hiệu lực.")
        self.assertEqual(targets(sentence), [LAW_ID, "93_2091_QH13"])

    def test_permits_that_end_together_with_a_real_repeal(self):
        self.assertEqual(targets(f"Giấy phép cấp theo {A} hết hiệu lực; bãi bỏ {B}."), [B_ID])

    def test_list_item_title_with_co_hieu_luc(self):
        text = article(
            "1. Bãi bỏ các văn bản sau đây:",
            f"a) {A} về chính sách có hiệu lực năm 2098;",
            f"b) {B}.",
        )
        self.assertEqual(asked(text), [f"d1k1pa|{A_ID}", f"d1k1pb|{B_ID}"])

    def test_articles_not_titled_effect_still_checked(self):
        for title in ("Quy định chuyển tiếp", "Chính sách hỗ trợ mẫu"):
            with self.subTest(title):
                text = article(f"1. Bãi bỏ Điều 4 {A}.", title=title, number=3)
                self.assertEqual(asked(text), [f"d3k1|{A_ID}"])
                self.assertEqual(asked(text, approved_relations=(stored(A_ID),)), [f"d3k1|{A_ID}"])
                self.assertEqual(asked(text, approved_relations=(stored(A_ID, "d4"),)), [])

    def test_passive_replaced_by_and_article_level(self):
        s1 = f"Điều 3 {A} được thay thế bằng Điều 2 Nghị định này."
        self.assertEqual(left(s1, stored(A_ID)), [f"d1k1|{A_ID}"])
        self.assertEqual(left(s1, stored(A_ID, "d3", type_="replaces")), [])
        s2 = f"Khoản 2 Điều 4 {A} được thay thế bằng quy định tại {B}."
        self.assertEqual(targets(s2), [A_ID])
        self.assertEqual(left(s2, stored(A_ID, "d4k2", type_="replaces")), [])

    def test_repealed_before_between_after_history(self):
        before = f"{A} đã được sửa đổi, bổ sung một số điều theo {C} hết hiệu lực."
        self.assertEqual(targets(before), [A_ID])
        between = f"Bãi bỏ {A} đã được sửa đổi theo {C}; {B} đã được sửa đổi theo {TT}."
        self.assertEqual(targets(between), [A_ID, B_ID])
        after = f"{A} đã được sửa đổi theo {C} và {TT} hết hiệu lực."
        self.assertEqual(targets(after), [A_ID, TT_ID])

    def test_same_rank_repealed_after_parenthesized_history(self):
        sentence = f"Bãi bỏ {LAW} ({HIST}) và {LAW_NEW}."
        self.assertEqual(targets(sentence), [LAW_ID, LAW_NEW_ID])

    def test_line_wrap_before_lowercase_still_caught(self):
        text = article(
            f"1. {A} hết\nhiệu lực kể từ ngày Nghị định này có hiệu lực.",
            f"2. Bãi bỏ\nkhoản 2 Điều 3 {B}.",
        )
        self.assertEqual(asked(text), [f"d1k1|{A_ID}", f"d1k2|{B_ID}"])
        self.assertEqual(asked(text, approved_relations=(stored(A_ID), stored(B_ID, "d3k2"))), [])

    def test_line_wrap_before_uppercase_document_name(self):
        text = article(
            f"1. Bãi bỏ toàn bộ\n{A} kể từ ngày 01 tháng 5 năm 2099.",
            f"2. Bãi bỏ Điều 5 của\n{B}.",
        )
        self.assertEqual(asked(text), [f"d1k1|{A_ID}", f"d1k2|{B_ID}"])

    def test_mixed_phrase_removal_and_document_expiry_in_one_segment(self):
        sentence = f"Bãi bỏ cụm từ “mẫu cũ” tại Điều 3 của {A} và {B} hết hiệu lực."
        self.assertEqual(targets(sentence), [B_ID])

    def test_vbhn_body_checked_and_uses_original_source(self):
        from intake.b4_relations import check_relations
        from tests import fixtures_b4 as f
        from tests.fixtures_repeal import ready

        text = article("1. Nội dung quy định.", f"2. {A} hết hiệu lực.", title="Hiệu lực thi hành")
        meta = {"valid_from": "2099-05-01", "consolidates": "01_2095_ND-CP"}
        base = dict(genre="consolidated", intake=f.intake(doc_type="vbhn"))
        items = check_relations(ready(text, **base), [], merged_meta=meta)[0]
        self.assertEqual([i["key"] for i in items if i["code"] == CODE], [f"d1k2|{A_ID}"])
        own_items = check_relations(ready(text, **base, approved_relations=(stored(A_ID),)), [], merged_meta=meta)[0]
        self.assertEqual([i["key"] for i in own_items if i["code"] == CODE], [f"d1k2|{A_ID}"])
        orig_rel = stored(A_ID, source_doc_id="01_2095_ND-CP")
        ok_items = check_relations(ready(text, **base, approved_relations=(orig_rel,)), [], merged_meta=meta)[0]
        self.assertEqual([i["key"] for i in ok_items if i["code"] == CODE], [])


class FalsePositiveTests(unittest.TestCase):
    def test_basis_and_replacing_and_reference_and_title(self):
        preamble_doc = article(f"1. Căn cứ {A}, bãi bỏ {B}.")
        self.assertEqual(asked(preamble_doc), [f"d1k1|{B_ID}"])
        for sentence in (
            f"{B} thay thế {A}.",
            f"{A} được thay thế bằng {B}.",
            f"{A} hết hiệu lực, trừ trường hợp quy định tại {B}.",
            f"{TT} hướng dẫn thi hành {A} và {B} hết hiệu lực.",
            f"Theo quy định tại {B}, {A} hết hiệu lực.",
        ):
            with self.subTest(sentence):
                expected = [TT_ID] if TT in sentence else [A_ID]
                self.assertEqual(targets(sentence), expected)

    def test_second_number_after_a_title_is_asked_for_when_unclear(self):
        # B may belong to the title of C or end together with C: in doubt it is asked for, a reviewer can drop it.
        sentence = f"{C} hướng dẫn thi hành {A} và {B} hết hiệu lực."
        self.assertEqual(targets(sentence), [B_ID, C_ID])
        self.assertEqual(targets(f"{C} hướng dẫn thi hành các {A} và {B} hết hiệu lực."), [C_ID])

    def test_quotes_footnotes_phrases_and_own_text(self):
        text = article(
            f"1. Sửa đổi Điều 2 như sau: “Điều 2. {A} hết hiệu lực.\nBãi bỏ {B}.”",
            f"2. Bãi bỏ cụm từ “hồ sơ giấy” tại Điều 3 {A}.",
            "3. Nghị định này hết hiệu lực kể từ ngày 01 tháng 3 năm 2100.",
            f"4. Nghị định số 05/2099/NĐ-CP hết hiệu lực kể từ ngày 01 tháng 3 năm 2100.",
            f"5. Nội dung tham chiếu.[^1]",
        )
        self.assertEqual(asked(text, footnotes=(f"Bãi bỏ {A} và {B}.",)), [])

    def test_contract_and_license_with_theo(self):
        for sentence in (
            f"Hợp đồng lao động giao kết theo quy định tại {A} hết hiệu lực.",
            f"Giấy phép hoạt động cấp theo {B} hết hiệu lực sau 12 tháng.",
            f"Chứng chỉ hành nghề cấp theo quy định của {C} hết hiệu lực kể từ ngày 01/05/2099.",
        ):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [])

    def test_certificate_or_license_with_quy_dinh_tai_or_kem_theo(self):
        for sentence in (
            f"Chứng chỉ hành nghề quy định tại {A} hết hiệu lực sau 12 tháng.",
            f"Giấy phép ban hành kèm theo {B} hết hiệu lực kể từ ngày 01 tháng 5 năm 2099.",
        ):
            with self.subTest(sentence):
                self.assertEqual(targets(sentence), [])


class PositionAndTypeMatchTests(unittest.TestCase):
    def test_article_repeal_rejects_null_or_wrong_type_or_wrong_depth(self):
        sentence = f"Bãi bỏ Điều 3 {A}."
        for bad in (
            stored(A_ID, None),
            stored(A_ID, "d3", type_="amends"),
            stored(A_ID, "d3k1"),
            stored(A_ID, "d3", partial=True),
        ):
            with self.subTest(bad=bad):
                self.assertEqual(left(sentence, bad), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, "d3", type_="repeals")), [])
        self.assertEqual(left(sentence, stored(A_ID, "d3", type_="replaces")), [])

    def test_whole_doc_repeal_rejects_placed_or_amends(self):
        sentence = f"{A} hết hiệu lực."
        for bad in (stored(A_ID, "d3"), stored(A_ID, None, type_="amends"), stored(A_ID, None, partial=True)):
            with self.subTest(bad=bad):
                self.assertEqual(left(sentence, bad), [f"d1k1|{A_ID}"])
        self.assertEqual(left(sentence, stored(A_ID, None, type_="replaces")), [])

    def test_check_item_metadata_shape(self):
        [entry] = [i for i in run(article(f"1. Bãi bỏ {A}.")) if i["code"] == CODE]
        self.assertEqual(entry["kind"], "document")
        self.assertEqual(entry["severity"], "block")
        self.assertEqual(entry["key"], f"d1k1|{A_ID}")


if __name__ == "__main__":
    unittest.main()
