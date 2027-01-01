"""The Vietnamese names and advice of the queue codes `report.md` prints (spec 002 data-model §4)."""

from __future__ import annotations

from intake.b5_fields import BY_PERSON, BY_PERSON_IF_BLANK, EDITABLE

# code → (name, what the reviewer has to do). The order is the order of the groups in the report.
CODES: dict[str, tuple[str, str]] = {
    "stale_input": ("Báo cáo đã cũ so với file đầu vào", "Chạy lại bước kiểm (B2, B4) rồi mới duyệt."),
    "schema": ("Dữ liệu sai khuôn quy định", "Sửa giá trị hoặc quan hệ được nêu cho đúng khuôn."),
    "structure_error": ("Lỗi cấu trúc văn bản", "Đối chiếu với file văn bản. Chỉ được chấp nhận (accept) kèm lời giải "
                        "thích (note) không rỗng; không sửa hay bỏ được."),
    "evidence_not_found": ("Không tìm thấy câu trích trong file", "Giá trị đã bị loại. "
                           "Mở file, tìm đúng câu rồi nhập lại."),
    "value_mismatch": ("Giá trị không khớp câu trích", "Giá trị đã bị loại. Đọc câu trích rồi nhập giá trị đúng."),
    "catalog_mismatch": ("Số hiệu khác danh mục", "Kiểm số hiệu trong văn bản: sai file tải về hay sai dòng danh mục."),
    "source_mismatch": ("Lệch với trang nguồn đã lưu", "Mở link, xem bên nào đúng (ngày hiệu lực, địa chỉ trang)."),
    "missing_required": ("Thiếu trường bắt buộc", "Mở link, tìm giá trị và điền vào, kèm địa chỉ trang đã xem."),
    "suspension": ("Ngưng hiệu lực", "Thêm quan hệ `suspends` bằng `add_relations`; không `accept`, `override` được. "
                   "Riêng mục key `suspends` (B3 ghi): nếu câu đó không nói về ngưng hiệu lực thì `drop` kèm `note` "
                   "nêu lý do (một `drop` bỏ mọi mục cùng key, đọc hết trước)."),
    "expiry_with_exception": ("Hết hiệu lực có ngoại lệ \"trừ\"", "Ghi ngoại lệ bằng `override` (`expiry_exceptions` "
                              "trên chính văn bản, hoặc `exceptions` tại khóa quan hệ `repeals`/`replaces`), thêm quan "
                              "hệ có `exceptions` (`add_relations`), hoặc `drop` kèm `note` khi câu không phải ngoại "
                              "lệ. Không `accept` được."),
    "own_expiry_missing": ("Văn bản tự ghi ngày hết hiệu lực mà chưa có valid_to", "`override` điền `valid_to` (hoặc "
                           "mục `effective_exceptions` có `valid_to` khi `key` là `effective_exceptions|{vị trí}`) "
                           "kèm `provenance`, hoặc `drop` kèm `note` khi câu không nói vậy. Không `accept` được."),
    "retroactive_missing": ("Áp dụng trở về trước nhưng chưa có mục retroactive", "Thêm mục vào `retroactive` bằng "
                            "`override` tại đúng `key` (`locators`, `applies_from`, `condition`, kèm câu trích "
                            "`provenance`), hoặc `drop` kèm `note` nếu câu không áp dụng trở về trước. Không `accept` "
                            "được."),
    "reschedule_missing": ("Đổi ngày hiệu lực của văn bản khác nhưng chưa có quan hệ reschedules", "Thêm quan hệ "
                           "`reschedules` (`add_relations`, gồm `new_valid_from`, `new_valid_to` với ít nhất một ngày, "
                           "`effective_from` là ngày quyết định có hiệu lực), hoặc `drop` kèm `note` nếu câu không "
                           "đổi ngày hiệu lực. Không `accept`, `override` được."),
    "guides_missing": ("Văn bản hướng dẫn chưa có quan hệ guides", "Thêm quan hệ `guides` bằng `add_relations` (source "
                       "là chính văn bản này), hoặc `drop` kèm `note` khi văn bản này không hướng dẫn "
                       "văn bản khác. Không `accept`, `override` được."),
    "guides_unlisted": ("Văn bản hướng dẫn không liệt kê Điều được hướng dẫn", "Kiểm từng Điều được liệt kê (đặc "
                        "biệt các Điều có dẫn luật mà B3 chưa ghi): thêm quan hệ `guides` bằng `add_relations`, hoặc "
                        "`accept` một lần cho cả danh sách kèm `note` không rỗng. Không `drop`, `override` được."),
    "status_conflict": ("Tình trạng hiệu lực trái nhau", "So giá trị máy kết luận với danh mục; mở link nếu chưa rõ."),
    "status_unconfirmed": ("Chưa xác nhận tình trạng hiệu lực", "Mở link, xem tình trạng hiệu lực và xác nhận."),
    "amendment_without_relation": ("Chú thích sửa đổi chưa có quan hệ", "Thêm quan hệ (add_relations) nhắm vào vị trí "
                                   "được nêu."),
    "repeal_without_relation": ("Câu bãi bỏ, thay thế chưa có quan hệ", "Văn bản được nêu vẫn bị coi là còn hiệu "
                                "lực. Thêm quan hệ repeals, replaces (add_relations), đúng phần câu nêu; hoặc `drop` "
                                "kèm `note` khi câu không làm văn bản đó hết hiệu lực. Không `accept`, `override` "
                                "được."),
    "amendment_without_position": ("Sửa đổi không nêu vị trí", "Tìm chỗ bị sửa: biết thì `override` quan hệ với "
                                   "`target_locator`; quan hệ sai thì `drop`; không tìm được thì `accept` (biết có "
                                   "sửa, chưa rõ chỗ: không đổi ngày của phần nào)."),
    "partial_repeal_without_relation": ("Hết hiệu lực một phần nhưng chưa rõ phần nào", "Nếu biết phần đã hết, thêm "
                                        "quan hệ nhắm vào đúng vị trí đó."),
    "unknown_target": ("Quan hệ trỏ tới văn bản ngoài danh mục", "Kiểm số hiệu văn bản đích."),
    "guidance_affected": ("Phần hướng dẫn chờ xác nhận", "Văn bản được hướng dẫn thay đổi từ ngày D: thêm quan hệ "
                          "`ends_guidance` hoặc `continues` bằng `add_relations`, hoặc `override` dòng `guides` thêm "
                          "`unaffected_by` (`resolves`, `note` không rỗng, `checked_at`). Máy không tự đổi `valid_to`."),
    "decision_lapsed": ("Quyết định không còn hiệu lực hoặc chưa đối chiếu được", "Thay đổi mà quyết định giải quyết "
                        "đã sang ngày khác hoặc không còn trong kho: `drop` dòng quyết định cũ (dòng ghi từ file "
                        "của văn bản khác thì duyệt lại văn bản đó), rồi ghi quyết định mới nếu có căn cứ. Ghi "
                        "\"chưa đối chiếu được\" thì nhận văn bản còn thiếu, sửa dòng quan hệ bị chặn, hoặc mở link "
                        "xem ngày của nó. Không chặn duyệt."),
    "duplicate_document": ("Trùng văn bản", "Chọn file đúng, hoặc xác nhận việc ghi đè bản đã duyệt."),
    "doc_type_mismatch": ("Loại văn bản không thống nhất", "Xem văn bản và xác nhận loại đúng."),
    "agent_conflict": ("Agent ghi nhận mâu thuẫn", "Đọc ghi chú, kiểm trong văn bản xem giá trị nào đúng."),
    "agent_value": ("Giá trị do agent đọc", "So từng giá trị với câu trích ở mục \"Giá trị do agent đọc\"."),
    "signer_missing": ("Không đọc được người ký", "Xem cuối văn bản; điền tên nếu thấy."),
    "checklist": ("Mục trong danh sách kiểm tra", "Kiểm theo mô tả của mục."),
}
# `missing_required` for the fields B5 will not take from a link check (spec 001 FR-014): say what it does take.
_NEEDS_QUOTE = ("Phải có câu trích, không dùng `method=human` được: `override` với `method` là `file_text` (câu trong "
                "file văn bản) hoặc `source_page` (câu trong bản lưu HTML của trang nguồn; chưa có thì thả bản lưu "
                "cùng file vào `nhap/` rồi chạy lại B1, B2, B4).")
_NOT_IN_REVIEW = ("Không điền được trong `review.json`: sửa dòng danh mục hoặc file trong `nhap/` rồi chạy lại B1, B2, "
                  "B4; vẫn thiếu thì báo người phụ trách.")
UNKNOWN_CODE = ("Mã chưa có tên tiếng Việt", "Đọc mô tả và hỏi người phụ trách trước khi duyệt.")
_BLANK = ("File để trống trường này: mở trang nguồn, `override` với `provenance` gồm `method`: `human`, "
          "`source_url` (trang đã mở), `checked_at` (ngày mở), kèm địa chỉ trang đã xem; không cần câu trích. "
          "`official_number` phải trùng số hiệu trong danh mục.")


def advice(item: dict, default: str, blank: frozenset[str] = frozenset()) -> str:
    """What the reviewer does with one entry; `blank`: the fields the file left empty."""
    if item["code"] != "missing_required" or item["key"] in BY_PERSON:
        return default
    if item["key"] in BY_PERSON_IF_BLANK and item["key"] in blank:
        return _BLANK
    return _NEEDS_QUOTE if item["key"] in EDITABLE else _NOT_IN_REVIEW
