"""Made-up articles with sentences that end other texts, for the `repeal_without_relation` tests (T073)."""

import json

from intake.b4_relations import check_relations
from intake.structure import parse_document
from tests import fixtures_b4 as f

CODE = "repeal_without_relation"
OWN = "05_2099_ND-CP"
A = "Nghị định số 09/2098/NĐ-CP"
B = "Nghị định số 10/2098/NĐ-CP"
A_ID = "09_2098_ND-CP"
B_ID = "10_2098_ND-CP"


def article(*lines: str, title: str = "Hiệu lực thi hành", number: int = 1) -> str:
    return "\n".join([f"Điều {number}. {title}", *lines])


def ready(*articles: str, genre: str = "standard", footnotes: tuple = (), **changes):
    text = "\n".join([f.ISSUER, f.NUMBER_LINE, f.DATE_LINE, f.TITLE, *articles, f.SIGNER])
    parsed = parse_document(text, genre)
    notes = [{"marker": f"[^{n}]", "text": note} for n, note in enumerate(footnotes, 1)]
    tree = f.structure(nodes=parsed.nodes, excluded_ranges=parsed.excluded_ranges, footnotes=notes)
    return f.inputs(text=text, structure=tree, **changes)


def run(*articles: str, relations: tuple = (), **changes) -> list[dict]:
    lines = [json.dumps(row, ensure_ascii=False) for row in relations]
    return check_relations(ready(*articles, **changes), lines, merged_meta={"valid_from": "2099-05-01"})[0]


def asked(*articles: str, **changes) -> list[str]:
    """Keys of the blocking entries."""
    return sorted(i["key"] for i in run(*articles, **changes) if i["code"] == CODE)


def targets(sentence: str, **changes) -> list[str]:
    """`doc_id` of the texts one sentence of a plain clause is asked a relation for."""
    return sorted(key.split("|")[1] for key in asked(article("1. " + sentence), **changes))


def warned(*articles: str) -> list[str]:
    return [i["detail"] for i in run(*articles) if i["code"] == "checklist" and i["key"].startswith("repeal|")]


def stored(target: str, locator: str | None = None, type_: str = "repeals", **changes) -> dict:
    """A relation already approved from a file of another work item, the source being the document checked."""
    out = f.relation(type_, "2099-05-01", locator, source_doc_id=OWN, target_doc_id=target)
    out.update(changes)
    return out


def left(sentence: str, *held: dict) -> list[str]:
    return asked(article("1. " + sentence), approved_relations=held)
