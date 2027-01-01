"""T084b chunk tests: reschedules, effective_exceptions.valid_to, retroactive applies_from, and byte stability."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_DOC, _AMEND, _ADMIN, _VBHN = "01_2099_ND-CP", "02_2099_ND-CP", "12_2099_QD-TTG", "04_VBHN-ABC"
_BASE = "2099-03-01"
_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TXT,
          "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}")
_R1, _R2, _R3 = "1" * 16, "2" * 16, "3" * 16


def _quote(text: str = "Điều khoản giả lập", file_name: str = "a.docx") -> dict:
    return {"method": "file_text", "evidence": text, "evidence_file": file_name}


def _exc(v_from: str, *locs: str, v_to: str | None = None) -> dict:
    item = {"locators": list(locs), "valid_from": v_from, "provenance": _quote()}
    return item if v_to is None else {**item, "valid_to": v_to}


def _resched(effective: str = "2099-02-01", *, new_from: str | None = None, new_to: str | None = None,
             target: str = _DOC, locator: str | None = None, rel_id: str = _R1) -> dict:
    return {
        "relation_id": rel_id, "type": "reschedules", "source_doc_id": _ADMIN, "source_locator": None,
        "target_doc_id": target, "target_locator": locator, "effective_from": effective,
        "new_valid_from": new_from, "new_valid_to": new_to,
        "provenance": _quote(f"Đổi ngày {target}", f"{_ADMIN}.docx"),
    }


def _retro(applies_from: str, locs: list[str] | None = None, condition: str | None = None) -> dict:
    return {"locators": locs, "applies_from": applies_from, "condition": condition, "provenance": _quote()}


class RescheduleChunkTests(BuildCase):
    def _by_loc(self, result, doc_id: str = _DOC) -> dict[str, dict]:
        self.assertEqual(result.blocked_lines, [])
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        found = {c["chunk_id"].split("#")[1]: c for c in result.chunks if c["doc_id"] == doc_id}
        self.assertTrue(found, f"no chunks for {doc_id}; blocked={result.blocked}")
        return found

    def _doc_with_end(self, valid_to: str = "2099-08-01") -> dict:
        doc = self.add(_DOC, docx(*_LINES), valid_to=valid_to)
        doc["provenance"]["valid_to"] = doc["provenance"]["valid_from"]
        return doc

    def test_reschedule_twice_earlier_later_extend_shorten_and_meta_kept(self):
        r_early = _resched("2099-02-01", new_from="2099-01-15", rel_id=_R1)
        r_late = _resched("2099-02-15", new_from="2099-06-01", rel_id=_R2)
        doc = self._doc_with_end("2099-08-01")
        res = self.build(doc, relations=[r_late, r_early])
        self.assertEqual(doc["valid_from"], _BASE)
        for c in self._by_loc(res).values():
            self.assertEqual((c["valid_from"], c["valid_to"]), ("2099-06-01", "2099-08-01"))

        r_pull = _resched("2099-02-01", new_from="2099-01-15", rel_id=_R1)
        r_ext = _resched("2099-03-01", new_to="2099-12-31", rel_id=_R2)
        res2 = self.build(self._doc_with_end("2099-08-01"), relations=[r_pull, r_ext])
        for c in self._by_loc(res2).values():
            self.assertEqual((c["valid_from"], c["valid_to"]), ("2099-01-15", "2099-12-31"))

        r_short = _resched("2099-02-01", new_to="2099-05-31")
        res3 = self.build(self.add(_DOC, docx(*_LINES)), relations=[r_short])
        for c in self._by_loc(res3).values():
            self.assertEqual((c["valid_from"], c["valid_to"]), (_BASE, "2099-05-31"))

    def test_whole_reschedule_keeps_clause_exception_unless_targeted(self):
        doc = self.add(_DOC, docx(*_LINES), effective_exceptions=[_exc("2099-04-15", "d2k2", v_to="2099-07-31")])
        whole = _resched("2099-02-01", new_from="2099-06-01", new_to="2099-12-31", rel_id=_R1)
        res = self.build(doc, relations=[whole])
        chunks = self._by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual((chunks["d1"]["valid_from"], chunks["d1"]["valid_to"]), ("2099-06-01", "2099-12-31"))
        self.assertEqual((chunks["d2k2"]["valid_from"], chunks["d2k2"]["valid_to"]), ("2099-04-15", "2099-07-31"))

        targeted = _resched("2099-02-15", new_from="2099-09-01", new_to="2099-10-31", locator="d2k2", rel_id=_R2)
        res2 = self.build(doc, relations=[whole, targeted])
        chunks2 = self._by_loc(res2)
        self.assertEqual((chunks2["d2k2"]["valid_from"], chunks2["d2k2"]["valid_to"]), ("2099-09-01", "2099-10-31"))
        self.assertEqual((chunks2["d2k1"]["valid_from"], chunks2["d2k1"]["valid_to"]), ("2099-06-01", "2099-12-31"))

    def test_reschedule_before_amendment_and_reaches_vbhn(self):
        orig = self.add(_DOC, docx(*_LINES), issued_date="2099-01-01")
        vbhn = self.add(_VBHN, docx(*_LINES), doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                        consolidated_through=[_AMEND], issued_date="2099-08-01",
                        provenance={**fm.document_meta(_VBHN)["provenance"],
                                    "consolidates": _quote(_DOC), "consolidated_through": _quote(_AMEND)})
        amd = fm.relation(_R2, type="amends", source_doc_id=_AMEND, target_doc_id=_DOC,
                          target_locator="d2k2", effective_from="2099-07-01")
        resched = _resched("2099-02-01", new_from="2099-05-01", new_to="2099-12-31", rel_id=_R1)
        res = self.build(orig, vbhn, relations=[amd, resched])
        self.assertEqual(res.blocked, [])
        v_chunks = self._by_loc(res, _VBHN)
        self.assertEqual((v_chunks["d1"]["valid_from"], v_chunks["d1"]["valid_to"]), ("2099-05-01", "2099-12-31"))
        self.assertEqual((v_chunks["d2k2"]["valid_from"], v_chunks["d2k2"]["valid_to"]), ("2099-07-01", "2099-12-31"))
        o_chunks = self._by_loc(res, _DOC)
        self.assertEqual((o_chunks["d2k2"]["valid_from"], o_chunks["d2k2"]["valid_to"]), ("2099-05-01", "2099-06-30"))

    def test_missing_reschedule_target_warns_like_suspends(self):
        for loc in ("d99", "d2k9"):
            with self.subTest(loc=loc):
                res = self.build(self.add(_DOC, docx(*_LINES)), relations=[_resched(new_to="2099-12-31", locator=loc)])
                self.assertTrue(any(w["code"] == "relation_target_not_found" and w["detail"] == _R1
                                    for w in res.warnings))

    def test_reschedule_conflict_and_inverted_dates_block(self):
        r1 = _resched("2099-02-01", new_from="2099-05-01", rel_id=_R1)
        r2 = _resched("2099-02-01", new_from="2099-06-01", rel_id=_R2)
        conflict = self.build(self.add(_DOC, docx(*_LINES)), relations=[r1, r2])
        self.assertEqual(conflict.blocked_lines, [])
        self.assertEqual([b.doc_id for b in conflict.blocked], [_DOC])

        inverted = self.build(self._doc_with_end("2099-04-01"),
                              relations=[_resched("2099-02-01", new_from="2099-06-01")])
        self.assertEqual(inverted.blocked_lines, [])
        self.assertEqual([b.doc_id for b in inverted.blocked], [_DOC])


class PartExpiryAndRetroactiveChunkTests(BuildCase):
    def _by_loc(self, result, doc_id: str = _DOC) -> dict[str, dict]:
        self.assertEqual(result.blocked_lines, [])
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        found = {c["chunk_id"].split("#")[1]: c for c in result.chunks if c["doc_id"] == doc_id}
        self.assertTrue(found, f"no chunks for {doc_id}; blocked={result.blocked}")
        return found

    def test_part_valid_to_in_middle_of_article_splits_and_dates_only_that_clause(self):
        doc = self.add(_DOC, docx(*_LINES), effective_exceptions=[_exc(_BASE, "d2k2", v_to="2099-05-31")])
        res = self.build(doc)
        chunks = self._by_loc(res)
        self.assertEqual(sorted(chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual((chunks["d2k2"]["valid_from"], chunks["d2k2"]["valid_to"]), (_BASE, "2099-05-31"))
        for loc in ("d1", "d2k1", "d2k3"):
            self.assertIsNone(chunks[loc]["valid_to"])

    def test_retroactive_whole_doc_and_single_clause_keep_valid_from_and_old_valid_to(self):
        whole = self.add(_DOC, docx(*_LINES), retroactive=[_retro("2099-01-01")])
        res_whole = self.build(whole)
        for c in self._by_loc(res_whole).values():
            self.assertEqual((c["valid_from"], c["applies_from"]), (_BASE, "2099-01-01"))

        old_doc = self.add(_DOC, docx(*_LINES), valid_from="2098-01-01", issued_date="2098-01-01")
        new_doc = self.add(_AMEND, docx(*_LINES), valid_from="2099-05-01", issued_date="2099-04-01",
                           retroactive=[_retro("2099-01-15", ["d2k2"], "người nghỉ việc trước ngày 01/5/2099")])
        rep = fm.relation(_R1, type="replaces", source_doc_id=_AMEND, target_doc_id=_DOC,
                          target_locator="d2k2", effective_from="2099-05-01")
        res = self.build(old_doc, new_doc, relations=[rep])
        new_chunks = self._by_loc(res, _AMEND)
        self.assertEqual(sorted(new_chunks), ["d1", "d2k1", "d2k2", "d2k3"])
        self.assertEqual((new_chunks["d2k2"]["valid_from"], new_chunks["d2k2"]["applies_from"]),
                         ("2099-05-01", "2099-01-15"))
        for loc in ("d1", "d2k1", "d2k3"):
            self.assertNotIn("applies_from", new_chunks[loc])
        old_chunks = self._by_loc(res, _DOC)
        self.assertEqual(old_chunks["d2k2"]["valid_to"], "2099-04-30")
        self.assertNotIn("applies_from", old_chunks["d2k2"])

    def test_vbhn_consolidated_amending_does_not_receive_applies_from(self):
        orig = self.add(_DOC, docx(*_LINES), issued_date="2098-01-01", valid_from="2098-01-01")
        amender = self.add(_AMEND, docx(*_LINES), issued_date="2099-04-01", valid_from="2099-05-01",
                           retroactive=[_retro("2099-01-01", ["d2k2"])])
        vbhn = self.add(_VBHN, docx(*_LINES), doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                        consolidated_through=[_AMEND], issued_date="2099-06-01", valid_from="2098-01-01",
                        provenance={**fm.document_meta(_VBHN)["provenance"],
                                    "consolidates": _quote(_DOC), "consolidated_through": _quote(_AMEND)})
        amd = fm.relation(_R1, type="amends", source_doc_id=_AMEND, target_doc_id=_DOC,
                          target_locator="d2k2", effective_from="2099-05-01")
        res = self.build(orig, amender, vbhn, relations=[amd])
        self.assertEqual(self._by_loc(res, _AMEND)["d2k2"]["applies_from"], "2099-01-01")
        for c in self._by_loc(res, _VBHN).values():
            self.assertNotIn("applies_from", c)
        self.assertEqual(self._by_loc(res, _VBHN)["d2k2"]["valid_from"], "2099-05-01")

    def test_missing_retroactive_locator_warns(self):
        doc = self.add(_DOC, docx(*_LINES), retroactive=[_retro("2099-01-01", ["d2k9"])])
        res = self.build(doc)
        self.assertTrue(any(w["code"] == "retroactive_target_not_found" and w["detail"] == "d2k9"
                            for w in res.warnings))

    def test_point_boundary_lead_cut_and_earliest_retroactive(self):
        lines = ("Điều 2. Quy tắc mẫu", "Khoản này áp dụng cho các trường hợp sau đây:",
                 f"1. {_TXT}", f"2. {_TXT}", "a) Trường hợp mẫu một;", "b) Trường hợp mẫu hai.", f"3. {_TXT}")
        doc = self.add(_DOC, docx(*lines),
                       effective_exceptions=[_exc(_BASE, "d2k2pb", v_to="2099-05-31")],
                       retroactive=[_retro("2099-02-01"), _retro("2099-01-10", ["d2k1"])])
        res = self.build(doc)
        chunks = self._by_loc(res)
        self.assertIn("d2~1", chunks)
        self.assertNotIn("valid_to_missing", chunks["d2~1"])
        self.assertEqual((chunks["d2~1"]["applies_from"], chunks["d2k1"]["applies_from"]), ("2099-02-01", "2099-01-10"))
        self.assertEqual((chunks["d2k2pb"]["valid_to"], chunks["d2k2pa"]["valid_to"]), ("2099-05-31", None))

    def test_deterministic_and_byte_identical_when_without_three_forms(self):
        doc = self.add(_DOC, docx(*_LINES), effective_exceptions=[_exc("2099-07-01", "d2k2")])
        rel = fm.relation(_R1, type="amends", target_locator="d2k3", effective_from="2099-08-01")
        first = self.build(doc, relations=[rel])
        second = self.build(doc, relations=[rel])
        b1 = (json.dumps(first.chunks, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
        b2 = (json.dumps(second.chunks, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode("utf-8")
        self.assertEqual(b1, b2)
        for c in first.chunks:
            self.assertNotIn("applies_from", c)


if __name__ == "__main__":
    unittest.main()
