"""A made-up work item for the B4 tests: text, structure, intake, proposal and catalog row."""

import datetime as dt

from intake.b4_check import Inputs, build_report

NUMBER = "05/2099/NĐ-CP"
NAME = "05_2099_ND-CP__quy_dinh_thu.docx"
URL = "https://vbpl.vn/x"
ISSUER = "CHÍNH PHỦ"
NUMBER_LINE = f"Số: {NUMBER}"
DATE_LINE = "Hà Nội, ngày 02 tháng 3 năm 2099"
TITLE = "NGHỊ ĐỊNH Quy định thử nghiệm về việc mẫu"
EFFECT = "Nghị định này có hiệu lực kể từ ngày 01 tháng 5 năm 2099."
EXCEPTION = "Điều 1 có hiệu lực từ ngày 01 tháng 7 năm 2099."
SIGNER = "Nguyễn Văn Mẫu"
TEXT = "\n".join([ISSUER, NUMBER_LINE, DATE_LINE, TITLE, "Điều 1. Phạm vi", EXCEPTION, "Điều 2. Hiệu lực", EFFECT,
                  SIGNER])
TODAY = dt.date(2099, 6, 1)


def quote(evidence: str, method: str = "agent", file: str = NAME) -> dict:
    out = {"method": method, "evidence": evidence, "evidence_file": file}
    if method == "agent":
        out["agent"] = "sonnet"
    return out


def node(locator: str, level: str = "dieu", start: int = 0, end: int = 0) -> dict:
    return {"locator": locator, "level": level, "label": locator, "char_start": start, "char_end": end}


def intake(**changes) -> dict:
    out = {
        "id": "LD-01", "inputs_sha256": "0" * 64, "stopped": None, "doc_id": "05_2099_ND-CP", "domain": "lao_dong",
        "doc_type": "nghi_dinh", "text_source": "docx", "file_name": NAME, "file_path": "xu_ly/LD-01/" + NAME,
        "file_format": "docx", "file_sha256": "a" * 64, "retrieved_at": "2099-05-20T10:00:00+07:00", "crawler": "m1",
    }
    out.update(changes)
    return out


def structure(fields: dict | None = None, **changes) -> dict:
    out = {
        "id": "LD-01", "doc_id": "05_2099_ND-CP", "inputs_sha256": "0" * 64, "parser_version": "structure-1",
        "stopped": None, "nodes": [node("d1"), node("d2")], "excluded_ranges": [], "footnotes": [],
        "errors": [], "issues": [],
        "fields": {
            "official_number": {"value": NUMBER, "provenance": quote(NUMBER_LINE, "file_text")},
            "issued_date": {"value": "2099-03-02", "provenance": quote(DATE_LINE, "file_text")},
            "issuer": {"value": "Chính phủ", "provenance": quote(ISSUER, "file_text")},
            "signers": {"value": [SIGNER], "provenance": quote(SIGNER, "file_text")},
        },
    }
    out["fields"].update(fields or {})
    out.update(changes)
    return out


def proposed(fields: dict | None = None, **changes) -> dict:
    out = {
        "id": "LD-01", "doc_id": "05_2099_ND-CP", "agent": "sonnet", "created_at": "2099-05-21",
        "not_found": [], "conflicts": [],
        "fields": {
            "official_title": {"value": TITLE, "provenance": quote(TITLE)},
            "short_name": {"value": "Nghị định thử 2099", "provenance": quote(TITLE)},
            "valid_from": {"value": "2099-05-01", "provenance": quote(EFFECT)},
        },
    }
    out["fields"].update(fields or {})
    out.update(changes)
    return out


def row(**changes) -> dict:
    out = {
        "id": "LD-01", "title": "Văn bản thử", "official_number": NUMBER, "doc_id": "05_2099_ND-CP",
        "domain": "lao_dong", "groups": "LD1 LD2", "role": "Gốc", "priority": "P1", "verify": "",
        "status": "con_hieu_luc", "download_status": "da_tai", "source_url": URL, "source_site": "vbpl.vn",
        "assignee": "m1", "notes": "",
    }
    out.update(changes)
    return out


def inputs(**changes) -> Inputs:
    base = dict(intake=intake(), structure=structure(), text=TEXT, proposed=proposed(), catalog_row=row(),
                today=TODAY, inputs_sha256="b" * 64)
    base.update(changes)
    return Inputs(**base)


def report(**changes) -> dict:
    return build_report(inputs(**changes))


def codes(result: dict, key: str | None = None) -> set:
    return {(i["code"], i["severity"]) for i in result["items"] if key is None or i["key"] == key}


def relation(type_: str, effective: str, locator: str | None = None, **changes) -> dict:
    out = {
        "relation_id": "1" * 16, "type": type_, "source_doc_id": "09_2099_ND-CP", "source_locator": "d1",
        "target_doc_id": "05_2099_ND-CP", "target_locator": locator, "effective_from": effective,
        "provenance": quote(f"Nghị định số {NUMBER} hết hiệu lực", "file_text", "09_2099_ND-CP__khac.docx"),
    }
    out.update(changes)
    return out
