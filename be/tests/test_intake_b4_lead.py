"""B4: the other document's number from an article title or a lead-in (spec 002 FR-016 (a))."""

import unittest

from intake.structure import parse_document
from tests.fixtures_b4 import inputs, row, structure
from tests.fixtures_b4_relations import LAW_A, NUM_A, ORIGIN, ORIGIN_NUMBER, OWN, OWN_FROM, line, run

OTHER = "Luật số 77/2090/QH20"
REPEAL = "Bãi bỏ khoản 3 Điều 6."
TITLE = f"Điều 1. Sửa đổi, bổ sung một số điều của Luật số {ORIGIN_NUMBER}"
TARGET_TITLE = f"Điều 2. Sửa đổi một số điều của {OTHER}"


def law(*lines: str) -> str:
    return "\n".join(["LUẬT MẪU", *lines])


BODY = law(TITLE, "1. Sửa đổi khoản 2 Điều 5.", f"2. {REPEAL}")
# The same repeal as another file already recorded it: the sentence asks for nothing more (FR-016 item 7), so only
# the line under test is judged.
RECORDED = tuple({"type": "repeals", "source_doc_id": OWN, "target_doc_id": target, "target_locator": "d6k3",
                  "provenance": {"evidence_file": "ghi-truoc.docx"}} for target in (ORIGIN, "77_2090_QH20"))


def check(text=BODY, quote=REPEAL, source_locator="d1k2", target=ORIGIN):
    parsed = parse_document(text, "amending")
    number = ORIGIN_NUMBER if target == ORIGIN else NUM_A
    ready = inputs(text=text, structure=structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges),
                   catalog_rows=(row(), row(id="LD-02", official_number=number, doc_id=target)),
                   approved_relations=RECORDED)
    one = line("repeals", OWN, target, "d6k3", "2099-05-01", quote, source_locator=source_locator)
    return run(ready, one, meta=OWN_FROM)


def passed(**kwargs) -> bool:
    items, relations = check(**kwargs)
    if relations:
        return True
    assert [i["code"] for i in items] == ["value_mismatch"], items
    return False


class LeadTests(unittest.TestCase):
    def test_number_of_the_article_title(self):
        self.assertTrue(passed())
        self.assertTrue(passed(source_locator="d1"))

    def test_number_of_a_lead_in_of_the_article(self):
        text = law("Điều 1. Sửa đổi một số luật", f"Sửa đổi Luật số {ORIGIN_NUMBER} như sau:", f"1. {REPEAL}")
        self.assertTrue(passed(text=text, source_locator="d1k1"))

    def test_the_nearest_level_with_a_number_decides(self):
        near = law(TARGET_TITLE, f"1. Sửa đổi Luật số {ORIGIN_NUMBER} như sau:", f"a) {REPEAL}")
        self.assertTrue(passed(text=near, source_locator="d2k1pa"))
        far = law(TITLE.replace("Điều 1", "Điều 2"), f"1. Sửa đổi {OTHER} như sau:", f"a) {REPEAL}")
        self.assertFalse(passed(text=far, source_locator="d2k1pa"))

    def test_title_names_another_document(self):
        self.assertFalse(passed(target=LAW_A))

    def test_no_number_anywhere(self):
        self.assertFalse(passed(text=law("Điều 1. Sửa đổi", f"1. {REPEAL}"), source_locator="d1k1"))

    def test_number_inside_quoted_text_does_not_count(self):
        for quoted in (f"“Luật số {ORIGIN_NUMBER}”", f'"Luật số {ORIGIN_NUMBER}"'):
            text = law(f"Điều 1. Sửa đổi cụm từ {quoted}", f"1. {REPEAL}")
            self.assertFalse(passed(text=text, source_locator="d1k1"), quoted)

    def test_a_lonely_quotation_mark(self):
        text = law(TITLE, "1. Thêm cụm từ “A tại khoản 2.", f"2. {REPEAL}")
        self.assertFalse(passed(text=text))

    def test_quote_that_names_a_number_is_judged_on_its_own(self):
        quote = f"Bãi bỏ khoản 3 Điều 6 của {OTHER}."
        self.assertFalse(passed(text=law(TITLE, f"1. {quote}"), quote=quote, source_locator="d1k1"))

    def test_every_place_must_agree(self):
        same = law(TITLE, f"1. {REPEAL}", f"2. {REPEAL}")
        self.assertTrue(passed(text=same, source_locator="d1"))
        self.assertFalse(passed(text=same, source_locator="d1k1"))
        differ = law(TITLE, f"1. {REPEAL}", TARGET_TITLE, f"1. {REPEAL}")
        self.assertFalse(passed(text=differ, source_locator=None))

    def test_source_locator_must_hold_the_quote(self):
        self.assertFalse(passed(source_locator="d1k1"))

    def test_quote_outside_an_article(self):
        text = law(REPEAL, f"Căn cứ Luật số {ORIGIN_NUMBER};", "Điều 1. Phạm vi", "Nội dung.")
        self.assertFalse(passed(text=text, source_locator=None))

    def test_quote_of_a_footnote(self):
        ready = inputs(text=law(TITLE, "1. Khoản khác."), structure=structure(footnotes=[
            {"marker": "[^1]", "text": REPEAL}]), catalog_rows=(row(), row(id="LD-02", official_number=ORIGIN_NUMBER,
                                                                         doc_id=ORIGIN)))
        items, relations = run(ready, line("repeals", OWN, ORIGIN, "d6k3", "2099-05-01", REPEAL), meta=OWN_FROM)
        self.assertEqual(relations, [], items)

    def test_only_for_the_document_under_review_as_source(self):
        text = BODY
        parsed = parse_document(text, "amending")
        ready = inputs(text=text, structure=structure(nodes=parsed.nodes))
        items, relations = run(ready, line("repeals", LAW_A, OWN, "d1", "2099-05-01", REPEAL), meta=OWN_FROM)
        self.assertEqual(relations, [], items)


if __name__ == "__main__":
    unittest.main()
