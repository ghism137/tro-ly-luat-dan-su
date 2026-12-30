"""Clauses that only change other laws (spec 002 T075, FR-037, research R12). Texts and numbers are made up."""

import json
import unittest
from datetime import date

from ingestion import v2_report
from ingestion.v2_split import Options
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _NEW = "05_2099_ND-CP", "09_2099_ND-CP"  # the text with the clauses; the text that replaces the old ones
_A, _B, _HIST = "01_2098_ND-CP", "02_2098_ND-CP", "03_2098_ND-CP"
_VBHN = "04_VBHN-ABC"
_NA, _NB, _NHIST = "01/2098/NĐ-CP", "02/2098/NĐ-CP", "03/2098/NĐ-CP"
_BASE = "2099-03-01"
_TEXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LEAD = "Điều 1. Sửa đổi, bổ sung các nghị định có liên quan"
_FIRST = f"1. Sửa đổi, bổ sung một số điều của Nghị định số {_NA}:"
_QUOTED = ("a) Sửa đổi, bổ sung Điều 5 như sau:", "“Điều 5. Nội dung mẫu",
           "Người thử phải làm việc mẫu trong trường hợp giả lập.”", "b) Bãi bỏ khoản 2 Điều 6.")
_SECOND = f"2. Bãi bỏ Điều 7 của Nghị định số {_NB}."
_TAIL = ("Điều 2. Điều khoản mẫu", _TEXT)
_LINES = (_LEAD, _FIRST, *_QUOTED, _SECOND, *_TAIL)


def linked(source_locator="d1k1", target=_A, relation_id="1" * 16, **changes):
    changes = {"source_doc_id": _DOC, "target_locator": "d5", "effective_from": _BASE, **changes}
    return fm.relation(relation_id, source_locator=source_locator, target_doc_id=target, **changes)


def ended(target=_A, day="2099-07-01", relation_id="a" * 16, **changes):
    changes = {"type": "replaces", "source_doc_id": _NEW, "target_locator": None, "effective_from": day, **changes}
    return fm.relation(relation_id, target_doc_id=target, **changes)


_SECOND_LINK = linked("d1k2", _B, "2" * 16, type="repeals", target_locator="d7")


class Case(BuildCase):
    def doc(self, *lines, doc_id=_DOC, **changes):
        return self.add(doc_id, docx(*(lines or _LINES)), **changes)

    def vbhn(self, *lines):
        return self.doc(*lines, doc_id=_VBHN, is_consolidated=True, consolidates=_DOC, consolidated_through=[_NEW],
                        doc_type="vbhn")

    def run_on(self, *lines, relations=(), **changes):
        return self.build(self.doc(*lines, **changes), relations=list(relations))

    def ends(self, result, doc_id=_DOC):
        """{locator: valid_to}. An article with one clause and no date of its own is one chunk, `d1`."""
        return {c["chunk_id"].split("#")[1]: c["valid_to"] for c in result.chunks if c["doc_id"] == doc_id}

    def first(self, result, doc_id=_DOC):
        """`valid_to` of the first chunk: the one that holds clause 1 of article 1."""
        return next(c["valid_to"] for c in result.chunks if c["doc_id"] == doc_id)

    def expired(self, result):
        return [(e["doc_id"], e["locator"], e["valid_to"]) for e in result.amending_expired]

    def reasons(self, result):
        return {(e["doc_id"], e["locator"]): e["reason"] for e in result.amending_unresolved}

    def assert_kept(self, result, reason, locator="d1k1"):
        """No chunk has a last day, nothing is reported as expired, and `locator` is listed with `reason`."""
        self.assertEqual(result.blocked, [])
        self.assertEqual(set(self.ends(result).values()), {None})
        self.assertEqual(result.amending_expired, [])
        self.assertIn(reason, self.reasons(result).get((_DOC, locator), "(không liệt kê)"))


class TargetTests(Case):
    def test_clause_ends_with_the_one_law_it_changes(self):
        result = self.run_on(relations=[linked(), _SECOND_LINK, ended()])
        self.assertEqual(self.ends(result), {"d1k1": "2099-06-30", "d1k2": None, "d2": None})
        self.assertEqual(result.amending_expired, [{
            "doc_id": _DOC, "locator": "d1k1", "valid_to": "2099-06-30", "targets": [_A],
            "relation_ids": ["1" * 16, "a" * 16]}])
        reason = f"chưa biết văn bản bị sửa đã hết hiệu lực toàn bộ: {_B}"
        self.assertEqual(self.reasons(result), {(_DOC, "d1k2"): reason})
        self.assertNotIn("amended_by_ref", result.chunks[0])

    def test_latest_of_two_laws(self):
        lines = (_LEAD, f"1. Sửa đổi Điều 5 của Nghị định số {_NA}; bãi bỏ Điều 7 của Nghị định số {_NB}.", *_TAIL)
        links = [linked(), linked("d1k1", _B, "2" * 16)]
        result = self.run_on(*lines, relations=[*links, ended(), ended(_B, "2099-09-01", "b" * 16)])
        self.assertEqual(self.first(result), "2099-08-31")
        self.assertEqual(result.amending_expired[0]["targets"], [_A, _B])
        self.assert_kept(self.run_on(*lines, relations=[*links, ended()]), _B)

    def test_a_law_ends_at_the_first_thing_that_ends_it(self):
        relations = [linked(), ended(), ended(day="2099-05-01", relation_id="b" * 16, type="repeals")]
        self.assertEqual(self.first(self.run_on(relations=relations)), "2099-04-30")

    def test_future_day_is_set_whatever_the_day_of_the_run(self):
        result = self.run_on(relations=[linked(), ended(day="2150-01-01")])
        self.assertEqual(self.first(result), "2149-12-31")

    def test_law_still_in_force_or_ended_in_part(self):
        for change in ({"target_locator": "d5"}, {"partial": True}, {"type": "amends"}, {"type": "supplements"}):
            with self.subTest(change=change):
                self.assert_kept(self.run_on(relations=[linked(), ended(**change)]), "hết hiệu lực toàn bộ")
        self.assert_kept(self.run_on(relations=[linked(), ended(target=f"{_A}__pl01")]), "hết hiệu lực toàn bộ")

    def test_status_and_dates_of_the_target_meta_do_not_count(self):
        gone = {"status": "het_hieu_luc", "valid_from": "2098-01-01", "valid_to": "2099-04-01"}
        old = self.doc(_TAIL[0], _TEXT, doc_id=_A, official_number=_NA, **gone)
        old["provenance"]["valid_to"] = old["provenance"]["valid_from"]
        result = self.build(self.doc(), old, relations=[linked()])
        self.assertEqual(set(self.ends(result).values()), {None})
        self.assertIn("hết hiệu lực toàn bộ", self.reasons(result)[(_DOC, "d1k1")])

    def test_relation_to_the_consolidated_text_means_the_original(self):
        old = self.doc(_TAIL[0], _TEXT, doc_id="07_VBHN-ABC", is_consolidated=True, consolidates=_A,
                       consolidated_through=[_DOC], doc_type="vbhn")
        relations = [linked(target="07_VBHN-ABC"), ended()]
        result = self.build(self.doc(), old, relations=relations)
        self.assertEqual(self.first(result), "2099-06-30")
        newer = ended(target="07_VBHN-ABC", source_doc_id=_A)  # a text does not end itself
        self.assert_kept(self.build(self.doc(), old, relations=[linked(), newer]), "hết hiệu lực toàn bộ")


class LinkTests(Case):
    def test_no_relation_at_the_clause(self):
        for link in ([], [linked("d1k2")], [linked("d1")], [linked("d1k1-k2")], [linked(source_doc_id=_NEW)],
                     [linked(type="guides")]):
            with self.subTest(link=link):
                result = self.run_on(relations=[*link, ended()])
                self.assertEqual(set(self.ends(result).values()), {None})
                self.assertIn((_DOC, "d1k1"), self.reasons(result))

    def test_relation_at_a_point_is_in_the_clause(self):
        self.assertEqual(self.first(self.run_on(relations=[linked("d1k1pa"), ended()])), "2099-06-30")

    def test_number_that_no_relation_reaches(self):
        lines = (_LEAD, f"1. Sửa đổi Điều 5 của Nghị định số {_NA}, bổ sung Điều 2 của Nghị định số {_NB}.", *_TAIL)
        self.assert_kept(self.run_on(*lines, relations=[linked(), ended()]), _NB)

    def test_name_without_number(self):
        for second in ("Sửa đổi Điều 2 của Luật Mẫu Thử.", "bổ sung Điều 3 của Bộ luật Giả Lập."):
            with self.subTest(second=second):
                lines = (_LEAD, f"1. Sửa đổi Điều 5 của Nghị định số {_NA}; {second}", *_TAIL)
                self.assert_kept(self.run_on(*lines, relations=[linked(), ended()]), "không kèm số hiệu")

    def test_history_of_amendments_is_not_a_target(self):
        first = (f"1. Sửa đổi Điều 5 của Nghị định số {_NA} đã được sửa đổi, bổ sung một số điều theo Nghị định số "
                 f"{_NHIST}.")
        result = self.run_on(_LEAD, first, *_TAIL, relations=[linked(), ended()])
        self.assertEqual(self.first(result), "2099-06-30")

    def test_title_of_the_changed_decree(self):
        first = (f"1. Sửa đổi Điều 5 của Nghị định số {_NA} ngày 01 tháng 01 năm 2098 của Chính phủ quy định chi "
                 "tiết và hướng dẫn thi hành Bộ luật Giả Lập.")
        result = self.run_on(_LEAD, first, *_TAIL, relations=[linked(), ended()])
        self.assertEqual(self.first(result), "2099-06-30")

    def test_number_in_the_title_of_the_article(self):
        lines = (f"Điều 1. Sửa đổi, bổ sung một số điều của Nghị định số {_NA}", "1. Sửa đổi Điều 5 như sau:",
                 "“Điều 5. Nội dung mẫu.”", "2. Bãi bỏ Điều 7.", *_TAIL)
        result = self.run_on(*lines, relations=[linked(), ended()])
        self.assertEqual(self.expired(result), [(_DOC, "d1k1", "2099-06-30")])
        self.assertIn("nối Khoản", self.reasons(result)[(_DOC, "d1k2")])
        self.assert_kept(self.run_on(*lines, relations=[linked(target=_B), ended(_B)]), _NA)
        both = (lines[0], f"1. Sửa đổi Điều 5 như sau; bãi bỏ Điều 7 của Nghị định số {_NB}.", *_TAIL)
        self.assert_kept(self.run_on(*both, relations=[linked(target=_B), ended(_B)]), _NA)


class WordingTests(Case):
    def check(self, *clause, relations=()):
        return self.run_on(_LEAD, *clause, *_TAIL, relations=[linked(), ended(), *relations])

    def test_sentences_that_only_change(self):
        for text in (f"Bổ sung Điều 5a vào sau Điều 5 của Nghị định số {_NA}.",
                     f"Điều 5 của Nghị định số {_NA} được sửa đổi, bổ sung như sau:",
                     f"Thay thế cụm từ “mẫu cũ” bằng cụm từ “mẫu mới” tại Điều 5 của Nghị định số {_NA}.",
                     f"Bãi bỏ Điều 5 của Nghị định số {_NA} kể từ ngày Nghị định này có hiệu lực thi hành."):
            with self.subTest(text=text):
                self.assertEqual(self.expired(self.check(f"1. {text}")), [(_DOC, "d1k1", "2099-06-30")])

    def test_list_under_its_verb(self):
        lines = ("1. Bãi bỏ các quy định sau đây:", f"a) Điều 5 của Nghị định số {_NA};",
                 f"b) Khoản 2 Điều 6 của Nghị định số {_NA}.")
        self.assertEqual(self.expired(self.check(*lines)), [(_DOC, "d1k1", "2099-06-30")])

    def test_clause_with_other_words(self):
        first = f"1. Sửa đổi Điều 5 của Nghị định số {_NA}."
        for extra in ((f"{first} Người thử phải nộp hồ sơ mẫu.",), (first, "a) Người thử được nghỉ một ngày."),
                      (f"1. Sửa đổi Điều 5 của Nghị định số {_NA}; hồ sơ đã nộp tiếp tục được giải quyết.",),
                      (f"1. Bãi bỏ Điều 5 của Nghị định số {_NA}, trừ khoản 2.",),
                      (first, "Mức đóng mẫu là một phần trăm."),
                      (f"1. Sửa đổi Điều 5 của Nghị định số {_NA} như sau: mức đóng mẫu là một phần trăm.",),
                      (f"1. Sửa đổi Điều 5 của Nghị định số {_NA}; bãi bỏ Điều 3 của Nghị định này.",),
                      ("1. Các quy định sau vẫn giữ:", f"a) Điều 5 của Nghị định số {_NA}.")):
            with self.subTest(extra=extra):
                self.assert_kept(self.check(*extra), "nội dung khác")

    def test_clauses_that_change_no_other_law_are_not_listed(self):
        for text in ("Các bên có quyền sửa đổi hợp đồng mẫu.", "Sửa đổi hợp đồng mẫu do hai bên thỏa thuận.",
                     "Bổ sung Điều 5 của Nghị định này.", _TEXT, f"Hồ sơ mẫu theo Nghị định số {_NB}.",
                     f"Bổ sung phụ lục mẫu theo quy định tại Nghị định số {_NB}."):
            with self.subTest(text=text):
                result = self.run_on(_LEAD.split(" các ")[0], f"1. {text}", *_TAIL)
                self.assertEqual((result.amending_expired, result.amending_unresolved), ([], []))

    def test_clause_that_ends_a_whole_law_is_left_alone(self):
        ending = ended(source_doc_id=_DOC, source_locator="d1k1", day=_BASE)
        for text in (f"Nghị định số {_NA} hết hiệu lực kể từ ngày Nghị định này có hiệu lực thi hành.",
                     f"Bãi bỏ Nghị định số {_NA}."):
            with self.subTest(text=text):
                result = self.run_on(_LEAD, f"1. {text}", *_TAIL, relations=[ending])
                self.assertEqual(set(self.ends(result).values()), {None})
                self.assertEqual((result.amending_expired, result.amending_unresolved, result.blocked), ([], [], []))


class UnitTests(Case):
    def test_article_without_clauses(self):
        lines = (f"Điều 1. Sửa đổi Nghị định số {_NA}", f"Bãi bỏ Điều 7 của Nghị định số {_NA}.", *_TAIL)
        result = self.run_on(*lines, relations=[linked("d1"), ended()])
        self.assertEqual(self.ends(result), {"d1": "2099-06-30", "d2": None})
        kept = self.run_on(f"Điều 1. Sửa đổi Nghị định số {_NA}", _TEXT, *_TAIL, relations=[linked("d1"), ended()])
        self.assertEqual(set(self.ends(kept).values()), {None})

    def test_neighbours_are_cut_apart_only_when_a_day_is_set(self):
        self.assertEqual(list(self.ends(self.run_on())), ["d1", "d2"])
        result = self.run_on(relations=[linked(), ended()])
        self.assertEqual(self.ends(result), {"d1k1": "2099-06-30", "d1k2": None, "d2": None})

    def test_introduction_keeps_its_date(self):
        intro = "Sửa đổi, bổ sung các quy định mẫu sau đây:"
        lines = (_LEAD, intro, _FIRST, _SECOND, *_TAIL)
        both = [linked(), _SECOND_LINK, ended(), ended(_B, "2099-09-01", "b" * 16)]
        for relations, last in (([linked(), _SECOND_LINK, ended()], None), (both, "2099-08-31")):
            with self.subTest(last=last):
                result = self.run_on(*lines, relations=relations)
                ends = self.ends(result)
                self.assertEqual((ends["d1~1"], ends["d1k1"], ends["d1k2"]), (None, "2099-06-30", last))

    def test_earlier_day_of_the_meta_stays(self):
        record = self.doc(valid_to="2099-04-01")
        record["provenance"]["valid_to"] = record["provenance"]["valid_from"]
        result = self.build(record, relations=[linked(), ended()])
        self.assertEqual(self.first(result), "2099-04-01")
        self.assertEqual(self.expired(result), [(_DOC, "d1k1", "2099-04-01")])

    def test_law_gone_before_the_clause_started(self):
        result = self.run_on(relations=[linked(), ended(day=_BASE)])
        self.assert_kept(result, "sau ngày cuối còn hiệu lực")


class ConsolidatedAndSetTests(Case):
    def test_original_and_consolidated_text(self):
        result = self.build(self.doc(), self.vbhn(), relations=[linked(), ended()])
        self.assertEqual((self.first(result), self.first(result, _VBHN)), ("2099-06-30", "2099-06-30"))
        self.assertEqual(self.expired(result), [(_VBHN, "d1k1", "2099-06-30"), (_DOC, "d1k1", "2099-06-30")])
        own = self.build(self.vbhn(), relations=[linked(source_doc_id=_VBHN), ended()])
        self.assertEqual(set(self.ends(own, _VBHN).values()), {None})

    def test_order_and_repeat_give_the_same_result(self):
        records = [self.doc(), self.vbhn(), self.doc(_TAIL[0], _TEXT, doc_id=_NEW)]
        relations = [linked(), _SECOND_LINK, ended()]
        results = [self.build(*records, relations=relations), self.build(*records[::-1], relations=relations[::-1]),
                   self.build(*records, relations=relations)]
        seen = [(sorted(r.chunks, key=lambda c: c["chunk_id"]), r.amending_expired, r.amending_unresolved)
                for r in results]
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0], seen[2])

    def test_report_lists_and_counts(self):
        result = self.run_on(relations=[linked(), _SECOND_LINK, ended()])
        report = v2_report.build_report(result, catalog=[], as_of=date(2099, 4, 1), chunks_sha256="0",
                                        options=Options())
        counts = report["warning_counts"]
        self.assertEqual((counts["amending_clause_expired"], counts["amending_clause_unresolved"]), (1, 1))
        self.assertEqual(report["amending_clause_expired"][0]["locator"], "d1k1")
        self.assertEqual(report["amending_clause_unresolved"][0]["locator"], "d1k2")
        json.dumps(report, ensure_ascii=False)


class DedupeTests(Case):
    real_dedupe = True

    def test_repeats_are_dropped_with_the_final_dates(self):
        result = self.build(self.doc(), self.vbhn(), relations=[linked(), ended()])
        kept = [c for c in result.chunks if c["chunk_id"].endswith("#d1k1")]
        self.assertEqual([c["valid_to"] for c in kept], ["2099-06-30"])
        self.assertIn("d1k1", " ".join(d.chunk_id for d in result.dropped))
        self.assertEqual(len(result.amending_expired), 2)  # read before deduplication


if __name__ == "__main__":
    unittest.main()
