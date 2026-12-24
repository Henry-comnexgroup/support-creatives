# support-creatives

Công cụ nội bộ quản lý profile trình duyệt chống phát hiện Camoucat (tên mới của Camoufox), kèm proxy, tài khoản
Gmail và kho XPath. Giao diện web FastAPI + Jinja2 + HTMX, chạy trong Docker trên Linux.

- Bản đồ module và các quyết định: [`CAPABILITY-MAP.md`](CAPABILITY-MAP.md)
- Spec từng module: `SPEC-<module>.md` (hiện có [`SPEC-core.md`](SPEC-core.md))
- Kế hoạch của module đang làm: [`tasks/plan.md`](tasks/plan.md), [`tasks/todo.md`](tasks/todo.md)

## Cài đặt trên máy dev

Cần [uv](https://docs.astral.sh/uv/) và Docker Desktop.

```
uv sync
cp .env.example .env
uv run python -m app.tools.genkeys      # dán hai dòng in ra vào .env
```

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
- e2e: cài Chromium cho Playwright một lần bằng `uv run playwright install chromium`, rồi chạy
  `SC_BASE_URL=http://localhost:8000 uv run pytest e2e`.

## Quy trình làm một module

1. `git fetch origin`, rồi `git worktree add --no-track -b feat/<module> D:/support-creatives-<module> origin/main`.
2. Làm trong worktree, chạy gate, commit.
3. Xong thì merge `--no-ff` vào `main` ở bench, dựng lại bench và chạy e2e.
4. Push nhánh `feat/<module>` và mở PR vào `main` (lệnh ở `SPEC-core.md`, mục "Git và PR").

## Cấu trúc

```
app/            mã nguồn: main.py (create_app), config.py, db.py, crypto.py, health.py, nav.py
app/web/        template, static (font, htmx, icon, css, js), render(), toast, trang lỗi, /_ui
app/modules/    các module nghiệp vụ (thêm dần)
migrations/     Alembic
tests/          unit, integration, linux (chạy trong container)
e2e/            Playwright, chạy với bench
docker/         entrypoint của container
```

Asset bên thứ ba và giấy phép: [`app/web/static/LICENSES.md`](app/web/static/LICENSES.md).
