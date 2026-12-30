---
id: 2026-12-30-01
prev: 2026-12-29-01-check-unplaced-suspend-quote.md
phien: parser
branch: ide/fix-parser-luat-moi (worktree .worktrees/fix-parser-luat-moi)
spec: 002-ingestion-v2
commits: b47f24d..commit chứa handoff này | chưa push, chưa có PR
author: Claude Code (Opus)
---

# Handoff 2026-12-30-01: code cho luật mới của spec 002 (T073, T075, T076, T077, T078)

## 1. Mục tiêu phiên
Viết và kiểm code cho năm task thêm vào spec 002 ở PR #119. Mỗi task do một model viết, model khác kiểm.

## 2. Đã làm
- **T073** (FR-016 ý 7): B4 chặn `repeal_without_relation` khi câu bãi bỏ, thay thế chưa có quan hệ (`eaef9fb`, `cce9849`).
- **T077** (FR-007): chỉ bỏ chunk trùng giữa các văn bản cùng họ (`b47f24d`, `9b9f96a`).
- **T075** (FR-037, FR-026): Khoản chỉ sửa luật đã hết hiệu lực thì hết theo (`844d842`, `0f67fc7`); báo `status_outdated` khi `status` không còn khớp ngày
  (`cefb649`).
- **T076** (FR-017): văn bản P0 tự duyệt phải có bản lưu trang nguồn (`27cacd0`, `59eceff`).
- **T078** (FR-016 ý 9, 11, 12): chặn `expiry_with_exception`, `own_expiry_missing`; thêm từ cùng nghĩa với "ngưng" (`cd3d041`, `55e53c4`).
- **R7**: đọc đúng số hiệu bị PDF ngắt sau dấu gạch nối, như `TT- ABC` (`d265bc5`).
- **Spec**, chủ dự án duyệt 30/12: R7 (`3bdf5d1`); tên chunk `d1` khi Điều có một Khoản (`ffd23ec`); B5 từ chối `drop` quan hệ khi câu còn (`b0faff1`).
- Bộ ca hồi quy cho lượt chạy toàn bộ dữ liệu: 32 ca ở `Data/xu_ly/thu_nghiem/hoi_quy/` (ngoài repo).

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trong `be/`, Python 3.14 và 3.12, tại `548cee3` | 1460 test qua ở cả hai bản; bỏ qua 2; 1 ca `expectedFailure` chờ quyết | — |
| B1 đến B5 và chia chunk trên 12 văn bản mẫu | 10 văn bản có lớp chữ duyệt được, 1036 chunk | `spec108/thu_17/` |
| So chunk với trước khi có luật mới (`thu_14`) | 3 chunk khác, đều là Khoản 1 Điều 219 của LD-22, `valid_to` thành 2025-06-30 | `spec108/thu_15/` |
| `hoi_quy/kiem.py` | 29 ca đạt, 0 hỏng, 3 chưa có dữ liệu để chấm | `spec108/thu_17/hoi_quy/` |

Chưa kiểm:
- CI chưa chạy vì chưa push.
- Bản sửa T075 (`0f67fc7`), `status_outdated` và các bản sửa lỗi cuối của T073, T076, T078 chưa có model khác kiểm lại.
- T078 chưa gặp câu thật: 12 văn bản mẫu không có câu loại này. LD-52 và LD-105 có, theo research R24, nhưng chưa được mở.
- T076 chưa thử trên văn bản P0 tự duyệt thật. B3 và người duyệt trong lượt thử vẫn là giả lập; 33 quan hệ do điều phối viên soạn.

## 4. Rà soát issue
| ID | Hành động | Ghi chú |
|---|---|---|
| #117 | touched | Điểm 2, 3 đã có code (T075, T077). Còn điểm 4, 6, 7, 8, 9. Chưa comment trên GitHub |
| #120 | touched | T078 đã chặn duyệt và đòi ghi chú; cách lưu ngoại lệ vẫn chờ quyết. Chưa comment trên GitHub |
| #1 | carried | Dữ liệu thật chờ T024 |
| #103 | carried | Hai bảng chung của STATE.md, chờ chủ dự án |
| #93, #95, #96, #97, #98 | carried | Truy xuất và bảng PDF, ngoài phạm vi phiên |
| #105, #106, #107 | carried | Biểu mẫu, chờ chủ dự án chọn thời điểm |
| #5, #9, #10, #22, #84, #92, #101, #102, #113 | carried | Việc của phiên khác |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định
Chủ dự án, 30/12: giữ tên chunk `d1`; giữ cách B5 từ chối `drop`; sửa R7; ghi lỗi đã gặp thành ca hồi quy; thêm 4 lượt model cho T076, T078.

Chờ chủ dự án quyết (code đang chạy theo cách ghi ở cột giữa):

| Câu hỏi | Code hiện tại | Đề nghị |
|---|---|---|
| Bản lưu trang nguồn bị xóa sau B1, người khác duyệt | Dừng với lỗi `FileNotFoundError` | Từ chối mọi người duyệt, nêu lý do rõ; đổi ca `test_another_reviewer_can_approve_after_the_page_is_deleted` |
| "Có hiệu lực … đến hết ngày …" có phải tự hết hiệu lực | Không báo | Báo như `own_expiry_missing`, ghi vào ý 12 |
| Câu "Nghị định này hết hiệu lực" trong VBHN | Chặn | Giữ, ghi vào spec |
| Một phần của chính văn bản hết hiệu lực | Cảnh báo | Giữ, ghi vào spec |
| "Điều này hết hiệu lực, trừ …" | Chặn | Giữ, ghi vào ý 11: kho không lưu được ngoại lệ dù là cả văn bản hay một phần |

## 6. Việc tiếp theo
1. Chủ dự án cho phép push và mở PR; trả lời năm câu ở mục 5.
2. T074: chủ dự án chọn người lập đáp án cho lô T024.
3. T024 khi có T074 và phiên `crawl` điền kết quả kiểm dạng cho 5 PDF: gửi kế hoạch B3 bằng Hydrogen high, chờ duyệt.

## 7. Phiên sau cần biết
- T073 chưa bắt "hủy bỏ", "chấm dứt hiệu lực", "không còn hiệu lực". Câu không nêu số hiệu chỉ thành `checklist`.
- T078 chưa bắt "Hiệu lực của Nghị định này chấm dứt" và ngoại lệ không dùng chữ "trừ". `hoi_quy/kiem.py` quét các dạng này để người đọc.
- `status_outdated` chỉ so `status`, không so `valid_to`; bỏ qua phụ lục. Mốc so là ngày chạy, sớm nhất 2027-01-01.
- FR-037: một Khoản sửa nhiều luật thì chỉ hết khi mọi luật đó đã hết, lấy ngày muộn nhất. Khoản còn nội dung khác thì giữ ngày và vào danh sách chưa rõ.
- `_lines`, `_outline` ở `be/intake/b4_repeal.py` dùng chung cho T073, T075, T078: sửa thì chạy lại test của cả ba.
