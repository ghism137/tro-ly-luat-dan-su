# Feature Specification: Ingestion v2 — hiệu lực, định danh, chunk có ngữ cảnh

**Feature Branch**: `002-ingestion-v2`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Sửa pipeline ingestion để đọc manifest v2: đưa hiệu lực (valid_from, valid_to, status) và định danh (tên chính thức, số hiệu, source_url) vào từng chunk và payload Qdrant; đưa tiêu đề Điều vào nội dung chunk, gộp chunk chỉ có tiêu đề; tách đến cấp điểm; giữ bảng; khử trùng lặp; lọc truy xuất theo as_of."

Nguồn: Doc_for_v2 file 2 (12 vấn đề, mục ưu tiên v2), file 3 (D1–D4, D7), file 4 v1.1 (mục 10: quy trình), file 5 (S14);
chuẩn dữ liệu và schema: spec 001.

**Phạm vi (chủ dự án duyệt tách ngày 2026-12-26):** từ file tải tay tới **file chunk**. Lập chỉ mục trong Qdrant và truy xuất chuyển sang [spec 012](../012-retrieval-v2/spec.md).
FR, SC, task, mục research và data-model đã chuyển giữ nguyên số ở spec 012, tại đây còn một dòng trỏ sang; không dùng lại số cũ. FR-007, FR-010, FR-035 và SC-008 có ở
cả hai spec: phần dữ liệu ở đây, phần truy xuất ở 012.

## Quy trình từ file tải tay tới manifest (chủ dự án chốt 2026-12-21)

Văn bản được **tải tay** (các cổng chính thống chặn tải tự động). Người tải chỉ làm việc với `Data/danh_muc/catalog.csv` và
`Data/nhap/{nhom}/` (`nhom` theo danh mục: `quy_pham`, `an_le`, `giai_dap`, `ban_an`), tên file bắt đầu bằng `id` = mã dòng trong danh mục. Dữ liệu nằm ngoài repo, trong `Data/` cạnh repo (`danh_muc/`, `nhap/`, `xu_ly/`, `van_ban/`; `be/data_paths.py`; spec 001, Assumptions). Mọi bước sau đó tự động, trừ bước duyệt:

| Bước | Ai | Việc | Ra |
|---|---|---|---|
| B1 Nhận file | Code | Khớp `nhap/{nhom}/{id}.*` với dòng danh mục; `file_sha256`, loại bản trùng; `.doc` → `.docx` (giữ gốc); PDF: kiểm lớp chữ; sinh `doc_id` từ `official_number`; đặt tên | bản chép đã đặt tên và `intake.json` trong `xu_ly/{id}/` |
| B2 Tách cấu trúc | Code | Phần/Chương/Mục/Điều/Khoản/Điểm; bảng Markdown; tách chú thích VBHN; trích sẵn các trường có quy luật (số hiệu, dòng "…, ngày … tháng … năm …", cơ quan ban hành) | `xu_ly/{id}/text.md` (toàn văn bản chữ, nơi agent chép câu trích), `structure.json`, giá trị `method = file_text` |
| B3 Đề xuất | Agent (Gemini trong Antigravity; Claude làm được cùng định dạng) | Đọc phần đầu văn bản, trang nguồn đã lưu (nếu có), chú thích, điều khoản thi hành; đề xuất các trường còn thiếu và quan hệ, **mỗi giá trị kèm câu trích nguyên văn** | `xu_ly/{id}/proposed.meta.json`, `proposed.relations.jsonl` (`method = agent`) |
| B4 Kiểm | Code | JSON Schema (spec 001); câu trích có trong file nguồn và khớp giá trị; kết luận tình trạng hiệu lực từ văn bản và gắn cờ khi khác danh mục (FR-026, FR-027); checklist file 4 mục 10; so văn bản ↔ danh mục, và trang nguồn đã lưu nếu có | `xu_ly/{id}/report.md` + `report.json`, hàng đợi duyệt |
| B5 Duyệt | Người (khác người tải, hoặc tự duyệt có đánh dấu, FR-017) | Xem báo cáo, sửa/chấp nhận mục bị gắn cờ, mở `source_url` xác nhận tình trạng hiệu lực, điền `verified_by` | `.meta.json`, `manifest.jsonl`, `relations.jsonl`; danh mục `da_duyet` |

Sau B5, ingestion (các User Story dưới đây) đọc `manifest.jsonl`, `relations.jsonl` và tách chunk.

**Sửa đổi 2026-12-22 (chủ dự án chốt; căn cứ `notes/parser-v1-review.md`, `notes/parser-v2-plan.md`):**
- Chunk: giữ đơn vị Điều rồi Khoản; Điều quá dài chia **theo cấu trúc**, mỗi Khoản một chunk, không cắt theo ký tự/token như v1 (FR-006). Bản chốt 2026-12-22 chia theo ngữ nghĩa; đổi ngày 2026-12-25 sau khi đo (research R20).
- Án lệ là loại tài liệu riêng (spec 001 FR-022 đến FR-025): cây cấu trúc riêng, chia chunk theo vai trò từng phần, index riêng, truy xuất trả cả gói (User Story 5, FR-019, FR-020, FR-022; spec 012 FR-021).
- `.doc`: giữ research R4 (LibreOffice; không có thì dừng), không dùng Word COM.
- Tên đương sự trong án lệ giữ như bản công bố (spec 001 FR-025).
- Lỗi của parser v1 là test mặc định của v2: `be/tests/regressions/parser_v1_cases.json`.

**Sửa đổi 2026-12-29 (chủ dự án duyệt; căn cứ research R24):**
- Câu làm văn bản khác hết hiệu lực mà thiếu quan hệ thì chặn duyệt (FR-016 ý 7).
- Khử trùng chỉ còn áp giữa văn bản gốc và VBHN của nó, và giữa các VBHN của cùng văn bản gốc (FR-007, SC-001).
- Khoản chỉ sửa luật khác thì hết hiệu lực khi mọi luật nó sửa đã hết hiệu lực (FR-037).
- Đo độ đúng của ngày hiệu lực và số quan hệ bị bỏ sót trên đáp án do người lập (SC-011).
- FR-016 tách thành ý 1 đến ý 10; câu chữ của các luật cũ giữ nguyên. Thêm ý 11 (hết hiệu lực có ngoại lệ), ý 12 (văn bản tự ghi ngày hết hiệu lực) và các từ cùng nghĩa với "ngưng" ở ý 9.
- Làm theo hai đợt: đợt 1 là văn bản quy phạm (User Story 0 đến 4); đợt 2 là án lệ, giải đáp, bản án (User Story 5, FR-019, FR-020, FR-022 đến FR-024, SC-008).

**Sửa đổi 2026-12-30 (chủ dự án duyệt; căn cứ research R25):**
- Câu ngưng hiệu lực và câu hết hiệu lực có phần "trừ" không còn dừng ở ghi chú: người duyệt ghi thành dữ liệu theo spec 001 FR-032, FR-033 (FR-016 ý 9, ý 11).
- Đọc được "có hiệu lực kể từ ngày ký" (FR-016 ý 13). Cảnh báo câu bãi bỏ nằm trong chú thích của VBHN (FR-016 ý 14).
- Văn bản thay thế chưa có trong kho thì tải thêm: `amender_not_ingested`, `possible_replacement` của IngestReport (FR-035) là danh sách cho phiên `crawl`. Chưa tải thì văn bản cũ vẫn được dùng, kèm cảnh báo.

**Sửa đổi 2026-12-30, đợt 2 (chủ dự án duyệt; căn cứ research R26):**
- Văn bản hướng dẫn khi văn bản được hướng dẫn thay đổi: code liệt kê phần tương ứng, người duyệt quyết phần nào hết; máy không tự đặt ngày hết (FR-041).
- Đọc và lưu ba dạng ngày còn thiếu: một vị trí hết trước cả văn bản (FR-016 ý 12), áp dụng từ trước ngày có hiệu lực (ý 15), văn bản khác đổi ngày hiệu lực (ý 16).
- Kiểm trên văn bản thật có ngày đặc biệt, đáp án do người lập (SC-012).

**Sửa đổi 2026-12-30, đợt 3 (chủ dự án duyệt; phiên `parser` nêu sau khi đối chiếu spec với code và văn bản mẫu):**
- Văn bản hướng dẫn không liệt kê Điều: xét theo Điều luật được dẫn trong từng Điều; các Điều không dẫn luật phải được người duyệt xác nhận (FR-041 ý 2, ý 7).
- Phần hướng dẫn có chữ mới từ ngày luật đổi trở đi thì không phải chờ xác nhận vì thay đổi đó (FR-041 ý 2).
- "Có hiệu lực … đến hết ngày …" nói về cả văn bản cũng là tự hết hiệu lực; câu nằm ở thân VBHN áp cho cả VBHN (FR-016 ý 12).
- Bản lưu trang nguồn đã ghi trong `intake.json` mà bị mất hoặc bị đổi thì không ai duyệt được (FR-017).
- Lô T024 chạy sau T079, T080, T084, T085, T090; B3 chạy nháp bằng model thật trước đó (T091).

**Sửa đổi 2026-12-30, đợt 4 (chủ dự án duyệt; căn cứ `notes/b3-dry-run.md`):**
- Câu trong thân VBHN sửa đổi, bổ sung văn bản khác được ghi thành quan hệ có source là văn bản gốc; thiếu thì cảnh báo (FR-016 ý 17).

## Clarifications

### Session 2026-12-25 (issue #98)

Hai câu về lọc lĩnh vực mềm và tìm kiếm lai chuyển sang spec 012.

### Session 2026-12-26

- Q: Có tách spec này không? → A: Có, ở file chunk đã sinh ra; phần lập chỉ mục và truy xuất thành spec 012. Án lệ, giải đáp, bản án vẫn nhập ở đây vì dùng chung quy trình B1–B5 (chủ dự án duyệt).

## User Scenarios & Testing *(mandatory)*

### User Story 0 - Xử lý một lô văn bản tải tay tới hàng đợi duyệt (Priority: P1)

Người tải thả docx vào `nhap/{nhom}/` với tên `{id}.*`, đổi `download_status = da_tai`. Chạy quy trình: B1, B2, B4
chạy bằng code; B3 do agent làm theo lời giao việc; người duyệt chỉ xem các mục bị gắn cờ.

**Why this priority**: Đây là cửa vào của mọi dữ liệu; làm tay từng trường là nguồn của lỗi dữ liệu lao động hiện tại (#3).

**Independent Test**: Lô thử 5 văn bản (1 VBHN có chú thích, 1 nghị định có phụ lục, 1 chỉ có PDF có lớp chữ, 1 file `.doc`,
1 bản trùng); chạy B1–B4; báo cáo nêu đúng: bản trùng bị loại, `.doc` được chuyển, PDF không qua OCR, chú thích tách khỏi
nội dung, mọi giá trị agent có câu trích được kiểm.

**Acceptance Scenarios**:

1. **Given** `nhap/quy_pham/` có `LD-02.docx`, **When** chạy B1, **Then** bản chép được đặt tên `145_2020_ND-CP__…docx` trong `xu_ly/LD-02/` (B5 chép vào `van_ban/lao_dong/nghi_dinh/`), `doc_id = 145_2020_ND-CP`, file gốc trong inbox không bị sửa.
2. **Given** văn bản trong `nhap/` không có `{id}.html`, **When** chạy B1–B4, **Then** văn bản không bị dừng; báo cáo có mục `status_unconfirmed` kèm `source_url` để người duyệt mở kiểm.
3. **Given** agent đề xuất `valid_from` với câu trích không có trong file được nêu, **When** chạy B4, **Then** giá trị bị loại và văn bản vào hàng đợi duyệt.
4. **Given** số hiệu trong văn bản khác `official_number` trong danh mục, **When** chạy B4, **Then** báo cáo gắn cờ "lệch danh mục".
5. **Given** chạy lại B1–B4 trên cùng inbox, **Then** kết quả giống hệt, không nhân đôi file hay dòng.
6. **Given** danh mục ghi NĐ A `con_hieu_luc`, và NĐ B có câu "Nghị định A hết hiệu lực kể từ ngày Nghị định này có hiệu lực", **When** bộ đọc xử lý B, **Then** `status` của A thành `het_hieu_luc_toan_bo`, báo cáo có cờ `status_conflict` nêu giá trị cũ, giá trị mới và câu trích.
7. **Given** danh mục ghi `chua_xac_dinh` và không văn bản nào trong kho nói về hiệu lực của văn bản đó, **When** chạy B4, **Then** `status` giữ `chua_xac_dinh`, văn bản không bị chặn vì `status`.
8. **Given** dòng danh mục `download_status = bo_qua` và trong `nhap/` có file của dòng đó, **When** chạy B1–B5 với `--all`, **Then** không có `xu_ly/{id}/`, không có chunk, báo cáo nêu file thừa.
9. **Given** văn bản B có câu "Nghị định số X hết hiệu lực kể từ ngày Nghị định này có hiệu lực" và B3 không ghi quan hệ nào tới X, **When** chạy B4, **Then** báo cáo có mục `repeal_without_relation` mức `block`, nêu vị trí, câu và số hiệu X; B chưa được duyệt.
10. **Given** câu "Luật số X đã được sửa đổi, bổ sung theo Luật số Y hết hiệu lực …", **When** chạy B4, **Then** chỉ X phải có quan hệ; Y chỉ là văn bản đã sửa X nên không bị đòi.
11. **Given** văn bản có câu "Nghị định này hết hiệu lực kể từ ngày 01/3/2027 trừ các trường hợp sau:" và B3 để trống `valid_to`, **When** chạy B4, **Then** báo cáo có hai mục mức `block`: `own_expiry_missing` và `expiry_with_exception`.

---


### User Story 1 - Mỗi chunk mang đúng thời gian hiệu lực (Priority: P1)

Mỗi chunk có `valid_from`, `valid_to` đúng tới từng Khoản, lấy từ văn bản, từ ngày hiệu lực riêng của một số Điều, Khoản, và từ quan hệ sửa đổi đã duyệt.
Văn bản đã bị thay vẫn có chunk, kèm `valid_to`. Đây là dữ liệu để truy xuất trả lời đúng theo thời điểm hỏi (spec 012 User Story 1).

**Why this priority**: Vấn đề "Chặn" số 1–2 của file 2; sai thời điểm không nhận ra được bằng mắt.

**Independent Test**: Manifest mẫu có quan hệ bãi bỏ một Điều, sửa một Khoản và một ngày hiệu lực riêng: mọi chunk có đúng `valid_from`, `valid_to`,
`amended_by_ref`; không chunk nào gộp hai đơn vị khác ngày hiệu lực.

**Acceptance Scenarios**:

1. **Given** quan hệ đã duyệt thay toàn bộ NĐ 12/2022 từ 2026-09-10, **When** chia chunk, **Then** mọi chunk của NĐ 12/2022 vẫn được sinh, có `valid_to = 2026-09-09`.
2. **Given** một Điều ngắn của VBHN có hai Khoản, quan hệ đã duyệt chỉ sửa Khoản 2 từ 2027-03-01, **When** chia chunk, **Then** hai Khoản là hai chunk; Khoản 1 giữ ngày của văn bản, Khoản 2 có `valid_from = 2027-03-01` và `amended_by_ref`.
3. **Given** VBHN có Khoản 2 đã sửa, áp dụng từ 2027-03-01, và kho không có văn bản nào chứa chữ đang áp dụng của Khoản đó, **When** chia chunk trước ngày đó, **Then** chunk Khoản 2 vẫn được sinh và IngestReport có `current_text_missing`.
4. **Given** Khoản 1 Điều 219 của luật A chỉ sửa đổi luật X, và kho có quan hệ đã duyệt "luật B thay luật X từ 2025-07-01", **When** chia chunk, **Then** các chunk của Khoản đó có `valid_to = 2025-06-30`, ở cả luật A và VBHN của A; Khoản 2 cùng Điều sửa một luật còn hiệu lực thì giữ nguyên (FR-037).
5. **Given** `effective_exceptions` ghi `d9k2` có `valid_to = 2096-12-31`, **When** chia chunk, **Then** chunk của Khoản đó có `valid_to = 2096-12-31`, các chunk khác giữ ngày của văn bản.
6. **Given** Nghị định C có `guides` tới khoản 2 Điều 54 của Luật A, và Luật B sửa khoản 1 Điều 54 từ 2097-03-01, **When** chia chunk, **Then** các chunk hướng dẫn đó của C có `guidance_pending` ghi ngày 2097-03-01, `valid_to` không đổi, IngestReport liệt kê phần này (FR-041).
7. **Given** như trên nhưng Luật B chỉ thay một cụm từ ở Điều 54 (`partial = true`), **When** chia chunk, **Then** không chunk nào của C có `guidance_pending`; IngestReport chỉ đếm riêng.
8. **Given** quan hệ `reschedules` đổi ngày có hiệu lực của Luật A từ 2097-01-01 thành 2096-08-01, **When** chia chunk, **Then** mọi chunk của A có `valid_from = 2096-08-01`, trừ vị trí có ngày riêng.
9. **Given** Thông tư E hướng dẫn Nghị định F, F bị thay từ 2097-01-01, còn E bị bãi bỏ từ 2098-01-15, **When** chưa có quyết định của người duyệt, **Then** chunk của E có `valid_to = 2098-01-14` và vẫn có `guidance_pending` ghi ngày 2097-01-01 (FR-041 ý 3).
10. **Given** Nghị định C chỉ ghi hướng dẫn "một số điều của Luật A", Điều 4 của C dẫn Điều 54 của Luật A, Điều 7 của C không dẫn luật, và Luật B sửa Điều 54 từ 2097-03-01, **When** chia chunk, **Then** chỉ chunk Điều 4 của C có `guidance_pending`; Điều 7 đã nằm trong danh sách người duyệt xác nhận khi nhập C (FR-041 ý 2, ý 7).
11. **Given** như trên nhưng Luật B thay cả Luật A, **When** chia chunk, **Then** mọi chunk của C có `guidance_pending`, kể cả Điều 7 (FR-041 ý 2).
12. **Given** Luật A bị sửa từ 2097-03-01, VBHN của Nghị định C có Khoản 1 Điều 4 được viết lại từ đúng ngày đó, Khoản 2 giữ nguyên, **When** chia chunk, **Then** chunk Khoản 1 không có `guidance_pending`, chunk Khoản 2 có (FR-041 ý 2).

---

### User Story 2 - Chunk đủ dữ liệu để dựng trích dẫn (Priority: P1)

Từ mỗi chunk lấy được tên văn bản chính thức, số hiệu, Điều (kèm tên Điều)/Khoản/Điểm và đường dẫn nguồn chính thống. Phần đưa cho LLM và hiển thị: spec 012 User Story 2.

**Why this priority**: Vấn đề 5–6 của file 2; luật sư cần đối chiếu bản gốc.

**Independent Test**: Lấy ngẫu nhiên 50 chunk trong file chunk, nối với meta theo `doc_id`; 100% có `short_name`, `official_number`, `article_title` (trừ phần mở đầu/phụ lục) và `source_url`.

**Acceptance Scenarios**:

1. **Given** Điều 36 BLLĐ được chia theo Khoản, **When** sinh chunk Khoản 2, **Then** chunk có `article_title` là tên Điều 36, và `content` là nguyên văn Khoản 2, không chèn tên Điều.

---

### User Story 3 - Chunk sạch, không trùng, đúng cấu trúc (Priority: P2)

Index không còn chunk chỉ là tiêu đề, không có bản trùng nguyên văn giữa văn bản gốc và VBHN của nó; Khoản/Điểm có liên kết tới Điều cha; bảng (mức
lương, mức phạt) giữ được cấu trúc hàng/cột; văn bản có số Điều không đơn điệu bị chặn và báo lại (S14).

**Why this priority**: Vấn đề 4, 7, 9, 10, 11 của file 2; ảnh hưởng chất lượng truy xuất cho rà soát hợp đồng.

**Independent Test**: Chạy bộ đo dữ liệu sau ingest và so với số đo file 2.

**Acceptance Scenarios**:

1. **Given** Điều có tiêu đề và 3 khoản, **When** ingest, **Then** không có chunk nào chỉ chứa dòng tiêu đề; mỗi chunk khoản có `parent_chunk_id` là mã của Điều chứa nó, và lấy lại được đủ các chunk của Điều đó.
2. **Given** một văn bản có số Điều nhảy ngược mà người duyệt chưa giải thích, **When** ingest, **Then** văn bản bị chặn và có báo cáo.
3. **Given** file Word có ảnh nằm trong Khoản 2 Điều 5, **When** ingest, **Then** văn bản bị chặn, báo cáo nêu `d5k2`; người duyệt ghi lý do cho qua trong `review.json` thì văn bản ra chunk (FR-033).
4. **Given** văn bản mẹ bị chặn và file phụ lục của nó đọc được, **When** ingest, **Then** phụ lục cũng bị chặn, lý do nêu văn bản mẹ (FR-034).
5. **Given** hai nghị định không liên quan cùng có một Khoản giống hệt nhau, **When** chia chunk, **Then** cả hai chunk đều còn, IngestReport đếm một nhóm trùng chữ (FR-007).

---

### User Story 4 - Gắn thẻ điều luật quy định nội dung bắt buộc của hợp đồng (Priority: P2)

Các điều quy định nội dung, hình thức hoặc điều kiện của hợp đồng mang thẻ `contract_types` (D7), để spec 012 lấy được checklist theo loại hợp đồng
cho spec 007 và 011. Mỗi mục ghi mức độ, vì luật viết khác nhau: có điều ghi "phải" (Điều 21 BLLĐ 2019), có điều chỉ ghi "có thể
có" (Điều 398 BLDS 2015).

**Independent Test**: Trong file chunk, các chunk mang `contract_types = hd_lao_dong` đúng là các điều đã ghi trong `contract_requirements.json`, ở cả văn bản gốc và VBHN.

**Acceptance Scenarios**:

1. **Given** mục `hd_lao_dong` dẫn Điều 21 BLLĐ 2019 đã duyệt, **When** chia chunk, **Then** các chunk của Điều 21 trong văn bản gốc và trong VBHN đều mang thẻ `hd_lao_dong`.
2. **Given** một mục dẫn Điều 398 BLDS 2015, **When** kiểm dữ liệu, **Then** mục đó có mức `nen_co`, không bao giờ là `bat_buoc`.

---

### User Story 5 - Nhập án lệ (Priority: P2)

**Đợt 2** (chủ dự án duyệt 2026-12-29): làm sau khi phần văn bản quy phạm (User Story 0 đến 4) chạy xong lô T024.

Người tải thả án lệ (docx và trang án lệ đã lưu) vào `nhap/an_le/` (`AL-….*`). Quy trình B1–B5 nhận biết án lệ, tách các mục (Nguồn, Vị
trí, Khái quát, Quy định liên quan, Từ khóa, Nội dung vụ án, Nhận định, Quyết định, Nội dung án lệ), sinh meta `precedent`
và chunk theo vai trò. Truy xuất cả gói của án lệ khớp: spec 012 User Story 5.

**Why this priority**: Án lệ cho biết Tòa đã xử một tình huống cụ thể ra sao; là căn cứ cho sinh giả thuyết và cho giả thuyết
cảnh báo khi rà soát, soạn hợp đồng. Nhưng án lệ không phải văn bản quy phạm, nên phải tách khỏi kho luật và luôn hiện kèm
lập luận, kết quả của vụ gốc: một vụ mới giống bề ngoài vẫn có thể xử khác nếu yếu tố quyết định khác.

**Independent Test**: Án lệ 04/2016/AL (đã có, `nhap/an_le/AL-04-2016.docx`) và một án lệ tổng hợp tên giả có đánh số đoạn [n] trong test:
đủ 9 mục, đoạn nhận định được trích trong Nội dung án lệ được đánh dấu, chunk đạt `chunk.schema.json`.

**Acceptance Scenarios**:

1. **Given** án lệ 04/2016/AL, **When** chạy B2, **Then** `structure.json` có đủ các mục; câu "Hội đồng Thẩm phán … nhận định:" mở phần Nhận định dù không phải dòng tiêu đề; câu "Bởi các lẽ trên, căn cứ …" thuộc Quyết định.
2. **Given** án lệ thiếu mục Khái quát hoặc Nội dung án lệ, **When** chạy B2, **Then** văn bản dừng với lý do, không đoán.
3. **Given** đoạn trong Nội dung án lệ trùng một đoạn nhận định, **When** chia chunk, **Then** chunk chứa đoạn đó có `is_precedent_holding = true` và không bị gộp với đoạn nhận định khác.

### Edge Cases

- Điều bị sửa ở thời điểm khác văn bản: `valid_from/valid_to` cấp chunk ghi đè cấp văn bản.
- VBHN và văn bản gốc cùng có trong kho: người tải có thể tải cả hai, không bị coi là trùng; cả hai đều ra chunk (chọn bản nào khi truy xuất: spec 012 FR-007).
- Dòng "Tải một phần" mà người tải nộp toàn văn, hoặc tải lại văn bản đã có: nhận bình thường, xử lý theo data-model §12.
- Văn bản `chua_co_hieu_luc`: vẫn chia chunk, `valid_from` là ngày sắp áp dụng (cách trả: spec 012 FR-004).
- Văn bản `het_hieu_luc_mot_phan`: cả văn bản được dùng như còn hiệu lực, riêng Điều/Khoản đã bị bãi bỏ hoặc thay theo quan hệ đã duyệt có `valid_to`.
- Văn bản gốc được bổ sung, hoặc bị sửa ở một điểm hay một cụm từ, mà kho chưa có VBHN gộp phần đó: chunk cũ không bị đặt `valid_to`, vì phần còn lại còn áp dụng (research R12); trả kèm quy định sửa đổi: spec 012 FR-004.
- Dòng `bo_qua` có file trong `nhap/`: không xử lý, không xóa file, nêu tên file trong báo cáo (FR-028).
- Các căn cứ của bộ đọc trái nhau: không kết luận, giữ giá trị danh mục, gắn cờ để người duyệt quyết.
- Không thấy căn cứ nào về hiệu lực: không được suy ra "còn hiệu lực"; giữ giá trị danh mục.
- Có quy định sắp hiệu lực mà kho không có bản đang áp dụng của cùng vị trí: vẫn ra chunk, IngestReport có `current_text_missing` (FR-035).
- Chia chunk lại nhiều lần cho cùng kết quả (id xác định).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Ingestion MUST đọc văn bản từ `manifest.jsonl` (spec 001) thay vì suy metadata từ tên thư mục/tên file; bỏ `status = in_force` gán cứng.
- **FR-002**: Mỗi chunk MUST đạt `contracts/chunk.schema.json` của spec 001 (chunk_id dạng `{doc_id}#d{dieu}k{khoan}p{diem}[~{n}]`, article_title, parent_chunk_id, valid_from, valid_to, has_table, groups, domain, contract_types, content_hash, char_start/char_end, cross_refs).
- **FR-003**: chuyển sang spec 012, cùng số.
- **FR-004**: chuyển sang spec 012, cùng số.
- **FR-005**: Nội dung đưa cho LLM MUST có tiêu đề Điều (và tên Chương/Mục nếu có); chunk chỉ có tiêu đề MUST được gộp. Tiêu đề được ghép lúc dựng chữ cho embedding và LLM, không chèn vào `content` (bước ghép: spec 012 T030, T031): `content` MUST là nguyên văn của `text.md` tại `char_start`–`char_end` (chủ dự án chốt 2026-12-25), chỉ khác ở chỗ bỏ dấu chú thích và lặp hàng tiêu đề của bảng bị chia (FR-006).
- **FR-006**: Đơn vị chunk mặc định là Điều. Điều dài hơn `CHUNK_MAX_CHARS` (mặc định 2000) MUST được chia theo cấu trúc, bằng quy tắc, không gọi model: mỗi Khoản một chunk; Khoản ngắn hơn `CHUNK_MIN_CHARS` (mặc định 250) gộp với Khoản kề khi tổng không quá `CHUNK_MAX_CHARS`, không gộp được thì giữ chunk nhỏ kèm cảnh báo; Khoản không dài hơn `CHUNK_MAX_CHARS` không bao giờ bị cắt. Khoản dài hơn: tách riêng từng ví dụ, rồi cắt ở đầu điểm, đoạn, câu. Ví dụ, công thức kèm phần "Trong đó", bảng kèm tên bảng là **khối liền**: không cắt khi không dài hơn `CHUNK_SOLID_MAX_CHARS` (mặc định 3000) (chủ dự án chốt 2026-12-25). Bảng dài hơn mức đó chỉ được cắt **giữa hai hàng**, hàng tiêu đề lặp lại ở mọi mảnh (chủ dự án chốt 2026-12-25). Phụ lục dài hơn `CHUNK_MAX_CHARS` chia theo đề mục (I., II., "Mẫu số N"), rồi mục đánh số, rồi đoạn và hàng bảng, không chia theo Điều/Khoản. Trong văn bản sửa đổi, Khoản dài hơn `CHUNK_MAX_CHARS` được cắt thêm ở đầu Điều, Khoản, điểm nằm trong phần trích “…”; các đơn vị được trích không có locator riêng. Tên Điều hoặc câu dẫn ngắn không đứng riêng thành chunk: khi nó cộng với Khoản vừa ngưỡng mà vượt ngưỡng thì giữ chung và ghi cảnh báo (chủ dự án chốt 2026-12-25). Ngoại lệ: câu dẫn khác ngày hiệu lực với đơn vị con đầu tiên thì là chunk riêng (FR-031). Mọi chunk mang tiêu đề Điều (FR-005), locator dạng khoảng khi gồm nhiều Khoản (`d36k2-k4`), ghi `chunk_method`; các mảnh của cùng một đơn vị có `chunk_id` khác nhau nhờ hậu tố `~{n}` (spec 001 FR-020). Cùng đầu vào, cùng `parser_version` và cùng các ngưỡng MUST cho cùng ranh giới. Giữ bảng ở dạng có cấu trúc; bảng lấy từ PDF là chữ thô nên MUST có cảnh báo để người duyệt xem (research R5). Căn cứ chọn cách chia và số đo: research R20. Phần Nhận định của án lệ vẫn chia theo ngữ nghĩa (FR-020, research R17).
- **FR-007**: Ingestion MUST khử trùng theo `content_hash` và `file_sha256`. Trùng được xử lý theo trạng thái, không xóa file nào (data-model §12): cùng văn bản nhiều file thì chọn theo dạng file; văn bản gốc và VBHN thì giữ cả hai. Trùng `content_hash` chỉ xét giữa **hai văn bản khác nhau**; đoạn lặp trong cùng một văn bản MUST được giữ, vì bỏ đi thì chỗ chứa nó mất chữ, ví dụ các mẫu biểu trong một phụ lục mở đầu giống hệt nhau (chủ dự án duyệt 2026-12-27). Hai văn bản đó MUST **cùng họ**: một bên là `consolidates` của bên kia, hoặc hai VBHN có cùng `consolidates`; phần chữ bị bỏ vẫn lấy được ở văn bản giữ lại. Hai văn bản không cùng họ mà có đoạn giống nhau thì MUST giữ cả hai, vì mỗi đoạn là căn cứ của một văn bản khác; IngestReport chỉ đếm (chủ dự án duyệt 2026-12-29). Không để hai văn bản cùng chiếm top-k cho một quy định: spec 012 FR-007. Hàm so **vị trí giao nhau** (research R14, chủ dự án duyệt 2026-12-26) làm ở spec này, vì cả hai spec dùng.
- **FR-008**: Ingestion MUST kiểm tra cấu trúc (số Điều/Khoản/Điểm tăng liên tục) và chặn văn bản vi phạm không có giải thích. B2 MUST ghi mọi lỗi chặn vào `errors` của `structure.json` rồi chạy tiếp; B4 đưa từng lỗi vào hàng đợi duyệt, mã `structure_error`, mức `block`. Giải thích MUST do người ghi trong `review.json` (`accept` kèm `note`). Cột `notes` của danh mục MUST NOT được coi là lời giải thích, vì cột này dùng cho nhiều việc khác. Agent và code MUST NOT tự ghi giải thích để văn bản qua kiểm tra (chủ dự án chốt 2026-12-25). B5 MUST ghi từng lỗi đã được giải thích kèm nguyên văn lời giải thích vào `accepted_issues` của meta (spec 001 `document-meta.schema.json`); bước chia chunk MUST chỉ bỏ qua lỗi trùng `code` và `detail` với một mục ở đó, lỗi khác vẫn chặn, và MUST NOT đọc `notes` của meta thay cho trường này (chủ dự án chốt 2026-12-25).
- **FR-009**: chuyển sang spec 012, cùng số.
- **FR-010**: Hệ thống MUST lưu danh sách điều luật gắn `contract_types` dạng dữ liệu được duyệt. Mỗi dòng ghi `doc_id` của văn bản gốc; thẻ MUST được gắn cho chunk của văn bản đó và của mọi VBHN hợp nhất nó (`consolidates`), và MUST NOT mất khi khử trùng (FR-007; chủ dự án duyệt 2026-12-26). Mỗi dòng MUST ghi `loai` (`noi_dung`, `hinh_thuc`, `dieu_kien`), `muc_do` (`bat_buoc`, `nen_co`, `cam`), câu trích nguyên văn cho thấy mức độ đó và người duyệt; `bat_buoc` chỉ dùng khi luật ghi là phải có. Dòng thiếu người duyệt MUST NOT được dùng. Lấy checklist theo `as_of`: spec 012 FR-010.
- **FR-011**: chuyển sang spec 012, cùng số.
- **FR-012**: B1 MUST nhận file từ `Data/nhap/{nhom}/`, `nhom` là `quy_pham` (`catalog.csv`), `an_le`, `giai_dap` hoặc `ban_an`; không có thư mục riêng cho từng văn bản (chủ dự án chốt 2026-12-23). Riêng `quy_pham` chia theo mảng, là hai chữ đầu của mã: `LD/`, `HN/`, `DD/`, `CH/`; B1 tìm cả trong thư mục con. File khớp với dòng danh mục qua mã ở đầu tên: `{id}.pdf`, `{id}_2.html`, `{id}_pl01.docx` (phụ lục riêng, FR-034); file không khớp mã nào thì báo, không đoán. Văn bản công bố thành nhiều file thì đặt tên `{id}_p1.docx`, `{id}_p2.docx`, …: B1 nhận đủ các phần (đánh số liền từ 1, cùng đuôi file), thiếu phần thì dừng; B2 nối chữ theo thứ tự thành một `text.md`, đánh lại dấu chú thích cho khỏi trùng. Dòng "(Xem tiếp Công báo số …)" ở cuối phần trước, và phần đầu trang tới hết dòng "(Tiếp theo Công báo số …)" ở đầu phần sau không phải chữ của văn bản: bỏ khỏi `text.md` và ghi lại chữ đã bỏ. Mỗi chỗ nối MUST có cảnh báo để người duyệt xem. Hai file chữ ngang nhau (cùng hạng ở data-model §12) mà khác nội dung thì chặn duyệt, không tự chọn (chủ dự án duyệt 2026-12-27). Dòng đã duyệt (`da_duyet`) chỉ được nhận lại khi người chạy nêu đúng mã, để thay file; `--all` bỏ qua. Trong lúc chờ duyệt lại, kho và danh mục giữ nguyên bản đã duyệt; thay file phải được người duyệt xác nhận (data-model §12) (chủ dự án duyệt 2026-12-28). Không sửa file trong inbox. Thiếu docx (hoặc PDF khi không có bản chữ), hoặc dòng danh mục thiếu `source_url` thì dừng ở B1. Bản lưu trang nguồn không bắt buộc (spec 001 FR-013): thiếu thì chạy tiếp.
- **FR-013**: B1 MUST chuyển `.doc` sang `.docx` (giữ file gốc), xử lý PDF theo kết quả FR-025 (`chu`: trích bằng code, `text_source = pdf_text`; `scan`, `scan_co_chu`, `loi_font`, `lan_lon`: `text_source = ocr`, chuyển spec 009; chưa có kết quả, hoặc code và model khác nhau mà người duyệt chưa quyết: dừng), sinh `doc_id` từ `official_number` theo quy tắc spec 001 và đặt tên, đặt thư mục theo spec 001.
- **FR-014**: B2 MUST tách cấu trúc bằng code, không gọi LLM; trích sẵn bằng code các trường có quy luật (số hiệu, ngày ban hành, cơ quan ban hành, người ký) với `method = file_text` và câu trích.
- **FR-015**: B3 MUST chạy được bởi agent trong IDE (Gemini trong Antigravity) mà không cần khóa API: lời giao việc chuẩn là skill `.Agent/skills/intake-b3/SKILL.md` (gọi `intake-b3 <id>`); agent chỉ ghi vào `xu_ly/{id}/proposed.*`, không ghi `manifest.jsonl`, `relations.jsonl` hay file trong thư mục lĩnh vực.
- **FR-016**: B4 MUST kiểm theo spec 001 (schema, câu trích, quan hệ) và đối chiếu nội dung văn bản với dòng danh mục, và với trang nguồn đã lưu nếu có.
  - (ý 1) `status` lấy từ kết luận của bộ đọc khi có (FR-026), không có thì từ cột `status` của danh mục. Giá trị danh mục mà máy không đối chiếu được thì B4 đưa vào hàng đợi mã `status_unconfirmed` (chặn duyệt) kèm `source_url`, tới khi người duyệt mở link xác nhận; riêng `chua_xac_dinh` không sinh mã này; mọi chỗ lệch vào hàng đợi duyệt kèm lý do.
  - (ý 2) B4 tính `relation_id` cho quan hệ B3 đề xuất; câu trích của quan hệ phải chứa số hiệu văn bản kia, và `effective_from` bằng ngày trong câu trích, hoặc bằng `valid_from` đã kiểm của văn bản source khi câu không có ngày. Riêng quan hệ `guides`, khi văn bản hướng dẫn chỉ gọi luật bằng tên, không ghi số hiệu ở chỗ nào: câu trích được nêu tên luật thay số hiệu, với đủ ba điều kiện: văn bản có câu căn cứ ghi tên và ngày ban hành của luật đó; tên khớp đúng một luật trong danh mục; năm trong số hiệu của luật khớp năm ban hành ở câu căn cứ. Nhiều luật trong danh mục trùng tên thì chọn luật có năm trong số hiệu khớp năm đó; vẫn còn hơn một luật thì không nhận (chủ dự án duyệt 2027-01-01). Thiếu một điều kiện thì không nhận. Quan hệ khác vẫn phải có số hiệu (chủ dự án duyệt 2026-12-31).
  - (ý 3) Hai trường hợp được lấy thêm căn cứ từ chính văn bản đang xét, câu trích vẫn giữ nguyên (chủ dự án duyệt 2026-12-27): (a) câu trích không nêu số hiệu nào (khoản của văn bản sửa đổi nhiều điều): số hiệu lấy từ tên Điều hoặc câu dẫn gần nhất của đơn vị chứa câu trích, và ở đó phải nêu số hiệu văn bản kia; (b) câu trích là chú thích của VBHN, không có ngày, và văn bản source chưa có trong kho: ngày lấy từ phần mở đầu của chính VBHN, ở đoạn nêu số hiệu văn bản source kèm ngày có hiệu lực; đoạn đó nêu nhiều ngày hiệu lực thì không dùng.
  - (ý 4) Câu trích chỉ nói thay, bỏ hoặc bổ sung cụm từ thì B4 tự ghi `partial = true` (spec 001 FR-017); B4 không đổi `true` của B3 thành `false` (chủ dự án duyệt 2026-12-27).
  - (ý 5) Dấu chú thích đặt ở tên Chương, Mục: chú thích chỉ sửa tên thì quan hệ nhắm vào Điều đầu tiên dưới tên đó, kèm `partial = true`; chú thích sửa đổi, bổ sung hoặc bãi bỏ cả Chương, Mục thì mỗi Điều dưới tên đó một quan hệ (chủ dự án duyệt 2026-12-27).
  - (ý 6) VBHN có chú thích sửa đổi, bổ sung, thay thế hoặc bãi bỏ mà chưa có quan hệ tương ứng MUST bị chặn duyệt (mã `amendment_without_relation`), vì đoạn đã sửa sẽ mang ngày của văn bản gốc (chủ dự án chốt 2026-12-25, #93).
  - (ý 7) Văn bản có câu làm một văn bản khác, hoặc một phần của nó, hết hiệu lực ("hết hiệu lực", "bãi bỏ", "thay thế", "được thay thế bằng") kèm số hiệu mà chưa có quan hệ `repeals` hoặc `replaces` tương ứng MUST bị chặn duyệt (mã `repeal_without_relation`), vì thiếu quan hệ thì văn bản đã hết vẫn bị trả như đang áp dụng. Xét mọi Điều của văn bản, không chỉ Điều có nhãn `hieu_luc`; không xét phần trích “…”, chú thích và câu chỉ thay hoặc bỏ cụm từ. Số hiệu chỉ nêu lịch sử sửa đổi của văn bản bị bãi bỏ ("đã được sửa đổi, bổ sung … theo Luật số Y") thì không đòi quan hệ. Câu nêu Điều, Khoản cụ thể thì quan hệ không có vị trí MUST NOT được coi là tương ứng, vì nó làm cả văn bản kia hết hiệu lực. VBHN cũng bị kiểm: quan hệ có source là văn bản gốc (`consolidates`), câu trích lấy từ VBHN, ngày là `valid_from` của VBHN khi câu không ghi ngày. Người duyệt thêm quan hệ, hoặc `drop` kèm `note` khi câu không làm văn bản đó hết hiệu lực; không `accept` được. Câu chỉ nêu tên mà không có số hiệu thì cảnh báo (chủ dự án duyệt 2026-12-29). `drop` một quan hệ B3 đã ghi mà câu bãi bỏ vẫn còn, không thêm quan hệ đúng thay vào, thì B5 MUST từ chối, kể cả khi có `note`: ghi sai ngày hay vị trí thì thêm dòng đúng bằng `add_relations` trong cùng `review.json`; câu không bãi bỏ gì thì bỏ dòng đó khỏi file của B3, chạy lại B4 rồi `drop` mục `repeal_without_relation` kèm `note` (chủ dự án duyệt 2026-12-30).
  - (ý 8) `amends`, `supplements` không nêu vị trí đích và không có `partial` thì chặn duyệt (mã `amendment_without_position`): người duyệt điền vị trí, bỏ quan hệ, hoặc `accept` là "biết có sửa, chưa rõ chỗ". Đã `accept` thì quan hệ không đổi ngày của chunk nào (research R12), `amends` làm `status` thành `het_hieu_luc_mot_phan` (research R19), và IngestReport nêu ở `amendment_position_unknown`.
  - (ý 9) Văn bản có câu ngưng hiệu lực một văn bản hoặc quy định (B3 ghi vào `conflicts`, `field = suspends`), hoặc trang nguồn đã lưu ghi "Ngưng hiệu lực", thì chặn duyệt bằng mã `suspension`, hết khi người duyệt ghi quan hệ `suspends` (spec 001 FR-032), không `accept` được (sửa 2026-12-30). Các cách viết "ngừng", "đình chỉ", "tạm ngưng", "tạm ngừng", "tạm đình chỉ" (có hoặc không có chữ "việc") trước "hiệu lực", "thi hành", "áp dụng" một văn bản hoặc quy định MUST được xử lý như "ngưng"; đình chỉ thi hành án, đình chỉ vụ án thì không tính (chủ dự án duyệt 2026-12-29).
  - (ý 10) Câu trích của `consolidated_through` nêu số hiệu mà giá trị không có thì cảnh báo (chủ dự án duyệt 2026-12-28).
  - (ý 11) Câu làm một văn bản hết hiệu lực mà có phần ngoại lệ ("hết hiệu lực …, trừ trường hợp …") thì chặn duyệt (mã `expiry_with_exception`) tới khi ngoại lệ được ghi theo spec 001 FR-033; `accept` không dùng được (sửa 2026-12-30). Áp cho cả câu nói về văn bản khác và câu văn bản nói về chính nó. Ngày hết hiệu lực vẫn áp cho cả văn bản; truy xuất trả phần còn áp dụng với nhãn riêng (spec 012 FR-039) (chủ dự án duyệt 2026-12-29, sửa 2026-12-30).
  - (ý 12) Văn bản có câu nói chính nó hết hiệu lực ("Nghị định này hết hiệu lực kể từ ngày …") mà `valid_to` trống thì chặn duyệt (mã `own_expiry_missing`), vì thiếu ngày thì văn bản vẫn bị trả sau khi đã hết. Người duyệt điền `valid_to` kèm câu trích, hoặc `drop` kèm `note` khi câu không nói vậy; không `accept` được. Không xét phần trích “…” và chú thích (chủ dự án duyệt 2026-12-29). Câu nói về một vị trí của chính văn bản ("Khoản … của Nghị định này có hiệu lực từ ngày … đến hết ngày …") cũng bị chặn, tới khi mục của vị trí đó trong `effective_exceptions` có `valid_to` (spec 001 FR-031). Câu ghi hết hiệu lực theo một sự kiện, không có ngày, thì `drop` kèm `note` (chủ dự án duyệt 2026-12-30). "Nghị định này có hiệu lực từ ngày … đến hết ngày …" nói về cả văn bản cũng bị chặn như câu "hết hiệu lực". Chỉ xét khi chủ ngữ là chính văn bản, không xét câu nói về giấy phép, chứng chỉ, hợp đồng. "Đến hết ngày X" thì `valid_to` là X; "hết hiệu lực kể từ ngày X" thì `valid_to` là ngày liền trước X. Câu ở thân VBHN nói về văn bản gốc và áp cho cả VBHN: bản ghi của VBHN và của văn bản gốc (khi có trong kho) mỗi bên MUST có `valid_to` riêng, nếu không thì quy định đã hết vẫn bị trả qua VBHN (chủ dự án duyệt 2026-12-30). "Có hiệu lực … đến ngày X", không có chữ "hết", thì X vẫn là ngày cuối còn hiệu lực, như "đến hết ngày X". "Nghị định này được áp dụng (hoặc được thực hiện) đến hết ngày X" cũng là câu nói văn bản hết hiệu lực, chặn khi thiếu ngày. Câu nằm trong ví dụ ("Ví dụ: Nghị định này hết hiệu lực …") thì không xét (chủ dự án duyệt 2026-12-31). "Khoản 1 Điều này có hiệu lực đến hết ngày X" cũng bị chặn: "Điều này", "Khoản này" không kèm tên văn bản khác là vị trí của chính văn bản. Khi chủ ngữ là chính văn bản hoặc vị trí của nó, các dạng sau cũng bị chặn, và B4 MUST nhận `valid_to` tương ứng: "đến hết năm N" là ngày 31/12/N; "chấm dứt hiệu lực từ ngày X", "không còn hiệu lực từ ngày X" là ngày liền trước X; "có giá trị đến hết ngày X", "được áp dụng đến ngày X" là X. Ví dụ chỉ tính một câu: câu đứng sau nó trên cùng dòng vẫn được xét (chủ dự án duyệt 2027-01-02). Câu ngoài phần trích “…”, chú thích và ví dụ, có cụm "hết / chấm dứt / không còn hiệu lực" hoặc "hiệu lực / áp dụng / thực hiện / có giá trị … đến (hết, trước) ngày, tháng, năm", có ngày tháng hoặc năm, có nhắc "… này" hoặc một Điều, khoản, mà chưa có mục nào của B4 hay quan hệ nào ứng với nó, thì cảnh báo `checklist`, nêu câu và vị trí; không chặn. Cảnh báo này không suy chủ ngữ (chủ dự án duyệt 2027-01-02).
  - (ý 13) Văn bản ghi có hiệu lực "kể từ ngày ký", "kể từ ngày ký ban hành" hoặc "kể từ ngày ban hành" thì B4 điền `valid_from` = `issued_date` đã có căn cứ, giữ câu trích đó (spec 001 FR-014). `issued_date` trống thì `valid_from` cũng trống và vẫn báo `missing_required` (chủ dự án duyệt 2026-12-30).
  - (ý 14) Chú thích của VBHN có câu làm một văn bản khác hết hiệu lực kèm số hiệu, mà kho chưa có quan hệ tương ứng, thì cảnh báo (`checklist`), nêu câu và số hiệu; không chặn, vì câu đó là của văn bản sửa đổi, và ý 7 sẽ chặn khi nhập chính văn bản sửa đổi (chủ dự án duyệt 2026-12-30).
  - (ý 15) Văn bản có câu cho áp dụng hoặc thực hiện từ một ngày sớm hơn `valid_from` ("Các chế độ … được thực hiện từ ngày …") mà `retroactive` của meta chưa có mục tương ứng (spec 001 FR-035) thì chặn duyệt (mã `retroactive_missing`), vì thiếu thì việc xảy ra trong khoảng ngày đó bị trả theo quy định cũ. Xét Điều mang nhãn `hieu_luc`, `chuyen_tiep` và ba Điều cuối; không xét ví dụ, phần trích “…” và chú thích. Hết khi có mục đó, hoặc `drop` kèm `note`; không `accept` được (chủ dự án duyệt 2026-12-30).
  - (ý 16) Văn bản sửa Điều về hiệu lực thi hành của văn bản khác, hoặc có câu điều chỉnh thời điểm có hiệu lực, lùi hiệu lực, kéo dài thời hạn áp dụng của văn bản khác, mà chưa có quan hệ `reschedules` (spec 001 FR-036) thì chặn duyệt (mã `reschedule_missing`), gỡ như ý 15. Câu chỉ trao thẩm quyền ("trường hợp Quốc hội quyết định kéo dài …") không phải là đổi ngày (chủ dự án duyệt 2026-12-30).
  - (ý 17) Câu trong thân VBHN (không phải chú thích) sửa đổi, bổ sung một văn bản khác là của văn bản gốc: ghi quan hệ `amends`, `supplements` có source là văn bản gốc (`consolidates`), câu trích lấy từ VBHN, ngày là `valid_from` của VBHN khi câu không ghi ngày, như ý 7. Các luật khác của quan hệ sửa đổi (ý 2 đến ý 4, ý 8) áp dụng như thường. Câu kèm số hiệu mà chưa có quan hệ tương ứng thì cảnh báo (`checklist`), nêu câu và số hiệu; không chặn. Không xét phần trích “…” (chủ dự án duyệt 2026-12-30).
- **FR-017**: B5 MUST là bước duy nhất ghi `.meta.json`, `manifest.jsonl`, `relations.jsonl`, đổi `download_status = da_duyet` và cập nhật `status` trong danh mục theo FR-027. Người duyệt nên khác người tải. Trùng người tải thì chỉ duyệt được khi người đó nêu rõ là tự duyệt (`--tu-duyet`), và meta ghi `self_approved = true` (spec 001 FR-011); không nêu thì từ chối. Cột `assignee` trống thì vẫn từ chối (chủ dự án duyệt 2026-12-28). Văn bản `priority = P0` tự duyệt mà `xu_ly/{id}/` không có bản lưu trang nguồn thì từ chối (spec 001 FR-011) (chủ dự án duyệt 2026-12-29). Bản lưu đã ghi trong `intake.json` mà không còn trong `xu_ly/{id}/`, rỗng, hoặc khác mã băm B1 đã ghi thì B5 MUST từ chối mọi người duyệt và nêu lý do, vì báo cáo B4 đã dùng bản đó làm căn cứ. Đặt lại đúng file cũ (cùng mã băm) thì duyệt tiếp được; không còn file cũ thì chạy lại từ B1 (chủ dự án duyệt 2026-12-30). `intake.json` cũ chưa có mã băm: bản lưu còn và không rỗng thì duyệt được, mất hoặc rỗng thì từ chối (chủ dự án duyệt 2026-12-30).
- **FR-018**: B1, B2, B4 MUST chạy offline (không mạng, không model, không khóa API), xác định (cùng đầu vào → cùng kết quả) và chạy lại an toàn.
- **FR-019**: B1 MUST nhận án lệ từ `Data/nhap/an_le/` khớp dòng `an_le.csv` (spec 001 FR-022); B2 MUST nhận biết án lệ (dòng danh mục và dòng đầu "Án lệ số NN/YYYY/AL" phải khớp, lệch thì dừng) và tách theo cây án lệ (data-model §10), không theo Điều/Khoản.
- **FR-020**: Chunk án lệ MUST chia theo vai trò: phần giới thiệu thành một chunk thẻ án lệ (theo cấu trúc; chia đệ quy chỉ khi vượt ngưỡng); Nội dung vụ án theo mốc trình bày (nguyên đơn, bị đơn, người liên quan, sơ thẩm, phúc thẩm, kháng nghị) rồi chia đệ quy theo đoạn, câu; Nhận định chia theo ngữ nghĩa trên đơn vị đoạn, đoạn được trích trong Nội dung án lệ luôn là ranh giới; Quyết định một chunk (chỉ tách theo mục khi vượt ngưỡng); Nội dung án lệ một chunk, không bao giờ chia, giữ nguyên văn. Mỗi chunk ghi `part_role`.
- **FR-021**: chuyển sang spec 012, cùng số.
- **FR-022**: `precedent.quy_dinh_lien_quan` MUST được nối sang `doc_id` và locator khi văn bản có trong kho (văn bản đã hết hiệu lực vẫn nối, kèm `status`), để spec 012 đi được từ Điều luật sang án lệ.
- **FR-023**: Giải đáp vướng mắc (spec 001 FR-026) MUST được tách theo phần và câu hỏi–đáp (data-model §11), mỗi cặp hỏi–đáp một chunk, chỉ các phần thuộc phạm vi dân sự ra chunk; giải đáp dạng PDF scan đi qua OCR (spec 009) rồi dừng chờ người duyệt đối chiếu toàn văn từng từ, xong mới sang B2 (spec 001 FR-026); viện dẫn trong câu trả lời được nối sang văn bản trong kho và B4 gắn cờ khi điều luật được viện dẫn đã hết hiệu lực.
- **FR-024**: Bản án công bố (spec 001 FR-027) MUST dùng lớp bản án của bộ tách án lệ (data-model §10), không viết bộ tách riêng; chunk như phần tương ứng của án lệ (thứ hạng khi truy xuất: spec 012 FR-021).
- **FR-025**: Sau khi người tải nộp file và trước B2, mỗi file trong `Data/nhap/` MUST được kiểm dạng file: code đo trước (đuôi thật, số trang, số ký tự mỗi trang, tỷ lệ ký tự tiếng Việt), rồi một model nhẹ xem mẫu (trang đầu, giữa, cuối và đoạn chữ trích được), không đọc toàn văn. Kết quả là một trong: `chu` (trích chữ được), `scan` (cần OCR), `scan_co_chu` (ảnh scan kèm lớp chữ do máy khác OCR, không dùng lớp chữ đó, vẫn OCR và đối chiếu), `lan_lon` (trang có chữ, trang là ảnh; ghi số trang cần OCR), `loi_font` (có lớp chữ nhưng vỡ), `doc_cu` (file .doc, chuyển docx rồi kiểm lại), `hong` (rỗng, không mở được, sai văn bản), kèm lý do một câu. Model chỉ phân loại, không chép hay sửa nội dung; code và model khác kết quả thì gắn cờ cho người duyệt.
- **FR-026**: Bộ đọc văn bản MUST tự xác định tình trạng hiệu lực của từng văn bản, không dựa vào danh mục (chủ dự án chốt 2026-12-24). B2/B3 trích điều khoản thi hành và chú thích VBHN kèm câu trích; B4 kết luận bằng code theo research R19 từ các căn cứ đã kiểm: ngày có hiệu lực trong chính văn bản, quan hệ `repeals`/`replaces`/`amends` của văn bản khác trong kho, trang nguồn đã lưu. Kết quả là một `status` kèm câu trích, hoặc "không kết luận". Văn bản không tự nói nó đã bị thay về sau, nên không tìm thấy căn cứ MUST NOT được coi là còn hiệu lực. Mỗi lần nhập văn bản mới, B4 MUST kết luận lại cho các văn bản mà nó bãi bỏ, thay thế hoặc sửa đổi. `status` lưu trong meta là kết luận tại một mốc nên có thể cũ đi khi qua ngày: mỗi lần chia chunk, IngestReport MUST liệt kê ở `status_outdated` các văn bản mà `status` đang lưu khác kết luận theo research R19 ở mốc `STATUS_AS_OF` của lần chạy, chỉ báo, không tự đổi (chủ dự án duyệt 2026-12-29).
- **FR-027**: Kết luận của bộ đọc khác `status` trong danh mục thì MUST lấy kết luận của bộ đọc và gắn cờ `status_conflict` trong báo cáo B4. B5 ghi giá trị mới vào meta, manifest và cột `status` của danh mục, đồng thời thêm một dòng vào `xu_ly/bao_cao_hieu_luc.csv`: mã dòng, số hiệu, giá trị cũ, giá trị mới, câu trích, văn bản chứa câu trích, ngày. Không được thay mà không báo. Người duyệt đổi lại được trong `review.json`. Quyết định đó có hiệu lực tới khi một văn bản nhập sau tác động tới văn bản này và bộ đọc kết luận khác: khi đó lấy kết luận mới, và báo cáo B4 của văn bản nhập sau MUST nêu trước thay đổi này (mục `status|{doc_id}`) (chủ dự án duyệt 2026-12-27). "Không kết luận" MUST NOT thay giá trị nào.
- **FR-028**: Dòng danh mục có `download_status = bo_qua` MUST được bỏ qua ở mọi bước: không nhận file, không trích, không chia chunk, không vào manifest, kể cả khi trong `nhap/` có file của dòng đó (chủ dự án chốt 2026-12-24). Báo cáo chỉ đếm số dòng bỏ qua và nêu file thừa nếu có; không coi là lỗi.
- **FR-029**: Mọi ký tự khác khoảng trắng của `text.md` MUST thuộc một nút của cây cấu trúc hoặc một vùng trong `excluded_ranges` có lý do (`noi_nhan`, `chu_ky`, `tieu_de`: dòng tiêu đề Phần, Chương, Mục; chủ dự án duyệt thêm 2026-12-25); không ký tự nào bị bỏ mà không ghi (chủ dự án chốt 2026-12-25). Vùng loại không được chia chunk nhưng vẫn còn trong `text.md`. Điều khoản thi hành là Điều bình thường, MUST NOT bị loại.
- **FR-030**: B2 MUST gắn `provision_roles` cho Điều thuộc phần thi hành: `hieu_luc` (hiệu lực, bãi bỏ, thay thế), `chuyen_tiep` (quy định chuyển tiếp), `trach_nhiem` (trách nhiệm thi hành, hướng dẫn), bằng code theo data-model §3; một Điều có thể mang nhiều nhãn. Nhãn được chép sang chunk. Không nhận được thì để trống, không đoán (chủ dự án chốt 2026-12-25).
- **FR-031**: Khi văn bản ghi một số Điều, Khoản hoặc điểm có hiệu lực khác ngày với cả văn bản, ngày đó MUST được ghi vào `effective_exceptions` của meta (spec 001 FR-031) kèm câu trích, và ghi đè `valid_from` của đúng các chunk đó (research R12). Các đơn vị khác `valid_from` vì lý do này MUST NOT nằm chung một chunk (chủ dự án chốt 2026-12-25), kể cả câu dẫn của Khoản với điểm đầu tiên của nó: khác ngày thì câu dẫn là chunk riêng, mang ngày của Khoản, dù ngắn hơn `CHUNK_MIN_CHARS` (chủ dự án duyệt 2026-12-27). Khoản bị một quan hệ đã duyệt sửa, bổ sung, thay thế hoặc bãi bỏ cũng MUST là chunk riêng; chỉ một điểm bị sửa thì cả Khoản đó trong VBHN nhận ngày của phần sửa (chủ dự án chốt 2026-12-25, research R12).
- **FR-032**: Chunk văn bản quy phạm MUST ghi `cross_refs`: mỗi viện dẫn tới một Điều, Khoản, điểm hoặc văn bản khác là một mục gồm câu chữ gốc, vị trí trong `text.md` và đích (`doc_id`, `locator`), trích bằng code theo research R21 (chủ dự án chốt 2026-12-25). Không xác định chắc được đích thì đích là `null`, MUST NOT đoán. Đợt này chỉ trích và lưu; truy xuất đi theo liên kết thuộc spec 012, chưa làm.
- **FR-033**: Ảnh, biểu đồ, sơ đồ trong file Word MUST được ghi theo vị trí, không bỏ qua im lặng (chủ dự án chốt 2026-12-25). Nằm trong một Điều hoặc phụ lục thì là lỗi chặn `image_not_read`, nêu locator của đơn vị nhỏ nhất chứa ảnh, xử lý như FR-008; ảnh trong chú thích tính theo chỗ đặt dấu chú thích. Nằm ở phần mở đầu, dòng tiêu đề, nơi nhận hoặc khối chữ ký thì chỉ cảnh báo. Người duyệt chỉ cho qua ảnh không chứa nội dung của văn bản; ảnh có công thức, bảng hoặc chữ thì phải dùng file khác có chữ, hoặc OCR (spec 009).
- **FR-034**: File phụ lục riêng (`doc_type = phu_luc`) (chủ dự án chốt 2026-12-25). B1 MUST nhận file `{id}_plNN` cùng dòng danh mục của văn bản mẹ (chủ dự án duyệt 2026-12-27): phụ lục đi chung WorkItem, chung báo cáo và chung lần duyệt với văn bản mẹ; B5 ghi nó thành bản ghi riêng có `doc_id = {doc_id mẹ}__plNN`, `parent_doc_id` là văn bản mẹ, số hiệu, ngày, hiệu lực, lĩnh vực, nhóm và nguồn chép từ meta văn bản mẹ và đổi theo khi meta đó đổi. Phụ lục không dùng được (cần OCR, hỏng, chưa có kết quả kiểm dạng file) là mục chặn duyệt; người duyệt `accept` kèm lời giải thích thì văn bản mẹ được nhập không có phụ lục đó, lời giải thích ghi vào `accepted_issues` của văn bản mẹ và IngestReport vẫn ghi `appendix_blocked`. Phần chữ đứng trước tên phụ lục không thành chunk. Phần đó chỉ gồm tên cơ quan, quốc hiệu, số hiệu, ngày ban hành và dòng "(Ban hành) kèm theo …" thì cho qua, kèm cảnh báo `appendix_preface`; có chữ khác thì là lỗi chặn `appendix_preface`. Số hiệu ở dòng "kèm theo" khác văn bản mẹ, và khác văn bản gốc mà văn bản mẹ hợp nhất, thì là lỗi chặn `appendix_parent_mismatch`. Hai lỗi này xử lý như FR-008. Văn bản mẹ bị chặn thì phụ lục MUST bị chặn theo, vì chunk phụ lục mang `doc_id` của văn bản mẹ; phụ lục bị chặn thì văn bản mẹ vẫn ra chunk, kèm cảnh báo `appendix_blocked`.
- **FR-035**: Chỗ kho thiếu căn cứ MUST được nêu ra, không để im lặng (chủ dự án duyệt 2026-12-26). (a) Văn bản đã có chunk, mà một văn bản sửa đổi, bổ sung, thay thế hoặc bãi bỏ nó chưa có chunk (chưa tải, bị chặn, chờ OCR) và kho chưa có VBHN gộp văn bản đó: cảnh báo `amender_not_ingested` trong IngestReport, nêu hai số hiệu, lý do chưa nhập, ngày hiệu lực nếu biết. Nhận ra từ `relations.jsonl` và từ dòng danh mục có `role = Sửa đổi`, lấy các số hiệu sau "Liên quan:" ở cột `notes`; dòng `Sửa đổi` không ghi văn bản bị sửa thì liệt kê riêng, không đoán. Dòng có `role` khác `Sửa đổi`, chưa có chunk, mà sau "Liên quan:" có số hiệu của một văn bản cùng loại (cùng `doc_type`) đã có chunk và năm trong số hiệu không muộn hơn năm của dòng đó, thì ghi vào danh sách riêng `possible_replacement` để người xem: nó có thể thay thế hoặc bãi bỏ văn bản kia, code không kết luận (chủ dự án duyệt 2026-12-27). (b) Quan hệ `amends` hoặc `replaces` đã duyệt có chữ mới chưa áp dụng tại ngày chạy, mà kho không có chunk nào mang chữ đang áp dụng ở vị trí giao nhau (research R14): cảnh báo `current_text_missing` (cờ `thieu_ban_hien_hanh` khi truy xuất: spec 012 FR-035). Nội dung bổ sung mới (`supplements`) không có bản trước nên không tính là thiếu. Các cảnh báo này không chặn văn bản nào.
- **FR-037**: Khoản (hoặc Điều không có Khoản) chỉ có nội dung sửa đổi, bổ sung, bãi bỏ luật khác, và **mọi** văn bản nó sửa đều đã hết hiệu lực toàn bộ, thì hết hiệu lực theo: chunk của Khoản đó có `valid_to` là ngày cuối cùng còn một văn bản bị sửa có hiệu lực (research R12) (chủ dự án duyệt 2026-12-29). Áp cho cả VBHN của văn bản chứa Khoản đó. Chỉ kết luận từ quan hệ đã duyệt trong `relations.jsonl`, MUST NOT lấy từ cột `status` của danh mục. Thiếu căn cứ (chưa có quan hệ nối Khoản với văn bản bị sửa, chưa biết văn bản đó hết hiệu lực, hoặc Khoản còn nội dung khác) thì giữ nguyên ngày. IngestReport MUST liệt kê các Khoản đã hết hiệu lực vì luật này (`amending_clause_expired`) và các Khoản có dạng này mà chưa kết luận được, kèm lý do (`amending_clause_unresolved`). FR-036 là số của spec 012, không dùng ở đây.
- **FR-041**: Khi một văn bản thay đổi, phần văn bản hướng dẫn nó MUST được nêu ra cho người duyệt, không để nguyên như chắc chắn đang áp dụng (chủ dự án duyệt 2026-12-30; căn cứ pháp lý và số đo: research R26). FR-038 đến FR-040, FR-042 đến FR-044 là số của spec 012.
  - (ý 1) Văn bản tự ghi là quy định chi tiết hoặc hướng dẫn thi hành văn bản khác (ở tên, hoặc ở Điều về phạm vi điều chỉnh) mà không có quan hệ `guides` nào thì chặn duyệt (mã `guides_missing`), hết khi thêm quan hệ hoặc `drop` kèm `note`. Chỉ danh mục ghi `role = Hướng dẫn` thì cảnh báo.
  - (ý 2) Một vị trí của văn bản được hướng dẫn bị `amends`, `repeals`, `replaces`, `ends_guidance`, hoặc tự hết hiệu lực, từ ngày D: code MUST liệt kê mọi phần hướng dẫn có `guides` tới **cùng Điều** (không đòi cùng Khoản), hoặc tới cả văn bản. Dòng `guides` của cả văn bản, khi văn bản hướng dẫn đã có dòng theo Điều cho luật đó (spec 001 FR-037), chỉ được tính khi luật bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản; khi đó mọi Điều của văn bản hướng dẫn đều được liệt kê, kể cả Điều không có dòng riêng; văn bản hướng dẫn nó, khi chính nó đang chờ xác nhận toàn bộ, cũng theo quy tắc này, dù nó ghi `guides` một dòng cho cả văn bản hay từng Điều (chủ dự án duyệt 2026-12-31). Quy tắc này cũng áp cho văn bản hướng dẫn trực tiếp chỉ có dòng theo Điều, không có dòng cho cả văn bản: luật bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản thì mọi Điều của nó đều được liệt kê. Ở mọi cấp, Điều chỉ có dòng `guides` tới văn bản khác, không có dòng nào tới văn bản đang xét, thì không liệt kê vì thay đổi này (chủ dự án duyệt 2027-01-01). Văn bản hướng dẫn nhiều văn bản mà mỗi Điều của nó chờ vì một văn bản khác nhau bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản thì cũng là đang chờ xác nhận toàn bộ, tính từ ngày đầu tiên mọi Điều chưa hết hiệu lực của nó đều đang chờ; Điều không có dòng riêng của văn bản hướng dẫn nó được liệt kê vì thay đổi có ngày D đó (chủ dự án duyệt 2027-01-01, sửa 2027-01-02). Ở mọi trường hợp, văn bản còn Điều, hoặc phần của Điều, có `valid_from` từ ngày D trở đi thì không tính là chờ xác nhận toàn bộ. Chờ xác nhận toàn bộ chỉ tính khi gốc của thay đổi là văn bản bị thay, bãi bỏ hoặc hết hiệu lực cả văn bản; luật chỉ bị sửa ở một vị trí thì cấp dưới xét theo Điều, kể cả khi mọi Điều của nghị định đều được liệt kê (chủ dự án duyệt 2027-01-02). Dòng `guides` có Điều nguồn mà đích là cả luật (không có vị trí đích) là dòng theo Điều: luật đổi ở bất kỳ vị trí nào thì Điều nguồn đó được liệt kê (chủ dự án duyệt 2026-12-31). Phụ lục của văn bản hướng dẫn có dòng `guides` tới cả luật cũng theo quy tắc này (chủ dự án duyệt 2027-01-01). `amends` chưa rõ vị trí (không có vị trí đích, không có `partial`; FR-016 ý 8): các dòng `guides` theo Điều tới luật đó cũng được liệt kê cho người duyệt, nêu rõ là chưa rõ vị trí, nhưng không gắn vào chunk (chủ dự án duyệt 2026-12-31). Phần hướng dẫn có `valid_from` từ ngày D trở đi thì không liệt kê vì thay đổi đó: chữ của nó được ban hành hoặc viết lại theo luật mới. Xét `valid_from` của từng chunk sau khi áp quan hệ (research R12); Khoản chỉ bị thay cụm từ (`partial`) hoặc chỉ được bổ sung thì không tính là viết lại (chủ dự án duyệt 2026-12-30). `supplements` và quan hệ `partial = true` không kéo theo, vì chữ đang được hướng dẫn vẫn còn; chỉ đếm riêng. Phần đang chờ xác nhận cũng kéo theo văn bản hướng dẫn nó (luật → nghị định → thông tư), cùng ngày D.
  - (ý 3) Phần được liệt kê là **chờ xác nhận** tới khi người duyệt ghi một trong ba quyết định ở spec 001 FR-037: hết hiệu lực theo, được công bố tiếp tục, hoặc không chạm. Mỗi quyết định chỉ gỡ đúng thay đổi ghi trong nó, ở trường `resolves` của quan hệ `ends_guidance`, `continues` hoặc của mục `unaffected_by`: `change` là `relation_id` của thay đổi (null khi văn bản được hướng dẫn tự hết hiệu lực), `from` là ngày D; cùng nghĩa với hai trường đó của `guidance_pending` (chủ dự án duyệt 2026-12-30). `change` không phải quan hệ nào trong kho hay trong lượt đang duyệt thì B5 MUST từ chối (chủ dự án duyệt 2026-12-31). `change` là quan hệ có thật nhưng không phải một thay đổi của văn bản được hướng dẫn theo ý 2 (ví dụ chính dòng `guides`) thì B5 cũng MUST từ chối (chủ dự án duyệt 2027-01-01). Quyết định đã ghi mà sau đó thay đổi ở `change` bị dời sang ngày khác `from` thì không còn hiệu lực: `ends_guidance` đó không còn làm phần hướng dẫn hết hiệu lực theo ngày cũ, và phần đó trở lại chờ xác nhận từ ngày mới (chủ dự án duyệt 2027-01-01). Quan hệ ở `change` không còn trong kho (đã bị `drop`, hoặc đổi mã khi duyệt lại) thì quyết định cũng không còn hiệu lực, và được nêu bằng `decision_lapsed` với ngày mới để trống. Dòng quan hệ còn trong kho nhưng bị chặn vì lỗi thì không tính là mất; có dòng bị chặn mà không đọc được `relation_id` thì mọi `change` không tìm thấy đều coi như vậy: quyết định vẫn giữ, `decision_lapsed` ghi "chưa đối chiếu được" (chủ dự án duyệt 2027-01-02). `change` null mà ngày hết hiệu lực của văn bản được hướng dẫn được sửa ngay trên bản ghi, không qua `reschedules`, thì quyết định cũng không còn hiệu lực như vậy. Chỉ áp khi ngày `from` không còn khớp ngày hết hiệu lực nào của các văn bản được hướng dẫn, trực tiếp hoặc qua văn bản cấp trên, và mọi văn bản đó đều có bản ghi trong kho. Ngày không khớp mà thiếu bản ghi nào thì nêu cho người duyệt, không tự bỏ quyết định. Ngày còn khớp thì không nêu gì (chủ dự án duyệt 2027-01-02). `change` null mà văn bản không còn dòng `guides` nào thì quyết định vẫn giữ, `decision_lapsed` ghi "chưa đối chiếu được" (chủ dự án duyệt 2027-01-02). Một công bố giải quyết nhiều thay đổi cho cùng một phần thì ghi mỗi thay đổi một quan hệ (`relation_id`: data-model §5) (chủ dự án duyệt 2026-12-31). Code MUST NOT tự đặt `valid_to`, kể cả khi đã qua ngày D. Phần đã hết hiệu lực trước ngày D vì lý do khác thì không liệt kê. Phần hết sau ngày D (ví dụ bị bãi bỏ một năm sau) vẫn phải liệt kê, vì khoảng từ D tới ngày đó chưa rõ còn áp dụng hay không.
  - (ý 4) Danh sách ở mục `guidance_pending` của IngestReport trong mọi lần chạy, xếp theo D, nêu số ngày còn lại. Báo cáo B4 của văn bản đang nhập, dù là văn bản gây thay đổi hay văn bản hướng dẫn, cũng nêu (mã `guidance_affected`); không chặn, vì trước ngày D thường chưa có công bố. B4 không đọc được file của văn bản hướng dẫn trong kho thì không biết nó có những Điều nào: B4 nêu cả văn bản đó; dòng `guides` của nó là dòng cho cả văn bản thì văn bản hướng dẫn nó cũng được nêu cả văn bản, còn dòng theo Điều thì cấp dưới vẫn xét theo Điều đó. Khi chia chunk, văn bản hướng dẫn có trong manifest mà không ra chunk nào (ví dụ bị chặn) cũng theo quy tắc này, nên chunk của văn bản hướng dẫn nó có thể bị gắn nhãn rộng hơn, tới khi văn bản đó ra chunk. Quy tắc này nói về luật chỉ bị sửa ở một vị trí; luật hết cả văn bản thì theo ý 2 (chủ dự án duyệt 2027-01-02). Quyết định không còn hiệu lực theo ý 3 MUST được nêu ở B4 (mức warn) và ở `warnings` của mọi IngestReport, mã `decision_lapsed`: `relation_id` của quyết định, ngày cũ, ngày mới (trống khi thay đổi không còn ngày nào). Cảnh báo hết khi người duyệt `drop` dòng quyết định cũ (chủ dự án duyệt 2027-01-02).
  - (ý 5) Chunk thuộc phần chờ xác nhận ghi `guidance_pending` (data-model §6), trừ phần được liệt kê vì `amends` chưa rõ vị trí (ý 2). Nhãn khi truy xuất: spec 012 FR-044.
  - (ý 6) Chỉ gắn vào chunk khi D từ 2025-07-01. Trước ngày đó, luật quy định khác nhau theo từng giai đoạn (research R26), nên chỉ liệt kê cho người duyệt.
  - (ý 7) Văn bản hướng dẫn không liệt kê Điều được hướng dẫn: B4 MUST nêu một mục cho mỗi luật được hướng dẫn (mã `guides_unlisted`), liệt kê mọi Điều chưa có dòng `guides` theo Điều, ghi riêng Điều nào có dẫn luật đó mà B3 chưa ghi. Không tính Điều có nhãn `hieu_luc`, `chuyen_tiep`, `trach_nhiem` (FR-030). Mục này chặn duyệt tới khi người duyệt thêm quan hệ, hoặc `accept` một lần cho cả danh sách kèm `note`. Không gắn nhãn vào chunk của các Điều đó. Dẫn Chương, Mục mà kho chưa có cấu trúc của luật thì mục nêu rõ để người duyệt tự ghi các Điều (chủ dự án duyệt 2026-12-30).

### Key Entities

- **Chunk v2**: đơn vị truy xuất có định danh vị trí (Điều/Khoản/Điểm), hiệu lực, nguồn, cha–con.
- **ContractRequirement**: liên kết loại hợp đồng → các điều luật quy định nội dung, hình thức, điều kiện, kèm mức độ bắt buộc.
- **IngestReport**: số liệu sau ingest (số chunk theo loại, trùng, chặn, thiếu trường).
- **WorkItem**: một văn bản đang đi qua B1–B5 (`xu_ly/{id}/`): bước hiện tại, file trung gian, cờ cần duyệt.
- **ReviewQueue**: danh sách giá trị/quan hệ bị gắn cờ, kèm lý do và câu trích, chờ người duyệt.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 chunk chỉ là tiêu đề; 0 cặp chunk của hai văn bản **cùng họ** (FR-007) trùng nguyên văn và cùng thời gian hiệu lực trong file chunk (data-model §12). Đoạn lặp trong cùng một văn bản, và giữa hai văn bản không cùng họ, không tính, chỉ đếm trong IngestReport.
- **SC-002**: 100% chunk lao động có hiệu lực, định danh và `source_url`; 100% chunk của Điều có tên trong văn bản có `article_title`; Điều mà văn bản không đặt tên thì để trống và đếm trong IngestReport.
- **SC-003**, **SC-004**: chuyển sang spec 012, cùng số.
- **SC-005**: Lô thử 5 văn bản (User Story 0) đi hết B1–B4 không cần thao tác tay ngoài B3 và B5; báo cáo bắt đúng mọi ca cài sẵn.
- **SC-006**: 0 giá trị `method = agent` vào `manifest.jsonl` mà không có câu trích đã kiểm và `verified_by`.
- **SC-007**: Trên các Điều dài của kho lao động, cách chia của FR-006 không làm giảm độ phủ Điều top-5 so với gom các Khoản liền nhau tới `CHUNK_MAX_CHARS` (đo bằng `be/eval/run_retrieval.py`); 0 chunk cắt giữa Khoản khi Khoản không dài hơn `CHUNK_MAX_CHARS`; Khoản dài hơn chỉ được cắt ở ranh giới điểm hoặc câu (FR-006).
- **SC-008**: 100% án lệ nhập vào có đủ 8 mục bắt buộc (mọi mục ở data-model §10 trừ "Vị trí nội dung án lệ", án lệ đời đầu không có) hoặc bị dừng có lý do; 0 chunk Nội dung án lệ bị chia. (Truy xuất đủ gói: spec 012 SC-008.)
- **SC-009**: Mọi ca trong `be/tests/regressions/parser_v1_cases.json` qua khi các hàm v2 tương ứng đã có.
- **SC-010**: 100% ký tự khác khoảng trắng của mỗi văn bản thuộc một nút hoặc một vùng `excluded_ranges`; 0 chunk chứa khối Nơi nhận hoặc chữ ký của văn bản.
- **SC-011**: Trên bộ đáp án do người lập từ văn bản gốc, không xem kết quả của B3 (ít nhất 5 văn bản của lô T024): sau B5, 100% `valid_from` đúng và 0 quan hệ `repeals`, `replaces` bị sót. Ghi thêm, chưa đặt ngưỡng: tỷ lệ `valid_from` đúng và tỷ lệ quan hệ `amends`, `supplements`, `repeals`, `replaces` bị sót ngay sau B3, để biết người duyệt phải sửa bao nhiêu (chủ dự án duyệt 2026-12-29).
- **SC-012**: Trên văn bản thật có ngày đặc biệt (một vị trí hết trước cả văn bản, áp dụng từ trước ngày có hiệu lực, bị đổi ngày, tạm ngưng, hết hiệu lực có ngoại lệ, hướng dẫn của văn bản đã đổi), đáp án do người lập từ văn bản gốc, không xem kết quả của máy: sau B5, 100% ngày và quan hệ đúng. Mỗi dạng ít nhất một văn bản; dạng chưa có văn bản thật thì ghi là chưa đo, không lấy văn bản tự tạo thay. Văn bản đã nêu trong research và văn bản chưa xem khi viết quy tắc ghi số đo riêng (chủ dự án duyệt 2026-12-30).

## Assumptions

- Phạm vi đợt này: lao động và `chung/` liên quan; hôn nhân gia đình, đất đai nhập khi đội crawl nộp đạt spec 001. Án lệ: toàn bộ án lệ dân sự và 2 án lệ hành chính về đất đai (spec 001 FR-023), nhập sau văn bản lao động.
- Giải đáp vướng mắc và bản án công bố nhập sau án lệ (đợt sau, T052–T055). Bảng rủi ro hợp đồng (loại hợp đồng, loại điều khoản → căn cứ luật, án lệ, giải đáp) là dữ liệu nhóm tự lập, chủ dự án duyệt, không qua B1–B5; schema làm ở spec của UC rà soát hợp đồng.
- Bộ so tình huống án lệ (dùng chung cho sinh giả thuyết, rà soát và soạn hợp đồng) thuộc spec của các UC đó; spec này chỉ chuẩn bị dữ liệu (`precedent.yeu_to_quyet_dinh`).
- Danh sách điều luật mang thẻ `contract_types` do chủ dự án duyệt.
- Quan hệ sửa đổi cấp Điều được ghi vào `relations.jsonl` từ đợt này (spec 001); áp hiệu lực cấp Điều vào `valid_from`/`valid_to` của chunk theo các quan hệ đã duyệt.
- Văn bản tải tay; không có API nguồn. B3 do agent trong IDE làm, không gọi API model.
