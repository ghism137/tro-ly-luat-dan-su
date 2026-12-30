# Feature Specification: Lập chỉ mục và truy xuất v2 — đúng thời điểm, không lặp, đủ lĩnh vực

**Feature Branch**: `012-retrieval-v2`

**Created**: 2026-12-26

**Status**: Draft

**Input**: Tách từ spec 002, chủ dự án duyệt 2026-12-26: đưa chunk vào Qdrant kèm hiệu lực và định danh; truy xuất theo `as_of`; chọn văn bản hợp nhất; lọc lĩnh vực mềm; lấy checklist theo loại hợp đồng; trả án lệ theo gói.

Nguồn: spec 002 trước khi tách; Doc_for_v2 file 2, file 3 (D1–D3, D7: phần truy xuất), file 5 (S5); issue #93, #95, #97, #98.

**Cách đánh số.** FR, SC, User Story, task, mục research và mục data-model chuyển từ spec 002 **giữ nguyên số**, để commit và issue cũ vẫn tra được; vì vậy dãy số ở
đây có chỗ trống. Phần mới đánh tiếp: FR từ FR-036, task từ T062. Mã không ghi spec là của spec này; mã của spec 002 luôn ghi "spec 002". FR-007, FR-010, FR-035 và
SC-008 có ở cả hai spec: phần dữ liệu ở 002, phần truy xuất ở đây.

## Ranh giới với spec 002

| | |
|---|---|
| Đầu vào | File chunk của `v2_chunker` (mỗi chunk đạt `chunk.schema.json` của spec 001), `manifest.jsonl` và meta, `relations.jsonl`, `contract_requirements.json` |
| Đầu ra | Các collection trong Qdrant; kết quả truy xuất có nhãn hiệu lực, dùng cho spec 004, 007, 011 |
| Không làm | Đọc file văn bản, chia lại chunk, tự đổi `valid_from`, `valid_to` hay thẻ. Sai ở đâu thì sửa ở spec 002 rồi lập chỉ mục lại |

Đổi trường của chunk hoặc cách ghi `locator` ở spec 002 thì phải xem lại FR-003, FR-007, FR-036 ở đây.

## Clarifications

### Session 2026-12-25 (issue #98, chuyển từ spec 002)

- Q: Router lĩnh vực lọc cứng hay lọc mềm? → A: Lọc mềm: cộng điểm cho lĩnh vực dự đoán, không loại lĩnh vực khác, luôn tìm cả nhóm văn bản dùng chung (FR-011).
- Q: Có bật tìm kiếm lai dense + sparse không? → A: Chưa. Đo trên kho mới ở T036, so dense với dense + sparse, trên cả câu đủ ý và câu ngắn; không đo kho cũ. ColBERT xem lại sau khi có số đo.

### Session 2026-12-26

- Q: Tách spec 002 ở đâu? → A: Ở file chunk đã sinh ra. Từ file tải tay tới file chunk là spec 002; từ file chunk tới kết quả truy xuất là spec này (chủ dự án duyệt).

### Session 2026-12-30 (issue #93, #97, #120)

- Q: Hiệu lực xét theo trục thời gian nào? → A: Khoảng hiệu lực của từng chunk, so với hai mốc: **ngày áp dụng** (`as_of`, ngày xảy ra việc được hỏi) và **ngày hỏi** (hôm nay theo giờ Việt Nam, do code cấp). `status`, ngày ban hành, ngày ký VBHN không dùng để xét (chủ dự án duyệt).
- Q: Ngày áp dụng khác ngày hỏi thì sao? → A: Tìm ở cả hai mốc rồi gắn nhãn (FR-004, data-model §13). Bản trước chỉ tìm ở `as_of`: hỏi về tháng 6/2027 vào ngày 15/01/2027 thì luật có hiệu lực từ 01/03/2027 bị gắn "đang hiệu lực", còn luật đang áp dụng hôm nay không được trả (chủ dự án duyệt).
- Q: Câu hỏi có nhiều ngày? → A: Mỗi việc một ngày áp dụng, theo bảng ở data-model §14 (chủ dự án duyệt; bảng chờ người có chuyên môn pháp lý duyệt).
- Q: Bước nào đọc ngày và loại việc từ câu hỏi? → A: Model tách việc và chép nguyên văn cụm chỉ ngày; code kiểm cụm đó, đổi ra ngày và chọn `as_of` (FR-043) (chủ dự án duyệt).
- Q: Khi nào hỏi lại người dùng? → A: Khi không biết ngày, hoặc chỉ biết một khoảng mà quy định được trích có đổi trong khoảng đó. Không đổi thì trả lời luôn (FR-038) (chủ dự án duyệt).
- Q: Báo thay đổi sắp tới ("Nhưng từ ngày …") bằng cách nào? → A: Tra theo quan hệ với đúng quy định được trích, không theo độ giống nghĩa (FR-042) (chủ dự án duyệt).
- Q: Văn bản hướng dẫn khi luật được hướng dẫn thay đổi? → A: Trước ngày thay đổi: ghi đang chờ công bố. Từ ngày đó mà chưa thấy công bố: ghi có thể đã hết hiệu lực, không làm căn cứ duy nhất (FR-044, spec 002 FR-041) (chủ dự án duyệt).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Không trích dẫn quy định hết hiệu lực (Priority: P1)

Người dùng hỏi một câu về lao động kèm thời điểm (hoặc mặc định hôm nay). Hệ thống truy xuất các đoạn có hiệu lực tại thời
điểm đó, kèm các đoạn sắp có hiệu lực, và gắn nhãn cho từng đoạn. Nhãn dùng để trả lời rõ quy định nào đang áp dụng, quy định nào
sắp áp dụng từ ngày nào; không dùng để giấu quy định sắp tới. Văn bản đã bị thay vẫn có trong kho nhưng không được dùng như
đang có hiệu lực.

**Why this priority**: Vấn đề "Chặn" số 1–2 của file 2; sai thời điểm không nhận ra được bằng mắt.

**Independent Test**: Bộ câu hỏi rơi vào văn bản đã bị thay (BLLĐ 2012, NĐ 12/2022); với `as_of` hôm nay không có đoạn
nào của văn bản cũ trong top-k; với `as_of` trước ngày thay thì có.

**Acceptance Scenarios**:

1. **Given** NĐ 12/2022 có `valid_to = 2026-09-09`, **When** truy xuất với `as_of = 2026-12-20`, **Then** không trả đoạn nào của NĐ 12/2022.
2. **Given** cùng câu hỏi với `as_of = 2025-06-01`, **When** truy xuất ngày 2026-12-20, **Then** đoạn của NĐ 12/2022 được phép xuất hiện, nhãn `da_het_hieu_luc` kèm ngày 2026-09-09.
3. **Given** một Điều đang áp dụng và bản sửa đổi của nó có `valid_from = 2027-03-01`, **When** truy xuất ngày 2027-01-01 với `as_of` là hôm đó, **Then** trả cả hai: bản đang áp dụng nhãn `dang_hieu_luc`, bản sửa đổi nhãn `sap_hieu_luc` kèm ngày 2027-03-01.
4. **Given** quy định có `valid_from` muộn hơn ngày hỏi quá 12 tháng, **When** truy xuất với `as_of` là ngày hỏi, **Then** không trả đoạn đó.
5. **Given** ba văn bản cùng khớp câu hỏi, `status` lần lượt là `con_hieu_luc`, `het_hieu_luc_mot_phan`, `chua_xac_dinh`, đều có `valid_from` trước `as_of`, **When** truy xuất, **Then** cả ba được xét như nhau, không văn bản nào bị loại hay hạ điểm vì `status`.
6. **Given** ngày hỏi là 2027-01-15 và quy định có `valid_from = 2026-01-01`, **When** truy xuất với `as_of = 2025-06-01`, **Then** đoạn đó chỉ được trả với nhãn `chi_ap_dung_hien_nay`, không phải căn cứ cho việc xảy ra ngày 2025-06-01; nhóm `sap_hieu_luc` rỗng.
7. **Given** một Điều ngắn của VBHN có hai Khoản, là hai chunk vì quan hệ đã duyệt chỉ sửa Khoản 2 từ 2027-03-01 (spec 002 FR-031), **When** truy xuất ngày 2027-01-01, **Then** Khoản 1 nhãn `dang_hieu_luc`, Khoản 2 nhãn `sap_hieu_luc` kèm ngày.
8. **Given** VBHN có Khoản 2 đã sửa, áp dụng từ 2027-03-01, và kho không có văn bản nào chứa chữ đang áp dụng của Khoản đó, **When** truy xuất ngày 2027-01-01, **Then** chunk Khoản 2 được trả với nhãn `sap_hieu_luc` và cờ `thieu_ban_hien_hanh`.
9. **Given** quy định A có `valid_to = 2027-02-28`, quy định B thay A có `valid_from = 2027-03-01`, **When** truy xuất ngày 2027-01-15 với `as_of = 2027-06-01`, **Then** trả A nhãn `se_het_hieu_luc` kèm ngày 2027-02-28 và B nhãn `sap_hieu_luc` kèm ngày 2027-03-01; không chunk nào trong hai mang nhãn `dang_hieu_luc`.
10. **Given** quy định có `valid_from = 2028-07-01`, **When** truy xuất ngày 2027-01-15 với `as_of = 2028-12-12`, **Then** quy định đó được trả, nhãn `sap_hieu_luc`, dù cách ngày hỏi hơn 12 tháng.
11. **Given** văn bản hết hiệu lực từ 2027-03-01 "trừ trường hợp …", **When** truy xuất ngày 2027-04-01, **Then** phần còn áp dụng được trả với nhãn `ngoai_le` kèm nguyên văn điều kiện.
12. **Given** một Khoản bị tạm ngưng từ 2027-02-01 và chưa có ngày kết thúc, **When** truy xuất ngày 2027-04-01, **Then** Khoản đó được trả với nhãn `tam_ngung`, không mang nhãn `dang_hieu_luc`.
13. **Given** quy định có `valid_from = 2015-05-01`, `applies_from = 2015-01-01`, **When** truy xuất ngày 2027-01-15 với `as_of = 2015-02-10`, **Then** quy định được trả với nhãn `ap_dung_tro_ve_truoc` kèm cả hai ngày.
14. **Given** chunk hướng dẫn có `guidance_pending.from = 2027-03-01`, chưa có quyết định, **When** truy xuất ngày 2027-01-15 với `as_of` là hôm đó, **Then** nhãn là `dang_hieu_luc`, và `thay_doi_sap_toi` có mục chờ công bố ngày 2027-03-01.
15. **Given** cùng chunk đó, vẫn chưa có quyết định, **When** truy xuất ngày 2027-03-10, **Then** nhãn là `co_the_da_het`, kèm chunk của Điều luật đang áp dụng mà nó hướng dẫn.
16. **Given** quy định được trích bị sửa từ 2027-02-01 và chunk chữ mới không nằm trong top-k, **When** truy xuất ngày 2027-01-30, **Then** `thay_doi_sap_toi` vẫn có chunk chữ mới kèm ngày 2027-02-01.
17. **Given** câu hỏi chỉ ghi "năm 2026", **When** quy định được trích không đổi trong năm đó, **Then** trả lời và nói rõ áp dụng cho cả năm 2026; **When** quy định có đổi trong năm đó, **Then** hỏi lại, nêu các ngày đổi.
18. **Given** model đọc ngày trả về cụm "tháng 5/2025" mà người dùng không viết, **When** code kiểm, **Then** cụm bị loại, bước đọc chạy lại một lần với reasoning; vẫn sai thì hỏi lại.

---

### User Story 2 - Trích dẫn đọc được và mở được nguồn (Priority: P1)

Mọi đoạn đưa cho LLM và hiển thị có tên văn bản chính thức, số hiệu, Điều (kèm tên Điều)/Khoản/Điểm và đường dẫn nguồn chính thống. Dữ liệu
để dựng các phần này do spec 002 bảo đảm (spec 002 SC-002).

**Why this priority**: Vấn đề 5–6 của file 2; luật sư cần đối chiếu bản gốc.

**Independent Test**: Lấy ngẫu nhiên 50 chunk trong `legal_chunks_v2`; payload đủ các trường ở data-model §7, và khối ngữ cảnh dựng cho LLM có tên văn bản, số hiệu, tên Điều.

**Acceptance Scenarios**:

1. **Given** chunk Khoản 2 Điều 36 BLLĐ, **When** đưa cho LLM, **Then** nội dung có dòng "Điều 36. <tên điều>" trước nội dung khoản.

---

### User Story 3 - Kết quả không lặp, không mất lĩnh vực khác (Priority: P2)

Cùng một quy định không chiếm nhiều chỗ trong top-k vì có cả văn bản gốc, văn bản sửa đổi và VBHN. Câu hỏi chạm hai lĩnh vực vẫn có căn cứ của cả hai.

**Why this priority**: Chỗ trong top-k có hạn; chunk lặp hoặc lọc nhầm lĩnh vực làm mất điều luật cần trích.

**Independent Test**: Test với client giả cho từng ca ở research R14 và R22; độ phủ Điều top-5 không dưới 43/45 (SC-004).

**Acceptance Scenarios**:

1. **Given** VBHN có chunk `d36k3` và văn bản gốc có chunk `d36k2-k4`, cùng nhãn hiệu lực, **When** truy xuất, **Then** chỉ còn chunk của VBHN.
2. **Given** hai chunk đó khác nhãn (`dang_hieu_luc` và `sap_hieu_luc`), **When** truy xuất, **Then** giữ cả hai.
3. **Given** router đoán lĩnh vực đất đai cho câu hỏi chia nhà đất khi ly hôn, **When** truy xuất với lọc mềm bật, **Then** chunk hôn nhân gia đình không bị loại, và nhóm văn bản dùng chung luôn được tìm.

---

### User Story 4 - Lấy checklist theo loại hợp đồng (Priority: P2)

Spec 007 và 011 lấy được các quy định về nội dung, hình thức, điều kiện của một loại hợp đồng tại một thời điểm, kèm mức độ bắt buộc.

**Independent Test**: Truy vấn theo `contract_types = hd_lao_dong` trả đúng các điều đã gắn thẻ.

**Acceptance Scenarios**:

1. **Given** loại `hd_lao_dong`, **When** lấy checklist, **Then** có Điều 21 BLLĐ 2019 kèm các khoản nội dung, mức `bat_buoc`.
2. **Given** kho có cả văn bản gốc và VBHN, **When** lấy checklist, **Then** mỗi quy định ra một lần.

---

### User Story 5 - Truy xuất án lệ theo gói (Priority: P2)

Một chunk án lệ khớp kéo theo cả gói: thẻ án lệ, Nội dung án lệ, Nhận định, Quyết định. Nội dung vụ án chỉ thêm khi cần so tình tiết.

**Why this priority**: Án lệ không phải văn bản quy phạm; đọc rời một đoạn dễ hiểu sai, nên luôn hiện kèm lập luận và kết quả của vụ gốc (spec 002 User Story 5).

**Independent Test**: Án lệ 04/2016/AL và một án lệ tổng hợp tên giả: mọi truy vấn khớp đều trả đủ gói (SC-008).

**Acceptance Scenarios**:

1. **Given** câu hỏi khớp một chunk Nhận định, **When** truy xuất án lệ, **Then** kết quả có thẻ án lệ, Nội dung án lệ, Nhận định và Quyết định của cùng án lệ, ghi rõ đó là án lệ (không phải văn bản quy phạm).

### Edge Cases

- VBHN và văn bản gốc cùng có trong kho: VBHN ưu tiên khi truy xuất (file 5, S5); không nhân đôi top-k, kể cả khi hai bên chia chunk khác nhau (`d36k3` và `d36k2-k4`).
- Văn bản `chua_co_hieu_luc`: được truy xuất với nhãn `sap_hieu_luc` nếu có hiệu lực trong 12 tháng kể từ ngày hỏi (FR-004); không bao giờ trả như đang áp dụng tại `as_of`.
- Văn bản gốc được bổ sung, hoặc bị sửa ở một điểm, mà kho chưa có VBHN gộp phần đó: chunk cũ vẫn được trả, kèm quy định sửa đổi (FR-004, spec 002 research R12).
- Có quy định sắp hiệu lực mà kho không có bản đang áp dụng của cùng vị trí: vẫn trả, kèm cờ `thieu_ban_hien_hanh` (FR-035).
- Collection cũ `legal_chunks` phải giữ nguyên để so sánh (không ghi đè).
- Lập chỉ mục lại nhiều lần cho cùng kết quả (id xác định), không sót chunk của lần trước (FR-036).
- Công tắc tắt: truy xuất chạy như v1.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-003**: Payload Qdrant MUST chứa các trường cần lọc và trích dẫn: hiệu lực, định danh, nguồn, article_title, groups, contract_types.
- **FR-004**: Truy xuất MUST nhận hai mốc: `as_of` (ngày áp dụng) và ngày hỏi (ngày chạy truy vấn theo giờ Việt Nam, do code cấp, test thay được). Một chunk có hiệu lực tại một mốc khi `valid_from ≤` mốc và `valid_to` rỗng hoặc `≥` mốc. `as_of` khác ngày hỏi thì MUST tìm ở **cả hai mốc** (chủ dự án duyệt 2026-12-30). Mỗi chunk trả về kèm `hieu_luc` (nhãn theo bảng ở data-model §13), `valid_from`, `valid_to`. Nhóm `sap_hieu_luc` gồm chunk có `valid_from` sau ngày hỏi, tới mốc muộn hơn trong hai mốc: ngày hỏi + 12 tháng, và `as_of`; hỏi về quá khứ thì nhóm này rỗng (chủ dự án chốt 2026-12-25, #93; sửa 2026-12-30). Mỗi nhóm nhãn có số lượng riêng, nhóm khác không chiếm chỗ của nhóm áp dụng cho ngày được hỏi. Chunk của văn bản gốc còn dùng dù đã bị sửa một phần (spec 002 research R12) MUST được trả kèm chunk của quy định sửa đổi, khi quy định đó thuộc một trong các nhóm trên. Chunk không thuộc nhóm nào thì không được trả, trừ phần ngoại lệ ở FR-039 và phần áp dụng trở về trước ở FR-044. `status` MUST NOT là điều kiện lọc hay trừ điểm: `con_hieu_luc`, `het_hieu_luc_mot_phan`, `chua_xac_dinh` ngang nhau (spec 001 FR-029).
- **FR-007**: VBHN và văn bản gốc MUST NOT cùng chiếm top-k cho cùng một quy định; văn bản sửa đổi và VBHN đã gộp nó cũng vậy. Cùng một quy định được xét theo **vị trí giao nhau** (định nghĩa: spec 002 research R14), không đòi `locator` trùng hệt (chủ dự án duyệt 2026-12-26). Văn bản gốc và VBHN cùng có trong index; chọn theo hiệu lực tại thời điểm hỏi (research R14, data-model §12).
- **FR-009**: Bước lập chỉ mục MUST ghi vào collection mới (ví dụ `legal_chunks_v2`) với checksum, không thay đổi collection cũ.
- **FR-010**: Hệ thống MUST lấy được danh sách quy định theo loại hợp đồng (`contract_types`) và `as_of`, từ dữ liệu đã duyệt ở spec 002 FR-010. Danh sách không lặp một quy định hai lần (chủ dự án duyệt 2026-12-26); mỗi mục trả kèm `loai`, `muc_do`. Lấy bằng lọc payload, không qua embedding.
- **FR-011**: Lĩnh vực do router dự đoán MUST NOT là điều kiện loại chunk; nó chỉ cộng điểm cho chunk của lĩnh vực đó. Nhóm văn bản dùng chung (`domain = chung`) MUST luôn được tìm, dù router dự đoán lĩnh vực nào (chủ dự án chốt 2026-12-25, #98). Router không chắc thì không cộng điểm. Lĩnh vực do người gọi chỉ định vẫn là bộ lọc, như hiện nay. Mức cộng đo khi kho có dữ liệu hôn nhân gia đình và đất đai; tính năng sau công tắc mặc định tắt (research R22, T061).
- **FR-021**: Chunk án lệ MUST ghi vào collection riêng (ví dụ `precedent_chunks_v2`), không trộn với văn bản quy phạm; truy xuất án lệ MUST trả cả gói của án lệ khớp (thẻ, Nội dung án lệ, Nhận định, Quyết định; Nội dung vụ án khi cần so tình tiết) và câu trả lời MUST ghi rõ đó là án lệ, phần nào là Nội dung án lệ. Bản án công bố (spec 002 FR-024) dùng chung collection này và xếp sau án lệ.
- **FR-035**: Khi kho không có chunk nào mang chữ đang áp dụng ở vị trí giao nhau với một chunk `sap_hieu_luc` của quan hệ `amends` hoặc `replaces`, chunk đó MUST mang cờ `thieu_ban_hien_hanh` (chủ dự án duyệt 2026-12-26). Nội dung bổ sung mới (`supplements`) không có bản trước nên không mang cờ. Cách nêu trong câu trả lời: spec 004. Cảnh báo trong báo cáo nhập: spec 002 FR-035.
- **FR-036**: Bước lập chỉ mục MUST chỉ nhận file chunk do spec 002 sinh. Chunk không đạt `chunk.schema.json`, hoặc có `doc_id` không có trong `manifest.jsonl`, thì dừng trước khi ghi, không ghi một phần (constitution V). Lập chỉ mục lại một văn bản MUST xóa mọi chunk cũ của `doc_id` đó trước khi ghi, để không sót mảnh của lần chia trước. Bước này lưu kèm collection `kho_den_ngay`: ngày `retrieved_at` muộn nhất trong `manifest.jsonl` (chủ dự án duyệt 2026-12-30; cách nêu: spec 004 FR-014).
- **FR-040**: Khi luật áp dụng ở `as_of` khác luật áp dụng ở ngày hỏi (có chunk mang nhãn `da_het_hieu_luc`, `chi_ap_dung_hien_nay`, `se_het_hieu_luc`, hoặc `sap_hieu_luc` với `valid_from ≤ as_of`), kết quả MUST kèm điều khoản chuyển tiếp (`provision_roles` có `chuyen_tiep`, spec 002 FR-030) của văn bản thay thế hoặc sửa đổi, tìm theo quan hệ trong `relations.jsonl`, không theo độ giống nghĩa. Có số lượng riêng, không chiếm chỗ của nhóm khác (chủ dự án duyệt 2026-12-30, #97).
- **FR-038**: Mỗi việc trong câu hỏi MUST có một `as_of` riêng, chọn theo loại việc ở data-model §14; mỗi `as_of` một lượt truy xuất. Câu hỏi không có yếu tố thời gian thì `as_of` là ngày hỏi và câu trả lời nói rõ điều đó. Việc đã xảy ra mà không xác định được ngày thì hỏi lại, không tự lấy hôm nay (constitution III). Chỉ biết một khoảng (cả năm, "đầu năm", ngày thiếu năm) thì xét quy định được trích trong cả khoảng đó: không đổi thì trả lời và nói rõ áp dụng cho cả khoảng; có đổi thì hỏi lại, nêu các ngày đổi (data-model §15). Bảng ở §14 MUST được người có chuyên môn pháp lý duyệt trước khi bật; chưa duyệt thì câu trả lời nêu ngày đã dùng để người hỏi kiểm (chủ dự án duyệt 2026-12-30, #97).
- **FR-039**: Phần còn áp dụng của văn bản đã hết hiệu lực (spec 001 FR-033) MUST được trả với nhãn `ngoai_le`, kèm nguyên văn `condition` và `until`; quá `until` thì không trả. Chunk đang bị ngưng tại mốc xét (spec 001 FR-032) MUST mang nhãn `tam_ngung` thay cho nhãn khác, kèm ngày bắt đầu và kết thúc. Tra hai loại này qua `effect_refs` của chunk và `expiry_exceptions` của meta (chủ dự án duyệt 2026-12-30, #117, #120).
- **FR-042**: Kết quả MUST nêu thay đổi sắp tới của đúng quy định được trích, ở `thay_doi_sap_toi` (chủ dự án duyệt 2026-12-30, #97).
  - Cửa sổ: sau mốc muộn hơn giữa `as_of` và ngày hỏi, tới ngày hỏi + `UPCOMING_MONTHS`. `as_of` trước ngày hỏi thì không tra, vì thay đổi về sau không áp dụng cho việc đã xảy ra.
  - Tra bằng `relations.jsonl` và ngày của chunk, MUST NOT dựa vào độ giống nghĩa: quan hệ `amends`, `supplements`, `repeals`, `replaces`, `suspends` ở vị trí giao nhau hoặc nhắm cả văn bản; ngày hết của chính chunk; hướng dẫn mới của cùng Điều; phần hướng dẫn chờ công bố (`guidance_pending`).
  - Mỗi thay đổi một mục, kèm ngày bắt đầu và chunk chữ mới, dù chunk đó không nằm trong top-k. Chữ mới lấy từ VBHN đã gộp, không có thì từ văn bản sửa đổi. Quan hệ nhắm cả văn bản thì tìm quy định tương ứng trong chính văn bản thay thế (lọc `doc_id`); không thấy thì chỉ nêu tên văn bản và ngày.
  - Chunk đã có ở đây thì không lặp lại trong nhóm `sap_hieu_luc`. Cách nêu trong câu trả lời: spec 004 FR-013.
- **FR-043**: Ngày và loại việc trong câu hỏi MUST được đọc theo thứ tự sau (chủ dự án duyệt 2026-12-30, #97):
  1. Model tắt reasoning tách từng việc, chọn loại việc ở data-model §14, và chép nguyên văn cụm chỉ ngày của từng việc. Model MUST NOT tự tính ngày.
  2. Code kiểm cụm đó có nguyên văn trong câu người dùng viết (câu này hoặc các lượt trước), không so với câu đã được viết lại; kiểm loại việc có trong §14; đổi cụm ra ngày hoặc khoảng; chọn `as_of`.
  3. Bước 2 không đạt, hoặc câu hỏi có từ hai ngày khác nhau, thì chạy lại bước 1 một lần với reasoning.
  4. Vẫn không rõ thì hỏi lại theo FR-038. Model lỗi: câu hỏi có chữ chỉ ngày mà code nhận ra thì hỏi lại; không có thì dùng ngày hỏi và nói rõ.

  Bước này nằm sau công tắc `EVENT_TIME`, mặc định tắt. Reasoning dùng mặc định khi nào: chủ dự án chọn theo số đo SC-011.
- **FR-044**: Hai nhãn thêm (chủ dự án duyệt 2026-12-30):
  - `ap_dung_tro_ve_truoc`: `applies_from ≤ as_of < valid_from` (spec 001 FR-035), kể cả khi quy định đó nay đã hết hiệu lực. Chunk MUST được trả và làm căn cứ được; có `condition` thì chỉ kèm điều kiện đó. Quy định cũ mà nó thay ở cùng vị trí vẫn được trả: `condition` rỗng thì câu trả lời theo quy định mới; có `condition` thì nêu cả hai. Quy định chưa có hiệu lực ở ngày hỏi thì mang nhãn `sap_hieu_luc` kèm `applies_from`, và vẫn được trả khi hỏi về quá khứ (ngoại lệ của FR-004).
  - `co_the_da_het`: chunk còn hiệu lực ở `as_of` nếu chỉ xét ngày, nhưng `guidance_pending.from ≤ as_of` (spec 002 FR-041). MUST NOT là căn cứ duy nhất; trả kèm chunk của Điều luật đang áp dụng mà nó hướng dẫn; văn bản được hướng dẫn đã bị thay cả văn bản thì tìm quy định tương ứng như ở FR-042. `guidance_pending.from` sau `as_of` thì giữ nhãn thường, kèm `guidance_pending`.

### Key Entities

- **Kết quả truy xuất**: chunk kèm `hieu_luc`, `valid_from`, điểm, và cờ `thieu_ban_hien_hanh` nếu có (data-model §13).
- **PrecedentBundle**: gói trả về khi một chunk án lệ khớp: thẻ, Nội dung án lệ, Nhận định, Quyết định (và Nội dung vụ án khi cần).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-003**: Trên bộ câu hỏi văn bản đã bị thay (E8), tỷ lệ trích văn bản hết hiệu lực (stale rate) với `as_of` hôm nay bằng 0.
- **SC-004**: Độ phủ Điều top-5 trên bộ golden retrieval lao động (câu đủ ý) không giảm so với baseline (43/45 trước v2). Đo cả dense và dense + sparse, thêm bộ câu ngắn của spec 003 FR-009; bộ câu ngắn chưa có baseline nên lần đầu chỉ ghi số đo (#98).
- **SC-008**: 100% truy xuất án lệ trả đủ gói.
- **SC-009**: Trên bộ câu hỏi có yếu tố thời gian (hiện tại, quá khứ, tương lai gần, tương lai xa, nhiều ngày, ngoại lệ, tạm ngưng, áp dụng trở về trước, hướng dẫn chờ công bố; `as_of` và đáp án do người lập), 100% chunk trả về mang đúng nhãn, và 0 chunk không áp dụng ở `as_of` mang nhãn của quy định áp dụng ở `as_of`.
- **SC-010**: Mỗi lần luật đổi có ba câu hỏi: việc trước ngày đổi, việc sau ngày đổi, và hỏi hôm nay khi sắp đổi; ngày hỏi cố định trong từng ca. 100% câu trích đúng văn bản, đúng nhãn, đúng ngày; 100% câu thứ ba nêu được thay đổi sắp tới. Tỷ lệ câu nêu đúng con số hoặc nội dung đổi ghi riêng, lần đầu chưa đặt ngưỡng. Code chấm, không dùng LLM. Ít nhất 5 lần đổi (15 câu) (chủ dự án duyệt 2026-12-30).
- **SC-011**: 0 cụm ngày người dùng không viết đi qua bước đọc ngày. Trên bộ câu của SC-009 và SC-010, đo riêng khi có và không có reasoning: tỷ lệ đúng việc, đúng loại việc, đúng `as_of`; số lần hỏi lại; chi phí và thời gian mỗi câu.

## Chưa quyết

Việc dưới đây thuộc truy xuất, chủ dự án chưa chốt; không tự chọn khi làm task:

- **#95, thông tư và nghị định đứng trước luật**: trả luật kèm văn bản hướng dẫn, giới hạn số chunk mỗi văn bản, hay chỉ rerank.

## Assumptions

- BGE-M3 dense giữ làm mặc định; hybrid vẫn tắt trừ khi đo lại tốt hơn.
- Truy xuất theo liên kết (đi thêm một bước qua `cross_refs` và `relations.jsonl`) chưa làm ở đợt đầu; khi làm: giới hạn số chunk, vẫn lọc `as_of`, sau công tắc mặc định tắt, chỉ bật khi đo có lợi trên bộ câu hỏi cần nhiều văn bản. Chưa dùng cơ sở dữ liệu đồ thị (chủ dự án chốt 2026-12-25).
- Đợt đầu: văn bản lao động và `chung`, rồi án lệ. Giải đáp vướng mắc và bản án công bố lập chỉ mục ở đợt sau (T063), khi spec 002 T054, T055 xong.
- Bộ so tình huống án lệ thuộc spec của các use case dùng nó; ở đây chỉ trả đủ gói.
