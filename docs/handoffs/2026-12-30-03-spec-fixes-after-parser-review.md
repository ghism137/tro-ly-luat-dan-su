---
id: 2026-12-30-03
prev: 2026-12-30-02-validity-time-axis-spec.md
phien: kien-truc
branch: ide/fix-spec-sau-van-de (worktree .worktrees/fix-spec-sau-van-de)
spec: 001, 002 (PR #126); 004, 005, 007, 010 (PR #124)
commits: 76b11e9..43ecc03 (PR #124), d0fc489..commit chứa handoff này (PR #126)
author: Claude Code (Opus)
---

# Handoff 2026-12-30-03: chốt sáu điểm phiên `parser` nêu, bốn quyết định cũ vào spec

**Thay mục 6A của handoff 2026-12-30-02.** Câu "Lô T024 không cần chờ bốn task này" ở đó **sai**: phiên `kien-truc` sót LD-15b. Mục 6B (phiên `crawl`) vẫn dùng.

## 1. Mục tiêu phiên
Đánh giá sáu vấn đề phiên `parser` nêu sau PR #123, sửa spec 001, 002 theo phần chủ dự án duyệt. Chép bốn quyết định ngày 20/12 vào spec để đóng issue.

## 2. Đã làm
- PR #121, #122, #123, #124, #125 đã vào `main` (chủ dự án merge).
- **PR #124** (`76b11e9`, `baf9280`, `f88f53e`, `43ecc03`): spec 004 FR-009, 005 FR-009, 007 FR-007, 010 FR-005. Bốn issue #16, #19, #20, #23 tự đóng khi merge.
- **PR #126**, chờ merge:
  - Spec 001 (`d0fc489`): FR-037, cách ghi `guides` khi văn bản chỉ nói hướng dẫn "một số điều".
  - Spec 002 (`9e1bb06`): FR-016 ý 12, FR-017, FR-041 ý 2 và ý 7; sửa T024, T084, T085; thêm T090, T091.
- Comment tiến triển lên #93, #97, #117, #120; đóng #22.

`Status` mọi spec vẫn `Draft`.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| CI của PR #126 tại `9e1bb06` | Ba mục xanh | PR #126 |
| Dò chữ LD-24b: Điều nào của Luật An toàn, vệ sinh lao động bị sửa từ 2025-07-01 | Điều 43, 44, 49, 53 | spec 002 research R26 |
| Điều không dẫn luật | LD-15b 33 trong 47; LD-31 11 trong 18 | spec 002 research R26 |

Chưa kiểm:
- Luật mới **chưa có code**. Số trên dò bằng mẫu câu, có thể sót.
- Chưa đo lại số chunk chờ xác nhận của LD-15b, LD-31 sau khi tính cả Mục.
- Chưa chạy test ở máy: PR #126 chỉ đổi file `.md`.

## 4. Rà soát issue
| ID | Hành động | Ghi chú |
|---|---|---|
| #16, #19, #20, #23 | closed | Quyết định đã vào spec (PR #124) |
| #22 | closed | Quyết định đã vào spec 009 (PR #122). Kết quả phép thử chọn công cụ vẫn ghi tiếp ở issue này |
| #93 | touched | Đã comment. Còn code T081 và task cho spec 004 |
| #97 | touched | Đã comment. Còn code và bộ câu hỏi T083 |
| #120 | touched | Đã comment. Còn code T079, T082 |
| #117 | touched | Đã comment. Code điểm 2, 3 nay đã vào `main` (PR #125). Còn điểm 4, 6, 7, 8, 9 |
| #1 | carried | Dữ liệu thật chờ T024 |
| #95, #96, #98 | carried | #95 chờ chủ dự án quyết; #96 chờ code; #98 chờ số đo trên kho mới |
| #105, #106, #107 | carried | Chờ chủ dự án chọn thời điểm sửa code biểu mẫu |
| #5, #9, #10, #84, #92, #101, #102, #103, #113 | carried | Việc của phiên khác, không đụng tới |
| #11, #14, #15, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 30/12)
| Điểm | Đã chốt |
|---|---|
| Thứ tự lô T024 | Sau T079, T080, T084, T085, T090. Chạy nháp B3 bằng model thật trước đó (T091) |
| Văn bản chỉ ghi hướng dẫn "một số điều" | Xét theo Điều luật được dẫn. Điều không dẫn luật: người duyệt xác nhận một lần (`guides_unlisted`) |
| Hướng dẫn đã sửa theo luật mới | Có `valid_from` từ ngày luật đổi thì không phải chờ xác nhận. Không dùng `unaffected_by` |
| "Có hiệu lực … đến hết ngày …" cho cả văn bản | Chặn bằng `own_expiry_missing` |
| Câu tự hết hiệu lực ở thân VBHN | Giữ cách chặn; áp cho cả VBHN và văn bản gốc |
| Bản lưu trang nguồn bị mất | Từ chối mọi người duyệt; đặt lại đúng file cũ thì duyệt tiếp được |

Chi tiết người viết spec tự chọn, chủ dự án chưa duyệt riêng: mục "Điểm nên xem kỹ" của PR #126.

## 6. Việc tiếp theo

### 6A. Phiên `parser`
Mỗi lần gọi model phải gửi kế hoạch và chờ duyệt.

1. **T091**, làm được ngay: gửi kế hoạch model để chạy nháp B3 trên 1–2 file docx của bộ mẫu. Không chạy B5, không ghi kho, không dùng văn bản của lô T024.
2. Khi PR #126 vào `main`: viết **T079 → T080 → T084 → T085**, đúng thứ tự, ở nhánh mới. **T090** xen vào lúc nào cũng được, miễn trước T024.
3. **T024** sau cùng, khi có thêm đáp án T074 và kết quả kiểm dạng 5 PDF.

Bốn dòng của phiên `parser` ở "Cần chủ dự án quyết" đã có lời giải: PR #125 (đã merge; riêng ca thử T073 đổi kỳ vọng thì chưa thấy trả lời), ba câu T076 và T078, thứ tự T024, câu về FR-041. Phiên `parser` tự cập nhật.

### 6B. Phiên `crawl`
Như handoff 2026-12-30-02 mục 6B. Gấp nhất vẫn là kiểm dạng 5 PDF của lô T024: LD-15b, LD-24b, LD-31, LD-111 và phụ lục.

### 6C. Chủ dự án
1. Xem và merge PR #126.
2. Chọn người lập đáp án T074, T083, T086; người có chuyên môn pháp lý duyệt hai bảng ở spec 012 data-model §14 và spec 004 FR-007.
3. Giao phiên viết code spec 012.

## 7. Phiên sau cần biết
- `intake.json` hiện chỉ ghi tên bản lưu trang nguồn, chưa có mã băm: T090 phải thêm trường này thì mới biết file đặt lại có đúng file cũ.
- `guidance_pending` tính **sau cùng**, vì cần `valid_from` đã áp quan hệ của từng chunk (research R12).
- LD-22 có câu "trừ" thật, nhưng ở chú thích. Ca mẫu của `expiry_with_exception` là LD-52, LD-105.
- Constitution III vẫn lệch spec 012 FR-038 (chỉ biết một khoảng ngày mà luật không đổi thì trả lời luôn), chờ chủ dự án quyết.
- Dấu `NEEDS CLARIFICATION` cuối cùng trong các spec: spec 008 FR-006.
