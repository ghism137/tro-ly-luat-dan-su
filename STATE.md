# STATE: trạng thái hiện tại

> Nhiều phiên chạy song song, mỗi phiên một vai trò. File này có phần **chung** và **một khối riêng cho mỗi phiên**.
>
> 1. **Đầu phiên:** tìm khối ứng với vai trò được giao. Việc dở dang, nhật ký, handoff của mình chỉ lấy từ khối đó.
>    Khối khác là việc của phiên khác: đọc để biết, không làm tiếp, không nhận là của mình.
> 2. **Khi ghi:** chỉ sửa khối của mình và các dòng mang mã phiên mình ở "Cần chủ dự án quyết". Không sửa, không xóa khối khác.
> 3. **Chưa rõ vai trò, hoặc chưa có khối:** hỏi chủ dự án, rồi thêm khối mới theo mẫu ở skill `handoff` bước 4.
> 4. **Bản nào mới nhất:** khối của mình ở worktree của mình; khối của phiên khác ở `git show origin/main:STATE.md`
>    (chạy `git fetch` trước) hoặc trên nhánh ghi trong khối đó.

## Tình hình chung

- **Pha:** chuẩn bị dữ liệu và viết bộ xử lý cho spec 002; spec 001, 002 còn Draft, chưa văn bản nào qua đủ B1–B5 (#1).
- **Rủi ro chính:** 23 trong 43 file lao động là scan, phải OCR (#22); một số `status` phải đổi theo ngày từ 05/01/2027 mà chưa có gì tự
  nhắc.

## Các phiên

| Mã phiên | Vai trò | Được ghi | Không làm |
|---|---|---|---|
| `crawl` | Tìm nguồn, tải văn bản, giữ danh mục; xử lý dữ liệu; đề xuất cho spec dữ liệu (001, 009, phần dữ liệu của 002) | `Data/danh_muc/`, `Data/nhap/`, `Data/xu_ly/kiem_cheo/`, file 4 trên Drive | Code parser, chunking; dòng HN, DD của người khác |
| `parser` | Bộ đọc file, tách cấu trúc, chia chunk (spec 002) | Nhánh `ide/fix-spec-parser-ld`, `Data/xu_ly/thu_nghiem/` | Sửa `Data/nhap/`; sửa danh mục khi chủ dự án chưa đồng ý |
| `kien-truc` | Bàn kiến trúc, spec; soạn đề xuất cho chủ dự án | Chỉ sửa spec khi chủ dự án yêu cầu | Code, crawl |
| `kiem-pr` | Review PR, commit, nhánh; soạn issue khi được phép | Không ghi vào repo | Sửa code, merge |
| `dieu-phoi` | Trả lời câu hỏi chung, chỉ việc nào vào phiên nào | Khối của mình, handoff; luật trong `.Agent/rules/` khi chủ dự án yêu cầu | Việc dữ liệu, code, spec tính năng |

<!-- phien:crawl:begin -->
### Phiên `crawl`

**Cập nhật:** 2026-12-28 · **Nhánh:** `ide/chore-handoff-1228` · **Handoff:** [2026-12-28-02](docs/handoffs/2026-12-28-02-crawl-legacy-data-move.md)

- **Đang dở:** kiểm chéo CH, án lệ, bản án, giải đáp. Sonnet xong; Gemini còn 156 dòng, chờ lệnh của chủ dự án.
- **Tiếp theo:** kiểm dạng 37 PDF mới bằng model; #101 trước lượt Gemini; chủ dự án tải tay LD-02, 07, 27, 33, 36, 38, 44, 118 và GD-01-2018.
- **Chờ người khác:** người phụ trách HN, DD kiểm danh mục mảng mình rồi tải theo file 4; số hiệu HN, DD chưa kiểm xong.

Nhật ký:
- 28/12: chuyển 87 file toàn văn và 34 biểu mẫu từ kho cũ sang `Data/`, xóa `Data_Raw_n_Processing/`; 121 dòng LD đã tải đều có file (#10).
- 25/12: ngoại lệ link `http` cho GD-01-2018 (spec 001 FR-003); PR #99, #100 đã vào `main`, đóng #94.
- 25/12: làm #92, #94 (PR #99): danh sách nguồn dùng chung, siết nhãn `dung`, đổi link chuyển hướng ra địa chỉ thật.
- 25/12: thêm LD-30b, LD-73b (#85); đóng #3, #4, #6, #7, #8, #18, #30, #85, #86; mở #97 (xử lý thời gian), #98 (sửa spec truy xuất).
- 25/12: chia `STATE.md` theo phiên.
<!-- phien:crawl:end -->

<!-- phien:parser:begin -->
### Phiên `parser`

**Cập nhật:** 2026-12-30 · **Nhánh:** `ide/fix-parser-luat-moi` · **Handoff:** [2026-12-30-01](docs/handoffs/2026-12-30-01-parser-new-rules.md)

- **Đang dở:** T073, T075, T076, T077, T078 viết và kiểm xong, đã ghép `main` sau PR #121, #122, #123; PR #125 chờ chủ dự án merge. B3 chưa chạy bằng model thật.
- **Tiếp theo:** nhánh vào `main` rồi mở nhánh mới viết T079 → T080 → T084 → T085 theo spec sửa ở PR #123: báo kế hoạch dùng model và chờ duyệt. Đề nghị T024 chạy sau T085, vì LD-15b có câu áp dụng trở về trước (T084), còn LD-15b, LD-31 hướng dẫn luật đã sửa (T085); chờ chủ dự án chốt.
- **Chờ người khác:** người lập đáp án T074; phiên `crawl` kiểm dạng 5 PDF của lô T024 (LD-15b, LD-24b, LD-31, LD-111 và phụ lục), thiếu thì B1 dừng.

Nhật ký:
- 30/12: đọc PR #121 đến #123, ghép `main`, đổi kế hoạch. Hai trong năm câu ở handoff đã có lời giải trong spec; còn ba câu.
- 30/12: xong code năm task của spec sửa ở PR #119, mỗi task có model khác kiểm; 1460 test qua; 12 văn bản mẫu vẫn duyệt được như trước; có 32 ca hồi quy cho lượt chạy cả kho.
- 29/12: chủ dự án chốt giữ văn bản hết hiệu lực trong kho vector, lọc theo ngày (như spec 012 FR-004); duyệt 6 lượt model cho ba điểm: điểm 1, 3 Sonnet 5.6 high viết, Hydrogen high kiểm; điểm 2 Hydrogen high viết, Sonnet 5.6 medium kiểm.
- 29/12: Gemini kiểm lượt hai T070 đến T072, thêm 11 ca, không thấy lỗi.
- 29/12: Gemini kiểm T070 đến T072, 24 ca, tìm 1 lỗi, đã sửa; 1191 test qua; push và mở PR. Chủ dự án đồng ý sửa ba điểm từ review spec 001, 002.
<!-- phien:parser:end -->

<!-- phien:kien-truc:begin -->
### Phiên `kien-truc`

**Cập nhật:** 2026-12-30 · **Nhánh:** `ide/fix-spec-sau-van-de` · **Handoff:** [2026-12-30-03](docs/handoffs/2026-12-30-03-spec-fixes-after-parser-review.md)

- **Đang dở:** PR #126 (sửa spec 001, 002) chờ chủ dự án xem và merge.
- **Tiếp theo:** sửa spec theo góp ý trên PR; #95 khi chủ dự án chốt.
- **Giao phiên khác:** `parser` xem handoff mục 6A (T091 ngay; T079, T080, T084, T085, T090 sau khi merge #126; T024 sau cùng); `crawl` xem [handoff 2026-12-30-02](docs/handoffs/2026-12-30-02-validity-time-axis-spec.md) mục 6B (kiểm dạng 5 PDF, sáu file ở `Data/nhap/Temp/`, DD-17).

Nhật ký:
- 30/12: chốt sáu điểm phiên `parser` nêu vào spec 001, 002, mở PR #126: T024 chạy sau T085 và T090, thêm T091 chạy nháp B3.
- 30/12: chép bốn quyết định 20/12 vào spec 004, 005, 007, 010 (PR #124); đóng #16, #19, #20, #22, #23.
- 30/12: constitution 1.4.0: từ 01/03/2027, hai văn bản cùng cơ quan thì xét quy định cụ thể hơn trước, rồi mới tới văn bản sau.
- 30/12: thống nhất trục thời gian và hiệu lực ở spec 001, 002, 004, 007, 012; mở PR #123 (#97, #120).
- 29/12: spec 009: OCR văn bản luật làm từ bước 1, có phép thử chọn công cụ (PR #122, #22); spec 002 R5: giữ `pypdf` (PR #121, #96).
<!-- phien:kien-truc:end -->

<!-- phien:kiem-pr:begin -->
### Phiên `kiem-pr`

**Cập nhật:** 2026-12-24 · **Nhánh:** không có · **Handoff:** chưa có

- **Đang dở:** không có PR nào chờ review.
- **Tiếp theo:** review PR của `ide/fix-spec-parser-ld` khi được mở.

Nhật ký:
- 24/12: review ba PR đang mở; tạo issue #92, #93, #94 từ kết quả review.
<!-- phien:kiem-pr:end -->

<!-- phien:dieu-phoi:begin -->
### Phiên `dieu-phoi`

**Cập nhật:** 2026-12-28 · **Nhánh:** `ide/chore-handoff-1228b` · **Handoff:** [2026-12-28-03](docs/handoffs/2026-12-28-03-dieu-phoi-model-plan-rule.md)

- **Đang dở:** không có việc đang giữ.
- **Tiếp theo:** theo dõi lượt kiểm T069 của phiên `parser` có được duyệt trước khi chạy không.

Nhật ký:
- 28/12: luật R-duyệt-model vào `main` (PR #114): báo model, số lượng, effort và chờ duyệt trước mọi lần gọi model.
- 28/12: mở phiên `dieu-phoi`; giao vai `crawl` cho phiên mới.
<!-- phien:dieu-phoi:end -->

## Cần chủ dự án quyết

| Phiên | Issue | Câu hỏi |
|---|---|---|
| `crawl` | — | Quyết 42 mục trong `Data/xu_ly/danh_sach_xung_dot.html` |
| `crawl` | #92, #94 | Dùng kết quả tra cũ của Claude làm lượt thứ hai cho 39 dòng lao động P0, P1 (hiện hai lượt đều là Gemini) không? |
| `crawl` | — | LD-43: vai trò "Hướng dẫn" không khớp tình trạng hiệu lực, sửa cột nào? |
| `crawl` | #5, #9, #10 | Cho phép ghi tiến triển ngày 28/12 vào ba issue này? |
| `parser` | PR #125 (T073, T075–T078) | Xem và merge (chỉ chủ dự án merge); xác nhận một ca thử T073 đã đổi kỳ vọng |
| `parser` | T076, T078 | Còn ba câu ở [handoff 2026-12-30-01](docs/handoffs/2026-12-30-01-parser-new-rules.md) mục 5: bản lưu trang nguồn bị xóa; "có hiệu lực đến hết ngày …" cho cả văn bản; câu tự hết hiệu lực trong VBHN |
| `parser` | T024 | Chạy lô thử sau T085, thay vì không chờ như handoff 2026-12-30-02? |
| `parser` | T085, spec 002 FR-041 | Văn bản chỉ ghi hướng dẫn "một số điều" của luật, không nêu Điều nào, thì cả văn bản có thành chờ xác nhận không? |
| `parser` | #117 | Chốt năm điểm còn lại (4, 6, 7, 8, 9) |
| `dieu-phoi` | T069 | Duyệt kế hoạch dùng model của phiên `parser` cho lượt kiểm tự duyệt, trước khi chạy |
| `kien-truc` | PR #126 | Xem và merge (chỉ chủ dự án merge); phiên `parser` chờ PR này để viết T079, T080, T084, T085, T090 |
| `kien-truc` | T074, T083, T086 | Ai lập đáp án? Người này không xem kết quả của máy, và không duyệt B5 của cùng văn bản |
| `kien-truc` | Spec 004, 012 | Ai có chuyên môn pháp lý duyệt bảng loại việc (012 data-model §14) và bảng ưu tiên (004 FR-007)? |
| `kien-truc` | Spec 012 | Phiên nào viết code truy xuất (T081, T082, T087–T089)? |
| `kien-truc` | Spec 001, 002, 011, 012 | Đọc và đổi dòng `Status` nếu duyệt; 001, 002 có sửa thêm sau lần nói duyệt 25/12. Có thêm luật "spec chưa Approved thì agent không viết code" không? |
| `kien-truc` | #105–#107 | Sửa code biểu mẫu ngay, hay để tới khi bật `FORMS_ENABLED` hoặc bắt đầu spec 011? |
| `kien-truc` | #95 | Xử lý thông tư, nghị định đứng trước luật ra sao |
| `kien-truc` | #87 | Che PII: hệ thống riêng hay nằm trong luồng tài liệu? |
| chung | #24 | Xử lý 606 file đã xóa chưa commit ở thư mục cha thế nào? |
| chung | #32 | Còn dùng AI Studio không? Không thì đóng `not planned` |
| chung | #11, #14, #15, #25, #27–#29, #35–#39, #68 | Quá hạn giữ: đồng ý xử lý theo đề xuất ở handoff 2026-12-24-01 mục 4? |
| chung | #88 | Tạo tài khoản GitHub riêng cho agent (chỉ chủ dự án làm được) |
| chung | — | Vai trò thành viên (`docs/plan.md` mục 10, `Data/danh_muc/members.csv`, trường `Owner` trên Project #5) |

<!-- status:begin -->
## Số liệu kỹ thuật (tự sinh 2026-12-30 18:02, `python .Agent/scripts/status.py --write`)

**Sức khỏe:** CI main xanh · 37 issue mở · P0 mở 8 · chờ quyết 13 · quá hạn 0 · 1 PR mở · 17 worktree trên máy này

### Mục đang mở

| Nhánh | Worktree | Đang giữ | Job xong | So với main | PR | CI | tasks.md |
|---|---|---|---|---|---|---|---|
| `ide/chore-duyet-model` | chore-duyet-model | — | 0/0 | +0 / −106 | — | — | — |
| `ide/chore-handoff-1224` | chore-handoff-1224 | — | 0/0 | +0 / −312 | — | — | — |
| `ide/chore-handoff-1225` | chore-handoff-1225 | — | 0/0 | +0 / −296 | — | — | — |
| `ide/chore-handoff-1228` | chore-handoff-1228 | — | 0/0 | +0 / −108 | — | — | — |
| `ide/chore-handoff-1228b` | chore-handoff-1228b | — | 0/0 | +0 / −104 | — | — | — |
| `ide/chore-handoff-crawl` | chore-handoff-crawl | — | 0/0 | +0 / −81 | — | — | — |
| `ide/chore-handoff-kiem-pr` | chore-handoff-kiem-pr | — | 0/0 | +0 / −81 | — | — | — |
| `ide/fix-b1-nhan-lai` | fix-b1-nhan-lai | — | 0/0 | +0 / −82 | — | — | — |
| `ide/fix-parser-luat-moi` | fix-parser-luat-moi | — | 0/0 | +0 / −6 | — | — | — |
| `ide/fix-spec-001-002-review` | fix-spec-001-002-review | — | 0/0 | +0 / −60 | — | — | — |
| `ide/fix-spec-009-ocr` | fix-spec-009-ocr | — | 0/0 | +0 / −57 | — | — | — |
| `ide/fix-spec-parser-ld` | fix-spec-parser-ld | — | 0/0 | +0 / −111 | — | — | — |
| `ide/fix-spec-quyet-dinh-2012` | fix-spec-quyet-dinh-2012 | — | 0/0 | +0 / −34 | — | — | — |
| `ide/fix-spec-r5-pdf` | fix-spec-r5-pdf | — | 0/0 | +0 / −57 | — | — | — |
| `ide/fix-spec-sau-van-de` | fix-spec-sau-van-de | — | 5/72 | +2 / −0 | [#126](https://github.com/ghism137/tro-ly-luat-dan-su/pull/126) | xanh | [002-ingestion-v2](https://github.com/ghism137/tro-ly-luat-dan-su/blob/ide/fix-spec-sau-van-de/specs/002-ingestion-v2/tasks.md) |
| `ide/fix-spec-truc-thoi-gian` | fix-spec-truc-thoi-gian | — | 0/0 | +0 / −47 | — | — | — |
| `ide/fix-sua-doi-ngung-trich` | fix-sua-doi-ngung-trich | — | 0/0 | +0 / −66 | — | — | — |

### Agent đang giữ việc

| Agent | Loại | Job | Trạng thái | Nhánh |
|---|---|---|---|---|
| gemini | code | T076 | review | `ide/fix-spec-sau-van-de` |
| gemini | code | T077 | review | `ide/fix-spec-sau-van-de` |
| gemini | search | T044 | review | `ide/fix-spec-sau-van-de` |
| opus | code | T010 | review | `ide/fix-spec-sau-van-de` |
| opus | code | T012 | review | `ide/fix-spec-sau-van-de` |
| opus | test | T059 | chạy | `ide/fix-spec-sau-van-de` |
| opus | think | T058 | chạy | `ide/fix-spec-sau-van-de` |
| sonnet | code | T001 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T004 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T006 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T007 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T011 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T013 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T014 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T016 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T017 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T018 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T019 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T020 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T021 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T022 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T023 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T025 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T032 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T033 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T034 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T038 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T041 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T057 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T060 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T064 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T065 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T066 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T067 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T068 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T069 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T070 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T071 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T072 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T073 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T075 | review | `ide/fix-spec-sau-van-de` |
| sonnet | code | T078 | review | `ide/fix-spec-sau-van-de` |

### Cảnh báo

- `ide/chore-duyet-model` lệch main 106 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-1224` lệch main 312 commit, commit cuối 5 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-1225` lệch main 296 commit, commit cuối 5 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-1228` lệch main 108 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-1228b` lệch main 104 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-crawl` lệch main 81 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/chore-handoff-kiem-pr` lệch main 81 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/fix-b1-nhan-lai` lệch main 82 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-001-002-review` lệch main 60 commit, commit cuối 1 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-009-ocr` lệch main 57 commit, commit cuối 0 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-parser-ld` lệch main 111 commit, commit cuối 2 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-quyet-dinh-2012` lệch main 34 commit, commit cuối 0 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-r5-pdf` lệch main 57 commit, commit cuối 0 ngày trước: chạy `wt.py sync`
- `ide/fix-spec-truc-thoi-gian` lệch main 47 commit, commit cuối 0 ngày trước: chạy `wt.py sync`
- `ide/fix-sua-doi-ngung-trich` lệch main 66 commit, commit cuối 1 ngày trước: chạy `wt.py sync`
<!-- status:end -->

## Đi sâu

| Muốn biết | Đọc |
|---|---|
| Đã làm gì, vì sao, theo thứ tự | Handoff mới nhất của từng phiên: xem khối phiên. Trước khi chia phiên: [12-24-02](docs/handoffs/2026-12-24-02-status-rules-crawl-prep.md) · [12-24-01](docs/handoffs/2026-12-24-01-ld-source-links.md) · [12-23-01](docs/handoffs/2026-12-23-01-official-sources-owner-merge.md) · [12-22-03](docs/handoffs/2026-12-22-03-catalog-crawl-handoff.md) · [12-22-02](docs/handoffs/2026-12-22-02-t045-catalog-review.md) · [12-22-01](docs/handoffs/2026-12-22-01-repo-guard-history.md) · [12-21-02](docs/handoffs/2026-12-21-02-agy-dispatch-data-audit.md) · [12-21-01](docs/handoffs/2026-12-21-01-manual-intake.md) · [06](docs/handoffs/2026-12-20-06-worktree-jobs.md) · [05](docs/handoffs/2026-12-20-05-system-decisions.md) · [04](docs/handoffs/2026-12-20-04-migrate-issues.md) · [03](docs/handoffs/2026-12-20-03-github-issues.md) · [02](docs/handoffs/2026-12-20-02-fresh-identity-data-audit.md) · [toàn bộ chuỗi](docs/handoffs/) |
| Vấn đề, nợ kỹ thuật | [GitHub Issues](https://github.com/ghism137/tro-ly-luat-dan-su/issues), board [Project #5](https://github.com/users/ghism137/projects/5); mã ISS cũ: [docs/issues.md](docs/issues.md) |
| Hướng đi, ngân sách, lộ trình | [docs/plan.md](docs/plan.md) |
| Chuẩn dữ liệu, quy trình nhập | [spec 001](specs/001-data-contract/spec.md) + [contracts](specs/001-data-contract/contracts/) · [spec 002](specs/002-ingestion-v2/spec.md) · truy xuất: [spec 012](specs/012-retrieval-v2/spec.md) · danh mục tải: `Data/danh_muc/catalog.csv` + nhật ký `Data/danh_muc/LOG.md` (ngoài repo; bản chia sẻ trên Drive dùng chung) · giao việc Antigravity: [dispatch-plan](specs/002-ingestion-v2/notes/dispatch-plan.md) |
| Nguyên tắc | [constitution](.specify/memory/constitution.md) (v1.4.0) |
| Job của một mục, ai làm | `specs/NNN-*/tasks.md` trên nhánh mục (link ở bảng "Mục đang mở") |
| Cách làm việc | [jobs](.Agent/rules/jobs.md) · [nhánh, CI](.Agent/rules/branching.md) · [phân vai model](.Agent/rules/model-routing.md) · review PR: [skill review-pr](.Agent/skills/review-pr/SKILL.md) |
| Lịch sử CI, PR | [Actions](https://github.com/ghism137/tro-ly-luat-dan-su/actions) · [PR](https://github.com/ghism137/tro-ly-luat-dan-su/pulls) |

## Chi tiết cho agent

| Thành phần | Trạng thái |
|---|---|
| Feature spec-kit đang chọn | `specs/002-ingestion-v2` (đã merge; T044, T045 xong, thẻ ở `.handoff/002-ingestion-v2/cards/` của bản checkout chính) |
| Lịch sử git | `main` gộp thành commit gốc `fbdb887` (22/12); clone cũ: `git fetch && git reset --hard origin/main`. Bảo vệ: ruleset `main-guard` + branch protection; chỉ chủ dự án merge (tự tích ô bypass hoặc tự chạy `--admin`), agent không merge |
| Nhánh `ais/*` chờ thu hoạch | Không |
| Python | 3.14 mặc định, có 3.12; chưa có venv dự án (#25). Test offline: như CI, `uv run --with-requirements` |
| Node / npm | 22.22 / 10.9; CI chưa kiểm `fe/` (đã build tay OK với vite 8.4.5) |
| Docker / Qdrant | Docker cài, daemon tắt; `docker-compose.yml` ghim Qdrant v1.19.1 (chưa chạy thật); chưa có index trên máy |
| `be/.env` | Chưa tạo |
| GPU | Máy dev không có; dùng VM GPU trên GCP (#35) |
| Dữ liệu | **Ngoài repo**, thư mục `Data/` cạnh repo (#17, `be/data_paths.py`, biến `DATA_ROOT`). `danh_muc/`: `catalog.csv` 273 dòng, `an_le.csv` 65, `giai_dap.csv` 15, `ban_an.csv` 24, `members.csv`, `LOG.md`. `nhap/` chia `quy_pham/` (`LD/`, `HN/`, `DD/`, `CH/`), `an_le/`, `giai_dap/`, `ban_an/`, tên file `{id}.*`; đã có file của 122 mã LD (LD-02 còn cần docx, LD-07 mới có HTML), HN-30, HN-44, CH-41 và AL-04-2016. Còn `xu_ly/` (bộ thử parser và chunk ở `xu_ly/thu_nghiem/`), `van_ban/` (trống), `bieu_mau/`. Kho cũ `Data_Raw_n_Processing/` đã chuyển và xóa ngày 28/12. Chuẩn crawl (file 4, bản 2.5) và danh mục chia sẻ qua Drive; sửa trên máy rồi chạy `Data/dong_bo.py` |
| Antigravity CLI | `agy` (`~/.gemini/bin/agy.exe`), giao việc qua `.Agent/scripts/dispatch.py`; chỉ model Gemini; `agy usage` xem quota |
| Công cụ agent | spec-kit 1.5.2.dev0, gh đã đăng nhập; `.claude`/`.agents` là junction → `.Agent`; hook: `core.hooksPath=.Agent/hooks` (`commit-msg` trailer, `pre-commit` chặn commit trên main) |
