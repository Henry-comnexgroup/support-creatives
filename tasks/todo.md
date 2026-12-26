# Todo: profiles (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-profiles.md`. Worktree `D:\support-creatives-profiles`, nhánh `feat/profiles`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test-profiles . && docker run --rm --shm-size=1g --network none support-creatives:test-profiles`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Dữ liệu và lõi

### Task 1: Model, migration `0006_profiles`, quyền, đăng ký module

**Mô tả:**

- Package `app/modules/profiles` với `register(app)`, thêm vào `MODULES` sau `gmail_accounts`.
- Quyền `profiles.view`, `profiles.manage`, mặc định cho `member`.
- Model `Profile` và `ProfileGmailAccount` theo mục Dữ liệu của spec; migration `0006_profiles` (sinh tự động rồi soát lại,
  `revision = "0006"`, `down_revision = "0005"`).
- Menu "Profile" (`app-window`, nhóm chính, `order=10`, cần `profiles.view`).
- Đăng ký hàm đếm với `proxies.service.register_usage_counter` và `gmail_accounts.service.register_usage_counter`.

**Acceptance criteria:**

- [x] `upgrade`/`downgrade` sạch; test "model khớp migration" xanh.
- [x] Trùng `name_key` hoặc `data_key` → `IntegrityError`; một Gmail gán cho hai profile → `IntegrityError`.
- [x] Xóa profile → các dòng `profile_gmail_accounts` mất theo (`CASCADE`); xóa proxy hoặc Gmail đang gán bằng SQL → bị chặn
      (`RESTRICT`).
- [x] Sau khi khởi động, nhóm `member` có `profiles.view` và `profiles.manage`.
- [x] `proxies.service.usage_count` và `gmail_accounts.service.usage_count` đếm đúng số profile đang dùng.

**Verification:** `uv run pytest tests/integration/profiles/test_models.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/__init__.py`, `app/modules/profiles/{__init__,permissions,models}.py`, `app/models.py`,
`migrations/versions/0006_profiles.py`, `tests/integration/profiles/{__init__,conftest,test_models}.py`,
`tests/unit/profiles/__init__.py`

**Scope:** M

### Task 2: `fingerprint.py` và `storage.py`

**Mô tả:**

- `fingerprint.generate(os, generator=None)`: mặc định gọi Camoucat với `Screen(max_width=1920, max_height=1080)`; `os` thuộc
  `windows`/`macos`/`linux`.
- `pack`/`unpack` (JSON + zlib mức 9); `summarize` trả user agent, nền tảng, màn hình, số nhân, GPU; thiếu khóa nào thì để
  trống, không lỗi.
- Fingerprint mẫu cắt gọn trong `tests/fixtures/profiles/fingerprint-windows.json`.
- `storage.new_key()`, `storage.data_dir(root, key)`, `storage.ensure(...)`, `storage.remove(...)`.

**Acceptance criteria:**

- [x] `unpack(pack(fp)) == fp`; kết quả nén của fingerprint thật nhỏ hơn 60 KB.
- [x] `summarize` của mẫu ra đúng "Windows", màn hình, số nhân, GPU.
- [x] Hàm sinh thật: màn hình ≤ 1920×1080; `os="macos"` cho user agent macOS (một test, đánh dấu chậm vừa phải, chạy trên
      Windows và Linux).
- [x] `data_dir` từ chối `..`, `/`, chữ hoa, độ dài sai; đường dẫn luôn nằm trong `<root>/profiles`.
- [x] `remove` thư mục không có thì không lỗi; không bao giờ xóa ngoài `<root>/profiles` (test bằng thư mục tạm).

**Verification:** `uv run pytest tests/unit/profiles`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/profiles/fingerprint.py`, `app/modules/profiles/storage.py`,
`tests/unit/profiles/test_fingerprint.py`, `tests/unit/profiles/test_storage.py`,
`tests/fixtures/profiles/fingerprint-windows.json`

**Scope:** M

### Task 3: Service phần 1

**Mô tả:**

- `ProfileForm` (`name`, `os`, `proxy_id`, `gmail_ids`, `notes`), `ProfileFormError` (lỗi theo ô), `ProfileActionError`.
- `create_profile(db, settings, actor, form, generator=None)`:
  - kiểm tra tên, OS, proxy có thật, Gmail có thật và chưa thuộc profile khác;
  - sinh fingerprint, tóm tắt, `data_key`;
  - tạo thư mục sau khi commit.
- `update_profile(...)`: không đổi OS hay fingerprint; thay danh sách Gmail.
- `delete_profile`, `delete_many` (bỏ qua dòng bị guard chặn, trả số đã xóa và số bỏ qua).
- `gmail_accounts.service.GmailFilter.exclude_ids`.
- `ProfileFilter(q, os, proxy)` với `list_profiles` (kèm proxy và Gmail của từng dòng, lấy qua service của module đó),
  `filtered_ids`.

**Acceptance criteria:**

- [x] Thêm hợp lệ: có fingerprint, tóm tắt, thư mục; người tạo đúng.
- [x] Tên trùng (khác hoa thường), tên rỗng, tên quá 100 ký tự, ghi chú quá 500 ký tự, OS lạ, proxy không có → lỗi theo
      đúng ô, không ghi gì.
- [x] Gmail đã thuộc profile khác → lỗi ở ô Gmail nêu email đó; sửa profile giữ Gmail của chính nó thì không lỗi.
- [x] Sửa không đổi fingerprint.
- [x] Xóa → thư mục mất, Gmail và proxy được giải phóng (`usage_count` về 0).
- [x] Tìm không dấu theo tên, ghi chú, email Gmail, host proxy; lọc OS, "Có proxy", "Chưa có proxy", "Proxy lỗi"; phân trang.
- [x] `exclude_ids` của Gmail có test riêng ở `tests/integration/gmail_accounts`.

**Verification:** `uv run pytest tests/integration/profiles/test_service.py tests/integration/gmail_accounts`, gate xanh.

**Dependencies:** Task 1, Task 2

**Files:** `app/modules/profiles/service.py`, `app/modules/gmail_accounts/service.py`,
`tests/integration/profiles/test_service.py`, `tests/integration/gmail_accounts/test_service.py`

**Scope:** M

### Task 4: Service phần 2

**Mô tả:**

- `clone_profile(db, settings, actor, profile, generator=None)`: tên "(bản sao)", "(bản sao 2)"...; cùng OS, proxy, ghi chú;
  fingerprint và `data_key` mới; không Gmail.
- `regenerate_fingerprint(db, actor, profile, os, generator=None)`: bị guard chặn thì báo lý do; giữ thư mục.
- `register_delete_guard(fn) -> unregister`, `blocked_reason(profile_id)`.
- `LaunchSpec` + `launch_spec(db, cipher, settings, profile)`; `mark_opened(db, profile_id)`.
- `RowExtension` + `register_row_extension(ext) -> unregister`, `row_extensions()`.

**Acceptance criteria:**

- [x] Nhân bản hai lần ra "(bản sao)" và "(bản sao 2)"; fingerprint và `data_key` khác bản gốc; không có Gmail.
- [x] Tạo lại fingerprint: fingerprint, tóm tắt, `fingerprint_created_at` đổi; `data_key` và thư mục giữ nguyên; đổi được OS.
- [x] Guard trả lý do → xóa, xóa nhiều, tạo lại đều không làm gì và báo lý do.
- [x] `launch_spec` trả fingerprint bằng đúng bản trong database, proxy dạng Playwright (có mật khẩu đã giải mã), thư mục đã
      tồn tại; profile không proxy → `proxy=None`.
- [x] `mark_opened` ghi `last_opened_at`.

**Verification:** `uv run pytest tests/integration/profiles/test_service_more.py`, gate xanh.

**Dependencies:** Task 3

**Files:** `app/modules/profiles/service.py`, `tests/integration/profiles/test_service_more.py`

**Scope:** M

### Checkpoint 1

- [x] Gate xanh; test Linux xanh (thêm `tests/linux/test_profiles_fingerprint.py`: sinh fingerprint thật trong image).

---

## Phase 2: Màn hình

### Task 5: `/profiles`: bảng, tìm, lọc, phân trang, menu, trang chủ

**Mô tả:**

- Bảng theo spec (tên + ghi chú, fingerprint tóm tắt, proxy + pill, Gmail + "+N", mở gần nhất, thao tác).
- Tìm, lọc OS và proxy; 50 dòng mỗi trang; HTMX thay riêng phần bảng.
- `_row.html` `include` các template của `row_extensions()`.
- Trang chủ chuyển sang `/profiles` khi có `profiles.view`; câu chữ mới cho người không có quyền đó.

**Acceptance criteria:**

- [x] Tìm không dấu ra profile có tên có dấu; lọc "Chưa có proxy" chỉ ra profile không có proxy.
- [x] Rê chuột ô fingerprint thấy user agent; ô Gmail thấy đủ danh sách.
- [x] Không có `profiles.view` → không thấy menu, 403; chỉ có view → không có nút ghi.
- [x] Một `RowExtension` thử (đăng ký trong test) hiện thêm cột và nội dung trong mỗi dòng.
- [x] `/` chuyển sang `/profiles` với `member`; admin cũng vậy.
- [x] Các test cũ đang giả định `/` là trang chủ được sửa cho đúng chỗ chuyển hướng mới, không đổi ý nghĩa của test:
  - `tests/integration/test_layout.py` (chữ "Chưa có module nào": kiểm bằng người không có `profiles.view`);
  - `tests/integration/identity/test_flow.py` (đổi mật khẩu xong về `/` thì giờ tới `/profiles`);
  - `e2e/test_core_shell.py` (khung giao diện, phông, chữ trang chủ: khung kiểm ở `/profiles`);
  - `e2e/test_identity.py` (dòng `to_have_url(f"{base_url}/")` sau khi đổi mật khẩu).

**Verification:** `uv run pytest tests/integration/profiles/test_list.py tests/integration/test_layout.py
tests/integration/identity/test_flow.py`, gate xanh. Hai file e2e sửa ở đây được chạy ở Task 8.

**Dependencies:** Task 4

**Files:** `app/modules/profiles/routes.py`, `app/modules/profiles/templates/profiles/{profiles,_table,_row}.html`,
`app/web/routes.py`, `app/web/templates/home.html`, `tests/integration/profiles/test_list.py`,
`tests/integration/test_layout.py`, `tests/integration/identity/test_flow.py`, `e2e/test_core_shell.py`,
`e2e/test_identity.py`

**Scope:** M

### Task 6: Panel thêm/sửa

**Mô tả:**

- Panel thêm: tên, OS, ô chọn proxy, ô chọn Gmail, ghi chú.
- `GET /profiles/_proxy-options?q=` (tối đa 20, tìm theo tên, host, IP ra, quốc gia; có "Không dùng proxy").
- `GET /profiles/_gmail-options?q=&selected=` (tối đa 20, chỉ Gmail còn trống hoặc của profile đang sửa).
- Panel sửa: OS chỉ đọc, khối Fingerprint chỉ đọc, dòng nhắc khi profile đang mở (qua `blocked_reason`).
- Lỗi xác thực trả 422, hiện dưới ô, giữ giá trị đã gõ và Gmail đã chọn.

**Acceptance criteria:**

- [x] Thêm profile có proxy và 2 Gmail → bảng hiện dòng mới.
- [x] Ô chọn Gmail không hiện Gmail của profile khác; POST thẳng id của Gmail đó → 422 kèm lỗi.
- [x] Ô chọn proxy tìm được theo IP ra; chọn "Không dùng proxy" → profile không có proxy.
- [x] Panel sửa hiện user agent, màn hình, số nhân, GPU.
- [x] Chỉ có `profiles.view` → 403 ở thêm, sửa và hai route tìm.

**Verification:** `uv run pytest tests/integration/profiles/test_edit.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/modules/profiles/routes.py`,
`app/modules/profiles/templates/profiles/{_panel,_proxy_options,_gmail_options}.html`, `app/web/static/js/app.js` (chọn
bằng bàn phím, nếu cần), `tests/integration/profiles/test_edit.py`

**Scope:** L (gần giới hạn; nếu quá 5 file thì tách ô chọn Gmail thành task 6b)

### Task 7: Tạo lại fingerprint, nhân bản, xóa

**Mô tả:**

- Hộp xác nhận "Tạo lại fingerprint" (chọn lại OS), "Nhân bản" (nêu cái gì được chép), "Xóa" (nêu cookie và đăng nhập mất).
- Chọn nhiều dòng: "Xóa đã chọn", báo số đã xóa và số bỏ qua.
- Guard chặn thì toast báo lý do.

**Acceptance criteria:**

- [x] Tạo lại → khối fingerprint trong panel đổi; bảng làm mới.
- [x] Nhân bản → bảng có "(bản sao)", panel sửa của bản sao mở ra.
- [x] Xóa một và xóa nhiều → dòng mất, thư mục mất; guard thử (đăng ký trong test) chặn được cả hai.
- [x] Chỉ có `profiles.view` → 403 ở cả ba.

**Verification:** `uv run pytest tests/integration/profiles/test_actions.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/profiles/routes.py`, `app/modules/profiles/templates/profiles/{_confirm,_row,profiles}.html`,
`tests/integration/profiles/test_actions.py`

**Scope:** M

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%; test Linux xanh.

---

## Phase 3: Hoàn tất

### Task 8: e2e profiles, README, bench

**Mô tả:**

- `e2e/test_profiles.py`:
  - tạo proxy và 2 Gmail e2e;
  - thêm profile gán chúng, thấy trong bảng;
  - mở panel sửa thấy fingerprint; tạo lại thấy đổi;
  - nhân bản; xóa;
  - dọn mọi dữ liệu e2e (profile, proxy, Gmail).
- README: mục Profile (fingerprint cố định, giới hạn màn hình, thư mục dữ liệu, nhân bản, xóa).
- Bench theo rule một bench:
  1. lấy khóa;
  2. merge `--no-ff feat/profiles` vào `main` local;
  3. dựng lại bench (migration `0006`);
  4. chạy toàn bộ e2e hai lần;
  5. chụp `/profiles` và các panel;
  6. trả khóa.

**Acceptance criteria:**

- [x] e2e (core + identity + proxies + gmail + xpaths + profiles) xanh hai lần liên tiếp trên bench: 28 passed ở cả hai lần,
  trừ `test_proxies.py::test_import_reports_each_line` (lỗi do commit `0eb85f7` "nhận diện loại proxy" của nhánh proxies, không
  thuộc profiles; xem báo cáo).
  - Gồm các sửa e2e ở Task 5 (`test_core_shell`, `test_identity`).
- [x] Đủ 9 tiêu chí trong `SPEC-profiles.md` (tiêu chí 3 "xóa proxy/Gmail đang dùng bị chặn" kiểm ở test tích hợp, chưa có e2e).

**Verification:** e2e xanh; bạn soát http://localhost:8000/profiles.

**Dependencies:** Task 1–7

**Files:** `e2e/test_profiles.py`, `README.md`, `CAPABILITY-MAP.md` (trạng thái)

**Scope:** M

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/profiles` và mở PR (nhánh đích `feat/xpaths`) khi bạn bảo.
