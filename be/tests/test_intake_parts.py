"""A document published in several files, and files that tie (spec 002 T065; FR-012, data-model §4, §12)."""

import json
import unittest

from intake.catalog import update_row
from intake.textdoc import TextDoc
from intake.textjoin import join
from tests import fixtures_docx as fx
from tests import fixtures_e2e as e
from tests.fixtures_appendix import AppendixCase
from tests.intake_b1_helpers import InboxCase
from tests.intake_b1_helpers import docx as docx_bytes

PDF_DOC = "903_2021_ND-CP"
SEE, CONTINUED = "(Xem tiếp Công báo số 3 + 4)", "(Tiếp theo Công báo số 1 + 2)"
FIRST = [*e.head(e.NUMBERS[e.PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi",
         ("Nội dung đầu của điều một do nhóm tự đặt ra để thử việc nối.", fx.footnote_ref(2))]
SECOND = [("Câu nối tiếp của điều một, cũng do nhóm tự đặt ra.", fx.footnote_ref(2)), "Điều 2. Hiệu lực thi hành",
          e.PDF_EFFECT, e.REPEAL, *e.SIGNATURE]
NOTES = ("Ghi chú thử thứ nhất.", "Ghi chú thử thứ hai.")


def docx(lines: list, *notes: str) -> bytes:
    body = "".join(fx.paragraph(*line) if isinstance(line, tuple) else fx.paragraph(line) for line in lines)
    return fx.make_docx(body, footnotes={2 + n: text for n, text in enumerate(notes)})


def one_file() -> bytes:
    second = [(SECOND[0][0], fx.footnote_ref(3)), *SECOND[1:]]
    return docx([*FIRST, *second], *NOTES)


def part_one() -> bytes:
    return docx([*FIRST, SEE], NOTES[0])


def part_two() -> bytes:
    return docx(["CÔNG BÁO/Số 3 + 4", CONTINUED, *SECOND], NOTES[1])


class JoinTests(unittest.TestCase):
    def test_gazette_lines_go_only_from_the_right_place(self):
        head = f"CÔNG BÁO\n{CONTINUED}\nđuôi"
        joined = join([TextDoc(f"a\n{SEE}", images=[2]), TextDoc(head, images=[len(head) - 1])])
        self.assertEqual(joined.text, "a\nđuôi")
        self.assertEqual(joined.images, [0, len(joined.text) - 1])
        self.assertEqual([(r["reason"], r["part"]) for r in joined.removed_lines],
                         [("noi_phan", 1), ("noi_phan", 2), ("noi_phan", 2)])
        for first, second in ((f"{SEE}\na", f"Điều 2. Tên\n{CONTINUED}\nb"), (f"a {SEE}", "1. Khoản\n" + head),
                              ("a", "\n".join(["dòng"] * 13 + [CONTINUED]))):
            self.assertEqual(join([TextDoc(first), TextDoc(second)]).text, f"{first}\n{second}")

    def test_footnotes_are_renumbered(self):
        note = [{"marker": "[^1]", "text": "x"}]
        joined = join([TextDoc("a[^1]", note), TextDoc("b[^1]", [{"marker": "[^1]", "text": "y"}])])
        self.assertEqual((joined.text, [n["marker"] for n in joined.footnotes]), ("a[^1]\nb[^2]", ["[^1]", "[^2]"]))


class PartCase(AppendixCase):
    def setUp(self):
        super().setUp()
        (self.root / "nhap" / "quy_pham" / "LD" / f"{e.PDF}.pdf").unlink()

    def intake(self) -> dict:
        return self.work(e.PDF, "intake.json")

    def approve_and_chunk(self) -> list[dict]:
        self.prepare(e.PDF)
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)
        chunks, report = self.ingest()
        self.assertEqual(report["blocked_documents"], [])
        return chunks


class SeveralFilesTests(PartCase):
    def shown(self, chunks: list[dict]) -> list[tuple]:
        return [(c["chunk_id"], c["content"], c.get("footnotes")) for c in chunks]

    def test_two_parts_give_the_chunks_of_one_file(self):
        self.put(f"{e.PDF}.docx", one_file())
        whole = self.shown(self.approve_and_chunk())
        other = type(self)("test_two_parts_give_the_chunks_of_one_file")
        other.setUp()
        self.addCleanup(other.doCleanups)
        other.put(f"{e.PDF}_p1.docx", part_one())
        other.put(f"{e.PDF}_p2.docx", part_two())
        self.assertEqual(other.shown(other.approve_and_chunk()), whole)
        meta = other.manifest()[PDF_DOC]
        [second] = meta["file_parts"]
        self.assertEqual(second["file_name"], meta["file_name"].replace(".docx", "__p2.docx"))
        self.assertTrue((other.root / "van_ban" / "lao_dong" / "nghi_dinh" / second["file_name"]).is_file())
        self.assertEqual([r["role"] for r in other.intake()["received"]], ["text", "text_part"])
        structure = other.work(e.PDF, "structure.json")
        self.assertEqual([r["text"] for r in structure["removed_lines"]], [SEE, "CÔNG BÁO/Số 3 + 4", CONTINUED])
        warned = [i for i in other.work(e.PDF, "report.json")["items"] if i["key"].startswith("part_join|")]
        self.assertEqual([(i["code"], i["severity"]) for i in warned], [("checklist", "warn")])

    def test_missing_part_stops_and_extensions_do_not_mix(self):
        self.put(f"{e.PDF}_p2.docx", part_two())
        self.cli("run", e.PDF)
        self.assertEqual(self.intake()["stopped"]["code"], "missing_part")
        self.assertIn("thiếu phần 1", self.intake()["stopped"]["detail"])
        pdf = e.decree_pdf()
        self.put(f"{e.PDF}_p1.pdf", pdf)
        self.check(pdf, "chu")
        self.cli("run", e.PDF)
        self.assertEqual(self.intake()["stopped"]["code"], "missing_part")
        self.put(f"{e.PDF}.docx", one_file())  # a usable single file
        self.cli("run", e.PDF)
        self.assertEqual((self.intake()["stopped"], self.intake()["file_format"]), (None, "docx"))
        self.assertNotIn("file_parts", self.intake())

    def test_changed_part_makes_later_steps_stale_and_needs_a_new_approval(self):
        self.put(f"{e.PDF}_p1.docx", part_one())
        self.put(f"{e.PDF}_p2.docx", part_two())
        self.approve_and_chunk()
        self.reopen(e.PDF)
        self.put(f"{e.PDF}_p2.docx", docx([CONTINUED, *SECOND, "Dòng thêm mới."], NOTES[1]))
        self.assertIn("| b1", self.cli("status")[1])
        self.cli("b1", e.PDF)
        self.assertIn("| b2", self.cli("status")[1])
        # B4 only knows the document is in the store while its row says so (B1 reads `da_tai` rows only).
        update_row(self.root / "danh_muc" / "catalog.csv", e.PDF, download_status="da_duyet")
        self.cli("b2", e.PDF)
        e.propose(self.root, e.PDF)
        self.cli("b4", e.PDF)
        [warn] = [i for i in self.work(e.PDF, "report.json")["items"] if i["code"] == "duplicate_document"]
        code, _, err = self.decide(e.PDF)  # accepts only the block entries
        self.assertEqual((code, warn["severity"]), (1, "warn"))
        self.assertIn("accept mục duplicate_document", err)

    def test_ingestion_checks_the_sha_of_part_two(self):
        self.put(f"{e.PDF}_p1.docx", part_one())
        self.put(f"{e.PDF}_p2.docx", part_two())
        self.approve_and_chunk()
        [second] = self.manifest()[PDF_DOC]["file_parts"]
        (self.root / "van_ban" / "lao_dong" / "nghi_dinh" / second["file_name"]).write_bytes(part_one())
        chunks, report = self.ingest()
        self.assertEqual(chunks, [])
        [blocked] = report["blocked_documents"]
        self.assertIn("__p2.docx lệch manifest", blocked["reason"])


class DocPartTests(InboxCase):
    def test_each_doc_part_is_converted_and_kept_on_a_second_run(self):
        self.tree()
        self.put("LD-01_p1.doc", b"\xd0\xcf\x11\xe0 one")
        self.put("LD-01_p2.doc", b"\xd0\xcf\x11\xe0 two")
        made = []

        def convert(source, out_dir):
            made.append(source.name)
            target = out_dir / "van_ban.docx"
            target.write_bytes(docx_bytes(extra=source.name))
            return target

        self.run_b1(convert=convert)
        item = self.item()
        self.assertEqual(made, ["LD-01_p1.doc", "LD-01_p2.doc"])
        self.assertEqual(self.roles(), {"LD/LD-01_p1.doc": "original_doc", "LD/LD-01_p2.doc": "text_part"})
        second = item["file_name"].replace(".docx", "__p2.docx")
        self.assertEqual([p["file_name"] for p in item["file_parts"]], [second])
        self.run_b1(convert=convert)
        self.assertEqual((len(made), self.item()), (2, item))


class TieTests(PartCase):
    def test_tie_is_blocked_until_accepted(self):
        self.put(f"{e.PDF}.docx", one_file())
        self.put(f"{e.PDF}_2.docx", docx([*FIRST, *SECOND, "Bản khác."], *NOTES))
        self.cli("run", e.PDF)
        tied = [f"LD/{e.PDF}.docx", f"LD/{e.PDF}_2.docx"]
        self.assertEqual(self.intake()["tied_files"], tied)
        self.prepare(e.PDF)
        report = self.work(e.PDF, "report.json")
        [entry] = [i for i in report["items"] if i["code"] == "duplicate_document"]
        self.assertEqual((entry["severity"], entry["key"]), ("block", f"{PDF_DOC}|tied_files"))
        self.assertIn(tied[1], entry["detail"])
        self.cli("review", e.PDF)
        review = json.loads((self.root / "xu_ly" / e.PDF / "review.json").read_text(encoding="utf-8"))
        self.assertIn(entry["key"], [d["key"] for d in review["decisions"]])
        code, _, err = self.decide(e.PDF)
        self.assertEqual(code, 0, err)


if __name__ == "__main__":
    unittest.main()
