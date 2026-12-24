# Todo: identity (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-identity.md`. Worktree `D:\support-creatives-identity`, nhánh `feat/identity`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test . && docker run --rm --shm-size=1g --network none support-creatives:test`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Nền dữ liệu và quyền

### Task 1: Danh sách module, model identity, migration `0002_identity`

**Mô tả:**

- `app/modules/__init__.py` chứa danh sách module; `create_app()` gọi `register(app)` của từng module.
- `app/db.py` thêm kiểu `UTCDateTime`.
- Model `User`, `Role`, `Permission`, `RolePermission`, `UserRole`, `Session`, `LoginAttempt` như mục Data model của spec.
- Migration `0002_identity` tạo các bảng và chèn sẵn hai nhóm `admin` (hệ thống) và `member`.

**Acceptance criteria:**

- [x] `upgrade head` rồi `downgrade base` chạy sạch; test "model khớp migration" xanh.
- [x] Sau migration có đúng hai nhóm: `admin` (`is_system=1`) và `member`.
- [x] Email lưu chữ thường và unique; `UTCDateTime` trả về datetime có múi giờ UTC.

**Verification:** `uv run pytest tests/integration/identity/test_models.py tests/integration/test_migrations.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/__init__.py`, `app/modules/identity/__init__.py`, `app/modules/identity/models.py`, `app/db.py`,
`app/models.py`, `app/main.py`, `migrations/versions/0002_identity.py`, `tests/integration/identity/test_models.py`

**Scope:** M

### Task 2: Mật khẩu: băm Argon2id, quy tắc, sinh mật khẩu tạm

**Mô tả:** Thêm `pwdlib[argon2]`. `passwords.py` có:

- `hash_password` / `verify_password` (tham số nhẹ khi `SC_ENV=test`)
- `check_policy(new, email, current=None)`
- `generate_temporary()`

**Acceptance criteria:**

- [x] Hash là Argon2id; mật khẩu sai không khớp; hash giả dùng cho email không tồn tại cũng chạy được.
- [x] Quy tắc chặn: dưới 10 hoặc trên 128 ký tự, trùng email, trùng mật khẩu hiện tại. Thông báo lỗi tiếng Việt.
- [x] Mật khẩu tạm dài 16 ký tự, không chứa `0 O 1 l I`, hai lần sinh khác nhau.

**Verification:** `uv run pytest tests/unit/identity/test_passwords.py`, gate xanh.

**Dependencies:** Không

**Files:** `pyproject.toml`, `uv.lock`, `app/modules/identity/passwords.py`, `tests/unit/identity/test_passwords.py`

**Scope:** S

### Task 3: Registry quyền, đồng bộ khi khởi động, tính quyền thực tế

**Mô tả:**

- `Permission(key, label, group, description, default_roles)` và `registry.declare()`.
- Quyền của identity: `users.view`, `users.manage`, `roles.manage`.
- `sync_permissions(db)`: thêm quyền mới, gỡ quyền không còn trong code, áp `default_roles` chỉ lần đầu.
- `effective_permissions(user)`: hợp quyền của các nhóm; `admin` là "tất cả".

**Acceptance criteria:**

- [x] Khai báo trùng mã → lỗi. Mã phải đúng dạng `<module>.<hành động>`.
- [x] Đồng bộ lần hai sau khi admin bỏ một quyền khỏi `member` thì không tự thêm lại; quyền bị xóa khỏi code biến mất khỏi
      mọi nhóm.
- [x] Người thuộc `admin` có cả quyền vừa khai báo sau đó; người thuộc hai nhóm có hợp quyền của hai nhóm.

**Verification:** `uv run pytest tests/unit/identity/test_permissions.py tests/integration/identity/test_permission_sync.py`,
gate xanh.

**Dependencies:** Task 1

**Files:** `app/modules/identity/permissions.py`, `app/modules/identity/service_roles.py`,
`tests/unit/identity/test_permissions.py`, `tests/integration/identity/test_permission_sync.py`

**Scope:** M

### Checkpoint 1

- [x] Gate xanh; migration lên/xuống sạch; test "model khớp migration" xanh.

---

## Phase 2: Đăng nhập

### Task 4: Service phiên: tạo, nạp, hết hạn 7 ngày, thu hồi; cookie

**Mô tả:** `sessions.py` và `clock.py`:

- `create_session(db, user, ip, ua)` trả token gốc, chỉ lưu SHA-256, kèm CSRF token và hạn 7 ngày (`SC_SESSION_DAYS`);
- `load_session(db, token)`: hết hạn thì xóa và trả `None`; người dùng bị khóa cũng trả `None`;
- `revoke`, `revoke_all(user)`, `revoke_others(session)`;
- `touch(session)`: cập nhật `last_seen_at` tối đa mỗi phút một lần;
- hàm đặt và xóa cookie `sc_session` (HttpOnly, SameSite=Lax, Secure khi `prod`, max-age 7 ngày).

**Acceptance criteria:**

- [x] Database không chứa token gốc; nạp bằng token đúng ra đúng phiên.
- [x] Đồng hồ giả tiến 7 ngày + 1 giây → phiên không còn dùng được và bị xóa.
- [x] `revoke_others` giữ đúng phiên hiện tại.

**Verification:** `uv run pytest tests/integration/identity/test_sessions.py`, gate xanh.

**Dependencies:** Task 1

**Files:** `app/modules/identity/sessions.py`, `app/modules/identity/clock.py`, `app/config.py`,
`tests/integration/identity/test_sessions.py`

**Scope:** S

### Task 5: Middleware chặn mặc định, phản hồi 401, `current_user`; chuyển test cũ

**Mô tả:**

- Middleware ASGI thuần nạp phiên từ cookie, gắn `request.state.user` và quyền.
- Đường dẫn công khai: `/login`, `/healthz`, `/static/*`. Mọi đường dẫn khác khi chưa đăng nhập:
  - HTML → 303 về `/login?next=...`;
  - HTMX → 401 kèm `HX-Redirect`;
  - JSON → 401.
- Dependency `current_user`.
- Fixture mới: `client` là admin đã đăng nhập; thêm `anon_client`, `make_user`, `login_as`. Sửa test của core cho hợp.

**Acceptance criteria:**

- [x] `/`, `/_ui`, một đường dẫn bất kỳ không tồn tại: chưa đăng nhập thì bị chuyển, đúng theo ba loại request.
- [x] `/healthz`, `/static/js/htmx.min.js`, `/login` vẫn mở công khai.
- [x] Toàn bộ test của core vẫn xanh với fixture mới.

**Verification:** `uv run pytest tests/integration/identity/test_auth_guard.py`, gate xanh.

**Dependencies:** Task 4

**Files:** `app/modules/identity/middleware.py`, `app/modules/identity/deps.py`, `app/modules/identity/__init__.py`,
`tests/conftest.py`, `tests/integration/identity/test_auth_guard.py`

**Scope:** M

### Task 6: `require(permission)`, trang 403, `can()`, lọc menu, chân sidebar

**Mô tả:**

- `require("x.y")`: thiếu quyền → 403 (trang trong khung giao diện / toast lỗi với HTMX / JSON).
- `render()` của core thêm `app.state.context_processors`; identity đưa vào template `current_user`, `can()`, `csrf_token`
  và lọc menu theo `NavItem.permission`.
- Chân sidebar hiện chữ cái đầu, tên, nhóm quyền của người đăng nhập; menu bật lên có "Tài khoản của tôi".

**Acceptance criteria:**

- [x] Route mẫu có `require` trả 403 cho người thiếu quyền, 200 cho người có quyền và cho admin.
- [x] Menu không hiện mục mà người dùng không có quyền.
- [x] Chân sidebar hiện đúng tên người đang đăng nhập.

**Verification:** `uv run pytest tests/integration/identity/test_permissions_http.py`, gate xanh.

**Dependencies:** Task 3, Task 5

**Files:** `app/modules/identity/deps.py`, `app/web/render.py`, `app/web/errors.py`, `app/web/templates/errors/403.html`,
`app/web/templates/_sidebar.html`, `tests/integration/identity/test_permissions_http.py`

**Scope:** M

### Task 7: Trang đăng nhập/đăng xuất, CSRF form đăng nhập, khóa sau 5 lần sai

**Mô tả:**

- `/login` (GET/POST), có token double-submit qua cookie `sc_login_csrf`.
- Ghi mỗi lần thử vào `login_attempts`, chặn khi email sai ≥ 5 hoặc IP sai ≥ 20 trong 15 phút, dọn dòng cũ hơn 30 ngày.
- Email không tồn tại thì so với hash giả.
- Chỉ nhận `next` bắt đầu bằng `/` nhưng không bắt đầu bằng `//`.
- Cập nhật `last_login_at`. `POST /logout` xóa phiên và cookie.

**Acceptance criteria:**

- [x] Đúng mật khẩu → có cookie phiên và về `next`; sai → "Email hoặc mật khẩu không đúng.", không có cookie.
- [x] Lần thứ 6 trong 15 phút bị từ chối kể cả khi đúng mật khẩu; sau 15 phút (đồng hồ giả) đăng nhập lại được.
- [x] `next=//evil.com` hay `next=https://evil.com` → về `/`; sau đăng xuất, cookie cũ bị chuyển về `/login`.

**Verification:** `uv run pytest tests/integration/identity/test_login.py tests/unit/identity/test_next_url.py`, gate xanh.

**Dependencies:** Task 2, Task 5

**Files:** `app/modules/identity/routes_auth.py`, `app/modules/identity/service_auth.py`,
`app/modules/identity/templates/identity/login.html`, `tests/integration/identity/test_login.py`,
`tests/unit/identity/test_next_url.py`

**Scope:** M

### Task 8: CSRF cho mọi request thay đổi dữ liệu

**Mô tả:**

- Middleware kiểm tra `POST/PUT/PATCH/DELETE` có token đúng của phiên, lấy từ header `X-CSRF-Token` hoặc trường
  `csrf_token` của form urlencoded (đọc body rồi trả lại nguyên vẹn cho route). Form multipart chỉ nhận header.
- Macro `csrf_field()`; thẻ `<body>` có `hx-headers` chứa token; các form mẫu ở `/_ui` có token.

**Acceptance criteria:**

- [ ] Thiếu hoặc sai token → 403; token đúng qua header hay qua trường form đều qua.
- [ ] Route vẫn đọc được đủ các trường form có dấu tiếng Việt sau khi middleware đã đọc body.
- [ ] Multipart không có header → 403; có header → qua.

**Verification:** `uv run pytest tests/integration/identity/test_csrf.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/modules/identity/middleware.py`, `app/web/templates/base.html`, `app/web/templates/_macros.html`,
`app/web/templates/ui_kit.html`, `tests/integration/identity/test_csrf.py`

**Scope:** M

### Task 9: Admin đầu tiên, hướng dẫn trên `/login`, lệnh `reset_password`

**Mô tả:**

- Khi bảng `users` trống và có `SC_ADMIN_EMAIL`/`SC_ADMIN_PASSWORD`: tạo admin có cờ bắt đổi mật khẩu. Đã có người dùng
  thì bỏ qua và log nhắc. Thiếu biến thì log cảnh báo và `/login` hiện hướng dẫn.
- `python -m app.tools.reset_password <email>` in mật khẩu tạm mới, đặt cờ bắt đổi, thu hồi mọi phiên.

**Acceptance criteria:**

- [ ] Khởi động với bảng trống → có đúng một admin; khởi động lần hai không tạo thêm.
- [ ] `SC_ADMIN_PASSWORD` không đạt quy tắc → app dừng, báo đúng tên biến.
- [ ] `reset_password` với email không tồn tại → thoát mã 1; với email đúng → in mật khẩu tạm, phiên cũ mất tác dụng.

**Verification:** `uv run pytest tests/integration/identity/test_bootstrap.py`, gate xanh.

**Dependencies:** Task 2, Task 4

**Files:** `app/modules/identity/bootstrap.py`, `app/tools/reset_password.py`, `app/config.py`, `.env.example`,
`tests/integration/identity/test_bootstrap.py`

**Scope:** M

### Task 10: Bắt đổi mật khẩu, `/account/password`, `/account`

**Mô tả:**

- Người có cờ `must_change_password` bị chuyển về `/account/password` ở mọi trang, trừ trang đó và đăng xuất.
- Đổi mật khẩu: mật khẩu hiện tại, mật khẩu mới, nhập lại; xong thì bỏ cờ và thu hồi các phiên khác.
- `/account`: sửa tên; bảng phiên đang mở (thiết bị, IP, lần cuối); nút "Đăng xuất các phiên khác".

**Acceptance criteria:**

- [ ] Có cờ → vào `/` bị chuyển; đổi xong → vào được và cờ biến mất.
- [ ] Mật khẩu hiện tại sai, mật khẩu mới trùng mật khẩu cũ, nhập lại không khớp → báo lỗi đúng ô.
- [ ] "Đăng xuất các phiên khác" làm phiên ở client thứ hai bị chuyển về `/login`, phiên hiện tại vẫn dùng được.

**Verification:** `uv run pytest tests/integration/identity/test_account.py`, gate xanh.

**Dependencies:** Task 7, Task 8

**Files:** `app/modules/identity/routes_account.py`, `app/modules/identity/middleware.py`,
`app/modules/identity/templates/identity/account.html`, `app/modules/identity/templates/identity/password.html`,
`tests/integration/identity/test_account.py`

**Scope:** M

### Checkpoint 2

- [ ] Gate xanh; test Linux xanh.
- [ ] Luồng đăng nhập → bắt đổi mật khẩu → vào app chạy đủ trong test integration.

---

## Phase 3: Quản trị

### Task 11: `/users`: danh sách, tìm, lọc, phân trang

**Mô tả:**

- Trang `/users` (`users.view`): tên + email, nhóm quyền, trạng thái, đăng nhập gần nhất.
- Tìm theo tên/email; lọc theo nhóm và trạng thái qua HTMX (`hx-get`, thay phần bảng); 50 dòng mỗi trang.
- Thêm macro phân trang vào `_macros.html`. Đăng ký mục menu "Tài khoản" trong nhóm Quản trị.

**Acceptance criteria:**

- [ ] Tìm "an" ra người có "an" trong tên hoặc email, không phân biệt hoa thường và dấu chữ hoa.
- [ ] Lọc "Đã khóa" chỉ ra tài khoản bị khóa; 120 tài khoản → 3 trang, trang 3 có 20 dòng.
- [ ] Người không có `users.view` không thấy mục menu và bị 403 khi vào thẳng.

**Verification:** `uv run pytest tests/integration/identity/test_users_list.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/identity/routes_users.py`, `app/modules/identity/service_users.py`,
`app/modules/identity/templates/identity/users.html`, `app/web/templates/_macros.html`,
`tests/integration/identity/test_users_list.py`

**Scope:** M

### Task 12: Thêm/sửa tài khoản trong panel, mật khẩu tạm hiện một lần

**Mô tả:**

- Panel thêm/sửa (`users.manage`): tên, email, nhóm quyền (ít nhất một nhóm).
- Thêm mới xong, panel hiện mật khẩu tạm kèm nút sao chép và cảnh báo "chỉ hiện một lần"; tài khoản có cờ bắt đổi mật khẩu.

**Acceptance criteria:**

- [ ] Email trùng (khác hoa thường) → lỗi ở ô email; không chọn nhóm nào → lỗi.
- [ ] Tạo xong: mật khẩu tạm có trong phản hồi đó và không xuất hiện ở bất kỳ trang nào khác; đăng nhập bằng nó thì bị bắt
      đổi mật khẩu.
- [ ] Người có `users.view` nhưng không có `users.manage` gọi thẳng `POST` → 403.

**Verification:** `uv run pytest tests/integration/identity/test_users_edit.py`, gate xanh.

**Dependencies:** Task 11

**Files:** `app/modules/identity/routes_users.py`, `app/modules/identity/service_users.py`,
`app/modules/identity/templates/identity/_user_panel.html`,
`app/modules/identity/templates/identity/_temp_password.html`, `tests/integration/identity/test_users_edit.py`

**Scope:** M

### Task 13: Đặt lại mật khẩu, khóa/mở khóa, quy tắc admin cuối cùng

**Mô tả:**

- "Đặt lại mật khẩu": sinh mật khẩu tạm hiện một lần, đặt cờ bắt đổi, thu hồi mọi phiên.
- "Khóa": thu hồi mọi phiên. "Mở khóa".
- Chặn: tự khóa chính mình, khóa admin cuối cùng đang hoạt động, bỏ nhóm `admin` khỏi admin cuối cùng.

**Acceptance criteria:**

- [ ] Sau khi khóa hoặc đặt lại mật khẩu, client đang đăng nhập của người đó bị chuyển về `/login`.
- [ ] Ba trường hợp bị chặn đều trả thông báo rõ ràng và không đổi dữ liệu.
- [ ] Tài khoản bị khóa không đăng nhập được (vẫn báo câu chung "Email hoặc mật khẩu không đúng.").

**Verification:** `uv run pytest tests/integration/identity/test_users_actions.py`, gate xanh.

**Dependencies:** Task 12

**Files:** `app/modules/identity/routes_users.py`, `app/modules/identity/service_users.py`,
`app/modules/identity/templates/identity/users.html`, `tests/integration/identity/test_users_actions.py`

**Scope:** M

### Task 14: `/roles`: danh sách, thêm/sửa, xóa có điều kiện, `admin` chỉ xem

**Mô tả:**

- Trang `/roles` (`roles.manage`): tên, mô tả, số người, số quyền.
- Panel thêm/sửa: tên, mô tả, quyền tick chia theo nhóm module.
- `admin` hiện "Toàn quyền", không sửa được; `member` không xóa được; nhóm tự tạo chỉ xóa được khi không còn ai.
- Đăng ký mục menu "Nhóm quyền".

**Acceptance criteria:**

- [ ] Tạo nhóm có `users.view` rồi gán cho thành viên → thành viên thấy `/users` nhưng không thấy nút thêm/sửa.
- [ ] Gọi thẳng `POST` sửa nhóm `admin` hoặc xóa `member` → bị từ chối, dữ liệu không đổi.
- [ ] Xóa nhóm còn người → bị chặn và báo số người; nhóm trống → xóa được.

**Verification:** `uv run pytest tests/integration/identity/test_roles.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/identity/routes_roles.py`, `app/modules/identity/service_roles.py`,
`app/modules/identity/templates/identity/roles.html`, `app/modules/identity/templates/identity/_role_panel.html`,
`tests/integration/identity/test_roles.py`

**Scope:** M

### Checkpoint 3

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.

---

## Phase 4: Hoàn tất

### Task 15: e2e identity, e2e core đăng nhập trước, `.env.example`, README

**Mô tả:**

- Fixture e2e đăng nhập admin bằng `SC_E2E_ADMIN_EMAIL`/`SC_E2E_ADMIN_PASSWORD`. Nếu admin còn bị bắt đổi mật khẩu thì đổi
  từ `SC_ADMIN_PASSWORD` sang mật khẩu e2e.
- Kịch bản e2e:
  - tài khoản mới bị bắt đổi mật khẩu ở lần đăng nhập đầu
  - thành viên không thấy menu Quản trị
  - nhóm chỉ có `users.view` thấy danh sách nhưng không có nút sửa
  - khóa thành viên thì phiên ở trình duyệt thứ hai bị đá ra
  - request HTMX khi hết phiên thì về `/login`
- Sửa e2e core để đăng nhập trước. Cập nhật `.env.example` và README.

**Acceptance criteria:**

- [ ] e2e chạy lại nhiều lần trên cùng bench vẫn xanh (mỗi lần tạo người dùng tên mới).
- [ ] README ghi cách tạo admin đầu tiên, `reset_password`, biến e2e.

**Verification:** chạy e2e trên bench (ở Task 16), gate xanh.

**Dependencies:** Task 10, Task 13, Task 14

**Files:** `e2e/conftest.py`, `e2e/test_core_shell.py`, `e2e/test_identity.py`, `.env.example`, `README.md`

**Scope:** M

### Task 16: Đưa lên bench, chạy toàn bộ e2e, chuẩn bị PR

**Mô tả:** Làm theo rule một bench:

1. Lấy khóa `~/.claude/bench-locks/support-creatives`.
2. Merge `--no-ff feat/identity` vào `main` local.
3. Thêm `SC_ADMIN_EMAIL`/`SC_ADMIN_PASSWORD` vào `.env` của bench.
4. Dựng lại bench và chạy toàn bộ e2e.
5. Chụp `/login`, `/users`, `/roles` để soát giao diện.
6. Báo bạn những gì cần xem, rồi trả khóa.

Nếu PR #1 đã merge thì rebase `--onto origin/main` trước khi push.

**Acceptance criteria:**

- [ ] Toàn bộ e2e (core + identity) xanh trên bench.
- [ ] Đủ 11 tiêu chí trong `SPEC-identity.md`; ghi kết quả từng tiêu chí vào mô tả PR.

**Verification:** e2e xanh trên bench; bạn đã soát http://localhost:8000.

**Dependencies:** Task 15

**Files:** không đổi code (chỉ `.env` của bench, không commit)

**Scope:** S

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/identity` và mở PR vào `main` (chỉ khi bạn bảo).
