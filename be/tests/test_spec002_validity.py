"""Independent check of chunk effective dates (spec 002 FR-031, research R12, data-model §6) through `build()`.

`oracle` computes the expected dates of every input paragraph from the words of R12 only; `Kho.verify` then
compares it with the chunk that holds that paragraph.
"""

import datetime as dt
import itertools
import os
import unittest
from unittest import mock

from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

BASE, AMEND, AMEND2 = "01_2099_ND-CP", "02_2099_ND-CP", "03_2099_ND-CP"
VBHN, OLD, APPENDIX = "08_VBHN-ABC", "07_VBHN-ABC", "01_2099_ND-CP__pl01"
START, E1, E2 = "2099-03-01", "2099-06-01", "2099-08-01"
SMALL = {"CHUNK_MAX_CHARS": "150", "CHUNK_MIN_CHARS": "80", "CHUNK_SOLID_MAX_CHARS": "150"}


def paragraphs(tag, inserted=False):
    """`(article, clause, point, line)` of a made-up decree; `inserted` adds Khoản 2a and point c of Khoản 1."""
    rows = [(1, "", "", "Điều 1. Phạm vi mẫu"), (1, "", "", "Phạm vi giả lập do nhóm tự đặt."),
            (2, "1", "", "Điều 2. Đối tượng mẫu"), (2, "1", "", "1. Khoản thứ nhất giả lập gồm:"),
            (2, "1", "a", "a) trường hợp mẫu thứ nhất;"), (2, "1", "b", "b) trường hợp mẫu thứ hai.")]
    if inserted:
        rows.append((2, "1", "c", "c) trường hợp mẫu được thêm."))
    rows.append((2, "2", "", "2. Khoản thứ hai giả lập."))
    if inserted:
        rows.append((2, "2a", "", "2a. Khoản được thêm giả lập."))
    rows += [(2, "3", "", "3. Khoản thứ ba giả lập."),
             (3, "", "", "Điều 3. Quy tắc mẫu"), (3, "", "", "Quy tắc giả lập không chia khoản."),
             (4, "1", "", "Điều 4. Thi hành mẫu"), (4, "1", "", "1. Việc thi hành giả lập."),
             (4, "2", "", "2. Việc khác giả lập.")]
    return [(a, k, p, f"{line} {tag}") for a, k, p, line in rows]


def rel(n, kind="amends", at="d2k1", when=E1, source=AMEND, **more):
    return fm.relation(f"{n:016x}", type=kind, target_locator=at, effective_from=when, source_doc_id=source,
                       target_doc_id=BASE, **more)


def parts(locator):
    """`d2k1pa` -> ("2", "1", "a")."""
    article, _, rest = locator[1:].partition("k")
    clause, _, point = rest.partition("p")
    return article, clause, point


def applies(locator, row):
    """Does the relation act on the unit (Khoản, or Điều without one) of this paragraph?"""
    if locator is None:
        return True
    article, clause, _ = parts(locator)
    return str(row[0]) == article and clause in ("", row[1])


def day_before(day):
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


def oracle(row, relations, merged, mine, exceptions=()):
    """R12. `merged`: relation sources some built VBHN folded in; `mine`: those this document folded in."""
    start, ends, ids, depth = START, [], [], 0
    for locator, when in exceptions:
        article, clause, point = parts(locator)
        level = 1 + bool(clause) + bool(point)
        hit = str(row[0]) == article and clause in ("", row[1]) and point in ("", row[2])
        if hit and level > depth:
            start, depth = when, level
    froms = []
    for relation in relations:
        kind, locator = relation["type"], relation["target_locator"]
        if kind in ("guides", "consolidates") or not applies(locator, row):
            continue
        ids.append(relation["relation_id"])
        source, when = relation["source_doc_id"], relation["effective_from"]
        if source in mine:
            froms.append(when)
            continue
        whole = locator is None or not parts(locator)[2]
        if source in merged or (kind != "supplements" and whole and not relation.get("partial")):
            ends.append(day_before(when))
    return max([start, *froms]), min(ends, default=None), sorted(ids)


class Kho(BuildCase):
    def doc(self, doc_id, rows, **changes):
        return self.add(doc_id, docx(*(row[3] for row in rows)), **changes)

    def vbhn(self, doc_id, through, rows, **changes):
        return self.doc(doc_id, rows, doc_type="vbhn", is_consolidated=True, consolidates=BASE,
                        consolidated_through=list(through), **changes)

    def amender(self, doc_id=AMEND):
        return self.add(doc_id, docx("Điều 1. Sửa đổi mẫu", f"Nội dung sửa đổi giả lập của văn bản {doc_id}."))

    def make(self, relations=(), vbhns=(), exceptions=(), **base):
        """`vbhns`: (doc_id, folded sources, has inserted units). Returns (records, rows of each document)."""
        rows = {BASE: paragraphs("(gốc)")}
        if exceptions:
            base["effective_exceptions"] = [
                {"locators": [loc], "valid_from": when,
                 "provenance": {"method": "file_text", "evidence": "Câu giả lập", "evidence_file": "a.docx"}}
                for loc, when in exceptions]
        records = [self.doc(BASE, rows[BASE], **base), self.amender(), self.amender(AMEND2)]
        for doc_id, through, inserted in vbhns:
            rows[doc_id] = paragraphs(f"(hợp nhất {doc_id[:2]})", inserted)
            records.append(self.vbhn(doc_id, through, rows[doc_id]))
        return records, rows

    def verify(self, result, rows, relations, vbhns=(), exceptions=()):
        """Every paragraph is in exactly one chunk, and that chunk has the dates R12 gives the paragraph."""
        blocked = {b.doc_id for b in result.blocked}
        folded = {doc_id: set(through) for doc_id, through, _ in vbhns if doc_id not in blocked}
        merged = set().union(*folded.values()) if folded else set()
        for doc_id, document in rows.items():
            if doc_id in blocked:
                continue
            chunks = [c for c in result.chunks if c["doc_id"] == doc_id]
            for row in document:
                holding = [c for c in chunks if row[3] in c["content"]]
                self.assertEqual(len(holding), 1, f"{doc_id}: {row[3]!r} in {[c['chunk_id'] for c in holding]}")
                chunk = holding[0]
                got = (chunk["valid_from"], chunk["valid_to"], sorted(chunk.get("amended_by_ref", [])))
                expected = oracle(row, relations, merged, folded.get(doc_id, set()),
                                  exceptions if doc_id == BASE else ())
                self.assertEqual(got, expected, f"{chunk['chunk_id']}: {row[3]!r}")

    def check(self, relations=(), vbhns=(), exceptions=()):
        records, rows = self.make(relations, vbhns, exceptions)
        for env in ({}, SMALL):
            with self.subTest(env=bool(env), rel=[(r["type"], r["target_locator"], r.get("partial")) for r in relations],
                              vbhn=[v[:2] for v in vbhns]), mock.patch.dict(os.environ, env):
                result = self.build(*records, relations=relations)
                self.assertEqual(result.blocked, [])
                self.verify(result, rows, relations, vbhns, exceptions)
        return result


LOCATORS = (None, "d2", "d2k1", "d2k1pa", "d2k2", "d3", "d4k2")


class SingleRelationTests(Kho):
    def test_every_type_and_position_without_a_consolidated_text(self):
        for kind, at in itertools.product(("amends", "replaces", "repeals", "supplements"), LOCATORS):
            self.check([rel(1, kind, at)])

    def test_partial(self):
        for at, vbhns in itertools.product((None, "d2", "d2k2", "d3"), ((), ((VBHN, [AMEND], False),))):
            self.check([rel(1, at=at, partial=True)], vbhns)

    def test_merged_consolidated_text(self):
        for kind, at in itertools.product(("amends", "repeals", "supplements"), LOCATORS):
            self.check([rel(1, kind, at)], ((VBHN, [AMEND], False),))

    def test_earlier_consolidated_text_that_did_not_fold_it_in(self):
        both = ((OLD, [AMEND2], False), (VBHN, [AMEND, AMEND2], False))
        for at in ("d2k1pa", "d2k2"):
            relations = [rel(1, at="d4k2", source=AMEND2, when=E1), rel(2, at=at, when=E2)]
            self.check(relations, both)
            self.check(relations, both[:1])  # the newer one is not in the kho

    def test_supplemented_units(self):
        for at in ("d2k2a", "d2k1pc"):
            self.check([rel(1, "supplements", at)])
        result = self.check([rel(1, "supplements", "d2k2a")], ((VBHN, [AMEND], True),))
        new = [c for c in result.chunks if "2a. Khoản được thêm" in c["content"]]
        self.assertEqual([(c["doc_id"], c["valid_from"]) for c in new], [(VBHN, E1)])
        result = self.check([rel(1, "supplements", "d2k1pc")], ((VBHN, [AMEND], True),))
        new = [c for c in result.chunks if "c) trường hợp" in c["content"]]
        self.assertEqual([(c["doc_id"], c["valid_from"]) for c in new], [(VBHN, E1)])

    def test_guides_and_consolidates_change_nothing(self):
        relations = [rel(1, "guides", "d2k1"), rel(2, "consolidates", None, source=VBHN, when=None)]
        self.check(relations, ((VBHN, [AMEND], False),))


class SeveralRelationTests(Kho):
    def test_two_relations_on_one_clause(self):
        for vbhns in ((), ((VBHN, [AMEND, AMEND2], False),), ((VBHN, [AMEND2], False),)):
            self.check([rel(1, at="d2k2", when=E2), rel(2, at="d2k2", source=AMEND2, when=E1)], vbhns)

    def test_later_change_folded_in_without_the_earlier_one_blocks_that_text(self):
        """R12 as written: the text starts on E2 and, lacking the E1 change, ends before E1."""
        relations = [rel(1, at="d2k2", when=E2), rel(2, at="d2k2", source=AMEND2, when=E1)]
        records, rows = self.make(vbhns=((VBHN, [AMEND], False),))
        result = self.build(*records, relations=relations)
        self.assertEqual([b.doc_id for b in result.blocked], [VBHN])

    def test_article_and_clause_relations_together(self):
        self.check([rel(1, "repeals", "d2", E2), rel(2, at="d2k2", source=AMEND2, when=E1)])

    def test_clause_target_in_an_article_without_clauses_is_the_article(self):
        records, _ = self.make()
        result = self.build(*records, relations=[rel(1, "repeals", "d3k1")])
        ends = [c["valid_to"] for c in result.chunks if c["chunk_id"] == f"{BASE}#d3"]
        self.assertEqual(ends, [day_before(E1)])

    def test_document_valid_to_stays_when_earlier(self):
        proof = {"method": "file_text", "evidence": "Câu giả lập", "evidence_file": "a.docx"}
        records, _ = self.make()
        base = records[0] | {"valid_to": "2099-04-01"}
        base["provenance"] = base["provenance"] | {"valid_to": proof}
        result = self.build(base, *records[1:], relations=[rel(1, at="d2k2")])
        ends = {c["valid_to"] for c in result.chunks if c["doc_id"] == BASE}
        self.assertEqual((result.blocked, ends), ([], {"2099-04-01"}))


class ExceptionTests(Kho):
    def test_later_and_earlier(self):
        for when in (E1, "2099-01-15"):
            for locator in ("d2", "d2k2", "d2k3", "d3", "d2k1pb"):
                self.check(exceptions=((locator, when),))

    @unittest.expectedFailure  # FR-031: the lead-in of Khoản 1 is merged into the chunk of point a and takes its date
    def test_lead_in_does_not_take_the_date_of_the_first_point(self):
        records, _ = self.make(exceptions=(("d2k1pa", "2099-01-15"),))
        chunks = [c for c in self.build(*records).chunks if c["doc_id"] == BASE]
        lead_in = next(c for c in chunks if "Khoản thứ nhất giả lập gồm" in c["content"])
        self.assertEqual(lead_in["valid_from"], START)

    def test_more_specific_position_wins(self):
        for order in ((("d2", E1), ("d2k2", E2)), (("d2k2", E2), ("d2", E1)),
                      (("d2k1", E1), ("d2k1pb", E2)),
                      (("d2", E2), ("d2k2", E1))):
            self.check(exceptions=order)

    def test_exception_then_relation(self):
        self.check([rel(1, at="d2k2", when=E2)], exceptions=(("d2k3", E1),))

    def test_short_article_is_cut_at_the_exception(self):
        records, _ = self.make(exceptions=(("d2k2", E1),))
        ids = [c["chunk_id"].split("#")[1] for c in self.build(*records).chunks if c["doc_id"] == BASE]
        self.assertEqual([i for i in ids if i.startswith("d2")], ["d2k1", "d2k2", "d2k3"])


class BlockedTests(Kho):
    def test_start_after_end_blocks_the_document(self):
        records, _ = self.make(exceptions=(("d2k2", E2),))
        result = self.build(*records, relations=[rel(1, "repeals", "d2k2", E1)])
        self.assertEqual([b.doc_id for b in result.blocked], [BASE])
        self.assertNotIn(BASE, {c["doc_id"] for c in result.chunks})

    def test_end_one_day_before_start_blocks(self):
        records, _ = self.make(exceptions=(("d2k2", E1),))
        result = self.build(*records, relations=[rel(1, "repeals", "d2k2", E1)])
        self.assertEqual([b.doc_id for b in result.blocked], [BASE])

    def test_one_day_in_force_is_kept(self):
        records, _ = self.make(exceptions=(("d2k2", E1),))
        result = self.build(*records, relations=[rel(1, "repeals", "d2k2", "2099-06-02")])
        self.assertEqual(result.blocked, [])

    def test_blocked_consolidated_text_counts_as_absent(self):
        for at in ("d2k1pa", "d2k2"):
            relations = [rel(1, at=at)]
            records, rows = self.make(relations)
            rows[VBHN] = paragraphs("(hợp nhất)")
            bad = self.vbhn(VBHN, [AMEND], rows[VBHN], file_sha256="1" * 64)
            result = self.build(*records, bad, relations=relations)
            self.assertEqual([b.doc_id for b in result.blocked], [VBHN])
            self.verify(result, rows, relations, ((VBHN, [AMEND], False),))

    def test_consolidated_text_blocked_by_its_own_dates_counts_as_absent(self):
        relations = [rel(1, at="d2k1pa")]
        records, rows = self.make(relations)
        rows[VBHN] = paragraphs("(hợp nhất)")
        proof = {"method": "file_text", "evidence": "Câu giả lập", "evidence_file": "a.docx"}
        bad = self.vbhn(VBHN, [AMEND], rows[VBHN])
        bad["valid_to"] = "2099-04-01"
        bad["provenance"] = bad["provenance"] | {"valid_to": proof}
        result = self.build(*records, bad, relations=relations)
        self.assertEqual([b.doc_id for b in result.blocked], [VBHN])
        self.verify(result, rows, relations, ((VBHN, [AMEND], False),))


class AppendixTests(Kho):
    def test_relations_reach_a_separate_appendix_file(self):
        pl = self.appendix(lines=("PHỤ LỤC I", "DANH MỤC MẪU", "Mục thử giả lập do nhóm tự đặt ra."))
        records, _ = self.make()
        aimed = rel(1, "repeals", None) | {"target_doc_id": APPENDIX}
        for relation in (rel(1, "repeals", None), rel(1, "repeals", "pl01"), aimed):
            with self.subTest(at=(relation["target_doc_id"], relation["target_locator"])):
                result = self.build(*records, pl, relations=[relation])
                self.assertEqual(result.blocked, [])
                dates = [c["valid_to"] for c in result.chunks if c["chunk_id"].endswith("#pl01")]
                self.assertEqual(dates, [day_before(E1)])


if __name__ == "__main__":
    unittest.main()
