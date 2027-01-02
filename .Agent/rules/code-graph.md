# Tra quan hệ trong code bằng Graphify

Graphify dựng đồ thị "hàm nào gọi hàm nào, file nào import file nào" từ code trong worktree, chạy trên máy, không gọi model.
Nó là công cụ **phụ**: giúp khỏi mở nhiều file để lần theo lời gọi. Grep, đọc file và chạy test vẫn là cách kiểm cuối cùng.
Chưa cài thì làm việc bình thường bằng grep, không dừng việc để cài.

## Khi nào dùng

| Cần biết | Dùng |
|---|---|
| Sửa hàm này thì ảnh hưởng đâu, ai gọi nó | `callers NAME` |
| Ai dùng class này | `affected NAME` |
| File nào import file này | `importers FILE` |
| File có những hàm gì, trước khi đọc cả file | `outline FILE` |
| Hai hàm nối với nhau thế nào | `chain FROM TO` |
| Tên hàm rất chung (`join`, `check`, `names`) | `def NAME`, rồi `callers FILE:NAME` |
| Chuỗi chữ, thông báo lỗi, khóa JSON, tên cột, biến môi trường | grep |
| Nội dung spec, luật, tài liệu `.md` | grep và đọc file; đồ thị không có phần này |
| Đã biết đúng file và dòng cần sửa | đọc thẳng file |

Lệnh, chạy từ gốc worktree đang làm:

```bash
python .Agent/scripts/codegraph.py callers doc_id_from_number
```

## Luật

1. **Chỉ gọi qua `codegraph.py`**, không gọi thẳng `graphify`. Script tắt model, bỏ API key khỏi môi trường và dựng lại đồ
   thị khi code đã đổi. Gọi thẳng thì có thể gửi tài liệu cho model mà chưa được duyệt (R-duyệt-model).
2. **Trước khi đổi tên, đổi tham số, đổi kiểu trả về hoặc xóa** một hàm hay class dùng ở nhiều file: chạy `callers` (hàm) hoặc
   `affected` (class), sửa hết các chỗ tìm thấy.
3. **Kết quả rỗng không phải bằng chứng là không ai dùng.** Trước khi xóa code phải grep lại tên đó trong cả repo.
4. **Mở file để xác nhận** trước khi sửa. Kết quả là chỉ chỗ, không phải nội dung code.
5. Đồ thị không thay test: vẫn chạy kiểm tra ở `AGENTS.md` mục 6.
6. **Không chạy** `graphify install`, `graphify claude install`, `graphify antigravity install`, `graphify hook install` (ghi đè
   cấu hình agent và hook của repo), `graphify extract` không có `--code-only`, `graphify label`, và không nối tới
   `api.graphify.com`. Không commit `graphify-out/`.

## Đọc kết quả

- Dòng không thụt đầu: lời gọi đồ thị đã xác định. Phần sau `rg found ... graph-miss`: các dòng chỉ **trùng chữ**, gồm cả chỗ đồ
  thị bỏ sót lẫn hàm khác cùng tên, phải tự xem. Script chỉ in 15 dòng đầu của phần này.
- Mã thoát: `0` có trả lời, `3` tên trùng (chọn một dòng rồi dùng `FILE:NAME`), `4` không thấy tên, `2` công cụ không dùng được.

Đo trên `main` ngày 2027-01-01, Graphify 0.9.139, so với lời gọi xác định bằng AST trong `be/`: với 820 hàm, `callers` tìm đủ
97,6% số file có gọi, 99,3% kết quả đúng. Với 82 class, riêng lời gọi chỉ đủ 53%, xét mọi loại liên kết thì đủ 99,5%; vì vậy class
dùng `affected`. Đồ thị hay sót lời gọi nằm trong biểu thức lồng nhau, ví dụ `files[folder_of(root, row) / name]`.
Có ripgrep đối chiếu: 20 tên lấy mẫu, 19 tên tra được ngay và đủ mọi lời gọi, 1 tên trùng phải ghi `FILE:NAME`.

Thời gian: tra 2–3 giây; dựng lại sau khi sửa code 10–30 giây, lần đầu trong một worktree 20–50 giây. Đang sửa liên tục thì gom
câu hỏi tra một lượt trước khi sửa, đừng tra sau từng lần lưu file.

## Cài đặt (một lần mỗi máy)

```bash
uv tool install graphifyy==0.9.139            # gói tên graphifyy, hai chữ y
winget install BurntSushi.ripgrep.MSVC        # để đối chiếu chỗ đồ thị bỏ sót
python .Agent/scripts/codegraph.py update     # thử; mở terminal mới nếu chưa nhận lệnh
```

Nâng phiên bản: sửa `VERSION` trong `codegraph.py` và số ở file này trong cùng một PR, sau khi đo lại. Gỡ: `uv tool uninstall graphifyy`
và xóa các thư mục `graphify-out/`.
