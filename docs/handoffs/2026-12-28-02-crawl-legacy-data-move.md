---
id: 2026-12-28-02
prev: 2026-12-25-03-crawl-issues-official-sources.md
phien: crawl
branch: ide/chore-handoff-1228 (worktree .worktrees/chore-handoff-1228)
spec: 001-data-contract, 002-ingestion-v2
commits: commit chứa handoff này (dữ liệu nằm ngoài repo, không có commit)
author: Claude Code (Opus)
---

# Handoff 2026-12-28-02: chuyển dữ liệu lao động từ kho cũ, xóa kho cũ, sửa danh mục

Số 01 của ngày này thuộc phiên `parser`, trên nhánh `ide/fix-spec-parser-ld` (PR #108).

## 1. Mục tiêu phiên
Chuyển dữ liệu lao động còn dùng từ `Data/Data_Raw_n_Processing/` sang `Data/` (bước cuối của T044), xóa kho cũ, sửa cột `viec_can_lam` cho đúng thực tế.

## 2. Đã làm
- Chép 87 file toàn văn vào `Data/nhap/quy_pham/` (LD 85, HN-30, CH-41), tên theo mã danh mục. LD-02 có 2 phần (`_p1`, `_p2`), LD-75 có 4 phần.
- Chép 34 biểu mẫu, phụ lục chưa có vào `Data/bieu_mau/cho_chunk/<mã>/` (LD-12, 15, 20, 39, 52, 57, 67, 104).
- LD-09 (Luật 74/2025/QH15): tách trang 29–55 của Công báo 967 + 968 thành `LD-09.pdf`, đủ Điều 1 đến 55.
- Xóa `Data_Raw_n_Processing/`. Giữ lại hai file trong `Data/xu_ly/`: `danh_gia_raw.csv` và `73-2025-QH15-congbao.pdf` (nguồn của LD-09).
- `catalog.csv`: sửa `viec_can_lam` ở 125 dòng LD, CH; sửa đường dẫn cũ trong `notes` của LD-22. Đã đồng bộ lên Drive.

## 3. Kiểm tra và số đo
| Việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Mã băm 121 file đã chép, sau khi xóa kho cũ | Khớp hết | `Data/xu_ly/chuyen_raw_2026-12-28.csv` |
| Dòng `da_tai` có file trong `nhap/` | 124/124 dòng của `catalog.csv` (LD 121), 1/1 dòng của `an_le.csv` | — |
| Số hiệu trong file so với danh mục (file quét: xem trang đầu) | Không thấy file sai văn bản; LD-15b, 24, 122, 123 không thấy số hợp nhất trong phần chữ đã đọc | — |
| Dạng file, phần đo bằng code, file mới chép | 49 docx và 35 PDF có chữ; `LD-02_p2.pdf` lẫn trang ảnh | — |

Chưa chạy: lượt kiểm dạng file bằng model cho 37 PDF mới (36 file chép sang và `LD-09.pdf`); B1 trên các file mới; lượt Gemini cho 156 dòng CH, án lệ, bản án,
giải đáp.

## 4. Rà soát issue
| ID | Hành động | Ghi chú |
|---|---|---|
| #10 | touched | File lao động đã đặt tên theo mã, kho cũ đã xóa; còn B1 đặt tên theo spec 001. Chưa comment, chờ chủ dự án cho phép |
| #9 | touched | Cả 6 văn bản thiếu đã có file (LD-18, 04, 08, 21b, 19, 20); đóng khi qua B1–B5. Chưa comment |
| #5 | touched | Mọi dòng LD đã tải đều có `source_url`; `valid_to` chờ B1–B5. Chưa comment |
| #1 | touched | Đủ file cho 121 dòng LD |
| #22, #84, #96 | carried | Đang thử ở phiên `parser` |
| #92 | carried | Chờ B4, B5 dùng danh sách nguồn |
| #101 | carried | Nên làm trước lượt Gemini, chưa được giao |
| #102, #103 | carried | Chờ chủ dự án chọn phương án |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012 ở PR #108 |
| #105, #106, #107 | carried | Biểu mẫu, phiên khác mở; chưa đụng tới |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Ngoài phạm vi phiên `crawl` |

## 5. Quyết định mới (chủ dự án, 28/12)
- Xóa kho cũ ngay, không chờ B1 chạy đúng như kế hoạch T044 trước đây.
- Không giữ embedding của bản v1; v2 embedding lại từ đầu. Đã tìm, không thấy file vector nào trong `Data/`.

## 6. Việc tiếp theo
1. Chủ dự án tải tay 8 văn bản LD: LD-27, 33, 36, 38, 44, 118 (đã có link), LD-02 (cần docx), LD-07 (đang chỉ có HTML, cần docx hoặc PDF); thêm GD-01-2018.
2. Kiểm dạng 37 PDF mới bằng model rồi ghi vào `Data/xu_ly/kiem_dang_file.csv` — bắt đầu từ: spec 002 FR-025, `python -m intake.file_kind`.
3. Lượt Gemini cho 156 dòng, khi chủ dự án ra lệnh — bắt đầu từ: 7 thẻ `kc_*` ở `.handoff/so-hieu/cards/` (checkout chính); nên làm #101 trước.
4. Chủ dự án quyết 42 mục xung đột (`Data/xu_ly/danh_sach_xung_dot.html`) và vai trò của LD-43 (bộ kiểm báo không khớp tình trạng hiệu lực).

## 7. Phiên sau cần biết
- Kho cũ không khôi phục được. Đã mất theo: 208 file `bo`, sổ dữ liệu v1, LD-11 và LD-13 (`bo_qua`), bản gốc Luật 41/2024 và 50/2024 (đã có văn bản hợp nhất),
  hai nửa Công báo của NĐ 115/2024 (DD-36, vẫn phải tải).
- Phiên `parser`: `dung_data108.py`, `dung_kho108.py` trong `Data/xu_ly/thu_nghiem/spec108/` còn đọc từ kho cũ. Tra đường dẫn mới trong `chuyen_raw_2026-12-28.csv`.
- T044 trong `tasks.md` của spec 002 chưa tick: file đó đang được sửa ở PR #108, để phiên `parser` tick.
- `bieu_mau/cho_chunk/` để riêng vì `be/forms/build_catalog.py` báo lỗi với mẫu trong `goc/` chưa có trong sổ nguồn.
- Ba dòng HN chưa sửa vì do người khác phụ trách: HN-22 (có link, còn ghi "Tải"), HN-30 (đủ link và file, còn ghi "điền source_url"), HN-44 (có file, thiếu link).
