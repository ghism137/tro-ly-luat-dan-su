"""T078: the wordings that mean "ngưng" (spec 002 FR-016 ý 9). All data is made up."""

import unittest

from tests import fixtures_b4 as f

VERBS = ("ngưng", "ngừng", "đình chỉ", "tạm ngưng", "tạm ngừng", "tạm đình chỉ")
NOUNS = ("hiệu lực", "thi hành", "áp dụng")


def warned(sentence: str) -> bool:
    result = f.report(text=f"{f.TEXT}\n{sentence}")
    return any(i["code"] == "checklist" and i["key"] == "suspends" for i in result["items"])


def printed(status: str) -> list[tuple]:
    html = f"<html><body><p>Tình trạng hiệu lực: {status}</p></body></html>"
    result = f.report(snapshots={"05_2099_ND-CP__thu__nguon.html": html})
    return [(i["key"], i["severity"]) for i in result["items"] if i["code"] == "suspension"]


class WordingTests(unittest.TestCase):
    def test_every_verb_with_and_without_viec(self):
        for verb in VERBS:
            for link in (" ", " việc "):
                for noun in NOUNS:
                    sentence = f"{verb.capitalize()}{link}{noun} quy định tại Điều 5 của văn bản thử."
                    with self.subTest(sentence):
                        self.assertTrue(warned(sentence))

    def test_court_and_labour_procedure_is_not_a_suspension(self):
        for sentence in ("Tòa án đình chỉ thi hành án.", "Cơ quan thi hành án tạm đình chỉ thi hành án.",
                         "Tòa án đình chỉ vụ án.", "Người sử dụng lao động tạm đình chỉ công việc của người đó.",
                         "Tạm đình chỉ việc thi hành án.", "Đình chỉ thi hành bản án đã tuyên.",
                         "Người sử dụng lao động ngừng áp dụng biện pháp thử.",
                         "Cán bộ bị tạm đình chỉ thi hành công vụ.", "Người lao động ngừng việc."):
            with self.subTest(sentence):
                self.assertFalse(warned(sentence))

    def test_a_precedent_is_a_text(self):
        self.assertTrue(warned("Tạm ngừng áp dụng án lệ thử."))
        self.assertTrue(warned("Nghị quyết thử bị đình chỉ thi hành."))

    def test_a_saved_page_printing_them(self):
        for status in ("Ngừng hiệu lực", "Đình chỉ hiệu lực", "Tạm ngưng hiệu lực một phần",
                       "Tạm ngừng hiệu lực toàn bộ", "Tạm đình chỉ thi hành", "Đình chỉ việc áp dụng"):
            with self.subTest(status):
                self.assertEqual(printed(status), [("status", "block")])

    def test_a_page_printing_something_else(self):
        for status in ("Còn hiệu lực", "Đình chỉ thi hành án", "Đình chỉ"):
            with self.subTest(status):
                self.assertEqual(printed(status), [])


if __name__ == "__main__":
    unittest.main()
