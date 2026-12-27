import io
import unittest
import zipfile

from intake.docx_text import read_docx
from intake.structure import parse_document
from tests import fixtures_docx as fx

_DRAWINGML = "http://schemas.openxmlformats.org/drawingml/2006/main"
PICTURE = f'<w:r><w:drawing><a:blip xmlns:a="{_DRAWINGML}"/></w:drawing></w:r>'
EMPTY = "<w:r><w:rPr/></w:r>"


def sup(text: str) -> str:
    return fx.text_run(text, superscript=True)


def with_notes(body: str, notes: dict[int, list[str]], styles: str | None = None) -> bytes:
    """A docx whose footnotes are given as runs, after the automatic `footnoteRef` run."""
    xml = "".join(f'<w:footnote w:id="{i}"><w:p><w:r><w:footnoteRef/></w:r>{"".join(runs)}</w:p></w:footnote>'
                  for i, runs in notes.items())
    source, out = io.BytesIO(fx.make_docx(body, styles=styles)), io.BytesIO()
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            new.writestr(name, old.read(name))
        new.writestr("word/footnotes.xml", f'<w:footnotes xmlns:w="{fx.W}">{xml}</w:footnotes>')
    return out.getvalue()


def word_sample(picture: str = "") -> bytes:
    """Printed numbers 2 and 3 beside Word notes 1 and 2, on clauses 1 and 2."""
    ref, run = fx.footnote_ref, fx.text_run
    body = (
        fx.paragraph("Điều 1. Phạm vi mẫu")
        + fx.paragraph("1", ".", sup("2"), ref(5), "Nội dung thử", picture, ".")
        + fx.paragraph("2.", ref(6), EMPTY, sup("3"), " Nội dung thử thứ hai.")
    )
    return with_notes(body, {5: [run(" "), sup("2"), run(" Ghi chú mẫu một.")],
                             6: [EMPTY, sup(" 3"), run(" Ghi chú mẫu hai.")]})


def typed_sample(picture: str = "") -> bytes:
    """Six typed notes, their numbers printed unevenly."""
    p = fx.paragraph

    def line(n: int, lead: str = "") -> str:
        return p(f"{n}.", sup(str(n)), EMPTY, EMPTY, sup(f"[{n}]"), "", f" {lead}Nội dung thử {n}.")

    body = (
        p("Điều 1. Phạm vi mẫu")
        + p("1.", sup("[1]"), " Nội dung thử 1", picture, ".")
        + "".join(line(n) for n in range(2, 7))
        + p("[1] Ghi chú mẫu 1.")
        + p(sup("2"), " Ghi chú mẫu 2.")
        + p(sup("3"), sup("[3]"), " Ghi chú mẫu 3.")
        + p(sup("[4]"), sup("4"), " Ghi chú mẫu 4.")
        + p("[5]", sup("5"), " Ghi chú mẫu 5.")
        + p(sup("[6]6"), " Ghi chú mẫu 6.")
    )
    return fx.make_docx(body)


class PrintedNumberTests(unittest.TestCase):
    def assert_clauses(self, text: str, expected: dict[str, list[str]]):
        parsed = parse_document(text, "consolidated")
        self.assertEqual(parsed.errors, [])
        clauses = parsed.nodes[-1]["children"]
        self.assertEqual({c["label"]: c.get("footnotes", []) for c in clauses}, expected)

    def test_word_notes(self):
        doc = read_docx(word_sample())
        self.assertEqual(doc.text, "Điều 1. Phạm vi mẫu\n1.[^1]Nội dung thử.\n2.[^2] Nội dung thử thứ hai.")
        self.assertEqual([f["text"] for f in doc.footnotes], ["Ghi chú mẫu một.", "Ghi chú mẫu hai."])
        self.assertEqual(doc.warnings, ["printed_note_number_removed:4"])
        self.assert_clauses(doc.text, {"1": ["1"], "2": ["2"]})

    def test_typed_notes(self):
        doc = read_docx(typed_sample())
        self.assertEqual(doc.text.split("\n")[1:], [f"{n}.[^{n}] Nội dung thử {n}." for n in range(1, 7)])
        self.assertEqual([f["text"] for f in doc.footnotes], [f"Ghi chú mẫu {n}." for n in range(1, 7)])
        self.assertEqual([f["marker"] for f in doc.footnotes], [f"[^{n}]" for n in range(1, 7)])
        self.assertEqual(doc.warnings, ["printed_note_number_removed:10"])
        self.assert_clauses(doc.text, {str(n): [str(n)] for n in range(1, 7)})

    def test_pictures_keep_their_place(self):
        for sample in (word_sample, typed_sample):
            doc = read_docx(sample(PICTURE))
            self.assertEqual(doc.text, read_docx(sample()).text)
            self.assertEqual(len(doc.images), 1)
            self.assertTrue(doc.text[: doc.images[0] + 1].endswith("Nội dung thử" if sample is word_sample else "thử 1"))

    def test_superscript_from_a_character_style(self):
        styles = ('<w:style w:styleId="Up"><w:rPr><w:vertAlign w:val="superscript"/></w:rPr></w:style>'
                  '<w:style w:styleId="Child"><w:basedOn w:val="Up"/></w:style>')
        styled = '<w:r><w:rPr><w:rStyle w:val="Child"/></w:rPr><w:t>7</w:t></w:r>'
        doc = read_docx(with_notes(fx.paragraph("1.", styled, fx.footnote_ref(1), "Mẫu."),
                                   {1: [styled, fx.text_run(" Ghi chú.")]}, styles))
        self.assertEqual((doc.text, doc.footnotes[0]["text"]), ("1.[^1]Mẫu.", "Ghi chú."))

    def test_word_note_without_proof_is_kept(self):
        run = fx.text_run
        cases = [
            ("Số mũ m", "2", "Ghi chú."),             # the note has no number
            ("Số mẫu", "2", "3"),                     # another number
            ("Diện tích 5 m", "2", "2"),              # a unit: a power, even if the note agrees
            ("Cỡ 10", "3", "3"),
        ]
        for text, number, note in cases:
            opening = [sup(note), run(" Mẫu.")] if note.isdigit() else [run(note)]
            doc = read_docx(with_notes(fx.paragraph(text, sup(number), fx.footnote_ref(1)), {1: opening}))
            self.assertEqual(doc.text, f"{text}{number}[^1]", text)
            self.assertEqual(doc.footnotes[0]["text"], f"{note} Mẫu." if note.isdigit() else note)
            self.assertEqual(doc.warnings, ["printed_note_number_kept:1"], text)
        plain = read_docx(with_notes(fx.paragraph("1.", run("2"), fx.footnote_ref(1)), {1: [sup("2")]}))
        self.assertEqual((plain.text, plain.warnings), ("1.2[^1]", []))  # not superscript in the body

    def test_typed_note_without_proof_is_kept(self):
        def doc_of(*parts, block=("[1] Ghi chú một.", "[2] Ghi chú hai.")):
            return read_docx(fx.make_docx(fx.paragraph(*parts) + "".join(fx.paragraph(t) for t in block)))

        other = doc_of("Mẫu", sup("7"), sup("[1]"), " rồi", sup("[2]"))
        self.assertEqual((other.text, other.warnings), ("Mẫu7[^1] rồi[^2]", ["printed_note_number_kept:1"]))
        power = doc_of("Mẫu[1] rộng 5 m", sup("2"), "[2]")
        self.assertEqual((power.text, power.warnings), ("Mẫu[^1] rộng 5 m2[^2]", ["printed_note_number_kept:1"]))
        no_block = doc_of("Mẫu x", sup("2"), "[2]", block=())
        self.assertEqual((no_block.text, no_block.footnotes), ("Mẫu x2[2]", []))
        self.assertEqual(no_block.warnings, ["printed_note_number_kept:1"])

    def test_bare_number_needs_its_reference_and_order(self):
        for number in ("2", "3"):  # "[2]" is never referenced; 3 is not the next note
            refs = "[1] rồi[3]" if number == "3" else "[1]"
            doc = read_docx(fx.make_docx(fx.paragraph("Mẫu", refs) + fx.paragraph("[1] Ghi chú.")
                                         + fx.paragraph(sup(number), " Đoạn sau.")))
            self.assertIn(f"{number} Đoạn sau.", doc.footnotes[0]["text"] if doc.footnotes else doc.text)
            self.assertIn("printed_note_number_kept:1", doc.warnings)
            self.assertFalse([w for w in doc.warnings if w.startswith("printed_note_number_removed")])

    def test_a_doubtful_number_does_not_hold_back_a_proved_one(self):
        block = fx.paragraph("[1] Ghi chú một.") + fx.paragraph("[2] Ghi chú hai.")
        doc = read_docx(fx.make_docx(fx.paragraph("Mẫu", sup("7"), "[1] rồi", sup("2"), "[2]") + block))
        self.assertEqual(doc.text, "Mẫu7[^1] rồi[^2]")
        self.assertEqual(doc.warnings, ["printed_note_number_removed:1", "printed_note_number_kept:1"])
        bare = fx.paragraph("[1] Ghi chú một.") + fx.paragraph(sup("2"), " Đoạn sau.")
        doc = read_docx(fx.make_docx(fx.paragraph("Mẫu", sup("1"), "[1]") + bare))
        self.assertEqual((doc.text, doc.footnotes[0]["text"]), ("Mẫu[^1]", "Ghi chú một.\n2 Đoạn sau."))
        self.assertEqual(doc.warnings, ["printed_note_number_removed:1", "printed_note_number_kept:1"])

    def test_documents_without_the_pattern_are_unchanged(self):
        """Superscripts away from any mark, plain digits beside marks: same text, notes, warnings and images."""
        body = (fx.paragraph("Điều 5", sup("2"), ". Mẫu 10", sup("3"), " và m", sup("2"), ".", PICTURE)
                + fx.paragraph("Số 7", fx.footnote_ref(1), "8"))
        doc = read_docx(with_notes(body, {1: [sup("7"), fx.text_run(" Ghi chú.")]}))
        self.assertEqual(doc.text, "Điều 52. Mẫu 103 và m2.\nSố 7[^1]8")
        self.assertEqual(doc.footnotes, [{"marker": "[^1]", "text": "7 Ghi chú."}])
        self.assertEqual((doc.warnings, doc.images), ([], [doc.text.index("\n") - 1]))
        typed = read_docx(fx.text_footnote_docx())
        self.assertEqual(typed.warnings, [])


if __name__ == "__main__":
    unittest.main()
