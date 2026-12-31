"""Schema tests for T085a: ends_guidance, continues, unaffected_by, resolves, guidance_pending, report codes."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jsonschema import Draft202012Validator

from intake.schemas import load_schemas, registry, validate
from tests import fixtures_b4 as f
from tests import fixtures_manifest as fm

_HUMAN = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-30", "evidence": "Câu trích"}
_RESOLVES = {"change": "0123456789abcdef", "from": "2099-06-01"}


def _refs(node):
    if isinstance(node, dict):
        if isinstance(node.get("$ref"), str):
            yield node["$ref"]
        for value in node.values():
            yield from _refs(value)
    elif isinstance(node, list):
        for value in node:
            yield from _refs(value)


def _chunk(**changes) -> dict:
    base = {
        "chunk_id": "01_2099_ND-CP#d1", "doc_id": "01_2099_ND-CP", "content": "Nội dung mẫu.",
        "char_start": 0, "char_end": 13, "valid_from": "2099-03-01", "valid_to": None,
        "has_table": False, "groups": ["*"], "domain": "chung", "content_hash": "a" * 64,
        "text_source": "docx", "parser_version": "structure-1", "chunk_method": "structure",
    }
    return base | changes


class GuidanceSchemaTests(unittest.TestCase):
    def test_all_schemas_valid_and_refs_resolve(self):
        for name, schema in load_schemas().items():
            with self.subTest(schema=name):
                Draft202012Validator.check_schema(schema)
                resolver = registry().resolver(base_uri=schema["$id"])
                for ref in _refs(schema):
                    self.assertIsNotNone(resolver.lookup(ref).contents)

    def test_existing_records_still_valid(self):
        self.assertEqual(validate("relation.schema.json", fm.relation()), [])
        self.assertEqual(validate("chunk.schema.json", _chunk()), [])
        self.assertEqual(validate("report.schema.json", f.report()), [])

    def test_ends_guidance_and_continues_valid_and_missing_fields_rejected(self):
        base = {"source_doc_id": "02_2099_ND-CP", "source_locator": None, "target_doc_id": "01_2099_ND-CP",
                "target_locator": "d1", "effective_from": "2099-06-01", "resolves": _RESOLVES, "provenance": _HUMAN}
        for kind in ("ends_guidance", "continues"):
            row = {"type": kind, **base}
            self.assertEqual(validate("proposed-relation.schema.json", row), [])
            self.assertEqual(validate("relation.schema.json", row | {"relation_id": "a" * 16}), [])
            no_res = {k: v for k, v in row.items() if k != "resolves"}
            self.assertTrue(validate("proposed-relation.schema.json", no_res))
            self.assertTrue(validate("relation.schema.json", no_res | {"relation_id": "a" * 16}))
            bad_res = row | {"resolves": {"change": "bad", "from": "2099-06-01"}}
            self.assertTrue(validate("relation.schema.json", bad_res | {"relation_id": "a" * 16}))

        # ends_guidance needs effective_from; continues allows effective_from=None and effective_to
        self.assertTrue(validate("relation.schema.json",
                                 {"type": "ends_guidance", **base, "effective_from": None, "relation_id": "a" * 16}))
        self.assertEqual(validate("relation.schema.json",
                                  {"type": "continues", **base, "effective_from": None, "effective_to": "2099-12-31",
                                   "resolves": {"change": None, "from": "2099-06-01"}, "relation_id": "a" * 16}), [])
        self.assertTrue(validate("relation.schema.json",
                                 {"type": "ends_guidance", **base, "effective_to": "2099-12-31",
                                  "relation_id": "a" * 16}))
        self.assertTrue(validate("relation.schema.json", {**fm.relation(), "resolves": _RESOLVES}))

    def test_unaffected_by_only_on_guides_and_requires_fields(self):
        entry = {"resolves": _RESOLVES, "note": "Không ảnh hưởng", "checked_at": "2099-05-30"}
        guides = {**fm.relation(), "type": "guides", "effective_from": None, "unaffected_by": [entry]}
        self.assertEqual(validate("relation.schema.json", guides), [])
        prop = {k: v for k, v in guides.items() if k != "relation_id"}
        self.assertEqual(validate("proposed-relation.schema.json", prop), [])
        self.assertTrue(validate("relation.schema.json", {**fm.relation(), "unaffected_by": [entry]}))
        for bad in ({"resolves": _RESOLVES, "note": "", "checked_at": "2099-05-30"},
                    {"resolves": _RESOLVES, "note": "ok"},
                    {"note": "ok", "checked_at": "2099-05-30"}):
            self.assertTrue(validate("relation.schema.json", guides | {"unaffected_by": [bad]}))

    def test_chunk_guidance_pending_and_report_codes(self):
        good = _chunk(guidance_pending={"from": "2099-06-01", "guides": "0" * 16, "change": "1" * 16})
        self.assertEqual(validate("chunk.schema.json", good), [])
        self.assertEqual(validate("chunk.schema.json", _chunk(
            guidance_pending={"from": "2099-06-01", "guides": "0" * 16, "change": None})), [])
        self.assertTrue(validate("chunk.schema.json", _chunk(
            guidance_pending={"from": "2099-06-01", "guides": "0" * 16})))

        rep = f.report()
        rep["items"] = [
            {"kind": "document", "key": "guides", "code": "guides_missing", "severity": "block", "detail": "x"},
            {"kind": "document", "key": "guides|01_2099_ND-CP", "code": "guides_unlisted", "severity": "block",
             "detail": "y"},
            {"kind": "relation", "key": "guides|a#|b#", "code": "guidance_affected", "severity": "warn", "detail": "z"},
        ]
        self.assertEqual(validate("report.schema.json", rep), [])


if __name__ == "__main__":
    unittest.main()
