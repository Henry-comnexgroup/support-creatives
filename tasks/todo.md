# Todo: xpaths (support-creatives)

Plan: `tasks/plan.md`. Spec: `SPEC-xpaths.md`. Worktree `D:\support-creatives-xpaths`, nhánh `feat/xpaths`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test . && docker run --rm --shm-size=1g --network none support-creatives:test`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Dữ liệu và phần rủi ro

### Task 1: Model `XPath` + `XPathRevision`, migration `0005_xpaths`, quyền, đăng ký module

**Mô tả:**

- Package `app/modules/xpaths` với `register(app)`, thêm vào danh sách module.
- Quyền `xpaths.view` và `xpaths.manage`, không có `default_roles`.
- Hai model như mục Dữ liệu của spec; migration `0005_xpaths` (sinh tự động rồi soát lại).
- Menu "XPath" (icon `code-xml`) ở nhóm `admin`, `order=30`, cần `xpaths.view`.

**Acceptance criteria:**

- [x] `upgrade`/`downgrade` sạch; test "model khớp migration" xanh.
- [x] Trùng `code` → `IntegrityError`.
- [x] Xóa một `XPath` thì các dòng `xpath_revisions` của nó bị xóa theo (kể cả khi xóa bằng SQL, nhờ `ON DELETE CASCADE`).
- [x] Xóa người dùng đã sửa thì `updated_by_id` và `changed_by_id` về `NULL`, dữ liệu còn nguyên.
- [x] Sau khi khởi động, nhóm `member` **không** có `xpaths.*`; người dùng admin có (`ALL`).

**Verification:** `uv run pytest tests/integration/xpaths/test_models.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/__init__.py`, `app/modules/xpaths/__init__.py`, `app/modules/xpaths/permissions.py`,
`app/modules/xpaths/models.py`, `app/models.py`, `migrations/versions/0005_xpaths.py`,
`tests/integration/xpaths/__init__.py`, `tests/integration/xpaths/test_models.py`, `tests/unit/xpaths/__init__.py`

**Scope:** M

### Task 2: Thư viện `lxml`, `validation.py`

**Mô tả:**

- Thêm `lxml` vào `pyproject.toml` (ghim bản có wheel cho Windows và Linux) và cập nhật `uv.lock`.
- `validate_code(code)`: bỏ khoảng trắng hai đầu, kiểm tra theo giả định 1 của spec; lỗi tiếng Việt nêu quy tắc.
- `validate_value(value)`: bỏ khoảng trắng hai đầu, tối đa 2.000 ký tự, biên dịch bằng `lxml` (không chạy), rồi đọc
  biểu thức đã bỏ phần trong dấu nháy; lỗi tiếng Việt, phân biệt: rỗng, sai cú pháp, hàm không có trong XPath 1.0, tiền tố chưa khai báo, biến.

**Acceptance criteria:**

- [x] Mã: nhận `gmail.login.email_input`, `a1.b_2`; từ chối chữ hoa, một đoạn, đoạn rỗng, bắt đầu bằng số, ký tự lạ, dấu chấm
      đầu hoặc cuối, quá 100 ký tự, rỗng.
- [x] Giá trị: nhận `//input[@type="email"]`, `//button[contains(., 'Tiếp theo')]`, `(//a)[1]`,
      `//div[@aria-label='Đăng nhập']`, `//td[normalize-space(.)='x']`, `//a/following-sibling::b[1]`.
- [x] Giá trị: hàm ngoài XPath 1.0, tiền tố và biến bị từ chối cả khi nằm trong `[...]`; chữ trong dấu nháy không bị tính
      (`//a[contains(@title, 'a:b(c)')]` được nhận).
- [x] Giá trị: từ chối `//div[`, `//`, rỗng, `//a b`, `//a[lower-case(.)='x']`, `//a[matches(., 'x')]`,
      `//a[ends-with(@href,'x')]`, `//svg:path`, `$x`, và chuỗi quá 2.000 ký tự.
- [x] Mỗi loại lỗi có câu thông báo riêng (test so sánh nội dung).

**Verification:** `uv run pytest tests/unit/xpaths`, gate xanh; `uv run python -c "import lxml.etree"` chạy được trong image test ở Checkpoint 1.

**Dependencies:** Không

**Files:** `pyproject.toml`, `uv.lock`, `app/modules/xpaths/validation.py`, `tests/unit/xpaths/test_validation.py`

**Scope:** M

### Task 3: Service

**Mô tả:**

- Identity: thêm `service_users.display_names(db, ids) -> dict[int, str]` (tên hiển thị, bỏ qua id không có) và test riêng.
- `XPathForm` (`code`, `value`, `description`), `XPathFormError` (lỗi theo từng ô), `XPathNotFound`.
- `create_xpath(db, actor, form)`: kiểm tra mã và giá trị, không trùng mã; ghi dòng lịch sử đầu.
- `update_xpath(db, actor, xpath, form)`: bỏ qua `form.code`; đổi giá trị thì ghi lịch sử; đặt `updated_at` và `updated_by_id`
  khi giá trị hoặc mô tả đổi.
- `delete_xpath(db, xpath)`.
- `list_revisions(db, xpath, limit=50)` (mới nhất trước, kèm tên người đổi), `revert_xpath(db, actor, xpath, revision_id)`.
- `get_xpath(db, code)` và `get_xpaths(db, codes)`.
- `XPathFilter(q, group)` với `list_xpaths` (kèm tên người sửa), `group_of(code)`, `groups(db)`.

**Acceptance criteria:**

- [ ] Thêm xong có đúng một dòng lịch sử, giá trị đúng, người đúng.
- [ ] Mã sai dạng, trùng, giá trị sai, mô tả quá 500 ký tự → `XPathFormError` có lỗi theo từng ô; không có gì được ghi.
- [ ] Sửa giá trị → `get_xpath` trả giá trị mới ngay; có thêm một dòng lịch sử. Sửa chỉ mô tả, hoặc lưu đúng giá trị cũ → không
      thêm dòng. Truyền mã khác khi sửa → mã không đổi.
- [ ] `revert_xpath` đặt lại giá trị, thêm một dòng mới, giữ các dòng cũ; dòng của XPath khác → lỗi.
- [ ] Xóa XPath → lịch sử mất theo.
- [ ] `get_xpath` thiếu mã → `XPathNotFound` nêu mã; `get_xpaths` với hai mã thiếu nêu cả hai, và trả đủ dict khi có đủ.
- [ ] Tìm không dấu theo mã, mô tả, giá trị; lọc theo nhóm; `groups()` trả các nhóm đang có, sắp xếp.

**Verification:** `uv run pytest tests/integration/xpaths/test_service.py tests/integration/identity/test_display_names.py`, gate xanh.

**Dependencies:** Task 1, Task 2

**Files:** `app/modules/xpaths/service.py`, `app/modules/identity/service_users.py`,
`tests/integration/xpaths/conftest.py`, `tests/integration/xpaths/test_service.py`,
`tests/integration/identity/test_display_names.py`

**Scope:** M

### Checkpoint 1

- [ ] Gate xanh; test Linux xanh (image cài được `lxml`).

---

## Phase 2: Màn hình

### Task 4: `/xpaths`: bảng, tìm, lọc nhóm, phân trang, menu

**Mô tả:**

- Bảng theo spec: mã (chữ đơn cách, mô tả bên dưới, nút sao chép), giá trị cắt bớt (rê chuột thấy đủ), cập nhật lúc và bởi ai.
- Tìm, lọc nhóm; 50 dòng mỗi trang; HTMX thay riêng phần bảng; số lượng làm mới cùng bảng.
- Mục menu "XPath" ở nhóm Quản trị. Nút thao tác hiện theo quyền (chưa có panel; nút chỉ xuất hiện ở các task sau).

**Acceptance criteria:**

- [ ] Tìm bằng chữ không dấu ra XPath có mô tả có dấu; lọc nhóm `gmail` chỉ ra các mã bắt đầu bằng `gmail.`.
- [ ] Giá trị dài bị cắt trong bảng và có `title` chứa đủ giá trị.
- [ ] Người dùng `member` mặc định: không thấy menu, vào thẳng bị 403. Người có `xpaths.view` thấy trang và menu.
- [ ] Hiện tên người sửa; XPath chưa có người sửa (người đã bị xóa) hiện "—".

**Verification:** `uv run pytest tests/integration/xpaths/test_list.py`, gate xanh.

**Dependencies:** Task 3

**Files:** `app/modules/xpaths/routes.py`, `app/modules/xpaths/templates/xpaths/xpaths.html`,
`app/modules/xpaths/templates/xpaths/_table.html`, `app/modules/xpaths/templates/xpaths/_row.html`,
`app/modules/xpaths/__init__.py`, `tests/integration/xpaths/test_list.py`

**Scope:** M

### Task 5: Panel thêm/sửa, xóa một XPath

**Mô tả:**

- Panel thêm (`xpaths.manage`): mã, giá trị, mô tả; lỗi xác thực trả 422 và hiện lại trong panel kèm giá trị đã gõ.
- Panel sửa: mã chỉ đọc; giá trị, mô tả; dòng nhắc rằng code gọi theo tên và đổi có hiệu lực ngay.
- Xóa qua hộp xác nhận nhắc code đang gọi sẽ báo lỗi.
- Bảng tự làm mới qua sự kiện `xpathsChanged`.

**Acceptance criteria:**

- [ ] Thêm XPath hợp lệ → bảng hiện dòng mới; `get_xpath` trả đúng giá trị.
- [ ] Mã trùng, mã sai dạng, giá trị `//div[` → 422, lỗi dưới đúng ô, giá trị đã gõ vẫn còn trong panel.
- [ ] Panel sửa không có ô nhập mã; POST sửa kèm `code=khac.ma` thì mã không đổi.
- [ ] Người chỉ có `xpaths.view` → 403 ở thêm, sửa, xóa; không thấy các nút đó.
- [ ] Xóa → dòng biến mất, lịch sử mất theo.

**Verification:** `uv run pytest tests/integration/xpaths/test_edit.py`, gate xanh.

**Dependencies:** Task 4

**Files:** `app/modules/xpaths/routes.py`, `app/modules/xpaths/templates/xpaths/_panel.html`,
`app/modules/xpaths/templates/xpaths/_row.html`, `app/modules/xpaths/templates/xpaths/xpaths.html`,
`tests/integration/xpaths/test_edit.py`

**Scope:** M

### Task 6: Panel lịch sử và "Dùng lại"

**Mô tả:**

- Thêm icon `history` từ `lucide-static` 1.96.0.
- `GET /xpaths/{id}/history` (`xpaths.view`): tối đa 50 dòng mới nhất, mỗi dòng có giờ, người đổi, giá trị, nút sao chép; dòng
  đầu đánh dấu "Đang dùng"; các dòng còn lại có "Dùng lại" (`xpaths.manage`, qua hộp xác nhận).
- `POST /xpaths/{id}/revert/{revision_id}` (`xpaths.manage`).

**Acceptance criteria:**

- [ ] Sau 3 lần đổi giá trị: panel có 3 dòng đúng thứ tự, đúng người; dòng đầu là "Đang dùng".
- [ ] "Dùng lại" dòng cũ → giá trị hiện tại đổi, panel có 4 dòng, bảng làm mới.
- [ ] `revision_id` của XPath khác → 404; người chỉ có `xpaths.view` thấy lịch sử nhưng không có nút "Dùng lại" và POST bị 403.
- [ ] Giá trị cũ không còn hợp lệ theo `lxml` (ví dụ dữ liệu cũ) → báo lỗi, không đổi gì.

**Verification:** `uv run pytest tests/integration/xpaths/test_history.py tests/unit/test_icons.py`, gate xanh.

**Dependencies:** Task 5

**Files:** `app/web/static/icons/history.svg`, `app/modules/xpaths/routes.py`,
`app/modules/xpaths/templates/xpaths/_history.html`, `app/modules/xpaths/templates/xpaths/_row.html`,
`tests/integration/xpaths/test_history.py`

**Scope:** M

### Checkpoint 2

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.

---

## Phase 3: Hoàn tất

### Task 7: e2e xpaths, README, đưa lên bench, chuẩn bị PR

**Mô tả:**

- e2e:
  - admin thêm XPath, thấy trong bảng; giá trị sai cú pháp thấy lỗi dưới ô;
  - sửa giá trị, mở lịch sử thấy hai dòng, "Dùng lại" dòng cũ;
  - xóa; dọn dữ liệu e2e khi xong.
- Một test e2e với người không phải admin (nhóm `member`) không thấy menu XPath và bị 403 khi vào thẳng, nếu e2e identity đã
  có cách tạo người dùng sẵn; nếu không thì để ở test integration.
- README: mục XPath (quy tắc mã định danh, cách code gọi `get_xpath`).
- Bench theo rule một bench:
  1. Lấy khóa bench.
  2. Merge `--no-ff feat/xpaths` vào `main` local.
  3. Dựng lại bench (migration `0005` chạy khi khởi động).
  4. Chạy toàn bộ e2e hai lần.
  5. Chụp `/xpaths` và các panel để soát giao diện.
  6. Báo bạn, rồi trả khóa.

**Acceptance criteria:**

- [ ] e2e (core + identity + proxies + gmail + xpaths) xanh hai lần liên tiếp trên bench.
- [ ] Đủ 8 tiêu chí trong `SPEC-xpaths.md`.

**Verification:** e2e xanh; bạn đã soát http://localhost:8000/xpaths.

**Dependencies:** Task 1–6

**Files:** `e2e/test_xpaths.py`, `README.md`

**Scope:** M

### Checkpoint cuối

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/xpaths` và mở PR (nhánh đích `feat/gmail-accounts`) khi bạn bảo.
