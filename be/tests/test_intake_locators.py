"""Overlapping positions (spec 002 research R14)."""

import unittest

from intake.locators import clause_of, contains, depth, is_range, overlaps


class OverlapTests(unittest.TestCase):
    def check(self, a, b, expected):
        with self.subTest(a=a, b=b):
            self.assertIs(overlaps(a, b), expected)
            self.assertIs(overlaps(b, a), expected)

    def test_same_and_nested(self):
        for a, b in (("d36", "d36"), ("d36", "d36k2"), ("d36", "d36k2pa"), ("d36k2", "d36k2pa"), ("d7", "d7pa"),
                     ("pl01", "pl01~3"), ("pl01", "pl01-2"), ("mo-dau", "mo-dau"), ("d12k3pb~1", "d12k3pb~2")):
            self.check(a, b, True)

    def test_different_units(self):
        for a, b in (("d3", "d36"), ("d10", "d10a"), ("d36k1", "d36k2"), ("d36k2pa", "d36k2pb"), ("d36k2", "d37k2"),
                     ("d7pa", "d7k1"), ("pl01", "pl02"), ("mo-dau", "d1"), ("pl01", "d1")):
            self.check(a, b, False)

    def test_ranges(self):
        self.check("d36k2-k4", "d36k3-k5", True)
        self.check("d36k2-k3", "d36k4-k5", False)
        self.check("d36k2-k4", "d36k2a", True)
        self.check("d36k2-k3", "d36k2a", True)
        self.check("d36k3-k4", "d36k2a", False)
        self.check("d36k2-k3", "d36k3a", False)
        self.check("d36k2-k4", "d36k3pa", True)
        self.check("d7k1pa-pc", "d7k1pb", True)
        self.check("d7k1pa-pc", "d7k1pd", False)
        self.check("d7pa-pc", "d7pb", True)

    def test_vietnamese_order(self):
        self.check("d1k2-k2a", "d1k2b", False)
        self.check("d1k2-k2b", "d1k2a", True)
        self.check("d1k2a-k3", "d1k2", False)
        self.check("d1k1d-k1e", "d1k1dd", True)
        self.check("d1k1a-k1d", "d1k1dd", False)
        self.check("d1pd-pe", "d1pdd", True)
        self.check("d1pa-pd", "d1pdd", False)
        self.check("d1pe-pg", "d1pdd", False)


class ContainsTests(unittest.TestCase):
    def test_contains(self):
        for outer, inner in (("d36", "d36k2"), ("d36k2-k4", "d36k3pa"), ("d36k2-k4", "d36k2-k3"), ("d36k2", "d36k2~1")):
            self.assertTrue(contains(outer, inner), (outer, inner))
        for outer, inner in (("d36k2", "d36"), ("d36k2-k3", "d36k3-k4"), ("d36k2-k4", "d36k4a"), ("d3", "d36")):
            self.assertFalse(contains(outer, inner), (outer, inner))

    def test_clause_of(self):
        cases = {"d36": "d36", "d36k2": "d36k2", "d36k2pa": "d36k2", "d36k2pa-pc": "d36k2", "d7pa": "d7",
                 "d36k2pdd~2": "d36k2", "d36k2-k4": "d36k2-k4", "d12ddk1dd": "d12ddk1dd", "pl01-2": "pl01",
                 "mo-dau": "mo-dau", "al-nhan-dinh-d3": "al-nhan-dinh-d3"}
        for position, unit in cases.items():
            self.assertEqual(clause_of(position), unit, position)

    def test_depth_and_range(self):
        self.assertEqual([depth(p) for p in ("d1", "d1k1", "d1pa", "d1k1pa", "pl01")], [1, 2, 2, 3, 1])
        self.assertEqual([is_range(p) for p in ("d1k1-k2", "d1k1", "d1pa-pb")], [True, False, True])

    def test_other_document_kinds(self):
        self.assertTrue(overlaps("al-nhan-dinh-d3-d5", "al-nhan-dinh-d4"))
        self.assertTrue(overlaps("al-nhan-dinh", "al-nhan-dinh-d4"))
        self.assertFalse(overlaps("al-nhan-dinh-d3", "al-quyet-dinh-d3"))
        self.assertTrue(overlaps("gd-p2", "gd-p2-c3"))
        self.assertFalse(overlaps("gd-p2", "gd-dau"))

    def test_bad_positions(self):
        for bad in ("", "d", "k2", "d1k2kk", "01_2099_ND-CP#d1", "d1~0", "d1k3-k2", "d1k1-k2pa", "d1pb-pa", "pl1", "D1"):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, overlaps, bad, "d1")
                self.assertRaises(ValueError, contains, "d1", bad)
                self.assertRaises(ValueError, clause_of, bad)


if __name__ == "__main__":
    unittest.main()
