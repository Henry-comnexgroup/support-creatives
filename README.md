# support-creatives

Công cụ nội bộ quản lý profile trình duyệt chống phát hiện Camoucat (tên mới của Camoufox), kèm proxy, tài khoản
Gmail và kho XPath. Giao diện web FastAPI + Jinja2 + HTMX, chạy trong Docker trên Linux.

- Bản đồ module và các quyết định: [`CAPABILITY-MAP.md`](CAPABILITY-MAP.md)
- Spec từng module: `SPEC-<module>.md` ([`SPEC-core.md`](SPEC-core.md), [`SPEC-identity.md`](SPEC-identity.md))
- Kế hoạch của module đang làm: [`tasks/plan.md`](tasks/plan.md), [`tasks/todo.md`](tasks/todo.md); plan cũ trong
  `tasks/archive/`

## Cài đặt trên máy dev

Cần [uv](https://docs.astral.sh/uv/) và Docker Desktop.

```
uv sync
cp .env.example .env
uv run python -m app.tools.genkeys      # dán hai dòng in ra vào .env
```

## Đăng nhập

- Cả app nằm sau đăng nhập; chỉ `/login`, `/healthz` và `/static/*` mở công khai.
- **Admin đầu tiên:** đặt `SC_ADMIN_EMAIL` và `SC_ADMIN_PASSWORD` trong `.env` trước lần khởi động đầu.
  - App chỉ tạo admin khi chưa có tài khoản nào; lần đăng nhập đầu sẽ bị bắt đổi mật khẩu.
  - Sau đó có thể xóa hai biến này khỏi `.env`.
- **Mất mật khẩu:** lệnh dưới đây in mật khẩu tạm mới và đăng xuất mọi phiên của tài khoản đó.

  ```
  docker compose exec app python -m app.tools.reset_password <email>
  ```

- Phiên đăng nhập có hiệu lực 7 ngày (`SC_SESSION_DAYS`).
- **Thêm quyền cho một module mới:** khai báo bằng `registry.declare(Permission(...))` trong `permissions.py` của module,
  chặn route bằng `require("module.hanh_dong")`, và ẩn/hiện nút bằng `can("module.hanh_dong")` trong template
  (xem `SPEC-identity.md`).

## Proxy

- Trang `/proxies` (quyền `proxies.view`; thêm, sửa, nhập, kiểm tra cần `proxies.manage`). Nhóm Thành viên có cả hai
  quyền theo mặc định.
- **Nhập danh sách:** dán mỗi dòng một proxy, tối đa 5.000 dòng. Nhận các dạng `host:port`, `host:port:user:pass`,
  `user:pass@host:port` và `scheme://user:pass@host:port`.
- **Kiểm tra:** gửi một request qua proxy tới `SC_PROXY_CHECK_URL` (mặc định `https://api.ipify.org?format=json`) để lấy
  IP ra.
  - Quốc gia tra offline bằng database GeoIP có sẵn trong image Camoucat (`SC_GEOIP_DB` để chỉ file khác).
  - Kiểm tra nhiều proxy thì chạy nền, tối đa `SC_PROXY_CHECK_CONCURRENCY` (mặc định 20) proxy cùng lúc, mỗi proxy chờ
    tối đa `SC_PROXY_CHECK_TIMEOUT` giây.
- Mật khẩu proxy được mã hóa khi lưu và chỉ hiện khi bấm "Hiện mật khẩu đang lưu".

## Gmail

Kho tài khoản Gmail, chỉ để lưu trữ: app không tự đăng nhập hay kiểm tra tài khoản.

- Trang `/gmail`. Ba quyền riêng, nhóm Thành viên có cả ba theo mặc định:
  - `gmail.view`: xem danh sách (không thấy mật khẩu);
  - `gmail.manage`: thêm, sửa, xóa, nhập, đổi trạng thái;
  - `gmail.reveal`: xem mật khẩu, mã 2FA, mã dự phòng.
- **Nút "Đăng nhập" ở mỗi dòng** mở panel có email, mật khẩu, mã dự phòng, email và số điện thoại khôi phục, mỗi thứ có nút
  sao chép. Có khóa 2FA thì panel hiện mã 6 số kèm đếm ngược và tự đổi mã khi hết 30 giây.
  - Mã tính ngay trên server theo chuẩn TOTP (RFC 6238), không gửi khóa đi đâu. **Giờ máy chủ phải đúng** (bật đồng bộ giờ
    NTP trên máy chạy Docker), lệch quá vài chục giây thì Google từ chối mã.
  - Nút sao chép chạy cả khi mở app qua `http://` bằng IP trong mạng nội bộ.
- **Nhập danh sách:** dán mỗi dòng `email|mật khẩu`, tối đa 5.000 dòng. Dấu ngăn có thể là `|`, `:`, `;`, dấu phẩy hoặc tab;
  mật khẩu có chứa các ký tự này vẫn đúng. Email đã có thì bỏ qua, không ghi đè. Email khôi phục và khóa 2FA thêm sau ở
  phần Sửa. Danh sách dòng lỗi không in lại mật khẩu.
- Bốn trạng thái đặt bằng tay: Chưa dùng, Đang dùng, Cần xác minh, Bị khóa. Chọn nhiều dòng để đổi trạng thái hoặc xóa.
- Mật khẩu, khóa 2FA và mã dự phòng được mã hóa khi lưu bằng `SC_ENCRYPTION_KEY`. Mất khóa này thì không giải mã lại được,
  nên sao lưu cùng `.env`.

## Kiểm tra (gate)

Phải xanh trước mỗi commit:

```
uv run ruff check . && uv run ruff format --check . && uv run pytest --cov
```

Các test cần Linux và trình duyệt Camoucat chạy trong image test. Image này không mở cổng nào nên chạy được cả trong
worktree:

```
docker build --target test -t support-creatives:test .
docker run --rm --shm-size=1g --network none support-creatives:test
```

## Bench

Chỉ có một bench: thư mục `D:\support-creatives`, nhánh `main` local (không bao giờ push), http://localhost:8000.

```
docker compose up -d --build
docker compose ps                       # chờ tới khi báo "healthy"
curl http://localhost:8000/healthz
```

- `/_ui` hiện mọi thành phần giao diện; trang này chỉ có khi `SC_ENV` khác `prod`.
- **e2e:** cài Chromium cho Playwright một lần bằng `uv run playwright install chromium`, rồi chạy `uv run pytest e2e`.
  - e2e đọc `var/e2e.env` (không commit) gồm `SC_E2E_ADMIN_EMAIL`, `SC_E2E_ADMIN_PASSWORD`, `SC_ADMIN_PASSWORD`, và
    `SC_BASE_URL` (tùy chọn).
  - Lần đầu, e2e tự đổi mật khẩu khởi tạo của admin sang `SC_E2E_ADMIN_PASSWORD`.
  - Mỗi lần chạy tạo vài tài khoản `e2e-…@example.com` trên bench (bài test khóa tài khoản khóa một trong số đó) và
    tự đăng xuất phiên admin của nó khi xong.

## Quy trình làm một module

1. `git fetch origin`, rồi `git worktree add --no-track -b feat/<module> D:/support-creatives-<module> origin/main`.
2. Làm trong worktree, chạy gate, commit.
3. Xong thì merge `--no-ff` vào `main` ở bench, dựng lại bench và chạy e2e.
4. Push nhánh `feat/<module>` và mở PR vào `main` (lệnh ở `SPEC-core.md`, mục "Git và PR").

## Cấu trúc

```
app/                 mã nguồn: main.py (create_app), config.py, db.py, crypto.py, health.py, nav.py,
                     pagination.py, text.py (search_key: tìm không dấu)
app/web/             template, static (font, htmx, icon, css, js), render(), toast, trang lỗi, /_ui
app/modules/         các module nghiệp vụ; identity: đăng nhập, phiên, tài khoản, nhóm quyền, quyền
app/tools/           lệnh dòng lệnh: genkeys, reset_password
migrations/          Alembic
tests/               unit, integration, linux (chạy trong container)
e2e/                 Playwright, chạy với bench
docker/              entrypoint của container
```

Asset bên thứ ba và giấy phép: [`app/web/static/LICENSES.md`](app/web/static/LICENSES.md).
