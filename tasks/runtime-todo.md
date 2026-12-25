# Todo: browser-runtime (support-creatives)

Plan: `tasks/runtime-plan.md`. Chia việc: `tasks/runtime-parallel.md`. Spec: `SPEC-browser-runtime.md`. Worktree
`D:\support-creatives-runtime`, nhánh `feat/browser-runtime`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test-runtime . && docker run --rm --shm-size=1g --network none support-creatives:test-runtime`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Lõi chạy được với launcher giả

### Task 1: Khung module, quyền, biến môi trường, `resources.py`

**Mô tả:**

- Package `app/modules/browser_runtime` với `register(app)`, thêm vào `MODULES` sau `profiles` (nhánh chưa có `profiles`
  trong `MODULES` thì thêm vào cuối; điều phối xếp lại khi rebase).
- Quyền `browser.run`, mặc định cho `member`.
- `Settings`: `browser_headed`, `browser_min_free_mb`, `browser_min_free_disk_mb`, `browser_min_free_shm_mb`,
  `browser_launch_concurrency`, `browser_launch_timeout`; kiểm tra giá trị dương.
- `resources.check(settings, data_dir, readers=...) -> str | None`: trả câu báo thiếu hoặc `None`.
  - RAM: min(cgroup `memory.max` − `memory.current` nếu `max` là số, `MemAvailable`).
  - Đĩa: `shutil.disk_usage(data_dir)`.
  - shm: `shutil.disk_usage("/dev/shm")` nếu có.
  - Không phải Linux: bỏ qua RAM và shm, ghi log một lần.

**Acceptance criteria:**

- [x] Đọc đúng `MemAvailable` từ file mẫu; cgroup `max` thì bỏ qua; cgroup có số thì lấy số nhỏ hơn.
- [x] Mỗi loại thiếu có câu riêng nêu số còn và số cần (MB, làm tròn).
- [x] Đủ cả ba → `None`.
- [x] `member` có `browser.run` sau khi khởi động; biến môi trường sai (số âm) → app dừng, nêu tên biến.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_resources.py tests/unit/test_config.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/config.py`, `app/modules/__init__.py`, `app/modules/browser_runtime/{__init__,permissions,resources}.py`,
`tests/unit/browser_runtime/{__init__,test_resources}.py`, `tests/unit/test_config.py`

**Scope:** M

### Task 2: `options.py` và giao diện `Launcher`

**Mô tả:**

- `camoucat_options(spec, exit_ip, settings) -> dict`: `persistent_context=True`, `user_data_dir`, `fingerprint`, `proxy`,
  `geoip=exit_ip`, `headless=not settings.browser_headed`, `telemetry=False`.
- Thiếu `DISPLAY` khi `browser_headed` → `LaunchError("Đã bật chế độ có cửa sổ nhưng container không có màn hình (DISPLAY)")`.
- `Launcher` (Protocol), `Handle` (Protocol), `LaunchError`.
- `FakeLauncher` trong `tests/support/browser.py`: độ trễ, lỗi theo kịch bản, đếm số đang mở song song, giả "tự đóng".

**Acceptance criteria:**

- [x] Có proxy → `proxy` đúng dạng Playwright và `geoip` là IP ra; luôn có `telemetry=False`.
- [x] Không proxy (`spec.proxy is None`) → không có khóa `proxy`, `geoip` là IP máy được truyền vào.
- [x] `browser_headed=False` → `headless=True`; `True` + có `DISPLAY` → `headless=False`; `True` + không `DISPLAY` → lỗi.
- [x] `fingerprint` là đúng dict của `spec` (cùng đối tượng giá trị, không sinh mới).
- [x] Mật khẩu proxy không xuất hiện trong `repr` của lỗi hay log của `options`.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_options.py`, gate xanh.

**Dependencies:** Task 1

**Files:** `app/modules/browser_runtime/options.py`, `app/modules/browser_runtime/launcher.py`,
`tests/support/browser.py`, `tests/unit/browser_runtime/test_options.py`

**Scope:** S

### Task 3: `runtime.py`

**Mô tả:**

- `BrowserRuntime(launcher, concurrency, timeout)`: `start()` mở luồng nền; `shutdown(timeout_each)`.
- `submit_open(profile_id, actor, steps)`, `submit_close(profile_id)`, `status(profile_id)`, `running_ids()`, `screenshot(id)`.
- Chuyển trạng thái: `starting` → `running` | `failed`; `running` → `stopping` → (xóa); tự đóng → (xóa) và ghi log.
- `app.state.shutdown_hooks` trong `app/main.py`; lifespan gọi lần lượt.

**Acceptance criteria:**

- [x] Mở → `starting` rồi `running`; tắt → `stopping` rồi không còn.
- [x] Mở lần hai khi `starting`/`running` → bị từ chối ngay, trạng thái cũ giữ nguyên.
- [x] 5 lần mở với `concurrency=3` → `FakeLauncher` không bao giờ thấy quá 3 lần song song; cả 5 thành `running`.
- [x] Launcher treo quá `timeout` → `failed` với "Mở trình duyệt quá <n> giây".
- [x] `Handle` báo tự đóng → profile rời danh sách.
- [x] `shutdown` đóng mọi `Handle`; một `Handle` treo khi đóng không chặn quá `timeout_each`.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_runtime.py tests/unit/test_main.py`, gate xanh.

**Dependencies:** Task 2

**Files:** `app/modules/browser_runtime/runtime.py`, `app/main.py`, `tests/unit/browser_runtime/test_runtime.py`,
`tests/unit/test_main.py`

**Scope:** M

### Task 4: `service.open_profile`, tắt, guard

**Mô tả:**

- `runtime_of(app)`; `open_profile(app, profile_id, actor)` chạy các bước trong plan; `close_profile(app, profile_id)`.
- Đăng ký `register_delete_guard` với profiles: đang `starting`/`running`/`stopping` → "Đang mở trình duyệt, tắt trước".
- Kiểm tra proxy dùng `proxies.checker.check` + `apply_check_result` với session riêng.
- Chưa có proxy: `proxies.checker.check` nhận thêm `proxy_url=None` (kết nối thẳng, chỉ thêm, không đổi hành vi cũ) để tra IP
  máy; mở với `geoip=<IP máy>`, `RunState.direct=True`; không gọi `apply_check_result`.

**Acceptance criteria:**

- [x] Proxy lỗi → `failed` "Proxy lỗi: <lý do>. Không mở trình duyệt để tránh lộ IP thật."; launcher không được gọi; proxy
      trong kho thành `error`.
- [x] Chưa có proxy → tra IP máy rồi mở; `running` với `direct=True`; kho proxy không đổi.
- [x] Chưa có proxy và tra IP máy lỗi → `failed` "Không tra được IP của máy: <lý do>"; launcher không được gọi.
- [x] Có proxy mà proxy lỗi → không bao giờ thử lại bằng IP máy.
- [x] Thiếu tài nguyên → `failed` với câu của `resources`; launcher không được gọi.
- [x] Thành công → `running`, `last_opened_at` được ghi, proxy được cập nhật `ok`.
- [x] Profile đang chạy: xóa và "Tạo lại fingerprint" bị chặn với đúng câu; tắt xong thì làm được.
- [x] Profile bị xóa giữa lúc chờ đến lượt → `failed` "Profile không còn".

**Verification:** `uv run pytest tests/integration/browser_runtime/test_service.py`, gate xanh.

**Dependencies:** Task 3; `feat/profiles` đã có `get_profile`, `launch_spec`, `mark_opened`, `register_delete_guard`
(Task 4 của profiles).

**Files:** `app/modules/browser_runtime/service.py`, `app/modules/browser_runtime/__init__.py`,
`tests/integration/browser_runtime/{__init__,conftest,test_service}.py`, `app/modules/proxies/checker.py` (`proxy_url=None`),
`tests/unit/proxies/test_checker.py`

**Scope:** M

### Checkpoint 1

- [x] Gate xanh.

---

## Phase 2: Trình duyệt thật

### Task 5: `CamoucatLauncher` + test Linux

**Mô tả:**

- `CamoucatLauncher`: `AsyncNewBrowser(playwright, persistent_context=True, **options)`; `Handle` bọc `BrowserContext`
  (`close`, `screenshot` của trang cuối, địa chỉ và tiêu đề, sự kiện `close`).
- Ghi `LeakWarning` vào log.
- `tests/linux/test_browser_runtime.py`, dùng proxy tạm và server tạm của `tests/support/proxies.py`:
  - mở qua proxy HTTP tạm, nạp một trang của server tạm: proxy đã chuyển request;
  - đặt cookie và localStorage, tắt, mở lại: còn đủ; user agent, màn hình, số nhân, GPU, font giống lần trước;
  - proxy chết: kiểm tra proxy thất bại, server tạm không nhận request nào;
  - không proxy: mở với `geoip` là IP do server IP tạm trả về, nạp được trang của server tạm đi thẳng;
  - chụp màn hình ra PNG hợp lệ;
  - đo RAM (RSS của cây tiến trình trình duyệt) và in ra để ghi vào README.

**Acceptance criteria:**

- [x] Các test Linux trên xanh trong image test (`--network none`).
- [x] Ghi số RAM đo được; số đo cách xa ngưỡng 1024 MB thì ghi chú để báo bạn.

**Verification:** lệnh Test Linux ở đầu file; gate xanh trên Windows (test Linux tự bỏ qua).

**Dependencies:** Task 2 (`Launcher`, `camoucat_options`). Không cần Task 3–4: test gọi thẳng launcher với options.

**Files:** `app/modules/browser_runtime/launcher.py`, `tests/linux/test_browser_runtime.py`, `tests/support/proxies.py`
(nếu cần thêm hàm). Số đo RAM ghi vào báo cáo của task; README viết ở Task 9.

**Scope:** M

### Checkpoint 2

- [x] Gate xanh; test Linux xanh.

---

## Phase 3: Giao diện

### Task 6: Cột trạng thái, nút, mở nhiều, tắt nhiều

**Mô tả:**

- Đăng ký `RowExtension(header="Trình duyệt", cell="runtime/_cell.html", actions="runtime/_actions.html",
  bulk="runtime/_bulk.html")`.
- Route: `POST /browser/{id}/open`, `POST /browser/{id}/close`, `POST /browser/open-many`, `POST /browser/close-many`,
  `GET /browser/{id}/cell`.
- Tiêu đề trang profile hiện "N trình duyệt đang chạy" (qua phần gắn `bulk`).
- Ô chuyển tiếp tự hỏi lại mỗi 2 giây; ô ổn định thì thôi.

**Acceptance criteria:**

- [x] Bấm "Mở" → ô hiện "Đang mở…" có `hx-trigger="every 2s"`; khi `running` thì ô hiện "Đang chạy", không còn `hx-trigger`.
- [x] "Không mở được" có `title` chứa lý do.
- [x] Profile không proxy đang chạy → ô ghi "Đang chạy · IP máy".
- [x] Mở nhiều 3 profile → cả 3 vào hàng đợi; tắt nhiều → cả 3 tắt.
- [x] Không có `browser.run` → không có nút, mọi POST trả 403; vẫn thấy cột trạng thái.

**Verification:** `uv run pytest tests/integration/browser_runtime/test_routes.py`, gate xanh.

**Dependencies:** Task 4; `feat/profiles` đã có bảng `/profiles` `include` phần gắn thêm (Task 5 của profiles).

**Files:** `app/modules/browser_runtime/routes.py`,
`app/modules/browser_runtime/templates/runtime/{_cell,_actions,_bulk}.html`, `app/modules/browser_runtime/__init__.py`,
`tests/integration/browser_runtime/test_routes.py`

**Scope:** M

### Task 7: Chế độ có cửa sổ (WSLg)

**Mô tả:**

- `compose.yaml`: volume `${SC_X11_SOCKET_DIR:-./var/no-x11}:/tmp/.X11-unix`; thêm `var/no-x11/.gitkeep` nếu cần để
  đường dẫn mặc định tồn tại.
- `.env.example`: các biến `SC_BROWSER_*`, `SC_X11_SOCKET_DIR`, `DISPLAY`, kèm ghi chú WSLg
  (`/run/desktop/mnt/host/wslg/.X11-unix`, `DISPLAY=:0`).
- Thử tay trong container test, không publish cổng: mount socket WSLg, `DISPLAY=:0`, mở một trình duyệt có cửa sổ bằng
  `CamoucatLauncher` nếu Task 5 đã ghép, nếu chưa thì bằng Camoucat trực tiếp. Chụp ảnh cửa sổ, rồi tắt. Lúc thử, một cửa sổ
  Firefox hiện trên màn hình máy chạy Docker.

**Acceptance criteria:**

- [x] `docker compose config` hợp lệ khi không đặt `SC_X11_SOCKET_DIR`, và khi đặt.
- [x] Không đặt gì thì bench chạy như cũ (chạy ngầm, không mount socket thật).
- [x] Báo cáo ghi kết quả lần thử tay (mở được hay không, ảnh chụp ở đâu ngoài repo).

**Verification:** `docker compose config` (chạy ở worktree, chỉ đọc), gate xanh.

**Dependencies:** Task 2 (`browser_headed`, kiểm tra `DISPLAY` trong `camoucat_options`)

**Files:** `compose.yaml`, `.env.example`, `var/no-x11/.gitkeep` (nếu cần). README viết ở Task 9.

**Scope:** S

### Task 8: Xem màn hình

**Mô tả:**

- `GET /browser/{id}/screen` (panel: ảnh, địa chỉ, tiêu đề, nút "Chụp lại"), `GET /browser/{id}/screen.png`
  (`Cache-Control: no-store`).
- Nút "Xem màn hình" trong phần gắn `actions` khi profile đang chạy.

**Acceptance criteria:**

- [x] Profile không chạy → `screen.png` trả 404; đang chạy → PNG từ `Handle.screenshot()`; không có `browser.run` → 403.
- [x] Không có file ảnh nào được ghi xuống đĩa.

**Verification:** `uv run pytest tests/integration/browser_runtime/test_screen.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/browser_runtime/routes.py`, `app/modules/browser_runtime/templates/runtime/{_screen,_actions}.html`,
`tests/integration/browser_runtime/test_screen.py`

**Scope:** S

### Task 10: Bỏ ngưỡng RAM; báo lỗi rõ khi thiếu RAM; `libavcodec59` trong image

Làm trước Task 9. Bạn chốt ngày 2026-12-25, xem `SPEC-browser-runtime.md` → "Sửa đổi 2026-12-25 (2)".

**Mô tả:**

- Bỏ `browser_min_free_mb` / `SC_BROWSER_MIN_FREE_MB` (Settings, `.env.example`, test) và phần đọc RAM trong `resources.py`.
  Giữ đĩa và `/dev/shm`.
- Mở thất bại: lý do gốc (đã che mật khẩu) trong câu tiếng Việt; tiến trình bị dừng giữa chừng thì thêm "Có thể máy không đủ
  RAM."
- Chạy ngầm mà trình duyệt tự đóng → `failed` "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM."; chế độ có cửa sổ giữ cách
  cũ (rời danh sách).
- `Dockerfile`: thêm `libavcodec59` vào `apt-get install` của stage `base`.
- Test Linux: không còn `LeakWarning` `no_h264_encoder`; `VideoEncoder.isConfigSupported` với `avc1.42001E` trả
  `supported: true`.

**Acceptance criteria:**

- [ ] Không còn `SC_BROWSER_MIN_FREE_MB` ở đâu trong code, test, `.env.example`; đặt biến đó cũng không làm gì.
- [ ] Đĩa hoặc `/dev/shm` thiếu vẫn từ chối như cũ.
- [ ] Launcher ném lỗi kiểu "browser has been closed" → `failed` có "Có thể máy không đủ RAM."
- [ ] Chạy ngầm: `FakeHandle.simulate_closed()` → `failed` "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM."; có cửa sổ
      (`browser_headed=True`) → rời danh sách.
- [ ] Test Linux xanh, gồm hai test H.264; báo dung lượng image trước và sau.

**Verification:** gate xanh; lệnh test Linux ở đầu file.

**Dependencies:** Task 8 (cùng worktree, làm sau)

**Files:** `app/config.py`, `.env.example`, `app/modules/browser_runtime/{resources,runtime,service,launcher}.py`, `Dockerfile`,
`tests/unit/browser_runtime/`, `tests/unit/test_config.py`, `tests/integration/browser_runtime/`,
`tests/linux/test_browser_runtime.py`

**Scope:** M

### Checkpoint 3

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.

---

## Phase 4: Hoàn tất

### Task 9: e2e browser-runtime, README, bench

**Mô tả:**

- README: mục "Trình duyệt" (mở/tắt, tài nguyên và số RAM đo ở Task 5, xem màn hình, bật cửa sổ trên Windows theo Task 7).
- `e2e/test_browser_runtime.py`:
  - chạy proxy HTTP tạm trên máy Windows (`0.0.0.0`, cổng ngẫu nhiên);
  - tạo proxy e2e `host.docker.internal:<cổng>` và profile gán proxy đó;
  - "Mở" → chờ "Đang chạy" (tối đa 90 giây) → "Xem màn hình" thấy ảnh → "Tắt";
  - profile với proxy hỏng (`127.0.0.1:1`) → "Không mở được" kèm lý do;
  - profile không proxy → "Mở" → "Đang chạy · IP máy" → "Tắt";
  - dọn dữ liệu e2e, tắt proxy tạm.
- Bench theo rule một bench:
  1. lấy khóa;
  2. merge `--no-ff feat/browser-runtime` vào `main` local;
  3. dựng lại bench;
  4. chạy toàn bộ e2e hai lần;
  5. thử tay chế độ có cửa sổ (Task 7) trên bench, xong đặt lại chạy ngầm;
  6. chụp `/profiles` khi có trình duyệt chạy;
  7. trả khóa.

**Acceptance criteria:**

- [ ] e2e đủ các module xanh hai lần liên tiếp trên bench.
- [ ] Đủ 12 tiêu chí trong `SPEC-browser-runtime.md`.

**Verification:** e2e xanh; bạn soát http://localhost:8000/profiles.

**Dependencies:** Task 1–8 và Task 10; `profiles` đã lên bench (Task 8 của profiles xong).

**Files:** `e2e/test_browser_runtime.py`, `README.md`, `CAPABILITY-MAP.md` (trạng thái)

**Scope:** M

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/browser-runtime` và mở PR (nhánh đích `feat/profiles`) khi bạn bảo.
