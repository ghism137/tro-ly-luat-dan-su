"""Made-up relation lines and a consolidated text with footnotes, for the B4 relation tests."""

import json

from intake.b4_relations import check_relations
from intake.structure import parse_document
from tests.fixtures_b4 import TEXT, inputs, intake, quote, row, structure

ORIGIN = "12_2090_QH20"
ORIGIN_NUMBER = "12/2090/QH20"
LAW_A = "30_2095_QH21"
LAW_B = "31_2096_QH21"
NUM_A = "30/2095/QH21"
NUM_B = "31/2096/QH21"
NOTE_A = (f"Khoản này được sửa đổi, bổ sung theo quy định tại khoản 1 Điều 2 của Luật số {NUM_A}, "
          "có hiệu lực kể từ ngày 01 tháng 01 năm 2096.")


def vbhn_text(*marks: str) -> str:
    """Chapter title, Điều 1 (two clauses) and Điều 2; `marks`: what follows each of the five places."""
    chapter, title, one, two, second = [*marks, "", "", "", "", ""][:5]
    return "\n".join([
        "VĂN BẢN HỢP NHẤT", f"Chương I{chapter}", "QUY ĐỊNH CHUNG", f"Điều 1. Phạm vi{title}",
        f"1.{one} Khoản một.", f"2.{two} Khoản hai.", f"Điều 2. Đối tượng{second}", "Nội dung điều hai."])


def line(type_="amends", source=LAW_A, target=ORIGIN, locator="d1k1", effective="2096-01-01", evidence=NOTE_A,
         source_locator="d2", **changes) -> str:
    out = {"type": type_, "source_doc_id": source, "source_locator": source_locator, "target_doc_id": target,
           "target_locator": locator, "effective_from": effective, "provenance": quote(evidence)}
    out.update(changes)
    return json.dumps(out, ensure_ascii=False)


def vbhn_inputs(text: str, notes: dict, issues: list | None = None, **changes):
    parsed = parse_document(text, "consolidated")
    tree = structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges, issues=issues or [],
                     footnotes=[{"marker": f"[^{n}]", "text": note} for n, note in notes.items()])
    base = dict(intake=intake(doc_type="vbhn"), structure=tree, text=text, catalog_row=row(),
                catalog_rows=(row(), row(id="LD-02", doc_id=ORIGIN, official_number=ORIGIN_NUMBER)))
    base.update(changes)
    return inputs(**base)


def run(ready, *lines, meta=None, manifest=()):
    merged = {"consolidates": ORIGIN, **(meta or {})}
    return check_relations(ready, lines, merged_meta=merged, manifest=manifest)


def normative(**changes):
    """The plain decree of `fixtures_b4` as the document under review."""
    base = dict(catalog_rows=(row(), row(id="LD-02", doc_id=ORIGIN, official_number=ORIGIN_NUMBER)))
    base.update(changes)
    return inputs(**base)


OWN = "05_2099_ND-CP"
OWN_FROM = {"valid_from": "2099-05-01"}
REPLACES = f"Nghị định này thay thế Luật số {ORIGIN_NUMBER}."
DOC_TEXT = TEXT + "\n" + REPLACES


def own_line(evidence=REPLACES, effective="2099-05-01", locator=None, type_="replaces", **changes) -> str:
    return line(type_, OWN, ORIGIN, locator, effective, evidence, "d2", **changes)


