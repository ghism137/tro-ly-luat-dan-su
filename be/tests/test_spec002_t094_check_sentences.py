"""Independent check of T094 and of the second round of T093: sentences in which a text, or a place of it, ends
(spec 002 FR-016 ý 11 and 12). `expectedFailure` marks what the code does not do yet. Everything is made up."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tests.test_spec002_t094_sentences import DAY, _at, _items, _own, _second

_ENDS = f"hết hiệu lực kể từ ngày {DAY}"
_LATER = "được áp dụng đến hết năm 2101"
_OTHER = "Nghị định số 09/2098/NĐ-CP"


class _Asked(unittest.TestCase):
    def _each(self, cases: dict[str, list[str]]) -> None:
        """Each sentence as Khoản 2 of Điều 5 -> the days B4 must ask for."""
        self.assertEqual({sentence: _second(sentence) for sentence in cases},
                         {sentence: sorted(keys) for sentence, keys in cases.items()})


class PlaceLaterInTheSentenceTests(_Asked):
    def test_full_wording_and_semicolon_are_read(self):
        self._each({
            f"Nghị định này {_ENDS}, riêng khoản 1 Điều 5 Nghị định này {_LATER}.": ["valid_to", *_at("d5k1")],
            f"Nghị định này có hiệu lực từ ngày 01/5/2099; riêng khoản 1 Điều này {_LATER}.": _at("d5k1"),
        })

    # FR-016 ý 12: "khoản 1 Điều này" sau "riêng" là vị trí của chính văn bản; nay không hỏi gì.
    @unittest.expectedFailure
    def test_exception_to_the_first_day(self):
        self._each({f"Nghị định này có hiệu lực từ ngày 01/5/2099, riêng khoản 1 Điều này {_LATER}.": _at("d5k1")})

    # FR-016 ý 12: như trên, với "trong đó"; cùng câu viết "Điều 5 Nghị định này" thì bị chặn.
    @unittest.expectedFailure
    def test_part_named_after_trong_do(self):
        self._each({f"Nghị định này có hiệu lực từ ngày 01/5/2099, trong đó khoản 1 Điều này {_LATER}.": _at("d5k1")})

    # FR-016 ý 12: câu có hai ngày hết; nay chỉ hỏi `valid_to`, ngày hết muộn hơn của khoản 1 mất.
    @unittest.expectedFailure
    def test_later_end_of_one_clause(self):
        self._each({f"Nghị định này {_ENDS}, riêng khoản 1 Điều này {_LATER}.": ["valid_to", *_at("d5k1")]})

    # FR-016 ý 12: hai khoản với hai ngày hết trong một câu; nay chỉ hỏi khoản đầu.
    @unittest.expectedFailure
    def test_two_clauses_with_two_days(self):
        self._each({f"Khoản 1 Điều này có hiệu lực đến hết ngày {DAY}, khoản 3 Điều này {_LATER}.":
                    _at("d5k1", "d5k3")})


class TwoSubjectsTests(_Asked):
    def test_this_clause_before_another_text(self):
        self._each({f"Khoản này và {_OTHER} {_ENDS}.": _at("d5k2")})

    # FR-016 ý 12: khoản này hết cùng một Điều của văn bản khác; nay không hỏi gì.
    @unittest.expectedFailure
    def test_this_clause_and_an_article_of_another_text(self):
        self._each({f"Khoản này và Điều 3 {_OTHER} {_ENDS}.": _at("d5k2"),
                    f"Khoản 2 Điều này và Điều 3 Luật số 05/2090/QH15 {_ENDS}.": _at("d5k2")})

    # FR-016 ý 12: "khoản này" đứng sau văn bản khác; nay không hỏi gì.
    @unittest.expectedFailure
    def test_another_text_and_this_clause(self):
        self._each({f"{_OTHER} và khoản này {_ENDS}.": _at("d5k2")})

    # FR-016 ý 12: "khoản này" đứng sau một Điều của chính văn bản; nay chỉ hỏi d6.
    @unittest.expectedFailure
    def test_an_article_of_this_text_and_this_clause(self):
        self._each({f"Điều 6 Nghị định này và khoản này {_ENDS}.": _at("d5k2", "d6")})

    # FR-016 ý 12: "Điểm này và khoản này" là d5k1pa và d5k1; nay hỏi d5k1 và cả Điều 5.
    @unittest.expectedFailure
    def test_this_point_and_this_clause_do_not_end_the_article(self):
        self.assertNotIn(*_at("d5"), _own("1. Nội dung.", f"a) Điểm này và khoản này {_ENDS}."))


class LeadingWordsTests(_Asked):
    # FR-016 ý 12: ngoại lệ nói trước "khoản này", "Điều này"; nay không hỏi ngày hết.
    @unittest.expectedFailure
    def test_exception_said_before_this_clause(self):
        self._each({f"Trừ điểm a khoản này, khoản này {_ENDS}.": _at("d5k2"),
                    f"Trừ khoản 1, Điều này {_ENDS}.": _at("d5")})

    # FR-016 ý 12: Điều 1 chỉ được dẫn tới, Điều 3 mới hết hiệu lực; nay hỏi cả d1.
    @unittest.expectedFailure
    def test_article_cited_before_the_subject(self):
        self._each({f"Sau thời hạn quy định tại Điều 1, Điều 3 Nghị định này {_ENDS}.": _at("d3")})

    # FR-016 ý 12: câu nói cả Nghị định hết áp dụng; nay hỏi d1, không hỏi `valid_to`.
    @unittest.expectedFailure
    def test_article_cited_before_the_whole_text(self):
        self._each({f"Trong thời hạn quy định tại Điều 1, Nghị định này {_LATER}.": ["valid_to"]})

    # FR-016 ý 11, 12: Điều 1 là phần được trừ, Nghị định hết hiệu lực; nay hỏi ngày hết của d1, không hỏi `valid_to`.
    @unittest.expectedFailure
    def test_excepted_article_before_the_whole_text(self):
        self._each({f"Không kể Điều 1, Nghị định này {_ENDS}.": ["valid_to"]})

    # FR-016 ý 11: khoản 1 là phần được trừ; nay bị hỏi ngày hết như Điều 5.
    @unittest.expectedFailure
    def test_excepted_clause_is_not_asked_for_an_end(self):
        self._each({f"Trừ khoản 1 Điều 5, Điều 5 Nghị định này {_ENDS}.": _at("d5")})


class ListTests(_Asked):
    def test_full_wording_in_a_list(self):
        self.assertEqual(_own(f"1. Các khoản sau đây {_ENDS}:", "a) Khoản 2 Điều 6 Nghị định này."), _at("d6k2"))

    # FR-016 ý 12: dòng của danh sách viết "khoản 1 Điều này"; nay không hỏi gì.
    @unittest.expectedFailure
    def test_clause_of_this_article_in_a_list(self):
        self.assertEqual(_own(f"1. Các khoản sau đây {_ENDS}:", "a) Khoản 3 Điều này;", "b) Khoản 4 Điều này."),
                         _at("d5k3", "d5k4"))

    # FR-016 ý 12: dòng dẫn là "Khoản này:"; nay không hỏi gì, còn "Nghị định này:" thì có.
    @unittest.expectedFailure
    def test_this_clause_as_the_lead_of_a_list(self):
        lines = ("a) Có hiệu lực từ ngày 01/5/2099;", "b) Được áp dụng đến hết năm 2100.")
        self.assertEqual(_own("1. Nghị định này:", *lines), ["valid_to"])
        self.assertEqual(_own("1. Khoản này:", *lines), _at("d5k1"))


class NotAnEndTests(_Asked):
    # FR-016 ý 12: quyết định, bảo lãnh được nhắc tới mới là thứ hết hiệu lực; khoản này, Điều này thì không.
    @unittest.expectedFailure
    def test_end_of_something_this_clause_speaks_about(self):
        self._each({f"Khoản này không áp dụng đối với quyết định mẫu hết hiệu lực từ ngày {DAY}.": [],
                    f"Điều này quy định cách xử lý khi bảo lãnh mẫu hết hiệu lực từ ngày {DAY}.": []})

    # FR-016 ý 12: phiếu có thời hạn, Điều 1 chỉ nơi quy định phiếu; viết "theo Điều 1" thì đã không hỏi.
    @unittest.expectedFailure
    def test_validity_of_a_paper_described_in_an_article(self):
        self._each({f"Phiếu kết quả quy định tại Điều 1 Nghị định này có giá trị đến hết ngày {DAY}.": []})


class ExampleTests(unittest.TestCase):
    def test_sentence_after_an_example_on_the_same_line(self):
        self.assertEqual(_own(f"1. Ví dụ: Ông A nộp hồ sơ. Nghị định này {_ENDS}."), ["valid_to"])

    # FR-016 ý 12: ví dụ chỉ tính một câu; "Ví dụ:" đứng riêng một dòng thì nay bỏ cả dòng dưới.
    @unittest.expectedFailure
    def test_example_label_on_its_own_line(self):
        self.assertEqual(_own("1. Ví dụ:", f"Ông A nộp hồ sơ. Nghị định này {_ENDS}."), ["valid_to"])

    # FR-016 ý 12: câu nằm trong ví dụ thì không chặn; nay chỉ nhận "Ví dụ" sau dấu chấm câu.
    @unittest.expectedFailure
    def test_example_in_brackets(self):
        self.assertEqual(_items(f"1. Nội dung mẫu (ví dụ: Nghị định này {_ENDS})."), [])


if __name__ == "__main__":
    unittest.main()
