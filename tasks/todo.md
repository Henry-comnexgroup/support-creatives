# Todo: gmail-accounts (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-gmail-accounts.md`. Worktree `D:\support-creatives-gmail`, nhánh `feat/gmail-accounts`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test . && docker run --rm --shm-size=1g --network none support-creatives:test`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Dữ liệu và hàm lõi

### Task 1: Model `GmailAccount`, migration `0004_gmail_accounts`, quyền, đăng ký module

**Mô tả:**

- Package `app/modules/gmail_accounts` với `register(app)`, thêm vào danh sách module.
- Quyền `gmail.view`, `gmail.manage`, `gmail.reveal` (`default_roles=("member",)`).
- Model `GmailAccount` như mục Dữ liệu của spec; migration `0004_gmail_accounts` (sinh tự động rồi soát lại).

**Acceptance criteria:**

- [x] `upgrade`/`downgrade` sạch; test "model khớp migration" xanh.
- [x] Trùng `email` → `IntegrityError`; `status` mặc định `new`.
- [x] Sau khi khởi động, nhóm `member` có cả ba quyền của module.
- [x] `repr(GmailAccount)` không chứa cột bí mật nào.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_models.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/__init__.py`, `app/modules/gmail_accounts/__init__.py`,
`app/modules/gmail_accounts/permissions.py`, `app/modules/gmail_accounts/models.py`, `app/models.py`,
`migrations/versions/0004_gmail_accounts.py`, `tests/integration/gmail_accounts/test_models.py`

**Scope:** M

### Task 2: Hàm thuần: TOTP và đọc dòng dán

**Mô tả:**

- `totp.py`: `normalize(secret)`, `code(secret, at)`, `seconds_left(at)`, `now()`; lỗi `TotpSecretError` tiếng Việt.
- `parsing.py`: `parse_line(line) -> ParsedAccount(email, password)` tự nhận dấu ngăn (`|` `:` `;` `,` tab);
  `parse_many(text)` trả dòng hợp lệ và dòng lỗi kèm số dòng, bỏ dòng trống và dòng `#`, quá 5.000 dòng thì báo lỗi.
- `valid_email(value)` dùng chung cho form và dòng dán.

**Acceptance criteria:**

- [x] Khóa `GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ` ở thời điểm 59 → `287082`; thời điểm 1111111109 → `081804` (mẫu RFC 6238).
- [x] Khóa có dấu cách, chữ thường vẫn nhận; khóa có ký tự ngoài base32 hoặc rỗng bị từ chối.
- [x] `seconds_left(59)` = 1, `seconds_left(60)` = 30.
- [x] Đọc đúng cả 5 dấu ngăn; mật khẩu chứa `|` hay `:` giữ nguyên văn; khoảng trắng quanh dấu ngăn bị bỏ.
- [x] Email sai, thiếu mật khẩu → lỗi có lý do; quá 5.000 dòng → lỗi.

**Verification:** `uv run pytest tests/unit/gmail_accounts`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/gmail_accounts/totp.py`, `app/modules/gmail_accounts/parsing.py`,
`tests/unit/gmail_accounts/test_totp.py`, `tests/unit/gmail_accounts/test_parsing.py`

**Scope:** S

### Task 3: Service

**Mô tả:**

- `GmailForm` cùng `create_account`, `update_account` (ô bí mật trống thì giữ; `clear_totp`, `clear_backup_codes` thì bỏ),
  `delete_account`, `get_account`.
- `import_accounts(text)` trả số dòng thêm, số dòng trùng, các dòng lỗi.
- `set_status_many(ids, status)`, `delete_many(ids)` (bỏ qua tài khoản đang gán, trả số đã xóa và số bị giữ).
- `reveal(cipher, account)` trả mật khẩu, khóa 2FA, mã dự phòng; `current_code(cipher, account)` trả mã và số giây còn lại.
- `register_usage_counter(fn)` trả hàm hủy; `usage_count(db, account_id)`.
- `GmailFilter` (q, status, totp) với `list_accounts`, `filtered_ids`.

**Acceptance criteria:**

- [x] Ba bí mật lưu dạng mã hóa (database không chứa chuỗi gốc); `reveal` trả đúng.
- [x] Email sai, trùng, thiếu mật khẩu khi thêm, khóa 2FA sai, ghi chú quá 1.000 ký tự → `GmailFormError` có lỗi theo từng ô.
- [x] Sửa để trống thì giữ bí mật; `clear_totp` bỏ khóa 2FA.
- [x] Có hàm đếm báo tài khoản đang được dùng → `delete_account` báo lỗi, `delete_many` giữ lại tài khoản đó.
- [x] Tìm không dấu theo email, email khôi phục, ghi chú; lọc theo trạng thái và có/không có 2FA.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_service.py`, gate xanh.

**Dependencies:** Task 1, Task 2

**Files:** `app/modules/gmail_accounts/service.py`, `tests/integration/gmail_accounts/conftest.py`,
`tests/integration/gmail_accounts/test_service.py`

**Scope:** M

### Checkpoint 1

- [ ] Gate xanh.

---

## Phase 2: Màn hình

### Task 4: `/gmail`: bảng, tìm, lọc, phân trang, menu

**Mô tả:**

- Bảng theo spec (email, trạng thái, email khôi phục, 2FA, cập nhật lúc, thao tác); số lượng ở đầu bảng làm mới cùng bảng.
- Tìm, lọc trạng thái, lọc 2FA; 50 dòng mỗi trang; HTMX thay riêng phần bảng.
- Mục menu "Gmail" (`gmail.view`). Nút thao tác hiện theo quyền.

**Acceptance criteria:**

- [x] Lọc "Bị khóa" chỉ ra tài khoản bị khóa; lọc "Có 2FA" đúng; tìm theo ghi chú có dấu bằng chữ không dấu tìm được.
- [x] Trang không chứa mật khẩu, khóa 2FA, mã dự phòng nào.
- [x] Người không có `gmail.view`: không thấy menu, vào thẳng bị 403. Người không có `gmail.reveal`: không thấy nút
      "Đăng nhập".

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_list.py`, gate xanh.

**Dependencies:** Task 3

**Files:** `app/modules/gmail_accounts/routes.py`, `app/modules/gmail_accounts/templates/gmail/gmail.html`,
`app/modules/gmail_accounts/templates/gmail/_table.html`, `app/modules/gmail_accounts/templates/gmail/_row.html`,
`app/modules/gmail_accounts/__init__.py`, `tests/integration/gmail_accounts/test_list.py`

**Scope:** M

### Task 5: Panel thêm/sửa, xóa một tài khoản

**Mô tả:**

- Panel thêm/sửa (`gmail.manage`): lỗi xác thực trả 422 và hiện lại trong panel, không trả lại ô bí mật đã gõ.
- Khi sửa: ô bí mật trống kèm chữ "Đã lưu" nếu đang có giá trị; ô "Bỏ giá trị đang lưu" cho khóa 2FA và mã dự phòng.
- Xóa qua hộp xác nhận; tài khoản đang gán thì báo lỗi.
- Bảng tự làm mới qua sự kiện `gmailChanged`.

**Acceptance criteria:**

- [x] Thêm tài khoản đủ ba bí mật → bảng hiện dòng mới; database lưu bản mã hóa.
- [x] Sửa để trống mật khẩu thì mật khẩu cũ giữ; tick "Bỏ giá trị đang lưu" ở khóa 2FA thì khóa bị bỏ, cột 2FA thành "—".
- [x] Panel sửa không chứa bí mật nào; form lỗi 422 không chứa mật khẩu vừa gõ.
- [x] Người chỉ có `gmail.view` → 403 ở cả thêm, sửa, xóa.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_edit.py`, gate xanh.

**Dependencies:** Task 4

**Files:** `app/modules/gmail_accounts/routes.py`, `app/modules/gmail_accounts/templates/gmail/_panel.html`,
`tests/integration/gmail_accounts/test_edit.py`

**Scope:** M

### Task 6: Panel thông tin đăng nhập, ô mã 2FA tự đổi, sao chép có đường dự phòng

**Mô tả:**

- `GET /gmail/{id}/login` (`gmail.reveal`, `no-store`): email, mật khẩu, mã dự phòng, email và số điện thoại khôi phục, mỗi
  thứ có nút sao chép.
- `GET /gmail/{id}/totp` (`gmail.reveal`, `no-store`): ô mã 2FA, tự gọi lại khi hết chu kỳ; số giây do `app.js` đếm lùi.
- `app.js`: bộ đếm `data-countdown`; sao chép dự phòng bằng `textarea` tạm khi không có Clipboard API.

**Acceptance criteria:**

- [x] Đặt giờ ở thời điểm 59 với khóa mẫu → ô mã 2FA có `287082` và 1 giây còn lại; `hx-trigger` hẹn gọi lại sau 1 giây.
- [x] Người có `gmail.view` + `gmail.manage` nhưng không có `gmail.reveal` → 403 ở cả hai đường dẫn.
- [x] Cả hai phản hồi có `Cache-Control: no-store`; tài khoản không có khóa 2FA thì panel không có ô mã và
      `/totp` trả 404.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_reveal.py`, gate xanh; xem bằng mắt trên bench ở Task 9.

**Dependencies:** Task 4

**Files:** `app/modules/gmail_accounts/routes.py`, `app/modules/gmail_accounts/templates/gmail/_login.html`,
`app/modules/gmail_accounts/templates/gmail/_totp.html`, `app/web/static/js/app.js`, `app/web/static/css/app.css`,
`tests/integration/gmail_accounts/test_reveal.py`

**Scope:** M

### Task 7: Panel dán danh sách

**Mô tả:** Panel có ô dán văn bản và hướng dẫn định dạng `email|mật khẩu`. Kết quả hiện ngay trong panel: số dòng thêm, số
dòng trùng, danh sách dòng lỗi (số dòng + lý do). Bảng tự làm mới.

**Acceptance criteria:**

- [x] 6 dòng như tiêu chí 4 của spec → thêm 3, trùng 1, lỗi 2 kèm số dòng; mật khẩu chứa `|` lưu đúng nguyên văn.
- [x] Hơn 5.000 dòng → báo lỗi, không thêm gì.
- [x] Kết quả không in lại mật khẩu của dòng nào.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_import.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/modules/gmail_accounts/routes.py`, `app/modules/gmail_accounts/templates/gmail/_import_panel.html`,
`app/modules/gmail_accounts/templates/gmail/_import_result.html`, `tests/integration/gmail_accounts/test_import.py`

**Scope:** S

### Task 8: Chọn nhiều dòng: đổi trạng thái, xóa

**Mô tả:** Checkbox mỗi dòng và "Chọn tất cả trên trang"; thanh thao tác có ô chọn trạng thái + nút "Đổi trạng thái đã
chọn", và nút "Xóa đã chọn" qua hộp xác nhận. Tài khoản đang gán thì được giữ lại và báo.

**Acceptance criteria:**

- [x] Chọn 3 tài khoản, đổi sang "Bị khóa" → cả 3 đổi; toast nêu số đã đổi.
- [x] Xóa hàng loạt có tài khoản đang gán → tài khoản đó còn lại, toast nêu số bị giữ.
- [x] Không chọn gì hoặc trạng thái không hợp lệ → lỗi rõ ràng, không đổi gì.

**Verification:** `uv run pytest tests/integration/gmail_accounts/test_bulk.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/modules/gmail_accounts/routes.py`, `app/modules/gmail_accounts/templates/gmail/gmail.html`,
`tests/integration/gmail_accounts/test_bulk.py`

**Scope:** S

### Checkpoint 2

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.

---

## Phase 3: Hoàn tất

### Task 9: e2e Gmail, README, đưa lên bench, chuẩn bị PR

**Mô tả:**

- e2e:
  - thêm tài khoản có khóa 2FA, kiểm tra bảng không lộ mật khẩu;
  - mở panel đăng nhập: mật khẩu đúng, mã 2FA 6 số, số giây đếm lùi;
  - dán danh sách 6 dòng;
  - đổi trạng thái hàng loạt, xóa hàng loạt;
  - dọn tài khoản e2e khi xong.
- README: mục Gmail (cách dán, quyền, cần đồng bộ giờ máy chủ cho mã 2FA).
- Bench theo rule một bench:
  1. Lấy khóa bench.
  2. Merge `--no-ff feat/gmail-accounts` vào `main` local.
  3. Dựng lại bench (migration `0004` chạy khi khởi động).
  4. Chạy toàn bộ e2e hai lần.
  5. Chụp `/gmail` và panel đăng nhập để soát giao diện.
  6. Báo bạn, rồi trả khóa.

**Acceptance criteria:**

- [ ] e2e (core + identity + proxies + gmail) xanh hai lần liên tiếp trên bench.
- [ ] Đủ 8 tiêu chí trong `SPEC-gmail-accounts.md`.

**Verification:** e2e xanh; bạn đã soát http://localhost:8000/gmail.

**Dependencies:** Task 1–8

**Files:** `e2e/test_gmail.py`, `README.md`

**Scope:** M

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/gmail-accounts` và mở PR (nhánh đích `feat/proxies`) khi bạn bảo.
