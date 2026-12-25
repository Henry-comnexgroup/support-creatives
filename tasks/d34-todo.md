# Todo: sửa đổi D34 — thêm Gmail là xong (support-creatives)

Plan: `tasks/d34-plan.md`. Spec: `SPEC-amend-d34.md` (đã duyệt 2026-12-25). Worktree `xu-ly-gmail-voi-profile-proxy`, nhánh
`vu-diep/xu-ly-gmail-voi-profile-proxy` (cắt từ `origin/main` `26039a6`).

Lệnh dùng chung:

- **Gate** (trước mỗi commit): `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
  (gồm cả `tests/browser`, Chromium đã cài trên máy)
- **Test riêng một phần:** `uv run pytest tests/unit/profiles tests/integration/gmail_accounts tests/integration/profiles -q`
- **Test trình duyệt riêng:** `uv run pytest tests/browser -m browser`
- **Test Linux:** `docker build --target test -t support-creatives:test-d34 . && docker run --rm --shm-size=1g --network none support-creatives:test-d34`
  (không cổng công khai; kiểm ổ D còn chỗ trước khi build)
- **Commit:** mỗi task một commit, gate xanh trước; tick ô trong plan và todo cùng commit.

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit.

---

## Phase 1: Gmail đã có → profile + proxy bằng một nút

### Task 1: `autosetup`: chọn proxy, tên profile, tạo profile cho nhiều Gmail

**Mô tả:** File mới `app/modules/profiles/autosetup.py`:

- `Candidate(proxy_id, users, latency_ms, country_code)`;
- `pick_proxies(candidates, count) -> list[int | None]`: bỏ VN, sắp theo (số profile dùng + số lần đã gắn trong lượt, độ trễ
  (trống xếp cuối), `id`), chia đều;
- `load_candidates(db)`: `proxies.service.alive_proxies(db)` (hàm mới: trạng thái `ok`) + đếm `Profile.proxy_id` theo nhóm;
- `free_name(db, email)`;
- `create_for_gmails(db, settings, actor, gmail_ids, generator) -> SetupResult`: bỏ Gmail đã có profile (`taken_gmail_ids`), mỗi
  Gmail một `create_profile` (tên `free_name`, Windows, ghi chú "Tạo tự động khi thêm Gmail"), proxy theo `pick_proxies`; một
  Gmail lỗi thì ghi lý do rồi đi tiếp. `SetupResult` có: đã tạo, bỏ qua (đã có profile), không proxy, lỗi.

**Acceptance criteria:**

- [x] `pick_proxies` đúng các ca ở Testing Strategy của spec (chỉ `ok`, bỏ VN, thứ tự, 5 Gmail / 2 proxy → 3/2, kho rỗng → `None`).
- [x] `free_name`: bằng email; trùng → ` (2)`, ` (3)`; email 120 ký tự → tên ≤ 100 ký tự kể cả hậu tố.
- [x] `create_for_gmails` với 3 Gmail (1 đã có profile), 2 proxy sống, 1 proxy lỗi, 1 proxy VN → 2 profile, mỗi profile 1 Gmail,
      proxy khác nhau, không dùng proxy lỗi hay VN; thư mục dữ liệu được tạo.

**Verification:** `uv run pytest tests/unit/profiles/test_autosetup.py tests/integration/profiles/test_autosetup.py -q`; gate xanh.

**Phụ thuộc:** không.

**Files:** `app/modules/profiles/autosetup.py` (mới), `app/modules/proxies/service.py` (`alive_proxies`),
`tests/unit/profiles/test_autosetup.py` (mới), `tests/integration/profiles/test_autosetup.py` (mới).

**Cỡ:** M.

---

### Task 2: `gmail-accounts`: chỗ gắn cột và thanh chọn nhiều; test ranh giới

**Mô tả:** Trong `gmail_accounts/service.py`: `RowInfo` (dữ liệu cho ô, `delete_confirm: str | None` để Task 13 dùng),
`AccountExtension` với các trường `view_permission`, `manage_permission`, `header`, `cell_template`, `bulk_template`, `rows`
(các trường còn lại thêm ở task sau, có giá trị mặc định để phần gắn cũ không vỡ), `register_extension()`, `extensions()`.
`list_context` gọi `rows(db, ids_trên_trang)` một lần mỗi phần gắn, chỉ khi người gọi có `view_permission`. `_table.html` thêm cột
(header + `colspan` của dòng trống tính theo số cột), `_row.html` render `cell_template` với `a` và `info`; `gmail.html` render
`bulk_template` khi có `manage_permission`.

**Acceptance criteria:**

- [x] Phần gắn giả trong test: người có quyền xem thấy cột với dữ liệu từ `rows`; người không có quyền không thấy cột, `rows`
      không bị gọi.
- [x] `rows` được gọi đúng một lần mỗi trang (không theo từng dòng).
- [x] Test ranh giới: không file nào trong `app/modules/gmail_accounts/` import `app.modules.profiles`.

**Verification:** `uv run pytest tests/integration/gmail_accounts tests/unit/test_module_boundaries.py -q`; gate xanh.

**Phụ thuộc:** không.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/{_table,_row,gmail}.html`, `tests/integration/gmail_accounts/test_extension.py` (mới),
`tests/unit/test_module_boundaries.py` (mới).

**Cỡ:** M.

---

### Task 3: `profiles`: cột Profile, "Tạo profile", "Tạo profile đã chọn"

**Mô tả:** `app/modules/profiles/gmail_extension.py` dựng `AccountExtension` của profiles (`profiles.view` / `profiles.manage`,
header "Profile") và đăng ký trong `profiles.register()` (gỡ đăng ký qua `app.state.shutdown_hooks`). `rows()` trả mỗi Gmail: tên
profile, proxy (tên hoặc `host:cổng`, nước), số Gmail của profile. Ô: tên profile + proxy, "(chung N Gmail)" khi N > 1; Gmail chưa
có profile thì nút "Tạo profile". Route mới `POST /profiles/from-gmail` (`profiles.manage`, CSRF, `ids`) gọi `create_for_gmails`
(trạng thái đã lưu ở task này; Task 6 thêm kiểm sống cho một dòng), trả toast và `gmailChanged`. Nút thanh chọn nhiều "Tạo profile
đã chọn" gửi `ids` đã chọn tới cùng route.

**Acceptance criteria:**

- [x] `/gmail` có cột Profile hiện đúng tên profile, proxy, "(chung 2 Gmail)"; người không có `profiles.view` không thấy cột.
- [x] "Tạo profile" cho Gmail chưa có → profile + proxy sống; "Tạo profile đã chọn" với 3 Gmail (1 đã có) → tạo 2, toast "bỏ qua 1".
- [x] Không có `profiles.manage` → 403 ở `/profiles/from-gmail`, không có nút; thiếu CSRF → 403; không có proxy sống → profile
      không proxy, toast có câu cảnh báo của giả định 5.

**Verification:** `uv run pytest tests/integration/profiles/test_from_gmail.py -q`; gate xanh.

**Phụ thuộc:** Task 1, Task 2.

**Files:** `app/modules/profiles/gmail_extension.py` (mới), `app/modules/profiles/__init__.py`, `app/modules/profiles/routes.py`,
`app/modules/profiles/templates/profiles/{_gmail_cell,_gmail_bulk}.html` (mới), `tests/integration/profiles/test_from_gmail.py` (mới).

**Cỡ:** M.

---

### Task 4: `profiles`: "Gắn proxy" cho profile chưa có proxy

**Mô tả:** Ô Profile có nút "Gắn proxy" khi profile chưa có proxy. Route mới `POST /profiles/{id}/auto-proxy` (`profiles.manage`,
CSRF): chọn theo `pick_proxies` (một ứng viên, trạng thái đã lưu ở task này), gán `proxy_id` qua `update_profile` (giữ tên, ghi
chú, Gmail). Profile đã có proxy → 409 "Profile này đã có proxy". Không có proxy sống → 409 kèm câu cảnh báo.

**Acceptance criteria:**

- [x] Profile chưa có proxy → bấm "Gắn proxy" → có proxy sống ít người dùng nhất; ô hiện proxy mới.
- [x] Profile đã có proxy → 409, không đổi; không có proxy sống → 409, không đổi; không có `profiles.manage` → 403.

**Verification:** `uv run pytest tests/integration/profiles/test_from_gmail.py -q`; gate xanh.

**Phụ thuộc:** Task 3.

**Files:** `app/modules/profiles/routes.py`, `app/modules/profiles/autosetup.py`, `app/modules/profiles/templates/profiles/_gmail_cell.html`,
`tests/integration/profiles/test_from_gmail.py`.

**Cỡ:** S.

---

### Task 5: Lọc "Profile: Có / Chưa có" ở bảng Gmail

**Mô tả:** `AccountExtension.held_ids(db) -> frozenset[int]`; `GmailFilter` thêm `profile` ("has" / "none") và `include_ids`;
route đổi `profile` thành `include_ids`/`exclude_ids` qua `held_ids` khi người gọi có `view_permission` (không có thì bỏ qua tham
số). `gmail.html` thêm ô chọn "Profile" khi có phần gắn. Phân trang và "chọn tất cả trên trang" giữ tham số lọc.

**Acceptance criteria:**

- [x] `?profile=has` chỉ ra Gmail có profile, `?profile=none` chỉ ra Gmail chưa có; kết hợp được với `q`, `status`, `totp`.
- [x] Người không có `profiles.view` không thấy ô lọc; gửi `profile=has` thì danh sách không bị lọc.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_extension.py tests/integration/profiles/test_from_gmail.py -q`; gate xanh.

**Phụ thuộc:** Task 3.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/gmail.html`, `app/modules/profiles/gmail_extension.py`, test.

**Cỡ:** S.

---

## Checkpoint 1: sau Task 1–5

- [x] Gate xanh.
- [x] Gmail chưa có profile: bấm "Tạo profile" → có profile tên = email, proxy sống; lọc "Chưa có" không còn Gmail đó.
- [x] Báo người dùng tiến độ (chưa merge vào bench: theo quy tắc một bench chỉ merge khi mọi task xong).

---

## Phase 2: thêm Gmail là xong

### Task 6: Kiểm sống 3 proxy đầu cho việc trên một Gmail

**Mô tả:** `async def pick_live(state, candidates) -> int | None` trong `autosetup`: 3 ứng viên đầu theo `pick_proxies`, kiểm cùng
lúc bằng `proxies.checker.check` (URL qua `proxies.service.proxy_url`), `apply_check_result` cho cả 3 trong threadpool, trả
ứng viên đứng đầu mà sống. Dùng cho "Tạo profile" **một dòng** (`ids` có 1 phần tử) và "Gắn proxy"; hai route thành `async def`,
database qua `run_in_threadpool`. "Tạo profile đã chọn" (nhiều dòng) vẫn dùng trạng thái đã lưu. Nút có `hx-disabled-elt="this"`.

**Acceptance criteria:**

- [x] Ứng viên đầu chết (cổng đóng), ứng viên hai sống → gắn ứng viên hai; ứng viên đầu thành "Lỗi" với `last_error`.
- [x] Cả 3 chết → profile không proxy, cảnh báo; ứng viên thứ 4 không bị kiểm.
- [x] Thời gian chờ ≤ một `proxy_check_timeout` (test với timeout 1 giây và 3 proxy treo: xong dưới 2,5 giây).

**Verification:** `uv run pytest tests/integration/profiles/test_pick_live.py -q` (máy chủ thử ở `tests/support/proxies.py`,
fixture `checking`); gate xanh.

**Phụ thuộc:** Task 4.

**Files:** `app/modules/profiles/autosetup.py`, `app/modules/profiles/routes.py`, `app/modules/profiles/templates/profiles/_gmail_cell.html`,
`tests/integration/profiles/test_pick_live.py` (mới), `tests/integration/profiles/conftest.py` (fixture máy chủ thử nếu cần).

**Cỡ:** M.

---

### Task 7: `gmail-accounts`: chỗ gắn của form thêm, route thêm thành async

**Mô tả:** `AccountExtension` thêm `form_template`, `prepare(ctx, form_data) -> Awaitable[Any]` (ném `ExtFormError(errors)`),
`after_create(ctx, account, prepared) -> Awaitable[list[str]]`. `ExtContext` gồm `state` (app.state), `actor`, `permissions`.
Service thêm `validate_new(db, cipher, form)` (chạy `_clean`, không lưu). `POST /gmail` thành `async def` theo thứ tự ở plan:
đọc form → `validate_new` → `prepare` → gộp lỗi (422, chưa lưu gì, không trả lại bí mật) → `create_account` → `after_create` →
toast gộp ghi chú. `GET /gmail/new` render `form_template` khi người gọi có `manage_permission`; panel trả lại `ext_values`,
`ext_errors` khi 422.

**Acceptance criteria:**

- [x] Phần gắn giả: `prepare` ném lỗi → 422, lỗi hiện dưới ô của phần gắn, không có Gmail; Gmail sai email và phần gắn sai cùng lúc
      → cả hai lỗi cùng hiện.
- [x] `after_create` trả ghi chú → toast "Đã thêm tài khoản a@… · <ghi chú>"; `after_create` ném lỗi → Gmail vẫn còn, toast cảnh báo.
- [x] Người không có `manage_permission` → panel không có phần gắn, `prepare`/`after_create` không bị gọi.
- [x] Mọi test cũ của form Gmail xanh không sửa kỳ vọng.

**Verification:** `uv run pytest tests/integration/gmail_accounts -q`; gate xanh.

**Phụ thuộc:** Task 2.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/_panel.html`, `tests/integration/gmail_accounts/test_extension.py`.

**Cỡ:** M.

---

### Task 8: `profiles`: phần "Profile và proxy" (Tự chọn, Chọn trong kho, Không gắn)

**Mô tả:** `profiles/templates/profiles/_gmail_setup.html`: ô "Tạo profile riêng cho Gmail này" (mặc định bật), radio
`proxy_mode` `auto` (mặc định) | `pick` | `none`, bộ chọn proxy có sẵn (`data-picker="proxy"`, ô ẩn `proxy_id`). `prepare`: kiểm
`proxy_mode`, `proxy_id` còn trong kho khi `pick` (không có → lỗi dưới ô "Chọn một proxy trong kho"). `after_create`: tắt ô → không
làm gì; `auto` → `pick_live`; `pick` → proxy đã chọn (dù "Lỗi"); `none` → không proxy; tạo profile như Task 1; ghi chú toast
"profile “…” · proxy US 203.0.113.5" hoặc cảnh báo. `app.js`: tắt ô thì khóa các ô (`disabled`); chọn radio thì hiện ô của nó.

**Acceptance criteria:**

- [x] Ba lựa chọn tạo đúng profile như Testing Strategy (form thêm) của spec; tắt ô → chỉ có Gmail.
- [x] Tạo profile lỗi (generator giả ném lỗi) → Gmail còn, toast "chưa tạo được profile", bảng có nút "Tạo profile".
- [x] Browser: tắt ô thì radio và bộ chọn bị khóa; chọn "Chọn trong kho" hiện bộ chọn, tìm và chọn được một proxy.

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_setup.py -q`; `uv run pytest tests/browser/test_gmail_setup.py -m browser`; gate xanh.

**Phụ thuộc:** Task 6, Task 7.

**Files:** `app/modules/profiles/gmail_extension.py`, `app/modules/profiles/templates/profiles/_gmail_setup.html` (mới),
`app/web/static/js/app.js`, `tests/integration/profiles/test_gmail_setup.py` (mới), `tests/browser/test_gmail_setup.py` (mới).

**Cỡ:** M.

---

### Task 9: Lựa chọn "Dán proxy mới"

**Mô tả:** Radio `paste` + ô `proxy_line`, chỉ hiện khi có `proxies.manage`; gửi `paste` mà không có quyền → 403. `proxies.service`
thêm `find_existing(db, host, port, username, scheme | None)`. `prepare`: `parse_line(line, AUTO)` (sai → lỗi dưới ô, câu của trang
Proxy); có sẵn → dùng; chưa có và loại `auto` → `detect_scheme` (không ra → lỗi dưới ô); chưa có và có loại → để `after_create`
lưu và kiểm. `after_create`: lưu proxy mới (`create_proxy` + `apply_check_result`), gắn dù kiểm lỗi, ghi chú "Proxy … đang lỗi: …".

**Acceptance criteria:**

- [x] Dán `127.0.0.1:<cổng proxy thử>` (không loại) → dò ra `http`, kho thêm 1 dòng, profile dùng nó; dán lại → không thêm dòng.
- [x] Dán `socks5://u:p@127.0.0.1:<cổng đóng>` → kho thêm proxy "Lỗi", profile vẫn dùng nó, toast có câu cảnh báo.
- [x] Dán dòng sai định dạng, hoặc dòng không loại mà dò không ra → 422, lý do dưới ô, không có Gmail, không có proxy mới.
- [x] Không có `proxies.manage` → không có lựa chọn; gửi lên → 403.

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_setup.py -q`; gate xanh.

**Phụ thuộc:** Task 8.

**Files:** `app/modules/proxies/service.py`, `app/modules/profiles/gmail_extension.py`,
`app/modules/profiles/templates/profiles/_gmail_setup.html`, `tests/integration/profiles/test_gmail_setup.py`.

**Cỡ:** M.

---

### Task 10: Thu gọn ô phụ vào "Thông tin khác"

**Mô tả:** Ở `_panel.html`, chỉ khi **thêm**: Email khôi phục, SĐT khôi phục, Khóa 2FA, Mã dự phòng, Trạng thái, Ghi chú nằm trong
`<details class="more">` "Thông tin khác"; có `open` khi một ô trong đó có lỗi. Form sửa không đổi. CSS nếu cần.

**Acceptance criteria:**

- [x] `/gmail/new`: các ô phụ nằm trong `details` đóng; email + mật khẩu (+ phần profile) ở ngoài.
- [x] Gửi SĐT sai → 422, `details` có `open`, lỗi hiện dưới ô; form sửa không có `details`.
- [x] Browser: mở "Thông tin khác", nhập khóa 2FA, thêm → Gmail có 2FA.

**Verification:** `uv run pytest tests/integration/gmail_accounts tests/browser/test_gmail_setup.py -q`; gate xanh.

**Phụ thuộc:** Task 7 (cùng sửa `_panel.html`).

**Files:** `app/modules/gmail_accounts/templates/gmail/_panel.html`, `app/web/static/css/app.css`,
`tests/integration/gmail_accounts/test_edit.py`, `tests/browser/test_gmail_setup.py`.

**Cỡ:** S.

---

## Checkpoint 2: sau Task 6–10

- [x] Gate xanh; test trình duyệt của form xanh.
- [x] Chỉ gõ email + mật khẩu → Gmail + profile + proxy sống (Success Criteria 1); dán proxy (Success Criteria 2); không có proxy
      sống (Success Criteria 3).

---

## Phase 3: nhập danh sách và xóa

### Task 11: `gmail-accounts`: chỗ gắn của nhập danh sách

**Mô tả:** `ImportResult` thêm `added_ids` (theo thứ tự dòng); `import_accounts` `flush` để có id. `AccountExtension` thêm
`import_template`, `after_import(ctx, added_ids, form_data) -> list[str]`. `_import_panel.html` render `import_template` khi có
`manage_permission`; route gọi `after_import` (trong threadpool) khi có id mới; `_import_result.html` hiện các ghi chú.

**Acceptance criteria:**

- [x] Phần gắn giả nhận đúng `added_ids` của các dòng mới, không có dòng trùng; ghi chú hiện ở bảng kết quả.
- [x] Không có `manage_permission` → không có ô tùy chọn, `after_import` không bị gọi; test nhập cũ xanh.

**Verification:** `uv run pytest tests/integration/gmail_accounts -q`; gate xanh.

**Phụ thuộc:** Task 7.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/{_import_panel,_import_result}.html`, `tests/integration/gmail_accounts/test_extension.py`.

**Cỡ:** M.

---

### Task 12: `profiles`: tự tạo profile khi nhập; đo thời gian

**Mô tả:** Ô "Tạo profile và tự gắn proxy cho mỗi tài khoản mới" (mặc định bật) ở `_gmail_import_option.html`; `after_import` gọi
`create_for_gmails` (trạng thái đã lưu), trả "Tạo N profile; M profile chưa có proxy (hết proxy sống)". Đo 200 dòng với Camoucat
thật (trong container `test` hoặc bench): ghi kết quả vào plan. Quá 30 giây thì dừng, hỏi người dùng về giới hạn mỗi lượt trước khi
làm tiếp.

**Acceptance criteria:**

- [x] 4 dòng mới + 1 dòng trùng, 2 proxy sống → 4 profile chia 2/2, dòng trùng không tạo profile; tắt ô → không profile.
- [x] 20 dòng, 5 proxy sống chưa ai dùng → mỗi proxy 4 profile (Success Criteria 5).
- [x] Thời gian 200 dòng đã đo và ghi vào `tasks/d34-plan.md`.

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_import.py -q`; số đo ghi trong plan; gate xanh.

**Phụ thuộc:** Task 11, Task 3.

**Files:** `app/modules/profiles/gmail_extension.py`, `app/modules/profiles/templates/profiles/_gmail_import_option.html` (mới),
`tests/integration/profiles/test_gmail_import.py` (mới), `tasks/d34-plan.md`.

**Cỡ:** S.

---

### Task 13: `gmail-accounts`: chỗ gắn của xóa (`DeletePlan`)

**Mô tả:** `DeletePlan` (`allow` | `refuse(reason)` | `also(label, run)`), `AccountExtension.before_delete(ctx, account)`. Xóa một
dòng: gọi `before_delete` của các phần gắn (người gọi có `manage_permission`); `refuse` → 409 với lý do; `also` → chạy `run` rồi
`delete_account`. Xóa nhiều: như vậy cho từng tài khoản, đếm xóa / giữ lại / xóa kèm. Câu xác nhận ở `_row.html` dùng
`info.delete_confirm` khi có; thanh chọn nhiều dùng câu chung khi có phần gắn quản lý được.

**Acceptance criteria:**

- [x] Phần gắn giả: `also` → `run` được gọi trước, Gmail bị xóa; `refuse` → 409, Gmail còn; `allow` → như cũ.
- [x] Xóa nhiều kết hợp ba kiểu → toast đếm đúng.
- [x] Không có phần gắn hoặc không có `manage_permission` → hành vi cũ (từ chối Gmail đang thuộc profile); test cũ xanh.

**Verification:** `uv run pytest tests/integration/gmail_accounts -q`; gate xanh.

**Phụ thuộc:** Task 2.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/{_row,gmail}.html`, `tests/integration/gmail_accounts/test_extension.py`.

**Cỡ:** M.

---

### Task 14: `profiles`: xóa Gmail kèm profile riêng

**Mô tả:** `before_delete` của profiles: Gmail không thuộc profile → `allow`; profile giữ Gmail khác → `refuse` (câu cũ); profile
riêng và `blocked_reason` có lý do (đang mở) → `refuse(lý do)`; còn lại → `also` chạy `delete_profile` (xóa thư mục). `rows()` đặt
`delete_confirm` "Xóa a@gmail.com và profile “a@gmail.com” (cả thư mục dữ liệu, cookie)?" cho Gmail có profile riêng.

**Acceptance criteria:**

- [x] Gmail có profile riêng → profile, thư mục dữ liệu, Gmail cùng mất; câu xác nhận ở dòng có tên profile.
- [x] Profile đang mở (guard giả) → từ chối, không mất gì; profile có 2 Gmail → từ chối như cũ; thiếu `profiles.manage` → từ chối.
- [x] Xóa nhiều: 1 Gmail không profile, 1 profile riêng, 1 profile chung → xóa 2 (1 kèm profile), giữ 1.

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_delete.py -q`; gate xanh.

**Phụ thuộc:** Task 13, Task 3.

**Files:** `app/modules/profiles/gmail_extension.py`, `tests/integration/profiles/test_gmail_delete.py` (mới).

**Cỡ:** S.

---

## Checkpoint 3: sau Task 11–14

- [x] Gate xanh; bộ test trên image Linux: bỏ qua theo người dùng (ổ D đầy 98%, 2026-12-26) (kiểm ổ D còn chỗ trước khi build).
- [x] Success Criteria 1–6 của spec mỗi tiêu chí có ít nhất một test integration.

---

## Phase 4: tài liệu, e2e, bench

### Task 15: Tài liệu và e2e

**Mô tả:** `SPEC-gmail-accounts.md` (chỗ gắn `AccountExtension`, form thêm, xóa kèm, "(D34)"), `SPEC-profiles.md` (profile tự tạo,
`autosetup`, hai route mới, "(D34)"), `README.md` (mục Gmail: thêm Gmail là có profile + proxy; viết ở chỗ bench `main` không sửa,
kiểm bằng `git diff origin/main main -- README.md`), `CAPABILITY-MAP.md` (dòng D34: "code xong, chờ soát trên bench"). e2e trong
`e2e/test_gmail.py`: thêm `e2e-<mã>@example.com` với "Tự chọn proxy" → bảng có profile + proxy → `/profiles` có profile cùng tên
→ nếu trang chat có bộ chọn Gmail Muse thì Gmail đó có trong danh sách (**không chọn**) → xóa Gmail → profile cũng mất.

**Acceptance criteria:**

- [x] Ba spec và README ghi đúng hành vi đã làm; dòng D34 cập nhật trạng thái.
- [x] e2e mới chạy được trên app không có Muse (bỏ qua bước bộ chọn) và trên bench có Muse.

**Verification:** `uv run ruff check e2e && uv run ruff format --check e2e`; gate xanh; e2e chạy ở Task 16.

**Phụ thuộc:** Task 14, Task 12, Task 10.

**Files:** `SPEC-gmail-accounts.md`, `SPEC-profiles.md`, `README.md`, `CAPABILITY-MAP.md`, `e2e/test_gmail.py`.

**Cỡ:** M.

---

### Task 16: Soát trên bench

**Mô tả:** Theo quy tắc một bench: lấy khóa `~/.claude/bench-locks/support-creatives` (ghi `owner`); ở `D:\support-creatives`
`git switch main` rồi `git merge --no-ff vu-diep/xu-ly-gmail-voi-profile-proxy` (xung đột → dừng, hỏi người dùng); dựng lại app
(`docker compose up -d --build`, chờ healthy); chạy `SC_BASE_URL=http://localhost:8000 uv run pytest e2e` (mật khẩu admin theo
`SC_E2E_ADMIN_PASSWORD` của bench); gỡ khóa. Rồi nhờ người dùng soát bằng Gmail thật: Gmail đã thêm trước đây bấm "Tạo profile"
(hoặc thêm Gmail mới) → Gmail hiện trong bộ chọn "Gmail Muse" của chat.

**Acceptance criteria:**

- [x] Merge không xung đột (hoặc người dùng đã quyết cách gộp); app healthy; e2e xanh. (2026-12-26: merge `b4d4594` không xung đột, app healthy, e2e 42 passed / 1 skipped)
- [ ] Người dùng xác nhận Success Criteria 7 bằng Gmail thật.

**Verification:** e2e xanh trên `http://localhost:8000`; người dùng xác nhận.

**Phụ thuộc:** Task 15.

**Files:** `tasks/d34-plan.md`, `tasks/d34-todo.md` (tick, ghi kết quả).

**Cỡ:** S.

---

## Checkpoint cuối

- [ ] Success Criteria 1–8 của spec đạt.
- [ ] Chờ người dùng đồng ý rồi mới push nhánh và mở PR vào `origin/main` (không push `main`).
