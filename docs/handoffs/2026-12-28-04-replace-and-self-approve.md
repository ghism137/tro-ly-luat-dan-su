---
id: 2026-12-28-04
prev: 2026-12-28-01-intake-b1-b5-trial.md
phien: parser
branch: ide/fix-b1-nhan-lai (worktree .worktrees/fix-b1-nhan-lai)
spec: 001-data-contract, 002-ingestion-v2
commits: 1a7b64c..commit chứa handoff này
author: Claude Code (Opus điều phối, Sonnet viết code), Gemini kiểm thử
---

# Handoff 2026-12-28-04: thay file của văn bản đã duyệt, tự duyệt có đánh dấu

## 1. Mục tiêu phiên
Bịt hai chỗ chặn trước khi chạy văn bản thật (T024): văn bản đã duyệt không nhận được file mới (T068), và người tải không được tự duyệt (T069).

## 2. Đã làm
- **T068:** `b1 <id>`, `run <id>` nhận lại văn bản đã duyệt khi có file mới; kho giữ bản cũ tới khi duyệt lại; B4 bắt xác nhận ghi đè.
  Spec `1a7b64c`, `04f9dac`; code `6a983e9`, `3dac8b4`, `2fd1782`; test độc lập `edc0282`.
- **T069:** `approve --tu-duyet` cho người tải tự duyệt, ghi `self_approved = true` vào meta và manifest.
  Spec `1cf8928`, `075bcbe`; code `5e96643`, `0843348`, `79a64b0`; test độc lập `41b4744`.
- Gemini tìm ra 6 lỗi ở T068 và 2 lỗi ở T069, đã sửa cả 8. Lượt kiểm lại T069 không thấy lỗi mới.
- Danh mục (ngoài repo): điền `assignee = m1` cho LD-06, LD-15b, LD-24b, LD-31, LD-111 và `groups = LD7` cho LD-31; đã chép lên Drive.
- Ghép `main` (`a61ddcc`), không xung đột.

## 3. Kiểm tra và số đo
| Lệnh | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trong `be/`, cài như CI, Python 3.14 và 3.12, tại `42fdf60` | 1127 test qua, bỏ qua 2 | — |
| `Data/dong_bo.py --xem` sau khi chép | Khớp cả 5 file | — |
| Quét phần thay đổi: đường dẫn máy, khóa, chữ của văn bản thật | Không có | — |

Chưa chạy:
- Chưa chạy lại 12 văn bản mẫu trên code này; kết quả ở `Data/xu_ly/thu_nghiem/spec108/thu_13/` có từ trước T068, T069.
- Chưa so trực tiếp từng byte kết quả duyệt thường với code cũ; test chỉ kiểm không có trường mới.
- So docx tạo từ `.doc` chưa thử với LibreOffice thật.

## 4. Rà soát issue
Phiên này không comment, tạo hay đóng issue nào.

| ID | Hành động | Ghi chú |
|---|---|---|
| #1 | touched | Hết hai chỗ chặn trước T024; dữ liệu thật vẫn chờ T024 |
| #103 | carried | Đã đề xuất phương án A + C, chờ chủ dự án chọn |
| #5, #9, #10, #22, #84, #92, #96, #101 | carried | Không đụng tới |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012; chờ chủ dự án quyết |
| #102, #105, #106, #107, #113 | carried | Việc của phiên khác |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 28/12)
- Văn bản đã duyệt nhận lại file mới khi gọi đích danh. Phụ lục hỏng chặn duyệt, trừ khi người duyệt chấp nhận kèm giải thích.
- Cho phép tự duyệt, phải ghi rõ. Chủ dự án là người duyệt lô T024.
- Gemini làm người kiểm thử; lượt kiểm T069 dùng Hydrogen high.
- LD-31 thuộc nhóm `LD7`.

Điều phối viên chọn, **chờ chủ dự án xem lại** (data-model §12, `04f9dac`, `075bcbe`):
- Thêm file ngang hạng khác nội dung, hoặc phụ lục hỏng, thì phải duyệt lại.
- Hết file trong `nhap/` giữa lượt nhận lại thì B1 dừng.
- File đã duyệt nộp vào mã khác thì B4 chặn.
- Đổi người tải thì B1 ghi lại dù file không đổi.

## 6. Việc tiếp theo
1. Chủ dự án xem PR của nhánh này và bốn cách xử lý ở mục 5.
2. Đọc `Data/xu_ly/thu_nghiem/review_output/BAO_CAO_REVIEW.md` khi phiên review output xong, lên danh sách sửa.
3. T024: gửi kế hoạch dùng model cho B3 và chờ duyệt — bắt đầu từ `specs/002-ingestion-v2/quickstart.md` mục 4.

## 7. Phiên sau cần biết
- **Còn chặn T024:** `kiem_dang_file.csv` trống `model_ket_qua` ở 5 PDF của lô (LD-15b, LD-24b, LD-31, LD-111 và phụ lục). B1 sẽ dừng `file_check`.
  Việc kiểm dạng PDF bằng model đang thuộc phiên `crawl`.
- `tasks.md` ghi B3 của T024 dùng Gemini Carbon. Chủ dự án đã đổi lượt kiểm T069 sang Hydrogen, chưa nói rõ có đổi cả B3 không: hỏi trước.
- Chín chỗ spec còn hở ở mục 7 của handoff 2026-12-28-01 (điểm 2 đến 10) vẫn chưa có issue, chờ chủ dự án cho phép tạo.
- Chỗ còn hở của T068, T069:
  - Xóa `xu_ly/{id}/` làm mất `approval.json`: file ngang hạng đã xét sẽ bị coi là mới.
  - Lần duyệt đang ghi dở thì B1 không chạy, nhưng `b2 <id>` vẫn chạy.
  - Chỉ thêm bản HTML hoặc PDF gốc cho văn bản đã duyệt thì B1 không ghi nhận.
  - Manifest thiếu văn bản đã duyệt: `status` hiện dòng đó, nhưng B4 chỉ cảnh báo với dòng khác dùng cùng file.
