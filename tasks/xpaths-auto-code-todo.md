# Todo: xpaths, mã định danh tự sinh (support-creatives)

Plan: `tasks/xpaths-auto-code-plan.md`. Spec: `SPEC-xpaths.md` → "Sửa đổi 2026-12-25". Worktree
`D:\support-creatives-xpaths-autocode`, nhánh `feat/xpaths-auto-code`.

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit.
- **Test Linux:** `docker build --target test -t support-creatives:test-xpaths-autocode . && docker run --rm --shm-size=1g --network none support-creatives:test-xpaths-autocode`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

### Task 1: Lõi sinh mã và migration `0007_xpath_codes`

**Mô tả:**

- `validation.py`:
  - `validate_group(group) -> str`: chữ thường, số, `_`, bắt đầu bằng chữ cái, tối đa 30 ký tự; lỗi bằng câu tiếng Việt.
  - `slugify_description(text) -> str`: theo spec "Sửa đổi 2026-12-25".
- `models.py`: `XPathCode` (`xpath_codes`: `code` String(100) primary key, `issued_at` UTCDateTime).
- `migrations/versions/0007_xpath_codes.py`: `down_revision` là revision của `0006_profiles`; tạo bảng, chép mã đang có từ
  `xpaths`; `downgrade` xóa bảng.
- `service.py`:
  - `XPathForm(group, value, description)`, bỏ `code`;
  - `propose_code(db, group, description) -> str`;
  - `create_xpath`: mô tả bắt buộc ("Nhập mô tả, mã định danh được sinh từ mô tả."); sinh mã; ghi `XPathCode` + `XPath` cùng
    giao dịch; `IntegrityError` thì thử lại (tối đa 20 lần).
- Routes thêm XPath đọc `group` thay cho `code`. Giao diện để Task 2, nhưng route vẫn phải chạy được.
- Sửa các test cũ đang gửi `code` khi thêm.

**Acceptance criteria:**

- [ ] `slugify_description("Ô nhập email ở trang đăng nhập") == "o_nhap_email_o_trang_dang_nhap"`; `"Đăng nhập"` → `dang_nhap`;
      `"!!!"` → `xpath`; chuỗi dài cắt ≤ 40 ký tự ở ranh giới `_`.
- [ ] `validate_group` từ chối chữ hoa, bắt đầu bằng số, có dấu chấm, ký tự lạ, quá 30 ký tự.
- [ ] Thêm hai lần cùng nhóm và mô tả → `gmail.o_nhap_email`, rồi `gmail.o_nhap_email_2`.
- [ ] Xóa `..._2` rồi thêm lại → `..._3`, không cấp lại `_2`.
- [ ] Đụng mã giữa chừng (giả lập `IntegrityError` lần đầu) → lưu được với mã kế tiếp.
- [ ] Migration: lên `0007` trên database có sẵn XPath thì `xpath_codes` chứa đủ các mã đó; xuống `0006` rồi lên lại không lỗi.
- [ ] `get_xpath`, sửa, xóa, lịch sử, "Dùng lại" vẫn như cũ (test cũ xanh).

**Verification:** `uv run pytest tests/unit/xpaths tests/integration/xpaths tests/integration/test_migrations.py`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/xpaths/{validation,models,service,routes}.py`, `app/models.py` (nếu nơi đó gom model),
`migrations/versions/0007_xpath_codes.py`, `tests/unit/xpaths/`, `tests/integration/xpaths/`,
`tests/integration/test_migrations.py`

**Scope:** M

### Task 2: Panel thêm XPath theo luồng mới

**Mô tả:**

- Panel thêm có ô **Nhóm** (`<datalist>` các nhóm đang có), **Mô tả** (bắt buộc), **Giá trị**, và **mã định danh** chỉ đọc
  có dòng nhắc "Mã chính thức được chốt khi lưu".
- `GET /xpaths/_code-preview?group=&description=` (`xpaths.manage`): trả mã dự kiến, hoặc câu lỗi khi nhóm sai dạng. Ô nhóm
  và ô mô tả gọi nó với `hx-trigger="input changed delay:300ms"`.
- Lưu xong: đóng panel, bảng làm mới, thông báo "Đã thêm XPath <mã>".
- Panel sửa giữ nguyên (mã chỉ đọc).

**Acceptance criteria:**

- [ ] Gõ nhóm `gmail`, mô tả "Ô nhập email" → phần xem trước hiện `gmail.o_nhap_email`; mã đó đã có thì hiện `..._2`.
- [ ] Nhóm sai dạng → xem trước hiện câu lỗi; bấm lưu → lỗi dưới ô nhóm.
- [ ] Thiếu mô tả → lỗi dưới ô mô tả.
- [ ] Form không có ô gõ mã; gửi kèm `code` thì server bỏ qua.
- [ ] Không có `xpaths.manage` → `/xpaths/_code-preview` trả 403.

**Verification:** `uv run pytest tests/integration/xpaths`, gate xanh.

**Dependencies:** Task 1

**Files:** `app/modules/xpaths/routes.py`, `app/modules/xpaths/templates/xpaths/` (panel thêm, phần xem trước),
`tests/integration/xpaths/`

**Scope:** S

### Task 3: e2e, README, bench

**Mô tả:**

- `e2e/test_xpaths.py`: thêm XPath bằng nhóm `e2e_<tag>` + mô tả (mã sinh ra vẫn có dạng `e2e_<tag>.…`, nên phần dọn dẹp giữ
  nguyên). Thêm hai lần cùng mô tả → `_2`; xóa rồi thêm lại → `_3`.
- README mục "XPath": cách thêm mới (nhóm + mô tả), quy tắc sinh mã, mã không cấp lại.
- Bench theo luật một bench:
  1. lấy khóa (khóa đang có thì báo điều phối và dừng lượt);
  2. merge `--no-ff feat/xpaths-auto-code` vào `main` local;
  3. `docker compose up -d --build` ở `D:\support-creatives`;
  4. chạy toàn bộ e2e hai lần;
  5. trả khóa.

**Acceptance criteria:**

- [ ] e2e đủ các module xanh hai lần liên tiếp trên bench.
- [ ] Success Criteria 1 (bản đã sửa) đạt trên bench.

**Verification:** e2e xanh; bạn soát http://localhost:8000/xpaths.

**Dependencies:** Task 1, Task 2

**Files:** `e2e/test_xpaths.py`, `README.md`

**Scope:** S

### Checkpoint cuối

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.
- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/xpaths-auto-code` và mở PR (nhánh đích `feat/profiles`) khi bạn bảo.
