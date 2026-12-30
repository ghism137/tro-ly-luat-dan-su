"""T034: removing repeated text (spec 002 FR-007, SC-001, data-model §6, §12). Texts are made up."""

import copy
import hashlib
import itertools
import json
import os
import random
import unittest
from unittest import mock

from ingestion import v2_build
from ingestion.v2_dedupe import Dropped, dedupe, duplicate_files
from ingestion.v2_split import Options
from tests import fixtures_manifest as fm
from tests.test_ingestion_v2_build import BuildCase, docx

OLD, NEW, THIRD = "10_2030_ND-CP", "20_2031_ND-CP", "30_2032_ND-CP"
TEXT = "1. Xưởng gỗ phải ghi sổ giao ca."


def meta(doc_id, issued="2030-01-01", sha=None, consolidates=None):
    out = {"doc_id": doc_id, "issued_date": issued, "file_sha256": sha or hashlib.sha256(doc_id.encode()).hexdigest()}
    return out if consolidates is None else out | {"consolidates": consolidates}


def chunk(doc_id, loc, start="2030-01-01", end=None, text=TEXT, tags=None):
    out = {"chunk_id": f"{doc_id}#{loc}", "doc_id": doc_id, "content": text, "valid_from": start, "valid_to": end,
           "content_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()}
    if tags is not None:
        out["contract_types"] = tags
    return out


def ids(chunks):
    return [c["chunk_id"] for c in chunks]


def pairs(result):
    return [(d.chunk_id, d.kept_chunk_id) for d in result.dropped]


class Periods(unittest.TestCase):
    metas = [meta(OLD, "2030-01-01"), meta(NEW, "2031-01-01", consolidates=OLD)]

    def test_old_and_new_law_with_the_same_words_both_stay(self):
        chunks = [chunk(OLD, "d1", "2030-01-01", "2030-12-31"), chunk(NEW, "d1", "2031-01-01")]
        result = dedupe(chunks, self.metas)
        self.assertEqual(result.chunks, chunks)
        self.assertEqual(result.dropped, [])

    def test_partial_overlap_keeps_both(self):
        for first, second in ((("2030-01-01", "2031-06-30"), ("2031-01-01", None)),
                              (("2030-01-01", "2031-06-30"), ("2031-06-30", "2032-01-01"))):
            chunks = [chunk(OLD, "d1", *first), chunk(NEW, "d1", *second)]
            self.assertEqual(dedupe(chunks, self.metas).chunks, chunks)

    def test_the_period_inside_goes_even_from_the_newer_document(self):
        for inner in (("2031-01-01", "2031-12-31"), ("2030-01-01", "2031-12-31"), ("2031-01-01", None)):
            chunks = [chunk(OLD, "d1", "2030-01-01", None), chunk(NEW, "d1", *inner)]
            self.assertEqual(pairs(dedupe(chunks, self.metas)), [(f"{NEW}#d1", f"{OLD}#d1")], inner)

    def test_equal_periods_drop_the_older_issue_date(self):
        chunks = [chunk(OLD, "d1"), chunk(NEW, "d1")]
        for metas in (self.metas, self.metas[::-1]):
            self.assertEqual(pairs(dedupe(chunks, metas)), [(f"{OLD}#d1", f"{NEW}#d1")])

    def test_equal_periods_and_dates_keep_the_earlier_manifest_line(self):
        chunks = [chunk(OLD, "d1"), chunk(NEW, "d1")]
        first, second = meta(OLD), meta(NEW, consolidates=OLD)
        self.assertEqual(ids(dedupe(chunks, [first, second]).chunks), [f"{OLD}#d1"])
        self.assertEqual(ids(dedupe(chunks, [second, first]).chunks), [f"{NEW}#d1"])

    def test_different_text_is_left_alone(self):
        chunks = [chunk(OLD, "d1"), chunk(NEW, "d1", text="2. Sổ giao ca được lưu tại kho.")]
        self.assertEqual(dedupe(chunks, self.metas).chunks, chunks)


class OneDocument(unittest.TestCase):
    def test_forms_of_an_appendix_that_open_alike_all_stay(self):
        chunks = [chunk(OLD, f"pl01~{n}", text="Mẫu số: …/XG. Tên xưởng: …") for n in (1, 2, 3)]
        result = dedupe(chunks, iter([meta(OLD)]))
        self.assertEqual(result.chunks, chunks)
        self.assertEqual(result.repeated, [[f"{OLD}#pl01~1", f"{OLD}#pl01~2", f"{OLD}#pl01~3"]])
        self.assertEqual(result.dropped, [])

    def test_three_repeats_stay_and_the_single_copy_elsewhere_goes(self):
        chunks = [chunk(OLD, "d1"), chunk(NEW, "d5"), chunk(OLD, "d2"), chunk(OLD, "d3")]
        result = dedupe(chunks, [meta(OLD, "2031-01-01", consolidates=NEW), meta(NEW, "2030-01-01")])
        self.assertEqual(ids(result.chunks), [f"{OLD}#d1", f"{OLD}#d2", f"{OLD}#d3"])
        self.assertEqual(pairs(result), [(f"{NEW}#d5", f"{OLD}#d1")])
        self.assertEqual(result.repeated, [[f"{OLD}#d1", f"{OLD}#d2", f"{OLD}#d3"]])

    def test_dropped_repeats_are_not_listed_as_kept(self):
        chunks = [chunk(OLD, "d1"), chunk(OLD, "d2"), chunk(NEW, "d1")]
        result = dedupe(chunks, [meta(OLD), meta(NEW, "2031-01-01", consolidates=OLD)])
        self.assertEqual(pairs(result), [(f"{OLD}#d1", f"{NEW}#d1"), (f"{OLD}#d2", f"{NEW}#d1")])
        self.assertEqual(result.repeated, [])


class ChainsAndTags(unittest.TestCase):
    metas = [meta(OLD, "2030-01-01"), meta(NEW, "2031-01-01", consolidates=OLD),
             meta(THIRD, "2032-01-01", consolidates=OLD)]

    def test_a_chain_points_to_the_chunk_that_stays(self):
        # A in B in C; A comes from the newest document, so preferring by date alone would be wrong.
        a = chunk(THIRD, "d1", "2031-01-01", "2031-06-30", tags=["hd_thu_viec"])
        b = chunk(NEW, "d1", "2031-01-01", "2031-12-31", tags=["hd_lao_dong"])
        c = chunk(OLD, "d1", "2030-01-01", None)
        before = copy.deepcopy([a, b, c])
        result = dedupe([a, b, c], self.metas)
        self.assertEqual(pairs(result), [(b["chunk_id"], c["chunk_id"]), (a["chunk_id"], c["chunk_id"])])
        self.assertEqual(result.chunks, [{**c, "contract_types": ["hd_lao_dong", "hd_thu_viec"]}])
        self.assertEqual([a, b, c], before)

    def test_a_chunk_covered_only_by_its_own_document_stays(self):
        a = chunk(OLD, "d1", "2031-01-01", "2031-06-30")
        b = chunk(NEW, "d1", "2031-01-01", "2031-12-31")
        c = chunk(OLD, "d2", "2030-01-01", None)
        result = dedupe([a, b, c], self.metas)
        self.assertEqual(ids(result.chunks), [a["chunk_id"], c["chunk_id"]])
        self.assertEqual(pairs(result), [(b["chunk_id"], c["chunk_id"])])

    def test_tags_are_merged_sorted_into_a_copy(self):
        kept = chunk(NEW, "d1", tags=["z_mau", "b_mau"])
        result = dedupe([chunk(OLD, "d1", tags=["a_mau", "b_mau"]), kept], self.metas)
        self.assertEqual(result.chunks[0]["contract_types"], ["a_mau", "b_mau", "z_mau"])
        self.assertEqual(kept["contract_types"], ["z_mau", "b_mau"])

    def test_no_tag_adds_no_field(self):
        result = dedupe([chunk(OLD, "d1", tags=[]), chunk(NEW, "d1")], self.metas)
        self.assertEqual(len(result.chunks), 1)
        self.assertNotIn("contract_types", result.chunks[0])


class Input(unittest.TestCase):
    def test_any_input_order_gives_the_same_result(self):
        metas = [meta(OLD), meta(NEW, "2031-01-01", consolidates=OLD), meta(THIRD, consolidates=OLD)]
        chunks = [chunk(OLD, "d1", tags=["a_mau"]), chunk(NEW, "d1"), chunk(NEW, "d2"), chunk(THIRD, "d1", tags=["c_mau"]),
                  chunk(OLD, "d2", text="Đoạn riêng.")]
        expected = dedupe(chunks, metas)
        self.assertEqual(expected.chunks[0]["contract_types"], ["a_mau", "c_mau"])
        for order in itertools.permutations(chunks):
            result = dedupe(list(order), metas)
            self.assertEqual((result.dropped, result.repeated), (expected.dropped, expected.repeated))
            stays = [c["chunk_id"] for c in order if c["chunk_id"] in ids(expected.chunks)]
            self.assertEqual(ids(result.chunks), stays)
            self.assertEqual(sorted(result.chunks, key=str), sorted(expected.chunks, key=str))

    def test_untrustworthy_input_is_refused(self):
        with self.assertRaisesRegex(ValueError, "chunk_id trùng"):
            dedupe([chunk(OLD, "d1"), chunk(OLD, "d1")], [meta(OLD)])
        with self.assertRaisesRegex(ValueError, "không có trong manifest"):
            dedupe([chunk(NEW, "d1")], [meta(OLD)])
        with self.assertRaisesRegex(ValueError, "cùng doc_id"):
            dedupe([], [meta(OLD), meta(OLD)])


class Files(unittest.TestCase):
    def test_later_documents_with_the_same_file_are_reported(self):
        metas = [meta(NEW, sha="a" * 64), meta(THIRD), meta(OLD, sha="a" * 64), meta(f"{THIRD}__pl01", sha="a" * 64)]
        found = duplicate_files(iter(metas))
        self.assertEqual(sorted(found), [OLD, f"{THIRD}__pl01"])
        for reason in found.values():
            self.assertIn(NEW, reason)
            self.assertIn("file_sha256", reason)

    def test_different_files_are_not_reported(self):
        self.assertEqual(duplicate_files([meta(OLD), meta(NEW)]), {})


class AgainstExhaustiveSearch(unittest.TestCase):
    """Result is the only S where a chunk stays iff no chunk of S in the same family beats it."""

    def test_random_groups(self):
        rng = random.Random(20260727)
        docs = [OLD, NEW, THIRD]
        days = ["2030-01-01", "2030-06-01", "2031-01-01", "2031-06-01"]
        dropped = cross_total = 0
        for _ in range(600):
            metas = [meta(d, rng.choice(days[:3]),
                          consolidates=None if d == OLD else rng.choice([OLD, OLD, None]))
                     for d in rng.sample(docs, len(docs))]
            chunks = []
            for n in range(rng.randint(1, 7)):
                start = rng.choice(days)
                end = rng.choice([None, *[d for d in days if d >= start]])
                tags = rng.choice([None, [], ["a_mau"], ["b_mau"], ["c_mau", "a_mau"]])
                chunks.append(chunk(rng.choice(docs), f"d{n + 1}", start, end, rng.choice(["Một.", "Một.", "Hai."]), tags))
            rng.shuffle(chunks)
            keeper, tags, cross = _exhaustive(chunks, metas)
            result = dedupe(chunks, metas)
            dropped += len(result.dropped)
            cross_total += cross
            self.assertEqual(ids(result.chunks), [i for i in ids(chunks) if i not in keeper])
            self.assertEqual(result.dropped, [Dropped(i, keeper[i]) for i in sorted(keeper)])
            self.assertEqual(result.cross_family_groups, cross)
            self.assertEqual({c["chunk_id"]: set(c.get("contract_types", ())) for c in result.chunks}, tags)
            self.assertEqual(sorted(sum(result.repeated, [])), sorted(
                a["chunk_id"] for a in result.chunks if any(
                    a is not b and (a["doc_id"], a["content_hash"]) == (b["doc_id"], b["content_hash"])
                    for b in result.chunks)))
        self.assertGreater(dropped, 200)  # the generator must reach the removing branches
        self.assertGreater(cross_total, 20)


def _exhaustive(chunks, metas):
    order = [m["doc_id"] for m in metas]
    issued = {m["doc_id"]: m["issued_date"] for m in metas}
    family = {m["doc_id"]: m.get("consolidates") or m["doc_id"] for m in metas}

    def beats(b, a):
        if a["doc_id"] == b["doc_id"] or family[a["doc_id"]] != family[b["doc_id"]] \
                or a["content_hash"] != b["content_hash"]:
            return False
        ends = (a["valid_to"] or "9", b["valid_to"] or "9")
        if not (b["valid_from"] <= a["valid_from"] and ends[0] <= ends[1]):
            return False
        if (a["valid_from"], a["valid_to"]) != (b["valid_from"], b["valid_to"]):
            return True
        if issued[a["doc_id"]] != issued[b["doc_id"]]:
            return issued[b["doc_id"]] > issued[a["doc_id"]]
        return order.index(b["doc_id"]) < order.index(a["doc_id"])

    stable = []
    for size in range(len(chunks) + 1):
        for subset in itertools.combinations(chunks, size):
            chosen = ids(subset)
            if all((a["chunk_id"] in chosen) != any(beats(b, a) for b in subset) for a in chunks):
                stable.append(subset)
    assert len(stable) == 1, stable
    keeper = {}
    tags = {c["chunk_id"]: set(c.get("contract_types") or ()) for c in stable[0]}
    for a in chunks:
        if a["chunk_id"] in tags:
            continue
        covering = sorted((b for b in stable[0] if beats(b, a)), key=lambda b: b["chunk_id"])
        newest = max(issued[b["doc_id"]] for b in covering)
        best = min((b for b in covering if issued[b["doc_id"]] == newest), key=lambda b: order.index(b["doc_id"]))
        keeper[a["chunk_id"]] = best["chunk_id"]
        tags[best["chunk_id"]] |= set(a.get("contract_types") or ())
    by_hash = {}
    for c in stable[0]:
        by_hash.setdefault(c["content_hash"], set()).add(family[c["doc_id"]])
    return keeper, tags, sum(len(fams) > 1 for fams in by_hash.values())


class BuildWiring(BuildCase):
    """`v2_build` blocks a repeated file and drops same-family repeated chunks."""

    real_dedupe = True
    first, second = "01_2099_ND-CP", "02_2099_ND-CP"

    def test_the_same_file_under_two_documents(self):
        data = docx("Điều 1. Phạm vi mẫu", "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử việc trùng file của hai văn bản.",
                    "Điều 2. Đối tượng mẫu", "Đối tượng mẫu do nhóm tự đặt ra, không lấy từ văn bản thật nào.")
        result = self.build(self.add(data=data, stamp=False), self.add(self.second, data, stamp=False))
        self.assert_blocked(result, f"file_sha256) với văn bản {self.first}")
        self.assertEqual((result.dropped, result.repeated), ([], []))

    def test_repeats_across_documents_go_after_the_final_dates(self):
        records = [self.add(), self.add(self.second, issued_date="2099-02-01", is_consolidated=True,
                                        consolidates=self.first, consolidated_through=["03_2099_ND-CP"])]
        result = self.build(*records)
        self.assertEqual([c["chunk_id"] for c in result.chunks], [f"{self.second}#d1", f"{self.second}#d2"])
        self.assertEqual(pairs(result), [(f"{self.first}#d{n}", f"{self.second}#d{n}") for n in (1, 2)])
        # A relation ends d1 of the older text: its period is now inside the other one, so it still goes; d1 of the
        # newer one is amended instead: now the newer chunk goes, although its document is preferred.
        amended = fm.relation(source_doc_id=self.first, target_doc_id=self.second, target_locator="d1")
        result = self.build(*records, relations=[amended])
        self.assertEqual(pairs(result), [(f"{self.first}#d2", f"{self.second}#d2"),
                                         (f"{self.second}#d1", f"{self.first}#d1")])

    def test_a_dropped_chunk_hands_over_its_contract_types(self):
        records = [self.add(), self.add(self.second, issued_date="2099-02-01", is_consolidated=True,
                                        consolidates=self.first, consolidated_through=["03_2099_ND-CP"])]
        self.manifest(*records)
        row = {"contract_type": "hd_mau", "doc_id": self.first, "locator": "d1", "loai": "noi_dung",
               "muc_do": "bat_buoc", "evidence": "Quy tắc mẫu dùng cho kiểm thử", "verified_by": "thanh-vien-gia"}
        (self.folder / "contract_requirements.json").write_text(json.dumps([row]), encoding="utf-8")
        result = v2_build.build(Options.from_env())
        kept = {c["chunk_id"]: c.get("contract_types") for c in result.chunks}
        self.assertEqual(kept, {f"{self.second}#d1": ["hd_mau"], f"{self.second}#d2": None})

    def test_repeats_inside_one_document_stay(self):
        sentence = "Quy tắc mẫu do nhóm tự đặt ra để kiểm thử việc lặp lại trong một văn bản."
        record = self.add(data=docx("Điều 1. Phạm vi mẫu", "1. " + " ".join([sentence] * 6)))
        with mock.patch.dict(os.environ, {"CHUNK_MAX_CHARS": "100", "CHUNK_MIN_CHARS": "20",
                                          "CHUNK_SOLID_MAX_CHARS": "100"}):
            result = self.build(record)
        self.assertEqual(result.dropped, [])
        self.assertEqual(len(result.repeated), 1)
        self.assertGreater(len(result.repeated[0]), 1)
        self.assertLessEqual(set(result.repeated[0]), {c["chunk_id"] for c in result.chunks})


if __name__ == "__main__":
    unittest.main()
