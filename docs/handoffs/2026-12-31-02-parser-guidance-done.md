---
id: 2026-12-31-02
prev: 2026-12-31-01-parser-validity-and-guidance.md
phien: parser
branch: ide/fix-parser-hieu-luc (worktree .worktrees/fix-parser-hieu-luc)
spec: 002-ingestion-v2
commits: bd67da6..commit chứa handoff này | chưa push, chưa có PR
author: Claude Code (Opus)
---

# Handoff 2026-12-31-02: xong T085, văn bản hướng dẫn khi luật thay đổi

## 1. Mục tiêu phiên
Viết T085b, kiểm độc lập T085, sửa lỗi. Nối tiếp handoff 2026-12-31-01.

## 2. Đã làm
- **T085b** (FR-041 ý 2 đến 6): luật đổi thì phần hướng dẫn nó được liệt kê là chờ xác nhận; chunk có `guidance_pending` khi ngày đổi từ 2025-07-01; kéo theo
  luật → nghị định → thông tư; IngestReport có danh sách kèm số ngày còn lại; B4 báo `guidance_affected`, không chặn (`bd67da6`).
- **Kiểm độc lập T085** bằng Sonnet 5.6 high: 20 ca, 13 lỗi, điều phối viên tái hiện đủ (`15c5915`).
- **Sửa 12 lỗi** bằng Hydrogen (commit `fix(002): T085…`). Lỗi còn lại cần đổi `relation_id`, xem câu 10.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test, Python 3.14 và 3.12, trên code cuối | 1730 ca mỗi bản; hỏng 2 ca chờ quyết (câu 4 và 9); 3 ca `expectedFailure` | — |
| Sáu module cần git, chạy bù trong worktree | 86 ca mỗi bản, đạt, bỏ qua 2 | — |
| B1 đến B5 và chia chunk trên 12 văn bản mẫu | Chunk, manifest, quan hệ giống `thu_30` từng byte | `spec108/thu_32/`, `thu_33/`, `thu_35/` |
| `hoi_quy/kiem.py` | 0 hỏng | `Data/xu_ly/thu_nghiem/hoi_quy/` |

Chưa kiểm:
- CI chưa chạy vì chưa push.
- Bản sửa 12 lỗi của T085 chưa có model khác kiểm lại (hết lượt kiểm đã duyệt); điều phối viên đã đọc diff.
- Chưa có dòng `guides` thật nào trong 12 văn bản, nên T085 mới chỉ được thử trên dữ liệu tự tạo.

## 4. Rà soát issue
Chưa comment hay sửa gì trên GitHub trong phiên này.

| ID | Hành động | Ghi chú |
|---|---|---|
| #120 | touched | Đã lưu được ngoại lệ (T079). Đóng được khi nhánh vào `main` |
| #117 | touched | Điểm 2, 3 đã vào `main`. Còn điểm 4, 6, 7, 8, 9 chờ chủ dự án |
| #97 | touched | Phần dữ liệu của trục thời gian đã có code (T084). Phần truy xuất thuộc spec 012 |
| #5 | touched | Chunk nhận `valid_to` từ quan hệ, ngày hết riêng, đổi ngày. Dữ liệu thật chờ T024 |
| #1 | carried | Dữ liệu thật chờ T024 |
| #93, #95, #96, #98 | carried | Truy xuất và bảng PDF, ngoài phạm vi phiên |
| #105, #106, #107 | carried | Biểu mẫu, chờ chủ dự án chọn thời điểm |
| #9, #10, #84, #92, #101, #102, #103, #113 | carried | Việc của phiên khác hoặc chờ chủ dự án |
| #11, #14, #15, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới
Không có. **Chờ chủ dự án quyết**, chưa câu nào được duyệt (câu 1 đến 9 chép từ handoff trước):

| # | Câu hỏi | Code hiện tại | Đề nghị |
|---|---|---|---|
| 1 | `accept` tình trạng mà không ghi ngày mở link (FR-034) | Điền ngày duyệt | B5 từ chối; sửa dữ liệu mẫu `ACCEPT_STATUS` ở `be/tests/fixtures_b5.py` |
| 2 | "Đến ngày X", không có chữ "hết" | X là ngày cuối còn hiệu lực | Giữ, ghi vào spec |
| 3 | Khoản dài chia nhiều chunk, chỉ một điểm bị ngưng | Gắn nhãn cho mọi chunk của khoản | Chỉ gắn cho chunk chứa điểm đó |
| 4 | Ca `test_effect_from_the_signing_date_is_not_inferred` trái FR-016 ý 13 | Theo spec, ca hỏng | Đổi kỳ vọng thành `valid_from` bằng ngày ký |
| 5 | Luật B sửa Luật A, rồi B bị đổi ngày | Khoản cũ của A đóng theo ngày cũ | Dời theo ngày mới của B, trừ vị trí có ngày riêng |
| 6 | "Nghị định này được áp dụng (thực hiện) đến hết ngày X" | Không chặn | Coi là câu hết hiệu lực, chặn khi thiếu ngày |
| 7 | "Ví dụ: Nghị định này hết hiệu lực…" | Chặn | Không xét |
| 8 | Văn bản hướng dẫn chỉ gọi luật bằng tên, không có số hiệu: không ai ghi được `guides` (FR-016 ý 2). LD-15, LD-15b, LD-31 đều vậy | Chặn, chỉ còn cách `drop` sai sự thật | Với `guides`, nhận tên luật khi có câu căn cứ ghi tên và ngày ban hành, tên khớp đúng một luật trong danh mục, năm trong số hiệu khớp năm ban hành |
| 9 | Ca `test_other_documents_relations_survive_file_replacement` bị FR-041 ý 7 chặn | Theo spec, ca hỏng | Thêm xác nhận vào dữ liệu mẫu, giữ kỳ vọng |
| 10 | Một công bố cho một phần hướng dẫn tiếp tục áp dụng trước hai thay đổi: hai dòng `continues` trùng `relation_id` | B5 từ chối, báo rõ | Tính thêm `resolves` vào `relation_id` của `continues`, `ends_guidance` |
| 11 | Dòng `guides` có Điều nguồn mà đích là cả luật: luật sửa một Điều thì có chờ không | Không chờ | Chờ, chỉ Điều nguồn đó |
| 12 | Luật bị sửa mà chưa rõ vị trí: văn bản hướng dẫn có dòng theo Điều thì sao | Không liệt kê | Liệt kê cho người duyệt, không gắn vào chunk |
| 13 | `resolves.change` không có trong kho | Nhận | B5 từ chối |
| 14 | Luật bị thay cả văn bản, nghị định chờ toàn bộ: Điều không có dòng riêng của thông tư | Chờ hay không tùy cách nghị định ghi `guides` | Luôn chờ |

## 6. Việc tiếp theo
1. Chủ dự án trả lời các câu ở mục 5, cho phép sửa ca hỏng chập chờn làm đỏ CI (handoff trước, mục 7), cho phép push và mở PR.
2. Câu được duyệt mà đổi luật thì ghi vào spec 002 thành một commit riêng, rồi mới sửa code.
3. Sau đó: T024 (lô thử 5 văn bản), chờ phiên `crawl` kiểm dạng 5 PDF; T086 chờ đáp án do người lập.

## 7. Phiên sau cần biết
- Lượt model đã dùng: viết code 7/7, sửa lỗi 3/7, Carbon 4/4, Sonnet 2/2, B3 nháp 1/1. Quota Gemini còn 16% tuần, đặt lại 2027-01-05.
- Các lưu ý ở mục 7 của handoff trước vẫn còn đúng, trừ dòng quota.
