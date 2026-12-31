---
id: 2026-12-31-01
prev: 2026-12-30-01-parser-new-rules.md
phien: parser
branch: ide/fix-parser-hieu-luc (worktree .worktrees/fix-parser-hieu-luc)
spec: 002-ingestion-v2
commits: 5a8f50b..commit chứa handoff này | chưa push, chưa có PR
author: Claude Code (Opus)
---

# Handoff 2026-12-31-01: code hiệu lực và văn bản hướng dẫn (T079, T080, T084, T085a, T090, T091)

## 1. Mục tiêu phiên
Viết và kiểm code cho các task hiệu lực của spec 002 sau PR #123, #126. Gemini viết, model khác kiểm. Còn dở: T085b và lượt kiểm T085.

## 2. Đã làm
- **Spec**, chủ dự án duyệt 30/12: bốn chỗ còn thiếu cho T079, T084, T085, T090 (`5a8f50b`); FR-016 ý 17 (`bbf8d63`).
- **T091**: chạy nháp B3 bằng model thật trên LD-06 (`bca75e0`), số đo ở `specs/002-ingestion-v2/notes/b3-dry-run.md`.
- **T090** (FR-017): bản lưu trang nguồn mất, rỗng hoặc bị đổi thì không ai duyệt được (`ad68d17`, `e718578`).
- **T079** (spec 001 FR-032 đến FR-034): lưu tạm ngưng, ngoại lệ, ngày kiểm tình trạng (`12e6751`, sửa sau kiểm `d31cd58`).
- **T080** (FR-016 ý 13, 14, 17): "kể từ ngày ký", bãi bỏ trong chú thích VBHN, sửa đổi trong thân VBHN (`d86eb4d`, `3b913d0`); kiểm 15 ca, 6 ca lộ lỗi
  (`77d615d`), đã sửa (`01a2b31`).
- **T084** (FR-016 ý 12, 15, 16): hết hiệu lực một phần, trở về trước, đổi ngày; tới chunk và `status` (`e4ab4e3`, `d577de2`); kiểm 26 ca, 12 lỗi (`0038338`),
  đã sửa (`d6c56ec`).
- **T085a** (FR-041 ý 1, 3, 7): B4 chặn văn bản hướng dẫn thiếu `guides`; người duyệt ghi `ends_guidance`, `continues`, `unaffected_by` (`6aee5f5`).

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test, Python 3.14 và 3.12, trên code của `01a2b31` | 1676 ca mỗi bản; hỏng 2 ca chờ quyết (mục 5, câu 4 và 9); 2 ca `expectedFailure` | — |
| B1 đến B5 và chia chunk trên 12 văn bản mẫu | 10 văn bản có lớp chữ duyệt được, 1037 chunk; chunk, manifest, quan hệ giống từng byte ba lượt gần nhất | `spec108/thu_27/`, `thu_29/`, `thu_30/` |
| Thay đổi duy nhất ở chunk do T084 | `04_VBHN-BNV#d46` tách thành `d46k1`, `d46k2`; `d46k2` có `applies_from` 2018-01-01 | `spec108/thu_27/` |
| `hoi_quy/kiem.py`, nay 52 ca | 0 hỏng (đủ 52 ca chạy trên `thu_29`) | `Data/xu_ly/thu_nghiem/hoi_quy/` |

Lượt chạy đủ bộ ở trên có trước khi đặt lại dấu `expectedFailure` cho `test_15` của `test_spec002_t080_check.py`; file này đã chạy lại riêng và đạt.

Chưa kiểm:
- CI chưa chạy vì chưa push.
- T085b chưa viết: khi luật đổi, phần hướng dẫn chưa được liệt kê, chunk chưa có `guidance_pending`.
- T085a chưa có model khác kiểm. Bản sửa lỗi sau kiểm của T090, T079, T080, T084 chưa có model khác kiểm lại.
- Trong 12 văn bản, B3 và người duyệt là giả lập; `guides_missing` được `drop` để chạy tiếp, nên chưa có dòng `guides` thật nào.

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

## 5. Quyết định
Chủ dự án, 30/12: bảng model của đợt này (viết code 7 lượt, sửa lỗi tối đa 7, Carbon 4, Sonnet 2); ghi bốn đề nghị và ý 17 vào spec. 31/12: chờ quota đặt lại rồi chạy T085b.

**Chờ chủ dự án quyết.** Chưa câu nào được duyệt:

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

## 6. Việc tiếp theo
1. T085b bằng Hydrogen high (lượt code cuối đã duyệt), từ 11:50 ngày 31/12 khi quota Gemini đặt lại: thẻ `.handoff/002-ingestion-v2/cards/goal/T085b.md` (ngoài git).
2. Sonnet 5.6 high kiểm T085 (lượt cuối đã duyệt), thẻ `T085-kiem.md`; Hydrogen sửa lỗi (còn 5 lượt).
3. Chủ dự án trả lời chín câu ở mục 5, cho phép sửa ca hỏng chập chờn làm đỏ CI (mục 7), rồi cho phép push và mở PR.

## 7. Phiên sau cần biết
- Đã dùng: viết code 6/7, sửa lỗi 2/7, Carbon 4/4, Sonnet 1/2, B3 nháp 1/1. Lúc 07:28, quota Gemini còn 23% tuần (đặt lại 2027-01-05) và 21% cửa sổ 5 giờ (đặt lại 11:48).
- `test_15` ở `test_spec002_t080_check.py` giữ `expectedFailure` dù code đã sửa: bộ lọc của ca bắt cả mục `agent_value` hợp lệ. Hành vi đúng kiểm ở `test_spec002_t080_sua.py`.
- **CI của `main` đỏ** ở `2ee5cfe` (commit chỉ sửa STATE.md) vì một ca hỏng chập chờn: `test_intake_b1_select…test_model_disagreeing_with_a_docx_stops`. Khả năng cao do hàm `docx()` ở
  `be/tests/intake_b1_helpers.py` ghi giờ hiện tại vào file zip, nên hai lần tạo cách nhau vài giây ra hai mã băm. Chưa sửa; PR của nhánh này có thể gặp lại.
- `guides` lấy từ VBHN có source là chính VBHN; dòng đã lưu có source là văn bản gốc cũng được tính. Cấu trúc luật đọc từ VBHN mới nhất trong kho.
- Bản lưu trang nguồn: chưa xử lý hai tình huống hiếm (duyệt dở rồi bản lưu mất hẳn; văn bản đã duyệt có bản lưu hỏng mà `nhap/` trống).
- Hai đợt `suspends` cùng source và target thì trùng `relation_id`. `valid_to` lấy từ `reschedules` ghi theo link sẽ bị coi là ngày của chính văn bản nếu sau đó bỏ quan hệ.
- Văn bản được kéo dài sau khi danh mục đã ghi hết hiệu lực: máy không tự kết luận lại, mà báo người duyệt.
- VBHN của văn bản có hiệu lực "kể từ ngày ký", và câu "thi hành kể từ ngày ký" không có chữ "có hiệu lực": người duyệt điền ngày.
