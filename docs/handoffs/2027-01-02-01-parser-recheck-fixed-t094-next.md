---
id: 2027-01-02-01
prev: 2027-01-01-03-parser-t093-done-recheck.md
phien: parser
branch: ide/fix-parser-hieu-luc (worktree .worktrees/fix-parser-hieu-luc)
spec: 002-ingestion-v2
commits: fbe9a84..commit cuối của nhánh | PR #129
author: Claude Code (Opus)
---

# Handoff 2027-01-02-01: sửa xong lượt kiểm lại, chốt bảy điểm cho T094

## 1. Mục tiêu phiên
Kiểm lại phần sửa `f29c6ba` của T092, T093, sửa lỗi, đưa lên PR #129.

## 2. Đã làm
- Kiểm lại bằng Opus 5.6 high: 29 ca, 16 lỗi (4 nặng, 10 vừa, 2 nhẹ) (`fbe9a84`). Hai lỗi do `f29c6ba` gây ra, bốn lỗi ở phần `f29c6ba` thêm mà còn
  thiếu, mười lỗi có từ trước.
- Sửa cả 16 lỗi bằng Sonnet 5.6 high (`9dbb9ec`).

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trên code của `9dbb9ec`, Python 3.14 và 3.12 | 1948 ca mỗi bản, không ca nào hỏng; 1 ca `expectedFailure` có từ T080 | — |
| Chia chunk 12 văn bản mẫu | Giống từng byte trước và sau lượt sửa | `spec108/thu_42/`, `thu_43/` |
| `hoi_quy/kiem.py` | 0 hỏng | `Data/xu_ly/thu_nghiem/hoi_quy/` |

Chưa kiểm:
- Phần sửa `9dbb9ec` **chưa có model khác kiểm**. Hai lượt kiểm trước mỗi lượt ra 16 lỗi, nên có thể còn lỗi.
- 12 văn bản mẫu chưa có dòng `guides` nào và chưa có văn bản bị đổi ngày, nên T085, T092 phần B và T093 mới thử bằng câu tự tạo.

## 4. Rà soát issue
Không comment hay sửa gì trên GitHub Issues. 37 issue đang mở, như bảng ở handoff 2027-01-01-02 mục 4; #120, #117, #97, #5 được `touched`, còn lại không
đổi.

## 5. Quyết định mới
Chủ dự án chốt ngày 02/01 bảy điểm spec 002 chưa nói rõ. **Chưa ghi vào spec, chưa có code.**

1. **"Khoản 1 Điều này có hiệu lực đến hết ngày X":** chặn. "Điều này", "Khoản này" không kèm tên văn bản khác là của chính văn bản.
2. **Năm dạng câu:** chặn cả năm, chỉ khi chủ ngữ là chính văn bản. B4 phải nhận ngày tương ứng, để người duyệt điền đúng thì qua:
   - "đến hết năm N": 31/12/N.
   - "chấm dứt hiệu lực từ ngày X", "không còn hiệu lực từ ngày X": ngày liền trước X.
   - "có giá trị đến hết ngày X", "được áp dụng đến ngày X": X.
3. **Câu thật đứng cùng dòng ngay sau "Ví dụ: … .":** chặn; ví dụ chỉ tính một câu. Chỉ áp cho FR-016 ý 12.
4. **Ngày hết của luật được sửa ngay trên bản ghi, không qua `reschedules`:** quyết định cũ mất tác dụng, khi văn bản được hướng dẫn có bản ghi trong kho.
   Không có bản ghi thì báo, không tự bỏ.
5. **Quyết định vừa mất tác dụng:** nêu ở B4 và IngestReport, mức warn, gồm `relation_id` của quyết định, ngày cũ, ngày mới.
6. **Giữ hành vi hiện nay, ghi vào FR-041 ý 2:** Điều có `valid_from` từ ngày D trở đi thì văn bản đó không tính là chờ toàn bộ.
7. **Giữ hành vi hiện nay, sửa FR-041 ý 2:** "chờ xác nhận toàn bộ" chỉ kéo theo cấp dưới khi gốc là văn bản bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản;
   luật chỉ sửa một vị trí thì cấp dưới xét theo Điều.

Sau T094 không thêm mẫu câu tự nghĩ; chỉ thêm khi gặp trong văn bản thật, kèm câu trích.

## 6. Việc tiếp theo
1. Chủ dự án merge PR #129 khi CI xanh.
2. Mở nhánh mới từ `main`. Một commit spec cho bảy điểm ở mục 5. Thêm vào `tasks.md` task T094 cho điểm 1 đến 5; điểm 6, 7 chỉ thêm ca thử giữ hành vi hiện
   nay. T024 cần T094 và lượt kiểm ở việc 4.
3. Viết code T094. Gửi bảng model và chờ duyệt trước.
4. Kiểm độc lập một lượt cho T094 cùng `9dbb9ec`; sửa lỗi.
5. T024.

## 7. Phiên sau cần biết
- Bảng model duyệt ngày 01/01 đã dùng hết. Mọi lượt gọi model tiếp theo phải có bảng mới.
- Lựa chọn của `9dbb9ec` khi spec không nói rõ:
  - "Hồ sơ theo Điều 1 Nghị định này được thực hiện đến hết ngày X" không chặn: nói về hồ sơ, không nói về Điều 1.
  - Có nhiều bản hợp nhất thì bản mới nhất có Điều quyết định việc chờ toàn bộ.
- **Phải hỏi chủ dự án:** commit, push, sửa `.Agent/`, sửa spec, đổi kỳ vọng ca thử cũ, gọi model. Không merge, không đổi dòng `Status`, không chạy T024.
- Chờ người khác: đáp án T074; phiên `crawl` lo bản lưu trang nguồn của LD-111 trước T024.
