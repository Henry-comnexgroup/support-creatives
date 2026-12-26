# Spec: gmail-accounts — quản lý tài khoản Gmail

Module id: `gmail-accounts` (xem `CAPABILITY-MAP.md`, D16). Phụ thuộc: `identity`. Trạng thái: **đã duyệt 2026-12-24**.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`; cách làm màn hình giống `SPEC-proxies.md`
(bảng, panel, dán danh sách, chọn nhiều dòng). Spec này chỉ ghi phần riêng của `gmail-accounts`.

## Objective

Một kho tài khoản Gmail dùng chung, để biết mỗi tài khoản đang ở trạng thái nào và lấy nhanh mật khẩu hay mã 2FA khi cần
đăng nhập. Theo D7, v1 **chỉ lưu trữ**: app không tự đăng nhập, không tự tạo hay "nuôi" tài khoản.

**Người dùng (có quyền) cần:**

- thêm, sửa, xóa tài khoản; dán danh sách `email|mật khẩu` của người bán để nhập một lần;
- tìm, lọc theo trạng thái; đổi trạng thái hàng loạt;
- mở thông tin đăng nhập của một tài khoản: mật khẩu, **mã 2FA đang có hiệu lực** (6 số, đếm ngược 30 giây), mã dự phòng,
  mỗi thứ có nút sao chép.

(D37) **App tự đổi trạng thái sang "Cần xác minh"** khi Meta giữ Gmail ở bước xác minh lúc đăng nhập Muse
(`flag_verify`, gọi từ `muse-login`):

- chỉ đổi Gmail đang "Chưa dùng" hoặc "Đang dùng";
- người dùng xử lý tay, rồi tự đổi lại "Đang dùng".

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

### Quyết định đã chốt (D16)

1. Nhận **mọi địa chỉ email** (tài khoản Google có thể là `@gmail.com` hoặc tên miền Google Workspace), lưu chữ thường, không
   cho trùng. So khớp nguyên văn: `a.b@gmail.com` và `ab@gmail.com` là hai tài khoản khác nhau.
2. Mật khẩu, khóa 2FA (secret), mã dự phòng được **mã hóa** khi lưu (Fernet, `app.state.cipher`), không bao giờ hiện ở bảng
   hay trong log.
3. Mã 2FA được tính ngay trên server theo chuẩn TOTP (RFC 6238: SHA-1, 6 số, chu kỳ 30 giây) bằng thư viện chuẩn Python;
   không gửi khóa đi đâu.
4. Bốn trạng thái, đặt bằng tay:
   - `new`: Chưa dùng
   - `active`: Đang dùng
   - `verify`: Cần xác minh
   - `disabled`: Bị khóa
5. Có quyền riêng để xem mật khẩu, mã 2FA, mã dự phòng (`gmail.reveal`), tách khỏi quyền sửa. Nhóm `member` mặc định có
   cả ba quyền của module.
6. Dán danh sách: mỗi dòng **`email` + dấu ngăn + `mật khẩu`**.
   - Dấu ngăn tự nhận, không phải chọn: email kết thúc ở ký tự đầu tiên thuộc `|` `:` `;` `,` hoặc tab.
     **Sửa bởi D35** (`SPEC-amend-d35.md`): dấu cách cũng là dấu ngăn (người bán dán `email  mật khẩu`). Dấu ngăn là một trong
     `|` `:` `;` `,` (khoảng trắng quanh nó bỏ đi) hoặc một hay nhiều dấu cách/tab; email không chứa dấu cách nên mọi dòng cũ đọc
     như trước.
   - Phần còn lại của dòng (bỏ khoảng trắng hai đầu) là mật khẩu, nên mật khẩu chứa các ký tự trên vẫn đúng.
   - Các thông tin khác (email khôi phục, khóa 2FA, mã dự phòng...) nhập sau ở panel sửa.
   - Email đã có, hoặc lặp lại trong cùng lần dán, thì **bỏ qua**, không ghi đè.
   - **Sửa bởi D38** (`SPEC-amend-d38.md`): dòng có từ 3 dấu `|` trở lên là `email|mật khẩu|mã|cookie`; dòng đúng 2 dấu `|`
     có cột cuối là cookie (từ 2 cookie, hoặc JSON) là `email|mật khẩu|cookie`. Mã (chưa rõ loại) và
     cookie Muse (nguyên văn, đọc được dạng `tên=giá trị; …` hoặc JSON) được lưu mã hóa; cookie mới ở tình trạng "Chưa thử".
     Email đã có mà dòng có mã hoặc cookie thì mã và cookie của tài khoản đó được cập nhật (mật khẩu, trạng thái, profile giữ
     nguyên) và đếm "Cập nhật mã/cookie".

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `gmail.view` | Xem danh sách Gmail (không thấy mật khẩu, khóa 2FA) | không ai (D27, trước đó `member`) (và `admin`) |
| `gmail.manage` | Thêm, sửa, xóa, nhập, đổi trạng thái | không ai (D27, trước đó `member`) (và `admin`) |
| `gmail.reveal` | Xem mật khẩu, lấy mã 2FA, xem mã dự phòng | không ai (D27, trước đó `member`) (và `admin`) |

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
  - ~~email khôi phục~~, ~~2FA~~: **bỏ bởi D38** theo yêu cầu của người dùng; thay bằng cột **Cookie** (người có `gmail.reveal`
    thấy 16 ký tự đầu và nút sao chép cookie nguyên văn; người khác thấy "Có" / "—")
  - cập nhật lúc
  - cột "Profile" (D34, do `profiles` gắn qua `AccountExtension`, cần `profiles.view`): tên profile, proxy, nút "Tạo profile" /
    "Gắn proxy"
  - thao tác:
    - "Đăng nhập" (`gmail.reveal`): mở panel thông tin đăng nhập
    - "Sửa", "Xóa" (`gmail.manage`)
- **Tìm và lọc:** tìm theo email, email khôi phục, ghi chú (không dấu); lọc theo trạng thái, theo có/không có 2FA; lọc
  "Profile: Có / Chưa có" (D34, phần gắn của `profiles`).
- **Chọn nhiều dòng:** "Đổi trạng thái đã chọn" (chọn trạng thái mới), "Tạo profile đã chọn" (D34) và "Xóa đã chọn" (qua hộp
  xác nhận; từ D34 Gmail có profile riêng bị xóa cùng profile, tài khoản thuộc profile chung được giữ lại và báo).
- **Panel thông tin đăng nhập** (`gmail.reveal`, phản hồi luôn `no-store`):
  - email, mật khẩu, mã dự phòng, email và số điện thoại khôi phục; mỗi thứ có nút sao chép
  - mã 2FA (khi có khóa): 6 số kèm số giây còn lại; hết chu kỳ thì tự lấy mã mới; đóng panel thì thôi lấy
  - sao chép chạy được cả khi mở app qua `http://` bằng IP trong mạng nội bộ (trình duyệt chặn Clipboard API ngoài HTTPS và
    localhost, nên cần cách dự phòng)
- **Panel thêm/sửa** (`gmail.manage`):
  - các ô: email, mật khẩu, email khôi phục, số điện thoại khôi phục, khóa 2FA, mã dự phòng, trạng thái, ghi chú
  - (D34) panel **thêm**: các ô sau mật khẩu nằm trong mục thu gọn "Thông tin khác", tự mở khi một ô trong đó có lỗi; phần
    "Profile và proxy" của `profiles` nằm ngay sau mật khẩu (xem `SPEC-amend-d34.md`). Panel sửa không đổi
  - khi sửa, ba ô bí mật (mật khẩu, khóa 2FA, mã dự phòng) để trống nghĩa là giữ nguyên, kèm chữ "Đã lưu" nếu đang có giá
    trị; khóa 2FA và mã dự phòng có ô "Bỏ giá trị đang lưu" (mật khẩu bắt buộc nên không bỏ được)
  - panel không hiện lại bí mật; muốn xem thì dùng panel thông tin đăng nhập
- **Panel dán danh sách:**
  - dán mỗi dòng một tài khoản; dòng trống và dòng bắt đầu bằng `#` bị bỏ qua
  - kết quả: số dòng thêm, số dòng trùng (bỏ qua), các dòng lỗi kèm số dòng và lý do (email sai, thiếu mật khẩu)
  - (D38) dạng `email|mật khẩu|mã|cookie`; kết quả có thêm "Cập nhật mã/cookie" và số tài khoản mới có cookie
  - tối đa 5.000 dòng mỗi lần
  - (D34) ô "Tạo profile và tự gắn proxy cho mỗi tài khoản mới" của `profiles`; mỗi lần nhập tự tạo tối đa 100 profile
  - (D35) ô "Trạng thái của tài khoản mới", mặc định **Đang dùng** (form thêm một Gmail vẫn mặc định "Chưa dùng"); trạng thái lạ
    thì không thêm gì
  - (D35) bảng "Proxy của từng Gmail" của `profiles`: Gmail mới nào nhận proxy nào trong kho (proxy chưa có Gmail nào trước, rồi
    proxy ít Gmail nhất). Chỗ gắn: `after_import` trả `ImportPart(notes, info)`, `info` khác None thì bảng kết quả render
    `import_result_template` của extension với `info`
  - (D35, **bỏ bởi Sửa đổi 1** ngày 2026-12-26) panel chỉ có ô Gmail: không có ô "Danh sách proxy"; proxy nhập ở `/proxies`
    (chi tiết `SPEC-amend-d35.md`)

## Hợp đồng cho module khác

```python
from app.modules.gmail_accounts.service import get_account, register_usage_counter

account = get_account(db, account_id)  # None nếu không có
# profiles đăng ký hàm đếm: 0 hoặc 1 profile đang dùng tài khoản này
unregister = register_usage_counter(lambda db, account_id: n)
```

### Phần gắn thêm của module khác (D34)

`gmail-accounts` không import `profiles`. Module khác đăng ký một `AccountExtension` (mỗi tiến trình một lần, các hàm không giữ
trạng thái) để gắn vào các trang `/gmail`:

```python
from app.modules.gmail_accounts.service import AccountExtension, DeletePlan, register_extension

register_extension(
    AccountExtension(
        view_permission="profiles.view",  # thấy cột và bộ lọc
        manage_permission="profiles.manage",  # có nút, phần của form, ô của nhập danh sách, xóa kèm
        header="Profile",
        cell_template="profiles/_gmail_cell.html",  # nhận `a` (GmailAccount) và `info` (RowInfo hoặc None)
        bulk_template="profiles/_gmail_bulk.html",
        rows=rows,  # (db, ids) -> {id: RowInfo(data, delete_confirm)}, một lần mỗi trang
        filter_param="profile",  # ?profile=has|none, từ held_ids(db)
        filter_label="Profile",
        held_ids=held_ids,
        form_template="profiles/_gmail_setup.html",  # nhận `ext_values`, `ext_errors`
        prepare=prepare,  # async (ctx, values): kiểm phần của nó trước khi lưu, ném ExtFormError(errors)
        after_create=after_create,  # async (ctx, CreatedAccount, prepared) -> [ExtNote], gộp vào thông báo
        import_template="profiles/_gmail_import_option.html",
        after_import=after_import,  # (ctx, added_ids, values) -> [dòng cho bảng kết quả]
        before_delete=before_delete,  # (ctx, db, account) -> DeletePlan.allow() / refuse(lý do) / also(...)
        bulk_delete_note="…",  # câu thêm vào hộp xác nhận "Xóa đã chọn"
    )
)
```

Route chỉ gọi phần gắn khi người gọi có quyền của nó. `POST /gmail` (thêm) và `POST /gmail/import` chạy async, phần database
qua threadpool: kiểm tài khoản (`validate_new`), rồi `prepare` của từng phần gắn; có lỗi thì không lưu gì. `after_create` lỗi
thì tài khoản vẫn còn, thông báo có câu cảnh báo. Bí mật (mật khẩu, khóa 2FA, mã dự phòng) không bao giờ được trả lại vào panel.

## Tech Stack bổ sung

Không thêm thư viện. TOTP dùng `hmac`, `hashlib`, `base64`, `struct` của Python.

## Project Structure

```
app/modules/gmail_accounts/
  __init__.py          → register(app): route, menu, quyền
  permissions.py       → gmail.view, gmail.manage, gmail.reveal
  models.py            → GmailAccount
  totp.py              → chuẩn hóa và kiểm tra khóa base32, tính mã 6 số và số giây còn lại
  parsing.py           → đọc dòng `email|mật khẩu`, tự nhận dấu ngăn
  service.py           → thêm/sửa/xóa, nhập, đổi trạng thái hàng loạt, xem bí mật, register_usage_counter
  routes.py
  templates/gmail/     → trang, bảng, dòng, panel thêm/sửa, panel đăng nhập, ô mã 2FA, panel dán
migrations/versions/0004_gmail_accounts.py
tests/unit/gmail_accounts/, tests/integration/gmail_accounts/
e2e/test_gmail.py
```

Package Python là `gmail_accounts`; đường dẫn web là `/gmail` cho ngắn.

## Testing Strategy

- **Unit:**
  - TOTP: đúng mẫu thử RFC 6238 (khóa `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ`, thời điểm 59 → `287082`); khóa có dấu cách hay
    chữ thường vẫn nhận; khóa sai bị từ chối; số giây còn lại đúng
  - đọc dòng: 5 dấu ngăn, mật khẩu chứa dấu ngăn, khoảng trắng quanh dấu ngăn, email sai, thiếu mật khẩu, quá 5.000 dòng
- **Integration:**
  - bí mật được mã hóa trong database và không có ở trang danh sách
  - panel đăng nhập và mã 2FA cần `gmail.reveal`; người chỉ có `gmail.view`/`gmail.manage` bị 403
  - sửa để trống thì giữ bí mật; "Bỏ giá trị đang lưu" bỏ đúng ô đó
  - nhập hàng loạt: thêm, trùng (với database và trong cùng lần dán), lỗi
  - đổi trạng thái hàng loạt; xóa hàng loạt kèm tài khoản đang gán bị giữ lại
  - lọc và tìm; quyền xem menu
- **e2e trên bench:**
  - thêm tài khoản có khóa 2FA, bảng không lộ mật khẩu, panel đăng nhập ra mã 2FA 6 số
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
3. Người có `gmail.view` và `gmail.manage` nhưng không có `gmail.reveal`: sửa được, nhưng không thấy nút "Đăng nhập", còn panel
   đăng nhập và mã 2FA bị 403.
4. Dán 6 dòng: `|`, `:`, tab (một mật khẩu chứa `|`), 1 dòng trùng, 1 dòng email sai, 1 dòng thiếu mật khẩu: thêm 3, trùng
   1, lỗi 2 kèm số dòng; mật khẩu chứa `|` lưu đúng nguyên văn.
5. Sửa và để trống ô mật khẩu thì mật khẩu cũ giữ nguyên; tick "Bỏ giá trị đang lưu" ở ô khóa 2FA thì khóa bị bỏ.
6. Chọn 3 tài khoản và đổi sang "Bị khóa" thì cả 3 đổi; xóa hàng loạt thì tài khoản đang gán profile được giữ lại và báo.
7. Người không có `gmail.view` không thấy menu "Gmail" và bị 403 khi vào thẳng.
8. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e (core + identity + proxies + gmail) xanh trên bench.

## Open Questions

Không còn. Năm câu đã chốt ngày 2026-12-24 (D16): nhận mọi email; dán `email|mật khẩu`; email trùng bỏ qua; `member` có quyền
xem bí mật; bốn trạng thái là đủ.
