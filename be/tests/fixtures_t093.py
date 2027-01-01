"""Made-up flows for T093: text A (LD-01), text B (LD-02) that ends or changes A, and decision C (LD-03) that moves
the first day of B. All go through B4 and B5."""

import datetime as dt
import hashlib
import json

from ingestion import v2_build
from ingestion.v2_split import Options
from tests import fixtures_b5 as b5
from tests import fixtures_manifest as fm
from tests.fixtures_b5 import ACCEPT_STATUS, DOC, NEW, NEW_DOC, NUM
from tests.test_ingestion_v2_build import docx

DECIDE = "12/2099/NĐ-CP"
ADMIN_DOC = "99_2099_QD-TTG"
EXPIRED, PARTLY, IN_FORCE = "het_hieu_luc_toan_bo", "het_hieu_luc_mot_phan", "con_hieu_luc"
AMENDS = f"Sửa đổi Điều 1 của Nghị định số {NUM} như sau."
_CIDS = {DOC: "LD-01", NEW_DOC: "LD-02", "12_2099_ND-CP": "LD-03", "10_2099_VBHN-BXX": "LD-04"}


def words(day: str) -> str:
    date = dt.date.fromisoformat(day)
    return f"ngày {date.day:02d} tháng {date.month} năm {date.year}"


def day_before(day: str) -> str:
    return (dt.date.fromisoformat(day) - dt.timedelta(days=1)).isoformat()


def effect(day: str) -> str:
    return f"Nghị định này có hiệu lực kể từ {words(day)}."


def moving(new: str) -> str:
    return f"Điều chỉnh hiệu lực thi hành của Nghị định số {NEW} sang {words(new)}."


def link_move(new: str) -> dict:
    """A decision recorded from a link: a reviewer adds it, and may drop it later."""
    return {"type": "reschedules", "source_doc_id": ADMIN_DOC, "source_locator": None, "target_doc_id": NEW_DOC,
            "target_locator": None, "effective_from": "2099-05-20", "new_valid_from": new, "new_valid_to": None,
            "provenance": {**b5.human(), "evidence": f"Quyết định số 99/2099/QĐ-TTg. {moving(new)}"}}


class MoveCase(b5.DataCase):
    def old(self, **changes) -> None:
        """A, approved."""
        self.item(**changes)
        self.approved()

    def act(self, day: str = "2099-05-15", sentence: str = b5.REPLACES, rtype: str = "replaces",
            place: str | None = None, approve: bool = True):
        """B: its relation to A takes effect on its own first day."""
        self.item("LD-02", NEW, extra=(sentence,), effect=effect(day), day=day,
                  lines=(b5.relation(rtype, NEW, sentence, NEW, place, effective=day),))
        return self.approved("LD-02") if approve else None

    def decide(self, new: str, approve: bool = True):
        """C: states in its own text that B takes effect on `new`."""
        sentence = moving(new)
        line = b5.relation("reschedules", DECIDE, sentence, DECIDE, None, effective="2099-05-20",
                           source_locator="d2", target_doc_id=NEW_DOC, new_valid_from=new, new_valid_to=None)
        self.item("LD-03", DECIDE, extra=(sentence,), effect=effect("2099-05-20"), day="2099-05-20", lines=(line,))
        return self.approved("LD-03") if approve else None

    def reapprove(self, catalog_id: str, decisions: list | None = None, **changes):
        asks = [ACCEPT_STATUS] if any(i["key"] == "status" for i in self.b4(catalog_id)["items"]) else []
        return self.approved(catalog_id, [*asks, *(decisions or [])], **changes)

    def flag(self, catalog_id: str = "LD-03", doc_id: str = DOC) -> dict | None:
        found = [i for i in self.report(catalog_id)["items"] if i["key"] == f"status|{doc_id}"]
        return found[0] if found else None

    def state(self, doc_id: str = DOC) -> tuple[str, str | None]:
        meta = self.meta(doc_id)
        return meta["status"], meta["valid_to"]

    def chunk_ends(self, doc_id: str = DOC) -> set[str | None]:
        """`valid_to` on the chunks of `doc_id`. The stored files become real docx first, so call this last."""
        rows = self.lines("manifest.jsonl")
        for row in rows:
            folder = self.root / "van_ban" / row["domain"] / row["doc_type"]
            text = (self.folder(_CIDS[row["doc_id"]]) / "text.md").read_text(encoding="utf-8")
            raw = docx(*text.splitlines())
            (folder / row["file_name"]).write_bytes(raw)
            row["file_sha256"] = hashlib.sha256(raw).hexdigest()
            (folder / f"{row['file_name']}.meta.json").write_text(json.dumps(row, ensure_ascii=False),
                                                                  encoding="utf-8")
        fm.write_jsonl(self.root / "van_ban" / "manifest.jsonl", rows)
        result = v2_build.build(Options.from_env(), self.root / "van_ban")
        self.assertEqual((result.blocked, result.blocked_lines), ([], []))
        ends = {c["valid_to"] for c in result.chunks if c["doc_id"] == doc_id}
        self.assertTrue(ends)
        return ends
