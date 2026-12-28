import copy
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from intake import report_md
from intake.b4_values import Files
from intake.b5_fields import EDITABLE, check_override
from intake.b5_review import ApproveError
from intake.report_md import ReportError, render_report, write_report_md
from intake.schemas import load_schemas

_URL = "https://vbpl.vn/van-ban?id=1&tab=2"


def _item(code, severity="block", key="valid_from", **extra):
    return {"kind": "field", "key": key, "code": code, "severity": severity, "detail": f"mô tả {key}", **extra}


def _report(items=(), meta=None, relations=()):
    items = list(items)
    return {
        "id": "LD-01",
        "doc_id": "01_2020_ND-CP",
        "inputs_sha256": "0" * 64,
        "passed": not any(i["severity"] == "block" for i in items),
        "items": items,
        "merged_meta": {} if meta is None else meta,
        "relations": list(relations),
    }


def _relation(method="agent", quote="Bãi bỏ văn bản số 02/2010/NĐ-CP"):
    provenance = {"method": method, "evidence": quote, "evidence_file": "vb.docx"}
    if method == "agent":
        provenance["agent"] = "sonnet"
    return {"relation_id": "0" * 16, "type": "repeals", "source_doc_id": "01_2020_ND-CP", "source_locator": "d3",
            "target_doc_id": "02_2010_ND-CP", "target_locator": None, "effective_from": "2020-01-01",
            "provenance": provenance}


def _section(text, start):
    body = text.split(f"\n## {start}", 1)[1]
    return body.split("\n## ", 1)[0]


class GuidanceTests(unittest.TestCase):
    def test_unknown_targets_are_one_line_each_with_every_key(self):
        keys = [f"amends|09_2099_ND-CP#d{n}|12_2090_QH20#d{n}" for n in range(1, 4)]
        keys.append("guides|09_2099_ND-CP#|31_2096_QH21#")
        items = [_item("unknown_target", "warn", key) for key in keys]
        text = render_report(_report(items))
        self.assertIn("(mã `unknown_target`, 4 mục)", text)
        lines = [x for x in _section(text, "Cảnh báo").split("\n") if x.startswith("- ")]
        self.assertEqual([x.split(";")[0] for x in lines],
                         ["- `12_2090_QH20`: 3 quan hệ", "- `31_2096_QH21`: 1 quan hệ"])
        for key in keys:
            self.assertEqual(text.count(f"`{key}`"), 1)

    def test_missing_field_guidance_asks_only_what_b5_takes(self):
        """The link-check advice stands exactly on the fields whose `method=human` override B5 accepts."""
        files = Files("vb.docx", "chữ", {})
        proof = {"method": "human", "source_url": "https://vbpl.vn/x", "checked_at": "2099-01-01"}
        fields = load_schemas()["document-meta.schema.json"]["required"]
        for name in (*fields, "signers", "consolidates", "precedent"):
            text = render_report(_report([_item("missing_required", key=name)]))
            taken = name in EDITABLE
            if taken:
                try:
                    check_override(name, {"value": "x", "provenance": proof}, files, today=dt.date(2099, 6, 1))
                except ApproveError:
                    taken = False
            self.assertEqual("kèm địa chỉ trang đã xem" in text, taken, name)
            self.assertEqual("Phải có câu trích" in text, name in EDITABLE and not taken, name)
            self.assertEqual("Không điền được" in text, name not in EDITABLE, name)

    def test_fields_with_different_advice_are_grouped_under_each(self):
        items = [_item("missing_required", key=k) for k in ("issued_date", "valid_from", "official_number")]
        block = _section(render_report(_report(items)), "Mục chặn")
        self.assertEqual(block.count("Việc cần làm:"), 2)
        quoted = block.split("Phải có câu trích")[1].split("Việc cần làm:")[0]
        self.assertIn("`issued_date`", quoted)
        self.assertIn("`official_number`", quoted)
        self.assertNotIn("`valid_from`", quoted)


class ReportMarkdownTests(unittest.TestCase):
    def test_first_line_counts_blocks_and_blocks_come_before_warnings(self):
        items = [_item("signer_missing", "warn", "signers"), _item("catalog_mismatch", key="official_number"),
                 _item("missing_required")]
        text = render_report(_report(items))
        first = text.splitlines()[0]
        self.assertIn("CHƯA DUYỆT ĐƯỢC: còn 2 mục chặn", first)
        self.assertLess(text.index("`official_number`"), text.index("`signers`"))
        self.assertLess(text.index("`valid_from`"), text.index("## Cảnh báo"))

    def test_first_line_when_approvable_and_when_flag_disagrees(self):
        report = _report([_item("signer_missing", "warn")])
        self.assertTrue(render_report(report).startswith("**DUYỆT ĐƯỢC"))
        report["passed"] = False
        self.assertTrue(render_report(report).startswith("**CHƯA DUYỆT ĐƯỢC"))
        report = _report([_item("schema")])
        report["passed"] = True
        self.assertTrue(render_report(report).startswith("**CHƯA DUYỆT ĐƯỢC"))

    def test_every_schema_code_has_a_vietnamese_name_and_action(self):
        codes = load_schemas()["report.schema.json"]["properties"]["items"]["items"]["properties"]["code"]["enum"]
        self.assertEqual(sorted(report_md.CODES), sorted(codes))
        text = render_report(_report([_item(code, key="valid_from" if code == "missing_required" else code)
                                      for code in codes]))
        for code in codes:
            name, action = report_md.CODES[code]
            self.assertIn(f"### {name} (mã `{code}`, 1 mục)", text)
            self.assertIn(f"Việc cần làm: {action}", text)

    def test_code_without_a_name_is_still_printed(self):
        with mock.patch.dict(report_md.CODES):
            del report_md.CODES["checklist"]
            text = render_report(_report([_item("checklist", key="muc-la")]))
        self.assertIn("Mã chưa có tên tiếng Việt (mã `checklist`", text)
        self.assertIn("`muc-la`", text)

    def test_link_is_printed_at_the_item(self):
        report = _report([_item("status_unconfirmed", key="status", source_url=_URL)])
        self.assertIn(f"  - Mở link: <{_URL}>", _section(render_report(report), "Mục chặn"))
        fallback = render_report(_report([_item("missing_required")], {"source_url": _URL}))
        self.assertIn(f"  - Mở link: <{_URL}>", _section(fallback, "Mục chặn"))
        self.assertIn("không có địa chỉ trang nguồn", render_report(_report([_item("missing_required")])))
        warned = render_report(_report([_item("agent_value", "warn", source_url=_URL)]))
        self.assertIn(f"Mở link: <{_URL}>", _section(warned, "Cảnh báo"))

    def test_unsafe_url_is_not_a_link(self):
        url = "https://vbpl.vn/a> <img src=x>"
        text = render_report(_report([_item("status_unconfirmed", source_url=url)]))
        self.assertIn(f"Mở link: `{url}`", text)

    def test_item_fields_are_printed(self):
        item = _item("status_conflict", "warn", "status", value="con_hieu_luc", catalog_value="chua_xac_dinh",
                     evidence="câu trích thử", evidence_file="vb.docx", method="file_text")
        text = render_report(_report([item]))
        for part in ("`con_hieu_luc`", "`chua_xac_dinh`", "`câu trích thử`", "`vb.docx`", "`file_text`",
                     "`mô tả status`"):
            self.assertIn(part, text)

    def test_agent_values_are_listed_separately(self):
        meta = {
            "short_name": "Tên ngắn thử",
            "official_number": "01/2020/NĐ-CP",
            "provenance": {
                "short_name": {"method": "agent", "agent": "gemini", "evidence": "trích tên ngắn",
                               "evidence_file": "vb.docx"},
                "official_number": {"method": "file_text", "evidence": "trích số hiệu", "evidence_file": "vb.docx"},
            },
            "effective_exceptions": [{"locators": ["d5"], "valid_from": "2021-01-01", "provenance": {
                "method": "agent", "agent": "sonnet", "evidence": "trích ngoại lệ", "evidence_file": "vb.docx"}}],
        }
        items = [_item("agent_value", "warn", "short_name", value="Tên ngắn thử", method="agent"),
                 _item("evidence_not_found", key="issuer", value="Bộ thử", method="agent", evidence="trích bị loại")]
        section = _section(render_report(_report(items, meta, [_relation()])), "Giá trị do agent đọc (4)")
        for part in ("`short_name` = `Tên ngắn thử`: trích `trích tên ngắn` trong file `vb.docx`, agent `gemini`",
                     "`trích ngoại lệ`", "`repeals|01_2020_ND-CP#d3|02_2010_ND-CP#`", "`trích bị loại`"):
            self.assertIn(part, section)
        self.assertNotIn("trích số hiệu", section)

    def test_special_characters_cannot_break_the_layout(self):
        value = "a|b\n## Đã duyệt <script> [bấm](http://x.test) `x`\u202e"
        meta = {"short_name": value, "khoa_la": {"k": "v|w"}}
        items = [_item("schema", key="short_name", value=value, evidence=value, evidence_file="vb.docx")]
        text = render_report(_report(items, meta))
        self.assertNotIn("\n## Đã duyệt", text)
        self.assertNotIn("\u202e", text)
        self.assertIn("\\u202e", text)
        self.assertIn("``a|b ## Đã duyệt <script> [bấm](http://x.test) `x`\\u202e``", text)
        rows = [line for line in text.splitlines() if line.startswith("| ")]
        self.assertEqual(len(rows), 3)
        for row in rows:
            self.assertEqual(row.replace("\\|", "").count("|"), 4, row)
        self.assertIn("`khoa_la`", text)

    def test_long_values_are_cut_and_say_so_but_keys_are_not(self):
        key = "k" * 600
        item = _item("schema", key=key, value="v" * 400, evidence="e" * 500, evidence_file="vb.docx")
        text = render_report(_report([item]))
        self.assertIn(key, text)
        self.assertNotIn("v" * 301, text)
        self.assertIn("đã cắt, còn 100 ký tự", text)
        self.assertIn("e" * 500, text)

    def test_relations_and_meta_are_listed(self):
        meta = {"official_number": "01/2020/NĐ-CP", "valid_to": None}
        relation = _relation("file_text")
        relation["partial"] = True
        text = render_report(_report([], meta, [relation]))
        self.assertIn("| Số hiệu (`official_number`) | `01/2020/NĐ-CP` |", text)
        self.assertIn("(để trống)", text)
        self.assertIn("- bãi bỏ: `01_2020_ND-CP` (`d3`) → `02_2010_ND-CP` (cả văn bản), từ `2020-01-01`, "
                      "chỉ một phần chữ; nguồn `file_text`", text)

    def test_empty_report(self):
        text = render_report(_report())
        self.assertIn("Không có mục nào trong hàng đợi duyệt.", text)
        self.assertIn("## Giá trị do agent đọc (0)", text)
        self.assertNotIn("## Mục chặn", text)

    def test_same_input_gives_same_bytes_and_input_is_unchanged(self):
        report = _report([_item("schema")], {"b_la": 1, "a_la": 2}, [_relation()])
        before = copy.deepcopy(report)
        other = {**report, "merged_meta": {"a_la": 2, "b_la": 1}}
        self.assertEqual(render_report(report), render_report(other))
        self.assertEqual(report, before)

    def test_wrong_schema_is_an_error_and_writes_nothing(self):
        bad = _report([_item("schema")])
        del bad["items"][0]["severity"]
        for wrong in (bad, [], {}, _report([_item("ma_khong_co")])):
            with self.assertRaisesRegex(ReportError, "không đúng schema"):
                render_report(wrong)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "report.md"
            write_report_md(path, _report())
            written = path.read_bytes()
            with self.assertRaises(ReportError):
                write_report_md(path, bad)
            self.assertEqual(path.read_bytes(), written)
            self.assertEqual(written, render_report(_report()).encode("utf-8"))
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["report.md"])


if __name__ == "__main__":
    unittest.main()
