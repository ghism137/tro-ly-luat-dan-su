---
id: 2026-12-28-03
prev: 2026-12-28-02-crawl-legacy-data-move.md
phien: dieu-phoi
branch: ide/chore-handoff-1228b (worktree .worktrees/chore-handoff-1228b)
spec: —
commits: 0b8ef6f (PR #114, đã vào main ở aced4db); commit chứa handoff này
author: Claude Code (Opus)
---

# Handoff 2026-12-28-03: mở phiên điều phối, luật duyệt kế hoạch dùng model

## 1. Mục tiêu phiên
Tách vai: phiên `crawl` cũ chuyển thành `dieu-phoi`, phiên mới nhận `crawl`. Ghi luật duyệt trước khi gọi model.

## 2. Đã làm
- Soạn lời giao việc cho phiên `crawl` mới: `.handoff/prompt-phien-crawl.md` ở bản checkout chính (không vào git). Vai `crawl` thêm xử lý dữ
  liệu và spec dữ liệu (001, 009, phần dữ liệu của 002).
- Thêm luật R-duyệt-model vào `.Agent/rules/model-routing.md` mục 0 và một dòng ở `AGENTS.md` mục 3 (`0b8ef6f`, PR #114).
- Tra lượt gọi Gemini gần nhất: phiên `parser` gọi, theo lệnh của chủ dự án. T068 xong, tìm ra 6 lỗi; T069 dừng giữa chừng vì hết hạn mức.
- Cập nhật `main` ở bản checkout chính lên `aced4db` (trước đó chậm 222 commit).

## 3. Kiểm tra và số đo
| Việc kiểm | Kết quả | File kết quả |
|---|---|---|
| CI của PR #114 | `backend-tests`, `secrets`, `commit-rules` xanh | — |
| Báo cáo hai lượt Gemini | T068 `SUCCESS`; T069 `ERROR` (hết hạn mức, không commit) | `.handoff/inbox/T068-kiem.*.json`, `T069-kiem.*.json` |

Chưa kiểm: con số 1114 test qua là do phiên `parser` báo, phiên này không chạy lại.

## 4. Rà soát issue
Phiên này không làm việc trên issue nào và không comment lên GitHub.

| ID | Hành động | Ghi chú |
|---|---|---|
| #113 | carried | Phiên `kiem-pr` mở ngày 28/12 (Dependabot) |
| #5, #9, #10 | carried | Đã comment tiến triển ngày 28/12, sau handoff 28-02 |
| #1, #22, #84, #92, #96, #101 | carried | Việc của phiên `crawl` và `parser` |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012; chờ chủ dự án quyết |
| #102, #103 | carried | Chờ chủ dự án chọn phương án |
| #105, #106, #107 | carried | Biểu mẫu, spec 011 |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Không đụng tới; các mục quá hạn giữ đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 28/12)
- Trước mỗi lần gọi agent hay model khác: luôn thông báo model, số lượng, effort và chờ duyệt, kể cả khi đã có quyền gọi và phân phối model.
- Phiên này chỉ điều phối và trả lời câu hỏi chung; việc dữ liệu chuyển cho phiên `crawl` mới.

## 6. Việc tiếp theo
1. Phiên `parser`: gửi kế hoạch dùng model cho lượt kiểm T069 và chờ duyệt, không để lượt hẹn khoảng 16:20 ngày 28/12 tự chạy.
2. Phiên `crawl`: đọc lời giao việc, kiểm lại tình trạng, đề xuất việc làm trước.
3. Phiên `parser`: ghép `main` vào `ide/fix-b1-nhan-lai` trước khi mở PR, để nhánh có luật mới.

## 7. Phiên sau cần biết
- R-duyệt-model mới chỉ là chữ; `dispatch.py` chưa chặn khi chưa có duyệt.
- Phiên mở trước khi có luật có thể chưa biết; chủ dự án phải nhắc trực tiếp.
- `ide/fix-b1-nhan-lai` có 15 commit chưa push. File test dở của T069 (`be/tests/test_spec002_self_approve.py`, 310 dòng) chưa commit ở worktree
  `fix-b1-nhan-lai--kiem069`: không gỡ worktree này.
- Hạn mức Gemini 5 giờ mở lại khoảng 16:12; lượt kiểm chéo 156 dòng của `crawl` nên xếp sau T069.
