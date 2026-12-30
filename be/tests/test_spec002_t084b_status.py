"""T084b tests for R19 status rules and v2_status (own valid_to, part valid_to, reschedules)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_report
from ingestion.v2_split import Options
from intake.html_text import SourcePage
from intake.status_rules import conclude_status
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase

_DOC, _ADMIN, _VBHN = "01_2099_ND-CP", "12_2099_QD-TTG", "04_VBHN-ABC"
_PAGE = f"{_DOC}__gia_lap__nguon.html"
_MARK = "2099-06-01"


def _proof(quote: str = "Điều khoản giả lập", file_name: str = "a.docx") -> dict:
    return {"method": "file_text", "evidence": quote, "evidence_file": file_name}


def _resched(effective: str = "2099-04-01", *, new_from: str | None = None, new_to: str | None = None,
             target: str = _DOC, locator: str | None = None, rel_id: str = "b" * 16,
             source: str = _ADMIN) -> dict:
    return {
        "relation_id": rel_id, "type": "reschedules", "source_doc_id": source, "source_locator": None,
        "target_doc_id": target, "target_locator": locator, "effective_from": effective,
        "new_valid_from": new_from, "new_valid_to": new_to,
        "provenance": _proof(f"Đổi ngày {target}", f"{source}.docx"),
    }


def _repeal(effective: str = "2099-05-01", locator: str | None = None) -> dict:
    return {
        "relation_id": "a" * 16, "type": "repeals", "source_doc_id": "02_2099_ND-CP", "source_locator": "d1",
        "target_doc_id": _DOC, "target_locator": locator, "effective_from": effective,
        "provenance": _proof("Bãi bỏ từ ngày", "02_2099_ND-CP.docx"),
    }


class StatusRulesT084bTests(unittest.TestCase):
    def test_own_valid_to_boundary_last_day_vs_day_after(self):
        end_proof = _proof("có hiệu lực đến hết ngày 01/6/2099")
        same = conclude_status(status_as_of="2099-06-01", catalog_status="con_hieu_luc",
                               valid_from="2099-01-01", valid_from_provenance=_proof(),
                               valid_to="2099-06-01", valid_to_provenance=end_proof)
        self.assertIsNone(same.status)

        after = conclude_status(status_as_of="2099-06-02", catalog_status="con_hieu_luc",
                                valid_from="2099-01-01", valid_from_provenance=_proof(),
                                valid_to="2099-06-01", valid_to_provenance=end_proof)
        self.assertEqual((after.status, after.valid_to, after.conflict), ("het_hieu_luc_toan_bo", "2099-06-01", False))
        self.assertEqual(after.basis[0].quote, end_proof["evidence"])

    def test_effective_exception_valid_to_boundary(self):
        exc = [{"locators": ["d2k2"], "valid_from": "2099-01-01", "valid_to": "2099-06-01",
                "provenance": _proof("Khoản 2 hết hiệu lực hết ngày 01/6/2099")}]
        same = conclude_status(status_as_of="2099-06-01", catalog_status="con_hieu_luc",
                               valid_from="2099-01-01", effective_exceptions=exc)
        self.assertIsNone(same.status)

        after = conclude_status(status_as_of="2099-06-02", catalog_status="con_hieu_luc",
                                valid_from="2099-01-01", effective_exceptions=exc)
        self.assertEqual((after.status, after.valid_to, after.conflict), ("het_hieu_luc_mot_phan", None, False))

    def test_reschedules_pull_earlier_and_push_later(self):
        earlier = _resched("2099-02-01", new_from="2099-04-01")
        out_early = conclude_status(status_as_of=_MARK, catalog_status="chua_co_hieu_luc",
                                    valid_from="2099-09-01", valid_from_provenance=_proof(), relations=[earlier])
        self.assertEqual(out_early.status, "con_hieu_luc")

        later = _resched("2099-02-01", new_from="2099-09-01")
        out_late = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                                   valid_from="2099-04-01", valid_from_provenance=_proof(), relations=[later])
        self.assertEqual(out_late.status, "chua_co_hieu_luc")

    def test_reschedules_extend_and_shorten_and_twice(self):
        ext = _resched("2099-04-01", new_to="2099-12-31", rel_id="c" * 16)
        kept = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                               valid_from="2099-01-01", valid_to="2099-05-01", valid_to_provenance=_proof(),
                               relations=[ext])
        self.assertIsNone(kept.status)

        short = _resched("2099-04-01", new_to="2099-05-31", rel_id="d" * 16)
        ended = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                                valid_from="2099-01-01", valid_to="2099-12-31", relations=[short])
        self.assertEqual((ended.status, ended.valid_to), ("het_hieu_luc_toan_bo", "2099-05-31"))

        r1 = _resched("2099-03-01", new_to="2099-05-01", rel_id="1" * 16)
        r2 = _resched("2099-04-01", new_to="2099-12-31", rel_id="2" * 16)
        self.assertIsNone(conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                                          valid_from="2099-01-01", relations=[r2, r1]).status)

        s1 = _resched("2099-02-01", new_from="2099-04-01", rel_id="3" * 16)
        s2 = _resched("2099-03-01", new_to="2099-05-31", rel_id="4" * 16)
        both = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                               valid_from="2099-09-01", relations=[s1, s2])
        self.assertEqual((both.status, both.valid_to), ("het_hieu_luc_toan_bo", "2099-05-31"))

    def test_position_reschedules_overrides_effective_exception(self):
        exc = [{"locators": ["d2k2"], "valid_from": "2099-01-01", "valid_to": "2099-05-01",
                "provenance": _proof("Khoản 2 hết hiệu lực hết ngày 01/5/2099")}]
        ext = _resched("2099-04-01", new_to="2099-12-31", locator="d2k2")
        self.assertIsNone(conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                                          valid_from="2099-01-01", effective_exceptions=exc, relations=[ext]).status)
        short = _resched("2099-04-01", new_to="2099-05-31", locator="d2k1")
        partly = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc",
                                 valid_from="2099-01-01", relations=[short])
        self.assertEqual(partly.status, "het_hieu_luc_mot_phan")

    def test_row_priority_and_page_conflict(self):
        r1 = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc", valid_to="2099-05-20",
                             valid_to_provenance=_proof(), relations=[_repeal("2099-05-01")])
        self.assertEqual((r1.status, r1.valid_to), ("het_hieu_luc_toan_bo", "2099-04-30"))

        page = SourcePage(text="", status="Còn hiệu lực")
        c1 = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc", valid_to="2099-05-20",
                             valid_to_provenance=_proof(), page=page, page_file=_PAGE)
        self.assertEqual((c1.status, c1.conflict), (None, True))
        exc = [{"locators": ["d2k2"], "valid_from": "2099-01-01", "valid_to": "2099-05-20", "provenance": _proof()}]
        c2 = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc", valid_from="2099-01-01",
                             effective_exceptions=exc, page=page, page_file=_PAGE)
        self.assertEqual((c2.status, c2.conflict), (None, True))

        # Two reschedules on the exact same effective_from with different new dates conflict.
        r1 = _resched("2099-04-01", new_from="2099-05-01", rel_id="1" * 16)
        r2 = _resched("2099-04-01", new_from="2099-06-01", rel_id="2" * 16, source="13_2099_QD-TTG")
        c3 = conclude_status(status_as_of=_MARK, catalog_status="con_hieu_luc", relations=[r1, r2])
        self.assertEqual((c3.status, c3.conflict), (None, True))


class IngestionV2StatusT084bTests(BuildCase):
    def _stored(self, status="con_hieu_luc", doc_id=_DOC, **changes):
        meta = self.add(doc_id, **changes)
        meta["status"] = status
        meta["provenance"]["status"] = meta["provenance"]["valid_from"]
        if meta["valid_to"]:
            meta["provenance"]["valid_to"] = meta["provenance"]["valid_from"]
        return meta

    def _outdated(self, *metas, relations=(), day=date(2099, 6, 1)):
        result = self.build(*metas, relations=list(relations))
        self.assertEqual(result.blocked_lines, [])
        return v2_report.build_report(
            result, catalog=[], as_of=day, chunks_sha256="0", options=Options()
        )["status_outdated"]

    def test_v2_status_handles_own_valid_to_part_valid_to_and_reschedules(self):
        doc_end = self._stored(valid_from="2099-01-01", valid_to="2099-06-01")
        self.assertEqual(self._outdated(doc_end, day=date(2099, 6, 1)), [])
        [row] = self._outdated(doc_end, day=date(2099, 6, 2))
        self.assertEqual((row["concluded"], row["valid_to"]), ("het_hieu_luc_toan_bo", "2099-06-01"))

        exc = [{"locators": ["d2"], "valid_from": "2099-01-01", "valid_to": "2099-06-01", "provenance": _proof()}]
        doc_part = self._stored(valid_from="2099-01-01", effective_exceptions=exc)
        self.assertEqual(self._outdated(doc_part, day=date(2099, 6, 1)), [])
        [part] = self._outdated(doc_part, day=date(2099, 6, 2))
        self.assertEqual(part["concluded"], "het_hieu_luc_mot_phan")

        vbhn = self._stored("chua_co_hieu_luc", _VBHN, doc_type="vbhn", is_consolidated=True, consolidates=_DOC,
                            consolidated_through=["02_2099_ND-CP"], valid_from="2099-09-01",
                            provenance={**fm.document_meta(_VBHN)["provenance"],
                                        "consolidates": _proof(_DOC), "consolidated_through": _proof("02_2099_ND-CP")})
        early = _resched("2099-02-01", new_from="2099-04-01")
        [v_row] = self._outdated(vbhn, relations=[early], day=date(2099, 6, 1))
        self.assertEqual((v_row["doc_id"], v_row["concluded"]), (_VBHN, "con_hieu_luc"))


if __name__ == "__main__":
    unittest.main()
