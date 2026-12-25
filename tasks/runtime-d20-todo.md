# Todo: browser-runtime D20 (support-creatives)

Plan: `tasks/runtime-d20-plan.md`. Spec: `SPEC-browser-runtime.md` (D20). Worktree `D:\support-creatives-runtime-d20`, nhánh
`feat/browser-runtime-d20`. Task 1–9 nằm ở `tasks/runtime-todo.md`; D20 đánh số từ 11 (Task 10 là của `admin-4d`: bỏ ngưỡng RAM, libavcodec59).

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test-d20 . && docker run --rm --shm-size=1g --network none support-creatives:test-d20`

**Chuẩn bị (trước Task 11):** chép `var/commit.sh`, `var/gate.sh`, `var/e2e.env` từ một worktree khác sang `var/` của
worktree này (các file này bị gitignore), rồi sửa dòng `Co-Authored-By` trong bản chép của mình theo model của session này.
Không sửa bản của session khác.

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase A: Thứ bạn nhìn thấy

### Task 11: Mặc định có cửa sổ, kiểm tra màn hình

**Mô tả:**

- Trước tiên, mọi chỗ test tự dựng `Settings` đặt rõ `browser_headed=False`: `tests/conftest.py::make_settings`,
  `make_settings` trong `tests/unit/browser_runtime/test_options.py`, `Settings(...)` trong
  `tests/linux/test_browser_runtime.py`.
- `app/config.py`: `browser_headed: bool = True`.
- `options.py`: hàm thuần `display_problem(environ, socket_dir="/tmp/.X11-unix") -> str | None`; `camoucat_options` raise
  `LaunchError` với câu của hàm này khi `browser_headed`. Câu: "Chưa có màn hình cho chế độ có cửa sổ. Cấu hình WSLg theo
  README, hoặc đặt SC_BROWSER_HEADED=0 để chạy ngầm."
- `__init__.register(app)`: `browser_headed` mà `display_problem(os.environ)` khác `None` thì `logger.warning` một lần.
- `.env.example`: `SC_BROWSER_HEADED=1`, `SC_X11_SOCKET_DIR=/run/desktop/mnt/host/wslg/.X11-unix`, `DISPLAY=:0`, kèm ghi
  chú: máy không có màn hình đặt `SC_BROWSER_HEADED=0`.

**Acceptance criteria:**

- [x] `Settings(_env_file=None, env="test").browser_headed is True`; `SC_BROWSER_HEADED=0` → `False`.
- [x] `display_problem`: không `DISPLAY` → câu lỗi; `DISPLAY=:0` và không có `X0` → câu lỗi; `:0`, `:0.0`, `unix:0` có `X0` →
  `None`; `DISPLAY=máy:0` → `None` không cần socket.
- [x] Có cửa sổ mà thiếu màn hình → `camoucat_options` raise `LaunchError` với đúng câu; integration: dòng "Không mở được"
  kèm câu đó, launcher giả không được gọi.
- [x] Có cửa sổ, đủ màn hình → `headless=False`; `browser_headed=False` → `headless=True`, không kiểm tra màn hình.
- [x] Khởi động app với `browser_headed=True` và không có màn hình → log có đúng một cảnh báo (`caplog`).
- [x] Cả bộ test cũ vẫn xanh (không test nào phụ thuộc mặc định cũ).

**Verification:** `uv run pytest tests/unit/test_config.py tests/unit/browser_runtime/test_options.py tests/integration/browser_runtime`,
rồi gate xanh.

**Dependencies:** Không (nền là Task 2, 7 đã xong).

**Files:** `app/config.py`, `app/modules/browser_runtime/options.py`, `app/modules/browser_runtime/__init__.py`,
`.env.example`, `tests/conftest.py`, `tests/unit/test_config.py`, `tests/unit/browser_runtime/test_options.py`,
`tests/integration/browser_runtime/test_service.py`, `tests/linux/test_browser_runtime.py`. Nhiều file nhưng phần lớn chỉ
một dòng.

**Scope:** M

### Task 12: Nút Mở/Tắt ở thanh chọn nhiều chỉ có icon

**Mô tả:**

- `_bulk.html`: thay `button("Mở đã chọn", ...)` và `button("Tắt đã chọn", ...)` bằng `icon_button("play", "Mở trình duyệt các
  profile đã chọn", ...)` và `icon_button("square", "Tắt trình duyệt các profile đã chọn", ...)`; giữ nguyên `id`,
  `hx-post`, `hx-swap`.
- Test khóa luôn nút ở dòng (đã là icon từ Task 6): không có chữ, `title` và `aria-label` là "Mở trình duyệt <tên>" / "Tắt
  trình duyệt <tên>".

**Acceptance criteria:**

- [x] Hai nút ở thanh chọn nhiều không có chữ hiện trên nút; `title` = `aria-label` = đúng câu ở spec; `id` không đổi.
- [x] Nút ở dòng: chỉ có icon, `title` đúng câu kèm tên profile.
- [x] Mở nhiều, tắt nhiều vẫn chạy như Task 6 (test cũ xanh).

**Verification:** `uv run pytest tests/integration/browser_runtime/test_routes.py`, gate xanh.

**Dependencies:** Không.

**Files:** `app/modules/browser_runtime/templates/runtime/_bulk.html`, `tests/integration/browser_runtime/test_routes.py`

**Scope:** XS

### Checkpoint A

- [x] Gate xanh.
- [x] Commit Task 11, 12 trên `feat/browser-runtime-d20`; chưa đụng bench.

---

## Phase B: Chỗ gắn cho module sau

### Task 13: `Handle.context`, context giả, `submit_on`

**Mô tả:**

- `launcher.py`: `Handle` (Protocol) thêm thuộc tính `context: Any`. `ContextHandle` đã có.
- `tests/support/browser.py`: `FakePage` (`url`, `goto(url)` ghi lại url, `title()` trả tiêu đề theo url từ một dict, mặc định
  ""; `locator(selector)` ghi lại selector) và `FakeContext` (`pages`, `new_page()`). `FakeHandle` nhận `context`, mặc định
  là một `FakeContext` mới. `FakeLauncher` nhận `titles: dict[str, str]` để truyền vào context.
- `runtime.py`:
  - ngoại lệ `ProfileNotRunning(profile_id)` và `ProfileClosed(profile_id)`, có câu tiếng Việt;
  - `submit_on(profile_id, action, timeout=120) -> Future`: profile không `running` thì raise `ProfileNotRunning` ngay;
    ngược lại `_submit(self._run_action(...))`;
  - `_run_action`: lấy `asyncio.Lock` theo profile (tạo lười), chạy `action(handle.context)` trong `asyncio.timeout`; ghi
    task vào `_action_tasks[profile_id]`; lỗi thì `logger.exception` kèm id profile rồi raise lại;
  - `submit_close`, `_on_browser_closed`, `_shutdown` hủy các task `action` của profile trước khi đóng `Handle`; task bị hủy
    vì đóng thì `Future` nhận `ProfileClosed`.
- `service.py`: xuất lại `ProfileNotRunning`, `ProfileClosed`.

**Acceptance criteria:**

- [x] `action` nhận đúng context của profile và kết quả về qua `Future.result()`.
- [x] Profile chưa mở, đang mở, hay "Không mở được" → `ProfileNotRunning` ngay, không có task nào được tạo.
- [x] Hai `action` cùng profile: cái thứ hai chỉ bắt đầu sau khi cái đầu xong. Hai profile khác nhau: chạy chồng lên nhau.
- [x] `action` treo quá `timeout` → `TimeoutError`; profile vẫn "Đang chạy"; `action` tiếp theo chạy được.
- [x] Tắt khi `action` đang chạy, và khi `action` đang chờ khóa → cả hai nhận `ProfileClosed`; `Handle.close` chỉ chạy sau khi
  `action` đã hủy.
- [x] Người dùng đóng cửa sổ (`simulate_closed`) khi `action` đang chạy → `ProfileClosed`.
- [x] `action` raise `ValueError` → `Future` báo `ValueError`, log có id profile, profile vẫn "Đang chạy".
- [x] `shutdown` khi có `action` treo → `action` bị hủy, mọi trình duyệt giả được đóng, không treo quá `timeout_each`.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_runtime_actions.py`, gate xanh.

**Dependencies:** Không (dùng `BrowserRuntime` của Task 3).

**Files:** `app/modules/browser_runtime/launcher.py`, `app/modules/browser_runtime/runtime.py`,
`app/modules/browser_runtime/service.py`, `tests/support/browser.py`, `tests/unit/browser_runtime/test_runtime_actions.py`

**Scope:** M

### Task 14: `wait_running`

**Mô tả:** `wait_running(profile_id, timeout=90, poll=0.2) -> RunState`: hỏi `status()` cho tới khi `running`. Trạng thái
`failed` → raise `LaunchError(reason)`. Không có trạng thái → `ProfileNotRunning`. Quá giờ → `TimeoutError`. Gọi từ luồng
của module gọi, không gọi từ trong vòng lặp của runtime (gọi nhầm thì raise `RuntimeError`).

**Acceptance criteria:**

- [x] Launcher giả có `delay` → `wait_running` trả `RunState` "running" sau khi mở xong.
- [x] Launcher lỗi → `LaunchError` với đúng lý do của ô "Không mở được".
- [x] Không ai mở → `ProfileNotRunning`; launcher treo → `TimeoutError` sau `timeout`.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_runtime_actions.py`, gate xanh.

**Dependencies:** Task 13 (ngoại lệ, file test).

**Files:** `app/modules/browser_runtime/runtime.py`, `tests/unit/browser_runtime/test_runtime_actions.py`

**Scope:** S

### Task 15: Test Linux `submit_on`

**Mô tả:** Trong `tests/linux/test_browser_runtime.py`, dùng server tạm sẵn có trong `tests/support` trả một trang có
`<title>`. Mở profile bằng `CamoucatLauncher` thật (chạy ngầm), `wait_running`, rồi `submit_on` một `action` `goto` trang đó
và đọc `title()`. Tắt profile.

**Acceptance criteria:**

- [x] `Future.result()` trả đúng tiêu đề của trang tạm.
- [x] Tắt khi một `action` đang `goto` một trang treo → `ProfileClosed`; trình duyệt đóng sạch.

**Verification:** lệnh Test Linux ở đầu file, `--network none`, xanh.

**Dependencies:** Task 13, 14.

**Files:** `tests/linux/test_browser_runtime.py` (có thể thêm route trang treo vào server tạm trong `tests/support`)

**Scope:** S

### Checkpoint B

- [x] Gate xanh, coverage ≥ 80%.
- [x] Test Linux xanh.

---

## Phase C: Tài liệu

### Task 16: `docs/browser-modules.md`, test mẫu, README

**Mô tả:**

- `docs/browser-modules.md` (tiếng Việt):
  - khi nào viết module dùng trình duyệt, và vì sao `browser-runtime` không tự thao tác trên trang nào;
  - khuôn thư mục `app/modules/<id>/` (`register`, `permissions.py`, `service.py`, `routes.py`) theo các module hiện có;
  - lấy XPath bằng `get_xpath(db, mã)` rồi `page.locator("xpath=" + giá trị)`;
  - mở profile (`service.open_profile`), `wait_running`, `submit_on`; quy tắc khóa, `timeout`, `ProfileClosed`;
  - test bằng launcher giả và `FakeContext`.

  Kèm một module mẫu đầy đủ trong một khối ```` ```python ```` có dòng `# sample-module`: một hàm service mở trang và đọc
  tiêu đề qua `submit_on`.
- `tests/integration/browser_runtime/test_docs_sample.py`: đọc khối `# sample-module` từ tài liệu, `exec`, chạy hàm mẫu với runtime
  dùng launcher giả, kiểm tra tiêu đề trả về.
- `README.md`: một mục ngắn ở cuối phần browser-runtime: mặc định có cửa sổ (ba dòng WSLg), máy chủ đặt
  `SC_BROWSER_HEADED=0`, viết module mới thì đọc `docs/browser-modules.md`. Không sửa các mục R9 viết.

**Acceptance criteria:**

- [x] Test mẫu xanh; sửa tên hàm trong khối mẫu thì test đỏ (thử tay một lần).
- [x] `ruff format --check` xanh cho cả `docs/browser-modules.md` (ruff định dạng khối python trong `.md`).
- [x] README có mục D20, không trùng hay đè mục của Task 9.

**Verification:** `uv run pytest tests/integration/browser_runtime/test_docs_sample.py`, gate xanh.

**Dependencies:** Task 13, 14.

**Files:** `docs/browser-modules.md`, `tests/integration/browser_runtime/test_docs_sample.py`, `README.md`

**Scope:** S

### Checkpoint C

- [x] Gate xanh, coverage ≥ 80%; test Linux xanh.
- [x] Success Criteria 12–14 của spec đạt.

---

## Phase D: Ghép và bench

### Task 17: Ghép vào `feat/browser-runtime`, bench, bạn soát

**Mô tả:**

1. Nhắn `admin-4d`: D20 xong, nhánh `feat/browser-runtime-d20`, commit cuối; nhắc e2e chọn nút ở thanh chọn nhiều theo `id`
   (không còn chữ) và bench cần ba dòng WSLg. `admin-4d` ghép vào giữa hai worker (rebase rồi fast-forward) và chạy gate.
2. Bench theo luật một bench: lấy khóa `~/.claude/bench-locks/support-creatives`. Nếu R9 đang giữ khóa thì chờ, và để bench
   của R9 kiểm luôn D20 nếu D20 đã được ghép trước R9.
3. Thêm ba dòng WSLg vào `D:\support-creatives\.env`, ghép `feat/browser-runtime` vào `main` của bench (`--no-ff`), dựng lại
   container.
4. Kiểm tay, chụp ảnh ngoài repo: bấm "Mở" thì cửa sổ hiện trên màn hình; bấm X thì cột về "—"; mở lại thì cookie còn; rê
   chuột vào các nút thấy chữ; e2e đủ các module xanh.
5. Trả khóa, báo bạn xem gì ở http://localhost:<cổng bench>/profiles.

**Acceptance criteria:**

- [x] Success Criteria 15 đạt trên bench (e2e runtime 5/5 hai lượt). Tiêu chí 9 (cửa sổ hiện trên màn hình): bạn kiểm tay.
- [ ] Bạn đồng ý sau khi soát bench.

**Verification:** kiểm tay như trên; e2e xanh hai lần liên tiếp.

**Dependencies:** Task 16; `admin-4d` đã ghép.

**Files:** không sửa file trong repo. `.env` của bench (gitignore).

**Scope:** S

---

## Kết quả kiểm tra (2026-12-25)

- Gate trên máy: 929 passed sau khi rebase lên `6a41a73` (R10), xanh lại ở mỗi commit Task 11–16.
- Image test Linux (`--network none`) dựng từ `f46d7e2`: 945 passed. Hai test D20 (`submit_on` đọc tiêu đề trang tạm;
  Tắt khi action đang chờ → `ProfileClosed`) chạy trên Camoucat thật, xanh.
- Thử tay: đổi tên hàm trong khối `# sample-module` thì `test_docs_sample.py` đỏ (2 failed), trả lại thì xanh.
- `test_screen.py::test_no_picture_is_written_to_disk` (của R8) đỏ một lần khi chạy cả bộ có `--cov` ở `52c0686`, chạy lại
  thì xanh. Sau đó R10 đổi `test_screen.py` sang dùng server IP tạm; từ đó chưa thấy đỏ lại.

## Vòng bench gộp runtime + D20 (2026-12-25, 10:32–11:25)

Bạn hỏi lúc 10:31 muốn thử ngay, nên làm một vòng bench gộp `feat/browser-runtime` (R9 `b59ce6e`) và D20, thay cho hai vòng
riêng (`admin-4d` đồng ý, R9 không lấy khóa).

- Rebase D20 lên `b59ce6e` (`--onto`, vì runtime đã đổi hash). README: mục "Trình duyệt" của R9 sửa theo D20 (mặc định có cửa
  sổ, nút icon), mục D20 cuối file rút còn "Module dùng trình duyệt".
- `.env` của bench: sao lưu ở `D:\support-creatives\var\env.before-d20.bak`, thêm `SC_BROWSER_HEADED=1`,
  `SC_X11_SOCKET_DIR=/run/desktop/mnt/host/wslg/.X11-unix`, `DISPLAY=:0`. Trong container: `DISPLAY=:0`, socket `X0` có,
  không có cảnh báo lúc khởi động.
- Lỗi tìm được ở lần e2e runtime đầu tiên trên bench (không phải của D20):
  1. **Ô trạng thái thay cả bảng** (Task 6): `#profiles-table` có `hx-target="this"`, ô đang hỏi lại thừa hưởng nó, nên mỗi
     lần hỏi lại thay cả bảng bằng một ô; dòng biến mất, e2e kẹt ở "Đang mở…". Sửa: ô tự đặt `hx-target="this"`; có test.
  2. e2e của R9: proxy tên `E2E <t>` nên `clean_up` (tìm `e2e-<t>`) không xóa được → lần sau 422 "đã có"; ô tìm proxy không
     khớp host:cổng nên test bấm proxy đầu tiên của danh sách chưa lọc; "Tắt đã chọn" sau "Mở đã chọn" gửi 0 id vì bảng tải
     lại bỏ tick. Đã sửa cả ba; `pick_proxy` chờ danh sách đã lọc.
  3. Còn để đó: trạng thái runtime giữ theo id profile. SQLite cấp lại id của profile vừa xóa, nên profile mới có thể hiện
     trạng thái cũ (ví dụ "Không mở được") cho tới lần mở sau.
- Đo trong container bench: mở có cửa sổ 8,7–10,8 giây; chạy ngầm 7,2 giây; qua `BrowserRuntime` 9 giây.
- e2e đủ các module (chạy từ `D:\support-creatives`): 34/35 hai lượt; mỗi lượt đỏ một test Gmail/profiles khác nhau
  (đóng panel Gmail quá 5 giây; `goto` quá 30 giây), chạy lại riêng đều xanh. Test runtime 5/5 cả hai lượt.
- Đã xóa 3 proxy e2e sót (`E2E …`, 127.0.0.1) do các lần chạy đỏ để lại.
