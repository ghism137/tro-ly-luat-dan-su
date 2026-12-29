---
id: 2026-12-28-05
prev: 2026-12-28-04-replace-and-self-approve.md
phien: parser
branch: ide/fix-sua-doi-ngung-trich (worktree .worktrees/fix-sua-doi-ngung-trich)
spec: 001-data-contract, 002-ingestion-v2
commits: 40a27d5..commit chứa handoff này | chưa push, chưa có PR
author: Claude Code (Opus điều phối, Sonnet viết code)
---

# Handoff 2026-12-28-05: sửa đổi không rõ vị trí, ngưng hiệu lực, câu trích dài của VBHN

## 1. Mục tiêu phiên
Chốt và viết code cho điểm 1 và 5 của #117 trước khi chạy văn bản thật (T024).

## 2. Đã làm
- PR #116 (T068, T069) đã vào `main` ở `43b406a`. Mở #117 cho chín chỗ spec 002 còn hở; B3 của T024 đổi sang Gemini Hydrogen high (`f7b0888`).
- **Spec** `40a27d5`, `a4b14e4`: spec 001 FR-014, FR-017, FR-029; spec 002 FR-016, R12, R19, data-model §4; schema; skill `intake-b3`.
- **T070** (`f21a95e`): `amends`, `supplements` không nêu vị trí thì B4 chặn. Người duyệt chấp nhận thì không chunk nào đổi ngày, báo cáo chia chunk nêu
  lại. Trước đó quan hệ loại này làm mọi chunk của văn bản gốc hết hiệu lực mà B4 chỉ cảnh báo.
- **T071** (`88506d5`): văn bản có câu ngưng hiệu lực, hoặc trang nguồn ghi "Ngưng hiệu lực", thì chặn duyệt bằng mã `suspension`.
- **T072** (`d0ca80a`): câu trích `consolidated_through` được tới 2000 ký tự; B4 cảnh báo khi câu trích nêu số hiệu mà danh sách không có.
- `86ff86f`: bỏ đoạn code vá schema mà T070, T071 phải dùng tạm.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trong `be/`, cài như CI, Python 3.14 và 3.12, tại `86ff86f` | 1167 test qua, bỏ qua 2 | — |
| B1 đến B5 rồi chia chunk trên 12 văn bản mẫu, B3 và người duyệt giả lập | 1036 chunk, giống lượt trước từng byte | `Data/xu_ly/thu_nghiem/spec108/thu_14/` |
| Độ dài câu trích `consolidated_through` trên 5 VBHN mẫu | 119 đến 476 ký tự; LD-06 dài nhất (4 lần sửa) | — |
| Quét phần thay đổi: đường dẫn máy, khóa, chữ của văn bản thật | Không có | — |

Chưa kiểm:
- T070, T071, T072 **chưa có kiểm thử độc lập**. Bộ mẫu không có ca nào của ba luật này, mới thử bằng dữ liệu tự tạo.
- B3 chưa chạy bằng model thật. CI chưa chạy trên nhánh này vì chưa push.

## 4. Rà soát issue
| ID | Hành động | Ghi chú |
|---|---|---|
| #117 | opened, touched | Xong điểm 5 và phần "không ghi rõ Điều" của điểm 1. "Ngưng hiệu lực" mới xong bước chặn duyệt. Chưa comment lên issue |
| #1 | carried | Dữ liệu thật chờ T024 |
| #103 | carried | Đã đề xuất phương án A + C, chờ chủ dự án chọn |
| #5, #9, #10, #22, #84, #92, #96, #101 | carried | Không đụng tới |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012; chờ chủ dự án quyết |
| #102, #105, #106, #107, #113 | carried | Việc của phiên khác |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 28/12)
- Giữ bốn cách xử lý ca biên của T068, T069 (handoff 2026-12-28-04 mục 5).
- B3 của T024 dùng Gemini Hydrogen high.
- Ba đề xuất ở mục 2. Ngưng hiệu lực làm hai bước: nay chỉ chặn duyệt; cách lưu (quan hệ `suspends`) soạn riêng, xong trước khi nhập LD-42.

Điều phối viên và Sonnet chọn thêm, **chờ chủ dự án xem lại**:
- Luật "không rõ vị trí" áp cho cả `supplements`.
- B3 ghi nhầm câu không phải ngưng hiệu lực thì người duyệt `drop` kèm `note`; một lần `drop` bỏ mọi câu B3 ghi trong văn bản đó.
- Văn bản có cụm ngưng hiệu lực mà B3 không ghi thì B4 cảnh báo.
- Chấp nhận "chưa rõ chỗ" không thay cho quan hệ mà chú thích VBHN đòi: B4 vẫn chặn `amendment_without_relation`.

## 6. Việc tiếp theo
1. Chờ chủ dự án duyệt: 1 lượt Gemini Hydrogen high kiểm thử T070 đến T072, rồi push nhánh và mở PR. Đã hỏi, **chưa được trả lời**.
2. Đọc `Data/xu_ly/thu_nghiem/review_output/BAO_CAO_REVIEW.md` khi phiên review output xong (lúc viết chưa có), lên danh sách sửa.
3. T024: gửi kế hoạch dùng model cho B3 và chờ duyệt — bắt đầu từ `specs/002-ingestion-v2/quickstart.md` mục 4.
4. Soạn đề xuất lưu tình trạng ngưng hiệu lực (spec 001, 002, 012).

## 7. Phiên sau cần biết
- **Còn chặn T024:** `kiem_dang_file.csv` trống `model_ket_qua` ở 5 PDF của lô (LD-15b, LD-24b, LD-31, LD-111 và phụ lục): B1 dừng `file_check`. Việc này
  thuộc phiên `crawl`.
- Mã `suspension` chỉ đọc được nhãn tình trạng trên trang của `vbpl`, `phapluat`, `vanban_chinhphu`, `congbao`; trang khác không sinh mã này.
- Văn bản khác trong kho có trang nguồn ghi ngưng hiệu lực vẫn chỉ nhận cảnh báo `status_conflict`.
- Phiên review output được giao đọc code ở `ide/fix-b1-nhan-lai` (`79a64b0`), chưa có T070 đến T072.
- Chỗ còn hở của T068, T069 ở mục 7 của handoff 2026-12-28-04 vẫn như cũ.
