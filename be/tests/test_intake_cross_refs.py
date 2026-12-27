"""T060: citations -> `cross_refs` (spec 002 FR-032, research R21). Texts are made up."""

import os
import random
import time
import unittest
from unittest import mock

from jsonschema import Draft202012Validator

from intake.cross_refs import CrossRefs, cross_refs
from intake.schemas import load_schemas, registry
from intake.structure import parse_document
from tests.test_ingestion_v2_build import BuildCase, docx

OWN = "09_2030_ND-CP"
OTHER = "145_2020_ND-CP"
KNOWN = {OWN, OTHER, "45_2019_QH14"}
HEAD = """NGHỊ ĐỊNH
Chương I
QUY ĐỊNH CHUNG
"""
ARTICLES = "".join(f"""Điều {n}. Nội dung {n}
1. Khoản một.
2. Khoản hai:
a) Ý một;
b) Ý hai.
3. Khoản ba.
""" for n in range(1, 37))


def run(body, *, head="", genre="standard", known=KNOWN):
    """Citations of `body`, put as clause 1 of article 40 after 36 plain articles."""
    text = f"{HEAD}{head}{ARTICLES}Điều 40. Viện dẫn\n1. {body}\n2. Hết.\n"
    nodes = parse_document(text, genre).nodes
    found = cross_refs(text, text.index("Điều 40."), len(text), doc_id=OWN, nodes=nodes, known_doc_ids=known)
    for ref in found:
        assert text[ref["char_start"]:ref["char_end"]] == ref["van_ban"]
    return found


def targets(body, **kwargs):
    return [(r["doc_id"], r["locator"]) for r in run(body, **kwargs)]


class TableRows(unittest.TestCase):
    def test_here_is_taken_from_the_place_of_the_sentence(self):
        self.assertEqual(targets("Theo khoản 2 Điều này."), [(OWN, "d40k2")])
        self.assertEqual(targets("Theo điểm a khoản này."), [(OWN, None)])  # article 40 has no point a
        text = f"{HEAD}Điều 1. A\n1. Một.\n2. Gồm:\na) X;\nb) Theo điểm a khoản này.\n"
        got = cross_refs(text, 0, len(text), doc_id=OWN, nodes=parse_document(text).nodes, known_doc_ids=KNOWN)
        self.assertEqual([r["locator"] for r in got], ["d1k2pa"])  # from the sentence, not from the chunk start

    def test_this_document(self):
        self.assertEqual(targets("Theo Điều 36 của Bộ luật này."), [(OWN, "d36")])
        self.assertEqual(targets("Theo Điều 5 Nghị định này."), [(OWN, "d5")])
        self.assertEqual(run("Theo Điều 5 Nghị định này.")[0]["van_ban"], "Điều 5 Nghị định này")

    def test_other_document_by_number(self):
        for body in ("khoản 1 Điều 10 Nghị định số 145/2020/NĐ-CP", "khoản 1 Điều 10 của Nghị định 145/2020/NĐ-CP",
                     "khoản 1, Điều 10 Nghị định số: 145/2020/NĐ-CP"):
            self.assertEqual(targets(f"Theo {body}."), [(OTHER, "d10k1")], body)
        self.assertEqual(targets("Theo Điều 3 Nghị định số 1/2021/NĐ-CP."), [(None, "d3")])
        self.assertEqual(targets("Theo Điều 3 Luật Việc làm số 38/2013/QH13."), [(None, "d3")])
        self.assertEqual(targets("Theo Nghị định số 145/2020/NĐ-CP."), [(OTHER, None)])
        self.assertEqual(targets(f"Theo Điều 99 Nghị định số 09/2030/NĐ-CP."), [(OWN, None)])

    def test_list_gives_one_entry_each(self):
        got = run("Theo các điều 5, 6 và 7 của Luật này.")
        self.assertEqual([(r["doc_id"], r["locator"]) for r in got], [(OWN, "d5"), (OWN, "d6"), (OWN, "d7")])
        self.assertEqual({r["van_ban"] for r in got}, {"các điều 5, 6 và 7 của Luật này"})

    def test_points_and_clauses_of_one_article(self):
        self.assertEqual(targets("Theo điểm a, điểm b khoản 2 và khoản 3 Điều 10 Nghị định này."),
                         [(OWN, "d10k2pa"), (OWN, "d10k2pb"), (OWN, "d10k3")])
        self.assertEqual(targets("Theo các điểm a, b khoản 2 Điều 10 và khoản 3 Điều 11 Nghị định này."),
                         [(OWN, "d10k2pa"), (OWN, "d10k2pb"), (OWN, "d11k3")])

    def test_and_does_not_hand_a_clause_to_the_next_article(self):
        self.assertEqual(targets("Theo khoản 2 và Điều 8 Nghị định này."), [(OWN, None), (OWN, "d8")])
        self.assertEqual(targets("Theo khoản 2 Điều này và Điều 8 Nghị định số 145/2020/NĐ-CP."),
                         [(OWN, "d40k2"), (OTHER, "d8")])

    def test_range_is_one_entry_without_locator(self):
        got = run("Thực hiện từ Điều 5 đến Điều 8 Nghị định này.")
        self.assertEqual([(r["van_ban"], r["doc_id"], r["locator"]) for r in got],
                         [("từ Điều 5 đến Điều 8 Nghị định này", OWN, None)])
        for body in ("khoản 1 đến khoản 3 Điều 5 Nghị định này", "các khoản 1 đến 3 Điều 5 Nghị định này",
                     "từ khoản 1 Điều 5 đến khoản 3 Điều 7 Nghị định này"):
            self.assertEqual(targets(f"Theo {body}."), [(OWN, None)], body)
        self.assertEqual(targets("Theo Điều 3, từ Điều 5 đến Điều 8 Nghị định này."), [(OWN, "d3"), (OWN, None)])

    def test_name_only(self):
        got = run("Theo quy định của Bộ luật Lao động.")
        self.assertEqual([(r["van_ban"], r["doc_id"], r["locator"]) for r in got], [("Bộ luật Lao động", None, None)])
        self.assertEqual(targets("Theo khoản 2 Điều 176 Bộ luật Dân sự năm 1995."), [(None, "d176k2")])
        self.assertEqual(run("Theo Luật Hôn nhân và gia đình, người vợ.")[0]["van_ban"], "Luật Hôn nhân và gia đình")

    def test_name_with_number_elsewhere_in_the_text(self):
        head = "Căn cứ Bộ luật Lao động số 45/2019/QH14;\n"
        self.assertEqual(targets("Theo Điều 3 Bộ luật Lao động.", head=head), [("45_2019_QH14", "d3")])
        self.assertEqual(targets("Theo Bộ luật Lao động năm 2012.", head=head), [(None, None)])
        self.assertEqual(targets("Bộ luật Lao động quy định việc đó.", head=head), [("45_2019_QH14", None)])
        self.assertEqual(targets("Theo Luật Đầu tư công.", head="Căn cứ Luật Đầu tư số 45/2019/QH14;\n"), [(None, None)])
        two = head + "Căn cứ Bộ luật Lao động số 10/2012/QH13;\n"
        self.assertEqual(targets("Theo Bộ luật Lao động.", head=two), [(None, None)])

    def test_number_of_an_amending_law_is_not_given_to_the_amended_one(self):
        head = "Căn cứ Luật sửa đổi, bổ sung một số điều của Bộ luật Lao động số 45/2019/QH14;\n"
        self.assertEqual(targets("Theo Bộ luật Lao động.", head=head), [(None, None)])
        self.assertEqual(targets("Theo Luật sửa đổi, bổ sung một số điều của Bộ luật Lao động số 45/2019/QH14."),
                         [("45_2019_QH14", None)])

    def test_number_after_another_law_is_not_given_to_the_first(self):
        self.assertEqual(targets("Theo Luật Việc làm và Luật Đất đai số 45/2019/QH14."),
                         [(None, None), ("45_2019_QH14", None)])

    def test_law_in_general_is_not_recorded(self):
        for body in ("Theo quy định của pháp luật.", "Theo pháp luật Lao động.", "Luật sư tham gia.",
                     "Theo Nghị định của Chính phủ.", "Theo Điều này, khoản này và Nghị định này."):
            self.assertEqual(run(body), [], body)


class HardPlaces(unittest.TestCase):
    def test_no_document_named_is_null(self):
        self.assertEqual(targets("Quy định tại Điều 5."), [(None, None)])
        self.assertEqual(targets("Quy định tại khoản 2."), [(None, None)])
        self.assertEqual(targets("Theo Điều 5 Thông tư đó."), [(None, None)])

    def test_unknown_locator_of_this_document_is_null(self):
        self.assertEqual(targets("Theo Điều 99 Nghị định này."), [(OWN, None)])
        self.assertEqual(targets("Theo khoản 9 Điều này."), [(OWN, None)])

    def test_labels_are_not_citations(self):
        text = f"{HEAD}Điều 1. Sửa đổi khoản 2 Điều 1 Nghị định này\n1. Một.\n2. Hai.\n"
        got = cross_refs(text, 0, len(text), doc_id=OWN, nodes=parse_document(text).nodes, known_doc_ids=KNOWN)
        self.assertEqual([r["van_ban"] for r in got], ["khoản 2 Điều 1 Nghị định này"])
        self.assertEqual(targets("Theo khoản 1;\n2. Điều 3 Nghị định này."), [(None, None), (OWN, "d3")])

    def test_headings_of_quoted_units_are_not_citations(self):
        self.assertEqual(run("Sửa đổi như sau:\n“Điều 5. Tên mới\n1. Nội dung.”", genre="amending"), [])
        self.assertEqual(targets("Quy định tại\nĐiều 5 Nghị định này."), [(OWN, "d5")])

    def test_number_broken_after_a_hyphen(self):
        for number in ("145/2020/NĐ- CP", "145/2020/NĐ-\nCP", "145/2020/NĐ-[^1] CP"):
            self.assertEqual(targets(f"Theo khoản 7 Điều 11 Nghị định số {number}."), [(OTHER, "d11k7")], number)
        head = "Căn cứ Bộ luật Lao động số 45/2019/ QH14;\n"
        self.assertEqual(targets("Theo Điều 3 Bộ luật Lao động.", head=head), [("45_2019_QH14", "d3")])

    def test_words_after_a_number_are_not_part_of_it(self):
        for tail in (" - Bộ Nội vụ", "- Bộ Nội vụ", " - UBND tỉnh", "- Đề án", "\nBộ Nội vụ"):
            got = run(f"Theo Nghị định số 145/2020/NĐ-CP{tail}.")
            self.assertEqual([(r["van_ban"], r["doc_id"]) for r in got], [("Nghị định số 145/2020/NĐ-CP", OTHER)], tail)

    def test_the_document_naming_itself_is_not_a_citation(self):
        for body in ("Kèm theo Nghị định số 09/2030/NĐ-CP.", "Nghị định số 09/2030/NĐ- CP quy định."):
            self.assertEqual(run(body), [], body)
        head = "Luật Mẫu số 09/2030/NĐ-CP;\n"
        self.assertEqual(run("Theo Luật Mẫu.", head=head), [])
        self.assertEqual(targets("Theo Điều 99 của Luật này."), [(OWN, None)])
        self.assertEqual(targets("Theo Điều 5 Nghị định số 09/2030/NĐ-CP."), [(OWN, "d5")])
        self.assertEqual(targets("Theo Nghị định số 145/2020/NĐ-CP."), [(OTHER, None)])

    def test_article_labels_of_a_form(self):
        for label in ("Điều 1: Ông, bà", "Điều 1. Ông, bà", "Điều 2: …", "Điều 3. ......"):
            text = f"{HEAD}Điều 1. A\nNội dung.\nPHỤ LỤC I\nMẪU\nQUYẾT ĐỊNH\n{label}\n"
            got = cross_refs(text, 0, len(text), doc_id=OWN, nodes=parse_document(text).nodes, known_doc_ids=KNOWN)
            self.assertEqual(got, [], label)

    def test_a_wrapped_line_is_still_a_citation(self):
        self.assertEqual(targets("Theo quy định tại\nĐiều 5 của Luật này."), [(OWN, "d5")])
        self.assertEqual(targets("Theo quy định tại\nĐiều 5: trường hợp khác."), [(None, None)])
        self.assertEqual(targets("Theo quy định tại\nĐiều 5.\nNgười lao động được nghỉ."), [(None, None)])

    def test_other_ways_to_write_a_range(self):
        for body in ("các điều từ 5 đến 8", "từ Điều 5 đến hết Điều 8", "Điều 5 đến hết Điều 8"):
            self.assertEqual(targets(f"Theo {body} Nghị định này."), [(OWN, None)], body)

    def test_amounts_and_places_are_not_citations(self):
        for body in ("Một khoản 2.000.000 đồng.", "Trả một khoản 5 triệu.", "Tại địa điểm y tế.", "Đủ điều kiện."):
            self.assertEqual(run(body), [], body)
        self.assertEqual(targets("Theo Điều 5, 10 ngày sau."), [(None, None)])

    def test_marks_and_line_breaks_inside_a_phrase(self):
        got = run("Theo khoản 1[^2] Điều\n10 Nghị định số[^3] 145/2020/NĐ-CP.")
        self.assertEqual([(r["doc_id"], r["locator"]) for r in got], [(OTHER, "d10k1")])
        self.assertIn("[^2] Điều\n10", got[0]["van_ban"])

    def test_suffixed_numbers_and_capitals(self):
        self.assertEqual(targets("Theo Điểm đ Khoản 1a Điều 12đ Nghị định số 145/2020/NĐ-CP."), [(OTHER, "d12ddk1apdd")])

    def test_quoted_text_of_an_amending_document(self):
        body = "Sửa đổi như sau: “Theo khoản 2 Điều này, Điều 5 Nghị định này và Điều 6 Nghị định số 145/2020/NĐ-CP.”"
        self.assertEqual(targets(body, genre="amending"), [(None, None), (None, "d5"), (OTHER, "d6")])
        head = "Căn cứ Bộ luật Lao động số 45/2019/QH14;\n"
        self.assertEqual(targets("Như sau: “Theo Bộ luật Lao động.”", head=head, genre="amending"), [(None, None)])

    def test_here_outside_any_article(self):
        text = f"{HEAD}Điều 1. A\nNội dung.\nPHỤ LỤC I\nMẪU\nTheo khoản 1 Điều này.\n"
        got = cross_refs(text, 0, len(text), doc_id=OWN, nodes=parse_document(text).nodes, known_doc_ids=KNOWN)
        self.assertEqual([(r["doc_id"], r["locator"]) for r in got], [(None, None)])


class Contract(unittest.TestCase):
    BODY = ("Theo các điều 5, 6 của Luật này, điểm đ khoản 1 Điều 7 Nghị định số 145/2020/NĐ-CP, từ Điều 1 đến "
            "Điều 3 và Bộ luật Dân sự.")

    def test_entries_match_legal_ref(self):
        ref = {"$ref": load_schemas()["common.schema.json"]["$id"] + "#/$defs/legal_ref"}
        found = run(self.BODY)
        self.assertGreater(len(found), 3)
        for item in found:
            self.assertEqual(set(item), {"van_ban", "doc_id", "locator", "char_start", "char_end"})
            Draft202012Validator(ref, registry=registry()).validate(item)
        self.assertEqual([r["char_start"] for r in found], sorted(r["char_start"] for r in found))

    def test_between_splits_without_loss_or_repeat(self):
        text = f"{HEAD}{ARTICLES}Điều 40. V\n" + "Theo Điều 5 Nghị định này.\n" * 3
        refs = CrossRefs(text, doc_id=OWN, nodes=parse_document(text).nodes, known_doc_ids=KNOWN)
        cut = text.index("Theo", text.index("Theo") + 1)
        self.assertEqual(refs.between(0, cut) + refs.between(cut, len(text)), refs.between(0, len(text)))
        self.assertEqual((len(refs.between(0, cut)), len(refs.between(cut, len(text)))), (1, 2))

    def test_long_document_is_fast(self):
        body = "1. Theo khoản 2 Điều này, điểm a khoản 2 Điều 1 Nghị định này và Bộ luật Lao động.\n"
        text = HEAD + "".join(f"Điều {n}. T\n{body}2. Hai.\n" for n in range(1, 1501))
        nodes = parse_document(text).nodes
        started = time.perf_counter()
        refs = CrossRefs(text, doc_id=OWN, nodes=nodes, known_doc_ids=KNOWN)
        total = sum(len(refs.between(n["char_start"], n["char_end"])) for n in nodes if n["level"] == "dieu")
        self.assertEqual(total, 4500)
        self.assertLess(time.perf_counter() - started, 5)

    def test_random_text_keeps_positions(self):
        words = ["Điều", "khoản", "điểm", "các", "từ", "đến", "và", ",", "này", "của", "Luật", "Bộ luật", "Nghị định",
                 "số", "145/2020/NĐ-CP", "5", "12đ", "a", "đ", "Lao động", ".", ";", "\n", "“", "”", "[^1]", "1.", "a)"]
        rng = random.Random(60)
        for _ in range(400):
            text = " ".join(rng.choice(words) for _ in range(rng.randint(1, 60)))
            text = f"Điều 1. T\n{text}\n"
            nodes = parse_document(text).nodes
            found = cross_refs(text, 0, len(text), doc_id=OWN, nodes=nodes, known_doc_ids=KNOWN)
            self.assertEqual(found, cross_refs(text, 0, len(text), doc_id=OWN, nodes=nodes, known_doc_ids=KNOWN))
            self.assertEqual([r["char_start"] for r in found], sorted(r["char_start"] for r in found))
            for ref in found:
                self.assertEqual(text[ref["char_start"]:ref["char_end"]], ref["van_ban"])
                self.assertIn(ref["doc_id"], KNOWN | {None})


class BuildWiring(BuildCase):
    """FR-032 in the chunks of `v2_build`."""

    def test_chunks_carry_targets_of_the_whole_manifest(self):
        main = docx("Điều 1. Phạm vi mẫu",
                    "Thực hiện theo Điều 1 Nghị định số 02/2099/NĐ-CP và Điều 2 Nghị định này.",
                    "Điều 2. Đối tượng mẫu", "Đối tượng mẫu do nhóm tự đặt ra để kiểm thử việc viện dẫn.")
        appendix = self.appendix(lines=("PHỤ LỤC I", "DANH MỤC MẪU",
                                        "Mục thử do nhóm tự đặt ra, lập theo Điều 2 Nghị định này để đủ chữ cho việc kiểm.",
                                        "Mục thử thứ hai cũng do nhóm tự đặt ra để đủ chữ cho việc kiểm dạng file."))
        result = self.build(self.add(data=main), self.add("02_2099_ND-CP"), appendix)
        self.assertEqual(result.blocked, [])
        by = {c["chunk_id"]: c for c in result.chunks}
        self.assertEqual([(r["doc_id"], r["locator"]) for r in by["01_2099_ND-CP#d1"]["cross_refs"]],
                         [("02_2099_ND-CP", "d1"), ("01_2099_ND-CP", "d2")])
        self.assertEqual(by["01_2099_ND-CP#d2"]["cross_refs"], [])
        # The appendix file cites as its parent; its own tree has no article, so no position is claimed.
        self.assertEqual([(r["doc_id"], r["locator"]) for r in by["01_2099_ND-CP#pl01"]["cross_refs"]],
                         [("01_2099_ND-CP", None)])

    def test_a_citation_is_in_one_piece_of_a_split_clause(self):
        sentence = "Thực hiện theo Điều 1 Nghị định này về quy tắc mẫu do nhóm tự đặt ra."
        record = self.add(data=docx("Điều 1. Phạm vi mẫu", "Quy tắc mẫu do nhóm tự đặt ra.",
                                    "Điều 2. Đối tượng mẫu", "1. " + " ".join([sentence] * 6)))
        with mock.patch.dict(os.environ, {"CHUNK_MAX_CHARS": "150", "CHUNK_MIN_CHARS": "20",
                                          "CHUNK_SOLID_MAX_CHARS": "150"}):
            chunks = self.build(record).chunks
        self.assertGreater(len([c for c in chunks if "~" in c["chunk_id"]]), 1)
        starts = [r["char_start"] for c in chunks for r in c["cross_refs"]]
        self.assertEqual((len(starts), len(set(starts))), (6, 6))


if __name__ == "__main__":
    unittest.main()
