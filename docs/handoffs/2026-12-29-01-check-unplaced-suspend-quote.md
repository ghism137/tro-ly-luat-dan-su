---
id: 2026-12-29-01
prev: 2026-12-28-05-amend-suspend-long-quote.md
phien: parser
branch: ide/fix-sua-doi-ngung-trich (worktree .worktrees/fix-sua-doi-ngung-trich)
spec: 001-data-contract, 002-ingestion-v2
commits: d39adca..commit chứa handoff này | push và mở PR ngay sau handoff này
author: Claude Code (Opus điều phối, Gemini kiểm thử)
---

# Handoff 2026-12-29-01: kiểm thử độc lập T070 đến T072, đưa nhánh lên PR

## 1. Mục tiêu phiên
Kiểm thử độc lập T070 đến T072, sửa lỗi tìm được, push nhánh và mở PR.

## 2. Đã làm
- Gemini Hydrogen high viết 24 ca từ spec (`d39adca`). Lượt chạy mất mạng sau 10 phút, trước khi commit và viết báo cáo; điều phối viên chạy lại test và commit.
- Sửa 1 lỗi Gemini tìm ra (`de07be2`): số hiệu viết `D` thay cho `Đ` (`ND-CP`, `QD-`, `NQ-HDTP`) không được nhận, trái research R7. Lỗi có từ trước T072.
- Đối chiếu bản review spec 001, 002 của phiên `kien-truc` với code và 12 văn bản mẫu; kết quả ở mục 5 và 7.

## 3. Kiểm tra và số đo
| Lệnh / việc kiểm | Kết quả | File kết quả |
|---|---|---|
| Đủ bộ test trong `be/`, cài như CI, Python 3.14 và 3.12, trên code của `de07be2` | 1191 test qua, bỏ qua 2 | — |
| So mẫu nhận số hiệu cũ và mới trên 104 file của lượt thử 12 văn bản | Không khác | — |
| Tìm câu "hết hiệu lực", "bãi bỏ", "thay thế" có số hiệu trong 10 văn bản mẫu | 4 văn bản có câu mà không có quan hệ; B4 vẫn cho duyệt | — |

Chưa kiểm:
- Chưa chạy lại B1 đến B5 trên 12 văn bản sau `de07be2`.
- Lượt Gemini thứ hai cho T070 đến T072 (chủ dự án duyệt 29/12) chạy sau khi push; có lỗi thì sửa ở commit sau.
- B3 chưa chạy bằng model thật.

## 4. Rà soát issue
| ID | Hành động | Ghi chú |
|---|---|---|
| #117 | touched | Chủ dự án đồng ý hướng sửa điểm 2, 3; chờ ghi vào spec. Chưa comment lên issue |
| #1 | carried | Dữ liệu thật chờ T024 |
| #103 | carried | Đã đề xuất phương án A + C, chờ chủ dự án chọn |
| #5, #9, #10, #22, #84, #92, #96, #101 | carried | Không đụng tới |
| #93, #95, #97, #98 | carried | Truy xuất, spec 012; chờ chủ dự án quyết |
| #102, #105, #106, #107, #113 | carried | Việc của phiên khác |
| #11, #14, #15, #16, #19, #20, #23, #24, #25, #27, #28, #29, #32, #35, #36, #37, #38, #39, #68, #87, #88 | carried | Các mục quá hạn đã nằm ở bảng "Cần chủ dự án quyết" |

## 5. Quyết định mới (chủ dự án, 29/12)
- Sửa ba điểm từ review của phiên `kien-truc`. Phiên `kien-truc` ghi spec sau khi nhánh này được push; phiên `parser` viết code:
  1. Văn bản có câu làm văn bản khác hết hiệu lực (kể cả cụm "hết hiệu lực") mà thiếu quan hệ thì B4 chặn duyệt.
  2. Khử trùng giữa hai văn bản chỉ còn áp cho văn bản gốc với VBHN của nó, và các VBHN của cùng văn bản gốc. Sửa cả FR-007 và SC-001.
  3. Khoản chỉ có nội dung sửa luật khác, và mọi luật nó sửa đã hết hiệu lực toàn bộ, thì hết hiệu lực theo; báo cáo liệt kê các Khoản này.
- Code và kiểm thử chéo model: Sonnet viết thì Hydrogen high kiểm, Hydrogen high viết thì Sonnet kiểm. Kế hoạch cụ thể vẫn phải được duyệt trước khi chạy.

## 6. Việc tiếp theo
1. Đọc kết quả lượt Gemini thứ hai cho T070 đến T072.
2. Khi spec có ba điểm ở mục 5: viết code theo kế hoạch model đã duyệt. Điểm 1 xong trước T024.
3. T024: gửi kế hoạch dùng model cho B3 và chờ duyệt — bắt đầu từ `specs/002-ingestion-v2/quickstart.md` mục 4.
4. Soạn đề xuất lưu tình trạng ngưng hiệu lực (spec 001, 002, 012).

## 7. Phiên sau cần biết
- Chủ dự án hỏi có nên bỏ văn bản đã hết hiệu lực khỏi kho vector không; **chưa chốt**. Hiện spec 012 FR-004 giữ và lọc theo `as_of`.
- Bốn lựa chọn thêm ở mục 5 của handoff 2026-12-28-05 vẫn chờ chủ dự án xem lại.
- **Còn chặn T024:** `kiem_dang_file.csv` trống `model_ket_qua` ở 5 PDF của lô; việc của phiên `crawl`.
- Mục 7 của handoff 2026-12-28-05 vẫn như cũ.
