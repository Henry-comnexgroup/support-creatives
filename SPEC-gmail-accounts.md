# Spec: gmail-accounts — quản lý tài khoản Gmail

Module id: `gmail-accounts` (xem `CAPABILITY-MAP.md`). Phụ thuộc: `identity`. Trạng thái: **chờ duyệt**.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`; cách làm màn hình giống `SPEC-proxies.md`
(bảng, panel, dán danh sách, chọn nhiều dòng). Spec này chỉ ghi phần riêng của `gmail-accounts`.

## Objective

Một kho tài khoản Gmail dùng chung, để biết mỗi tài khoản đang ở trạng thái nào và lấy nhanh mật khẩu hay mã 2FA khi cần
đăng nhập. Theo D7, v1 **chỉ lưu trữ**: app không tự đăng nhập, không tự tạo hay "nuôi" tài khoản.

**Người dùng (có quyền) cần:**

- thêm, sửa, xóa tài khoản; dán danh sách của người bán để nhập một lần;
- tìm, lọc theo trạng thái; đổi trạng thái hàng loạt;
- xem mật khẩu, lấy **mã 2FA đang có hiệu lực** (6 số, đếm ngược 30 giây) và mã dự phòng, rồi sao chép.

**Các module sau dùng gmail-accounts:**

- `profiles` gán nhiều Gmail cho 1 profile (D5); mỗi Gmail thuộc tối đa 1 profile. Liên kết nằm ở `profiles`.
  `gmail-accounts` chỉ cung cấp hàm đếm để chặn xóa tài khoản đang gán.
- `browser-runtime` sau này có thể lấy thông tin đăng nhập để tự động hóa (ngoài phạm vi v1).

**Ngoài phạm vi v1:**

- tự đăng nhập, tự kiểm tra tài khoản còn sống
- tự tạo tài khoản, nuôi tài khoản
- đọc thư
- xuất danh sách kèm mật khẩu
- nhật ký ai đã xem mật khẩu (D14: nhật ký hoạt động để sau)

### Giả định

1. Nhận **mọi địa chỉ email** (tài khoản Google có thể là `@gmail.com` hoặc tên miền Google Workspace), lưu chữ thường, không
   cho trùng.
2. Mật khẩu, khóa 2FA (secret), mã dự phòng được **mã hóa** khi lưu (Fernet, `app.state.cipher`), không bao giờ hiện ở bảng
   hay trong log.
3. Mã 2FA được tính ngay trên server theo chuẩn TOTP (RFC 6238: SHA-1, 6 số, chu kỳ 30 giây) bằng thư viện chuẩn Python;
   không gửi khóa đi đâu.
4. Trạng thái đặt bằng tay:
   - `new`: Chưa dùng
   - `active`: Đang dùng
   - `verify`: Cần xác minh
   - `disabled`: Bị khóa
5. Có quyền riêng để xem mật khẩu, mã 2FA, mã dự phòng (`gmail.reveal`), tách khỏi quyền sửa. Nhóm `member` mặc định có
   cả ba quyền của module.
6. Dán danh sách theo thứ tự cột `email | mật khẩu | email khôi phục | khóa 2FA`, hai cột cuối không bắt buộc; dấu ngăn
   chọn được: `|` (mặc định), `:`, `;`, tab. Email đã có thì **bỏ qua**, không ghi đè.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `gmail.view` | Xem danh sách Gmail (không thấy mật khẩu, khóa 2FA) | `member` (và `admin`) |
| `gmail.manage` | Thêm, sửa, xóa, nhập, đổi trạng thái | `member` (và `admin`) |
| `gmail.reveal` | Xem mật khẩu, lấy mã 2FA, xem mã dự phòng | `member` (và `admin`) |

## Dữ liệu (migration `0004_gmail_accounts`)

Bảng `gmail_accounts`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `email` | Unique, chữ thường |
| `password_encrypted` | Bắt buộc |
| `recovery_email` | Không bắt buộc |
| `recovery_phone` | Không bắt buộc |
| `totp_secret_encrypted` | Khóa 2FA (base32), không bắt buộc; kiểm tra đúng định dạng base32 khi lưu |
| `backup_codes_encrypted` | Mã dự phòng (văn bản), không bắt buộc |
| `status` | `new` / `active` / `verify` / `disabled`, mặc định `new` |
| `notes` | Ghi chú, tối đa 1.000 ký tự |
| `created_at`, `updated_at` | Giờ UTC |

## Màn hình `/gmail`

Menu "Gmail" ở nhóm chính, cần quyền `gmail.view`.

- **Bảng (50 dòng mỗi trang):**
  - email
  - trạng thái: pill "Chưa dùng" xám, "Đang dùng" xanh lá, "Cần xác minh" vàng, "Bị khóa" đỏ
  - email khôi phục
  - 2FA: "Có" / "—"
  - cập nhật lúc
  - cột "Profile" sẽ thêm khi có module `profiles`
  - thao tác:
    - "Mã 2FA" (`gmail.reveal`, chỉ khi có khóa 2FA)
    - "Sao chép mật khẩu" (`gmail.reveal`)
    - "Sửa", "Xóa" (`gmail.manage`)
- **Tìm và lọc:** tìm theo email, email khôi phục, ghi chú (không dấu); lọc theo trạng thái, theo có/không có 2FA.
- **Chọn nhiều dòng:** "Đổi trạng thái đã chọn" (chọn trạng thái mới) và "Xóa đã chọn" (qua hộp xác nhận; tài khoản đang
  gán cho profile được giữ lại và báo).
- **Panel thêm/sửa:**
  - các ô: email, mật khẩu, email khôi phục, số điện thoại khôi phục, khóa 2FA, mã dự phòng, trạng thái, ghi chú
  - khi sửa, ba ô bí mật (mật khẩu, khóa 2FA, mã dự phòng) để trống nghĩa là giữ nguyên; mỗi ô có nút "Xóa" riêng để bỏ
    giá trị đang lưu
  - nút "Hiện" cho từng ô bí mật (`gmail.reveal`)
- **Mã 2FA:** một ô nhỏ hiện 6 số kèm số giây còn lại; hết chu kỳ thì tự lấy mã mới; có nút sao chép. Phản hồi luôn `no-store`.
- **Panel dán danh sách:**
  - chọn dấu ngăn, dán mỗi dòng một tài khoản
  - kết quả: số dòng thêm, số dòng trùng (bỏ qua), các dòng lỗi kèm số dòng và lý do (email sai, thiếu mật khẩu, khóa 2FA
    không đúng base32)
  - tối đa 5.000 dòng mỗi lần

## Hợp đồng cho module khác

```python
from app.modules.gmail_accounts.service import get_account, register_usage_counter

account = get_account(db, account_id)  # None nếu không có
register_usage_counter(lambda db, account_id: n)  # profiles đăng ký: 0 hoặc 1 profile đang dùng
```

## Tech Stack bổ sung

Không thêm thư viện. TOTP dùng `hmac`, `hashlib`, `base64`, `struct` của Python.

## Project Structure

```
app/modules/gmail_accounts/
  __init__.py          → register(app): route, menu, quyền
  permissions.py       → gmail.view, gmail.manage, gmail.reveal
  models.py            → GmailAccount
  totp.py              → chuẩn hóa và kiểm tra khóa base32, tính mã 6 số và số giây còn lại
  parsing.py           → đọc một dòng theo dấu ngăn đã chọn
  service.py           → thêm/sửa/xóa, nhập, đổi trạng thái hàng loạt, xem bí mật, register_usage_counter
  routes.py
  templates/gmail/     → trang, bảng, dòng, panel thêm/sửa, panel dán, ô mã 2FA
migrations/versions/0004_gmail_accounts.py
tests/unit/gmail_accounts/, tests/integration/gmail_accounts/
e2e/test_gmail.py
```

Package Python là `gmail_accounts`; đường dẫn web là `/gmail` cho ngắn.

## Testing Strategy

- **Unit:**
  - TOTP: đúng mẫu thử RFC 6238 (khóa `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`, thời điểm 59 → `287082`); khóa có dấu cách hay
    chữ thường vẫn nhận; khóa sai bị từ chối; số giây còn lại đúng
  - đọc dòng: 4 dấu ngăn, cột không bắt buộc, mật khẩu chứa đúng ký tự dấu ngăn khác, email sai
- **Integration:**
  - bí mật được mã hóa trong database và không có ở trang danh sách
  - "Hiện"/mã 2FA cần `gmail.reveal`; người chỉ có `gmail.view`/`gmail.manage` bị 403
  - sửa để trống thì giữ bí mật; nút "Xóa" bỏ đúng ô đó
  - nhập hàng loạt: thêm, trùng, lỗi
  - đổi trạng thái hàng loạt; xóa hàng loạt kèm tài khoản đang gán bị giữ lại
  - lọc và tìm; quyền xem menu
- **e2e trên bench:**
  - thêm tài khoản có khóa 2FA, bảng không lộ mật khẩu, lấy mã 2FA ra 6 số
  - dán danh sách
  - đổi trạng thái hàng loạt, xóa
  - tự dọn dữ liệu
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho gmail-accounts)

- **Luôn làm:**
  - mã hóa mật khẩu, khóa 2FA, mã dự phòng khi lưu
  - không đưa chúng vào log, bảng, thông báo lỗi
  - phản hồi chứa bí mật luôn `Cache-Control: no-store`
- **Hỏi trước:**
  - tự động hóa bất cứ việc gì với tài khoản Google (đăng nhập, kiểm tra, khôi phục)
  - xuất danh sách kèm bí mật
- **Không bao giờ:** gửi email, mật khẩu hay khóa 2FA ra dịch vụ bên ngoài.

## Success Criteria

1. Thêm tài khoản có mật khẩu, khóa 2FA, mã dự phòng: database chỉ lưu bản mã hóa; trang danh sách không chứa giá trị nào
   trong ba thứ đó.
2. Với khóa mẫu RFC 6238 ở thời điểm 59, mã 2FA là `287082`; ô mã 2FA trên giao diện hiện 6 số và số giây còn lại, hết chu
   kỳ thì tự đổi.
3. Người có `gmail.view` và `gmail.manage` nhưng không có `gmail.reveal`: sửa được, nhưng "Hiện" và mã 2FA bị 403 và không
   thấy nút.
4. Dán 6 dòng (dấu `|`): đủ cột, thiếu cột 2FA, thiếu cả cột khôi phục, 1 dòng trùng, 1 dòng email sai, 1 dòng khóa 2FA
   sai: thêm 3, trùng 1, lỗi 2 kèm số dòng.
5. Sửa và để trống ô mật khẩu thì mật khẩu cũ giữ nguyên; bấm "Xóa" ở ô khóa 2FA thì khóa bị bỏ.
6. Chọn 3 tài khoản và đổi sang "Bị khóa" thì cả 3 đổi; xóa hàng loạt thì tài khoản đang gán profile được giữ lại và báo.
7. Người không có `gmail.view` không thấy menu "Gmail" và bị 403 khi vào thẳng.
8. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e (core + identity + proxies + gmail) xanh trên bench.

## Open Questions

1. **Email:** nhận mọi địa chỉ (gồm Google Workspace) như giả định, hay chỉ `@gmail.com`?
2. **Dán danh sách:** thứ tự cột `email | mật khẩu | email khôi phục | khóa 2FA` có đúng với file người bán bạn hay nhận
   không? Có cột nào khác cần lưu (ví dụ số điện thoại, ngày sinh, tên)?
3. **Email đã có khi dán:** bỏ qua như giả định, hay cập nhật bằng thông tin mới?
4. **Quyền xem bí mật (`gmail.reveal`):** nhóm `member` có sẵn như giả định, hay chỉ admin?
5. **Trạng thái:** bốn trạng thái Chưa dùng, Đang dùng, Cần xác minh, Bị khóa đã đủ chưa?
