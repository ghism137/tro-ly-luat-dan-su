---
id: 2026-12-30-02
prev: 2026-12-29-02-spec-001-002-review-fixes.md
phien: kien-truc
branch: ide/fix-spec-truc-thoi-gian (worktree .worktrees/fix-spec-truc-thoi-gian)
spec: 001, 002, 004, 007, 012 (PR #123); 002 research R5 (PR #121); 009 (PR #122)
commits: 491f5ba..commit chứa handoff này | PR #121, #122, #123
author: Claude Code (Opus)
---

# Handoff 2026-12-30-02: trục thời gian và hiệu lực văn bản, việc giao cho `parser` và `crawl`

Phiên `parser` đọc mục 6A, phiên `crawl` đọc mục 6B. Số 01 cùng ngày thuộc phiên `parser`.

## 1. Mục tiêu phiên
Thống nhất cách xét hiệu lực văn bản và ngày áp dụng, từ lúc nhập văn bản tới câu trả lời. Chỉ sửa spec và constitution, không viết code.

## 2. Đã làm
- **PR #121** (`d05285d`, `9ae7f88`): spec 002 research R5. Giữ `pypdf`; duyệt làm bản thử `pdfplumber` cho bảng.
- **PR #122** (`38c306d`, `cacbe94`): spec 009. OCR văn bản luật làm từ bước 1, chọn công cụ bằng phép thử.
- **PR #123**, đợt 1 (`491f5ba`, `4bed007`, `5fc95b7`, `af22d3f`, `6e8707d`): xét hiệu lực bằng khoảng ngày so với ngày xảy ra việc và ngày hỏi; `status` chỉ để
  hiển thị; lưu tạm ngưng, ngoại lệ, "kể từ ngày ký"; câu nói về hiệu lực do code dựng.
- **PR #123**, đợt 2 (`afba79d`, `652cc7b`, `09b170e`, `4897a0c`): áp dụng trở về trước, đổi ngày hiệu lực, một Khoản hết trước cả văn bản, phần hướng dẫn chờ xác
  nhận, thay đổi sắp tới, bước đọc ngày trong câu hỏi, cách kiểm thử ba tầng.
- **Constitution 1.4.0** (`c45bf4b`): nguyên tắc IV, hai văn bản cùng cơ quan từ 01/03/2027. Khớp spec 004 FR-007.

`Status` mọi spec vẫn `Draft`.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test offline trong `be/`, Python 3.14, tại `4897a0c` | 1200 qua, bỏ qua 2 | — |
| CI của PR #123 tại `4897a0c` | Ba mục xanh | PR #123 |
| Quy tắc FR-041 thử tay với Luật 52/2026/QH16 trên LD-02, LD-03 | Ra Điều 54, 73, 92, đúng ba phần kế hoạch triển khai luật giao sửa | spec 002 research R26 |
| Ghép thử với PR #121, #122 | Không xung đột | — |
| Ghép thử với `ide/fix-parser-luat-moi`, trước khi ghi handoff này | Xung đột ở `specs/002-ingestion-v2/tasks.md`; cách gỡ ở mục 6A | — |

Chưa kiểm:
- **Các luật mới chưa có code** và chưa chạy trên văn bản thật.
- Chưa chạy lại test sau commit constitution và handoff: hai commit này chỉ đổi file `.md`.

## 4. Rà soát issue
Phiên này không tạo, đóng hay comment issue nào trong ngày 30/12.

| ID | Hành động | Ghi chú |
|---|---|---|
| #22 | touched | Spec 009 có phép thử chọn công cụ (PR #122). Đã comment 29/12 |
| #96 | touched | Duyệt làm bản thử `pdfplumber` (PR #121). Đã comment 29/12 |
| #93 | scheduled → specs/012 T081 | Nhãn `sap_hieu_luc` đã vào spec 012 FR-004. Chưa comment |
| #97 | scheduled → specs/012 T081, T087–T089 | Chủ dự án đã chốt 30/12. Chưa comment |
| #120 | scheduled → specs/002 T079, specs/012 T082 | Lưu ở `exceptions`, `expiry_exceptions` (spec 001 FR-033). Chưa comment |
| #117 | touched | Cách lưu tạm ngưng đã có (spec 001 FR-032). Còn điểm 4, 6, 7, 8, 9. Chưa comment |
| #1 | carried | Dữ liệu thật chờ T024 |
| #95, #98 | carried | Truy xuất, spec 012; #95 chờ chủ dự án quyết |
| #105, #106, #107 | carried | Chờ chủ dự án chọn thời điểm sửa code biểu mẫu |
| #5, #9, #10, #84, #92, #101, #102, #103, #113 | carried | Việc của phiên khác, không đụng tới |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án)
- 29/12: giữ `pypdf`, làm bản thử `pdfplumber` cho bảng; OCR văn bản luật làm từ bước 1; hạ tầng mới chốt dùng GCP, model open-source chưa chọn.
- 30/12: khoảng hiệu lực là nguồn duy nhất; hai mốc là ngày xảy ra việc và ngày hỏi; báo "Nhưng từ ngày …" khi quy định sắp đổi; ghi hai đợt sửa vào spec.
- 30/12: sửa nguyên tắc IV của constitution. Tăng MINOR vì chỉ thêm điều kiện theo ngày; người viết chọn mức này, chủ dự án có thể đổi.

Các chi tiết người viết spec tự chọn, chủ dự án chưa duyệt riêng: mục "Điểm nên xem kỹ" của PR #123.

## 6. Việc tiếp theo

### 6A. Phiên `parser`
Mỗi lần gọi model phải gửi kế hoạch và chờ duyệt.

1. **Đưa nhánh `ide/fix-parser-luat-moi` vào `main`** khi chủ dự án cho push. Không cần chờ PR #123; bên nào vào `main` sau thì bên đó gỡ xung đột ở
   `specs/002-ingestion-v2/tasks.md`: giữ dòng T073, T078 của nhánh `parser` (có trạng thái `[review]`), thêm các dòng T079, T080, T084, T085, T086 của PR #123.
2. **Viết T079 → T080 → T084 → T085, đúng thứ tự này, ở nhánh mới.** Chỉ bắt đầu khi cả PR #123 và nhánh trên đã vào `main`. Lô T024 không cần chờ bốn task này.

| Task | Nội dung | Phải xong trước |
|---|---|---|
| T079 | Lưu tạm ngưng, ngoại lệ, ngày kiểm | Khi nhập LD-42, LD-52, LD-105 |
| T080 | "Kể từ ngày ký", câu bãi bỏ trong chú thích VBHN | — |
| T084 | Một vị trí hết trước, áp dụng trở về trước, đổi ngày hiệu lực | Khi nhập LD-12, LD-15, LD-99, LD-102, DD-17 |
| T085 | Phần hướng dẫn chờ xác nhận | 01/03/2027, ngày Luật 52/2026/QH16 có hiệu lực |

3. **Năm câu ở handoff 2026-12-30-01 mục 5**, đối chiếu với PR #123:

| Câu | PR #123 | Còn phải làm |
|---|---|---|
| Một phần của chính văn bản hết hiệu lực | Đã trả lời: **chặn** tới khi vị trí đó có `valid_to` (FR-016 ý 12) | Đổi cảnh báo thành chặn, trong T084 |
| "Điều này hết hiệu lực, trừ …" | Đã trả lời: vẫn chặn, tới khi ngoại lệ được ghi (ý 11). Kho nay lưu được ngoại lệ, nên lý do cũ không còn đúng | Đổi cách gỡ, trong T079 |
| "Có hiệu lực … đến hết ngày …" cho cả văn bản | Chưa nói rõ; ý 12 mới nêu câu này cho một vị trí | Chủ dự án quyết. Đề nghị: báo như `own_expiry_missing` |
| Câu "Nghị định này hết hiệu lực" trong VBHN | Chưa nói | Chủ dự án quyết |
| Bản lưu trang nguồn bị xóa sau B1 | Chưa nói | Chủ dự án quyết |

### 6B. Phiên `crawl`
Việc 1, 2 không cần chờ PR #123.

1. **Kiểm dạng 5 PDF của lô T024** (LD-15b, LD-24b, LD-31, LD-111 và phụ lục). Việc này vẫn đang chặn T024.
2. **Sáu file trong `Data/nhap/Temp/`** (chủ dự án tải 30/12). Mã dưới đây là đề xuất; thêm dòng theo `.Agent/rules/catalog-check.md`, chủ dự án chốt rồi mới ghi.

| File | Kết quả xem file | Đề xuất |
|---|---|---|
| VBHN 221/2026/VBHN-LQ-VPQH, ký 23/12/2026, Bộ luật Lao động | Có lớp chữ, 88 trang, đã gộp Luật 52/2026/QH16 | Thêm `LD-22b`. Giữ `LD-22` vì phần sửa của Luật 52 chỉ áp dụng từ 01/03/2027 (luật R3) |
| Luật 32/2026/QH16 | Scan, 59 trang | Thêm `CH-75`; tìm bản có chữ trước khi OCR |
| Luật 64/2025/QH15 | Scan, 46 trang | Thêm `CH-76`; như trên |
| Luật 87/2025/QH15 | Scan, 11 trang | Thêm `CH-77`; như trên |
| Nghị định 352/2025/NĐ-CP | Scan, trùng từng byte với `LD-42.pdf` | Không cần thêm |
| Nghị định 145/2020/NĐ-CP | Scan, 122 trang; `LD-02` đang có bản chữ tốt hơn | Không cần thêm |

   Không xóa file nào trong `Temp/` khi chủ dự án chưa đồng ý. Ba luật `CH` chưa gấp: phiên `kien-truc` đã đọc toàn văn trên Cổng Chính phủ.

3. **Tải DD-17** (Luật 43/2024/QH15, có link, chưa có file): ca mẫu của "văn bản khác đổi ngày hiệu lực", cần cho T086.
4. **Theo dõi văn bản mới:** nghị định sửa Nghị định 145/2020 và 352/2025 (trình Chính phủ trước 15/02/2027); văn bản công bố phần hướng dẫn nào của Bộ luật Lao động
   tiếp tục áp dụng sau 01/03/2027. Spec 008 chưa có phần tự tìm loại này.

### 6C. Chủ dự án
1. Xem và merge PR #121, #122, #123.
2. Chọn người lập đáp án T074, T083, T086; người đó không xem kết quả máy và không phải người duyệt B5 của cùng văn bản.
3. Tìm người có chuyên môn pháp lý duyệt bảng loại việc (spec 012 data-model §14) và bảng ưu tiên (spec 004 FR-007).
4. Giao phiên viết code spec 012 (T081, T082, T087 đến T089).

## 7. Phiên sau cần biết
- Một chỗ còn lệch, chờ chủ dự án quyết: constitution III ghi thiếu ngày thì hỏi lại, còn spec 012 FR-038 cho trả lời luôn khi luật không đổi trong khoảng ngày đã biết.
- Từ 01/03/2027, cặp quy định cùng cơ quan chưa có trong bảng ưu tiên đều ra `conflict_needs_review`. Bảng chưa có thì mọi cặp đều như vậy.
- LD-102 là ca mẫu của "hướng dẫn chờ xác nhận": nghị định nó hướng dẫn bị thay từ 01/01/2026, còn câu bãi bỏ nó chỉ có từ 15/01/2027.
- Thời hạn công bố phần hướng dẫn tiếp tục áp dụng mới đọc qua tài liệu nghiệp vụ, chưa đối chiếu nguyên văn nghị định.
- `STATE.md` sẽ xung đột khi ghép với nhánh `parser` (#103): mỗi khối lấy bản của chính phiên đó, khối số liệu chạy lại `status.py --write`.
