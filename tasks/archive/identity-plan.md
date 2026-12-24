# Implementation Plan: identity (support-creatives)

Spec: `SPEC-identity.md` (đã duyệt 2026-12-24). Bản đồ: `CAPABILITY-MAP.md`. Chi tiết từng task: `tasks/archive/identity-todo.md`.
Plan của module trước: `tasks/archive/core-plan.md`. Trạng thái: **xong**, PR #2.

## Overview

Đưa cả app vào sau đăng nhập, rồi thêm quản lý tài khoản và nhóm quyền, kèm cơ chế quyền mà các module sau dùng lại:
`registry.declare(...)`, `require(...)`, `can(...)` và lọc menu theo quyền.

Làm trong worktree `D:\support-creatives-identity`, nhánh `feat/identity`. Nhánh này đang xếp chồng lên `feat/core`.
Khi PR #1 merge, rebase chỉ phần của identity lên `origin/main` bằng
`git rebase --onto origin/main caf723b feat/identity` (`caf723b` là đỉnh của `feat/core` lúc tách nhánh).

## Architecture Decisions

- **Danh sách module ở `app/modules/__init__.py`.** `create_app()` lần lượt gọi `register(app)` của từng module, `identity`
  đứng đầu vì nó gắn middleware.
- **Middleware viết dạng ASGI thuần, không dùng `BaseHTTPMiddleware`.** Một middleware làm ba việc:
  - nạp phiên, gắn `user` và quyền vào `request.state`;
  - chặn mặc định mọi đường dẫn không công khai;
  - kiểm tra CSRF.

  Với form `application/x-www-form-urlencoded`, middleware đọc body để lấy `csrf_token` rồi trả lại nguyên body cho route.
  Form `multipart` phải gửi token qua header (HTMX).
- **Hook cho `render()` của core:** thêm danh sách `app.state.context_processors`. `identity` đăng ký một hàm đưa
  `current_user`, `can()`, `csrf_token` vào template và lọc menu theo quyền.
- **Đồng hồ thay được trong test:** `app/modules/identity/clock.py` có `now()`, test thay hàm này để kiểm tra phiên
  hết hạn và khóa đăng nhập.
- **Thời gian lưu UTC có múi giờ:** thêm kiểu `UTCDateTime` vào `app/db.py`, vì SQLite trả về datetime không múi giờ.
- **Quyền của `admin`** là một giá trị đặc biệt "tất cả", không lưu từng dòng. Nhờ vậy quyền của module mới tự có ngay.
- **Argon2id trong test** dùng tham số nhẹ (chỉ khi `SC_ENV=test`), để test không chậm.
- **Fixture test mới:**
  - `client`: admin đã đăng nhập và tự gửi header CSRF; đổi nghĩa so với core để test cũ vẫn chạy;
  - `anon_client`: chưa đăng nhập;
  - `make_user()` và `login_as()`: tạo phiên trực tiếp qua service, không đi qua form.
- **e2e cần tài khoản admin trên bench:**
  - `.env` của bench có `SC_ADMIN_EMAIL`/`SC_ADMIN_PASSWORD` (mật khẩu khởi tạo);
  - e2e đọc `SC_E2E_ADMIN_EMAIL`/`SC_E2E_ADMIN_PASSWORD` từ `var/e2e.env` (cục bộ, không commit);
  - fixture e2e: nếu admin còn bị bắt đổi mật khẩu thì đổi từ mật khẩu khởi tạo sang mật khẩu e2e, nên chạy lại bao nhiêu
    lần cũng được.

## Task List

### Phase 1: Nền dữ liệu và quyền

- [x] Task 1: Danh sách module, model identity, migration `0002_identity` có sẵn nhóm `admin` và `member`
- [x] Task 2: Mật khẩu: băm Argon2id, quy tắc, sinh mật khẩu tạm
- [x] Task 3: Registry quyền, đồng bộ khi khởi động, tính quyền thực tế

### Checkpoint 1

- [x] Gate xanh; migration lên/xuống sạch; test "model khớp migration" xanh

### Phase 2: Đăng nhập

- [x] Task 4: Service phiên: tạo, nạp, hết hạn 7 ngày, thu hồi; cookie
- [x] Task 5: Middleware chặn mặc định, phản hồi 401 theo loại request, `current_user`; chuyển test cũ sang fixture đã đăng nhập
- [x] Task 6: `require(permission)`, trang 403, `can()` trong template, lọc menu, chân sidebar dùng người dùng thật
- [x] Task 7: Trang đăng nhập/đăng xuất, CSRF cho form đăng nhập, khóa sau 5 lần sai, chặn `next` ra ngoài
- [x] Task 8: CSRF cho mọi request thay đổi dữ liệu (`csrf_field()`, `hx-headers`)
- [x] Task 9: Admin đầu tiên từ biến môi trường, hướng dẫn trên `/login`, lệnh `reset_password`
- [x] Task 10: Bắt đổi mật khẩu, `/account/password`, `/account` (tên, phiên đang mở, đăng xuất phiên khác)

### Checkpoint 2

- [x] Gate xanh; test Linux xanh
- [x] Luồng đăng nhập → bắt đổi mật khẩu → vào app chạy đủ trong test integration

### Phase 3: Quản trị

- [x] Task 11: `/users`: danh sách, tìm, lọc, phân trang
- [x] Task 12: Thêm/sửa tài khoản trong panel, hiện mật khẩu tạm một lần
- [x] Task 13: Đặt lại mật khẩu, khóa/mở khóa, quy tắc admin cuối cùng
- [x] Task 14: `/roles`: danh sách, thêm/sửa với quyền chia theo nhóm, xóa có điều kiện, `admin` chỉ xem

### Checkpoint 3

- [x] Gate xanh, coverage ≥ 80%; test Linux xanh

### Phase 4: Hoàn tất

- [x] Task 15: e2e identity, cho e2e core đăng nhập trước, cập nhật `.env.example` và README
- [x] Task 16: Đưa lên bench, chạy toàn bộ e2e, chuẩn bị PR

### Checkpoint cuối

- [x] Đủ 11 tiêu chí trong `SPEC-identity.md` → Success Criteria
- [x] Bạn soát bench rồi mới push và mở PR (PR #2)

## Làm song song

Chỉ có một người làm nên các task chạy tuần tự. Những chỗ có thể tách nếu cần:

- Task 2 và Task 3 không phụ thuộc nhau.
- Task 11–14 chỉ cần Phase 2 xong; Task 14 (nhóm quyền) không phụ thuộc Task 11–13.

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Middleware đọc body để kiểm tra CSRF làm route mất dữ liệu form | Cao | Test riêng: form nhiều trường có dấu tiếng Việt, body lớn, form multipart không có header bị 403, request JSON |
| Bật đăng nhập làm vỡ toàn bộ test của core | Cao | Task 5 đổi fixture `client` thành admin đã đăng nhập ngay trong cùng task; gate phải xanh mới commit |
| htmx không theo `HX-Redirect` khi nhận 401 | Trung bình | e2e kiểm tra request HTMX hết phiên thì về `/login`; nếu htmx không theo thì trả 200 kèm `HX-Redirect` cho riêng request HTMX |
| SQLite trả datetime không múi giờ, so sánh hạn phiên sai | Trung bình | Kiểu `UTCDateTime` ở Task 1 và test hết hạn bằng đồng hồ giả |
| Argon2id làm test chậm | Thấp | Tham số nhẹ khi `SC_ENV=test`; bản chạy thật giữ tham số mặc định của pwdlib |
| Rebase sau khi PR #1 được squash merge gây xung đột | Trung bình | Dùng `git rebase --onto origin/main caf723b`, chỉ mang commit của identity |
| Hook một-bench chặn nhầm lệnh có `-p` hoặc có chữ `docker compose up` | Thấp | Tách lệnh ghi file và lệnh Docker; viết README bằng công cụ ghi file |

## Open Questions

Không còn.
