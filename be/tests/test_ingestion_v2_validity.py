"""Effective dates per chunk from the meta, its exceptions and approved relations (spec 002 T025, research R12)."""

import unittest
from unittest import mock

from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC = "01_2099_ND-CP"
_LAW = "02_2099_ND-CP"  # the amending decree
_VBHN = "04_VBHN-ABC"
_BASE = "2099-03-01"
_EFF = "2099-06-01"
_BEFORE = "2099-05-31"
_TEXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TEXT,
          "Điều 2. Đối tượng mẫu", f"1. {_TEXT}", f"2. {_TEXT} Gồm:", "a) Trường hợp mẫu thứ nhất;",
          "b) Trường hợp mẫu thứ hai.", f"3. {_TEXT}")
_PL = ("PHỤ LỤC I", "DANH MỤC MẪU", "Mục thử thứ nhất do nhóm tự đặt ra, không lấy từ văn bản thật nào.",
       "Mục thử thứ hai cũng do nhóm tự đặt ra để đủ chữ cho việc kiểm dạng file.")
_R1, _R2 = "1" * 16, "2" * 16


def relation(target="d2k2", relation_id=_R1, **changes):
    return fm.relation(relation_id, target_locator=target, **changes)


def exception(day, *locators):
    return {"locators": list(locators), "valid_from": day,
            "provenance": {"method": "file_text", "evidence": "Điều giả lập", "evidence_file": "a.docx"}}


class Case(BuildCase):
    def vbhn(self, doc_id=_VBHN, through=(_LAW,), data=None, **changes):
        return self.add(doc_id, docx(*_LINES) if data is None else data, is_consolidated=True, consolidates=_DOC,
                        consolidated_through=list(through), **changes)

    def base(self, **changes):
        return self.add(_DOC, docx(*_LINES), **changes)

    def dates(self, result, doc_id=_DOC):
        """{locator: (valid_from, valid_to, relation ids)} of the chunks of one document."""
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return {c["chunk_id"].split("#")[1]: (c["valid_from"], c["valid_to"], c.get("amended_by_ref"))
                for c in result.chunks if c["doc_id"] == doc_id}

    def codes(self, result):
        """Warning codes, without the ones about the size of a piece."""
        return [w["code"] for w in result.warnings if w["code"] != "chunk_below_min"]


_PLAIN = (_BASE, None, None)


class TargetTests(Case):
    def test_repealed_article(self):
        result = self.build(self.base(), relations=[relation("d2", type="repeals")])
        self.assertEqual(self.dates(result), {"d1": _PLAIN, "d2": (_BASE, _BEFORE, [_R1])})

    def test_amended_clause_is_cut_out_of_a_short_article(self):
        result = self.build(self.base(), relations=[relation()])
        self.assertEqual(self.dates(result), {"d1": _PLAIN, "d2k1": _PLAIN, "d2k2": (_BASE, _BEFORE, [_R1]),
                                              "d2k3": _PLAIN})
        self.assertEqual(self.codes(result), [])

    def test_range_target(self):
        result = self.build(self.base(), relations=[relation("d2k2-k3")])
        self.assertEqual({k: v[1] for k, v in self.dates(result).items()},
                         {"d1": None, "d2k1": None, "d2k2": _BEFORE, "d2k3": _BEFORE})

    def test_point_supplement_and_partial_leave_the_clause_in_force(self):
        for change in ({"target": "d2k2pa"}, {"target": "d2k2pa-pb"}, {"type": "supplements"}, {"partial": True},
                       {"target": "d2k2pdd", "type": "supplements"}):
            with self.subTest(change=change):
                result = self.build(self.base(), relations=[relation(**change)])
                self.assertEqual(self.dates(result)["d2k2"], (_BASE, None, [_R1]))
                self.assertEqual(self.dates(result)["d2k1"], _PLAIN)

    def test_only_change_types_move_dates(self):
        before = self.build(self.base())
        for kind in ("guides", "consolidates"):
            with self.subTest(kind=kind):
                self.assertEqual(self.build(self.base(), relations=[relation(type=kind)]).chunks, before.chunks)

    def test_new_position_changes_nothing(self):
        before = self.build(self.base())
        for target in ("d2k2a", "d5"):
            with self.subTest(target=target):
                result = self.build(self.base(), relations=[relation(target, type="supplements")])
                self.assertEqual((self.dates(result), self.codes(result)), (self.dates(before), []))

    def test_missing_target_of_an_amendment_is_reported(self):
        result = self.build(self.base(), relations=[relation("d2k9")])
        self.assertEqual([v[1] for v in self.dates(result).values()], [None, None])
        self.assertEqual(self.codes(result), ["relation_target_not_found"])

    def test_impossible_target_blocks_the_document(self):
        result = self.build(self.base(), relations=[relation("d2k3-k2")])
        self.assertEqual([b.doc_id for b in result.blocked], [_DOC])
        self.assertIn(_R1, result.blocked[0].reason)

    def test_article_without_clauses_takes_the_date_whole(self):
        result = self.build(self.base(), relations=[relation("d1k1")])
        self.assertEqual(self.dates(result)["d1"], (_BASE, _BEFORE, [_R1]))

    def test_whole_document(self):
        result = self.build(self.base(), relations=[relation(None, type="replaces")])
        self.assertEqual(self.dates(result), {"d1": (_BASE, _BEFORE, [_R1]), "d2": (_BASE, _BEFORE, [_R1])})
        self.assertEqual(self.codes(result), [])

    def test_amends_without_a_position_is_flagged(self):
        result = self.build(self.base(), relations=[relation(None)])
        self.assertEqual({v[1] for v in self.dates(result).values()}, {_BEFORE})
        self.assertEqual([(w["code"], w["detail"]) for w in result.warnings if w["code"] != "chunk_below_min"],
                         [("amends_whole_document", _R1)])
        partial = self.build(self.base(), relations=[relation(None, partial=True)])
        self.assertEqual(({v[1] for v in self.dates(partial).values()}, self.codes(partial)), ({None}, []))

    def test_earliest_end_of_two_relations_and_of_the_meta(self):
        relations = [relation(relation_id=_R2, effective_from="2099-09-01"), relation()]
        result = self.build(self.base(), relations=relations)
        self.assertEqual(self.dates(result)["d2k2"], (_BASE, _BEFORE, [_R1, _R2]))
        ended = self.base(valid_to="2099-04-01")
        ended["provenance"]["valid_to"] = ended["provenance"]["valid_from"]
        self.assertEqual(self.dates(self.build(ended, relations=relations))["d2k2"][1], "2099-04-01")

    def test_end_before_start_blocks_the_document(self):
        result = self.build(self.base(), self.add(_LAW), relations=[relation(effective_from=_BASE)])
        self.assertEqual([b.doc_id for b in result.blocked], [_DOC])
        self.assertIn("d2k2", result.blocked[0].reason)
        self.assertIn(_R1, result.blocked[0].reason)
        self.assertEqual({c["doc_id"] for c in result.chunks}, {_LAW})

    def test_all_pieces_of_a_long_clause_share_the_date(self):
        long = " ".join([_TEXT] * 5)
        with mock.patch.dict("os.environ", {"CHUNK_MAX_CHARS": "150", "CHUNK_MIN_CHARS": "20",
                                            "CHUNK_SOLID_MAX_CHARS": "150"}):
            record = self.add(data=docx("Điều 2. Đối tượng mẫu", f"1. {_TEXT}", f"2. {long}"))
            dates = self.dates(self.build(record, relations=[relation()]))
        pieces = [v for k, v in dates.items() if k.startswith("d2k2~")]
        self.assertGreater(len(pieces), 1)
        self.assertEqual(set((v[0], v[1], tuple(v[2])) for v in pieces), {(_BASE, _BEFORE, (_R1,))})
        self.assertEqual(dates["d2k1"], _PLAIN)

    def test_introduction_of_a_long_article_keeps_its_date(self):
        lead = " ".join([_TEXT] * 3)
        with mock.patch.dict("os.environ", {"CHUNK_MAX_CHARS": "200", "CHUNK_MIN_CHARS": "40",
                                            "CHUNK_SOLID_MAX_CHARS": "200"}):
            record = self.add(data=docx("Điều 2. Đối tượng mẫu", lead, f"1. {lead}", f"2. {lead}"))
            dates = self.dates(self.build(record, relations=[relation()]))
        self.assertIn("d2~1", dates)
        self.assertEqual((dates["d2~1"], dates["d2k2"][1]), (_PLAIN, _BEFORE))


class ExceptionTests(Case):
    def test_later_and_earlier_than_the_common_date(self):
        record = self.base(effective_exceptions=[exception("2099-07-01", "d2k2"), exception("2099-01-15", "d2k3")])
        result = self.build(record)
        self.assertEqual({k: v[0] for k, v in self.dates(result).items()},
                         {"d1": _BASE, "d2k1": _BASE, "d2k2": "2099-07-01", "d2k3": "2099-01-15"})
        self.assertEqual(self.codes(result), [])

    def test_more_specific_position_wins(self):
        record = self.base(effective_exceptions=[exception("2099-09-01", "d2k2"), exception("2099-07-01", "d2")])
        dates = self.dates(self.build(record))
        self.assertEqual((dates["d2k1"][0], dates["d2k2"][0]), ("2099-07-01", "2099-09-01"))

    def test_point_and_range(self):
        record = self.base(effective_exceptions=[exception("2099-07-01", "d2k2pb"), exception("2099-08-01", "d2k1-k1a")])
        dates = self.dates(self.build(record))
        self.assertEqual((dates["d2k2pa"][0], dates["d2k2pb"][0], dates["d2k1"][0]), (_BASE, "2099-07-01", "2099-08-01"))

    def test_exceptions_come_before_relations(self):
        record = self.base(effective_exceptions=[exception("2099-07-01", "d2k2")])
        result = self.build(record, relations=[relation(effective_from="2099-09-01")])
        self.assertEqual(self.dates(result)["d2k2"], ("2099-07-01", "2099-08-31", [_R1]))
        blocked = self.build(record, relations=[relation()])  # ends before it starts
        self.assertEqual([b.doc_id for b in blocked.blocked], [_DOC])

    def test_position_that_is_not_found(self):
        result = self.build(self.base(effective_exceptions=[exception("2099-07-01", "d2k9")]))
        self.assertEqual([b.doc_id for b in result.blocked], [_DOC])
        self.assertIn("d2k9", result.blocked[0].reason)
        result = self.build(self.base(effective_exceptions=[exception("2099-01-15", "d2k9")]))
        self.assertEqual((result.blocked, self.codes(result)), ([], ["effective_exception_not_found"]))


class ConsolidatedTests(Case):
    def test_merged_text_starts_late_and_closes_the_old_one(self):
        for change in ({}, {"type": "supplements"}, {"partial": True}, {"target": "d2k2pa"}):
            with self.subTest(change=change):
                result = self.build(self.base(), self.vbhn(), relations=[relation(**change)])
                self.assertEqual(self.dates(result, _VBHN), {"d1": _PLAIN, "d2k1": _PLAIN, "d2k2": (_EFF, None, [_R1]),
                                                             "d2k3": _PLAIN})
                self.assertEqual(self.dates(result)["d2k2"], (_BASE, _BEFORE, [_R1]))
                self.assertEqual(self.codes(result), [])

    def test_latest_start_of_two_merged_relations(self):
        third = "03_2099_ND-CP"
        relations = [relation(), relation(relation_id=_R2, source_doc_id=third, effective_from="2099-09-01")]
        result = self.build(self.base(), self.vbhn(through=(_LAW, third)), relations=relations)
        self.assertEqual(self.dates(result, _VBHN)["d2k2"], ("2099-09-01", None, [_R1, _R2]))

    def test_older_consolidated_text_has_not_merged_the_relation(self):
        third, newer = "03_2099_ND-CP", "05_VBHN-ABC"
        relations = [relation(), relation("d1", _R2, source_doc_id=third, partial=True)]
        result = self.build(self.base(), self.vbhn(through=(third,)), relations=relations)
        self.assertEqual(self.dates(result, _VBHN)["d2k2"], (_BASE, _BEFORE, [_R1]))
        relations[0] = relation(partial=True)
        result = self.build(self.vbhn(through=(third,)), relations=relations)
        self.assertEqual(self.dates(result, _VBHN)["d2k2"], (_BASE, None, [_R1]))
        result = self.build(self.vbhn(through=(third,)), self.vbhn(newer), relations=relations)
        self.assertEqual(self.dates(result, _VBHN)["d2k2"], (_BASE, _BEFORE, [_R1]))

    def test_consolidated_text_without_chunks_counts_as_absent(self):
        record = self.vbhn(data=b"not a zip")
        result = self.build(self.base(), record, relations=[relation(partial=True)])
        self.assertEqual([b.doc_id for b in result.blocked], [_VBHN])
        self.assertEqual(self.dates(result)["d2k2"], (_BASE, None, [_R1]))

    def test_consolidated_text_blocked_by_its_dates_counts_as_absent(self):
        record = self.vbhn(effective_exceptions=[exception("2099-07-01", "d2k3")])
        relations = [relation(partial=True), relation("d2k3", _R2, source_doc_id="03_2099_ND-CP")]
        result = self.build(self.base(), record, relations=relations)
        self.assertEqual([b.doc_id for b in result.blocked], [_VBHN])
        self.assertIn(_R2, result.blocked[0].reason)
        self.assertEqual(self.dates(result)["d2k2"], (_BASE, None, [_R1]))
        self.assertEqual({c["doc_id"] for c in result.chunks}, {_DOC})

    def test_two_texts_that_block_each_other(self):
        third, other = "03_2099_ND-CP", "05_VBHN-ABC"
        late = [exception("2099-07-01", "d2k2")]
        records = [self.base(), self.vbhn(effective_exceptions=late),
                   self.vbhn(other, through=(third,), effective_exceptions=[exception("2099-07-01", "d2k3")])]
        # Each closes a clause of the other only while the other has chunks.
        relations = [relation("d2k3", partial=True), relation("d2k2", _R2, source_doc_id=third, partial=True)]
        first = self.build(*records, relations=relations)
        second = self.build(*reversed(records), relations=relations[::-1])
        for result in (first, second):
            self.assertEqual(sorted(b.doc_id for b in result.blocked), [_VBHN, other])
            self.assertEqual(self.dates(result)["d2k2"], (_BASE, None, [_R2]))

    def test_merged_document_without_a_relation_is_flagged(self):
        result = self.build(self.vbhn(through=(_LAW, "03_2099_ND-CP")), relations=[relation()])
        self.assertEqual(self.codes(result), ["consolidated_dates_not_applied"])
        detail = next(w["detail"] for w in result.warnings if w["code"] == "consolidated_dates_not_applied")
        self.assertIn("03_2099_ND-CP", detail)


class WholeSetTests(Case):
    def test_manifest_order_does_not_matter(self):
        records = [self.base(), self.vbhn(), self.add(_LAW)]
        relations = [relation(partial=True), relation("d1", _R2)]
        key = lambda result: sorted(result.chunks, key=lambda c: c["chunk_id"])
        first = self.build(*records, relations=relations)
        second = self.build(*records[::-1], relations=relations[::-1])
        self.assertEqual((key(first), first.blocked), (key(second), second.blocked))

    def test_no_relation_leaves_chunks_as_they_were(self):
        result = self.build(self.base(), self.vbhn())
        for chunk in result.chunks:
            self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (_BASE, None))
            self.assertNotIn("amended_by_ref", chunk)
        self.assertEqual([c["chunk_id"].split("#")[1] for c in result.chunks], ["d1", "d2", "d1", "d2"])

    def appendix_case(self, relations, **parent):
        record = self.add(f"{_DOC}__pl01", docx(*_PL), doc_type="phu_luc", parent_doc_id=_DOC)
        return self.build(self.base(**parent), record, relations=relations)

    def test_appendix_filed_on_its_own(self):
        cases = ([relation("pl01", type="repeals")], [relation(None, type="repeals")],
                 [relation(None, type="repeals", target_doc_id=f"{_DOC}__pl01")])
        for relations, body in zip(cases, (None, _BEFORE, None)):
            with self.subTest(relations=relations):
                result = self.appendix_case(relations)
                dates = self.dates(result)
                self.assertEqual((dates["pl01"][1], dates["d1"][1], self.codes(result)), (_BEFORE, body, []))

    def test_parent_dates_its_appendix(self):
        result = self.appendix_case([], effective_exceptions=[exception("2099-07-01", "pl01")])
        self.assertEqual((result.blocked, self.codes(result)), ([], []))
        self.assertEqual(self.dates(result)["pl01"][0], "2099-07-01")

    def test_appendix_is_blocked_with_its_parent(self):
        result = self.appendix_case([relation("d1", effective_from=_BASE)])
        self.assertEqual(sorted(b.doc_id for b in result.blocked), [_DOC, f"{_DOC}__pl01"])
        self.assertEqual(result.chunks, [])


if __name__ == "__main__":
    unittest.main()
