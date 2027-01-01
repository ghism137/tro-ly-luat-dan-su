"""The made-up batch of the end-to-end test (spec 002 T023, User Story 0): five documents of the independent test
and one `bo_qua` row. Numbers and wording are invented. `proposed.*` stands for what step B3 would write.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from tests import fixtures_docx as fx

A, B, VBHN, DECREE, PDF, DOC, COPY, SKIPPED = ("LD-10", "LD-11", "LD-01", "LD-02", "LD-03", "LD-04", "LD-05",
                                               "LD-06")
NUMBERS = {
    A: "905/2018/NĐ-CP",  # repealed by the PDF decree, in the catalog only
    B: "900/2019/NĐ-CP",  # original of the consolidated text, in the catalog only
    VBHN: "10/2022/VBHN-BXX", DECREE: "901/2020/NĐ-CP", PDF: "903/2021/NĐ-CP", DOC: "904/2020/NĐ-CP",
    COPY: "901/2020/NĐ-CP", SKIPPED: "907/2020/NĐ-CP",
}
AMENDER = "902/2021/NĐ-CP"


def doc_id(number: str) -> str:
    return number.replace("/", "_").replace("Đ", "D")


ISSUER = "CHÍNH PHỦ"
MOTTO = "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM"
SIGNER = "Nguyễn Văn Mẫu"
SIGNATURE = ["TM. CHÍNH PHỦ", "THỦ TƯỚNG", SIGNER]
TITLE = "Quy định thử nghiệm về việc mẫu"


def head(number: str, date: str) -> list[str]:
    return [ISSUER, MOTTO, f"Số: {number}", f"Hà Nội, ngày {date}", "NGHỊ ĐỊNH", TITLE]


def effect(date: str) -> str:
    return f"Nghị định này có hiệu lực kể từ ngày {date}."


DECREE_EFFECT = effect("01 tháng 3 năm 2020")
PDF_EFFECT = effect("01 tháng 6 năm 2021")
REPEAL = f"Nghị định số {NUMBERS[A]} hết hiệu lực kể từ ngày Nghị định này có hiệu lực."
ORIGINAL = (f"Nghị định số {NUMBERS[B]} có hiệu lực kể từ ngày 01 tháng 5 năm 2019, được sửa đổi, bổ sung bởi "
            f"Nghị định số {AMENDER}.")
ORIGINAL_EFFECT = ORIGINAL.split(", được sửa")[0]
NOTE = (f"Khoản này được sửa đổi, bổ sung theo quy định tại Điều 1 của Nghị định số {AMENDER}, "
        "có hiệu lực kể từ ngày 01 tháng 3 năm 2021.")


def _docx(lines: list[str], footnotes: dict[int, str] | None = None) -> bytes:
    body = "".join(fx.paragraph(*line) if isinstance(line, tuple) else fx.paragraph(line) for line in lines)
    return fx.make_docx(body, footnotes=footnotes)


def vbhn_docx() -> bytes:
    lines = [*head(NUMBERS[VBHN], "05 tháng 01 năm 2022")[:4], "VĂN BẢN HỢP NHẤT", "NGHỊ ĐỊNH", TITLE, ORIGINAL,
             "Điều 1. Phạm vi", "1. Khoản một giữ nguyên theo bản gốc.",
             ("2. Khoản hai đã được sửa đổi theo bản mới.", fx.footnote_ref(2)),
             "Điều 2. Đối tượng", "Nội dung điều hai.", *SIGNATURE]
    return _docx(lines, {2: NOTE})


def decree_docx() -> bytes:
    return _docx([*head(NUMBERS[DECREE], "10 tháng 01 năm 2020"), "Điều 1. Phạm vi", "Nội dung thử nghiệm.",
                  "Điều 2. Hiệu lực thi hành", DECREE_EFFECT, *SIGNATURE, "PHỤ LỤC I", "DANH MỤC MẪU",
                  "Mẫu số một dùng để thử nghiệm."])


def old_word() -> bytes:
    return b"\xd0\xcf\x11\xe0 made-up .doc bytes"


def converted_docx() -> bytes:
    return _docx([*head(NUMBERS[DOC], "02 tháng 02 năm 2020"), "Điều 1. Phạm vi", "Nội dung từ file doc.",
                  "Điều 2. Hiệu lực thi hành", effect("01 tháng 4 năm 2020"), *SIGNATURE])


def pdf_bytes(*pages: list[str]) -> bytes:
    """A text-layer PDF: one byte per character, mapped back to Vietnamese by a ToUnicode table."""
    chars = sorted({c for page in pages for line in page for c in line})
    code = {c: i + 33 for i, c in enumerate(chars)}
    table = "".join(f"<{code[c]:02X}> <{ord(c):04X}>\n" for c in chars)
    cmap = ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CMapName /Mau def\n"
            "1 begincodespacerange\n<00> <FF>\nendcodespacerange\n"
            f"{len(chars)} beginbfchar\n{table}endbfchar\nendcmap\nend\nend")
    objects = ["<< /Type /Catalog /Pages 2 0 R >>", "",
               "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 4 0 R >>",
               f"<< /Length {len(cmap)} >>\nstream\n{cmap}\nendstream"]
    kids = []
    for lines in pages:
        text = " ".join(f"<{''.join(f'{code[c]:02X}' for c in line)}> Tj 0 -14 Td" for line in lines)
        stream = f"BT /F1 10 Tf 40 800 Td {text} ET"
        page_id = len(objects) + 1
        kids.append(f"{page_id} 0 R")
        objects.append("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                       f"/Resources << /Font << /F1 3 0 R >> >> /Contents {page_id + 1} 0 R >>")
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
    out, offsets = "%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n"
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    return out.encode("ascii")


def decree_pdf() -> bytes:
    return pdf_bytes([*head(NUMBERS[PDF], "12 tháng 4 năm 2021"), "Điều 1. Phạm vi", "Nội dung bản PDF thử.",
                      "Điều 2. Hiệu lực thi hành", PDF_EFFECT, REPEAL, *SIGNATURE])


def catalog() -> list[dict]:
    status = {A: "con_hieu_luc", B: "chua_xac_dinh", DECREE: "chua_xac_dinh", SKIPPED: "con_hieu_luc"}
    download = {A: "chua_tim", B: "chua_tim", SKIPPED: "bo_qua"}
    return [fx.catalog_row(
        i, official_number=n, doc_id="", groups="LD1", title=f"Văn bản mẫu {i}",
        status=status.get(i, "con_hieu_luc"), download_status=download.get(i, "da_tai"),
        source_url=f"https://vbpl.vn/trang-mau-{i}") for i, n in NUMBERS.items()]


def make_inbox(root: Path) -> None:
    fx.make_data_tree(root, catalog())
    folder = root / "nhap" / "quy_pham" / "LD"
    pdf = decree_pdf()
    for name, data in ((f"{VBHN}.docx", vbhn_docx()), (f"{DECREE}.docx", decree_docx()), (f"{PDF}.pdf", pdf),
                       (f"{DOC}.doc", old_word()), (f"{COPY}.docx", decree_docx()), (f"{SKIPPED}.docx", b"x")):
        (folder / name).write_bytes(data)
    (root / "xu_ly" / "kiem_dang_file.csv").write_text(
        f"sha256,ket_qua,model_ket_qua\n{hashlib.sha256(pdf).hexdigest()},chu,chu\n", encoding="utf-8-sig")


def accept_decision(key: str, day: str, **extra) -> dict:
    """`accept` for one report key; `status` carries the day the link was opened (spec 002 FR-017)."""
    out = {"key": key, "action": "accept", **extra}
    if key == "status":
        out["provenance"] = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": day}
    return out


def _proof(evidence: str, file_name: str) -> dict:
    return {"method": "agent", "evidence": evidence, "evidence_file": file_name, "agent": "sonnet"}


def propose(root: Path, catalog_id: str, **edit) -> None:
    """Write `proposed.meta.json` and `proposed.relations.jsonl` of one work item; `edit` replaces fields."""
    folder = root / "xu_ly" / catalog_id
    intake = json.loads((folder / "intake.json").read_text(encoding="utf-8"))
    name, this = intake["file_name"], intake["doc_id"]

    def field(value, evidence):
        return {"value": value, "provenance": _proof(evidence, name)}

    fields = {"official_title": field(TITLE, TITLE), "short_name": field("Nghị định thử", TITLE)}
    lines = []
    if catalog_id == VBHN:
        fields |= {"valid_from": field("2019-05-01", ORIGINAL_EFFECT),
                   "consolidates": field(doc_id(NUMBERS[B]), ORIGINAL),
                   "consolidated_through": field([doc_id(AMENDER)], ORIGINAL)}
        lines.append({"type": "amends", "source_doc_id": doc_id(AMENDER), "source_locator": "d1",
                      "target_doc_id": doc_id(NUMBERS[B]), "target_locator": "d1k2", "effective_from": "2021-03-01",
                      "provenance": _proof(NOTE, name)})
    elif catalog_id == DECREE:
        fields["valid_from"] = field("2020-03-01", DECREE_EFFECT)
    elif catalog_id == PDF:
        fields["valid_from"] = field("2021-06-01", PDF_EFFECT)
        lines.append({"type": "repeals", "source_doc_id": this, "source_locator": "d2",
                      "target_doc_id": doc_id(NUMBERS[A]), "target_locator": None, "effective_from": "2021-06-01",
                      "provenance": _proof(REPEAL, name)})
    else:
        fields["valid_from"] = field("2020-04-01", effect("01 tháng 4 năm 2020"))
    fields.update(edit)
    (folder / "proposed.meta.json").write_text(json.dumps(
        {"id": catalog_id, "doc_id": this, "agent": "sonnet", "created_at": "2026-12-01", "fields": fields,
         "not_found": [], "conflicts": []}, ensure_ascii=False), encoding="utf-8")
    (folder / "proposed.relations.jsonl").write_bytes(
        "".join(json.dumps(line, ensure_ascii=False) + "\n" for line in lines).encode("utf-8"))
