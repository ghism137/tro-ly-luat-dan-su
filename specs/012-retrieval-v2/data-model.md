# Data model: 012-retrieval-v2

Chunk: spec 001 `chunk.schema.json`, cách dựng ở spec 002 data-model §6. §7, §10, §11, §12 giữ số của spec 002 data-model; ở đây chỉ có phần lập chỉ mục và truy xuất.

## 7. Payload Qdrant (`legal_chunks_v2`)

`chunk_id`, `doc_id`, `content`, `official_number`, `short_name`, `official_title`, `doc_type`, `issuer`, `article`,
`article_title`, `clause`, `point`, `chapter`, `chapter_title`, `issued_date`, `valid_from`, `valid_to`, `status`, `domain`, `groups`,
`contract_types`, `source_url`, `consolidates`, `parent_chunk_id`, `char_start` (xếp các chunk của một Điều), `has_table`, `content_hash`, `chunk_method`,
`provision_roles`, `appendix_title`, `cross_refs`, `effect_refs`, `expiry_exceptions`, `amended_by_ref` (để câu trả lời nêu được văn bản sửa đổi, tra `relations.jsonl` theo `relation_id`).
Payload index: `valid_from`, `valid_to` (datetime); `domain`, `doc_type`, `groups`, `contract_types`, `doc_id` (keyword).

## 10. Án lệ và bản án (FR-021)

- Collection riêng `precedent_chunks_v2`, payload như §7 cộng `part_role`, `is_precedent_holding`, `loai_an`, `linh_vuc`, `so_an_le`, `tu_khoa`.
- Truy xuất trả `PrecedentBundle` (thẻ, Nội dung án lệ, Nhận định, Quyết định; Nội dung vụ án khi bước gọi yêu cầu) theo `doc_id` của chunk khớp.
- Bản án công bố dùng chung collection, phân biệt bằng `doc_type`; không có thẻ và Nội dung án lệ; khi xếp hạng, bản án đứng sau án lệ (trọng số do eval chọn).

## 11. Giải đáp vướng mắc (đợt sau, T063)

Collection `guidance_chunks_v2`, payload như §7 cộng `part_role`, `linh_vuc`, loại phần.

## 12. Chọn chunk khi nhiều văn bản nói cùng một quy định (FR-007)

Lọc theo hiệu lực tại `as_of` trước, rồi chọn trong từng nhóm nhãn (FR-004, §13). Vị trí giao nhau: spec 002 research R14.

| Trường hợp | Nhận biết | Kết quả |
|---|---|---|
| Văn bản gốc và VBHN | `consolidates` của VBHN là `doc_id` văn bản gốc | Còn cả hai ở vị trí giao nhau thì lấy VBHN |
| Văn bản sửa đổi và VBHN đã gộp nó | Quan hệ của văn bản sửa đổi có trong `amended_by_ref` của chunk VBHN | Chunk VBHN đã có trong kết quả thì bỏ chunk của văn bản sửa đổi nói về cùng chỗ sửa (R14) |
| Nhiều VBHN của cùng văn bản gốc | Cùng `consolidates` | Ở vị trí giao nhau lấy VBHN có `issued_date` mới nhất có chunk đúng nhóm. VBHN mới gộp phần sửa đổi chưa có hiệu lực thì chỉ các Khoản bị sửa mang nhãn `sap_hieu_luc` (spec 002 research R12); chữ đang áp dụng lấy từ VBHN trước hoặc văn bản gốc. Không so ngày ban hành của VBHN với `as_of` (chủ dự án chốt 2026-12-25, #93) |

## 13. Kết quả truy xuất

| Trường | Ý nghĩa |
|---|---|
| Payload của chunk | §7 |
| `hieu_luc` | Nhãn theo bảng dưới; tính lúc truy xuất theo `as_of` và ngày hỏi, không lưu trong kho (FR-004) |
| `as_of`, `ngay_hoi` | Hai mốc đã dùng |
| `condition`, `until`, `suspended_from`, `suspended_to` | Chỉ có ở nhãn `ngoai_le`, `tam_ngung` (FR-039) |
| `thieu_ban_hien_hanh` | `true` khi kho không có chữ đang áp dụng ở vị trí giao nhau (FR-035) |

Nhãn (chủ dự án duyệt 2026-12-30):

| `hieu_luc` | Có hiệu lực tại `as_of` | Có hiệu lực tại ngày hỏi | Dùng làm căn cứ cho việc ở `as_of` |
|---|---|---|---|
| `dang_hieu_luc` | Có | Có | Có |
| `da_het_hieu_luc` | Có (`as_of` trước ngày hỏi) | Không | Có, nói rõ nay đã hết |
| `chi_ap_dung_hien_nay` | Không (`as_of` trước ngày hỏi) | Có | Không, chỉ để liên hệ hiện tại |
| `sap_hieu_luc` | Có khi `valid_from ≤ as_of`, không khi muộn hơn | Chưa | Có khi `valid_from ≤ as_of`; nói rõ ngày bắt đầu |
| `se_het_hieu_luc` | Không (`as_of` sau ngày hỏi) | Có | Không, nói rõ đang áp dụng và ngày hết |
| `ngoai_le` | Đã hết, còn áp dụng cho trường hợp ghi ở `condition` | — | Chỉ kèm điều kiện; không kết luận người hỏi thuộc diện đó |
| `tam_ngung` | Đang bị ngưng | — | Không |

Điều khoản chuyển tiếp (FR-040) mang nhãn theo hiệu lực của chính nó, thêm cờ `chuyen_tiep = true`.

## 14. Chọn ngày áp dụng theo loại việc (FR-038)

Chờ người có chuyên môn pháp lý duyệt.

| Loại việc | `as_of` |
|---|---|
| Hỏi quy định chung, không nêu thời gian | Ngày hỏi |
| Trợ cấp, bồi thường khi chấm dứt hợp đồng lao động | Ngày chấm dứt hợp đồng |
| Tiền lương, mức đóng bảo hiểm | Từng kỳ lương, kỳ đóng |
| Xử phạt vi phạm | Ngày vi phạm; vi phạm kéo dài thì xét riêng, không tự chọn |
| Thủ tục, hồ sơ nộp bây giờ | Ngày nộp |
| Rà soát hợp đồng | Hai mốc, theo spec 007 FR-005 |
| Loại khác | Ngày xảy ra việc; nêu rõ ngày đã dùng |
