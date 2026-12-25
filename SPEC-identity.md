# Spec: identity — đăng nhập, tài khoản, nhóm quyền

Module id: `identity` (xem `CAPABILITY-MAP.md`). Phụ thuộc: `core`. Trạng thái: **đã duyệt** ngày 2026-12-24.

Quy ước chung (stack, lệnh, cấu trúc, style, gate, ranh giới) lấy theo `SPEC-core.md`. Spec này chỉ ghi phần riêng của
`identity`.

## Objective

Chỉ người có tài khoản mới vào được app, và mỗi người chỉ làm được những việc nhóm quyền của mình cho phép. Admin quản lý
tài khoản và nhóm quyền ngay trên giao diện, không phải sửa code.

**Người dùng và việc họ cần làm:**

- **Mọi người dùng:** đăng nhập, đăng xuất, đổi mật khẩu, xem và đăng xuất các phiên đăng nhập khác của mình.
- **Admin:**
  - tạo tài khoản, sửa tên/email/nhóm quyền, khóa và mở khóa, đặt lại mật khẩu
  - tạo nhóm quyền mới, tick quyền cho nhóm
- **Các module sau** (proxies, gmail-accounts, xpaths, profiles, browser-runtime): khai báo quyền của mình, chặn route theo
  quyền, ẩn/hiện nút theo quyền.

**Ngoài phạm vi v1** (đã ghi vào mục "Để sau" của bản đồ module):

- nhật ký hoạt động (`/audit`)
- 2FA khi đăng nhập app
- tự đăng ký, quên mật khẩu qua email (app không gửi email), SSO, API token
- phân quyền theo từng bản ghi (ví dụ "chỉ thấy profile của mình")

### Quyết định đã chốt (2026-12-24)

1. Đăng nhập bằng **email + mật khẩu**. Email không phân biệt hoa thường.
2. Phiên đăng nhập có hiệu lực **7 ngày** kể từ lúc đăng nhập, không tự hết hạn vì không hoạt động.
3. **Mật khẩu tạm do hệ thống sinh**, hiện đúng một lần để admin chuyển cho người dùng; người dùng phải đổi ở lần đăng nhập
   đầu.
4. Nhật ký hoạt động và 2FA để sau.

### Giả định (không bị phản đối khi duyệt)

1. Không xóa hẳn tài khoản ở v1, chỉ **khóa**, vì các module sau còn trỏ tới người dùng.
2. Danh mục quyền do code khai báo. Admin tạo nhóm quyền và tick quyền; admin không tự đặt ra quyền mới, vì quyền mà code
   không kiểm tra thì không có tác dụng.
3. Một người dùng có thể thuộc nhiều nhóm; quyền thực tế là hợp của các nhóm.
4. Cả app nằm sau đăng nhập, kể cả `/_ui`. Chỉ `/login`, `/healthz` và `/static/*` mở công khai.

## Quyền và nhóm quyền

### Hai nhóm có sẵn

| Nhóm | Mã | Đặc điểm |
|---|---|---|
| Quản trị viên | `admin` | Nhóm hệ thống. **Luôn có mọi quyền**, kể cả quyền do module mới thêm sau này. Không sửa quyền, không đổi tên, không xóa được. |
| Thành viên | `member` | Nhóm mặc định cho tài khoản mới. Admin sửa được quyền; không xóa được. Từ D27 (`SPEC-amend-d26-d31.md`, migration `0010`) chỉ có `chat.use`, `media.view`, `media.upload`, `media.manage`. |

- Admin tạo thêm nhóm (tên, mô tả, danh sách quyền). Nhóm tự tạo xóa được khi không còn ai thuộc nhóm đó.
- **Luôn còn ít nhất một admin đang hoạt động.** Hệ thống chặn việc khóa admin cuối cùng, và chặn bỏ nhóm `admin` khỏi người đó.

### Danh mục quyền (hợp đồng cho các module sau)

Mỗi module khai báo quyền trong `permissions.py` của mình:

```python
# app/modules/proxies/permissions.py
from app.modules.identity.permissions import Permission, registry

PROXIES_VIEW = registry.declare(
    Permission("proxies.view", "Xem proxy", group="Proxy", default_roles=("member",))
)
PROXIES_MANAGE = registry.declare(
    Permission("proxies.manage", "Thêm, sửa, xóa proxy", group="Proxy", default_roles=("member",))
)
```

- **Mã quyền:** `<module>.<hành động>`, viết thường.
- **Đồng bộ khi khởi động:**
  - quyền mới trong code được thêm vào database;
  - quyền đã bị xóa khỏi code được gỡ khỏi database và khỏi mọi nhóm.
- **`default_roles`** chỉ áp dụng **lần đầu** quyền xuất hiện. Sau đó admin bỏ tick thì lần khởi động sau không tự tick lại.

### Dùng quyền trong code

```python
# Chặn route: chưa đăng nhập → về /login; thiếu quyền → 403
@router.get("/proxies", response_class=HTMLResponse)
def list_proxies(request: Request, user: Annotated[User, Depends(require("proxies.view"))]) -> HTMLResponse:
    ...

# Trong template
{% if can("proxies.manage") %}{{ button("Thêm proxy", "primary", "plus") }}{% endif %}

# Menu: mục chỉ hiện với người có quyền
NavItem("Proxy", "/proxies", "globe", permission="proxies.view")
```

Quyền luôn được kiểm tra ở server. Ẩn nút chỉ để giao diện gọn, không thay cho việc kiểm tra quyền.

### Quyền của chính module identity

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `users.view` | Xem danh sách tài khoản | chỉ admin |
| `users.manage` | Tạo, sửa, khóa tài khoản, đặt lại mật khẩu | chỉ admin |
| `roles.manage` | Tạo, sửa, xóa nhóm quyền | chỉ admin |

## Đăng nhập và phiên

- **Trang `/login`** (không có sidebar):
  - logo "SC", ô email, ô mật khẩu, nút "Đăng nhập";
  - sai email hoặc mật khẩu đều báo cùng một câu: "Email hoặc mật khẩu không đúng.";
  - sau khi đăng nhập thì về trang `next` (chỉ nhận đường dẫn nội bộ bắt đầu bằng `/`, để chặn chuyển hướng ra ngoài), mặc định là `/`.
- **Chống dò mật khẩu:**
  - mỗi lần đăng nhập (đúng hoặc sai) được ghi vào bảng `login_attempts`;
  - sai 5 lần trong 15 phút với cùng một email → khóa đăng nhập email đó 15 phút;
  - sai 20 lần trong 15 phút từ cùng một IP → khóa IP đó 15 phút;
  - thông báo: "Đăng nhập sai quá nhiều lần. Thử lại sau 15 phút.";
  - email không tồn tại vẫn chạy so khớp mật khẩu với một hash giả, để thời gian phản hồi không lộ email nào có thật;
  - dòng cũ hơn 30 ngày được dọn khi ghi dòng mới.
- **Phiên:**
  - cookie `sc_session` chứa token ngẫu nhiên 32 byte, HttpOnly, SameSite=Lax, Secure khi `prod`, sống 7 ngày;
  - database chỉ lưu SHA-256 của token;
  - mỗi lần đăng nhập tạo token mới.
- **Thời hạn:** **7 ngày** kể từ lúc đăng nhập (`SC_SESSION_DAYS`, mặc định `7`). Không có hạn theo thời gian không hoạt động.
- **Đăng xuất** (`POST /logout`): xóa phiên trong database rồi xóa cookie. Cookie cũ dùng lại cũng không còn tác dụng.
- **Thu hồi phiên ngay lập tức** khi tài khoản bị khóa, bị đặt lại mật khẩu, hoặc tự đổi mật khẩu (trừ phiên đang dùng).
- **Chưa đăng nhập:**
  - trang HTML → chuyển về `/login?next=...`;
  - request HTMX → 401 kèm `HX-Redirect: /login`;
  - client JSON → 401.
- **Thiếu quyền:**
  - trang 403 trong khung giao diện: "Bạn không có quyền vào trang này.";
  - request HTMX → 403 kèm toast lỗi.
- **Mặc định là chặn:** middleware bắt buộc đăng nhập cho mọi đường dẫn trừ danh sách công khai. Route mới vì vậy được bảo
  vệ ngay cả khi người viết quên.
- **Bắt đổi mật khẩu:** khi tài khoản đang có cờ `must_change_password`, mọi trang chuyển về `/account/password` cho tới khi
  đổi xong (trừ đăng xuất).

## CSRF

- Mỗi phiên có một token CSRF riêng, lưu trong database cùng phiên.
- Mọi request `POST/PUT/PATCH/DELETE` phải gửi token qua ô ẩn `csrf_token` hoặc header `X-CSRF-Token`; sai hoặc thiếu → 403.
- Gửi kèm token:
  - form thường dùng macro `csrf_field()`;
  - HTMX tự gửi token qua `hx-headers` đặt trên thẻ `<body>`.
- Form gửi file (`multipart/form-data`, ví dụ nhập hàng loạt ở các module sau) phải gửi bằng HTMX để có header.
- Form đăng nhập (chưa có phiên) dùng token double-submit lưu trong cookie ngắn hạn `sc_login_csrf`.

## Mật khẩu

- **Băm:** Argon2id qua `pwdlib[argon2]`. Không bao giờ lưu, log hay hiện mật khẩu gốc hoặc mật khẩu tạm sau lần hiện đầu.
- **Quy tắc:**
  - 10–128 ký tự, không trùng email;
  - khi đổi mật khẩu, mật khẩu mới phải khác mật khẩu hiện tại;
  - không bắt buộc chữ hoa/ký tự đặc biệt, theo khuyến nghị NIST.
- **Mật khẩu tạm:** 16 ký tự, bỏ các ký tự dễ nhầm (0/O, 1/l/I), hiện một lần trong panel kèm nút sao chép.
- **Khôi phục khi mất mật khẩu admin:**

  ```
  python -m app.tools.reset_password <email>
  ```

  Chạy trong container; lệnh in ra mật khẩu tạm mới và thu hồi mọi phiên của tài khoản đó.

## Admin đầu tiên

- Khi bảng tài khoản còn trống, app tạo admin từ `SC_ADMIN_EMAIL` và `SC_ADMIN_PASSWORD`, có cờ bắt đổi mật khẩu ở lần
  đăng nhập đầu.
- Khi đã có tài khoản, hai biến này bị bỏ qua và log nhắc có thể xóa chúng khỏi `.env`.
- Bảng trống mà thiếu hai biến: app vẫn chạy, log cảnh báo, và trang `/login` hiện hướng dẫn đặt biến rồi khởi động lại.

## Màn hình

Tất cả theo khung giao diện của `core`: bảng `.tbl`, panel trượt cho form thêm/sửa, hộp xác nhận, toast.

| Đường dẫn | Quyền | Nội dung |
|---|---|---|
| `/login` | công khai | Form đăng nhập |
| `/account` | đã đăng nhập | Tên (sửa được), email và nhóm quyền (chỉ xem), danh sách phiên đang mở, nút "Đăng xuất các phiên khác" |
| `/account/password` | đã đăng nhập | Đổi mật khẩu: mật khẩu hiện tại, mật khẩu mới, nhập lại |
| `/users` | `users.view` | Bảng: tên + email, nhóm quyền, trạng thái (pill "Hoạt động"/"Đã khóa"), đăng nhập gần nhất. Tìm theo tên/email, lọc theo nhóm và trạng thái, 50 dòng mỗi trang |
| `/users` (thao tác) | `users.manage` | Panel thêm/sửa (tên, email, nhóm quyền); "Đặt lại mật khẩu" và "Khóa"/"Mở khóa" đều qua hộp xác nhận |
| `/roles` | `roles.manage` | Bảng: tên nhóm, mô tả, số người, số quyền. Panel sửa: tên, mô tả, quyền tick theo từng nhóm module; nhóm `admin` hiện "Toàn quyền" và không sửa được |

- **Menu "Quản trị":** Tài khoản (`/users`), Nhóm quyền (`/roles`). Mục XPath của module `xpaths` sẽ thêm vào sau.
- **Chân sidebar:** chữ cái đầu, tên, các nhóm quyền. Menu bật lên có "Tài khoản của tôi" và "Đăng xuất".

## Data model (migration `0002_identity`)

| Bảng | Cột chính | Ghi chú |
|---|---|---|
| `users` | id, email (unique, chữ thường), name, password_hash, is_active, must_change_password, last_login_at, created_at, updated_at | |
| `roles` | id, key (unique), name (unique), description, is_system, created_at, updated_at | Migration tạo sẵn `admin` (is_system) và `member` |
| `permissions` | key (khóa chính), label, group_label, description, created_at | Đồng bộ từ code khi khởi động |
| `role_permissions` | role_id, permission_key | Xóa nhóm hoặc quyền thì xóa theo |
| `user_roles` | user_id, role_id | Không xóa được nhóm còn người dùng |
| `sessions` | id, token_hash (unique), user_id, csrf_token, created_at, last_seen_at, expires_at, ip, user_agent | |
| `login_attempts` | id, at, email, ip, succeeded | Chỉ dùng để chống dò mật khẩu; index (email, at) và (ip, at) |

`last_seen_at` của phiên (hiện ở trang `/account`) chỉ cập nhật tối đa mỗi phút một lần, để không ghi database ở mỗi request.

## Tech Stack bổ sung

| Thư viện | Phiên bản | Dùng cho |
|---|---|---|
| `pwdlib[argon2]` | 0.4.x | Băm mật khẩu Argon2id |

Không thêm thư viện nào khác. Email được kiểm tra bằng regex đơn giản cộng ràng buộc unique, không cần `email-validator`.

**Biến môi trường mới:**

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_ADMIN_EMAIL` | không có | Email admin đầu tiên (chỉ dùng khi chưa có tài khoản nào) |
| `SC_ADMIN_PASSWORD` | không có | Mật khẩu admin đầu tiên, 10–128 ký tự |
| `SC_SESSION_DAYS` | `7` | Số ngày một phiên đăng nhập có hiệu lực |

## Commands

Như `SPEC-core.md`, cộng thêm:

```
python -m app.tools.reset_password <email>        # trong container, khi mất mật khẩu
SC_BASE_URL=http://localhost:8000 SC_E2E_ADMIN_EMAIL=... SC_E2E_ADMIN_PASSWORD=... uv run pytest e2e
```

## Project Structure

```
app/modules/__init__.py            → danh sách module; create_app() gọi register(app) của từng module
app/modules/identity/
  __init__.py                      → register(app): middleware, route, menu, đồng bộ quyền, tạo admin đầu tiên
  models.py                        → User, Role, Permission, RolePermission, UserRole, Session, LoginAttempt
  permissions.py                   → Permission, registry, quyền của identity
  passwords.py                     → băm/kiểm tra, quy tắc, sinh mật khẩu tạm
  sessions.py                      → tạo, nạp, thu hồi phiên; cookie
  middleware.py                    → bắt đăng nhập, bắt đổi mật khẩu, kiểm tra CSRF
  deps.py                          → current_user, require(permission)
  service_users.py, service_roles.py, bootstrap.py
  routes_auth.py, routes_account.py, routes_users.py, routes_roles.py
  templates/identity/              → login, account, users, roles, các panel
app/tools/reset_password.py
migrations/versions/0002_identity.py
tests/unit/identity/, tests/integration/identity/
e2e/test_identity.py               → e2e core cũng phải đăng nhập trước
```

## Testing Strategy

- **Unit:**
  - quy tắc mật khẩu, sinh mật khẩu tạm, băm/kiểm tra
  - registry quyền và đồng bộ (thêm, gỡ, `default_roles` chỉ lần đầu)
  - tính quyền thực tế từ nhiều nhóm
  - kiểm tra `next` an toàn, đếm số lần sai
- **Integration** (TestClient + DB thật đã migrate):
  - đăng nhập đúng/sai, bị khóa sau 5 lần, phiên hết hạn sau 7 ngày (đồng hồ được thay trong test)
  - đăng xuất làm cookie cũ mất tác dụng; khóa tài khoản thì phiên chết ngay
  - CSRF thiếu/sai → 403
  - 401/403 cho HTML, HTMX, JSON
  - quy tắc admin cuối cùng; CRUD tài khoản và nhóm quyền
  - tạo admin đầu tiên; lệnh `reset_password`
  - log không chứa mật khẩu
- **e2e trên bench:**
  - tài khoản mới đăng nhập lần đầu → bị bắt đổi mật khẩu
  - thành viên đăng nhập không thấy menu Quản trị
  - admin tạo nhóm "Xem tài khoản" có `users.view` và gán cho thành viên → thành viên thấy danh sách nhưng không có nút sửa
  - admin khóa thành viên → phiên của thành viên ở trình duyệt thứ hai bị đá ra
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho identity)

- **Luôn làm:**
  - Route mới nằm sau đăng nhập theo mặc định; quyền kiểm tra ở server.
  - So sánh token bằng hàm so sánh thời gian hằng (`hmac.compare_digest`).
- **Hỏi trước:**
  - Đổi thời hạn phiên mặc định hoặc ngưỡng khóa đăng nhập.
  - Thêm 2FA, SSO, gửi email, nhật ký hoạt động.
  - Cho phép xóa hẳn tài khoản.
  - Thêm đường dẫn vào danh sách công khai.
- **Không bao giờ:**
  - Lưu, log hay hiện lại mật khẩu (kể cả mật khẩu tạm sau lần hiện đầu), hash mật khẩu, token phiên.
  - Chuyển hướng tới URL ngoài theo tham số `next`.
  - Cho nhóm `admin` mất quyền, hoặc để hệ thống không còn admin nào đang hoạt động.

## Success Criteria

1. Chưa đăng nhập: mọi đường dẫn trừ `/login`, `/healthz`, `/static/*` đều chuyển về `/login?next=...` (HTML), hoặc trả
   401 (HTMX có `HX-Redirect`, JSON).
2. Lần đầu khởi động với `SC_ADMIN_EMAIL`/`SC_ADMIN_PASSWORD` và bảng tài khoản trống: admin được tạo; đăng nhập xong bị
   chuyển tới trang đổi mật khẩu cho tới khi đổi xong.
3. Cookie phiên có HttpOnly, SameSite=Lax (thêm Secure khi `prod`) và sống 7 ngày. Database không chứa token gốc.
4. Phiên quá 7 ngày kể từ lúc đăng nhập bị từ chối và chuyển về `/login`.
5. Sai mật khẩu 5 lần trong 15 phút → lần thứ 6 bị từ chối kể cả khi mật khẩu đúng.
6. Đăng xuất, khóa tài khoản hoặc đặt lại mật khẩu → request kế tiếp dùng cookie cũ bị chuyển về `/login`.
7. Không khóa được, và không bỏ nhóm `admin` khỏi, admin cuối cùng đang hoạt động. Nhóm `admin` không sửa quyền và không
   xóa được.
8. Thành viên có nhóm chỉ gồm `users.view` thấy mục "Tài khoản" nhưng không thấy nút sửa; gọi thẳng `POST` sửa tài khoản bị
   403.
9. Mọi request `POST` không có token CSRF hợp lệ bị 403.
10. Mật khẩu tạm chỉ hiện một lần. Database chỉ chứa hash Argon2id; log không chứa mật khẩu.
11. Toàn bộ e2e (core + identity) xanh trên bench; gate xanh, coverage ≥ 80%.

## Open Questions

Không còn. Đã chốt ngày 2026-12-24: đăng nhập bằng email, phiên 7 ngày, mật khẩu tạm do hệ thống sinh; nhật ký hoạt động và
2FA để sau.
