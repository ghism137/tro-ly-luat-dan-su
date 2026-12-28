"""B4: footnote marks in the name of a Chương or Mục (spec 002 FR-016, data-model §4)."""

import unittest

from intake.b4_headings import renames_only
from tests.fixtures_b4_relations import LAW_A, LAW_B, NUM_A, NUM_B, ORIGIN, line, run, vbhn_inputs

CODE = "amendment_without_relation"
CITE = f"theo quy định tại khoản 1 Điều 2 của Luật số {NUM_A}, có hiệu lực kể từ ngày 01 tháng 01 năm 2096."
RENAME = f"Tên Chương này được sửa đổi {CITE}"
WHOLE = f"Chương này được bổ sung {CITE}"


def body(chapter="", section="", article="") -> str:
    return "\n".join([
        "VĂN BẢN HỢP NHẤT", f"Chương I{chapter}", "QUY ĐỊNH CHUNG", f"Mục 1{section}", "TÊN MỤC MỘT",
        f"Điều 1. Phạm vi{article}", "Nội dung một.", "Điều 2. Đối tượng", "Nội dung hai.", "Mục 2", "TÊN MỤC HAI",
        "Điều 3. Nguyên tắc", "Nội dung ba.", "Chương II", "KHÁC", "Điều 4. Khác", "Nội dung bốn."])


def check(note, locators=(), text=None, **changes):
    ready = vbhn_inputs(text or body("[^1]"), {"1": note})
    lines = [line(locator=place, evidence=note, **changes) for place in locators]
    return run(ready, *lines)


def missing(*args, **kwargs) -> list[str]:
    return sorted(i["key"].split("#")[-1] for i in check(*args, **kwargs)[0] if i["code"] == CODE)


class RenameTests(unittest.TestCase):
    def test_which_notes_only_rename(self):
        for note in (RENAME, f"Tên của Mục này được sửa đổi, bổ sung {CITE}",
                     f"Cụm từ “A” tại tên Chương này được thay thế {CITE}",
                     f"Cụm từ “A” được thay thế bằng cụm từ “B” tại tên Mục này theo Luật số {NUM_A}.",
                     f"{RENAME[:-1]}; được sửa đổi theo Luật số {NUM_B}."):
            self.assertTrue(renames_only(note), note)
        for note in (WHOLE, f"Mục này được bãi bỏ {CITE}", f"Cụm từ “A” được thay thế {CITE}",
                     f"Tên Chương này và khoản 1 Điều 1 được sửa đổi {CITE}",
                     f"{RENAME[:-1]}; Chương này được bổ sung theo Luật số {NUM_B}.", "Chú thích khác."):
            self.assertFalse(renames_only(note), note)

    def test_first_article_only_and_partial(self):
        self.assertEqual(missing(RENAME), ["d1"])
        for place in ("d2", "d1k1"):
            self.assertEqual(missing(RENAME, [place]), ["d1"], place)
        items, [relation] = check(RENAME, ["d1"])
        self.assertIs(relation["partial"], True)
        self.assertEqual(missing(RENAME, ["d1"]), [])

    def test_partial_only_for_that_relation(self):
        _, relations = check(RENAME, ["d1", "d2"])
        self.assertEqual({r["target_locator"]: r.get("partial") for r in relations}, {"d1": True, "d2": None})

    def test_no_partial_when_the_article_itself_is_changed_too(self):
        amended = f"Điều này được sửa đổi {CITE}"
        ready = vbhn_inputs(body("[^1]", article="[^2]"), {"1": RENAME, "2": amended})
        [relation] = run(ready, line(locator="d1", evidence=RENAME))[1]
        self.assertNotIn("partial", relation)

    def test_name_of_a_section(self):
        note = RENAME.replace("Chương", "Mục")
        text = body(section="[^1]")
        self.assertEqual(missing(note, text=text), ["d1"])
        self.assertEqual(missing(note, ["d1"], text=text), [])


class WholeTests(unittest.TestCase):
    def test_every_article_of_the_chapter(self):
        self.assertEqual(missing(WHOLE), ["d1", "d2", "d3"])
        self.assertEqual(missing(WHOLE, ["d1", "d3"]), ["d2"])
        self.assertEqual(missing(WHOLE, ["d1", "d2", "d3"]), [])
        self.assertEqual(missing(WHOLE, [None]), ["d1", "d2", "d3"])  # FR-017: the place is unknown, not "all"
        _, relations = check(WHOLE, ["d1"])
        self.assertNotIn("partial", relations[0])

    def test_a_part_of_an_article_does_not_cover_it(self):
        self.assertEqual(missing(WHOLE, ["d1k1", "d2", "d3"]), ["d1"])

    def test_a_section_ends_at_the_next_section(self):
        note = WHOLE.replace("Chương", "Mục")
        text = body(section="[^1]")
        self.assertEqual(missing(note, text=text), ["d1", "d2"])
        self.assertEqual(missing(note, ["d1", "d2"], text=text), [])

    def test_a_note_that_cannot_be_told_apart_is_the_whole(self):
        self.assertEqual(missing(f"Nội dung này được sửa đổi {CITE}"), ["d1", "d2", "d3"])

    def test_the_source_counts(self):
        ready = vbhn_inputs(body("[^1]"), {"1": RENAME})
        items = run(ready, line(source=LAW_B, locator="d1", evidence=RENAME.replace(NUM_A, NUM_B)))[0]
        self.assertIn(f"amends|{LAW_A}#|{ORIGIN}#d1", [i["key"] for i in items if i["code"] == CODE])


if __name__ == "__main__":
    unittest.main()
