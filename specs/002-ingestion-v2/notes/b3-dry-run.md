# T091: chạy nháp B3 bằng model thật

Ngày chạy 2026-12-30, một lượt. Model: `gemini-4-hydrogen-high`, skill `intake-b3` tại `5a8f50b`. Văn bản: LD-06 (VBHN, docx, ngoài lô T024).
Kết quả ở `Data/xu_ly/thu_nghiem/b3_nhap/`, ngoài repo. Không chạy B5, không ghi kho. Thư mục chạy chỉ có danh mục và kết quả B1, B2, không có kết quả cũ.

## Số đo

| Mục | Kết quả |
|---|---|
| Schema | Cả hai file đạt ngay lần đầu |
| Câu trích | B4 không loại câu nào (`evidence_not_found`, `value_mismatch`: 0) |
| Meta | 9 trường, 2 trong đó là `null` đúng; không trường nào sai; 1 trường cần người xem (`short_name`, xem dưới) |
| Quan hệ từ chú thích | 8/8 đúng loại, vị trí, ngày và `partial`; 2 chú thích không phải sửa đổi được bỏ qua đúng |
| Quan hệ bãi bỏ trong thân VBHN | 3/3 đúng, source là văn bản gốc |
| Quan hệ `consolidates` | 1/1 đúng |
| B4 | 1 mục chặn (`status_unconfirmed`, đúng thiết kế: người phải mở link), 30 cảnh báo |
| Chi phí | 263 nghìn token, 253 giây |

Đối chiếu: 11 quan hệ (chú thích và bãi bỏ) trùng bản do điều phối viên lập từ trước; meta và chú thích đọc lại với `text.md`, `structure.json`. Chưa có người đọc độc lập.

## Nhận xét

1. **Thiếu do skill, không do model.** Thân VBHN có hai khoản sửa đổi hai luật khác. Skill chỉ cho `repeals`, `replaces` có source là văn bản gốc, nên model
   không ghi `amends` và nêu rõ điều đó ở `notes`. `be/intake/b4_relations.py` cũng loại quan hệ này, và B4 không có mục nào báo thiếu. Khi luật gốc không có trong danh mục,
   các lần sửa đó không vào kho. FR-016 ý 7 chỉ nói tới bãi bỏ, thay thế; cần chủ dự án quyết.
2. **`short_name` của VBHN**: model ghi năm của VBHN, không ghi năm của luật gốc. Skill không nói lấy năm nào.
3. **Cảnh báo nhiều**: 29 trong 30 cảnh báo là `agent_value` hoặc `unknown_target`, mỗi quan hệ hai cảnh báo.

## Giới hạn

Một văn bản, một loại (VBHN), một lượt. Chưa thử nghị định, thông tư, nên chưa biết B3 ghi `guides`, ngoại lệ, hiệu lực trở về trước ra sao; skill cho các dạng đó sửa ở T079 đến T085.
