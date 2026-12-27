"""More of the independent validity check (spec 002 FR-031, research R12): missing targets and appendix files."""

import unittest

from tests.test_spec002_validity import AMEND, APPENDIX, BASE, E1, E2, START, Kho, day_before, rel

_PL = ("PHỤ LỤC I", "DANH MỤC MẪU", "Mục thử giả lập do nhóm tự đặt ra.")


class MissingTargetTests(Kho):
    def test_later_exception_without_its_position_blocks(self):
        """Fail closed: the text meant by it would otherwise look in force too early."""
        records, _ = self.make(exceptions=(("d9", E1),))
        self.assertEqual([b.doc_id for b in self.build(*records).blocked], [BASE])

    def test_earlier_exception_without_its_position_only_warns(self):
        records, _ = self.make(exceptions=(("d9", "2099-01-15"),))
        result = self.build(*records)
        self.assertEqual(result.blocked, [])
        self.assertIn("effective_exception_not_found", [w["code"] for w in result.warnings])

    def test_relation_aimed_at_nothing_warns(self):
        records, _ = self.make()
        result = self.build(*records, relations=[rel(1, "repeals", "d9")])
        self.assertIn("relation_target_not_found", [w["code"] for w in result.warnings])

    def missing_points(self, *relations):
        records, _ = self.make()
        result = self.build(*records, relations=list(relations))
        return result, [w.get("locator") for w in result.warnings if w["code"] == "relation_target_not_found"]

    def test_point_that_is_not_in_its_clause_warns_and_still_dates_the_clause(self):
        for kind in ("amends", "repeals", "replaces"):
            with self.subTest(kind=kind):
                result, found = self.missing_points(rel(1, kind, "d2k1pz"))
                self.assertEqual(found, ["d2k1pz"])
                chunks = [c for c in result.chunks if c["doc_id"] == BASE and c.get("amended_by_ref")]
                self.assertTrue(chunks)

    def test_no_warning_for_a_point_that_exists_or_is_added(self):
        self.assertEqual(self.missing_points(rel(1, "repeals", "d2k1pb"))[1], [])
        self.assertEqual(self.missing_points(rel(1, "supplements", "d2k1pz"))[1], [])

    def test_folded_list_on_a_text_that_is_not_consolidated_means_nothing(self):
        records, _ = self.make(consolidated_through=[AMEND])
        result = self.build(*records, relations=[rel(1, "repeals", "d2k2")])
        chunk = next(c for c in result.chunks if c["chunk_id"] == f"{BASE}#d2k2")
        self.assertEqual((chunk["valid_from"], chunk["valid_to"]), (START, day_before(E1)))


class AppendixFileTests(Kho):
    def test_exception_of_the_parent_dates_its_appendix_file(self):
        records, _ = self.make(exceptions=(("pl01", E2),))
        result = self.build(*records, self.appendix(lines=_PL))
        self.assertEqual(result.blocked, [])
        dates = [c["valid_from"] for c in result.chunks if c["chunk_id"] == f"{BASE}#pl01"]
        self.assertEqual(dates, [E2])

    def test_appendix_is_blocked_with_its_parent(self):
        records, _ = self.make(exceptions=(("d2k2", E2),))
        result = self.build(*records, self.appendix(lines=_PL), relations=[rel(1, "repeals", "d2k2", E1)])
        self.assertEqual(sorted(b.doc_id for b in result.blocked), [BASE, APPENDIX])
        self.assertNotIn(BASE, {c["doc_id"] for c in result.chunks})


if __name__ == "__main__":
    unittest.main()
