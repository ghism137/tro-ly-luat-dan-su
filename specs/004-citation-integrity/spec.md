# Feature Specification: Toàn vẹn trích dẫn — trích dẫn có cấu trúc, resolver viện dẫn, xung đột quy định

**Feature Branch**: `004-citation-integrity`

**Created**: 2026-12-20

**Status**: Draft

**Input**: User description: "Model không được tự viết số hiệu/Điều: câu trả lời trả về chunk_id cho từng khẳng định, code dựng trích dẫn. Thêm resolver viện dẫn lúc ingest sinh bảng citation_links với trạng thái chuẩn, bảng errata có duyệt, và quy tắc xử lý xung đột theo cấp hiệu lực/cơ quan/thời điểm như file 5."

Nguồn: Doc_for_v2 file 5 (toàn bộ), file 2 (vấn đề 10, validator chỉ kiểm từ vựng).

## Clarifications

### Session 2026-12-20 (issue #19)

- Q: Kiểm tra entailment cho khẳng định có số liệu làm ngay hay để sau? → A: Làm ngay trong MVP, chỉ cho khẳng định có số liệu, bằng model open-weight tự host (chi phí theo giờ GPU, không theo token) (FR-009).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Trích dẫn không thể bịa (Priority: P1)

Mỗi khẳng định trong câu trả lời gắn với một hoặc nhiều chunk đã truy xuất; tên văn bản, số hiệu, Điều/Khoản/Điểm hiển
thị do code dựng từ metadata của chunk. Khẳng định không gắn được chunk bị loại hoặc thay bằng "chưa đủ căn cứ".

**Why this priority**: S15; nền cho mọi tính năng rà soát (spec 007) và sinh hợp đồng (spec 011).

**Independent Test**: Bộ bẫy trích dẫn: model cố ghi số hiệu/Điều không có trong ngữ cảnh; 0 trích dẫn như vậy lọt ra.

**Acceptance Scenarios**:

1. **Given** model trả khẳng định gắn chunk Khoản 1 nhưng viết "khoản 2", **When** dựng câu trả lời, **Then** trích dẫn hiển thị là Khoản 1 (từ metadata).
2. **Given** khẳng định không gắn chunk nào, **When** validator chạy, **Then** khẳng định bị loại hoặc gắn "chưa đủ căn cứ".
3. **Given** quy định được trích có thay đổi từ 2027-03-01 và kho có chunk chữ mới, **When** dựng câu trả lời, **Then** có câu mở đầu "Nhưng từ ngày 01/03/2027, áp dụng …" do code dựng, nội dung mới là khẳng định gắn chunk chữ mới (FR-013).
4. **Given** khẳng định chỉ gắn một chunk nhãn `co_the_da_het`, **When** validator chạy, **Then** khẳng định bị loại hoặc gắn "chưa đủ căn cứ" (FR-003).

---

### User Story 2 - Viện dẫn trong văn bản luật có trạng thái (Priority: P1)

Mọi câu "theo Điều X Luật Y" trong kho được tách thành bản ghi liên kết với trạng thái chuẩn (resolved_exact,
resolved_official_errata, resolved_inferred, candidate, unresolved_not_found, unresolved_ambiguous, external,
target_not_in_force). Agent chỉ đi theo liên kết được phép; liên kết `candidate` hiển thị "có thể là …".

**Independent Test**: Bộ bẫy S1/S2 (bản sao có số hiệu/số Điều sai); resolver gắn đúng trạng thái, agent không dùng làm căn cứ.

**Acceptance Scenarios**:

1. **Given** viện dẫn "Nghị định 145/2020/NĐ-CB", **When** resolver chạy, **Then** trạng thái `unresolved_not_found` kèm ứng viên 145/2020/NĐ-CP, và câu trả lời dùng mẫu câu S1 của file 5.
2. **Given** viện dẫn tới văn bản đã hết hiệu lực tại `as_of`, **When** trả lời, **Then** nêu văn bản thay thế (`replaced_by`) và ngày.

---

### User Story 3 - Xung đột quy định được xử lý thống nhất (Priority: P2)

Khi hai quy định có hiệu lực tại `as_of` cho kết quả khác nhau: khác cấp → chọn cấp cao hơn và nêu quy định kia; cùng cơ
quan → chọn văn bản sau và nêu cả hai, nhưng từ 01/03/2027 phải xét quy định cụ thể hơn trước (FR-007); còn lại → nhãn "xung đột cần luật sư đánh giá", không tự chọn.

**Independent Test**: Bộ bẫy S7/S8/S9 (cặp thật hoặc giả lập) cho đúng hành vi; S8 chạy với ngày hỏi trước và từ 2027-03-01.

**Acceptance Scenarios**:

1. **Given** một nghị định và một thông tư trái nhau, **When** trả lời, **Then** theo nghị định và nêu quy định của thông tư.
2. **Given** hai nghị định trái nhau, `as_of` và ngày hỏi đều trước 2027-03-01, **When** trả lời, **Then** theo nghị định ban hành sau và nêu cả hai.
3. **Given** cùng hai nghị định đó, ngày hỏi từ 2027-03-01, cặp này chưa có trong bảng ưu tiên, **When** trả lời, **Then** nêu cả hai, ghi nghị định nào ban hành sau, gắn `conflict_needs_review`, không tự chọn.

### Edge Cases

- Chunk có bản ghi errata: hiển thị cả nguyên văn và nội dung đính chính kèm nguồn.
- Rule engine không dùng ngưỡng từ văn bản có lỗi chưa xác nhận: trả "không xác định".
- Quy định địa phương: liên kết `external`, câu trả lời nói rõ phụ thuộc tỉnh.
- Quy định `sap_hieu_luc` (spec 012 FR-004) được dùng để trả lời và đề xuất, nhưng câu trả lời phải nêu quy định đang áp dụng trước, rồi nêu quy định sắp áp dụng kèm ngày có hiệu lực. Không được viết như đang áp dụng. Chunk mang cờ `thieu_ban_hien_hanh` (spec 012 FR-035) thì câu trả lời phải nói kho chưa có bản đang áp dụng của quy định này; câu đó dựng bằng code, không để LLM tự viết.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Đầu ra LLM ở bước tổng hợp MUST có cấu trúc: danh sách khẳng định, mỗi khẳng định kèm `chunk_id` đã có trong ngữ cảnh.
- **FR-002**: Trích dẫn hiển thị MUST được dựng bằng code từ metadata chunk (short_name, official_number, article, article_title, clause, point, source_url).
- **FR-003**: Validator MUST kiểm: chunk_id có trong ngữ cảnh, nhãn hiệu lực của chunk cho phép dùng làm căn cứ (spec 012 data-model §13; sửa 2026-12-30), số liệu trong khẳng định có trong chunk được gắn (giữ kiểm tra từ vựng hiện có). Theo nhãn: `da_het_hieu_luc`, `sap_hieu_luc`, `se_het_hieu_luc` thì khẳng định phải nêu ngày hết hoặc ngày bắt đầu; `chi_ap_dung_hien_nay` không được làm căn cứ cho việc xảy ra ở `as_of`; `ngoai_le` phải kèm điều kiện; `tam_ngung` không được làm căn cứ; `ap_dung_tro_ve_truoc` phải nêu ngày bắt đầu áp dụng, có điều kiện thì kèm điều kiện; `co_the_da_het` không được là căn cứ duy nhất của một khẳng định (chủ dự án duyệt 2026-12-30).
- **FR-004**: Resolver MUST chạy lúc ingest, sinh `citation_links` theo schema file 5 mục 2, có phiên bản. Đầu vào là `cross_refs` của chunk (spec 002 FR-032): câu chữ gốc, vị trí và đích đã nối; resolver chỉ thêm trạng thái, ứng viên và bản đính chính, MUST NOT trích viện dẫn lần thứ hai (chủ dự án duyệt 2026-12-26). `cross_refs` có đích `null` thì resolver tìm ứng viên rồi gán `candidate`, `unresolved_*` hoặc `external`; tìm được ứng viên cũng không ghi ngược vào `cross_refs`.
- **FR-005**: Bảng `errata` MUST chỉ nhận bản ghi có nguồn đính chính và người duyệt; không sửa nội dung chunk.
- **FR-006**: Retrieval và tool MUST không mở rộng truy vấn theo liên kết `candidate`, `unresolved_*`, `external`.
- **FR-007**: Bộ xử lý xung đột MUST theo thuật toán file 5 mục 4, đọc bảng thứ bậc `level` theo `doc_type` từ dữ liệu cấu hình, với các quy tắc sau (sửa 2026-12-30, chủ dự án duyệt; căn cứ khoản 4 Điều 58 Luật 64/2025/QH15, khoản 3 đến khoản 6 Điều 68 Luật 32/2026/QH16):
  - Khác cấp: chọn quy định cấp cao hơn, nêu quy định kia.
  - Cùng cơ quan ban hành, `as_of` và ngày hỏi đều trước 2027-03-01: chọn văn bản ban hành sau, nêu cả hai.
  - Cùng cơ quan ban hành, `as_of` hoặc ngày hỏi từ 2027-03-01: luật mới xét quy định điều chỉnh trực tiếp, cụ thể hơn trước, rồi mới tới văn bản ban hành sau. Quy định nào cụ thể hơn lấy từ bảng ưu tiên do người có chuyên môn pháp lý duyệt; bảng ghi hai bên ngang nhau thì chọn văn bản ban hành sau. Cặp chưa có trong bảng: nêu cả hai, ghi văn bản nào ban hành sau, gắn `conflict_needs_review`.
  - Cùng cấp, khác cơ quan ban hành: theo bảng ưu tiên; cặp chưa có trong bảng thì nêu cả hai, gắn `conflict_needs_review`.
  - Code và LLM MUST NOT tự kết luận quy định nào cụ thể hơn.
- **FR-008**: Mẫu câu cho các trạng thái (S1, S3, xung đột) và các câu ở FR-011, FR-013, FR-014 MUST thống nhất giữa backend và frontend.
- **FR-009**: Khẳng định có số liệu MUST được kiểm tra entailment, tức đoạn trích có thật sự hỗ trợ khẳng định không, bằng model open-weight tự host. Làm ngay trong MVP; khẳng định không có số liệu thì không kiểm bước này (chủ dự án chốt 2026-12-20, #19).
- **FR-010**: Câu trả lời trích văn bản có `status = chua_xac_dinh` MUST kèm câu "Chưa xác nhận tình trạng hiệu lực của văn bản này", dựng bằng code từ metadata, không để LLM tự viết. Văn bản vẫn được dùng làm căn cứ bình thường (spec 001 FR-029; chủ dự án chốt 2026-12-24).
- **FR-011**: Câu nói về tình trạng hiệu lực của mỗi trích dẫn MUST được dựng bằng code từ nhãn và ngày của chunk, không để LLM tự viết (chủ dự án duyệt 2026-12-30):

  | Nhãn (spec 012 data-model §13) | Câu dựng |
  |---|---|
  | `dang_hieu_luc` | Không thêm câu, trừ khi `as_of` khác ngày hỏi: "Quy định này áp dụng tại ngày …, đến nay vẫn còn hiệu lực." Có `guidance_pending.from` sau `as_of` mà không sau ngày hỏi thì thay bằng: "Quy định này áp dụng tại ngày …; từ ngày … có thể đã hết hiệu lực, chưa thấy công bố tiếp tục áp dụng." |
  | `da_het_hieu_luc` | "Quy định này áp dụng tại ngày …, đã hết hiệu lực sau ngày …." |
  | `chi_ap_dung_hien_nay` | "Quy định hiện nay, có hiệu lực từ ngày …; không tự áp dụng cho việc xảy ra ngày …." |
  | `sap_hieu_luc` | "Áp dụng từ ngày …." |
  | `se_het_hieu_luc` | "Đang áp dụng, hết hiệu lực sau ngày …." |
  | `ngoai_le` | "Đã hết hiệu lực từ ngày …, chỉ còn áp dụng cho: “…”." |
  | `tam_ngung` | "Đang tạm ngưng hiệu lực từ ngày … (đến ngày … / chưa có ngày kết thúc)." |
  | `ap_dung_tro_ve_truoc` | "Có hiệu lực từ ngày …, áp dụng cho cả việc xảy ra từ ngày …." Có điều kiện thì thêm: "Chỉ áp dụng cho: “…”." Nay đã hết thì thêm: "Đã hết hiệu lực sau ngày …." |
  | `co_the_da_het` | "Hướng dẫn này có thể đã hết hiệu lực từ ngày … vì {văn bản} thay đổi {Điều được hướng dẫn}; chưa thấy công bố tiếp tục áp dụng." Ngày hỏi còn trước ngày đó thì dùng câu `cho_cong_bo` ở FR-013 |

  Câu trả lời nêu quy định đang áp dụng trước, quy định sắp áp dụng sau. Có hai mốc trở lên thì chia theo từng mốc.
- **FR-012**: Câu trả lời MUST cho biết tình trạng hiệu lực được kiểm tới ngày nào, lấy từ `status_checked_at` (spec 001 FR-034): "Tình trạng hiệu lực kiểm ngày …". Trường này trống thì dùng câu của FR-010 (chủ dự án duyệt 2026-12-30).
- **FR-013**: Mỗi thay đổi trong `thay_doi_sap_toi` của quy định được trích (spec 012 FR-042) MUST được nêu sau phần trả lời chính, xếp theo ngày. Câu mở đầu do code dựng (chủ dự án duyệt 2026-12-30, #97):

  | `loai` | Câu mở đầu |
  |---|---|
  | `sua_thay` | "Nhưng từ ngày …, áp dụng {trích dẫn}:" |
  | `bo_sung` | "Từ ngày …, có thêm quy định tại {trích dẫn}:" |
  | `het_khong_co_thay_the` | "Quy định này hết hiệu lực từ ngày …; kho chưa có quy định thay thế." |
  | `tam_ngung` | "Quy định này tạm ngưng hiệu lực từ ngày … (đến ngày … / chưa có ngày kết thúc)." |
  | `huong_dan_moi` | "Từ ngày …, có hướng dẫn mới tại {trích dẫn}:" |
  | `cho_cong_bo` | "Từ ngày …, {văn bản} thay đổi {Điều được hướng dẫn}; hướng dẫn này đang chờ công bố có tiếp tục áp dụng hay không." |

  Sau dấu hai chấm là nội dung mới, viết thành khẳng định gắn chunk chữ mới (FR-001). Không có khẳng định nào qua validator thì vẫn MUST nêu câu mở đầu kèm trích dẫn. Kho chưa có chữ mới thì nêu tên văn bản, ngày, và nói kho chưa có nội dung này.
- **FR-014**: `as_of` sau ngày hỏi thì câu trả lời MUST có câu do code dựng: "Theo văn bản đã có trong kho đến ngày {kho_den_ngay}; từ nay tới ngày … có thể có quy định mới." (`kho_den_ngay`: spec 012 FR-036) (chủ dự án duyệt 2026-12-30).

### Key Entities

- **Claim**: khẳng định trong câu trả lời + danh sách chunk_id.
- **CitationLink**: viện dẫn trong văn bản luật và trạng thái (file 5 mục 2).
- **Errata**: lỗi đã xác nhận trong văn bản gốc và nội dung đính chính.
- **AuthorityLevel**: thứ bậc hiệu lực theo `doc_type`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Unsafe citation rate = 0 trên bộ bẫy (file 5 mục 8).
- **SC-002**: Resolver accuracy ≥ 90% trên bộ viện dẫn có nhãn.
- **SC-003**: Bộ eval citation hiện có không giảm so với baseline (spec 003).
- **SC-004**: Trên bộ câu của spec 012 SC-010: 100% câu nói về thời gian khớp nhãn và ngày của chunk, và 100% thay đổi sắp tới của quy định được trích được nêu. Kiểm bằng code, không dùng LLM (chủ dự án duyệt 2026-12-30).

## Assumptions

- Bảng thứ bậc văn bản và bảng ưu tiên luật chung/chuyên ngành cần người có chuyên môn pháp lý duyệt; trước khi duyệt, mọi xung đột ngoài quy tắc "khác cấp" và "cùng cơ quan" trước 2027-03-01 đều gắn `conflict_needs_review`.
- Từ 2027-03-01 chưa rõ quy tắc chọn văn bản tính theo ngày xảy ra việc hay ngày áp dụng pháp luật, nên FR-007 lấy cách thận trọng: một trong hai mốc từ ngày đó thì theo luật mới.
- Tra vbpl.vn cho resolver dùng chung cơ chế với spec 008.
