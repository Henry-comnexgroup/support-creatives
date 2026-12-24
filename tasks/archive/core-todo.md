# Todo: core (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-core.md`. Worktree `D:\support-creatives-core`, nhánh `feat/core`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Test Linux:** `docker build --target test -t support-creatives:test . && docker run --rm --shm-size=1g --network none support-creatives:test`

Mỗi task: viết test hỏng trước, làm cho xanh, chạy gate, rồi commit trên `feat/core`.

---

## Phase 1: Nền móng và rủi ro lớn nhất

### Task 1: Khung dự án và gate chạy được

**Mô tả:** Tạo `pyproject.toml` với thư viện và phiên bản trong spec (nhóm dev riêng), sinh `uv.lock`, cấu hình ruff
(dòng 100) và pytest (marker `linux`, `testpaths`, coverage ≥ 80%). Tạo `create_app()` tối thiểu và test đầu tiên.
Commit đầu tiên của nhánh gồm luôn `CAPABILITY-MAP.md`, `SPEC-core.md`, `tasks/`.

**Acceptance criteria:**

- [x] `uv sync` cài được trên Windows; `uv.lock` ghim `camoucat==0.5.12`.
- [x] `create_app()` trả về app FastAPI; test gọi một đường dẫn không tồn tại nhận 404.
- [x] `.gitattributes` ép LF; `.gitignore` loại `.env`, `var/`, `.venv/`, cache.

**Verification:**

- [x] Gate xanh.
- [x] `git ls-files --eol` cho thấy file văn bản trong repo là LF.

**Dependencies:** Không

**Files:** `pyproject.toml`, `uv.lock`, `.python-version`, `.gitignore`, `.gitattributes`, `app/__init__.py`,
`app/main.py`, `tests/conftest.py`, `tests/unit/test_main.py`

**Scope:** M (nhiều file nhưng phần lớn là cấu hình)

### Task 2: Image test có Camoucat và mở được trình duyệt trong container

**Mô tả:** Dockerfile với các stage `base` (thư viện Linux cho Firefox, user `app` uid 1000, `uv`), `deps`
(`uv sync --frozen --no-dev`, rồi `camoucat fetch` bằng user `app`) và `test` (thêm nhóm dev và `tests/`, lệnh mặc định
`pytest`). Viết test Linux mở Camoucat headless với `telemetry=False`, nạp trang `data:` có tiêu đề `ok`, đọc tiêu đề,
đóng trình duyệt.

**Acceptance criteria:**

- [x] `docker build --target test` thành công.
- [x] Container test chạy với `--network none` vẫn xanh, kể cả test Camoucat: trình duyệt và model fingerprint đã nằm
      sẵn trong image.
- [x] Trên Windows, `uv run pytest` báo test Camoucat là skipped, không lỗi.

**Verification:**

- [x] Lệnh "Test Linux" ở đầu file xanh.
- [x] `docker run --rm support-creatives:test id -u` in ra `1000`.
- [x] Gate xanh.

**Dependencies:** Task 1

**Files:** `Dockerfile`, `.dockerignore`, `tests/linux/test_camoucat_smoke.py`, `tests/conftest.py`

**Scope:** M. **Rủi ro cao**, nên làm sớm.

### Checkpoint 1

- [x] Gate xanh trên Windows.
- [x] Image test xanh với `--network none`.
- [x] Báo bạn danh sách gói apt cuối cùng và kích thước image, rồi mới làm Phase 2.

---

## Phase 2: Cấu hình, database, health, image chạy thật

### Task 3: Cấu hình `SC_*`, chặn khóa thiếu hoặc khóa mẫu, lệnh sinh khóa

**Mô tả:** `Settings` đọc các biến `SC_*` trong spec. Thiếu `SC_SECRET_KEY` hoặc `SC_ENCRYPTION_KEY`, hoặc còn để giá
trị mẫu của `.env.example`, thì báo lỗi nêu đúng tên biến. `SC_ENV=test` tự sinh khóa tạm.
`python -m app.tools.genkeys` in hai dòng sẵn để dán vào `.env`.

**Acceptance criteria:**

- [x] Thiếu khóa hoặc khóa mẫu → lỗi có tên biến, ở mọi môi trường trừ `test`.
- [x] `SC_ENCRYPTION_KEY` không phải khóa Fernet hợp lệ → lỗi nêu tên biến.
- [x] `genkeys` in ra khóa mà `Settings` chấp nhận.

**Verification:**

- [x] `uv run pytest tests/unit/test_config.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 1

**Files:** `app/config.py`, `app/tools/__init__.py`, `app/tools/genkeys.py`, `.env.example`, `tests/unit/test_config.py`

**Scope:** S

### Task 4: Mã hóa dữ liệu bí mật (`app/crypto.py`)

**Mô tả:** `encrypt(text) -> str` và `decrypt(token) -> str` dùng Fernet với `SC_ENCRYPTION_KEY`. Giải mã sai khóa thì
báo exception nghiệp vụ, không để lộ dữ liệu trong thông báo lỗi.

**Acceptance criteria:**

- [x] Mã hóa rồi giải mã ra đúng chuỗi ban đầu, kể cả tiếng Việt có dấu.
- [x] Giải mã bằng khóa khác → `DecryptionError`, thông báo không chứa dữ liệu.
- [x] Mã hóa hai lần cùng một chuỗi cho ra hai kết quả khác nhau.

**Verification:**

- [x] `uv run pytest tests/unit/test_crypto.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 3

**Files:** `app/crypto.py`, `tests/unit/test_crypto.py`

**Scope:** XS

### Task 5: Lớp database và migration baseline

**Mô tả:** `app/db.py` tạo engine từ settings và gắn vào `app.state`, bật WAL và `foreign_keys` mỗi kết nối, có
`SessionLocal`, `Base` và dependency `get_db()`. Thêm Alembic (`env.py` đọc URL từ settings) và migration rỗng
`0001_baseline`. Fixture test dựng DB mẫu bằng migration một lần mỗi phiên, rồi chép file cho từng test.

**Acceptance criteria:**

- [x] `alembic upgrade head` rồi `alembic downgrade base` chạy sạch trên DB trống.
- [x] Kết nối mới có `PRAGMA journal_mode` = `wal` và `PRAGMA foreign_keys` = `1`.
- [x] Fixture `db` cho mỗi test một DB riêng, đã chạy migration.

**Verification:**

- [x] `uv run pytest tests/integration/test_migrations.py tests/integration/test_db.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 3

**Files:** `app/db.py`, `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`,
`migrations/versions/0001_baseline.py`, `tests/conftest.py`, `tests/integration/test_migrations.py`,
`tests/integration/test_db.py`

**Scope:** M (`env.py` và `script.py.mako` là khung do Alembic sinh)

### Task 6: Endpoint `/healthz`

**Mô tả:** `GET /healthz` không cần đăng nhập. Chạy `SELECT 1`; tốt thì trả 200
`{"status":"ok","db":"ok","version":...}`, lỗi thì trả 503 với `"db":"error"`. Phiên bản lấy từ metadata của package.

**Acceptance criteria:**

- [x] DB tốt → 200, `version` trùng `pyproject.toml`.
- [x] DB hỏng (engine trỏ tới đường dẫn không mở được) → 503, `"db":"error"`, không lộ chi tiết lỗi ra response.

**Verification:**

- [x] `uv run pytest tests/integration/test_health.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 5

**Files:** `app/health.py`, `app/main.py`, `tests/integration/test_health.py`

**Scope:** S

### Task 7: Image runtime, entrypoint và `compose.yaml`

**Mô tả:** Stage `runtime` chép mã nguồn, chạy `docker/entrypoint.sh` (`alembic upgrade head`, rồi `exec uvicorn` ở
`0.0.0.0:8000`). `compose.yaml` có đúng một service `app` theo spec: cổng 8000, `env_file: .env`, volume `sc-data:/data`,
`shm_size: 1gb`, `init: true`, `restart: unless-stopped`, healthcheck gọi `/healthz` bằng Python.

**Acceptance criteria:**

- [x] Container runtime (chạy không mở cổng) trả `/healthz` 200 khi gọi từ bên trong.
- [x] Container chạy bằng uid 1000; trong image không có `/app/.env`.
- [x] Thiếu khóa → container dừng với mã khác 0, log nêu đúng tên biến.

**Verification** (trong worktree, không dùng `docker compose up` vì hook chặn):

- [x] `docker compose config -q` hợp lệ.
- [x] `docker build --target runtime -t support-creatives:runtime .`
- [x] `docker run -d --name sc-verify -e SC_SECRET_KEY=... -e SC_ENCRYPTION_KEY=... support-creatives:runtime`, rồi
      `docker exec sc-verify python -c "<gọi /healthz>"`, `docker exec sc-verify id -u`,
      `docker exec sc-verify test ! -e /app/.env`, cuối cùng `docker rm -f sc-verify`.
- [x] `docker run --rm support-creatives:runtime` khi không có khóa: thoát mã khác 0, log có `SC_SECRET_KEY`.
- [x] Gate xanh.

**Dependencies:** Task 2, Task 6

**Files:** `Dockerfile`, `docker/entrypoint.sh`, `compose.yaml`, `.dockerignore`

**Scope:** M

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%.
- [x] Lệnh "Test Linux" xanh.
- [x] Đã kiểm tra image runtime như Task 7.

---

## Phase 3: Khung giao diện

### Task 8: Asset tự host: font, HTMX, icon, giấy phép

**Mô tả:** Tải về và đặt vào `app/web/static/`:

- Be Vietnam Pro 400/500/600, file woff2, bộ ký tự latin + vietnamese
- `htmx.min.js` 2.0.11
- các icon Lucide cần cho sidebar và các thành phần chung

Ghi giấy phép (OFL, 0BSD, ISC) vào `app/web/static/LICENSES.md`. Mount `/static` trong app.

**Acceptance criteria:**

- [x] `GET /static/js/htmx.min.js` và từng file font trả 200 với content-type đúng.
- [x] `LICENSES.md` có đủ giấy phép của từng asset.

**Verification:**

- [x] `uv run pytest tests/integration/test_static.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 1

**Files:** `app/web/static/fonts/*.woff2`, `app/web/static/js/htmx.min.js`, `app/web/static/icons/*.svg`,
`app/web/static/LICENSES.md`, `app/main.py`, `tests/integration/test_static.py`

**Scope:** S (nhiều file asset, ít code)

### Task 9: Layout chung, sidebar, registry menu, trang chủ tạm

**Mô tả:**

- `base.html` và `_sidebar.html` theo demo: sidebar 220px, logo "SC", nhóm menu, chân sidebar có avatar.
- `app.css` với bộ token và các class nền (`.app`, `.side`, `.main`, `.pg`, `.pg-h`).
- `app/nav.py` (registry `NavItem`) và hàm `render()` dùng chung.
- Trang chủ `/` hiện "Chưa có module nào".

**Acceptance criteria:**

- [x] `GET /` trả 200, có logo "SC", tiêu đề "Support Creatives" và chữ "Chưa có module nào" đúng dấu.
- [x] HTML trả về không có `src`/`href` trỏ ra host ngoài.
- [x] Mục đăng ký qua `nav.register()` hiện đúng nhóm và đúng thứ tự trong sidebar.

**Verification:**

- [x] `uv run pytest tests/integration/test_layout.py tests/unit/test_nav.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 8

**Files:** `app/web/templates/base.html`, `app/web/templates/_sidebar.html`, `app/web/static/css/app.css`,
`app/nav.py`, `app/web/render.py`, `app/main.py`, `tests/integration/test_layout.py`, `tests/unit/test_nav.py`

**Scope:** M

### Task 10: Thành phần tĩnh và trang `/_ui`

**Mô tả:** Macro trong `_macros.html`:

- nút (mặc định, primary, ghost, nguy hiểm) và nút icon
- pill xanh / vàng / đỏ / xám
- bảng `.tbl` có trạng thái trống
- tiêu đề trang, ô tìm kiếm, select, switch, ô nhập form kèm lỗi

Trang `/_ui` hiện tất cả, chỉ có khi `SC_ENV=dev`.

**Acceptance criteria:**

- [x] `/_ui` ở `dev` trả 200 và có đủ từng thành phần (mỗi khối có `data-ui="<tên>"`).
- [x] `/_ui` ở `prod` trả 404.
- [x] Ô nhập có lỗi hiện thông báo lỗi và có `aria-invalid="true"`.

**Verification:**

- [x] `uv run pytest tests/integration/test_ui_kit.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 9

**Files:** `app/web/templates/_macros.html`, `app/web/templates/ui_kit.html`, `app/web/static/css/app.css`,
`app/main.py`, `tests/integration/test_ui_kit.py`

**Scope:** M

### Task 11: Thành phần tương tác: panel trượt, hộp xác nhận, toast

**Mô tả:**

- Panel trượt bên phải, nạp form bằng HTMX (`hx-get` vào vùng panel, đóng bằng nút hoặc phím Esc).
- Hộp xác nhận trước khi xóa.
- Toast sau khi lưu: server gửi header `HX-Trigger`, hoặc flash qua redirect.

Thêm `app.js` nhỏ, viết bằng vanilla JS. Trang `/_ui` có ví dụ của cả ba.

**Acceptance criteria:**

- [x] `/_ui` có ví dụ panel, hộp xác nhận, toast; route mẫu trả partial HTML cho panel.
- [x] `redirect_with_toast()` đặt thông báo để trang sau hiện toast đúng một lần.
- [x] Panel và hộp xác nhận dùng được bằng bàn phím (focus vào panel khi mở, Esc để đóng).

**Verification:**

- [x] `uv run pytest tests/integration/test_ui_interactive.py` xanh.
- [x] Gate xanh.
- [x] Phần tương tác bằng bàn phím được kiểm tra ở e2e (Task 13).

**Dependencies:** Task 10

**Files:** `app/web/templates/_macros.html`, `app/web/templates/ui_kit.html`, `app/web/static/js/app.js`,
`app/web/render.py`, `tests/integration/test_ui_interactive.py`

**Scope:** M

### Task 12: Trang lỗi 404/500

**Mô tả:** Handler cho 404 và 500 render trong khung giao diện, nội dung tiếng Việt, có link về trang chủ. Request
JSON (`/healthz`, header `Accept: application/json`) vẫn nhận lỗi dạng JSON. Lỗi 500 không lộ traceback.

**Acceptance criteria:**

- [x] Đường dẫn không tồn tại → 404 có sidebar và chữ "Không tìm thấy trang".
- [x] Route ném exception → 500 có khung giao diện, không có traceback trong HTML.
- [x] Request JSON nhận lỗi JSON.

**Verification:**

- [x] `uv run pytest tests/integration/test_errors.py` xanh.
- [x] Gate xanh.

**Dependencies:** Task 9

**Files:** `app/web/templates/errors/404.html`, `app/web/templates/errors/500.html`, `app/main.py`,
`tests/integration/test_errors.py`

**Scope:** S

### Checkpoint 3

- [x] Gate xanh, coverage ≥ 80%.
- [x] Lệnh "Test Linux" xanh.
- [x] Chưa soát giao diện bằng mắt ở bước này: theo rule một bench, không chạy server phụ. Việc so với demo làm
      trên bench ở Task 13.

---

## Phase 4: Hoàn tất

### Task 13: e2e, README, đưa lên bench và chuẩn bị PR

**Mô tả:**

- Viết e2e bằng Playwright Python trong `e2e/`, chạy với `SC_BASE_URL` (mặc định http://localhost:8000):
  - `/healthz` trả 200
  - trang `/` hiện sidebar, font Be Vietnam Pro đã nạp (`document.fonts.check`), không có request nào ra ngoài localhost
  - `/_ui` đủ thành phần; panel mở/đóng được bằng Esc
- README: cách cài, cách chạy gate, cách dựng bench.
- Đưa lên bench theo rule một bench:
  1. Lấy khóa `~/.claude/bench-locks/support-creatives`.
  2. Ở `D:\support-creatives`: `git switch main`, rồi `git merge --no-ff feat/core`.
  3. Tạo `.env` bằng `genkeys` nếu chưa có.
  4. `docker compose up -d --build` và chờ `/healthz`.
  5. Chạy e2e, kiểm tra dữ liệu còn sau `down` rồi `up`.
  6. Chụp `/` và `/_ui` trên bench để so token với demo.
  7. Báo bạn những gì cần xem, rồi trả khóa.

**Acceptance criteria:**

- [x] `uv run pytest e2e` xanh trên bench.
- [x] Đủ 8 tiêu chí trong `SPEC-core.md` → Success Criteria; ghi kết quả từng tiêu chí vào mô tả PR.
- [x] File `/data/app.db` giữ nguyên thời điểm tạo sau `docker compose down` rồi `up`.

**Verification:**

- [x] Gate xanh trong worktree.
- [x] e2e xanh trên bench.
- [x] Bạn đã soát http://localhost:8000.

**Dependencies:** Task 1–12

**Files:** `e2e/conftest.py`, `e2e/test_core_shell.py`, `README.md`

**Scope:** M

### Checkpoint cuối

- [x] Bạn đồng ý sau khi soát bench.
- [x] Push `feat/core` và mở PR vào `main` (chỉ khi bạn bảo):
      `GH_TOKEN=$(gh auth token --user Henry-comnexgroup) gh pr create --repo Henry-comnexgroup/support-creatives --base main`
