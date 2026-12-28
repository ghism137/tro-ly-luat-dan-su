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


class OneCellTests(unittest.TestCase):
    """The docx reader joins the paragraphs of a cell with spaces, so one cell holds several things."""

    LEFT = "CHÍNH PHỦ ____ Số: 12/2099/NĐ-CP"
    NATIONAL = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM Độc lập - Tự do - Hạnh phúc ____"
    RIGHT = f"{NATIONAL} {DATE}"
    AGENCY = "VĂN PHÒNG QUỐC HỘI Số: 19/VBHN-VPQH"
    CERTIFY = "XÁC THỰC VĂN BẢN HỢP NHẤT Hà Nội, ngày 3 tháng 2 năm 2099 CHỦ NHIỆM Nguyễn Văn Mẫu"

    def header(self, right=RIGHT):
        return run(f"| {self.LEFT} | {right} |\nNGHỊ ĐỊNH\nCăn cứ văn bản mẫu;")

    def certified(self, agency=AGENCY, certify=CERTIFY):
        return run(ConsolidatedTests.HEAD, f"| {agency} | {certify} |", "vbhn")

    def numbered_head(self, agency="BỘ NỘI VỤ", certifier=""):
        head = (f"| {agency} -------- | {self.NATIONAL} |\n| --- | --- |\n| Số: 18/VBHN-BNV | {DATE} |\n"
                "NGHỊ ĐỊNH\nQuy định mẫu\nCăn cứ văn bản mẫu;")
        return run(head, f"| {certifier} | XÁC THỰC VĂN BẢN HỢP NHẤT CHỦ NHIỆM Nguyễn Văn Mẫu |", "vbhn")

    def test_header_cells(self):
        values = self.header()[0]
        self.assertEqual((values["official_number"], values["issued_date"], values["issuer"]),
                         ("12/2099/NĐ-CP", "2099-03-05", "CHÍNH PHỦ"))

    def test_a_citation_or_a_second_date_in_the_header_cell_is_not_taken(self):
        for right in (self.RIGHT.replace(DATE, "theo văn bản mẫu " + DATE), self.RIGHT + " và ngày 4 tháng 3 năm 2099",
                      f"{self.RIGHT} ____ Hà Nội, ngày 4 tháng 3 năm 2099"):
            with self.subTest(right=right):
                self.assertNotIn("issued_date", self.header(right)[0])

    def test_certification_row(self):
        self.assertEqual(self.certified()[0], {"official_number": "19/VBHN-VPQH", "issued_date": "2099-02-03",
                                               "issuer": "VĂN PHÒNG QUỐC HỘI", "signers": ["Nguyễn Văn Mẫu"]})

    def test_cited_numbers_and_dates_in_the_certification_row_are_not_taken(self):
        self.assertNotIn("official_number", self.certified("Theo văn bản Số: 19/VBHN-VPQH")[0])
        for certify in (self.CERTIFY.replace("Hà Nội,", "theo văn bản mẫu Hà Nội,"),
                        self.CERTIFY.replace("CHỦ NHIỆM", "về việc mẫu CHỦ NHIỆM")):
            with self.subTest(certify=certify):
                self.assertNotIn("issued_date", self.certified(certify=certify)[0])

    def test_two_numbers_or_dates_in_certification_stay_empty(self):
        second = " | XÁC THỰC VĂN BẢN HỢP NHẤT Hà Nội, ngày 4 tháng 2 năm 2099 KT. BỘ TRƯỞNG"
        values = self.certified(self.AGENCY + " ____ Số: 20/VBHN-VPQH", self.CERTIFY + second)[0]
        self.assertNotIn("official_number", values)
        self.assertNotIn("issued_date", values)

    def test_the_letterhead_names_the_agency_when_the_certification_does_not(self):
        self.assertEqual(self.numbered_head()[0], {"official_number": "18/VBHN-BNV", "issued_date": "2099-03-05",
                                                   "issuer": "BỘ NỘI VỤ", "signers": ["Nguyễn Văn Mẫu"]})
        self.assertEqual(self.numbered_head(certifier="BỘ NỘI VỤ")[0]["issuer"], "BỘ NỘI VỤ")

    def test_two_different_agencies_stay_empty(self):
        values, issues, _, _ = self.numbered_head(certifier="BỘ TƯ PHÁP")
        self.assertNotIn("issuer", values)
        self.assertIn("field_ambiguous", issues)

    def test_a_signature_beside_a_long_recipient_list(self):
        recipients = "Nơi nhận: " + "- Cơ quan nhận thử nghiệm; " * 30 + "- Lưu: VT, ABC (2b)."
        tail = f"| {recipients} | TM. CHÍNH PHỦ THỦ TƯỚNG Nguyễn Văn Mẫu |"
        values, _, fields, text = run(tail=tail)
        self.assertEqual(values["signers"], ["Nguyễn Văn Mẫu"])
        quote = fields["signers"]["provenance"]["evidence"]
        self.assertEqual(quote, "TM. CHÍNH PHỦ THỦ TƯỚNG Nguyễn Văn Mẫu")
        self.assertIn(quote, text)


class BlankInTextTests(unittest.TestCase):
    def blanks(self, head, tail=TAIL, doc_type="nghi_dinh"):
        _, _, _, text = run(head, tail, doc_type)
        issues = extract_fields(text, parse_document(text).excluded_ranges, doc_type, "mau.pdf")[1]
        return {i["detail"].split(":")[0] for i in issues if i["code"] == "field_blank_in_text"}

    def test_a_number_and_date_left_blank_by_the_file_are_reported(self):
        head = HEAD.replace("Số: 01/2099/NĐ-CP", "Số:      /2099/NĐ-CP")
        for date in ("Hà Nội, ngày    tháng    năm 2099", "Hà Nội, ngày 5 tháng    năm 2099"):
            with self.subTest(date=date):
                blank = head.replace(DATE, date)
                self.assertEqual(self.blanks(blank), {"official_number", "issued_date"})
                self.assertFalse(run(blank)[0].keys() & {"official_number", "issued_date"})
        self.assertEqual(self.blanks(HEAD), set())

    def test_blank_fields_of_a_certification(self):
        cert = ConsolidatedTests.CERT.replace("09/VBHN-BNV", "/VBHN-BNV").replace("ngày 8 tháng 9", "ngày   tháng 9")
        self.assertEqual(self.blanks(ConsolidatedTests.HEAD, cert, "vbhn"), {"official_number", "issued_date"})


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
