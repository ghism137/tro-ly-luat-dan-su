---
id: 2027-01-01-01
prev: 2026-12-30-03-spec-fixes-after-parser-review.md
phien: kien-truc
branch: ide/chore-handoff-3012 (worktree .worktrees/chore-handoff-3012)
spec: 002-ingestion-v2 (FR-041, research R12, R19; chưa sửa, giao phiên parser)
commits: 2baa39a (PR #127); commit chứa handoff này
author: Claude Code (Opus)
---

# Handoff 2027-01-01-01: ba quyết định về hiệu lực, giao việc, dọn worktree

## 1. Mục tiêu phiên
Giao việc cho phiên `parser`, `crawl`, `kiem-pr` sau PR #126; dọn worktree đã merge; trả lời ba điểm về hiệu lực phát sinh sau T092. Không sửa spec, không viết code.

## 2. Đã làm
- PR #126 và PR #127 (`2baa39a`) đã vào `main`, chủ dự án merge.
- Đối chiếu ba điểm phát sinh với spec và code ở `a0223ec` (nhánh `ide/fix-parser-hieu-luc`, PR #129). Chủ dự án duyệt hướng xử lý ngày 01/01 (mục 5); câu chữ giao phiên `parser` ở mục 6A.
- Gỡ 15 worktree và nhánh trên máy, 9 thư mục rỗng trong `.worktrees/` và file rỗng `sig.py`, chủ dự án đồng ý. Mọi commit của 15 nhánh đã có trong `main`. Không đụng nhánh trên GitHub.
  Riêng `chore-handoff-1224` bỏ hai thay đổi chưa commit: một handoff đã có trên `main` và một đoạn `STATE.md` đã lỗi thời.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| CI của `main` tại `2ee5cfe` | **Đỏ**: 1 ca hỏng trong 1460, `test_model_disagreeing_with_a_docx_stops` | run 52738804388 |
| Mã băm của `docx()` gọi hai lần, cách nhau 2,1 giây | Khác nhau; gọi liền nhau thì giống | — |
| CI của PR #129 | Ba mục xanh | PR #129 |
| Ba điểm về hiệu lực | Chỉ đọc code, **chưa chạy thử** | — |

CI đỏ do ca thử chập chờn: `be/tests/fixtures_docx.py` ghi zip kèm giờ hiện tại. Phiên `parser` đã sửa ở `dafe3c4` (PR #129); `main` hết rủi ro này khi PR đó vào.

## 4. Rà soát issue
Không comment, mở hay đóng issue nào trong phần này của phiên. 37 issue đang mở.

| ID | Hành động | Ghi chú |
|---|---|---|
| #93, #97, #117, #120 | carried | Đã comment tiến triển ngày 30/12; còn phần code |
| #92, #113 | carried | Đã giao phiên `kiem-pr`. Dependabot đã mở PR #128 |
| #101 | carried | Đã giao phiên `crawl` |
| #1, #96, #98 | carried | Chờ T024, code và số đo trên kho mới |
| #95, #87, #105, #106, #107 | carried | Chờ chủ dự án quyết |
| #5, #9, #10, #84, #102, #103 | carried | Việc của phiên khác, không đụng tới |
| #11, #14, #15, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới
Chủ dự án duyệt 2027-01-01, chưa ghi vào spec:
1. **Luật bị thay cả văn bản:** mọi Điều của văn bản hướng dẫn chờ xác nhận, kể cả khi nó chỉ có dòng `guides` theo Điều; trừ Điều chỉ hướng dẫn văn bản khác. Lý do: B4 chỉ nêu `guides_unlisted` khi có dòng tới cả luật, nên các Điều còn lại bị bỏ sót mà không ai được báo.
2. **Điều có ngày riêng bị dời ngày:** quan hệ của Điều đó dời theo, khi quyết định dời ngày nhắm đúng vị trí đó.
3. **Văn bản bãi bỏ bị dời ngày:** nhãn tình trạng của văn bản bị bãi bỏ tính theo ngày mới, cả khi lùi lẫn khi đẩy sớm; thêm một dòng R19 để gỡ nhãn "hết hiệu lực" cũ.

## 6. Việc tiếp theo

### 6A. Phiên `parser`: task T093, làm trước T024
Spec một commit riêng, trước code. Không sửa `Status`, không merge PR, push phải hỏi, gọi model phải chờ duyệt. Ca thử cũ trái chữ mới thì hỏi chủ dự án trước khi đổi kỳ vọng.
Chỗ nào không khớp code hoặc trái FR khác thì dừng và báo.

**FR-041 ý 2**, sau câu "...một dòng cho cả văn bản hay từng Điều (chủ dự án duyệt 2026-12-31).":
> Quy tắc này cũng áp cho văn bản hướng dẫn trực tiếp chỉ có dòng theo Điều, không có dòng cho cả văn bản: luật bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản thì mọi Điều của nó đều được liệt kê. Ở mọi cấp, Điều chỉ có dòng `guides` tới văn bản khác, không có dòng nào tới văn bản đang xét, thì không liệt kê vì thay đổi này (chủ dự án duyệt 2027-01-01).

**Research R12**, mục `reschedules`, sau "giữ ngày riêng":
> trừ khi có `reschedules` nhắm đúng vị trí có ngày riêng đó và `effective_from` của quan hệ bằng ngày riêng cũ: khi đó quan hệ tính theo ngày mới, ở cả văn bản đích lẫn ngày D của FR-041. Dời ngày chung của cả văn bản không làm đổi ngày riêng. Câu trích ghi một ngày khác cả hai thì giữ ngày trong câu trích (chủ dự án duyệt 2027-01-01).

**Research R19**, dưới bảng:
> Ngày của mọi quan hệ trong bảng là ngày sau khi áp `reschedules` cho văn bản nguồn (R12), dù bị lùi hay đẩy sớm; `valid_to` suy ra từ quan hệ cũng theo ngày đó. Khi duyệt, sửa hoặc gỡ một quan hệ `reschedules`, B4 và B5 MUST xét lại cả các văn bản là đích của những quan hệ có nguồn là văn bản bị đổi ngày, kể cả VBHN của chúng (chủ dự án duyệt 2027-01-01).

**Research R19**, dòng mới ngay trên "Không có căn cứ nào ở trên":
> Căn cứ: `status` đang lưu là hết hiệu lực toàn bộ hoặc một phần, `provenance.status` dẫn đúng câu trích của một quan hệ, và quan hệ đó sau khi dời ngày có `effective_from` > mốc. Kết luận: `con_hieu_luc`, căn cứ là câu trích của `reschedules`; xóa `valid_to` nếu nó suy ra từ quan hệ đó (chủ dự án duyệt 2027-01-01).

Văn bản chỉ có trong danh mục, không có `provenance`: không tự đổi, nêu cho người duyệt.

Code liên quan: `v2_guidance.py`, `v2_guidance_match.py`, `v2_redate.py` (`_new_day`), `status_affected.py` (`judge`, `reached`), `status_rules.py`, `b4_affected.py`, `b5_approve.py`.
Ca `test_decree_with_lines_for_some_articles_only_is_not_waiting_as_a_whole` có thể phải đổi kỳ vọng.

Sau đó: kiểm độc lập T092 cùng T093 (dự kiến từ 05/01), rồi T024.

### 6B. Phiên `crawl`
- LD-111 là P0: nếu tự duyệt thì phải có bản lưu trang nguồn (spec 001 FR-011) trước T024; chưa thấy bản lưu trong `Data/nhap/quy_pham/LD/`.
- PDF chưa có kết quả model trong `Data/xu_ly/kiem_dang_file.csv` thì B1 chưa nhận. 5 PDF của lô T024 đã xong; DD-17 đã tải, còn kiểm dạng PDF.
- Handoff 2026-12-28-06 chưa commit ở worktree `chore-handoff-crawl`.

### 6C. Phiên `kiem-pr`
1. Review PR #129, #128, và review sau merge các PR từ #114; đọc trước #125, #118, #116.
2. Handoff chưa commit ở worktree `chore-handoff-kiem-pr` mang số 2026-12-28-05, trùng số đã có trên `main`: đổi thành 2026-12-28-07.
3. Lập danh sách nhánh đã merge còn trên GitHub để chủ dự án duyệt xóa.

### 6D. Chủ dự án
Các dòng `kien-truc` ở bảng "Cần chủ dự án quyết" trong `STATE.md`. Gấp nhất: ai lập đáp án T074, vì T024 cần. Nên merge PR #129 sau khi kiểm độc lập xong.

## 7. Phiên sau cần biết
- Câu T091 nêu (khoản sửa đổi trong thân VBHN) đã chốt ở spec 002 FR-016 ý 17, trên nhánh của PR #129.
- Khi ghép nhánh này với PR #129, `STATE.md` có thể xung đột: mỗi khối lấy bản của phiên đó, rồi chạy lại `status.py --write`.
- Worktree cũ còn lại: `fix-parser-luat-moi` (đã merge, sạch), `chore-handoff-crawl` và `chore-handoff-kiem-pr` (còn thay đổi chưa commit, không gỡ).
