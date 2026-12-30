# Research: 012-retrieval-v2

R13, R14, R22 chuyển từ `specs/002-ingestion-v2/research.md` ngày 2026-12-26, giữ nguyên số. R12, R15 và các mục khác vẫn ở spec 002. Mục mới đánh tiếp từ R23.

## R13. Lọc `as_of` trong Qdrant

- **Quyết định**: payload lưu `valid_from`, `valid_to` dạng ngày RFC 3339, tạo payload index kiểu `datetime`. Bộ lọc:
  `must = [valid_from ≤ as_of, should(valid_to ≥ as_of, valid_to là null)]` bằng `DatetimeRange` và `IsNull` lồng trong
  `Filter`; nhãn `dang_hieu_luc`. Truy vấn thứ hai cùng câu hỏi, `must = [as_of < valid_from ≤ ngày hỏi + UPCOMING_MONTHS tháng]`
  (mặc định 12), lấy tối đa `UPCOMING_K` chunk, nhãn `sap_hieu_luc`; chỉ chạy khi `as_of` không trước ngày hỏi (chủ dự án chốt 2026-12-25, #93). Hai truy vấn riêng để quy định sắp tới không đẩy quy định hiện hành khỏi top-k.
  Nhãn tính lúc truy xuất theo `as_of`, không lưu trong kho. Bật bằng biến `AS_OF_FILTER=1` (mặc định tắt, constitution VIII); collection chọn bằng `QDRANT_COLLECTION`
  sẵn có (`legal_chunks_v2`).
- **Đã xét**: mốc cố định 2027-12-31 cho nhóm sắp hiệu lực (hỏi về năm 2020 thì mọi luật từ 2021 đều thành "sắp áp dụng", hỏi sau 2027 thì nhóm
  luôn rỗng); lọc sau khi lấy top-k (thiếu kết quả khi văn bản cũ chiếm hết top-k); ghi `valid_to = 9999-12-31` thay
  null (giá trị giả trong kho, trái constitution V).

- **Sửa 2026-12-30** (chủ dự án duyệt, FR-004): bộ lọc trên chạy cho từng mốc. `as_of` bằng ngày hỏi thì vẫn là hai truy vấn. `as_of` khác ngày hỏi thì thêm một truy vấn ở ngày hỏi;
  gộp theo `chunk_id`, nhãn tính bằng code từ `valid_from`, `valid_to` và hai mốc (data-model §13). Cận trên của nhóm `sap_hieu_luc` là `max(ngày hỏi + UPCOMING_MONTHS, as_of)`.
  Bộ lọc của Qdrant chỉ thấy ngày hết hiệu lực chung, nên phần `ngoai_le` lấy bằng truy vấn riêng: chunk có `effect_refs` hoặc `expiry_exceptions`, đã qua `valid_to`.
  Phần áp dụng trở về trước cũng lấy bằng truy vấn riêng, khi `as_of` khác ngày hỏi: `applies_from ≤ as_of < valid_from` (FR-044).
- **Đã xét** (2026-12-30): chỉ tìm ở `as_of` (sai nhãn khi hỏi về tương lai, và không liên hệ được với hiện tại khi hỏi về quá khứ); quy mốc tương lai xa về một mốc gần (không cần: giữa hai lần
  thay đổi luật thì kết quả ở mọi ngày như nhau).

## R14. VBHN và văn bản gốc không cùng chiếm top-k

- **Quyết định**: payload có `consolidates` (doc_id văn bản gốc nếu chunk thuộc VBHN). Sau khi lấy kết quả, nếu có chunk
  VBHN và chunk văn bản gốc ở **vị trí giao nhau** (định nghĩa và hàm: spec 002 research R14) thì bỏ chunk văn bản gốc. Lấy dư `k + 5` để bù. Bỏ chunk sau khi lọc `as_of`, trong từng nhóm nhãn (R13); nhiều VBHN của cùng văn bản gốc thì lấy bản mới nhất có chunk đúng nhóm đó (data-model §12). Chọn theo `valid_from` cấp chunk, không so ngày ban hành của VBHN với `as_of` (chủ dự án chốt 2026-12-25, #93).
- **Văn bản sửa đổi và VBHN đã gộp nó**: chunk của văn bản sửa đổi bị bỏ khi mọi quan hệ có `source_locator` giao với nó đều nằm trong `amended_by_ref` của các chunk VBHN
  trong kho, và ít nhất một chunk VBHN đó cùng nhóm nhãn đã có trong kết quả. VBHN có đủ chữ sau khi sửa, và `amended_by_ref` vẫn cho nêu tên văn bản sửa
  đổi. Điều khoản thi hành, chuyển tiếp của văn bản sửa đổi không ứng với quan hệ nào nên không bị bỏ.
- **Vì sao giữ nhiều VBHN**: VBHN mới có thể đã gộp phần sửa đổi chưa có hiệu lực. Chữ đang áp dụng của Điều bị sửa khi đó chỉ còn ở VBHN trước, nên phải có cả hai để nêu "đang áp dụng" và "sắp áp dụng".
- **Đã xét**: không đưa văn bản gốc vào index khi đã có VBHN (mất khả năng tra theo `as_of` trước ngày hợp nhất).

## R22. Lọc lĩnh vực mềm (FR-011)

- **Quyết định** (#98, chủ dự án chốt 2026-12-25: cộng điểm, không loại lĩnh vực khác, luôn tìm nhóm dùng chung). Cách làm: trong mỗi nhóm nhãn
  hiệu lực (R13), lấy ứng viên bằng hai truy vấn cùng câu hỏi: một không lọc lĩnh vực, một chỉ lấy `domain = chung` (tối đa `COMMON_K`);
  gộp theo `chunk_id`, cộng `DOMAIN_BOOST` cho chunk thuộc lĩnh vực dự đoán, xếp lại rồi mới rerank. Điểm cộng chỉ ảnh hưởng việc chọn ứng viên,
  không đổi điểm của reranker, vì reranker đã đọc cả câu hỏi và nội dung chunk.
- **Tên lĩnh vực**: router v1 dùng `dan_su`, `hang_hai`, `hinh_su`, `lao_dong`, `to_tung_dan_su`, `to_tung_hinh_su`; kho v2 dùng `lao_dong`,
  `hon_nhan_gia_dinh`, `dat_dai`, `chung` (spec 001). Chỉ `lao_dong` trùng nhau, nên router phải đổi bộ ví dụ theo tên của spec 001 trước khi dùng với kho v2.
- **Đã xét**: giữ lọc cứng và chỉ bỏ lọc khi không có kết quả, như hiện nay (câu hỏi chạm hai lĩnh vực vẫn có kết quả ở một lĩnh vực nên không bao giờ
  được mở rộng); bỏ hẳn router (mất tín hiệu có ích khi kho lớn lên).

## R27. Đọc ngày trong câu hỏi và báo thay đổi sắp tới (FR-042, FR-043, FR-044)

- **Quyết định** (chủ dự án duyệt 2026-12-30, #97): model tách việc và chép nguyên văn cụm chỉ ngày, code đổi ra ngày và chọn `as_of`; thay đổi sắp tới tra theo quan hệ.
- **Chỗ đặt bước đọc ngày**: sau bước tách câu hỏi (`split`), trước bước tra cứu, trong `be/agent/graph.py`. Mỗi câu hỏi con mang `as_of` của nó vào lượt tra cứu.
- **Khi nào dùng reasoning**: LangGraph không tự chọn. Nó chỉ nối các bước; nhánh rẽ là hàm Python thuần, như các hàm `_after_*` đang có. Lượt đầu gửi `reasoning_effort = "none"`; code kiểm không đạt hoặc có từ hai ngày
  khác nhau thì gửi lại một lần với mức cao hơn. Đổi mức của cùng một model, chưa cần model thứ hai. `be/llm/openai_compat.py` đã nhận tham số này; `be/llm/groq.py` bỏ qua nó, nên phải đo trên đường gọi model đang dùng thật.
- **So cụm ngày với câu người dùng viết**: bước `rewrite` viết lại câu hỏi bằng LLM. So với câu đã viết lại thì ngày bịa ở bước đó vẫn qua được.
- **Tra thay đổi trước khi tổng hợp**, cho mọi chunk đã truy xuất, để model có chữ mới khi viết; có câu trả lời rồi thì bỏ thay đổi không chạm quy định được trích. Không gọi thêm model.
- **Căn cứ của `co_the_da_het`**: spec 002 research R26.
- **Đã xét**:
  - Chỉ dùng code để đọc ngày: câu có hai việc khác ngày thì code không biết ngày nào của việc nào.
  - Để model trả thẳng `as_of`: không kiểm được, trái constitution II.
  - Luôn bật reasoning: tốn thời gian và chi phí cho câu không có ngày. Đo ở SC-011 rồi mới chọn.
  - Tìm thay đổi sắp tới bằng độ giống nghĩa: chunk chữ mới có thể nằm ngoài top-k, và thay đổi của quy định khác bị báo nhầm.
  - Luôn hỏi lại khi thiếu ngày: hỏi thừa khi luật không đổi trong khoảng đó.
- **Giới hạn**: `kho_den_ngay` là ngày tải văn bản gần nhất, không chứng minh kho đủ mọi văn bản ban hành tới ngày đó.
