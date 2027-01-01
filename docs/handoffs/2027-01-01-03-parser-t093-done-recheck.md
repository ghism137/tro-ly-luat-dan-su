---
id: 2027-01-01-03
prev: 2027-01-01-02-parser-t092-done-t093-next.md
phien: parser
branch: ide/fix-parser-hieu-luc (worktree .worktrees/fix-parser-hieu-luc)
spec: 002-ingestion-v2
commits: 700da0d..commit cuối của nhánh | PR #129
author: Claude Code (Opus)
---

# Handoff 2027-01-01-03: T093 viết xong, 16 lỗi sau kiểm độc lập đã sửa

## 1. Mục tiêu phiên
Viết code T093 (ba quyết định về hiệu lực ngày 01/01), kiểm độc lập T092 cùng T093, sửa lỗi, đưa lên PR #129.

## 2. Đã làm
- Spec 002 FR-041 ý 2: nhiều luật cùng làm một nghị định chờ toàn bộ (`700da0d`).
- Code T093 (`400b16d`).
- Kiểm độc lập T092, T093 bằng Opus 5.6 high: 24 ca, 16 lỗi (3 nặng, 4 vừa, 9 nhẹ) (`a60b162`).
- Spec 002: năm điểm nêu sau lượt kiểm, ở FR-016 ý 2, FR-041 ý 2, 3, research R19 (`acb0064`).
- Sửa cả 16 lỗi và viết code cho năm điểm đó (`f29c6ba`).

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trên code của `f29c6ba`, Python 3.14 và 3.12 | 1899 ca mỗi bản, không ca nào hỏng; 1 ca `expectedFailure` có từ T080 | — |
| Chia chunk 12 văn bản mẫu | Giống từng byte trước và sau T093 và lượt sửa | `spec108/thu_41/`, `thu_42/` |
| `hoi_quy/kiem.py` | 0 hỏng | `Data/xu_ly/thu_nghiem/hoi_quy/` |

Chưa kiểm:
- Phần sửa ở `f29c6ba` chưa có model khác kiểm; lượt kiểm lại đang chạy.
- 12 văn bản mẫu chưa có dòng `guides` nào và chưa có văn bản bị đổi ngày, nên T085, T092 phần B và T093 mới thử bằng câu tự tạo.

## 4. Rà soát issue
Không comment hay sửa gì trên GitHub Issues. 37 issue đang mở, như bảng ở handoff 2027-01-01-02 mục 4; riêng #120, #117, #97, #5 được
`touched` (T093 thêm cách tính ngày và tình trạng khi văn bản bị dời ngày), còn lại không đổi.

## 5. Quyết định mới
Chủ dự án duyệt ngày 01/01, trừ khi ghi khác:
- Nhiều luật cùng làm nghị định chờ toàn bộ; năm điểm ở `acb0064`.
- Đổi kỳ vọng bốn ca cũ trái quyết định 01/01 (`400b16d`).
- Ca `test_other_documents_relations_survive_file_replacement`: bỏ quyết định `guides_unlisted` khỏi dữ liệu vì báo cáo không còn mục đó.
- `unaffected_by` của một dòng `guides` chỉ gỡ vị trí của dòng đó. Điều không có dòng riêng phải gỡ bằng `ends_guidance` hoặc `continues`.
- Để nguyên hai trường hợp hiếm ở mục 7.
- Kiểm lại phần sửa bằng Claude ngay, không chờ Gemini tới 05/01.

## 6. Việc tiếp theo
1. Nhận kết quả lượt kiểm lại. Có lỗi thì sửa: còn một lượt Sonnet 5.6 high trong bảng đã duyệt; cần thêm thì hỏi.
2. Chủ dự án merge PR #129.
3. T024, sau khi PR vào `main` và đủ điều kiện ghi ở `specs/002-ingestion-v2/tasks.md`.

## 7. Phiên sau cần biết
- **Hai trường hợp hiếm còn hở, đã chấp nhận:**
  - Phần còn lại của văn bản hướng dẫn hết hạn vào ngày không có thay đổi nào ghi được vào `resolves`: văn bản không được nâng lên chờ toàn bộ.
  - Hai luật bị thay cùng ngày bởi hai quan hệ khác nhau: mục chờ chung chỉ nêu một `change`.
- Quyết định bị mất hiệu lực vì ngày bị dời chỉ tính trong bộ nhớ (`be/ingestion/v2_lapsed.py`); `relations.jsonl` không đổi.
- **Phải hỏi chủ dự án:** commit, push, sửa `.Agent/`, sửa spec, đổi kỳ vọng ca thử cũ, gọi model ngoài bảng đã duyệt. Không merge, không đổi dòng
  `Status`, không chạy T024.
- Chờ người khác: đáp án T074; phiên `crawl` lo bản lưu trang nguồn của LD-111 trước T024.
