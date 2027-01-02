---
description: "Tasks cho 002-ingestion-v2"
---

# Tasks: Ingestion v2 — quy trình nhập văn bản tải tay, hiệu lực, chunk có ngữ cảnh

**Input**: `specs/002-ingestion-v2/` (plan.md, spec.md, research.md, data-model.md, contracts/, quickstart.md)

**Tests**: bắt buộc (constitution VII: test offline xanh trước khi merge). Mỗi task code viết test của chính nó trong file
test ghi ở task; test chạy được bằng lệnh của CI (`.github/workflows/ci.yml`), không mạng, không Qdrant, không model.

**Organization**: theo user story của spec.md: US0 (nhập dữ liệu, P1), US1 (hiệu lực, P1), US2 (trích dẫn, P1),
US3 (chunk sạch, P2), US4 (`contract_types`, P2), US5 (án lệ, P2).

**Đã chuyển** (2026-12-26, chủ dự án duyệt): T026–T031, T035, T036, T039, T050, T061 sang `specs/012-retrieval-v2/tasks.md`, cùng số. Không dùng lại các số này và T062, T063.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: chạy song song được (khác file, không chờ task chưa xong)
- **[Story]**: US0–US4
- **[role@agent] [state]**: điều phối viên thêm khi giao, ví dụ `[code@sonnet] [chạy]`; trạng thái `giao`, `chạy`,
  `review`, `kẹt`; xong = `[X]`. Xem `.Agent/rules/jobs.md`
- Đường dẫn tính từ gốc repo. Mọi file code mới dưới 300 dòng (AGENTS.md). Code chạy được trên Python 3.12 (research R16).

---

## Phase 1: Setup

- [ ] T001 [code@sonnet] [review] Thêm `jsonschema` (kèm `referencing`) và `pypdf` vào `be/requirements.txt`, ghim phiên bản theo quy ước ghi ở đầu file (bản đã phát hành ≥ 2 tuần); kiểm bước lọc requirements trong `.github/workflows/ci.yml` không loại hai gói này (research R5, R8)
- [ ] T002 [P] Kiểm `.gitignore` chặn `/danh_muc/`, `/nhap/`, `/xu_ly/`, `/van_ban/`, `/bieu_mau/` (dữ liệu nằm ngoài repo, research R10) và không có file nào của các thư mục đó trong `git ls-files`; thêm vào `be/tests/test_intake_common.py` một test báo lỗi khi `git ls-files danh_muc nhap xu_ly van_ban bieu_mau DATA_v2` khác rỗng (bỏ qua khi không có git)
- [ ] T003 [P] Tạo gói `be/intake/__init__.py` và `be/intake/paths.py`: thư mục dữ liệu lấy từ `catalog_dir()`, `inbox_dir()`, `work_dir()`, `docs_dir()` của `be/data_paths.py` (đã có; không có thư mục thì lỗi rõ ràng qua `require_dir`), hàm trả đường dẫn `nhap/{nhom}/{id}.*`, `xu_ly/{id}`, `{domain}/{doc_type}/`; test trong `be/tests/test_intake_common.py`
- [ ] T044 [P] [search@gemini] [review] Đánh giá 375 file lao động tải đợt trước trong `Data/Data_Raw_n_Processing/data/raw/`: xác định văn bản, tình trạng hiệu lực, chất lượng; điền `dung`/`bo` vào `Data/Data_Raw_n_Processing/danh_gia_raw.csv` (lỗi thời, bị thay thế, trùng, không đạt chất lượng → `bo`). Gemini Flash trên Antigravity, chỉ đọc file, không sửa repo nên không cần worktree con. Lời giao việc và bước sau: `notes/raw-audit.md`. Kẹt 2026-12-21: hết quota 5 giờ Gemini; đã có phân loại 375 file và bảng hiệu lực 88 văn bản, còn áp hiệu lực + kiểm mẫu (handoff 2026-12-21-02). 22/12: áp quyết định giữ văn bản hết hiệu lực (167 `dung`, 208 `bo`), thêm 5 văn bản vào catalog (LD-21b, LD-105–108), điền 33 link kho cũ (5 link `vbpl.vn` gắn cờ kiểm; `.gov.vn` và `chinhphu.vn` hợp lệ) (`Data/danh_muc/LOG.md`); còn kiểm mẫu và chép file sang `nhap/quy_pham/` **Không làm tiếp** (chủ dự án duyệt 2026-12-29): kho cũ đã chuyển hết và xóa ngày 28/12/2026 (spec 001 User Story 2).
- [X] T045 [P] [search@gemini] Tra cứu mở rộng danh mục lên khoảng 130–180 văn bản còn hiệu lực (LD, HN, DD, dùng chung; 4 phiên song song), ghi đề xuất vào `Data/danh_muc/de_xuat/de_xuat_<MA>.csv` để chủ dự án duyệt; sau đó cập nhật `catalog.csv` và file 4. Lời giao việc: `notes/catalog-research.md`. Tra xong 2026-12-22 (Gemini Hydrogen-medium): 157 đề xuất ở 5 phạm vi, gộp thành `Data/danh_muc/de_xuat/bang_duyet_T045.xlsx` (141 văn bản mới có mã gợi ý, 27 đề xuất sửa dòng, 9 chưa xác minh); đã được duyệt và áp vào `catalog.csv` và file 4 bản 1.6 (handoff 2026-12-22-03)

---

## Phase 2: Foundational (chặn mọi user story)

- [ ] T004 [P] [code@sonnet] [review] Viết `be/tests/fixtures_docx.py`: sinh trong bộ nhớ docx tối thiểu (WordprocessingML qua `zipfile`) có đoạn văn, bảng, chú thích Word (`footnotes.xml` + `w:footnoteReference`), chú thích dạng chữ `[1]` có khối chú thích cuối văn bản; sinh HTML trang nguồn mẫu có dòng `<!-- saved from url=(…)… -->`; dựng cây `Data/` tạm (`danh_muc/`, `nhap/`, `xu_ly/`, `van_ban/`) với `catalog.csv` (UTF-8 có BOM). Không dùng văn bản luật thật
- [X] T005 [P] [code@sonnet] Viết `be/intake/jsonio.py`: ghi JSON/JSONL xác định (`sort_keys`, `ensure_ascii=False`, `\n`, ghi tạm rồi `os.replace`), tính `inputs_sha256` từ danh sách file đầu vào (research R9); test trong `be/tests/test_intake_common.py`
- [ ] T006 [P] [code@sonnet] [review] Viết `be/intake/ids.py`: `official_number` → `doc_id` (khớp `$defs/doc_id` của `specs/001-data-contract/contracts/common.schema.json`), `doc_type` từ đuôi số hiệu theo bảng research R10 (trả `None` cho `QH`/`UBTVQH` để B1 đọc dòng tên loại), dựng `locator` (`đ` → `dd`, `d10a`, `mo-dau`, `plNN`), `relation_id` theo data-model.md §5 bước 3; test trong `be/tests/test_intake_ids.py`
- [ ] T007 [P] [code@sonnet] [review] Viết `be/intake/schemas.py`: nạp mọi `*.schema.json` trong `specs/001-data-contract/contracts/` và `specs/002-ingestion-v2/contracts/` vào một `referencing.Registry` theo `$id`, hàm `validate(schema_name, instance) -> list[str]` (research R8); test trong `be/tests/test_intake_schemas.py`: mọi schema qua `check_schema`, hai khối JSON ví dụ trong `.Agent/skills/intake-b3/SKILL.md` đạt `proposed-meta.schema.json` và `proposed-relation.schema.json`, `proposed-relation` có `relation_id` thì bị từ chối
- [X] T008 [P] [code@sonnet] Viết `be/intake/catalog.py`: đọc `catalog.csv` (cột theo spec 001 FR-009), đổi `download_status` của một dòng mà giữ BOM, thứ tự cột, thứ tự dòng, kiểu xuống dòng; test trong `be/tests/test_intake_catalog.py`
- [X] T009 [P] [code@sonnet] Viết `be/intake/docx_text.py` theo research R3: đọc `word/document.xml` và `word/footnotes.xml` bằng `zipfile` + `xml.etree`, ra chuỗi văn bản NFC giữ thứ tự đoạn, bảng thành bảng Markdown, dấu chú thích `[^n]` tại chỗ, danh sách chú thích `{marker, text}`; nhận cả chú thích dạng chữ; tính lại số tự đánh của Word (`w:numPr`, `lvlText`, `start`/`startOverride` theo `numId`) và chèn vào đầu đoạn; ghi vị trí ảnh, biểu đồ, sơ đồ (FR-033); test trong `be/tests/test_intake_text.py` (dùng T004)
- [ ] T010 [code@opus] [review] Viết gói `be/intake/structure/` (`parse_text` xuất từ `__init__.py`, mỗi file dưới 300 dòng) theo research R2: tách Phần/Chương/Mục/Điều/Khoản/Điểm trên văn bản của T009 (bắt đầu từ các regex trong `be/ingestion/legal_parser.py`), ra cây nút đạt `$defs/node` của `specs/002-ingestion-v2/contracts/structure.schema.json` (ký tự tính trên văn bản đầu vào), gắn chú thích vào nút, đánh dấu `has_table`; kiểm số Điều/Khoản/Điểm tăng liên tục và trả lỗi chặn (FR-008), chỉ cho qua lỗi trùng `code` và `detail` với một mục `accepted_issues` truyền vào; lỗi ảnh theo vị trí (FR-033); hằng `PARSER_VERSION`; test trong `be/tests/test_intake_structure.py` (Điều `10a`, điểm `đ`, phụ lục, số Điều nhảy ngược). Cần T006, T009. Ghi `excluded_ranges` (FR-029) và `provision_roles` (FR-030) theo data-model.md §3; test: mọi ký tự khác khoảng trắng thuộc một nút hoặc một vùng loại, "Hiệu lực của hợp đồng" không mang nhãn. Phần cho văn bản quy phạm xong 25/12.
- [ ] T011 [P] [code@sonnet] [review] Viết `be/ingestion/v2_manifest.py`: đọc `manifest.jsonl` và `relations.jsonl`, kiểm từng dòng theo `document-meta.schema.json` và `relation.schema.json` qua T007, trả văn bản và quan hệ đã qua kiểm, dòng lỗi vào danh sách bị chặn kèm lý do (FR-001); test trong `be/tests/test_ingestion_v2_manifest.py`. Cần T007
- [ ] T012 [code@opus] [review] Viết `be/ingestion/v2_chunker.py` (bản nền): với mỗi văn bản của T011, đọc file (T009), tách cấu trúc (T010), sinh chunk cấp Điều theo data-model.md §6 cho các trường `Chunk v2.chunk_id`, `Chunk v2.content`, `Chunk v2.parent_chunk_id`, `Chunk v2.domain`, `Chunk v2.groups`, `Chunk v2.has_table`, `Chunk v2.content_hash`, `Chunk v2.text_source`, `Chunk v2.parser_version`, chú thích vào `footnotes`; `valid_from`/`valid_to` tạm lấy từ meta; mỗi chunk qua `chunk.schema.json` của spec 001, chunk lỗi làm văn bản bị chặn; CLI `python -m ingestion.v2_chunker [--out]` theo `specs/002-ingestion-v2/contracts/cli.md`; test trong `be/tests/test_ingestion_v2.py`. Cần T009, T010, T011. 25/12: xong theo FR-008, FR-033, FR-034, chạy trên 9 văn bản. Còn hở: ảnh trên trang PDF có chữ chưa được báo.

**Checkpoint**: nền xong; US0 và US1–US4 làm được (US1–US4 test bằng manifest mẫu trong test, chưa cần dữ liệu thật).

---

## Phase 3: User Story 0 - Xử lý một lô văn bản tải tay tới hàng đợi duyệt (P1) 🎯 MVP

**Goal**: thả file vào `nhap/{nhom}/` → B1, B2, (B3 agent), B4 → người duyệt chỉ xem mục bị gắn cờ → B5 ghi manifest.

**Independent Test**: lô 5 văn bản của spec 002 User Story 0 chạy hết B1–B4; báo cáo bắt đúng mọi ca cài sẵn; chạy lại
không nhân đôi (SC-005, SC-006).

- [ ] T013 [P] [US0] [code@sonnet] [review] Viết `be/intake/pdf_text.py` theo research R5: trích chữ bằng `pypdf`, hàm quyết định có lớp chữ (≥ 200 ký tự chữ/trang trung bình và ≥ 1% ký tự có dấu tiếng Việt) tách riêng để test bằng chuỗi; test trong `be/tests/test_intake_pdf.py` (thêm một PDF ASCII nhỏ viết tay trong test để chạy đường `pypdf`). Làm sạch chữ theo R5, trả cả `removed_lines`; test: bỏ đầu trang công báo, nối dòng giữa câu, không nối vào trước `Điều`/`1.`/`a)`, chữ trích ra = chữ giữ lại + dòng đã bỏ. 25/12: thêm tách chú thích chân trang và đặt lại hộp chữ (`be/intake/pdf_footnotes.py`).
- [ ] T014 [P] [US0] [code@sonnet] [review] Viết `be/intake/html_text.py` theo research R6: chữ hiển thị (bỏ `script`/`style`) chuẩn hóa như R7, đọc URL trong `<!-- saved from url=… -->`, đọc nhãn "Tình trạng hiệu lực", "Ngày có hiệu lực", "Ngày hết hiệu lực" theo bảng nhãn của từng `source_site`; test trong `be/tests/test_intake_html.py`
- [X] T015 [P] [US0] [code@sonnet] Viết `be/intake/evidence.py` theo research R7: chuẩn hóa, tìm câu trích trong văn bản đã chuẩn hóa, đọc ngày từ câu (`ngày D tháng M năm YYYY`, `D/M/YYYY`, chọn ngày sau cụm "hiệu lực" khi có nhiều ngày), kiểm số hiệu có trong câu (`Đ`/`D` như nhau); test trong `be/tests/test_intake_evidence.py`
- [ ] T016 [US0] [code@sonnet] [review] Viết `be/intake/b1_receive.py` theo spec 002 FR-012, FR-013 và research R4, R9, R10: khớp `nhap/{nhom}/{id}.*` với dòng danh mục, băm file, đánh dấu bản trùng (`duplicate_of`), chọn file khi nhiều file cùng `doc_id` theo data-model.md §12 (docx có chữ → pdf có chữ → lẫn lộn → scan; mã `duplicate_document`), `.doc` → `.docx` vào `xu_ly/{id}/` bằng `soffice` (không có thì dừng kèm hướng dẫn), PDF theo kết quả kiểm dạng file (T056, FR-013; phải OCR thì dừng cờ `ocr`, chưa có kết quả thì dừng), `doc_id` và `doc_type` (T006; số hiệu QH đọc dòng tên loại), `retrieved_at` từ thời điểm sửa của file văn bản, dừng khi dòng thiếu `source_url`, không dừng khi thiếu bản lưu trang nguồn, `crawler` = `assignee`, chép file đã đặt tên vào `{domain}/{doc_type}/`; ghi `WorkItem` `intake.json` (data-model.md §2) đạt `contracts/intake.schema.json`; không sửa inbox; tìm file cả trong `quy_pham/{LD,HN,DD,CH}/` (FR-012); bỏ hẳn dòng `bo_qua`, chỉ báo file thừa (FR-028); test trong `be/tests/test_intake_b1.py` cho kịch bản 1, 2, 5, 8 của User Story 0. Cần T003–T009, T013, T014
- [ ] T017 [US0] [code@sonnet] [review] Viết `be/intake/b2_extract.py`: ghi `xu_ly/{id}/text.md` (T009 hoặc T013) và `structure.json` (T010) đạt `contracts/structure.schema.json`; trích `official_number`, `issued_date`, `issuer`, `signers` theo data-model.md §3 với `method = file_text` và câu trích (kiểm lại bằng T015 trước khi ghi); lỗi chặn vào `errors`, không dừng (FR-008, FR-033, FR-034); bỏ qua khi `inputs_sha256` không đổi; test trong `be/tests/test_intake_b2.py`. Cần T010, T015, T016
- [ ] T018 [US0] [code@sonnet] [review] Viết `be/intake/b4_check.py` (phần trường): ghép meta từ B1 + B2 + `proposed.meta.json`, kiểm `proposed-meta.schema.json`, kiểm từng câu trích và giá trị (T015), với án lệ kiểm từng `evidence` của `yeu_to_quyet_dinh` có trong mục Khái quát hoặc Nội dung án lệ, đối chiếu văn bản ↔ danh mục và trang nguồn đã lưu nếu có (T014), lấy `status` theo T057, không kết luận được thì từ danh mục với mã `status_unconfirmed`, trừ `chua_xac_dinh` (FR-016), sinh mục hàng đợi với `ReviewQueue.code` và `ReviewQueue.severity` theo bảng data-model.md §4, gồm `structure_error` cho từng mục `errors` của `structure.json`, kiểm `merged_meta` theo `document-meta.schema.json` (trừ `verified_by`, và `provenance.status` khi còn chờ xác nhận); từ chối giá trị chuỗi có khoảng trắng hoặc xuống dòng ở hai đầu (`value != value.strip()` sau NFC); kiểm tên miền của `source_url` (cả trong `provenance`) bằng một hàm dùng chung với T021, đọc danh sách từ một file cấu hình duy nhất (spec 001 FR-003), so `urlsplit(url).hostname` bằng đúng tên miền hoặc kết thúc bằng `"." + tên miền`, không tìm chuỗi con trong URL, chỉ nhận `http` khi tên miền chính thống và dòng danh mục có cờ "KIỂM LINK"; ghi `report.json` đạt `contracts/report.schema.json`; test trong `be/tests/test_intake_b4.py` cho kịch bản 3, 4 của User Story 0, và: văn bản thiếu bản lưu trang nguồn bị chặn duyệt (`status_unconfirmed`) với `source_url` có trong báo cáo; tên miền: loại `http://thuvienphapluat.vn/x`, `https://vbpl.vn.evil.com/x`, `https://vbpl.vn@evil.com/x`, `https://xtapchitoaan.vn/x`, nhận `https://vbpl.vn/x`, `https://congbao.chinhphu.vn/x`, `https://tapchitoaan.vn/x`; `http://toaandaklak.gov.vn/x`: loại khi dòng không có cờ, nhận khi có cờ. Cần T007, T014, T015, T017. Kiểm `effective_exceptions` (locator có trong `structure.json`, ngày khớp câu trích) và mã `signer_missing` (spec 001 FR-030, FR-031)
- [ ] T019 [US0] [code@sonnet] [review] Viết `be/intake/b4_relations.py`: kiểm `proposed.relations.jsonl` theo `proposed-relation.schema.json`, tính `relation_id` (T006), kiểm câu trích chứa số hiệu văn bản kia và luật `effective_from` của spec 002 FR-016, tự ghi `partial = true` khi câu trích chỉ thay, bỏ, bổ sung cụm từ (FR-016), mã `unknown_target`, `partial_repeal_without_relation` (spec 001 FR-018), `amendment_without_relation` (spec 002 FR-016, data-model.md §4: VBHN có chú thích sửa đổi chưa có quan hệ; test chú thích có ngày, không có ngày, chú thích chỉ chép căn cứ); gộp vào `report.json` của T018; test trong `be/tests/test_intake_b4_relations.py`. Cần T018
- [ ] T057 [US0] [code@sonnet] [review] Viết `be/intake/status_rules.py` theo research R19: hàm thuần nhận `valid_from`, các quan hệ đã kiểm nhắm vào văn bản, trang nguồn đã lưu, giá trị danh mục và `STATUS_AS_OF`, trả `status` kèm câu trích hoặc "không kết luận"; B4 (T018, T019) gọi để sinh mã `status_conflict`, B5 (T021) gọi lại cho văn bản bị tác động, cập nhật `status` trong danh mục và ghi `xu_ly/bao_cao_hieu_luc.csv` (FR-026, FR-027; data-model.md §5); test trong `be/tests/test_intake_status_rules.py`: mỗi dòng của bảng R19 một ca, căn cứ trái nhau, không có căn cứ thì giữ danh mục, chạy lại không thêm dòng trùng vào báo cáo. Kết luận hoặc danh mục là `het_hieu_luc_toan_bo` thì trả kèm `valid_to`, không suy ra được thì B4 báo `missing_required` mức `block` (spec 001 FR-029); test cả hai ca, và ca meta `het_hieu_luc_toan_bo` có `valid_to = null` không đạt schema. Làm trước phần `status` của T018, T019, T021
- [ ] T020 [P] [US0] [code@sonnet] [review] Viết `be/intake/report_md.py`: `report.json` → `report.md` tiếng Việt, mục `block` trước, liệt kê riêng giá trị `method = agent` (spec 001 FR-016); test trong `be/tests/test_intake_report_md.py`
- [ ] T021 [US0] [code@sonnet] [review] Viết `be/intake/b5_approve.py` theo data-model.md §5 và spec 002 FR-017: kiểm `review.json` theo `contracts/review.schema.json` và `report_sha256`, từ chối người duyệt trùng `assignee`, ghi `provenance` `method = human` cho giá trị kiểm theo link (spec 001 FR-014) sau khi kiểm tên miền của `source_url` bằng hàm của T018, ghép quyết định, chạy lại B4, chỉ ghi khi không còn mục `block`: `.meta.json` (gồm `accepted_issues` từ mục `structure_error` được `accept` kèm `note`, FR-008), thay dòng trong `manifest.jsonl` và `relations.jsonl` (sắp theo khóa), sinh lại `amends`/`amended_by`/`replaces`/`replaced_by`/`guides` (spec 001 FR-017), đổi `download_status = da_duyet` (T008); test trong `be/tests/test_intake_b5.py`. Cần T018–T020
- [ ] T022 [US0] [code@sonnet] [review] Viết `be/intake/__main__.py` theo `specs/002-ingestion-v2/contracts/cli.md`: lệnh `b1`, `b2`, `b4`, `run`, `status`, `review`, `approve`, `coverage`, mã thoát 0/1/2, nhật ký ra stderr; test trong `be/tests/test_intake_cli.py`. Cần T016–T021
- [ ] T023 [US0] [code@sonnet] [review] Test đầu-cuối `be/tests/test_intake_e2e.py`: lô 5 văn bản sinh từ T004 (VBHN có chú thích, nghị định có phụ lục, PDF có lớp chữ, `.doc` bị bỏ qua có lý do khi không có `soffice`, bản trùng), `proposed.*` giả lập thay B3, chạy B1 → B2 → B4 → B5; kiểm mọi ca trong Independent Test của User Story 0; chạy lại lần hai, so byte các file ra giống hệt (FR-018). Cần T022
- [ ] T064 [US0] [code@sonnet] [review] Phụ lục ở file riêng theo FR-034, data-model.md §2, §4, §5: B1 (`inbox.py`, `b1_rows.py`, `b1_receive.py`) đưa `{id}_plNN` vào `intake.json` `appendices`; B2 ghi `text__plNN.md`, `structure__plNN.json`; B4 đưa mọi lý do khiến ingestion v2 chặn phụ lục vào hàng đợi (dùng chung hàm kiểm với `be/ingestion/v2_build.py`, gồm `appendix_parent_mismatch` và số phụ lục lệch), phụ lục không dùng được thành `appendix_unusable`; B5 ghi file, meta, dòng manifest của phụ lục, chép trường từ meta văn bản mẹ và đồng bộ lại mỗi khi meta đó đổi; ingestion v2 đọc `accepted_issues` mã `appendix_unusable` thành cảnh báo `appendix_blocked`. Test: chuỗi B1 → B5 → chunk ra `#plNN`, phụ lục scan có và không có `accept`, status văn bản mẹ đổi thì phụ lục đổi theo, chạy lại giống từng byte. Cần T021–T023
- [ ] T065 [US0] [code@sonnet] [review] Văn bản ở nhiều file theo FR-012, spec 001 FR-012, data-model.md §12: B1 nhận `{id}_p1`, `{id}_p2`, … thành `file_parts`, thiếu phần thì dừng (`missing_part`); một hàm nối chữ dùng chung cho B2 và `be/ingestion/v2_sources.py` (bỏ dòng "Xem tiếp", "Tiếp theo Công báo số", đánh lại dấu chú thích, dời vị trí ảnh, cảnh báo chỗ nối); hai file ngang hạng khác nội dung thành `duplicate_document` mức `block`. Test: chunk của bản hai phần trùng chunk của bản một file. Cần T064 (cùng file)
- [ ] T066 [US0] [code@sonnet] [review] B4, B5 theo spec 001 FR-014 và spec 002 FR-016: `method = human` cho `official_number`, `issued_date` khi có `field_blank_in_text`; số hiệu lấy từ tên Điều hoặc câu dẫn; ngày lấy từ phần mở đầu của VBHN; dấu chú thích ở tên Chương, Mục. Sửa `b5_fields.py`, `b4_relations.py`, `b4_dates.py`, `b4_amend.py`, `report_md.py`; mỗi điểm có test nhận và test từ chối. Cần T019, T021
- [ ] T068 [US0] [code@sonnet] [review] Nhận lại văn bản đã duyệt theo FR-012, data-model.md §2, §4, §12, `contracts/cli.md`: `b1 <id>`, `run <id>` nhận dòng `da_duyet`, `--all` thì không; B4 chặn bằng `duplicate_document` khi khác file; `status` hiện lượt đang dở; test trong `be/tests/test_intake_replace.py`. Kiểm thử độc lập: Gemini. Cần T016, T018, T021, T022
- [ ] T069 [US0] [code@sonnet] [review] Tự duyệt có đánh dấu theo FR-017, spec 001 FR-011, `contracts/cli.md`: `approve --tu-duyet`, `self_approved` trong meta, phụ lục riêng và manifest, `status --all` ghi "tự duyệt"; sửa `b5_review.py`, `b5_approve.py`, `cli_review.py`, `cli_status.py`, `__main__.py`; test trong `be/tests/test_intake_self_approve.py`. Kiểm thử độc lập: Gemini. Làm sau T068
- [ ] T070 [US0] [code@sonnet] [review] Sửa đổi không nêu vị trí theo FR-016, spec 001 FR-017, research R12, R19, data-model.md §4: B4 chặn `amendment_without_position`; `be/ingestion/v2_validity.py` không áp vào chunk; `status_rules.py` kết luận hết hiệu lực một phần; IngestReport nêu `amendment_position_unknown`; test trong `be/tests/test_intake_unplaced.py`. Cần T018, T021, T025, T057 (#117)
- [ ] T071 [US0] [code@sonnet] [review] Ngưng hiệu lực theo FR-016, spec 001 FR-029, data-model.md §4: B4 chặn `suspension` từ `conflicts` của B3 và từ trang nguồn, cảnh báo khi B3 không ghi; B5 không cho `accept`; test trong `be/tests/test_intake_suspension.py`. Lưu tình trạng ngưng (quan hệ `suspends`) là việc sau, trước khi nhập LD-42. Làm sau T070 (#117)
- [ ] T072 [US0] [code@sonnet] [review] Câu trích `consolidated_through` tới 2000 ký tự theo spec 001 FR-014, `common.schema.json`; B4 cảnh báo khi câu trích nêu số hiệu mà giá trị không có (FR-016); test trong `be/tests/test_intake_consolidated_quote.py`. Làm sau T071 (#117)
- [ ] T073 [US0] [code@sonnet] [review] Thiếu quan hệ bãi bỏ, thay thế theo FR-016 ý 7, data-model.md §4, research R24: B4 chặn `repeal_without_relation` (thêm mã vào `contracts/report.schema.json` và `be/intake/report_codes.py` trong cùng commit code), nhận quan hệ có source là văn bản gốc khi câu trích nằm trong VBHN; B5 nhận `add_relations`, `drop` kèm `note`, không nhận `accept`; sửa skill `intake-b3` cho khớp (VBHN ghi source là văn bản gốc). Test bằng câu tự tạo: câu ở Điều không có nhãn, số hiệu chỉ nêu lịch sử sửa đổi, câu chỉ bãi bỏ một số Điều, câu nằm trong chú thích hoặc phần trích, thay cụm từ. Làm sau T072, trước T024
- [ ] T078 [US0] [code@sonnet] [review] Ngoại lệ, tự hết hiệu lực và từ cùng nghĩa với "ngưng" theo FR-016 ý 9, 11, 12, data-model.md §4: B4 chặn `expiry_with_exception`, `own_expiry_missing` (thêm mã vào `contracts/report.schema.json` và `be/intake/report_codes.py` trong cùng commit code), mở rộng mẫu câu ở `be/intake/b4_suspension.py`; B5 theo cách gỡ của từng mã; sửa skill `intake-b3` cho khớp. Test bằng câu tự tạo: có và không có "trừ", có và không có `valid_to`, câu nằm trong phần trích hoặc chú thích, "đình chỉ thi hành án" không bị báo. Làm sau T073, trước T024
- [ ] T079 [US0] [code@gemini] [review] Lưu tạm ngưng, ngoại lệ và ngày kiểm theo spec 001 FR-032, FR-033, FR-034, FR-016 ý 9, 11, research R12: thêm loại `suspends`, `effective_to`, `exceptions` vào `relation.schema.json`, `expiry_exceptions` và `status_checked_at` được để trống vào `document-meta.schema.json`, `effect_refs` vào `chunk.schema.json` (cùng commit code); B3, B4, B5 đọc, kiểm và ghi; `be/ingestion/v2_validity.py` ghi `effect_refs`. Test bằng câu tự tạo: ngưng có và không có ngày kết thúc, ngưng một Khoản, ngoại lệ có và không có vị trí, ngoại lệ của chính văn bản; `valid_to` không đổi trong mọi ca. Làm sau T078, trước khi nhập LD-42, LD-52, LD-105
- [ ] T080 [US0] [code@gemini] [review] "Kể từ ngày ký" và câu bãi bỏ trong chú thích VBHN theo FR-016 ý 13, 14; quan hệ sửa đổi, bổ sung trong thân VBHN theo ý 17: sửa `be/intake/evidence.py`, B4 và skill `intake-b3`. Test: ba cách ghi, `issued_date` trống, "sau 45 ngày kể từ ngày ký" không được tự tính, "hợp đồng có hiệu lực từ ngày ký" không bị nhận nhầm; chú thích có và không có quan hệ tương ứng; câu sửa đổi trong thân VBHN có và không có quan hệ, nằm trong chú thích, trong phần trích. Làm sau T078
- [ ] T084 [US0] [code@gemini] [review] Ba dạng ngày theo spec 001 FR-031, FR-035, FR-036, FR-016 ý 12, 15, 16, data-model.md §4, §6, research R12, R19: `valid_to` trong mục của `effective_exceptions` và `retroactive` vào `document-meta.schema.json`; loại `reschedules` với `new_valid_from`, `new_valid_to` vào `relation.schema.json`; `applies_from` vào `chunk.schema.json`; hai schema `proposed-*`, `report.schema.json` và `be/intake/report_codes.py` theo cùng (cùng commit code). B3 (skill `intake-b3`), B4, B5 đọc, kiểm và ghi; `be/intake/status_rules.py` xét `valid_to` của chính văn bản; `be/ingestion/v2_validity.py` áp `reschedules` trước các bước khác. Test bằng câu tự tạo: mỗi dạng một ca đúng, một ca thiếu, một ca sai ngày; câu trong ví dụ, phần trích, chú thích không bị báo; câu chỉ trao thẩm quyền; bị đổi ngày hai lần; chunk của văn bản không có ba dạng này giữ nguyên; "có hiệu lực … đến hết ngày …" nói về cả văn bản, nói về giấy phép; câu tự hết ở thân VBHN; "đến hết ngày X" và "kể từ ngày X" cho hai `valid_to` khác nhau. Làm sau T079, trước T024 và trước khi nhập LD-12, LD-15, LD-15b, LD-99, LD-102, DD-17
- [ ] T085 [US0] [code@gemini] [review] Văn bản hướng dẫn theo FR-041, spec 001 FR-037, data-model.md §4, §5, §6, §9, research R12, R26: loại `continues`, `ends_guidance` và `unaffected_by` vào `relation.schema.json`, `guidance_pending` vào `chunk.schema.json`, mã `guides_missing`, `guides_unlisted`, `guidance_affected` (cùng commit code); skill `intake-b3` ghi `guides` kèm vị trí, mỗi cặp một dòng; văn bản không liệt kê Điều thì một dòng cho cả văn bản và mỗi Điều luật được dẫn một dòng; B4, B5 kiểm và ghi ba quyết định của người duyệt; phần liệt kê ở file mới `be/ingestion/v2_guidance.py`, dùng chung cho IngestReport và báo cáo B4. Test bằng câu tự tạo: sửa khoản khác cùng Điều, `partial`, `supplements`, thay cả luật, luật tự hết hiệu lực, chuỗi luật → nghị định → thông tư (nghị định đã hết, và nghị định còn chờ xác nhận), mỗi quyết định một ca, luật bị sửa hai lần mà mới quyết lần đầu, phần hướng dẫn bị bãi bỏ trước và sau ngày D, ngày D trước 2025-07-01, VBHN của văn bản hướng dẫn, nhập văn bản hướng dẫn trước và sau văn bản gây thay đổi; văn bản không liệt kê Điều: sửa một Điều được dẫn, thay cả luật, dẫn cả Mục (kho có và chưa có cấu trúc của luật), Điều B3 ghi sót, `accept` danh sách rồi danh sách đổi; phần hướng dẫn có `valid_from` trước, đúng và sau D, Khoản viết lại trong VBHN, Khoản chỉ bị thay cụm từ; `valid_to` không tự đổi trong mọi ca. Làm sau T084, trước T024, xong trước 2027-03-01 (ngày Luật 52/2026/QH16 có hiệu lực)
- [ ] T092 [US0] [code@sonnet] [review] Sửa code theo 14 điểm chủ dự án duyệt 2026-12-31: FR-016 ý 2 (`guides` gọi luật bằng tên), ý 12 ("đến ngày X", "được áp dụng đến hết ngày X", ví dụ), FR-041 ý 2, 3, 5, data-model.md §4 (`status_unconfirmed` cần ngày mở link), §5 (`relation_id` của `continues`, `ends_guidance`; sửa cả mô tả trong `relation.schema.json`), §9, research R12 (nhãn theo điểm, ngày của quan hệ khi văn bản nguồn bị đổi ngày). Dữ liệu mẫu và kỳ vọng được đổi kèm: `ACCEPT_STATUS` ở `be/tests/fixtures_b5.py`; `test_effect_from_the_signing_date_is_not_inferred` (kỳ vọng là ngày ký, FR-016 ý 13); xác nhận `guides_unlisted` trong `test_other_documents_relations_survive_file_replacement`, giữ kỳ vọng; mã thay đổi giả trong ca T085a. Test bằng câu tự tạo, mỗi điểm có ca ngược. Làm sau T085, trước T024
- [ ] T093 [US0] [code@sonnet] [review] Ba quyết định về hiệu lực chủ dự án duyệt 2027-01-01, theo FR-041 ý 2, research R12 (mục `reschedules`), R19 (bảng và đoạn dưới bảng): luật bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản thì liệt kê mọi Điều của văn bản hướng dẫn chỉ có dòng theo Điều, trừ Điều chỉ hướng dẫn văn bản khác; quan hệ có ngày riêng dời theo `reschedules` nhắm đúng vị trí đó; `status` của văn bản đích tính theo ngày sau khi dời, cả lùi lẫn đẩy sớm, và B4, B5 xét lại văn bản đích khi duyệt, sửa, gỡ `reschedules`. Văn bản chỉ có trong danh mục, không có `provenance`: không tự đổi, nêu cho người duyệt. Code: `be/ingestion/v2_guidance.py`, `v2_guidance_match.py`, `v2_redate.py`; `be/intake/status_affected.py`, `status_rules.py`, `b4_affected.py`, `b5_approve.py`. Test bằng câu tự tạo, mỗi quyết định có ca ngược; ca cũ `test_decree_with_lines_for_some_articles_only_is_not_waiting_as_a_whole` trái chữ mới thì hỏi chủ dự án trước khi đổi. Chọn model: chờ chủ dự án duyệt. Làm sau T092, kiểm độc lập cùng T092, trước T024
- [ ] T094 [US0] [code@sonnet] [review] Bảy điểm chủ dự án chốt 2027-01-02, theo FR-016 ý 12, FR-041 ý 2, 3, 4, data-model.md §4, §9, research R7. Viết code: "Khoản này", "Điều này" và năm dạng câu hết hiệu lực, kèm ngày B4 nhận; ví dụ chỉ tính một câu (chỉ cho FR-016 ý 12); quyết định có `change` null mất hiệu lực khi ngày hết được sửa trên bản ghi; mã `decision_lapsed` ở B4 và IngestReport (thêm vào `contracts/report.schema.json` và `be/intake/report_codes.py` trong cùng commit code). B4 không đọc được file nghị định mà bản ghi cho biết có Điều `valid_from` từ ngày D trở đi, khi luật hết cả văn bản: không tính là chờ toàn bộ (FR-041 ý 2). Chờ toàn bộ khi còn Điều hoặc phần của Điều có `valid_from` từ ngày D, và khi luật chỉ sửa một vị trí: chỉ thêm ca thử giữ hành vi hiện nay. Test bằng câu tự tạo, mỗi điểm có ca ngược, gồm: Khoản 1 Điều này "đến hết năm N", điền 31/12/N thì qua; B4 với dòng `guides` cho cả văn bản và dòng theo Điều, khi có và không có file nghị định; `change` null: ngày khớp mà thiếu bản ghi (không báo), ngày không khớp và thiếu bản ghi (báo), ngày không khớp và đủ bản ghi (mất hiệu lực); `drop` dòng quyết định cũ thì hết cảnh báo; nhập nghị quyết dời ngày luật làm quyết định của nghị định mất hiệu lực thì `drop` được ngay trong review của nghị quyết; dòng quyết định có `evidence_file` mà `drop` ở review khác thì B5 từ chối, nêu văn bản phải duyệt lại; chia chunk khi nghị định trong manifest bị chặn và luật chỉ sửa một Điều, với dòng `guides` cho cả văn bản và dòng theo Điều. Ca cũ trái chữ mới thì hỏi chủ dự án trước khi đổi. Sau task này không thêm mẫu câu tự nghĩ; chỉ thêm khi gặp trong văn bản thật, kèm câu trích. Chọn model: chờ chủ dự án duyệt. Làm sau T093, trước T024; kiểm độc lập một lượt cùng commit `9dbb9ec` (lượt sửa thứ hai của T093). Lượt kiểm ra 16 lỗi: sửa N1, N2 (chỉ sau "riêng", "trong đó"), V5, V6, V7, V8, H4, H5, thêm cảnh báo câu có dấu hiệu hết hiệu lực (FR-016 ý 12) và `change` không còn trong kho (FR-041 ý 3); V1 đến V4, V9, H1 đến H3 để lại, ca thử giữ `expectedFailure`. Sau đó một lượt kiểm độc lập hẹp, chỉ phần sửa này; chỉ ra lỗi nhẹ hoặc lỗi hỏi thừa thì ghi lại và chạy T024, không mở thêm vòng sửa (chủ dự án duyệt 2027-01-02)
- [ ] T095 [US0] Sửa 11 lỗi của lượt kiểm hẹp T094 (`be/tests/test_spec002_t094_narrow_*.py`, 11 ca `expectedFailure`) cùng những gì T024 phát hiện. Spec ghi cùng task này, commit riêng trước code: FR-041 ý 3, "`change` null mà có dòng `guides`, `reschedules` hoặc `continues` bị chặn vì lỗi, có thể liên quan hoặc không đọc được, thì quyết định vẫn giữ, `decision_lapsed` ghi 'chưa đối chiếu được'". 8 lỗi để lại của lượt kiểm trước (V1 đến V4, V9, H1 đến H3) và bốn dạng câu mới (ngày không có chữ "ngày", "đến hết quý", cụm từ tách qua hai dòng, "các điều khoản về …"): chưa thêm, chờ gặp trong văn bản thật. Phải xong và được kiểm độc lập trước khi: ghi `ends_guidance`, `continues` hoặc `unaffected_by` đầu tiên vào kho; chạy lại B3 rồi duyệt lại một văn bản đã có trong kho, ngoài lô T024; nhập toàn bộ dữ liệu. Làm sau T024 (chủ dự án duyệt 2027-01-02)
- [ ] T086 [US0] Kiểm hiệu lực trên văn bản thật cho SC-012 theo `specs/002-ingestion-v2/quickstart.md` mục 6: một người đọc văn bản gốc, không xem kết quả của máy, ghi ngày và quan hệ vào `Data/xu_ly/dap_an/`; dùng script của T074 để so; ghi số đo vào `specs/002-ingestion-v2/notes/validity-check.md`. Cần T074, T084, T085
- [ ] T074 [US0] Đáp án cho SC-011: một người đọc văn bản gốc của lô T024, không xem kết quả B3, ghi `valid_from` và mọi quan hệ `amends`, `supplements`, `repeals`, `replaces` vào `Data/xu_ly/dap_an/` (ngoài repo). Script so đáp án với kết quả sau B3 và sau B5; repo chỉ ghi số đo
- [ ] T076 [US0] [code@gemini] [review] Văn bản P0 tự duyệt phải có bản lưu trang nguồn, theo spec 001 FR-011, FR-013 và spec 002 FR-017: B5 từ chối kèm lý do khi thiếu; test có và không có bản lưu, P0 và không phải P0, tự duyệt và người khác duyệt. Trước T024
- [ ] T024 [US0] Chạy lô thử 5 văn bản thật theo `specs/002-ingestion-v2/quickstart.md` mục 4 (người tải thả file; B3 chạy skill `intake-b3` trong Antigravity bằng Gemini Hydrogen high; chủ dự án duyệt, dùng `--tu-duyet` với file mình tải (chủ dự án duyệt 2026-12-28)); ghi kết quả, mẫu chú thích mới gặp, chỗ sửa cần làm vào `specs/002-ingestion-v2/notes/pilot-5.md`; sửa `be/intake/docx_text.py` nếu mẫu chú thích chưa được nhận. Đo SC-011. Cần T023, T073, T074, T076, T078, T079, T080, T084, T085, T090, T092, T093, T094 và lượt kiểm độc lập cho T094 cùng commit `9dbb9ec`, và lượt kiểm hẹp cho phần sửa sau đó. Lượt kiểm hẹp ra 11 lỗi, không lỗi nặng: nới quy tắc dừng riêng cho lần này, chạy T024 trước, sửa ở T095, với bốn điều kiện ở `quickstart.md` mục 4: không ghi `ends_guidance`, `continues`, `unaffected_by`; kiểm `relations.jsonl` sau mỗi lần duyệt; sao và so `relations.jsonl` khi duyệt lại; đọc từng dòng của mọi danh sách hết hiệu lực (chủ dự án duyệt 2027-01-02) (chủ dự án duyệt 2026-12-30: LD-15b có câu áp dụng trở về trước; LD-15b, LD-31 hướng dẫn luật đã bị sửa)
- [ ] T090 [US0] [code@gemini] [review] Bản lưu trang nguồn bị mất hoặc bị đổi theo FR-017, data-model.md §2: B1 ghi mã băm của từng bản lưu vào `intake.json` (sửa `contracts/intake.schema.json` cùng commit code); B5 từ chối mọi người duyệt khi bản lưu mất, rỗng hoặc khác mã băm, nêu lý do và cách làm lại. Test: tự duyệt và người khác duyệt, P0 và không phải P0, đặt lại đúng file cũ, đặt file khác, `intake.json` cũ chưa có mã băm; ca `test_another_reviewer_can_approve_after_the_page_is_deleted` đổi sang từ chối. Cần T076, trước T024
- [ ] T091 [US0] [test@gemini] [review] Chạy nháp B3 bằng model thật trên 1–2 văn bản docx trong bộ mẫu, để thấy sớm lỗi của model và của skill `intake-b3`: không chạy B5, không ghi kho, kết quả để ở `Data/xu_ly/thu_nghiem/`, ghi nhận xét vào `specs/002-ingestion-v2/notes/b3-dry-run.md`. Không dùng văn bản của lô T024. Không cần chờ T079 đến T085. Gửi kế hoạch dùng model và chờ chủ dự án duyệt trước khi chạy (chủ dự án duyệt làm bước này 2026-12-30)

**Checkpoint**: US0 xong → PR theo user story (`.Agent/rules/branching.md` R-sync). Bắt đầu nhập 56 văn bản thật.

---

## Phase 4: User Story 1 - Mỗi chunk mang đúng thời gian hiệu lực (P1)

**Goal**: chunk có hiệu lực đúng tới cấp Điều/Khoản.

**Independent Test**: manifest mẫu có quan hệ bãi bỏ một Điều, sửa một Khoản và một ngày hiệu lực riêng: mọi chunk đúng ngày (User Story 1).

- [ ] T025 [US1] [code@sonnet] [review] Viết `be/ingestion/v2_validity.py` theo research R12: áp quan hệ đã duyệt vào `Chunk v2.valid_from`, `Chunk v2.valid_to`, `Chunk v2.amended_by_ref` (data-model.md §6), áp cho locator con, chặn văn bản khi `valid_from > valid_to`; gọi từ `be/ingestion/v2_chunker.py`; test trong `be/tests/test_ingestion_v2_validity.py` (bãi bỏ một Điều, sửa một Khoản trong văn bản gốc và VBHN, hai quan hệ cùng Khoản; sửa một điểm; bổ sung, sửa một điểm hoặc `partial = true` khi kho chưa có VBHN thì không đặt `valid_to`; VBHN trước chưa gộp quan hệ; VBHN đã gộp nhưng bị chặn thì tính như chưa có, research R12). Khoản bị quan hệ nhắm tới là ranh giới bắt buộc khi chia chunk (data-model.md §6). Áp `effective_exceptions` trước quan hệ (FR-031), test Khoản hiệu lực muộn hơn và sớm hơn ngày chung. Viết kèm hàm so vị trí giao nhau (research R14) ở một module dùng chung cho T032, T038 và spec 012 (T027, T035); test: trùng hệt, chứa nhau, hai khoảng có Khoản chung, `k2a` trong khoảng `k2-k4`, hậu tố `~{n}`, `d3` không giao với `d36`
- [ ] T075 [US1] [code@sonnet] [review] Khoản chỉ sửa luật khác theo FR-037, research R12, và `status_outdated` theo FR-026: sửa `be/ingestion/v2_validity.py`, `v2_gaps.py`, `v2_report.py`; test: một và nhiều luật đích, một luật đích còn hiệu lực, Khoản còn nội dung khác, VBHN, thiếu quan hệ thì giữ nguyên ngày, `status` cũ đi khi qua ngày. Cần T025, T032
- T026: chuyển sang spec 012, cùng số.
- T027: chuyển sang spec 012, cùng số.
- T028: chuyển sang spec 012, cùng số.
- T029: chuyển sang spec 012, cùng số.

**Checkpoint**: T025 xanh → PR. Số đo SC-003: spec 012 T029.

---

## Phase 5: User Story 2 - Chunk đủ dữ liệu để dựng trích dẫn (P1)

**Goal**: từ mỗi chunk lấy được tên văn bản, số hiệu, Điều kèm tên Điều, link nguồn; chỗ thiếu có trong báo cáo.

**Independent Test**: 50 chunk ngẫu nhiên trong file chunk: 100% có `short_name`, `official_number`, `article_title` (trừ phần
mở đầu/phụ lục), `source_url` (SC-002).

- T030: chuyển sang spec 012, cùng số.
- T031: chuyển sang spec 012, cùng số.
- [ ] T032 [US2] [code@sonnet] [review] Viết `be/ingestion/v2_report.py`: IngestReport theo data-model.md §9 (số văn bản đọc/bị chặn kèm lý do, chunk theo cấp, chunk có bảng, chunk thiếu `article_title`, thiếu `source_url`, sha256 của file chunk), ghi `be/ingestion_v2_report.json`; gọi từ `v2_chunker`; test trong `be/tests/test_ingestion_v2_report.py`. Thêm `amender_not_ingested`, `current_text_missing`, `possible_replacement` theo FR-035, đọc `relations.jsonl` và danh mục (chỉ đọc); test: văn bản sửa đổi chờ OCR, VBHN đã gộp thì không báo, dòng `Sửa đổi` không ghi văn bản bị sửa, dòng `Hướng dẫn` liên quan một văn bản cùng loại, dòng cũ hơn thì không báo. Cần T025 (hàm so vị trí giao nhau)

**Checkpoint**: US2 qua SC-002 trên dữ liệu đã duyệt → PR.

---

## Phase 6: User Story 3 - Chunk sạch, không trùng, đúng cấu trúc (P2)

**Goal**: không chunk chỉ tiêu đề, không trùng nguyên văn, Khoản/Điểm có cha, bảng giữ cấu trúc, văn bản cấu trúc lỗi bị chặn.

**Independent Test**: bộ đo dữ liệu trên file chunk so với số đo file 2 (SC-001).

- [ ] T033 [US3] [code@sonnet] [review] Sửa `be/ingestion/v2_chunker.py`: gộp chunk chỉ có tiêu đề vào chunk con đầu tiên (FR-005); Điều dài hơn `CHUNK_MAX_CHARS` chia theo cấu trúc theo FR-006 và data-model.md §6; giữ hàm chia theo ngữ nghĩa của research R17 cho T049 (`Chunk v2.chunk_method`, `Chunk v2.segmenter`, locator dạng khoảng `d36k2-k4`, `Chunk v2.parent_chunk_id`, `Chunk v2.has_table` ở data-model.md §6; `CHUNK_MIN_CHARS`, `CHUNK_MAX_CHARS`, `CHUNK_SOLID_MAX_CHARS` đọc từ biến môi trường); hàm nhận `embed` để test truyền embedding giả; Khoản chỉ bị cắt (ở điểm hoặc câu) khi dài hơn `CHUNK_MAX_CHARS`, mảnh cùng đơn vị thêm `~{n}` vào `Chunk v2.chunk_id`, max thắng min khi xung đột (test cặp 200/1900 ký tự), bảng dài hơn mức khối liền cắt giữa hai hàng và lặp hàng tiêu đề, phụ lục dài chia theo đoạn và hàng bảng (data-model.md §6); ca chunk trong `be/tests/regressions/parser_v1_cases.json` phải qua; test trong `be/tests/test_ingestion_v2_split.py`. Hàm chia nhận danh sách vị trí là ranh giới bắt buộc (FR-031), test Điều ngắn có một Khoản hiệu lực khác ngày. 25/12: xong, đã kiểm thử độc lập; ranh giới trên 9 văn bản không đổi sau khi sửa. Còn hở: mảnh dưới min không gộp ở vài ca của cách A, B.
- [ ] T067 [US3] [code@sonnet] [review] Câu dẫn khác ngày hiệu lực với đơn vị con đầu tiên thành chunk riêng, theo FR-006, FR-031, data-model.md §6 (`d5k3~1`): sửa `be/ingestion/v2_split.py`, `v2_chunker.py`; bỏ dấu `expectedFailure` ở `be/tests/test_spec002_validity.py`. Văn bản không có ngày riêng thì chunk giữ nguyên từng byte. Cần T025, T033
- [ ] T058 [US3] [think@opus] [chạy] Tìm quy tắc ranh giới theo research R20, bước 1–3: agent đánh dấu một văn bản LD vào `Data/xu_ly/ranh_gioi/`, chủ dự án duyệt, rồi rút bảng quy tắc và thử trên 3–4 văn bản khác loại; ghi bảng quy tắc vào `specs/002-ingestion-v2/notes/boundary-rules.md`, không chép văn bản vào repo. Cần T010. 25/12: quy tắc đã rút và chủ dự án duyệt, ghi ở data-model.md §6 (bản đánh dấu để ở `Data/xu_ly/thu_nghiem/`); chưa ghi `notes/boundary-rules.md`.
- [ ] T059 [US3] [test@opus] [chạy] So ba cách chia theo research R20 bước 4 trên các Điều dài, ghi số đo vào `specs/002-ingestion-v2/notes/boundary-rules.md` và đề xuất giữ hay đổi FR-006. Cần T033, T058. 25/12: đã so trên 9 văn bản, số đo ở research R20, FR-006 đã đổi; còn đo SC-007 trên cả kho (cần index của spec 012 T029).
- [ ] T060 [US3] [code@sonnet] [review] Viết `be/intake/cross_refs.py` theo FR-032 và research R21: hàm thuần nhận chữ, vị trí, `doc_id`, cây cấu trúc và danh sách `doc_id` trong kho, trả `Chunk v2.cross_refs`; gọi từ `be/ingestion/v2_chunker.py`; test trong `be/tests/test_intake_cross_refs.py`: mỗi dòng của bảng R21 một ca, `van_ban` đúng bằng đoạn chữ tại vị trí ghi, đích không chắc thì `null`. Cần T010, T012
- [ ] T034 [US3] [code@sonnet] [review] Khử trùng theo `Chunk v2.content_hash` (data-model.md §6 và §12, chỉ xét hai chunk khác `doc_id`, chỉ bỏ khi thời gian hiệu lực nằm trọn trong chunk kia; test phụ lục có nhiều mẫu biểu mở đầu giống nhau thì giữ đủ; test cặp luật cũ và luật mới cùng câu chữ, cả hai chunk vẫn còn trong file chunk; chunk được giữ nhận `contract_types` của chunk bị bỏ) và theo `file_sha256` giữa các văn bản (FR-007); văn bản bị `structure.py` chặn (FR-008) không vào output, có lý do trong IngestReport (T032); sửa `be/ingestion/v2_chunker.py`, test trong `be/tests/test_ingestion_v2_dedupe.py`
- [ ] T077 [US3] [code@gemini] [review] Giới hạn khử trùng trong cùng họ văn bản theo FR-007, SC-001, data-model.md §6, §12: sửa `be/ingestion/v2_dedupe.py`, `v2_report.py`; test: gốc và VBHN, hai VBHN cùng gốc, hai văn bản không cùng họ thì giữ cả hai và đếm. 12 văn bản mẫu phải cho chunk giống trước. Cần T034
- T035: chuyển sang spec 012, cùng số.
- T036: chuyển sang spec 012, cùng số.
- T061: chuyển sang spec 012, cùng số.

**Checkpoint**: US3 qua SC-001 → PR. SC-004 đo ở spec 012 T036.

---

## Phase 7: User Story 4 - Gắn thẻ điều luật quy định nội dung bắt buộc của hợp đồng (P2)

**Goal**: chunk của các điều quy định nội dung bắt buộc mang `contract_types`.

**Independent Test**: chunk của Điều 21 BLLĐ 2019 trong văn bản gốc và VBHN đều mang thẻ `hd_lao_dong`.

- [ ] T037 [P] [US4] Tạo bản nháp `Data/van_ban/contract_requirements.json` (ngoài repo; kèm một bản mẫu nhỏ trong test) đạt `specs/002-ingestion-v2/contracts/contract-requirements.schema.json` (tối thiểu `hd_lao_dong` → `45_2019_QH14` `d21`; mức `bat_buoc`; Điều 398 BLDS 2015 → `91_2015_QH13` `d398` với loại hợp đồng tương ứng, mức `nen_co`; tên loại theo danh sách `contract_types` của file 4 mục 9); `ContractRequirement.contract_type`, `ContractRequirement.locator`, `ContractRequirement.loai`, `ContractRequirement.muc_do`, `ContractRequirement.evidence` theo data-model.md §8; chủ dự án duyệt nội dung trước khi merge
- [ ] T038 [US4] [code@sonnet] [review] Sửa `be/ingestion/v2_chunker.py` và `be/ingestion/v2_manifest.py`: đọc `contract_requirements.json` (kiểm schema qua T007), gắn `Chunk v2.contract_types` cho chunk của văn bản gốc và của VBHN có `consolidates` là văn bản đó, ở vị trí giao nhau (data-model.md §6, research R15); test trong `be/tests/test_ingestion_v2_contract_types.py`: văn bản gốc, VBHN, chunk cả Điều, chunk từng Khoản, chunk dạng khoảng; bỏ qua kèm cảnh báo khi dòng thiếu `verified_by` hoặc `evidence` không có ở `locator` lẫn đơn vị cha. Cần T025 (hàm so vị trí giao nhau)
- T039: chuyển sang spec 012, cùng số.

**Checkpoint**: US4 xong → PR.

---

## Phase 7b: User Story 5 - Nhập án lệ (P2)

**Goal**: án lệ đi qua B1–B5 như văn bản khác nhưng có cây cấu trúc, meta `precedent` và chunk theo vai trò.

**Independent Test**: Án lệ 04/2016/AL (`nhap/an_le/AL-04-2016.docx`) và án lệ tổng hợp tên giả: đủ mục, đánh dấu đoạn được trích, chunk đạt schema (SC-008).

- [ ] T046 [P] [US5] Thêm án lệ tổng hợp tên giả vào `be/tests/fixtures_docx.py` (T004): một bản kiểu 2016 (nhận định không có tiêu đề, không số đoạn) và một bản có tiêu đề "NHẬN ĐỊNH CỦA TÒA ÁN", số đoạn [n], mục Vị trí; thêm ca án lệ vào `be/tests/regressions/parser_v1_cases.json`
- [ ] T047 [US5] Viết `be/intake/precedent.py`: tách cây án lệ theo data-model.md §10 (`muc`, `doan`, `numbered`, `is_precedent_holding` ở `contracts/structure.schema.json`), dừng khi thiếu Khái quát/Nội dung án lệ (FR-019); trích `Precedent.so_an_le`, `Precedent.ngay_thong_qua`, `Precedent.qd_cong_bo`, `Precedent.nguon_an_le`, `Precedent.tu_khoa`, `Precedent.khai_quat`, `Precedent.quy_dinh_lien_quan` bằng code kèm câu trích (spec 001 `precedent.schema.json`); test trong `be/tests/test_intake_precedent.py`. Cần T009, T046
- [ ] T048 [US5] Sửa `be/intake/catalog.py` (T008) và B1 (T016): đọc `an_le.csv` (spec 001 FR-022), mã `AL-…` theo `common.schema.json#/$defs/catalog_id`, B2 chọn `precedent.py` khi dòng thuộc `an_le.csv` và dòng đầu văn bản khớp số án lệ; test trong `be/tests/test_intake_catalog.py`. Cần T016, T047
- [ ] T049 [US5] Viết `be/ingestion/v2_precedent_chunker.py`: chunk theo FR-020 và data-model.md §10 (`Chunk v2.part_role`, `Chunk v2.is_precedent_holding`, `Chunk v2.chunk_method`), dùng lại hàm chia theo ngữ nghĩa của T033 và hàm chia đệ quy; nối `Precedent.quy_dinh_lien_quan` sang `doc_id`/locator (FR-022), dùng hàm của T060; test với embedding giả trong `be/tests/test_ingestion_v2_precedent.py`. Cần T033, T047, T060
- T050: chuyển sang spec 012, cùng số.
- [ ] T051 [US5] Chạy án lệ 04/2016/AL và các án lệ người tải nộp qua B1–B5 rồi sinh chunk; đo SC-008 (phần nhập); ghi số đo vào `STATE.md`. Cần T024, T049. Lập chỉ mục và đo gói: spec 012 T062

**Checkpoint**: US5 qua SC-008 → PR.

### Đợt sau: giải đáp vướng mắc và bản án công bố (FR-023, FR-024)

- [ ] T052 [US5] Viết `be/intake/guidance.py`: tách giải đáp theo data-model.md §11 (`muc`, `cau-hoi` ở `contracts/structure.schema.json`; `Guidance.phan` ở spec 001 `guidance.schema.json`), chốt dấu hiệu phần/câu hỏi/câu trả lời trên 2 văn bản thật trước khi viết; fixture tổng hợp trong `be/tests/fixtures_docx.py`; test trong `be/tests/test_intake_guidance.py`. Cần T009
- [ ] T053 [US5] Tách `be/intake/precedent.py` (T047) thành lớp bản án dùng chung và lớp giới thiệu án lệ (data-model.md §10); trích `CourtDecision` (spec 001 `court-decision.schema.json`) cho bản án công bố; test với bản án tổng hợp tên giả trong `be/tests/test_intake_judgment.py`. Cần T047
- [ ] T054 [US5] Đọc `giai_dap.csv`, `ban_an.csv` trong `be/intake/catalog.py` (mã `GD-`, `BA-` theo `common.schema.json#/$defs/catalog_id`); chunk giải đáp (một cặp hỏi–đáp một chunk) và bản án vào `be/ingestion/v2_precedent_chunker.py` (lập chỉ mục: spec 012 T063); B4 gắn cờ giải đáp viện dẫn điều luật đã hết hiệu lực; test trong `be/tests/test_ingestion_v2_guidance.py`. Cần T048, T049, T052, T053
- [ ] T055 [US5] Chạy giải đáp và bản án người tải nộp qua B1–B5 rồi sinh chunk; ghi số đo vào `STATE.md`. Giải đáp PDF scan cần OCR (spec 009) và chủ dự án đối chiếu từng từ xong trước khi vào B2. Cần T051, T054
- [ ] T056 [US0] Kiểm dạng file sau khi tải (FR-025): viết `be/intake/file_kind.py` đo bằng code và ghi `Data/xu_ly/kiem_dang_file.csv` (id, file, số trang, ký tự/trang, kết quả code, kết quả model, trang cần OCR, lý do); model nhẹ xem mẫu 3 trang mỗi file rồi điền cột của mình; test phần code trong `be/tests/test_intake_file_kind.py`. Phần code đã có (chạy `cd be; python -m intake.file_kind`), T013 dùng lại `page_kind`; còn lại: model nhẹ xem mẫu khi có đợt file đầu

---

## Phase 8: Polish & Cross-Cutting

- [ ] T040 [P] Cập nhật bản đồ trong `AGENTS.md` (gói `be/intake/`, thư mục `Data/`, lệnh `python -m intake`) và mục kiểm tra nếu lệnh test đổi
- [ ] T041 [P] [code@sonnet] [review] Đối chiếu `.Agent/skills/intake-b3/SKILL.md` với định dạng thật của `intake.json`, `text.md`, `structure.json` sau T016–T017; sửa skill nếu lệch
- [ ] T042 [P] Kiểm mọi file mới dưới 300 dòng và không có đường dẫn máy cá nhân, tên thật, email (repo public): `git grep` trên `be/intake/`, `be/ingestion/v2_*`
- [ ] T043 Chạy toàn bộ `specs/002-ingestion-v2/quickstart.md`, gồm đo SC-001, SC-002 trên dữ liệu đã duyệt; ghi kết quả vào handoff

---

## Dependencies & Execution Order

### Phase

- Setup (T001–T003) → Foundational (T004–T012) → các user story.
- US0 chỉ cần Foundational. US1–US4 cần Foundational để viết và test (dùng manifest mẫu); bước đo (T043) cần dữ liệu đã duyệt từ
  US0 (T024). Chỉ phần Nhận định của án lệ cần model embedding.
- Spec 012 dùng kết quả của T025 (hiệu lực, hàm so vị trí), T038 (thẻ), T049 (chunk án lệ) và dữ liệu T024.
- Polish sau các story muốn giao.

### User story

| Story | Cần | Ghi chú |
|---|---|---|
| US0 | Phase 2 | MVP; không cần VM |
| US1 | Phase 2 | T025 làm song song với US0 |
| US2 | Phase 2; T032 cần T025 | |
| US3 | Phase 2; đo cần T024 | |
| US4 | Phase 2; T038 cần T025 | |
| US5 | Phase 2; T033 (chia theo ngữ nghĩa), T016 (B1); đo cần T024 | Làm sau US0 và US3; T052–T055 là đợt sau |

### Trong một story

Task ghi "Cần …" phải chờ task đó. Hai task cùng sửa một file (`v2_chunker.py`: T012, T025 (gọi), T033, T034, T038, T060 (gọi); `catalog.py`: T008, T048)
làm tuần tự, không giao song song.

### Song song

- Phase 2: T004, T005, T006, T007, T008, T009 cùng lúc; T011 sau T007; T010 sau T006 + T009; T012 cuối.
- US0: T013, T014, T015 cùng lúc; T020 song song với T018–T019.
- Sau Phase 2: một agent làm US0, một agent làm US1 (T025) rồi US2 (T032), khác file; spec 012 T026, T030, T031 cũng bắt đầu được.

## Parallel Example: Phase 2 và User Story 0

```text
# Phase 2, cùng lúc (worktree con theo .Agent/rules/jobs.md luật 3):
T004 fixtures_docx.py | T005 jsonio.py | T006 ids.py | T007 schemas.py | T008 catalog.py | T009 docx_text.py

# US0, cùng lúc:
T013 pdf_text.py | T014 html_text.py | T015 evidence.py
```

## Implementation Strategy

### MVP: User Story 0

1. Phase 1 + Phase 2.
2. Phase 3 (US0) tới T023 (test đầu-cuối xanh) → PR.
3. T024: lô thử 5 văn bản thật. Qua, và T095 đã xong, đã kiểm độc lập, thì mở nhập các văn bản lao động và `chung` theo `Data/danh_muc/catalog.csv`.

### Tăng dần

1. US1 + US2 (P1) khi đã có văn bản duyệt: chunk có hiệu lực và tiêu đề → đo SC-002 → PR.
2. US3 (P2): chunk sạch → đo SC-001 → PR.
3. US4 (P2): `contract_types` → PR; phục vụ spec 007, 011, 012.

### Gợi ý giao việc (điều phối viên quyết khi giao)

- Task logic pháp lý hoặc nhiều quy tắc (T010, T016, T018, T019, T021, T025): Opus (high) viết plan chi tiết trong
  `specs/002-ingestion-v2/notes/<task>.md` trước, rồi giao `implementer`.
- Task cơ học (T001–T009, T011, T013–T015, T020, T032): `implementer` (sonnet) hoặc Gemini trong
  Antigravity qua worktree con.
- T024, T037: cần người (người tải, người duyệt, chủ dự án).

## Notes

- Mỗi commit trên `ide/*` có trailer `Job: T0xx` và `Agent: <agent>` (hook chặn nếu thiếu).
- Không ghi văn bản luật thật vào test; test chỉ dùng dữ liệu sinh trong code.
- Không sửa `be/ingestion/loader.py`, `legal_parser.py`, `chunker.py`, collection `legal_chunks` (v1 giữ làm baseline).
