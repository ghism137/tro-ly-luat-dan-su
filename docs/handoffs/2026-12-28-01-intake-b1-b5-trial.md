---
id: 2026-12-28-01
prev: 2026-12-25-02-embedding-compare.md
phien: parser
branch: ide/fix-spec-parser-ld (worktree .worktrees/fix-spec-parser-ld)
spec: 001-data-contract, 002-ingestion-v2
commits: 93efdf7..commit chứa handoff này, trừ các commit của phiên kien-truc (handoff 2026-12-26-01) | PR #108
author: Claude Code (Opus điều phối, Sonnet viết code)
---

# Handoff 2026-12-28-01: viết xong B1, B2, B4, B5 và bước chia chunk, thử trên 12 văn bản lao động

## 1. Mục tiêu phiên
Viết code theo spec 001, 002 đang Draft rồi chạy trên văn bản thật, để chủ dự án thấy spec sai hay thiếu chỗ nào trước khi chốt.

## 2. Đã làm
- **Bản nền chia chunk** (25/12, T007, T011, T012, T033): đọc manifest, chặn văn bản mất chữ hoặc lẫn chữ, chạy bằng
  `python -m ingestion.v2_chunker` (`d2ed40f`, `f832142`, `3f32fe6`, `44aadc2`, `5031aa1`).
- **Hiệu lực, viện dẫn, khử trùng** (T025, T060, T034, T038, T032): ngày hiệu lực theo từng Khoản, `cross_refs`, bỏ đoạn trùng giữa hai văn
  bản, thẻ `contract_types`, báo cáo ingest (`97ca19d`, `73251e6`, `11c51cc`, `3033195`, `e457a6b`).
- **Quy trình nhập B1, B2, B4, B5 và dòng lệnh** (T005, T008, T014–T023, T057): `python -m intake b1|b2|b4|run|status|review|approve`
  (`40ac129`, `382fb12`, `75b2dd3`, `e1720d8`, `df44d57`, `8bba508`, `810fb18`).
- **Sửa theo 13 điểm rút ra khi thử** (T064–T067): phụ lục ở file riêng, văn bản ở nhiều file, số hiệu và ngày điền theo link khi PDF để
  trống, câu dẫn khác ngày thành chunk riêng (`0d441a0`, `380b767`, `357c9e0`).
- **Spec**, mỗi lần một commit riêng, chủ dự án duyệt từng lần: `6401d9a`, `ca94042`, `d6dea7a` (25/12); `7760a7a`, `fd629d9`, `68646a5`,
  `005faca`, `809fb70`, `ffe1407` (27/12); `5a72477` (28/12). Nội dung và mã FR nằm trong từng commit. `Status` của mọi spec vẫn là Draft.

Trạng thái job: 5 xong, 30 chờ review, 2 đang chạy (T058, T059), 17 chưa làm, trên 54 task của spec 002.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| `python -B -m unittest discover -s tests` (trong `be/`, cài như CI), Python 3.14 và 3.12 | 1077 test qua, bỏ qua 2 | — |
| Chạy B1 đến B5 rồi chia chunk trên 12 văn bản, B3 và người duyệt giả lập | 10 văn bản duyệt được, 1036 chunk; 2 văn bản dừng vì cần OCR | `spec108/thu_13/` |
| So với kho dựng tay | Trùng cả 1036 mã chunk và chữ; vài trường khác, do kho thử thiếu dữ liệu | báo cáo mục 6 |
| Duyệt lại lần hai | Không file nào đổi | `spec108/thu_13/` |
| Tìm kiếm, Vietnamese_Embedding, 51 câu đủ ý | 50 câu đủ bằng chứng trong top-5, bằng trước khi thêm văn bản | báo cáo mục 1 |
| Như trên, 16 câu ngắn, từ 9 lên 13 văn bản | Từ 13 xuống 12 câu | báo cáo mục 1 |
| Phần thêm mới có lộ đường dẫn máy, khóa, chữ của văn bản thật không | Không; chỉ trùng dòng quốc hiệu | — |

File kết quả nằm trong `Data/xu_ly/thu_nghiem/`; báo cáo là `spec108/BAO_CAO_SPEC108.md`.

Chưa kiểm:
- Chất lượng B3: chưa có lượt nào do model thật làm.
- Câu dẫn khác ngày hiệu lực: bộ mẫu không có ca thật, mới thử bằng ngày gán giả.
- T014 trên trang nguồn thật; SC-007 trên cả kho; văn bản scan.

## 4. Rà soát issue
Lượt này không thao tác trên GitHub ngoài push: chưa bình luận, gắn nhãn hay đóng issue nào.

| ID | Hành động | Ghi chú |
|---|---|---|
| #92 | touched | B4, B5 đã dùng `be/intake/legal_sources.py`, đúng điều kiện giữ mở ở handoff 2026-12-25-03. Đề xuất đóng sau khi review |
| #96 | touched | B4 đã đưa `pdf_table_raw` vào danh sách phải xem, mức `warn`. Còn chốt: có chặn duyệt khi chưa ai xem bảng, sửa bảng bằng cách nào |
| #1, #5 | touched | Code B1–B5 đã chạy hết đường: thiếu nguồn thì chặn, `valid_to` có căn cứ. Dữ liệu thật chờ T024 |
| #84 | touched | Máy tự kết luận `status` (T057) và báo khi khác danh mục. Bốn văn bản trong issue chưa chạy |
| #10 | touched | B1 nhận file theo tên `{id}`, có `_plNN` và `_pN`; chưa ghi kho thật |
| #95 | touched | Thêm 4 văn bản làm một câu ngắn (Q42) rơi khỏi top-5 vì văn bản cùng chủ đề; vẫn chờ chủ dự án chốt |
| #98 | scheduled → specs/012 T061, T036 | Không đổi |
| #93 | scheduled → specs/012 T027, T035 | Phần dùng chung đã có: `be/intake/locators.py`, `be/ingestion/v2_validity.py` |
| #97 | carried (Giữ 2) | Chờ chủ dự án chốt; ghi ở spec 012 mục "Chưa quyết" |
| #101, #102, #103 | carried (Giữ 2) | Việc của phiên khác |
| #11, #22, #38, #105, #106, #107 | carried (Giữ 1) | Ngoài phạm vi phiên `parser` |
| #9 | quá hạn (Giữ 3) | Đề xuất: đóng khi 6 văn bản thiếu đã qua B1–B5; việc tải thuộc phiên `crawl` |
| #87, #88 | quá hạn (Giữ 3) | Chờ chủ dự án, đã có dòng trong `STATE.md` |
| #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #39, #68 | quá hạn | Chờ chủ dự án duyệt đề xuất ở handoff 2026-12-24-01 mục 4 |

## 5. Quyết định mới (chủ dự án)
- 25/12: hiệu lực theo từng Khoản, cửa sổ sắp có hiệu lực 12 tháng; ví dụ đi cùng điểm; ảnh trong Điều chặn văn bản.
- 27/12: chỉ khử trùng giữa hai văn bản khác nhau; quan hệ chỉ đổi cụm từ mang `partial`; ghi cả 13 điểm vào spec, giao Sonnet sửa code.
- 27/12: từ nay chỉ so sánh bằng Vietnamese_Embedding, không chạy BGE-M3. Model mặc định trong spec chưa đổi.
- 28/12: cho push nhánh này vào PR #108.

## 6. Việc tiếp theo
1. Chủ dự án trả lời ba câu của phiên `parser` ở `STATE.md`, mục "Cần chủ dự án quyết".
2. Review 30 task đang ở `[review]`, theo từng nhóm commit của PR #108.
3. T024, chạy lô 5 văn bản thật với B3 thật — bắt đầu từ `specs/002-ingestion-v2/quickstart.md` mục 4. Hỏi chủ dự án trước khi chạy.

## 7. Phiên sau cần biết
**Trước T024**, dữ liệu phải sửa ở phía người tải:
- `LD-24.docx`, `LD-24_2.docx` là hai phần của một văn bản: đổi tên thành `LD-24_p1.docx`, `LD-24_p2.docx`. Giữ tên cũ thì B1 chỉ đọc phần đầu.
- Danh mục còn trống `assignee` ở 124 dòng đã tải và `groups` ở 98 dòng; `kiem_dang_file.csv` trống `model_ket_qua` ở 45 file. Thiếu
  `assignee` thì B5 từ chối, thiếu `model_ket_qua` thì PDF dừng ở B1.

**Chỗ spec còn hở, chưa có issue** (chờ chủ dự án cho phép tạo):
1. File mới của văn bản đã duyệt không vào được quy trình: data-model §12 cho thay file, nhưng B1 chỉ nhận dòng `da_tai`.
2. `report.schema.json` không có chỗ ghi ngày dùng để kết luận `status`; bảng mã ở data-model §4 thiếu `stale_input` và loại `document`.
3. T016 ghi chép file vào `{domain}/{doc_type}/`, trái FR-017.
4. Chưa có luật cho `amends` không chỉ rõ Điều nào, và cho cụm "ngưng hiệu lực" (code đang báo xung đột).
5. Khử trùng có thể bỏ câu khuôn mẫu giống nhau giữa hai văn bản không liên quan.
6. `consolidated_through` của VBHN gộp nhiều văn bản có thể dài quá 500 ký tự.
7. Ngày dạng `dd-mm-yyyy` trên trang nguồn chưa đọc được.
8. B1 không báo cần chạy lại khi `kiem_dang_file.csv` đổi.
9. Người duyệt thêm quan hệ trong `review.json` có thể đổi `status` của văn bản khác mà report chưa báo trước.
10. Khoản chỉ sửa một luật khác đã bị thay vẫn được coi là còn hiệu lực, và chen vào kết quả tìm kiếm (Điều 219 Bộ luật Lao động).

**Khác:**
- Chạy test trên Windows phải đặt `PYTHONUTF8=1`.
- PR #104 cũng sửa `STATE.md`. PR nào merge sau thì ghép lại: mỗi khối lấy bản của phiên đó, rồi chạy `status.py --write`.
- Mô tả của PR #108 viết ngày 26/12, chưa có phần code thêm từ 27/12.
