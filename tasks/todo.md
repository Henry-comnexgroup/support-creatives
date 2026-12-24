# Todo: proxies (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-proxies.md`. Worktree `D:\support-creatives-proxies`, nhánh `feat/proxies`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test . && docker run --rm --shm-size=1g --network none support-creatives:test`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Dữ liệu và phần rủi ro

### Task 1: Model `Proxy`, migration `0003_proxies`, quyền, đăng ký module

**Mô tả:**

- Package `app/modules/proxies` với `register(app)`, thêm vào danh sách module.
- Quyền `proxies.view` và `proxies.manage` (`default_roles=("member",)`).
- Model `Proxy` như mục Dữ liệu của spec; migration `0003_proxies` (sinh tự động rồi soát lại).

**Acceptance criteria:**

- [x] `upgrade`/`downgrade` sạch; test "model khớp migration" xanh.
- [x] Trùng (`scheme`, `host`, `port`, `username`) → `IntegrityError`.
- [x] Sau khi khởi động, nhóm `member` có `proxies.view` và `proxies.manage`.

**Verification:** `uv run pytest tests/integration/proxies/test_models.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/__init__.py`, `app/modules/proxies/__init__.py`, `app/modules/proxies/permissions.py`,
`app/modules/proxies/models.py`, `app/models.py`, `migrations/versions/0003_proxies.py`,
`tests/integration/proxies/test_models.py`

**Scope:** M

### Task 2: Đọc dòng proxy theo 4 định dạng

**Mô tả:** `parse_line(line, default_scheme) -> ParsedProxy`, nhận các định dạng:

- `host:port`
- `host:port:user:pass`
- `user:pass@host:port`
- `scheme://[user:pass@]host:port`

Dòng sai báo `ProxyLineError` kèm lý do tiếng Việt. Thêm `parse_many(text)` trả danh sách dòng hợp lệ và dòng lỗi (kèm số dòng).

**Acceptance criteria:**

- [x] Đủ 4 định dạng, với IPv4 và tên miền; mật khẩu có ký tự `:` ở định dạng có `@` vẫn đọc đúng.
- [x] Cổng ngoài 1–65535, loại không hỗ trợ (`socks4`), thiếu phần → lỗi rõ ràng.
- [x] Dòng trống và dòng bắt đầu bằng `#` bị bỏ qua; quá 5.000 dòng → lỗi.

**Verification:** `uv run pytest tests/unit/proxies/test_parsing.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/proxies/parsing.py`, `tests/unit/proxies/test_parsing.py`

**Scope:** S

### Task 3: Thư viện mới, tra quốc gia offline, `checker.check()`

**Mô tả:**

- Chuyển `httpx2` từ nhóm dev sang thư viện chạy thật, thêm extra `socks`; khai báo `maxminddb`.
- Thêm `SC_PROXY_CHECK_URL`, `SC_PROXY_CHECK_TIMEOUT`, `SC_PROXY_CHECK_CONCURRENCY`, `SC_GEOIP_DB` vào settings.
- `geoip.country_of(ip)`.
- `checker.check(proxy_url, settings)` trả `CheckResult(ok, exit_ip, country_code, latency_ms, error)`.
- Trong test có proxy HTTP tạm (có thể đòi mật khẩu), proxy SOCKS5 tạm và server tạm trả IP.

**Acceptance criteria:**

- [x] Qua proxy HTTP và proxy SOCKS5 (cả có và không có mật khẩu): `ok`, có IP ra, độ trễ ≥ 0.
- [x] Không kết nối được, sai mật khẩu (407), quá thời gian chờ, server trả 5xx, trả dữ liệu không phải IP → đúng câu lỗi
      tiếng Việt.
- [x] `country_of` dùng reader giả trả đúng mã; không có file → `None`.

**Verification:** `uv run pytest tests/unit/proxies/test_geoip.py tests/integration/proxies/test_checker.py`; test Linux xanh.

**Dependencies:** Không

**Files:** `pyproject.toml`, `uv.lock`, `app/config.py`, `app/modules/proxies/geoip.py`, `app/modules/proxies/checker.py`,
`tests/support/proxies.py`, `tests/integration/proxies/test_checker.py`, `tests/unit/proxies/test_geoip.py`

**Scope:** M (phần proxy tạm trong test là phần lớn nhất)

### Task 4: Service: thêm/sửa/xóa, mã hóa mật khẩu, `playwright_proxy`, đếm số profile đang dùng

**Mô tả:**

- `ProxyForm` cùng các hàm `create_proxy`, `update_proxy` (mật khẩu trống thì giữ nguyên), `delete_proxy`, `get_proxy`,
  `reveal_password`.
- `import_proxies(text, default_scheme)` trả số dòng thêm, số dòng trùng, các dòng lỗi.
- `playwright_proxy(proxy, cipher)`; `register_usage_counter(fn)` và `usage_count(db, proxy_id)`.

**Acceptance criteria:**

- [x] Mật khẩu lưu dạng mã hóa, `reveal_password` trả đúng; `repr(Proxy)` không chứa mật khẩu.
- [x] Dữ liệu sai (host trống, cổng sai, loại sai, trùng) → `ProxyFormError` có lỗi theo từng ô.
- [x] Khi có hàm đếm báo proxy đang được dùng → `delete_proxy` báo lỗi nêu số profile.

**Verification:** `uv run pytest tests/integration/proxies/test_service.py`, gate xanh.

**Dependencies:** Task 1, Task 2

**Files:** `app/modules/proxies/service.py`, `tests/integration/proxies/test_service.py`

**Scope:** M

### Checkpoint 1

- [x] Gate xanh; test Linux xanh (proxy tạm chạy được khi container tắt mạng).

---

## Phase 2: Màn hình

### Task 5: `/proxies`: bảng, tìm, lọc, phân trang, menu

**Mô tả:**

- Bảng theo spec; tìm theo tên, host, IP ra (không dấu); lọc theo trạng thái, loại, quốc gia (chỉ hiện các quốc gia đang có).
- 50 dòng mỗi trang; HTMX thay riêng phần bảng.
- Mục menu "Proxy" (`proxies.view`).

**Acceptance criteria:**

- [x] Lọc "Lỗi" chỉ ra proxy lỗi; tìm theo IP ra tìm được.
- [x] Trang không chứa mật khẩu proxy nào.
- [x] Người không có `proxies.view`: không thấy menu, vào thẳng bị 403.

**Verification:** `uv run pytest tests/integration/proxies/test_list.py`, gate xanh.

**Dependencies:** Task 4

**Files:** `app/modules/proxies/routes.py`, `app/modules/proxies/templates/proxies/proxies.html`,
`app/modules/proxies/templates/proxies/_table.html`, `app/modules/proxies/__init__.py`,
`tests/integration/proxies/test_list.py`

**Scope:** M

### Task 6: Panel thêm/sửa, "Hiện mật khẩu", xóa một proxy

**Mô tả:**

- Panel thêm/sửa (`proxies.manage`): lỗi xác thực trả 422 và hiện lại trong panel.
- "Hiện mật khẩu" trả mật khẩu một lần, `no-store`.
- Xóa qua hộp xác nhận; proxy đang được dùng thì báo lỗi.
- Bảng tự làm mới qua sự kiện `proxiesChanged`.

**Acceptance criteria:**

- [x] Thêm proxy socks5 có mật khẩu → bảng hiện dòng mới, database lưu mật khẩu đã mã hóa.
- [x] "Hiện mật khẩu": 200 với `proxies.manage`, 403 với người chỉ có `proxies.view`.
- [x] Sửa mà để trống mật khẩu thì mật khẩu cũ giữ nguyên.

**Verification:** `uv run pytest tests/integration/proxies/test_edit.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/modules/proxies/routes.py`, `app/modules/proxies/templates/proxies/_panel.html`,
`app/modules/proxies/templates/proxies/_password.html`, `app/modules/proxies/templates/proxies/_table.html`,
`tests/integration/proxies/test_edit.py`

**Scope:** M

### Task 7: Panel nhập hàng loạt

**Mô tả:** Panel có ô dán văn bản và chọn loại mặc định. Kết quả hiện ngay trong panel: số dòng thêm, số dòng trùng, danh sách
dòng lỗi (số dòng + lý do). Bảng tự làm mới.

**Acceptance criteria:**

- [x] 6 dòng (4 định dạng, 1 trùng, 1 sai) → thêm 4, trùng 1, lỗi 1 kèm số dòng.
- [x] Hơn 5.000 dòng → báo lỗi, không thêm gì.
- [x] Mật khẩu từ dòng nhập được mã hóa như khi thêm tay.

**Verification:** `uv run pytest tests/integration/proxies/test_import.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/proxies/routes.py`, `app/modules/proxies/templates/proxies/_import_panel.html`,
`app/modules/proxies/templates/proxies/_import_result.html`, `tests/integration/proxies/test_import.py`

**Scope:** S

### Task 8: Chọn nhiều dòng để xóa

**Mô tả:** Checkbox mỗi dòng và checkbox "chọn tất cả trên trang"; nút "Xóa đã chọn" qua hộp xác nhận. Proxy đang được dùng thì
được bỏ qua và báo lại.

**Acceptance criteria:**

- [x] Chọn 3 dòng rồi xóa → còn lại đúng các dòng khác; toast nêu số đã xóa.
- [x] Có dòng đang được dùng → dòng đó còn lại, toast nêu số bị bỏ qua.
- [x] Không chọn gì → nút không gửi request (hoặc server trả lỗi rõ ràng).

**Verification:** `uv run pytest tests/integration/proxies/test_bulk_delete.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/proxies/routes.py`, `app/modules/proxies/templates/proxies/_table.html`,
`app/modules/proxies/templates/proxies/proxies.html`, `app/web/static/js/app.js`,
`tests/integration/proxies/test_bulk_delete.py`

**Scope:** S

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%.

---

## Phase 3: Kiểm tra trên giao diện

### Task 9: Nút "Kiểm tra" một dòng

**Mô tả:** `POST /proxies/{id}/check` (`proxies.manage`): chạy `checker.check`, lưu kết quả qua `run_in_threadpool`, trả lại
đúng dòng đó để htmx thay vào bảng.

**Acceptance criteria:**

- [x] Qua proxy HTTP tạm → dòng hiện "Hoạt động", IP ra, độ trễ.
- [x] Proxy hỏng → dòng hiện "Lỗi", rê chuột thấy lý do.
- [x] Người chỉ có `proxies.view` → 403.

**Verification:** `uv run pytest tests/integration/proxies/test_check_one.py`, gate xanh.

**Dependencies:** Task 3, Task 6

**Files:** `app/modules/proxies/routes.py`, `app/modules/proxies/service.py`,
`app/modules/proxies/templates/proxies/_row.html`, `tests/integration/proxies/test_check_one.py`

**Scope:** S

### Task 10: Kiểm tra hàng loạt chạy nền

**Mô tả:**

- `POST /proxies/check` nhận danh sách id đã chọn hoặc `all=1` theo bộ lọc hiện tại, rồi tạo lượt chạy nền.
- `GET /proxies/check/status` trả thanh tiến độ; htmx hỏi lại mỗi 2 giây; xong thì phát `proxiesChanged` và dừng hỏi.
- Mỗi lúc chỉ một lượt; giới hạn số proxy chạy cùng lúc theo `SC_PROXY_CHECK_CONCURRENCY`.

**Acceptance criteria:**

- [ ] 50 proxy tạm: số proxy chạy cùng lúc không vượt giới hạn; xong thì tiến độ báo 50/50.
- [ ] Bấm lần hai khi đang chạy → 409 kèm toast "Đang có lượt kiểm tra".
- [ ] "Kiểm tra tất cả" kèm bộ lọc "Lỗi" chỉ kiểm tra proxy lỗi.

**Verification:** `uv run pytest tests/integration/proxies/test_check_run.py tests/unit/proxies/test_run.py`, gate xanh.

**Dependencies:** Task 9

**Files:** `app/modules/proxies/checker.py`, `app/modules/proxies/routes.py`,
`app/modules/proxies/templates/proxies/_progress.html`, `app/modules/proxies/templates/proxies/proxies.html`,
`tests/integration/proxies/test_check_run.py`, `tests/unit/proxies/test_run.py`

**Scope:** M

### Checkpoint 3

- [ ] Gate xanh; test Linux xanh.

---

## Phase 4: Hoàn tất

### Task 11: e2e proxies, README, đưa lên bench, chuẩn bị PR

**Mô tả:**

- e2e:
  - thêm proxy socks5 có mật khẩu, kiểm tra mật khẩu không hiện ở bảng, "Hiện mật khẩu" ra đúng;
  - nhập hàng loạt 6 dòng;
  - kiểm tra proxy hỏng `127.0.0.1:1` ra "Lỗi";
  - kiểm tra hàng loạt có thanh tiến độ;
  - chọn nhiều dòng để xóa;
  - dọn proxy e2e khi xong.
- README: mục Proxy.
- Bench theo rule một bench:
  1. Lấy khóa bench.
  2. Merge `--no-ff feat/proxies` vào `main` local.
  3. Dựng lại bench.
  4. Chạy toàn bộ e2e hai lần.
  5. Chụp `/proxies` để soát giao diện.
  6. Báo bạn, rồi trả khóa.

**Acceptance criteria:**

- [ ] e2e (core + identity + proxies) xanh hai lần liên tiếp trên bench.
- [ ] Đủ 8 tiêu chí trong `SPEC-proxies.md`.

**Verification:** e2e xanh; bạn đã soát http://localhost:8000/proxies.

**Dependencies:** Task 1–10

**Files:** `e2e/test_proxies.py`, `README.md`

**Scope:** M

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/proxies` và mở PR (nhánh đích `feat/identity`) khi bạn bảo.
