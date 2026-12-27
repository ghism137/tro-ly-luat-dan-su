"""B2 rule-based fields on invented texts (spec 002 data-model §3)."""

import unittest

from intake.b2_fields import extract_fields
from intake.structure import parse_document

BODY = "Điều 1. Phạm vi thử nghiệm\nNội dung thử do nhóm tự đặt."
NATION = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập - Tự do - Hạnh phúc"
DATE = "Hà Nội, ngày 5 tháng 3 năm 2099"
HEAD = f"CHÍNH PHỦ\n-------\n{NATION}\n---------------\nSố: 01/2099/NĐ-CP\n{DATE}\nNGHỊ ĐỊNH\nQuy định mẫu\nCăn cứ văn bản mẫu;"
TAIL = "Nơi nhận:\n- Như Điều 1;\n- Lưu: VT.\nTM. CHÍNH PHỦ\nKT. THỦ TƯỚNG\nPHÓ THỦ TƯỚNG\nNguyễn Văn Mẫu"


def run(head=HEAD, tail=TAIL, doc_type="nghi_dinh"):
    text = "\n".join(part for part in (head, BODY, tail) if part)
    fields, issues = extract_fields(text, parse_document(text).excluded_ranges, doc_type, "mau.docx")
    return {k: v["value"] for k, v in fields.items()}, {i["code"] for i in issues}, fields, text


class LetterheadTests(unittest.TestCase):
    def test_every_field_with_its_quote(self):
        values, issues, fields, text = run()
        self.assertEqual(values, {"official_number": "01/2099/NĐ-CP", "issued_date": "2099-03-05",
                                  "issuer": "CHÍNH PHỦ", "signers": ["Nguyễn Văn Mẫu"]})
        self.assertEqual(issues, set())
        for field in fields.values():
            self.assertEqual(field["provenance"]["method"], "file_text")
            self.assertEqual(field["provenance"]["evidence_file"], "mau.docx")
            self.assertIn(field["provenance"]["evidence"], text)
        self.assertEqual(fields["issued_date"]["provenance"]["evidence"], DATE)

    def test_law_numbers_and_a_number_on_the_next_line(self):
        for line, number in (("Luật số: 02/2099/QH15", "02/2099/QH15"), ("Bộ luật số: 03/2099/QH15", "03/2099/QH15"),
                             ("Số:\n04/2099/TT-ABC", "04/2099/TT-ABC")):
            with self.subTest(line=line):
                self.assertEqual(run(HEAD.replace("Số: 01/2099/NĐ-CP", line))[0]["official_number"], number)

    def test_a_number_cut_apart_is_never_written_short(self):
        for line in ("Số: 01/2099/\nNĐ-CP", "Số: 01/2099/NĐ-\nCP", "Số: 01/2099/NĐ\n-CP", "Số: 01/2099/NĐ -CP"):
            with self.subTest(line=line):
                values, issues, _, _ = run(HEAD.replace("Số: 01/2099/NĐ-CP", line))
                self.assertNotIn("official_number", values)
                self.assertIn("number_unreadable", issues)

    def test_two_column_table(self):
        head = ("| BỘ NỘI VỤ ------- | CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc ----- |\n"
                "| --- | --- |\n| Số: 05/2099/TT-BNV | Hà Nội, ngày 7 tháng 4 năm 2099 |\nTHÔNG TƯ\nCăn cứ văn bản mẫu;")
        values = run(head)[0]
        self.assertEqual((values["official_number"], values["issued_date"], values["issuer"]),
                         ("05/2099/TT-BNV", "2099-04-07", "BỘ NỘI VỤ"))

    def test_pdf_lines(self):
        stacked = HEAD.replace("CHÍNH PHỦ\n-------", "BỘ LAO ĐỘNG -\nTHƯƠNG BINH VÀ XÃ HỘI")
        self.assertEqual(run(stacked)[0]["issuer"], "BỘ LAO ĐỘNG - THƯƠNG BINH VÀ XÃ HỘI")
        merged = HEAD.replace(f"Số: 01/2099/NĐ-CP\n{DATE}", f"Số: 01/2099/NĐ-CP {DATE}")
        values = run(merged)[0]
        self.assertEqual((values["official_number"], values["issued_date"]), ("01/2099/NĐ-CP", "2099-03-05"))

    def test_an_interleaved_issuer_that_b4_could_not_prove_stays_empty(self):
        head = ("BỘ LAO ĐỘNG - THƯƠNG BINH\nCỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nVÀ XÃ HỘI\n"
                "Độc lập - Tự do - Hạnh phúc\nSố: 01/2099/TT-BLĐTBXH\nTHÔNG TƯ\nCăn cứ văn bản mẫu;")
        values, issues, _, _ = run(head)
        self.assertNotIn("issuer", values)
        self.assertIn("field_unproven", issues)

    def test_an_unknown_or_joint_agency_and_a_blank_date_stay_empty(self):
        for name in ("BỘ MẪU", "BỘ TƯ PHÁP -\nBỘ NỘI VỤ"):
            with self.subTest(name=name):
                self.assertNotIn("issuer", run(HEAD.replace("CHÍNH PHỦ\n-------", name))[0])
        self.assertNotIn("issued_date", run(HEAD.replace(DATE, "Hà Nội, ngày    tháng    năm 2099"))[0])

    def test_two_dates_in_the_letterhead_are_ambiguous(self):
        values, issues, _, _ = run(HEAD.replace(DATE, DATE + "\nHà Nội, ngày 6 tháng 3 năm 2099"))
        self.assertNotIn("issued_date", values)
        self.assertIn("field_ambiguous", issues)

    def test_a_gazette_header_is_not_the_letterhead(self):
        values = run("CÔNG BÁO/Số 1+2/Ngày 01-01-2099\n" + HEAD)[0]
        self.assertEqual((values["official_number"], values["issuer"]), ("01/2099/NĐ-CP", "CHÍNH PHỦ"))


class GazetteOrderTests(unittest.TestCase):
    ORDER = "\n".join([
        "03-12-2099 - Lệnh số 08/2099/L-CTN về việc công bố Luật.", "20-11-2099 - Luật số 45/2099/QH14 Bộ luật Mẫu.",
        "CHỦ TỊCH NƯỚC", "Số: 08/2099/L-CTN", NATION, "Hà Nội, ngày 03 tháng 12 năm 2099", "LỆNH",
        "Căn cứ Điều 88 của văn bản mẫu;", "Nay công bố:", "Luật mẫu.", "CHỦ TỊCH", "Trần Văn Lệnh"])
    LAW = "\n".join(["QUỐC HỘI", "-------", "Bộ luật số: 45/2099/QH14", NATION, "BỘ LUẬT", "MẪU",
                     "Căn cứ văn bản mẫu;", "Chương I", "QUY ĐỊNH CHUNG"])
    END = ("Bộ luật này được Quốc hội mẫu thông qua ngày 20 tháng 11 năm 2099.\nCHỦ TỊCH QUỐC HỘI\nLê Thị Mẫu")

    def test_the_fields_are_those_of_the_law_not_of_the_order(self):
        values = run(self.ORDER + "\n" + self.LAW, self.END, "bo_luat")[0]
        self.assertEqual(values, {"official_number": "45/2099/QH14", "issuer": "QUỐC HỘI", "signers": ["Lê Thị Mẫu"]})

    def test_the_date_of_the_law_letterhead_is_taken(self):
        law = self.LAW.replace("BỘ LUẬT\n", "Hà Nội, ngày 20 tháng 11 năm 2099\nBỘ LUẬT\n")
        self.assertEqual(run(self.ORDER + "\n" + law, self.END, "bo_luat")[0]["issued_date"], "2099-11-20")


class ConsolidatedTests(unittest.TestCase):
    HEAD = (f"CHÍNH PHỦ\n{NATION}\nNGHỊ ĐỊNH\nQuy định mẫu\n"
            "Nghị định số 01/2099/NĐ-CP ngày 5 tháng 3 năm 2099 của Chính phủ, được sửa đổi bởi văn bản mẫu:\n"
            "Căn cứ văn bản mẫu;")
    CERT = ("TM. CHÍNH PHỦ\nNguyễn Văn Gốc\nBỘ NỘI VỤ\nSố: 09/VBHN-BNV\nXÁC THỰC VĂN BẢN HỢP NHẤT\n"
            "Hà Nội, ngày 8 tháng 9 năm 2099\nKT. BỘ TRƯỞNG\nTHỨ TRƯỞNG\nTrần Thị Xác")

    def test_number_date_agency_and_signer_of_the_certification(self):
        values = run(self.HEAD, self.CERT, "vbhn")[0]
        self.assertEqual(values, {"official_number": "09/VBHN-BNV", "issued_date": "2099-09-08",
                                  "issuer": "BỘ NỘI VỤ", "signers": ["Trần Thị Xác"]})

    def test_the_number_of_the_original_is_not_taken(self):
        head = self.HEAD.replace(f"{NATION}\n", f"{NATION}\nSố: 01/2099/NĐ-CP\n{DATE}\n")
        values = run(head, self.CERT, "vbhn")[0]
        self.assertEqual((values["official_number"], values["issued_date"]), ("09/VBHN-BNV", "2099-09-08"))

    def test_without_a_certification_nothing_of_the_original_is_borrowed(self):
        head = self.HEAD.replace(f"{NATION}\n", f"{NATION}\nSố: 01/2099/NĐ-CP\n{DATE}\n")
        self.assertEqual(run(head, TAIL, "vbhn")[0], {})

    def test_a_vbhn_number_on_the_letterhead_is_enough(self):
        head = self.HEAD.replace(f"{NATION}\n", f"{NATION}\nSố: 09/VBHN-BNV\n{DATE}\n")
        values = run(head, TAIL, "vbhn")[0]
        self.assertEqual((values["official_number"], values["issued_date"], values["issuer"]),
                         ("09/VBHN-BNV", "2099-03-05", "CHÍNH PHỦ"))


class SignerTests(unittest.TestCase):
    def signers(self, tail):
        return run(tail=tail)[0].get("signers")

    def test_offices_are_left_out_in_every_layout(self):
        for tail, names in (
                ("KT. BỘ TRƯỞNG\nTHỨ TRƯỞNG\nNGUYỄN VĂN MẪU", ["NGUYỄN VĂN MẪU"]),
                ("TUQ. BỘ TRƯỞNG\nCỤC TRƯỞNG\nLê Thị Lê", ["Lê Thị Lê"]),
                ("| Nơi nhận: - Lưu: VT. | KT. BỘ TRƯỞNG THỨ TRƯỞNG Phạm Văn Mẫu |", ["Phạm Văn Mẫu"]),
                ("| Nơi nhận: - Lưu. | TM. CHÍNH PHỦ PHÓ THỦ TƯỚNG NGUYỄN VĂN MẪU |", ["NGUYỄN VĂN MẪU"]),
                ("KT. BỘ TRƯỞNG A | KT. BỘ TRƯỞNG B\nNguyễn Văn Một\nTrần Văn Hai",
                 ["Nguyễn Văn Một", "Trần Văn Hai"]),
                ("| KT. BỘ TRƯỞNG THỨ TRƯỞNG Nguyễn Văn Một | KT. BỘ TRƯỞNG THỨ TRƯỞNG Trần Văn Hai |",
                 ["Nguyễn Văn Một", "Trần Văn Hai"])):
            with self.subTest(tail=tail):
                self.assertEqual(self.signers(tail), names)

    def test_places_recipients_and_titles_are_not_names(self):
        for tail in ("Nơi nhận:\n- UBND tỉnh Hà Giang;\nTM. CHÍNH PHỦ\nHà Nội",
                     "KT. BỘ TRƯỞNG\nCHÁNH ÁN TÒA ÁN NHÂN DÂN TỐI CAO\n(Đã ký)"):
            with self.subTest(tail=tail):
                self.assertIsNone(self.signers(tail))


if __name__ == "__main__":
    unittest.main()
