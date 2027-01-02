---
id: 2027-01-02-03
prev: 2026-12-28-03-dieu-phoi-model-plan-rule.md
phien: dieu-phoi
branch: ide/chore-handoff-0102 (worktree .worktrees/chore-handoff-0102)
spec: —
commits: 5cdba92 (PR #131, đã vào main ở bc59c36); commit chứa handoff này
author: Claude Code (Opus)
---

# Handoff 2027-01-02-03: tra code bằng đồ thị (Graphify)

## 1. Mục tiêu phiên
Theo yêu cầu của chủ dự án: chọn công cụ giúp agent tra code ít tốn token hơn, cài vào dự án, soạn chỉ dẫn và luật.

## 2. Đã làm
- So Graphify với SpannerCG. Chọn Graphify, chỉ dùng phần đọc code, không gọi model. SpannerCG cần Spanner trả phí hoặc máy 16 GB RAM.
- Thêm `.Agent/scripts/codegraph.py` (lối vào duy nhất), luật `.Agent/rules/code-graph.md`, `.graphifyignore`; thêm dòng chỉ dẫn vào
  `AGENTS.md` và `.Agent/agents/explorer.md` (`5cdba92`, PR #131).
- Cập nhật `main` ở bản checkout chính lên `bc59c36`.

## 3. Kiểm tra và số đo
| Việc kiểm | Kết quả | File kết quả |
|---|---|---|
| File có gọi hàm, so với cây cú pháp, 820 hàm trong `be/` | Tìm đủ 97,6%, đúng 99,3% | `.Agent/rules/code-graph.md` |
| File có dùng lớp, 82 lớp | `callers` 53%; mọi loại quan hệ 99,5%, nên với lớp phải dùng `affected` | như trên |
| Lượng chữ trả về, 20 tên | Trung vị bằng 48% của `grep "tên("`, 26% của `grep -w` | như trên |
| CI của PR #131 | `backend-tests`, `secrets`, `commit-rules` xanh | — |
| Chạy lại trên `main` sau merge: `codegraph.py callers chunk_document` | Chạy được, 36 giây do phải dựng đồ thị lần đầu | — |

Chưa đo: token của cả một phiên làm việc thật. `codegraph.py` chưa có test tự động.

## 4. Rà soát issue
Phiên này không làm việc trên issue nào và không comment lên GitHub.

| ID | Hành động | Ghi chú |
|---|---|---|
| #16, #19, #20, #22, #23 | đã đóng từ handoff trước | Phiên khác đóng |
| #1, #5, #9, #10, #84, #92, #96, #101, #117, #120 | carried | Việc của phiên `crawl` và `parser` |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012; phiên `kien-truc` |
| #105, #106, #107 | carried | Biểu mẫu, spec 011; chờ chủ dự án quyết |
| #102, #103, #113 | carried | Chờ chủ dự án chọn phương án; #113 là việc Dependabot |
| #11, #14, #15, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Không đụng tới; các mục quá hạn giữ đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 01/01 và 02/01)
- Dùng Graphify cho việc tra code của agent, theo luật `.Agent/rules/code-graph.md`.

## 6. Việc tiếp theo
1. Các phiên có worktree: xong việc dở thì `python .Agent/scripts/wt.py sync <tên>` để nhận script và luật.
2. Khoảng 09/01: xem các phiên dùng có lợi không, rồi quyết giữ hay gỡ. Cách gỡ ở cuối `.Agent/rules/code-graph.md`.

## 7. Phiên sau cần biết
- Phiên mở từ trước chưa tìm thấy `rg` cho tới khi khởi động lại IDE. Cần có `graphify` 0.9.139 và `rg` trên máy; thiếu thì dùng grep.
- Gemini chạy qua `dispatch.py` chưa dùng được `codegraph.py`: `agy_gate.py` chưa cho phép lệnh này, cố ý để vậy tới khi xem lại.
- Kết quả rỗng không có nghĩa là không ai dùng: kiểm lại bằng grep trước khi xóa.
- T069 mà handoff trước để chờ đã xong, chủ dự án chọn model cho lượt kiểm (handoff 2026-12-28-04).
