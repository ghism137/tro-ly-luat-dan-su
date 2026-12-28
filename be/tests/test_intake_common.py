"""Spec 002 T005, research R9: deterministic, atomic output and input fingerprints."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake.jsonio import inputs_sha256, write_bytes_atomic, write_json, write_jsonl


class TempDir(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def names(self) -> list[str]:
        return sorted(p.name for p in self.root.iterdir())


class WriteTests(TempDir):
    def test_same_data_same_bytes(self):
        target = self.root / "sub" / "a.json"
        write_json(target, {"b": 1, "a": "Điều"})
        first = target.read_bytes()
        self.assertEqual(first, '{\n  "a": "Điều",\n  "b": 1\n}\n'.encode("utf-8"))
        write_json(target, {"a": "Điều", "b": 1})
        self.assertEqual(target.read_bytes(), first)

    def test_jsonl_keeps_row_order_and_one_row_per_line(self):
        target = self.root / "a.jsonl"
        rows = [{"z": 2, "a": "x\u2028y\x85z\nw"}, {"a": 1}]
        write_jsonl(target, iter(rows))
        raw = target.read_bytes()
        self.assertNotIn(b"\r", raw)
        lines = raw.decode("utf-8").splitlines()
        self.assertEqual([json.loads(line) for line in lines], rows)
        self.assertTrue(lines[0].startswith('{"a": '))
        write_jsonl(target, [])
        self.assertEqual(target.read_bytes(), b"")

    def test_failure_keeps_the_old_file_and_no_temporary_file(self):
        target = self.root / "a.json"
        write_json(target, {"a": 1})
        old = target.read_bytes()
        for value, error in [({"a": object()}, TypeError), ({"a": float("nan")}, ValueError), ("\ud800", ValueError)]:
            with self.subTest(value=repr(value)), self.assertRaises(error):
                write_json(target, value)
        with self.assertRaises(TypeError):
            write_jsonl(target, [{"a": 2}, {"a": object()}])
        for step in ("os.replace", "os.fsync"):
            with self.subTest(step=step), mock.patch(f"intake.jsonio.{step}", side_effect=OSError("x")):
                with self.assertRaises(OSError):
                    write_bytes_atomic(target, b"new")
        self.assertEqual(target.read_bytes(), old)
        self.assertEqual(self.names(), ["a.json"])


class FingerprintTests(TempDir):
    def make(self, relative: str, data: bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_folder_and_order_do_not_count(self):
        first = [self.make("one/a.docx", b"A"), self.make("one/b.html", b"B")]
        second = [self.make("two/deep/b.html", b"B"), self.make("two/a.docx", b"A")]
        digest = inputs_sha256(first)
        self.assertRegex(digest, r"^[0-9a-f]{64}$")
        self.assertEqual(inputs_sha256(second), digest)

    def test_content_name_and_count_do_count(self):
        a, b = self.make("a", b"A"), self.make("b", b"B")
        base = inputs_sha256([a, b])
        self.assertNotEqual(inputs_sha256([a]), base)
        self.assertNotEqual(inputs_sha256([a, self.make("c", b"B")]), base)
        self.assertNotEqual(inputs_sha256([self.make("x/a", b"B"), self.make("x/b", b"A")]), base)
        with self.assertRaises(FileNotFoundError):
            inputs_sha256([a, self.root / "missing"])


if __name__ == "__main__":
    unittest.main()
