# Spec: xpaths — quản lý XPath

Module id: `xpaths` (xem `CAPABILITY-MAP.md`, D11). Phụ thuộc: `identity`. Trạng thái: **đã duyệt 2026-12-25**; sửa đổi 2026-12-25: mã định danh tự sinh (mục "Sửa đổi 2026-12-25", D17).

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
   - **tự sinh** từ nhóm và mô tả, không gõ tay; mã đã cấp một lần thì không bao giờ cấp lại, kể cả sau khi XPath bị xóa
     (xem "Sửa đổi 2026-12-25")
   - **nhóm** của một XPath là đoạn đầu của mã (`gmail`), tính từ mã chứ không lưu riêng, nên không thể lệch nhau; bộ lọc
     theo nhóm lấy từ các mã đang có
2. **Giá trị** là biểu thức XPath 1.0 (loại trình duyệt chạy được, kể cả Camoucat), tối đa 2.000 ký tự, bỏ khoảng trắng hai
   đầu. Lưu nguyên văn (giữ nguyên chữ hoa, chữ thường), không mã hóa vì không phải bí mật.
3. **Kiểm tra khi lưu:** biên dịch biểu thức bằng `lxml` (chỉ biên dịch, không chạy) để bắt lỗi cú pháp, rồi đọc phần còn lại
   của biểu thức (bỏ các đoạn trong dấu nháy). Không chạy thử trên tài liệu mẫu vì hàm hay tiền tố nằm trong `[...]` chỉ bị
   tra khi có phần tử khớp, nên chạy thử sẽ bỏ sót. Cách này bắt được, ở mọi vị trí trong biểu thức:
   - sai cú pháp (`//div[`, `//`, ngoặc thiếu)
   - hàm của XPath 2.0 mà trình duyệt không có (`lower-case`, `matches`, `ends-with`)
   - tiền tố không khai báo (`//svg:path`) và biến (`$x`)

   Không kiểm tra được biểu thức có tìm ra phần tử trên trang thật hay không, và không kiểm tra số đối số của hàm.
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
| `updated_by_id` | Người sửa gần nhất (giá trị hoặc mô tả); khóa ngoại tới `users`, `SET NULL` |
| `created_at`, `updated_at` | Giờ UTC; `updated_at` và `updated_by_id` cùng đổi khi giá trị hoặc mô tả đổi |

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
- **Panel thêm** (`xpaths.manage`): nhóm, mô tả (bắt buộc), giá trị; mã định danh tự sinh, hiện chỉ đọc (xem "Sửa đổi
  2026-12-25"). Lỗi hiện ngay dưới từng ô (nhóm sai dạng, thiếu mô tả, giá trị sai cú pháp kèm lý do).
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
  - chỉ biên dịch XPath để kiểm tra, không bao giờ chạy nó trên bất kỳ dữ liệu nào
- **Hỏi trước:** thêm khả năng đổi mã định danh; code tự tạo hoặc tự sửa XPath trong database.
- **Không bao giờ:** trả chuỗi rỗng khi thiếu mã; cho đổi mã định danh sau khi tạo.

## Success Criteria

1. Admin thêm XPath nhóm `gmail`, mô tả "Ô nhập email" với giá trị hợp lệ thì được mã `gmail.o_nhap_email` và thấy trong
   bảng; thêm lần nữa cùng nhóm và mô tả thì được `gmail.o_nhap_email_2`; xóa `gmail.o_nhap_email_2` rồi thêm lại thì được
   `gmail.o_nhap_email_3` (mã đã cấp không bao giờ cấp lại); nhóm sai dạng hay thiếu mô tả bị từ chối kèm lý do.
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

## Sửa đổi 2026-12-25: mã định danh tự sinh

Bạn yêu cầu ngày 2026-12-25: trong panel "Thêm XPath", mã định danh phải tự động và không bao giờ trùng. Đã duyệt theo đề
xuất: (a) mã sinh từ nhóm + mô tả; mã đã cấp không bao giờ cấp lại; không giữ lối tự gõ mã.

- **Panel thêm** có ba ô: **Nhóm** (bắt buộc; gợi ý các nhóm đang có, gõ được nhóm mới), **Mô tả** (bắt buộc), **Giá trị**.
  Bên dưới là **mã định danh** chỉ đọc, tự cập nhật khi gõ nhóm hoặc mô tả, kèm dòng nhắc "Mã chính thức được chốt khi lưu".
- **Nhóm:** chữ thường, số và `_`, bắt đầu bằng chữ cái, tối đa 30 ký tự (ví dụ `gmail`, `google_ads`).
- **Phần sau nhóm** lấy từ mô tả:
  - bỏ dấu tiếng Việt (`đ` → `d`), chữ thường;
  - mọi ký tự không phải chữ hoặc số thành `_`, gộp các `_` liền nhau, bỏ `_` ở hai đầu;
  - tối đa 40 ký tự, cắt ở dấu `_` gần nhất trước giới hạn (không có thì cắt cứng);
  - rỗng (mô tả toàn ký hiệu) thì dùng `xpath`.

  Ví dụ: nhóm `gmail`, mô tả "Ô nhập email ở trang đăng nhập" → `gmail.o_nhap_email_o_trang_dang_nhap`.
- **Không bao giờ trùng:**
  - bảng mới `xpath_codes` ghi mọi mã đã từng cấp (`code` unique, `issued_at`); migration `0007_xpath_codes` tạo bảng và
    chép các mã đang có vào;
  - mã định cấp đã có trong `xpath_codes` thì thử `_2`, `_3`… tới mã đầu tiên còn trống;
  - mã do server chọn lúc lưu, trong cùng giao dịch ghi `xpath_codes` và `xpaths`; mã trình duyệt gửi lên (nếu có) bị bỏ qua;
  - hai admin lưu cùng lúc mà đụng mã: ràng buộc unique chặn, server thử mã kế tiếp;
  - xóa XPath không xóa dòng trong `xpath_codes`, nên code đang gọi mã cũ báo "không tìm thấy" thay vì lấy nhầm XPath mới.
- **Không đổi:** mã đang có giữ nguyên; panel sửa vẫn để mã chỉ đọc; sửa mô tả không đổi mã; `get_xpath`/`get_xpaths` giữ nguyên.
- **Sau khi lưu:** thông báo nêu mã vừa cấp; bảng có sẵn nút sao chép mã.

## Open Questions

Không còn. Năm câu đã chốt ngày 2026-12-25 (D17), đều theo mặc định: nhóm lấy từ đoạn đầu của mã; kiểm tra cú pháp bằng
`lxml`; lịch sử giữ mãi kèm "Dùng lại"; chưa làm nhập/xuất danh sách; code chưa khai báo trước các mã nó cần.
