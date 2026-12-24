# Spec: xpaths — quản lý XPath

Module id: `xpaths` (xem `CAPABILITY-MAP.md`, D11). Phụ thuộc: `identity`. Trạng thái: **chờ duyệt**.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`; cách làm màn hình giống `SPEC-proxies.md`
và `SPEC-gmail-accounts.md` (bảng, panel). Spec này chỉ ghi phần riêng của `xpaths`.

## Objective

Một kho XPath dùng cho phần tự động hóa trình duyệt (tìm ô nhập, nút bấm trên trang Google...). Mỗi XPath có một **mã định
danh cố định** và một **giá trị**. Code chỉ dùng mã định danh; khi trang web đổi giao diện thì admin sửa giá trị trên web, không
phải sửa code hay triển khai lại.

**Người dùng:**

- **Admin** (chức năng này dành cho admin, D11): thêm, sửa giá trị, xóa XPath; xem lịch sử đổi giá trị và quay lại giá trị cũ.
- **Code** (`browser-runtime` sau này): lấy giá trị theo mã định danh.

**Ngoài phạm vi v1:**

- thử XPath trực tiếp trên một trang đang mở
- nhập và xuất danh sách XPath giữa các môi trường
- code tự khai báo trước các mã nó cần (báo thiếu, chặn xóa mã đang dùng)
- bộ chọn kiểu CSS; chỉ XPath
- khóa chống sửa đè khi hai admin cùng sửa một XPath: lần lưu sau thắng, mọi giá trị đều còn trong lịch sử

### Giả định

1. **Mã định danh:**
   - chữ thường, số và `_`, các đoạn cách nhau bằng dấu chấm, ít nhất 2 đoạn, đoạn đầu bắt đầu bằng chữ cái, tối đa 100 ký
     tự; ví dụ `gmail.login.email_input`
   - không trùng; **không đổi được sau khi tạo** vì code đang dùng nó
   - **nhóm** của một XPath là đoạn đầu của mã (`gmail`), tính từ mã chứ không lưu riêng, nên không thể lệch nhau; bộ lọc
     theo nhóm lấy từ các mã đang có
2. **Giá trị** là biểu thức XPath 1.0 (loại trình duyệt chạy được, kể cả Camoucat), tối đa 2.000 ký tự, bỏ khoảng trắng hai
   đầu. Lưu nguyên văn (giữ nguyên chữ hoa, chữ thường), không mã hóa vì không phải bí mật.
3. **Kiểm tra khi lưu:** biên dịch biểu thức bằng `lxml` rồi chạy thử trên một tài liệu rỗng cố định. Cách này bắt được:
   - sai cú pháp (`//div[`, `//`, ngoặc thiếu)
   - hàm của XPath 2.0 mà trình duyệt không có (`lower-case`, `matches`, `ends-with`)
   - tiền tố không khai báo (`//svg:path`) và biến (`$x`)

   Không kiểm tra được biểu thức có tìm ra phần tử trên trang thật hay không.
4. **Mô tả** (không bắt buộc, tối đa 500 ký tự) ghi XPath dùng để làm gì.
5. **Lịch sử:**
   - mỗi lần **giá trị** đổi (kể cả lúc tạo) ghi một dòng gồm giá trị, người đổi, giờ đổi
   - sửa mô tả hoặc lưu lại đúng giá trị cũ không ghi lịch sử
   - lịch sử giữ mãi (giá trị nhỏ); xóa XPath thì xóa cả lịch sử
   - "Dùng lại" một giá trị cũ đặt nó làm giá trị hiện tại và ghi thêm một dòng lịch sử mới, không xóa dòng nào
6. **Quyền:** hai quyền `xpaths.view` và `xpaths.manage` **không cấp cho ai theo mặc định**; admin có mọi quyền nên dùng được.
   Admin có thể gán cho nhóm khác ở màn hình Nhóm quyền.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `xpaths.view` | Xem danh sách XPath và lịch sử | chỉ `admin` |
| `xpaths.manage` | Thêm, sửa, xóa XPath, quay lại giá trị cũ | chỉ `admin` |

## Dữ liệu (migration `0005_xpaths`)

Bảng `xpaths`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `code` | Mã định danh, unique, tối đa 100 ký tự |
| `value` | Giá trị XPath, tối đa 2.000 ký tự |
| `description` | Tối đa 500 ký tự, mặc định rỗng |
| `updated_by_id` | Người sửa giá trị gần nhất; khóa ngoại tới `users`, `SET NULL` |
| `created_at`, `updated_at` | Giờ UTC; `updated_at` đổi khi giá trị hoặc mô tả đổi |

Bảng `xpath_revisions`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `xpath_id` | Khóa ngoại tới `xpaths`, xóa theo (`CASCADE`) |
| `value` | Giá trị tại thời điểm đó |
| `changed_by_id` | Khóa ngoại tới `users`, `SET NULL` |
| `changed_at` | Giờ UTC |

## Màn hình `/xpaths`

Menu "XPath" ở nhóm "Quản trị" (cùng nhóm Tài khoản, Nhóm quyền), cần `xpaths.view`.

- **Bảng (50 dòng mỗi trang):**
  - mã định danh (chữ đơn cách) kèm mô tả bên dưới, nút sao chép mã
  - giá trị (chữ đơn cách, cắt bớt, rê chuột thấy đủ)
  - cập nhật lúc và bởi ai
  - thao tác: "Lịch sử", "Sửa", "Xóa" (`xpaths.manage`; không có quyền này thì chỉ còn "Lịch sử")
- **Tìm và lọc:** tìm theo mã, mô tả, giá trị (không dấu); lọc theo nhóm.
- **Panel thêm** (`xpaths.manage`): mã định danh, giá trị, mô tả. Lỗi hiện ngay dưới từng ô (mã sai dạng, trùng, giá trị sai
  cú pháp kèm lý do).
- **Panel sửa:** mã định danh chỉ đọc; sửa giá trị và mô tả. Có dòng nhắc "Code đang dùng mã này theo tên, đổi giá trị có
  hiệu lực ngay."
- **Panel lịch sử:** các giá trị từ mới đến cũ (tối đa 50 dòng mới nhất), mỗi dòng có giờ, người đổi, giá trị, nút sao chép;
  dòng đầu đánh dấu "Đang dùng"; các dòng còn lại có nút "Dùng lại" (`xpaths.manage`, qua hộp xác nhận).
- **Xóa** (`xpaths.manage`): qua hộp xác nhận nhắc rằng code đang gọi mã này sẽ báo lỗi.

## Hợp đồng cho module khác

```python
from app.modules.xpaths.service import XPathNotFound, get_xpath, get_xpaths

value = get_xpath(db, "gmail.login.email_input")  # str, raise XPathNotFound nếu không có
values = get_xpaths(db, ["gmail.login.email_input", "gmail.login.next_button"])  # dict[code, str]
```

`XPathNotFound` nêu mã bị thiếu (với `get_xpaths`: nêu đủ danh sách mã thiếu). Không bao giờ trả chuỗi rỗng khi thiếu.

## Tech Stack bổ sung

**Thêm một thư viện: `lxml`** (bản có sẵn wheel cho Windows và Linux, không cần cài gì thêm vào image). Dùng duy nhất để kiểm
tra XPath khi lưu. Đã thử trên máy: nhận đúng các XPath thường dùng (`//input[@type="email"]`, `contains`, `normalize-space`,
`following-sibling`, chữ có dấu), từ chối cú pháp sai và hàm XPath 2.0.

## Project Structure

```
app/modules/xpaths/
  __init__.py          → register(app): route, menu (nhóm admin), quyền
  permissions.py       → xpaths.view, xpaths.manage
  models.py            → XPath, XPathRevision
  validation.py        → định dạng mã định danh, kiểm tra giá trị bằng lxml
  service.py           → thêm/sửa/xóa, lịch sử, dùng lại, get_xpath/get_xpaths, tìm và lọc
  routes.py
  templates/xpaths/    → trang, bảng, dòng, panel thêm/sửa, panel lịch sử
migrations/versions/0005_xpaths.py
tests/unit/xpaths/, tests/integration/xpaths/
e2e/test_xpaths.py
```

## Testing Strategy

- **Unit (`validation`):**
  - mã định danh: nhận `gmail.login.email_input`, `a1.b_2`; từ chối chữ hoa, một đoạn, đoạn rỗng, bắt đầu bằng số, ký tự lạ,
    dấu chấm đầu/cuối, quá 100 ký tự
  - giá trị: nhận danh sách XPath thường dùng; từ chối sai cú pháp, rỗng, `lower-case`/`matches`/`ends-with`, `//svg:path`,
    `$x`; quá 2.000 ký tự; thông báo lỗi bằng tiếng Việt
- **Integration:**
  - thêm, trùng mã, mã sai dạng, giá trị sai
  - sửa giá trị thì `get_xpath` trả giá trị mới ngay; sửa chỉ mô tả hoặc lưu đúng giá trị cũ thì không ghi lịch sử
  - gửi kèm mã mới khi sửa thì mã không đổi
  - lịch sử đúng thứ tự, đúng người; "Dùng lại" ghi dòng mới và giữ các dòng cũ
  - xóa XPath xóa luôn lịch sử
  - `get_xpath` thiếu mã → `XPathNotFound`; `get_xpaths` nêu đủ mã thiếu
  - tìm không dấu, lọc theo nhóm, phân trang
  - quyền: `member` mặc định không thấy menu, 403 ở mọi route; chỉ `view` thì không có nút thêm/sửa/xóa/dùng lại và các route
    ghi trả 403
- **e2e trên bench:**
  - admin thêm XPath, thấy trong bảng; thử giá trị sai cú pháp thấy lỗi
  - sửa giá trị, mở lịch sử thấy hai dòng, "Dùng lại" dòng cũ
  - xóa; tự dọn dữ liệu
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho xpaths)

- **Luôn làm:**
  - kiểm tra giá trị bằng `lxml` trước khi lưu, kể cả khi dùng lại giá trị cũ
  - ghi lịch sử mỗi lần giá trị đổi
  - chỉ biên dịch và chạy XPath trên tài liệu rỗng cố định của chính module, không bao giờ trên dữ liệu người dùng hay trang web
- **Hỏi trước:** thêm khả năng đổi mã định danh; code tự tạo hoặc tự sửa XPath trong database.
- **Không bao giờ:** trả chuỗi rỗng khi thiếu mã; cho đổi mã định danh sau khi tạo.

## Success Criteria

1. Admin thêm XPath `gmail.login.email_input` với giá trị hợp lệ thì thấy trong bảng; thêm lại cùng mã bị từ chối; mã sai
   dạng (chữ hoa, một đoạn, ký tự lạ, quá 100 ký tự) bị từ chối kèm lý do.
2. Giá trị `//div[` bị từ chối kèm lý do; `//a[lower-case(.)='x']` bị từ chối; `//input[@type="email"]`,
   `//button[contains(., 'Tiếp theo')]` được nhận.
3. Sửa giá trị thì `get_xpath` trả giá trị mới ngay lập tức; mã định danh không đổi được (panel sửa không có ô nhập mã; gửi
   mã khác lên cũng bị bỏ qua).
4. Mỗi lần giá trị đổi có một dòng lịch sử (giá trị, ai, lúc nào), kể cả dòng đầu lúc tạo; chỉ sửa mô tả hoặc lưu lại giá trị
   cũ thì không có dòng mới.
5. "Dùng lại" một giá trị cũ đặt lại giá trị hiện tại và thêm một dòng lịch sử mới; các dòng cũ còn nguyên.
6. `get_xpath(db, "khong.co")` ném `XPathNotFound` nêu mã `khong.co`; `get_xpaths` với hai mã thiếu nêu cả hai.
7. Nhóm `member` mặc định không thấy menu "XPath", vào thẳng và gọi mọi route đều bị 403; admin gán `xpaths.view` cho một nhóm
   thì nhóm đó xem được nhưng không sửa được.
8. Gate xanh, coverage ≥ 80%; test Linux xanh (cài được `lxml`); e2e (core + identity + proxies + gmail + xpaths) xanh trên
   bench.

## Open Questions

Mỗi câu có sẵn đáp án mặc định; trả lời "Duyệt" là chốt theo mặc định.

1. **Nhóm** lấy từ đoạn đầu của mã (`gmail.login.x` thuộc nhóm `gmail`) thay vì một ô nhập riêng. Đồng ý?
2. **Kiểm tra cú pháp bằng `lxml`**, thêm một thư viện. Đồng ý, hay chỉ cần lưu không kiểm tra?
3. **Lịch sử giữ mãi** và có "Dùng lại" giá trị cũ. Đồng ý?
4. **Chưa làm nhập/xuất danh sách** giữa môi trường (ví dụ từ dev lên chạy thật). Lúc đó phải thêm tay hoặc sửa database.
   Cần làm ngay ở v1 không?
5. **Code chưa khai báo trước các mã nó cần.** Mã nào thiếu thì chỉ báo lỗi lúc code gọi tới (`XPathNotFound`). Khi làm
   `browser-runtime` sẽ cân nhắc thêm khai báo trước, kèm giá trị mặc định tự tạo lúc khởi động. Để sau có được không?
