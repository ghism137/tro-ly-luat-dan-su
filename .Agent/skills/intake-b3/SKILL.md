---
name: "intake-b3"
description: "Bước B3 của quy trình nhập văn bản luật tải tay (spec 002): đọc văn bản đã qua B1/B2 (và trang nguồn đã lưu, nếu có), đề xuất metadata còn thiếu và quan hệ sửa đổi/thay thế/hướng dẫn, mỗi giá trị kèm câu trích nguyên văn. Ghi duy nhất vào Data/xu_ly/{id}/proposed.*. Dùng khi được giao 'chạy B3', 'đề xuất metadata', 'intake-b3 LD-02'."
argument-hint: "<id> [<id> ...] | all [--redo]"
---

# B3: đề xuất metadata và quan hệ có bằng chứng

Bạn là agent làm bước B3 (Gemini trong Antigravity; Claude làm cùng định dạng). Bạn **đề xuất**, không quyết định: code
B4 sẽ kiểm từng câu trích bạn ghi, người B5 duyệt. Một giá trị không có câu trích nguyên văn đúng là giá trị **bị bỏ**.
Vì vậy để trống tốt hơn đoán.

Chuẩn gốc: `specs/001-data-contract/contracts/` (schema), `specs/001-data-contract/spec.md` FR-013–FR-018,
`specs/002-ingestion-v2/spec.md` mục quy trình B1–B5. Skill này không chép lại schema; khi phân vân, đọc schema.

## 0. Phạm vi ghi (bắt buộc)

- **Chỉ ghi** `Data/xu_ly/{id}/proposed.meta.json` và `Data/xu_ly/{id}/proposed.relations.jsonl`.
- **Không** sửa `nhap/`, `catalog.csv`, file trong `van_ban/`, `.meta.json`, `manifest.jsonl`, `relations.jsonl`,
  code, spec. Không commit (`xu_ly/` bị gitignore). Không gọi API model, không tải gì từ mạng.
- Dữ liệu nằm **ngoài repo**, trong `Data/` cạnh repo, chia theo việc: `danh_muc/`, `nhap/`, `xu_ly/`, `van_ban/`, `bieu_mau/` (biến `DATA_ROOT` đổi được).
  Mọi đường dẫn `Data/…` trong skill này tính từ đó. Không tự tạo worktree; không cần worktree vì không sửa file nào của repo.

## 1. Chọn văn bản

- Đối số là mã dòng danh mục (`LD-02`, `HN-03`…). `all` = mọi dòng có `download_status = da_tai` trong
  `Data/danh_muc/catalog.csv` mà `xu_ly/{id}/` đã có đầu vào ở mục 2 và **chưa** có `proposed.meta.json`.
- `--redo`: làm lại cả dòng đã có `proposed.*` (ghi đè).
- Làm **từng văn bản một**, ghi file xong rồi mới sang văn bản sau.

## 2. Đầu vào của một văn bản `{id}`

| File | Do ai sinh | Dùng để |
|---|---|---|
| Dòng `{id}` trong `Data/danh_muc/catalog.csv` | Người | `official_number`, `doc_id`, `domain`, `groups`, `role`, `notes` |
| `xu_ly/{id}/intake.json` | B1 | Tên file văn bản đã đặt (`file_name`), đường dẫn, các bản lưu trang nguồn (nếu có) |
| `xu_ly/{id}/text.md` | B2 | Toàn văn bản chữ. **Không chứa chữ của chú thích**, chỉ có dấu `[^n]` |
| `xu_ly/{id}/text__plNN.md`, `structure__plNN.json` | B2 | Phụ lục ở file riêng (nếu có). Không trích gì từ đây: B5 chép meta của phụ lục từ văn bản mẹ |
| `xu_ly/{id}/structure.json` | B2 | `nodes`: cây Điều/Khoản/Điểm (`locator`, `children`). `footnotes[]`: `marker`, `text` (chữ chú thích), `anchor` (đơn vị nhỏ nhất chứa dấu). `fields`: trường B2 đã trích |
| `{so_hieu_chuan}__…__nguon[-n].html` | Người tải, chỉ trường hợp đặc biệt | Trang chi tiết trên nguồn: tình trạng hiệu lực, ngày hiệu lực, lược đồ quan hệ |

Thiếu `intake.json`, `text.md`, `structure.json`, hoặc một trong hai file JSON có `stopped` khác `null`: **dừng văn bản
đó**, ghi một dòng vào báo cáo cuối (mục 7) "chưa qua B1/B2" kèm `stopped.code`. Không tự trích chữ từ docx. Không có
bản lưu trang nguồn là bình thường: làm tiếp, chỉ dùng văn bản; không mở link trên mạng.

Đọc theo thứ tự: phần đầu văn bản (quốc hiệu → tên văn bản → căn cứ), điều cuối về hiệu lực thi hành và điều khoản
chuyển tiếp, chú thích (VBHN), rồi trang nguồn nếu có. Sau đó đọc **mọi Điều** còn lại để tìm câu bãi bỏ, thay thế
(mục 5).

## 3. Luật câu trích (áp cho mọi giá trị)

`provenance = {"method": "agent", "evidence": "...", "evidence_file": "...", "agent": "gemini"}` (Claude ghi `sonnet`/`opus`).

1. `evidence` là **một đoạn liền, chép nguyên văn**: giữ dấu, chữ hoa/thường, số, dấu câu. Không viết lại, không tóm tắt,
   không dùng "…" để nối hai đoạn, không thêm ngoặc. Dài 5–500 ký tự (riêng `consolidated_through` tới 2000); đủ để thấy giá trị, không cần cả câu dài.
2. `evidence_file` là **tên file** (không đường dẫn): `file_name` trong `intake.json` nếu trích từ `text.md` **hoặc từ chú
   thích** (không ghi `text.md`, `structure.json`; văn bản ở nhiều file vẫn ghi `file_name`), hoặc tên trong `source_snapshot` nếu trích từ trang nguồn. Với HTML,
   chép phần chữ hiển thị, không chép thẻ HTML. Một câu trích nằm trọn trong `text.md` **hoặc** trọn trong một
   `footnotes[].text`; không ghép hai nơi.
3. Giá trị phải **đọc ra được từ chính câu trích**: ngày trong câu trích = giá trị ngày; số hiệu xuất hiện trong câu.
   Ngày không viết thành số ("kể từ ngày ký", "sau 45 ngày kể từ ngày công bố"): không tự tính, đưa trường đó vào
   `not_found` kèm câu đó trong `reason`. Câu nói cả văn bản có hiệu lực kể từ ngày ký, ngày ban hành thì B4 tự điền
   `valid_from` bằng ngày ký (FR-016 ý 13); bạn vẫn ghi `not_found`.
4. Hai nguồn nói khác nhau (văn bản ↔ trang nguồn ↔ danh mục): không chọn hộ. Ghi giá trị theo văn bản, thêm một mục vào
   `conflicts` nêu cả hai câu trích.

## 4. `proposed.meta.json`

Chỉ đề xuất các trường sau; các trường còn lại do code (B1/B2) hoặc người điền, **không ghi**.

| Trường | Lấy từ | Ghi chú |
|---|---|---|
| `doc_type` | Tên loại văn bản ở phần đầu ("LUẬT", "NGHỊ ĐỊNH", "THÔNG TƯ"…) | Enum trong `document-meta.schema.json`. VBHN → `vbhn`; Bộ luật → `bo_luat` |
| `official_title` | Tên đầy đủ ở phần đầu | Chép đúng, gộp các dòng thành một dòng, tối thiểu 10 ký tự. Tên chỉ một, hai chữ ("LAO ĐỘNG") thì ghi cả dòng loại văn bản ("BỘ LUẬT LAO ĐỘNG") và trích cả hai dòng |
| `short_name` | Tên gọi ngắn thường dùng | Ví dụ "Bộ luật Lao động 2019", tối thiểu 3 ký tự. `evidence` là tên đầy đủ |
| `valid_from` | Điều về hiệu lực thi hành; VBHN: phần mở đầu; hoặc "Ngày có hiệu lực" trên trang nguồn đã lưu | Câu trích có đúng một ngày hiệu lực, đứng sau "hiệu lực …", "thi hành từ" hoặc "áp dụng từ". Văn bản không ghi rõ ngày: đưa vào `not_found`. Nhiều mốc: lấy mốc của câu chung "Luật này có hiệu lực…", các mốc khác ghi vào `effective_exceptions`. VBHN: xem dưới bảng |
| `effective_exceptions` | Điều về hiệu lực thi hành: câu ghi một số Điều/Khoản/điểm có hiệu lực từ ngày khác, hoặc hết hiệu lực vào ngày riêng | `value` là mảng `{"locators", "valid_from", "valid_to", "provenance"}`, mỗi mục tự mang câu trích, không ghi `provenance` chung. `valid_to` là ngày cuối còn hiệu lực, chỉ ghi khi câu nêu ngày hết; câu chỉ nêu ngày hết thì `valid_from` là `valid_from` chung của văn bản. Mọi `locators` phải có trong `structure.json`. Không có thì bỏ trường. Ngày không viết thành số: đưa vào `not_found` |
| `retroactive` | Điều về hiệu lực, chuyển tiếp: câu cho áp dụng, thực hiện từ một ngày **sớm hơn** `valid_from` | Xem mục "Hiệu lực trở về trước và đổi ngày". Không có thì bỏ trường |
| `expiry_exceptions` | Câu văn bản nói chính nó hết hiệu lực, có phần "trừ …" | Xem mục "Ngoại lệ và ngày tự hết hiệu lực". Không có thì bỏ trường |
| `signers` | **Chỉ khi** `structure.json` không có: khối chữ ký cuối văn bản | Mảng họ tên, không kèm chức vụ. Không đọc được thì bỏ trường, không đoán |
| `valid_to` | Trang nguồn đã lưu ("Ngày hết hiệu lực"), văn bản thay thế nói rõ, hoặc chính văn bản ghi ngày nó hết hiệu lực | Là **ngày cuối còn hiệu lực**: câu "hết hiệu lực kể từ ngày X", "đến trước ngày X" thì ghi ngày trước X; "có hiệu lực đến hết ngày X" thì ghi X. Không có thì ghi `null`, **không** cần provenance |
| `status` | **Chỉ** trang nguồn đã lưu ("Tình trạng hiệu lực") | Không có bản lưu: **không ghi** trường này, B4 tự kết luận từ quan hệ đã trích, không được thì lấy từ danh mục (spec 002 FR-026). Vì vậy phải trích **đủ** mọi câu bãi bỏ, thay thế (ở mọi Điều) và sửa đổi. `con_hieu_luc` / `het_hieu_luc_mot_phan` / `het_hieu_luc_toan_bo` / `chua_co_hieu_luc`. Không suy từ nội dung văn bản. `evidence` chứa cụm tình trạng trên trang, `evidence_file` là bản lưu |
| `is_consolidated`, `consolidates`, `consolidated_through` | VBHN: câu mở đầu "… được sửa đổi, bổ sung bởi: 1. …" | `is_consolidated` = `true` khi `doc_type` là `vbhn`. `consolidates` = `doc_id` văn bản gốc; `consolidated_through` = mảng `doc_id` mọi văn bản sửa đổi trong danh sách. Số hiệu của từng `doc_id` phải nằm trong câu trích của trường đó |
| `parent_doc_id` | Phụ lục/biểu mẫu: văn bản ban hành kèm | Văn bản thường: `null` |
| `source_doc_id` | Mã văn bản trên trang nguồn (ví dụ `ItemID` trong URL) | Không thấy thì bỏ qua |
| `yeu_to_quyet_dinh` | **Chỉ án lệ** (`AL-…`): mục Khái quát và Nội dung án lệ trong `text.md` | `value` là mảng `{"yeu_to", "evidence"}`: mỗi phần tử một tình tiết Tòa coi là quyết định, `evidence` chép nguyên văn từ hai mục đó. Không ghi `provenance` |

Không ghi `amends`, `amended_by`, `replaces`, `replaced_by`, `guides`: code sinh từ quan hệ (FR-017).

**VBHN** (`doc_type = vbhn`):

- `valid_from` là ngày hiệu lực của **văn bản gốc**, ghi ở phần mở đầu; không phải ngày ký VBHN, không phải ngày của văn
  bản sửa đổi. Câu trích dừng trước "được sửa đổi, bổ sung bởi" để chỉ có một ngày hiệu lực.
- **Bắt buộc có `consolidates`** khi văn bản ghi số hiệu gốc: thiếu nó thì B4 loại mọi quan hệ lấy từ chú thích.
- `consolidated_through`: trích đoạn liền ngắn nhất chứa đủ các số hiệu, và ghi đủ mọi văn bản trong danh sách. Dài quá 2000 ký tự thì không ghi trường, nêu các
  số hiệu trong `not_found`.

**Một lỗi schema làm B4 bỏ cả file** `proposed.meta.json` (câu trích ngoài giới hạn độ dài, thiếu `agent`, khóa lạ…). `id` và
`doc_id` chép từ `intake.json`. Giá trị chuỗi không có khoảng trắng, xuống dòng ở đầu, cuối.

Nếu thấy giá trị B2 đã trích (`official_number`, `issued_date`, `issuer` trong `structure.json`) sai so với văn bản, không
sửa, ghi vào `conflicts`.

Định dạng:

```json
{
  "id": "LD-02",
  "doc_id": "145_2020_ND-CP",
  "agent": "gemini",
  "created_at": "2026-12-21",
  "fields": {
    "doc_type": {
      "value": "nghi_dinh",
      "provenance": {"method": "agent", "evidence": "NGHỊ ĐỊNH\nQuy định chi tiết và hướng dẫn thi hành một số điều của Bộ luật Lao động về điều kiện lao động và quan hệ lao động",
                     "evidence_file": "145_2020_ND-CP__dieu_kien_lao_dong.docx", "agent": "gemini"}
    },
    "valid_from": {
      "value": "2021-02-01",
      "provenance": {"method": "agent", "evidence": "Nghị định này có hiệu lực thi hành kể từ ngày 01 tháng 02 năm 2021.",
                     "evidence_file": "145_2020_ND-CP__dieu_kien_lao_dong.docx", "agent": "gemini"}
    },
    "valid_to": {"value": null}
  },
  "not_found": [
    {"field": "source_doc_id", "reason": "Trang nguồn không hiện mã văn bản"}
  ],
  "conflicts": [],
  "notes": ""
}
```

`evidence` có xuống dòng thì giữ `\n` như trong `text.md` (B4 gộp khoảng trắng khi so). Ví dụ trên chỉ minh họa định
dạng; giá trị và tên file thật lấy từ văn bản đang làm.

## 5. `proposed.relations.jsonl`

Mỗi dòng một quan hệ, đúng `relation.schema.json` **trừ `relation_id`** (B4 tính). Hướng quan hệ: `source` là văn bản
**gây ra** thay đổi, `target` là văn bản bị tác động. Mỗi dòng phải ghi đủ `type`, `source_doc_id`, `source_locator`,
`target_doc_id`, `target_locator`, `effective_from`, `provenance` (giá trị có thể `null`); ngoài ra chỉ được thêm `partial`, `exceptions`.
Một đầu của quan hệ phải là văn bản đang làm (VBHN: hoặc `target` là `consolidates` của nó, hoặc với `repeals`,
`replaces`, `amends`, `supplements` lấy từ thân văn bản thì `source` là `consolidates`); quan hệ giữa hai văn bản khác bị loại.

| Thấy gì | `type` | source → target |
|---|---|---|
| "Sửa đổi, bổ sung khoản 2 Điều 10 như sau" trong luật sửa đổi | `amends` (thêm mới hẳn một Điều/Khoản: `supplements`) | luật sửa đổi, vị trí câu đó → văn bản bị sửa, `d10k2` |
| "Bãi bỏ Điều 5", "… hết hiệu lực kể từ ngày …" | `repeals` | văn bản bãi bỏ → văn bản/điều bị bãi bỏ |
| "Nghị định này thay thế Nghị định số …" | `replaces` | văn bản mới → văn bản cũ (`target_locator: null`) |
| "quy định chi tiết …", "hướng dẫn thi hành … của Bộ luật …" | `guides` | văn bản hướng dẫn, Điều của nó → luật được hướng dẫn, Điều của luật (mục Văn bản hướng dẫn) |
| Chú thích VBHN "Khoản này được sửa đổi theo quy định tại khoản 1 Điều 1 của Luật số …, có hiệu lực kể từ ngày …" | `amends` | luật sửa đổi (vị trí trong luật sửa đổi nếu chú thích nêu) → văn bản gốc, vị trí khoản được chú thích |
| VBHN | `consolidates` | VBHN → văn bản gốc |
| Câu bãi bỏ, thay thế trong thân VBHN (không phải chú thích) | `repeals`, `replaces` | **văn bản gốc** (`consolidates`) → văn bản bị tác động |
| Câu sửa đổi, bổ sung văn bản khác trong thân VBHN (không phải chú thích) | `amends`, `supplements` | **văn bản gốc** (`consolidates`), vị trí câu → văn bản bị sửa, vị trí bị sửa |
| Lược đồ trên trang nguồn đã lưu (nếu có) | theo nhãn trên trang | `evidence_file` = bản lưu trang nguồn |

- **Vị trí** (`source_locator`, `target_locator`): `d{Điều}[k{Khoản}][p{điểm}]`, Điều kèm chữ viết thường (`d10a`), điểm
  bỏ dấu (`đ` → `dd`); `mo-dau` = phần mở đầu; `plNN` = phụ lục; `null` = cả văn bản. Tra `structure.json` để chắc số.
  `target_locator` trong văn bản đang làm (VBHN: cả khi đích là văn bản gốc) phải có trong `nodes`; mỗi đơn vị một dòng,
  không ghi khoảng (`d5k1-k3`). Biết vị trí thì không để `null`. Với `repeals`, `replaces`, `null` = tác động cả văn bản;
  với `amends`, `supplements`, `null` = không rõ chỗ sửa, B4 chặn để người duyệt điền: chỉ để `null` khi câu trích thật sự không nêu vị trí.
- **`doc_id` văn bản kia**: lấy cột `doc_id` trong `catalog.csv` theo số hiệu. Không có trong danh mục thì tự dựng từ số
  hiệu: bỏ dấu, `Đ` → `D`, `/` → `_`, chữ hoa (`12/2022/NĐ-CP` → `12_2022_ND-CP`, `01/VBHN-VPQH` → `01_VBHN-VPQH`); phải
  khớp mẫu `doc_id` trong `common.schema.json`. B4 sẽ gắn cờ văn bản ngoài danh mục, bạn không cần làm.
- **`effective_from`** bắt buộc với `amends`, `supplements`, `repeals`, `replaces`: ngày thay đổi có hiệu lực, đọc từ câu
  trích (thường là điều hiệu lực của văn bản source, hoặc ngày ghi trong chú thích VBHN). Không có ngày theo luật dưới đây
  thì **không ghi quan hệ đó**, đưa vào `not_found` của `proposed.meta.json` (`"field": "relation"`, `reason` nêu câu trích).
  `guides`, `consolidates`: có thì ghi, không có thì `null`.
- **Câu trích của quan hệ** phải chứa số hiệu văn bản kia (với chú thích VBHN: số hiệu luật sửa đổi); `guides` có một ngoại
  lệ, xem mục Văn bản hướng dẫn. Riêng khoản của
  văn bản sửa đổi không nêu số hiệu nào: trích chính khoản đó và ghi đúng `source_locator`; B4 lấy số hiệu từ tên Điều
  hoặc câu dẫn gần nhất chứa khoản (spec 002 FR-016). Tên Điều, câu dẫn cũng không nêu số hiệu văn bản kia thì ghi `not_found`.
- **Ngày trong câu trích** phải đứng sau "hiệu lực …", "thi hành từ", "áp dụng từ" (ngày ký, ngày ban hành không tính), và
  bằng `effective_from`. Câu trích không có ngày thì `effective_from` = `valid_from` của văn bản source: source là văn
  bản đang làm thì lấy trong `proposed.meta.json` (vị trí source nằm trong `effective_exceptions` thì lấy ngày ở đó);
  source là văn bản khác thì lấy trong `van_ban/manifest.jsonl`; chưa có ở đó mà câu trích là chú thích của VBHN thì lấy
  ngày ở phần mở đầu của chính VBHN (mục Chú thích của VBHN). Ngoài các trường hợp đó: không ghi quan hệ. Câu kiểu
  "Kể từ ngày X, bãi bỏ …" B4 không gán được ngày: chọn câu hiệu lực khác, không có thì ghi `not_found`.
- **Ngưng hiệu lực** (toàn bộ hoặc một phần, "ngưng thi hành", "ngưng áp dụng" một văn bản hoặc quy định) là tạm thời: không ghi thành `repeals` hay
  `amends`. "Ngừng", "đình chỉ", "tạm ngưng", "tạm ngừng", "tạm đình chỉ" (có hoặc không có chữ "việc") trước "hiệu lực", "thi hành", "áp dụng" một văn bản hoặc quy định
  ghi như "ngưng"; đình chỉ thi hành án, đình chỉ vụ án, tạm đình chỉ công việc thì không (spec 002 FR-016 ý 9). Ghi một mục vào `conflicts` với `field` là `suspends`, `detail` nêu số hiệu, vị trí bị ngưng, ngày bắt đầu, ngày kết thúc nếu có, `evidence`
  là mảng một `provenance` chứa câu trích. Không tự ghi dòng `suspends`: người duyệt thêm quan hệ đó từ mục này (spec 001 FR-032). Mỗi câu ngưng một mục.
  Câu chỉ nói về thủ tục ngưng hiệu lực nói chung thì không ghi.
- Không ghi cùng một quan hệ (cùng `type`, source, target) hai lần.
- **`"partial": true`** khi chỉ một phần chữ ở vị trí đích bị đổi: thay, bỏ, bổ sung cụm từ; hoặc chỉ sửa tên Điều, câu
  dẫn. B4 tự nhận ra ca cụm từ, **không** nhận ra ca tên Điều, câu dẫn: bạn phải ghi. Đổi trọn đơn vị thì không ghi
  `partial`.

```json
{"type": "replaces", "source_doc_id": "145_2020_ND-CP", "source_locator": "d109k1", "target_doc_id": "05_2015_ND-CP", "target_locator": null, "effective_from": "2021-02-01", "provenance": {"method": "agent", "evidence": "Nghị định số 05/2015/NĐ-CP ngày 12 tháng 01 năm 2015", "evidence_file": "145_2020_ND-CP__dieu_kien_lao_dong.docx", "agent": "gemini"}}
```

### Câu bãi bỏ, thay thế (mọi Điều)

Câu ở **bất kỳ Điều nào** (không riêng điều khoản thi hành) làm văn bản khác, hoặc một phần của nó, hết hiệu lực
("hết hiệu lực", "bãi bỏ", "thay thế", "được thay thế bằng") kèm số hiệu thì **mỗi số hiệu** phải có quan hệ
`repeals` hoặc `replaces`; thiếu thì B4 chặn duyệt (`repeal_without_relation`, spec 002 FR-016 ý 7).

- Câu nêu Điều, Khoản cụ thể: mỗi vị trí một dòng, ghi `target_locator`. Dòng `target_locator: null` không thay được.
  Câu nói cả văn bản: `target_locator: null`, không `partial`.
- Danh sách sau dấu hai chấm (câu dẫn, rồi các khoản, điểm): mỗi văn bản trong danh sách một dòng.
- Số hiệu chỉ nêu lịch sử sửa đổi ("Luật A đã được sửa đổi, bổ sung theo Luật B … hết hiệu lực"): chỉ A bị bãi bỏ,
  không ghi quan hệ cho B. Văn bản khác đứng sau trong cùng câu mà bị bãi bỏ thật thì vẫn ghi.
- Không ghi cho câu trong phần trích “…”, trong chú thích, câu chỉ thay hoặc bỏ cụm từ.
- **VBHN**: câu trong thân văn bản là của văn bản gốc. `source_doc_id` = `consolidates`, `source_locator` = vị trí câu,
  câu trích lấy từ VBHN (`evidence_file` = `file_name` của VBHN), `effective_from` là ngày câu nêu, không nêu thì
  `valid_from` của VBHN. Câu trong thân VBHN sửa đổi, bổ sung một văn bản khác ("Sửa đổi, bổ sung khoản 2 Điều 10 của
  Luật … số …") cũng ghi như vậy, bằng `amends`, `supplements`, mỗi vị trí bị sửa một dòng (FR-016 ý 17); thiếu thì B4
  cảnh báo.
- Câu chỉ nêu tên, không có số hiệu: ghi vào `not_found` (`"field": "relation"`); B4 chỉ cảnh báo.

### Ngoại lệ và ngày tự hết hiệu lực (spec 002 FR-016 ý 11, 12)

- Văn bản nói **chính nó** hết hiệu lực ("Nghị định này hết hiệu lực kể từ ngày …"): ghi `valid_to` là ngày trước ngày đó,
  câu trích là câu ấy. Thiếu thì B4 chặn (`own_expiry_missing`). "Điều này", "khoản này", hợp đồng, giấy phép hết hiệu lực
  thì không phải văn bản hết hiệu lực.
- Câu hết hiệu lực, bãi bỏ, thay thế có phần "trừ …": vẫn ghi quan hệ và `valid_to` như thường, không tự thu hẹp vị trí
  đích theo ngoại lệ, không lùi ngày. Ghi thêm phần ngoại lệ (spec 001 FR-033), thiếu thì B4 chặn (`expiry_with_exception`):
  - Câu nói về văn bản khác: `exceptions` trong dòng `repeals`, `replaces` của đúng văn bản đó.
  - Câu văn bản nói về chính nó: trường `expiry_exceptions` của `proposed.meta.json`, `value` là mảng, không có `provenance` chung.
  - Mỗi mục đủ bốn khóa: `locators` (mảng vị trí còn áp dụng của văn bản hết hiệu lực, câu không nêu thì `null`), `condition` (chép
    **nguyên văn** áp dụng cho ai, trường hợp nào; nằm trong câu trích; không tóm tắt, không diễn giải), `until` (ngày cuối còn áp
    dụng, câu không ghi thì `null`), `provenance` (câu trích chứa cả phần "trừ").

### Hiệu lực trở về trước và đổi ngày (spec 002 FR-016 ý 12, 15, 16)

- **Một phần** của chính văn bản hết hiệu lực vào ngày riêng ("Điều 5 Nghị định này có hiệu lực đến hết ngày …"): ghi vào
  `effective_exceptions` có `valid_to`, không ghi `valid_to` của cả văn bản. Thiếu thì B4 chặn (`own_expiry_missing`).
- **Trở về trước** ("Các chế độ quy định tại Nghị định này được thực hiện từ ngày …", ngày sớm hơn `valid_from`): ghi vào
  `retroactive`, thiếu thì B4 chặn (`retroactive_missing`). `value` là mảng, không có `provenance` chung; mỗi mục đủ bốn khóa:
  `locators` (`null` khi áp dụng cho cả văn bản), `applies_from` (ngày ghi trong câu), `condition` (chép **nguyên văn** áp dụng
  cho ai, trường hợp nào; áp dụng chung thì `null`), `provenance`. **Không** lùi `valid_from`. Không ghi cho ví dụ, phần trích
  “…”, chú thích, ngày của một việc khác (ngày cấp, ngày nộp, ngày ký hợp đồng).
- **Đổi ngày của văn bản khác** (sửa Điều về hiệu lực thi hành, lùi hiệu lực, kéo dài hoặc rút ngắn thời hạn áp dụng): ghi quan
  hệ `reschedules`, thiếu thì B4 chặn (`reschedule_missing`). Source là văn bản quyết định, target là văn bản hoặc vị trí bị
  đổi ngày; `effective_from` là ngày **quyết định đó** có hiệu lực, không phải ngày mới. Phải có đủ hai khóa `new_valid_from`,
  `new_valid_to`: ngày mới, giá trị không đổi thì `null`, ít nhất một giá trị khác `null`; `new_valid_to` là ngày cuối còn hiệu
  lực. Mỗi văn bản bị đổi một dòng. Câu chỉ trao thẩm quyền ("trường hợp Quốc hội quyết định kéo dài …") thì không ghi.

### Văn bản hướng dẫn (spec 001 FR-037, spec 002 FR-041)

Văn bản tự ghi là quy định chi tiết hoặc hướng dẫn thi hành văn bản khác (ở tên, hoặc ở Điều về phạm vi điều chỉnh) phải có
quan hệ `guides`, thiếu thì B4 chặn (`guides_missing`). `effective_from` để `null`.

- Văn bản **có liệt kê** Điều được hướng dẫn: `source_locator` là Điều của văn bản đang làm, `target_locator` là vị trí được
  hướng dẫn; mỗi cặp một dòng. Ghi theo Chương, Mục của luật thì mỗi Điều trong đó một dòng.
- Văn bản chỉ ghi "một số điều", **không liệt kê** Điều nào: một dòng cho cả văn bản (hai `locator` đều `null`), và mỗi cặp
  Điều của văn bản đang làm với Điều luật được dẫn trong đó một dòng. Điều không dẫn luật thì không ghi, B4 tự liệt kê cho
  người duyệt (`guides_unlisted`). Dẫn cả Chương, Mục mà không biết gồm những Điều nào: không đoán, ghi `not_found`.
- Hướng dẫn hai luật thì ghi riêng từng luật, gồm cả dòng cho cả văn bản.
- VBHN: `source_doc_id` là chính VBHN.
- Câu trích phải chứa số hiệu của luật. Riêng `guides`, khi văn bản không ghi số hiệu của luật ở chỗ nào, câu trích được nêu
  **đủ tên luật** thay số hiệu nếu đủ ba điều kiện (spec 002 FR-016 ý 2):
  1. Phần căn cứ của văn bản ghi tên và ngày ban hành của luật đó ("Căn cứ Bộ luật … ngày … tháng … năm …").
  2. Tên đó khớp đúng một luật trong `catalog.csv`.
  3. Năm trong số hiệu của luật ở `catalog.csv` bằng năm ban hành ở câu căn cứ.

  Khi đó `target_doc_id` lấy từ `catalog.csv`; không thêm số hiệu vào câu trích. Thiếu một điều kiện thì không ghi quan hệ: đưa
  vào `not_found` (`"field": "relation"`), `reason` nêu tên luật, câu trích và điều kiện còn thiếu.
- **Không bao giờ** tự ghi `ends_guidance`, `continues`, `unaffected_by`: ba quyết định này của người duyệt.

### Chú thích của VBHN

Đọc **từng** mục `footnotes`. Mục nào ghi một sửa đổi ("được sửa đổi", "được bổ sung", "được thay thế", "được bãi bỏ",
"được bỏ") đều phải có quan hệ, thiếu thì B4 chặn duyệt (`amendment_without_relation`).

- **Không ghi quan hệ** cho chú thích chỉ chép căn cứ hoặc điều khoản thi hành ("Luật … có căn cứ ban hành như sau: …",
  "Điều … của Luật … quy định như sau: …"), dù trong phần ngoặc kép có chữ "được sửa đổi".
- `type`: sửa đổi, hoặc đổi cụm từ → `amends`; thêm mới hẳn một đơn vị → `supplements`; bãi bỏ cả đơn vị → `repeals`.
- `source_doc_id`, `source_locator`: văn bản sửa đổi và vị trí chú thích nêu ("khoản 1 Điều 2" → `d2k1`).
  `target_doc_id` = `consolidates`.
- `target_locator` = `anchor` (đơn vị nhỏ nhất chứa dấu), hoặc đơn vị cha khi chú thích nói về cả đơn vị cha ("Điều này").
  Dấu `[^n]` xuất hiện nhiều chỗ thì mỗi chỗ cần một quan hệ phủ nó.
- `anchor` là `null` vì dấu ở tên Chương, Mục: chỉ sửa tên thì ghi một dòng vào Điều đầu tiên dưới tên đó, kèm
  `"partial": true`; sửa cả Chương, Mục thì mỗi Điều một dòng.
- **Một chú thích ghi hai lần sửa → hai dòng**, mỗi dòng một văn bản sửa đổi và ngày của chính nó. Câu trích là đúng nửa
  câu của lần sửa đó, chép nguyên văn. Được trích cả chú thích khi không quá 500 ký tự và hai lần sửa cùng loại (cùng
  đổi cụm từ, hoặc cùng đổi trọn đơn vị).
- Chú thích **không ghi ngày hiệu lực** và văn bản sửa đổi chưa có trong `manifest.jsonl`: lấy ngày ở phần mở đầu của
  VBHN, dòng nêu số hiệu văn bản sửa đổi đó và "có hiệu lực kể từ ngày …"; câu trích vẫn là chú thích. Dòng đó không có,
  hoặc ghi nhiều ngày hiệu lực: không ghi quan hệ, đưa vào `not_found` kèm số hiệu văn bản sửa đổi và số chú thích. Không
  đoán; B4 chặn là đúng.

Ví dụ một chú thích ghi hai lần sửa (số hiệu giả; `[^7]` có `anchor` là `d5k2`):

> Khoản này được sửa đổi, bổ sung theo quy định tại khoản 1 Điều 2 của Luật số 30/2095/QH21, có hiệu lực kể từ ngày 01 tháng 01 năm 2096; được sửa đổi, bổ sung theo quy định tại khoản 3 Điều 4 của Luật số 31/2096/QH21, có hiệu lực kể từ ngày 01 tháng 7 năm 2097.

```jsonl
{"type": "amends", "source_doc_id": "30_2095_QH21", "source_locator": "d2k1", "target_doc_id": "12_2090_QH20", "target_locator": "d5k2", "effective_from": "2096-01-01", "provenance": {"method": "agent", "evidence": "Khoản này được sửa đổi, bổ sung theo quy định tại khoản 1 Điều 2 của Luật số 30/2095/QH21, có hiệu lực kể từ ngày 01 tháng 01 năm 2096", "evidence_file": "01_VBHN-VPQH__van_ban_thu.docx", "agent": "gemini"}}
{"type": "amends", "source_doc_id": "31_2096_QH21", "source_locator": "d4k3", "target_doc_id": "12_2090_QH20", "target_locator": "d5k2", "effective_from": "2097-07-01", "provenance": {"method": "agent", "evidence": "được sửa đổi, bổ sung theo quy định tại khoản 3 Điều 4 của Luật số 31/2096/QH21, có hiệu lực kể từ ngày 01 tháng 7 năm 2097.", "evidence_file": "01_VBHN-VPQH__van_ban_thu.docx", "agent": "gemini"}}
```

### Ví dụ quan hệ thường

Ở ví dụ, câu trích không có ngày nên `effective_from` lấy `valid_from` của văn bản source. Số Điều/Khoản và câu chữ
trong mọi ví dụ của skill này là minh họa, không chép vào kết quả.

Văn bản không có quan hệ nào: vẫn tạo file rỗng, để B4 biết B3 đã chạy.

## 6. Tự kiểm trước khi ghi

- [ ] Mỗi `evidence` tìm thấy **nguyên văn** trong `text.md`, một `footnotes[].text` hoặc bản lưu trang nguồn (tìm lại
      bằng công cụ, không dựa trí nhớ).
- [ ] VBHN: mỗi lần sửa ghi trong chú thích có một dòng quan hệ, hoặc một mục `not_found`.
- [ ] Đã rà **mọi Điều**: mỗi số hiệu bị bãi bỏ, thay thế có dòng `repeals`/`replaces`, đúng vị trí.
- [ ] Văn bản tự ghi ngày hết hiệu lực thì đã ghi `valid_to`; chỉ một phần hết thì ghi `valid_to` trong `effective_exceptions`.
- [ ] Câu áp dụng từ ngày sớm hơn `valid_from` đã có trong `retroactive`; câu đổi ngày của văn bản khác đã có `reschedules`.
- [ ] Văn bản tự ghi là hướng dẫn thì đã có `guides` theo từng Điều, hoặc mục `not_found` nêu tên luật.
- [ ] Mỗi câu hết hiệu lực có "trừ …" thì đã ghi `exceptions` hoặc `expiry_exceptions`, `condition` chép nguyên văn.
- [ ] Mỗi giá trị đọc ra được từ câu trích của nó; ngày dạng `YYYY-MM-DD`.
- [ ] `status` chỉ ghi khi có trang nguồn đã lưu; `het_hieu_luc_mot_phan` thì có ít nhất một quan hệ `repeals`/`replaces`/`amends` nhắm vào vị
      trí cụ thể (FR-018), không có thì ghi `conflicts`.
- [ ] Không ghi trường ngoài bảng mục 4; không có email; không có tên người, trừ `signers`.
- [ ] JSON hợp lệ; `proposed.relations.jsonl` mỗi dòng một đối tượng JSON.

## 7. Báo cáo cuối lượt

Trả lời trong khung chat (không ghi file): bảng `id | doc_id | số trường đề xuất | số quan hệ | not_found | conflicts |
dừng vì`, sau đó nhắc người dùng chạy B4.
