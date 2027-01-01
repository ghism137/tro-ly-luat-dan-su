"""T092 part B, item 2: relations of a rescheduled amender take effect on its new date (research R12, FR-041)."""

from __future__ import annotations

import sys
import unittest
from datetime import date
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ingestion import v2_report
from ingestion.v2_guidance import b4_guidance_affected
from ingestion.v2_guidance_dates import primary_changes
from intake.b4_guidance_decisions import check_batch_guidance_decisions
from intake.schemas import validate
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

_LAW, _ACT, _GUIDE = "01_2099_ND-CP", "02_2099_ND-CP", "06_2099_ND-CP"
_VBHN, _ADMIN = "04_VBHN-ABC", "12_2099_QD-TTG"
_R1, _R2, _R3, _R4, _G1 = "1" * 16, "2" * 16, "3" * 16, "4" * 16, "a" * 16
_TXT = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử."
_LINES = ("Điều 1. Phạm vi mẫu", _TXT,
          "Điều 2. Đối tượng mẫu", f"1. {_TXT}", f"2. {_TXT}", f"3. {_TXT}")
_OLD = "2099-06-01"


def _quote(text: str = "Điều khoản giả lập", file_name: str = "a.docx") -> dict:
    return {"method": "file_text", "evidence": text, "evidence_file": file_name}


def _amend(rel_id: str = _R1, loc: str | None = "d2k1", day: str = _OLD, src_loc: str | None = "d1",
           rtype: str = "amends") -> dict:
    return fm.relation(rel_id, type=rtype, source_doc_id=_ACT, source_locator=src_loc, target_doc_id=_LAW,
                       target_locator=loc, effective_from=day)


def _resched(new_from: str, effective: str = "2099-02-01", locator: str | None = None, rel_id: str = _R3) -> dict:
    return {"relation_id": rel_id, "type": "reschedules", "source_doc_id": _ADMIN, "source_locator": None,
            "target_doc_id": _ACT, "target_locator": locator, "effective_from": effective,
            "new_valid_from": new_from, "new_valid_to": None,
            "provenance": _quote(f"Đổi ngày {_ACT}", f"{_ADMIN}.docx")}


def _exception(valid_from: str, *locators: str, valid_to: str | None = None) -> dict:
    out = {"locators": list(locators), "valid_from": valid_from, "provenance": _quote()}
    return out if valid_to is None else {**out, "valid_to": valid_to}


_GUIDES = {"relation_id": _G1, "type": "guides", "source_doc_id": _GUIDE, "source_locator": "d2",
           "target_doc_id": _LAW, "target_locator": "d2", "effective_from": None,
           "provenance": _quote("Hướng dẫn mẫu", f"{_GUIDE}.docx")}
_CONTINUES = {"relation_id": _R4, "type": "continues", "source_doc_id": _ADMIN, "source_locator": None,
              "target_doc_id": _GUIDE, "target_locator": None, "effective_from": None,
              "resolves": {"change": _R1, "from": _OLD},
              "provenance": {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-05-30",
                             "evidence": "Công bố mẫu"}}


class _Case(BuildCase):
    def _law(self) -> dict:
        return self.add(_LAW, docx(*_LINES), issued_date="2099-01-01")

    def _actor(self, **changes) -> dict:
        return self.add(_ACT, docx(*_LINES), **{"valid_from": _OLD, **changes})

    def _merged(self) -> dict:
        return self.add(_VBHN, docx(*_LINES), doc_type="vbhn", is_consolidated=True, consolidates=_LAW,
                        consolidated_through=[_ACT], issued_date="2099-08-01",
                        provenance={**fm.document_meta(_VBHN)["provenance"],
                                    "consolidates": _quote(_LAW), "consolidated_through": _quote(_ACT)})

    def _guide(self) -> dict:
        return self.add(_GUIDE, docx(*_LINES), valid_from="2099-04-01", issued_date="2099-04-01")

    def _run(self, *records, relations):
        result = self.build(*records, relations=relations)
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        for chunk in result.chunks:
            self.assertEqual(validate("chunk.schema.json", chunk), [])
        return result

    def _dates(self, result, doc_id: str) -> dict[str, tuple[str, str | None]]:
        return {c["chunk_id"].split("#")[1]: (c["valid_from"], c["valid_to"])
                for c in result.chunks if c["doc_id"] == doc_id}


class ChunkDateTests(_Case):
    def test_old_clause_closes_and_new_one_opens_on_the_new_day(self):
        for new, last in (("2099-09-01", "2099-08-31"), ("2099-05-01", "2099-04-30")):
            with self.subTest(new=new):
                relations = [_amend(), _resched(new)]
                result = self._run(self._law(), self._actor(), self._merged(), relations=relations)
                self.assertEqual(self._dates(result, _LAW)["d2k1"], ("2099-03-01", last))
                self.assertEqual(self._dates(result, _LAW)["d2k2-k3"], ("2099-03-01", None))
                self.assertEqual(self._dates(result, _VBHN)["d2k1"][0], new)
                self.assertEqual({day for day, _ in self._dates(result, _ACT).values()}, {new})

    def test_relations_file_is_not_rewritten_and_line_order_does_not_matter(self):
        relations = [_amend(), _resched("2099-09-01")]
        first = self._run(self._law(), self._actor(), relations=relations)
        stored = (self.folder / "relations.jsonl").read_bytes()
        self.assertIn(_OLD.encode(), stored)
        again = self._run(self._law(), self._actor(), relations=relations)
        self.assertEqual((self.folder / "relations.jsonl").read_bytes(), stored)
        swapped = self._run(self._law(), self._actor(), relations=relations[::-1])
        self.assertEqual(first.chunks, again.chunks)
        self.assertEqual(first.chunks, swapped.chunks)

    def test_moved_twice_takes_the_latest_decision(self):
        relations = [_amend(), _resched("2099-11-01", "2099-02-15", rel_id=_R4), _resched("2099-09-01")]
        result = self._run(self._law(), self._actor(), relations=relations)
        self.assertEqual(self._dates(result, _LAW)["d2k1"], ("2099-03-01", "2099-10-31"))

    def test_relation_with_its_own_date_keeps_it(self):
        own = _amend(_R2, "d2k2", "2099-07-01")  # its quote stated another day than the general one
        excepted = _amend(_R4, "d2k3", _OLD, src_loc="d2k2")  # its source position has a date of its own
        actor = self._actor(effective_exceptions=[_exception("2099-06-15", "d2k2")])
        result = self._run(self._law(), actor, relations=[_amend(), own, excepted, _resched("2099-09-01")])
        dates = self._dates(result, _LAW)
        self.assertEqual(dates["d2k1"][1], "2099-08-31")
        self.assertEqual(dates["d2k2"][1], "2099-06-30")
        self.assertEqual(dates["d2k3"][1], "2099-05-31")

    def test_exception_that_only_ends_a_position_does_not_pin_its_relation(self):
        actor = self._actor(effective_exceptions=[_exception(_OLD, "d1", valid_to="2099-12-31")])
        result = self._run(self._law(), actor, relations=[_amend(), _resched("2099-09-01")])
        self.assertEqual(self._dates(result, _LAW)["d2k1"][1], "2099-08-31")

    def test_one_position_of_the_amender_moved_moves_only_its_relations(self):
        inside = _amend(_R1, "d2k1", src_loc="d2k1")
        outside = _amend(_R2, "d2k2", src_loc="d1")
        unknown = _amend(_R4, "d2k3", src_loc=None)
        relations = [inside, outside, unknown, _resched("2099-09-01", locator="d2")]
        dates = self._dates(self._run(self._law(), self._actor(), relations=relations), _LAW)
        self.assertEqual(dates["d2k1"][1], "2099-08-31")
        self.assertEqual(dates["d2k2"][1], "2099-05-31")
        self.assertEqual(dates["d2k3"][1], "2099-05-31")

    def test_whole_repeal_closes_the_target_the_day_before_the_new_one(self):
        repeal = _amend(loc=None, rtype="repeals")
        result = self._run(self._law(), self._actor(), relations=[repeal, _resched("2099-09-01")])
        self.assertEqual({end for _, end in self._dates(result, _LAW).values()}, {"2099-08-31"})

    def test_end_the_status_step_wrote_in_the_target_moves_with_the_repeal(self):
        repeal = _amend(loc=None, rtype="repeals")
        written = repeal["provenance"]  # B5 copies the quote of the relation into the meta of the target (FR-029)
        for evidence_file, last in ((written["evidence_file"], "2099-08-31"), (None, "2099-05-31")):
            with self.subTest(own_text=evidence_file is None):
                law = self._law()
                proof = {**written, "evidence_file": evidence_file or law["file_name"]}
                law = {**law, "valid_to": "2099-05-31", "provenance": {**law["provenance"], "valid_to": proof}}
                result = self._run(law, self._actor(), relations=[repeal, _resched("2099-09-01")])
                self.assertEqual({end for _, end in self._dates(result, _LAW).values()}, {last})
                self.assertIn(b"2099-05-31", (self.folder / "manifest.jsonl").read_bytes())


class GuidanceDayTests(_Case):
    def _report(self, result) -> dict:
        return v2_report.build_report(result, catalog=[], as_of=date(2099, 8, 1), chunks_sha256="0",
                                      options=v2_report.Options())

    def test_day_d_moves_and_a_decision_on_the_old_day_stops_matching(self):
        records = (self._law(), self._actor(), self._guide())
        before = self._run(*records, relations=[_GUIDES, _amend(), _CONTINUES])
        self.assertEqual(before.guidance_pending, [])
        after = self._run(*records, relations=[_GUIDES, _amend(), _CONTINUES, _resched("2099-09-01")])
        self.assertEqual([(x["locator"], x["change"], x["from"]) for x in after.guidance_pending],
                         [("d2", _R1, "2099-09-01")])
        self.assertEqual([x["days_remaining"] for x in self._report(after)["guidance_pending"]], [31])
        marked = [c["guidance_pending"]["from"] for c in after.chunks if "guidance_pending" in c]
        self.assertEqual(set(marked), {"2099-09-01"})

    def test_report_gaps_use_the_new_day(self):
        # Only the merged text is stored. On 1 August its new clause is still to come, as the change was moved.
        records = (self._actor(), self._merged())
        result = self._run(*records, relations=[_amend(), _resched("2099-09-01")])
        self.assertEqual([x["effective_from"] for x in self._report(result)["current_text_missing"]], ["2099-09-01"])
        stays = self._run(*records, relations=[_amend()])
        self.assertEqual(self._report(stays)["current_text_missing"], [])

    def test_b4_reads_the_same_day(self):
        law, actor, guide = self._law(), self._actor(), self._guide()
        metas = {m["doc_id"]: m for m in (law, actor, guide)}
        relations = [_GUIDES, _amend(), _resched("2099-09-01")]
        changes = primary_changes(metas, relations)
        self.assertEqual([c.from_date for c in changes if c.change_id == _R1], ["2099-09-01"])
        self.assertEqual(relations[1]["effective_from"], _OLD)  # the input is left as it was
        inputs = SimpleNamespace(intake={"doc_id": _GUIDE}, approved_relations=[], structure={"nodes": []})
        items = b4_guidance_affected(inputs, [_GUIDES], relations[1:], [law, actor], guide, None)
        self.assertEqual(len(items), 1)
        self.assertIn("từ 2099-09-01", items[0]["detail"])

    def test_b4_takes_a_decision_on_the_new_day_and_refuses_one_on_the_old(self):
        records = [self._law(), self._actor()]
        context = SimpleNamespace(manifest=records, doc_id=_GUIDE, meta=self._guide())
        stored = [_GUIDES, _amend(), _resched("2099-09-01")]
        for day, kept in (("2099-09-01", 1), (_OLD, 0)):
            with self.subTest(day=day):
                decision = {**_CONTINUES, "resolves": {"change": _R1, "from": day}}
                items: list[dict] = []
                self.assertEqual(len(check_batch_guidance_decisions(context, [decision], stored, items)), kept)
                self.assertEqual(len(items), 1 - kept)


if __name__ == "__main__":
    unittest.main()
