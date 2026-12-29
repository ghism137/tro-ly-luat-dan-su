"""Independent checks of jsonio (R9), catalog (T008), evidence (R7), html_text (R6) and dedupe (data-model §12)."""

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ingestion.v2_dedupe import dedupe, duplicate_files
from intake import catalog, evidence, jsonio
from intake.html_text import read_snapshot
from intake.locators import overlaps


class Folder(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)


class JsonTests(Folder):
    def test_same_data_same_bytes(self):
        first, second = self.root / "a.json", self.root / "b.json"
        jsonio.write_json(first, {"b": "Điều", "a": [2, 1]})
        jsonio.write_json(second, {"a": [2, 1], "b": "Điều"})
        data = first.read_bytes()
        self.assertEqual(data, second.read_bytes())
        self.assertIn("Điều".encode(), data)
        self.assertNotIn(b"\r", data)
        self.assertLess(data.index(b'"a"'), data.index(b'"b"'))

    def test_one_line_per_row_even_with_unicode_line_separators(self):
        path = self.root / "r.jsonl"
        jsonio.write_jsonl(path, [{"t": "x\u2028y\x85z"}, {"t": "w"}])
        self.assertEqual(len(path.read_text(encoding="utf-8").splitlines()), 2)

    def test_failed_write_keeps_the_old_file(self):
        path = self.root / "a.json"
        jsonio.write_json(path, {"a": 1})
        old = path.read_bytes()
        with mock.patch("os.replace", side_effect=OSError), self.assertRaises(OSError):
            jsonio.write_json(path, {"a": 2})
        self.assertEqual((path.read_bytes(), [p.name for p in self.root.iterdir()]), (old, ["a.json"]))

    def test_inputs_fingerprint(self):
        a, b = self.root / "a", self.root / "b"
        a.write_bytes(b"1")
        b.write_bytes(b"2")
        first = jsonio.inputs_sha256([a, b])
        self.assertEqual(jsonio.inputs_sha256([b, a]), first)
        b.write_bytes(b"3")
        self.assertNotEqual(jsonio.inputs_sha256([a, b]), first)
        with self.assertRaises(OSError):
            jsonio.inputs_sha256([self.root / "none"])


class CatalogTests(Folder):
    def test_only_the_changed_cell_moves(self):
        header = ",".join(catalog.COLUMNS)
        row = {c: "" for c in catalog.COLUMNS} | {"id": "LD-01", "title": '"Tên, giả\r\nlập"',
                                                  "download_status": "da_tai", "status": "chua_xac_dinh"}
        other = row | {"id": "LD-02"}
        lines = [header, *(",".join(r[c] for c in catalog.COLUMNS) for r in (row, other))]
        path = self.root / "catalog.csv"
        path.write_bytes(("\ufeff" + "\r\n".join(lines) + "\r\n").encode("utf-8"))
        before = path.read_bytes()
        old = catalog.update_row(path, "LD-02", download_status="da_duyet")
        self.assertEqual(old["download_status"], "da_tai")
        head, _, tail = before.rpartition(b"da_tai")
        self.assertEqual(path.read_bytes(), head + b"da_duyet" + tail)
        for bad in (("LD-09", "da_duyet"), ("LD-01", "xong")):
            snapshot = path.read_bytes()
            with self.assertRaises(ValueError):
                catalog.update_row(path, bad[0], download_status=bad[1])
            self.assertEqual(path.read_bytes(), snapshot)


class EvidenceTests(unittest.TestCase):
    def test_quote(self):
        source = "Văn bản  này có\nhiệu lực[^3] từ\u00a0ngày 01/7/2099."
        self.assertTrue(evidence.contains_quote(source, "có hiệu lực từ ngày 01/7/2099"))
        self.assertTrue(evidence.contains_quote("Đie\u0302\u0300u mẫu", "Điều mẫu"))
        self.assertFalse(evidence.contains_quote(source, "Có hiệu lực"))
        self.assertFalse(evidence.contains_quote("ngày 11/7/2099", "1/7/2099"))

    def test_date(self):
        for quote, day in (("từ ngày 1 tháng 7 năm 2099", "2099-07-01"), ("kể từ 01/07/2099.", "2099-07-01"),
                           ("Ký ngày 02/01/2099, có hiệu lực từ ngày 01/7/2099", "2099-07-01"),
                           ("Ký ngày 02/01/2099, sửa ngày 03/01/2099", None),
                           ("từ ngày 31/02/2099", None), ("không có ngày", None)):
            with self.subTest(quote=quote):
                found = evidence.read_date(quote)
                self.assertEqual(found and found.isoformat(), day)

    def test_number(self):
        self.assertTrue(evidence.contains_number("Nghị định số 5/2099/ND-CP", "5/2099/NĐ-CP"))
        for quote in ("số 15/2099/NĐ-CP", "số 5/2099/NĐ-CPX", "số 5/2099/NĐ-CP-BS"):
            self.assertFalse(evidence.contains_number(quote, "5/2099/NĐ-CP"), quote)


PAGE = """<!-- saved from url=(0030)https://example.invalid/a -->
<html><head><style>p {Ngày hết hiệu lực: 01/01/2099}</style></head><body>
<script>Tình trạng hiệu lực: Hết hiệu lực</script>
<table><tr><td>Tình trạng hiệu lực:</td><td>Còn&nbsp;hiệu lực</td></tr></table>
<p>Ngày có hiệu lực: 01/07/2099</p>%s</body></html>"""


class HtmlTests(unittest.TestCase):
    def test_visible_labels(self):
        page = read_snapshot(PAGE % "", "vbpl")
        self.assertEqual((page.status, page.valid_from, page.valid_to, page.saved_from_url),
                         ("Còn hiệu lực", "01/07/2099", None, "https://example.invalid/a"))
        self.assertNotIn("Hết hiệu lực", page.text)

    def test_saved_from_comment_inside_the_page_is_page_content(self):
        page = read_snapshot("<html><body><p>x</p><!-- saved from url=(0005)https://a.invalid/ --></body>", "vbpl")
        self.assertIsNone(page.saved_from_url)

    def test_conflicting_or_odd_values_are_not_guessed(self):
        self.assertIsNone(read_snapshot(PAGE % "<p>Ngày có hiệu lực: 02/07/2099</p>", "vbpl").valid_from)
        self.assertIsNone(read_snapshot("<p>Ngày có hiệu lực: đang cập nhật</p>", "vbpl").valid_from)
        self.assertIsNone(read_snapshot("<p>Ngày hết hiệu lực:</p><p>Ngày ký: 01/01/2099</p>", "vbpl").valid_to)


class LocatorTests(unittest.TestCase):
    def test_overlap_of_positions(self):
        """R14 and the cases listed in T025."""
        for a, b, expected in (("d36k2", "d36k2", True), ("d36", "d36k2", True), ("d36k2-k4", "d36k3-k5", True),
                               ("d36k2-k4", "d36k2a", True), ("d36k2~3", "d36k2", True), ("d3", "d36", False),
                               ("d36k2", "d36k3", False), ("d36k2-k4", "d36k4a", False), ("d5k1pd", "d5k1pdd", False),
                               ("d5k1pa-pe", "d5k1pdd", True)):
            with self.subTest(a=a, b=b):
                self.assertEqual((overlaps(a, b), overlaps(b, a)), (expected, expected))


def chunk(doc, n=1, start="2099-01-01", end=None, text="h", **more):
    return {"chunk_id": f"{doc}#d{n}", "doc_id": doc, "content_hash": text, "valid_from": start,
            "valid_to": end, **more}


METAS = [{"doc_id": "a", "issued_date": "2098-01-01", "file_sha256": "1"},
         {"doc_id": "b", "issued_date": "2099-01-01", "file_sha256": "2", "consolidates": "a"}]


class DedupeTests(unittest.TestCase):
    def kept(self, *chunks):
        return [c["chunk_id"] for c in dedupe(list(chunks), METAS).chunks]

    def test_periods(self):
        self.assertEqual(self.kept(chunk("a"), chunk("b")), ["b#d1"])  # equal: the older text goes
        self.assertEqual(self.kept(chunk("a"), chunk("b", start="2099-02-01")), ["a#d1"])  # inside
        self.assertEqual(self.kept(chunk("a", end="2099-06-30"), chunk("b", start="2099-07-01")),
                         ["a#d1", "b#d1"])  # old law and new law
        self.assertEqual(self.kept(chunk("a", end="2099-06-30"), chunk("b", start="2099-02-01")),
                         ["a#d1", "b#d1"])  # only partly overlapping
        self.assertEqual(self.kept(chunk("a", end="2099-06-30"), chunk("b")), ["b#d1"])

    def test_equal_periods_go_by_issue_date_not_manifest_order(self):
        result = dedupe([chunk("b"), chunk("a")], [METAS[1], METAS[0]])
        self.assertEqual([c["chunk_id"] for c in result.chunks], ["b#d1"])

    def test_repeats_inside_one_document_stay(self):
        self.assertEqual(self.kept(chunk("a", 1), chunk("a", 2)), ["a#d1", "a#d2"])

    def test_tags_follow_the_kept_chunk(self):
        result = dedupe([chunk("a", contract_types=["x"]), chunk("b", contract_types=["y"])], METAS)
        self.assertEqual(sorted(result.chunks[0]["contract_types"]), ["x", "y"])

    def test_unrelated_documents_stay_and_are_counted(self):
        metas = [{"doc_id": "a", "issued_date": "2098-01-01", "file_sha256": "1"},
                 {"doc_id": "b", "issued_date": "2099-01-01", "file_sha256": "2"}]
        result = dedupe([chunk("a"), chunk("b")], metas)
        self.assertEqual(([c["chunk_id"] for c in result.chunks], result.dropped, result.cross_family_groups),
                         (["a#d1", "b#d1"], [], 1))

    def test_same_file_twice(self):
        metas = [METAS[0], METAS[1] | {"file_sha256": "1"}]
        self.assertEqual(list(duplicate_files(metas)), ["b"])


if __name__ == "__main__":
    unittest.main()
