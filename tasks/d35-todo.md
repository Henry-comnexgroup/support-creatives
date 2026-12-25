# Todo: sửa đổi D35 — dán nhiều proxy và nhiều Gmail một lần (support-creatives)

Plan: `tasks/d35-plan.md`. Spec: `SPEC-amend-d35.md` (đã duyệt 2026-12-25). Worktree `import-munty-email`, nhánh
`vu-diep/import-munty-email`, xếp chồng lên `vu-diep/xu-ly-gmail-voi-profile-proxy` (D34).

Lệnh dùng chung:

- **Gate** (trước mỗi commit): `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
  (gồm cả `tests/browser`, Chromium đã cài trên máy)
- **Test riêng một phần:** `uv run pytest tests/unit/gmail_accounts tests/unit/profiles tests/integration/gmail_accounts tests/integration/profiles tests/integration/proxies -q`
- **Test Linux:** `docker build --target test -t support-creatives:test-d35 . && docker run --rm --shm-size=1g --network none support-creatives:test-d35`
  (không cổng công khai, không dùng `-p` của pytest; kiểm ổ D còn chỗ trước khi build)
- **Rebase lên D34:** `git rebase vu-diep/xu-ly-gmail-voi-profile-proxy` khi task kế cần commit mới của D34
- **Commit:** mỗi task một commit, gate xanh trước; tick ô trong plan và todo cùng commit.

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit. Dữ liệu thử là dữ liệu giả (`@example.org`, `203.0.113.x`, `127.0.0.1`),
không bao giờ là dữ liệu người dùng dán trong yêu cầu.

---

## Phase 1: không cần code D34

### Task 1: Dòng Gmail nhận dấu cách làm dấu ngăn

**Mô tả:** `gmail_accounts/parsing.py`: `_split` cắt ở dấu ngăn đầu tiên theo regex `\s*[|:;,]\s*|\s+` (giả định 7 của spec);
docstring đầu file ghi luật mới. Không đổi câu lỗi.

**Acceptance criteria:**

- [x] `ten.mot@example.org  aB#cD#ef12` (hai dấu cách), một dấu cách, tab, `a@x.org | p`, `a@x.org ;  p` → đúng email và mật khẩu.
- [x] Mật khẩu có `#`, có dấu cách ở giữa, có `|` được giữ nguyên văn; `a@x.org||p` → `|p` như cũ.
- [x] Mọi test cũ của `tests/unit/gmail_accounts/test_parsing.py` xanh, không sửa ca nào; dòng chỉ có email → "Thiếu mật khẩu".

**Verification:** `uv run pytest tests/unit/gmail_accounts/test_parsing.py tests/integration/gmail_accounts/test_import.py -q`;
gate xanh.

**Phụ thuộc:** không.

**Files:** `app/modules/gmail_accounts/parsing.py`, `tests/unit/gmail_accounts/test_parsing.py`.

**Cỡ:** XS.

---

### Task 2: `/proxies` nhập "Tự nhận" lưu kết quả dò loại; `import_and_check` ở `proxies.service`

**Mô tả:** Chuyển `_resolve_auto` của `proxies/routes.py` sang `proxies/service.py` thành `import_and_check(...,
check_known_schemes=False)` (đoạn mới `# ---------- import ----------`). Dòng "Tự nhận" dò ra loại → proxy được thêm và
`apply_check_result` lưu `CheckResult` của lần dò đó (trạng thái "Hoạt động", IP ra, nước, độ trễ, giờ kiểm). Route `/proxies/import`
gọi hàm mới; phản hồi và template giữ như cũ.

**Acceptance criteria:**

- [ ] Nhập `127.0.0.1:<cổng proxy thử>` loại "Tự nhận" (máy chủ thử `tests/support/proxies.py`) → proxy `http`, trạng thái `ok`,
      có `exit_ip`, `latency_ms`, `last_checked_at` (Success Criteria 4).
- [ ] Dòng có ghi loại (`http://…`) → vẫn `unchecked`, không có request kiểm nào.
- [ ] Dòng "Tự nhận" dò không ra → dòng lỗi như cũ, không lưu; dòng trùng → đếm trùng, không kiểm; test nhập cũ của `/proxies` xanh.

**Verification:** `uv run pytest tests/integration/proxies -q`; gate xanh.

**Phụ thuộc:** không.

**Files:** `app/modules/proxies/service.py`, `app/modules/proxies/routes.py`, `tests/integration/proxies/test_import.py`.

**Cỡ:** S.

---

### Checkpoint 1: sau Task 1–2

- [ ] Gate xanh
- [ ] Nếu D34 chưa commit Task 1 và Task 9 thì theo dõi nhánh D34 rồi làm tiếp (câu hỏi 1 của plan, đã chốt)

---

## Phase 2: cần D34 Task 1 và Task 9

### Task 3: `import_and_check(check_known_schemes=True)`: kiểm dòng có loại, kiểm lại proxy đã có, trả id

**Mô tả:** Rebase lên D34 (cần `find_existing` của D34 Task 9). Với `check_known_schemes=True`:

- mỗi dòng tìm proxy có sẵn bằng `find_existing` (dòng "Tự nhận" thì không lọc loại);
- có sẵn → kiểm lại bằng loại đã lưu, lưu kết quả, đếm trùng;
- chưa có, "Tự nhận" → dò loại; không ra thì là dòng lỗi;
- chưa có, có ghi loại → lưu rồi kiểm.

Một `Semaphore(proxy_check_concurrency)` cho mọi lần dò/kiểm. Trả `ProxyImportResult` (`added`, `duplicates`, `errors` chỉ có
`host:port`, `alive`, `dead`, `ids` theo thứ tự dòng không lặp, `new_ids`).

**Acceptance criteria:**

- [ ] Kho có proxy X ("Chưa kiểm tra"); dán X (không loại), Y `http://` sống, Z `http://127.0.0.1:<cổng đóng>` → X được kiểm lại
      và đếm trùng, Y thêm "Hoạt động", Z thêm "Lỗi"; `ids` = [X, Y, Z], `new_ids` = [Y, Z], `alive` 2, `dead` 1 (Success Criteria 3).
- [ ] Hai dòng cùng một proxy trong một lần dán → một id, một lần kiểm.
- [ ] Không có tới quá `proxy_check_concurrency` lần dò/kiểm cùng lúc (đếm bằng checker giả); `errors` không chứa mật khẩu.

**Verification:** `uv run pytest tests/integration/proxies/test_import_check.py -q`; gate xanh.

**Phụ thuộc:** Task 2, D34 Task 9.

**Files:** `app/modules/proxies/service.py`, `tests/integration/proxies/test_import_check.py` (mới).

**Cỡ:** M.

---

### Task 4: Tự chọn proxy đếm theo số Gmail

**Mô tả:** Rebase lên D34 (cần `autosetup.py` của D34 Task 1). Chỗ D34 đếm người dùng proxy (`load_candidates` hoặc tên thật trong
code) đếm số `ProfileGmailAccount` của các profile dùng proxy đó thay vì số profile. `pick_proxies` không đổi.

**Acceptance criteria:**

- [ ] Proxy chỉ có profile tạo tay không Gmail → `users` = 0, được chọn trước proxy có 1 Gmail.
- [ ] Proxy có một profile giữ 3 Gmail → `users` = 3, xếp sau proxy có 2 profile mỗi profile 1 Gmail.
- [ ] Test của D34 xanh; ca nào dựa vào cách đếm cũ thì sửa theo luật mới và ghi trong commit.

**Verification:** `uv run pytest tests/unit/profiles tests/integration/profiles -q`; gate xanh.

**Phụ thuộc:** D34 Task 1.

**Files:** `app/modules/profiles/autosetup.py`, `tests/integration/profiles/test_autosetup.py`.

**Cỡ:** S.

---

### Checkpoint 2: sau Task 3–4

- [ ] Gate xanh; test của D34 vẫn xanh
- [ ] Nếu D34 chưa commit Task 11–12 thì theo dõi nhánh D34 rồi làm tiếp

---

## Phase 3: panel nhập (cần D34 Task 11–12)

### Task 5: Ô "Trạng thái của tài khoản mới" và chữ hướng dẫn dấu cách

**Mô tả:** Rebase lên D34. `import_accounts(db, cipher, text, status="active")`. Panel nhập có ô chọn bốn trạng thái, mặc định "Đang
dùng"; route đọc `status`, giá trị lạ → 422 ở panel. Chữ hướng dẫn và ví dụ trong ô ghi thêm dấu cách (`ten.ba@example.org  mat-khau`).
Form thêm một Gmail không đổi.

**Acceptance criteria:**

- [ ] Nhập không chọn gì → mọi Gmail mới "Đang dùng"; chọn "Cần xác minh" → mọi Gmail mới "Cần xác minh"; Gmail trùng không đổi
      trạng thái.
- [ ] `status=abc` → 422, không lưu gì.
- [ ] Form "Thêm tài khoản" vẫn mặc định "Chưa dùng" (test cũ xanh).

**Verification:** `uv run pytest tests/integration/gmail_accounts -q`; gate xanh.

**Phụ thuộc:** Task 1, D34 Task 11.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/_import_panel.html`, `tests/integration/gmail_accounts/test_import.py`.

**Cỡ:** S.

---

### Task 6: Chỗ gắn `prepare_import`, `after_import(prepared)`, `import_result_template`; route nhập thành async

**Mô tả:** Đọc `AccountExtension` của D34 thật rồi thêm:

- `prepare_import` (async, trước khi lưu Gmail; `None` khi phần của nó trống; `ExtFormError` → 422; 403 đi thẳng);
- tham số `prepared` cho `after_import`;
- `import_input_template` (ô nhập đặt cạnh ô Gmail);
- `import_result_template` (render với `info` = giá trị `after_import` trả).

`POST /gmail/import` thành `async def` theo thứ tự ở plan (trạng thái → đọc ô Gmail → `prepare_import` → kiểm "cả hai trống" → lưu
Gmail trong threadpool → `after_import`). Nếu `after_import` của D34 trả `list[str]` thì đổi sang `ImportExtResult(notes, data)` và sửa
phần gắn của `profiles` cùng commit.

**Acceptance criteria:**

- [ ] Phần gắn giả: `prepare_import` chạy trước khi có Gmail trong database; `ExtFormError` → 422 và không có Gmail; giá trị trả về
      tới đúng `after_import`; `import_result_template` hiện trong bảng kết quả.
- [ ] Ô Gmail trống, `prepare_import` trả `None` → 422 "Dán ít nhất một dòng proxy hoặc Gmail."; ô Gmail trống, `prepare_import` có
      dữ liệu → 200, 0 Gmail; không có phần gắn → câu 422 cũ.
- [ ] Người không có `manage_permission` của phần gắn → `prepare_import` không chạy; test nhập của D34 xanh.

**Verification:** `uv run pytest tests/integration/gmail_accounts tests/integration/profiles -q`; gate xanh.

**Phụ thuộc:** Task 5, D34 Task 12.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/{_import_panel,_import_result}.html`,
`tests/integration/gmail_accounts/test_extension.py`.

**Cỡ:** M.

---

### Task 7: `profiles`: ô Proxy trong panel nhập, kết quả phần Proxy

**Mô tả:** Template mới `_gmail_import_proxies.html` (ô `proxy_text`, chữ hướng dẫn 4 định dạng, chỉ khi có `proxies.manage`).
`prepare_import` của `profiles`:

- ô trống → `None`;
- có chữ mà thiếu `proxies.manage` → 403;
- `parse_many(text, AUTO)` (quá 5.000 dòng → `ExtFormError`, không lưu gì);
- `import_and_check(check_known_schemes=True)`.

`_gmail_import_result.html` (mới) có khối Proxy: thêm, trùng, lỗi (số dòng + `host:port`), sống, chết. Ô "Tạo profile" tắt thì proxy
vẫn được nhập.

**Acceptance criteria:**

- [ ] Chỉ ô Proxy (2 dòng) → 2 proxy thêm và kiểm, 0 Gmail, kết quả có khối Proxy.
- [ ] Không có `proxies.manage` → không có ô Proxy; gửi `proxy_text` có chữ → 403, không có proxy hay Gmail mới; không có
      `profiles.manage` → không có ô Proxy, nhập Gmail vẫn được (Success Criteria 5).
- [ ] Ô Proxy quá 5.000 dòng → 422, không lưu gì; phản hồi không chứa mật khẩu proxy nào (kể cả dòng lỗi).

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_import_proxies.py -q`; gate xanh.

**Phụ thuộc:** Task 3, Task 6.

**Files:** `app/modules/profiles/gmail_extension.py`,
`app/modules/profiles/templates/profiles/{_gmail_import_proxies,_gmail_import_result}.html` (mới),
`tests/integration/profiles/test_gmail_import_proxies.py` (mới).

**Cỡ:** M.

---

### Task 8: `profiles`: bảng email → proxy; luồng đủ của Success Criteria 2

**Mô tả:** `create_for_gmails` (D34) trả thêm `(gmail_id, proxy_id | None)` theo thứ tự (nếu D34 chưa trả). `after_import` đưa danh
sách này cùng `prepared.new_ids` vào `info`. `_gmail_import_result.html` thêm bảng: email → proxy (tên hoặc `host:cổng`, nước), nhãn
"mới", "Chưa có proxy"; 200 dòng đầu rồi "… và N tài khoản khác, xem cột Profile ở bảng Gmail". Email và proxy lấy bằng
`get_accounts`/`get_proxies`, mỗi thứ một truy vấn.

**Acceptance criteria:**

- [ ] Success Criteria 2 của spec: kho có A ("Hoạt động", 1 Gmail), B ("Lỗi"); dán C, D sống (`127.0.0.1:<cổng>:u:p`, máy chủ thử có
      xác thực), E `http://127.0.0.1:<cổng đóng>`, 5 dòng Gmail → C, D "Hoạt động", E "Lỗi"; 5 Gmail "Đang dùng"; Gmail 1–2 nhận C,
      D; Gmail 3–5 mỗi proxy A, C, D thêm một; B, E không nhận; bảng kết quả ghi đúng từng email → proxy.
- [ ] Không có proxy sống → mọi dòng "Chưa có proxy", có câu cảnh báo của D34.
- [ ] 201 Gmail → bảng 200 dòng và dòng "… và 1 tài khoản khác"; phản hồi không chứa mật khẩu Gmail hay proxy (Success Criteria 6).

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_import_proxies.py -q`; gate xanh.

**Phụ thuộc:** Task 4, Task 7.

**Files:** `app/modules/profiles/autosetup.py`, `app/modules/profiles/gmail_extension.py`,
`app/modules/profiles/templates/profiles/_gmail_import_result.html`, `tests/integration/profiles/test_gmail_import_proxies.py`.

**Cỡ:** M.

---

### Checkpoint 3: sau Task 5–8

- [ ] Gate xanh; bộ test trên image Linux xanh (lệnh "Test Linux" ở đầu file)
- [ ] Success Criteria 1–6 của spec có test integration tương ứng

---

## Phase 4: giao diện, tài liệu, bench

### Task 9: Hai ô cạnh nhau, xếp dọc khi hẹp; nút "Nhập" đang chạy

**Mô tả:** `_import_panel.html` đặt `import_input_template` (ô Proxy, trái) và ô Gmail (phải) trong một lưới; lớp CSS mới cho panel
rộng hơn và lưới hai cột, một cột dưới 720 px. Nút "Nhập" có `hx-disabled-elt="this"` và chỉ báo đang chạy có sẵn.

**Acceptance criteria:**

- [ ] Màn hình 1280 px: hai ô cùng hàng; 600 px: ô Proxy nằm trên ô Gmail.
- [ ] Trong lúc chờ phản hồi (route giả chậm), nút "Nhập" bị khóa và có chỉ báo; xong thì bảng kết quả hiện.
- [ ] Người không có quyền ô Proxy: chỉ một ô Gmail, chiếm cả chiều rộng.

**Verification:** `uv run pytest tests/browser/test_gmail_import.py -m browser`; gate xanh.

**Phụ thuộc:** Task 7.

**Files:** `app/modules/gmail_accounts/templates/gmail/_import_panel.html`, `app/web/static/css/app.css`,
`tests/browser/test_gmail_import.py` (mới).

**Cỡ:** S.

---

### Task 10: Tài liệu và e2e

**Mô tả:** Ghi D35 vào các spec gốc:

- `SPEC-gmail-accounts.md`: dấu ngăn có dấu cách (sửa D16), ô trạng thái của lượt nhập;
- `SPEC-proxies.md`: "Tự nhận" lưu kết quả dò loại;
- `SPEC-amend-d34.md`: giả định 4 đếm theo Gmail, ô Proxy trong lượt nhập;
- `README.md`: cách nhập proxy + Gmail.

Kịch bản e2e trong `e2e/test_gmail.py`:

- dán `http://127.0.0.1:1` và 2 Gmail `e2e-<mã>@example.com  p#1`;
- proxy đó "Lỗi" và không được gắn; 2 Gmail "Đang dùng" và có profile;
- bench có proxy sống thì profile dùng nó, không thì có câu cảnh báo;
- Gmail mới có trong bộ chọn Gmail Muse (không chọn nó);
- tự dọn: xóa Gmail kèm profile, xóa proxy thử.

**Acceptance criteria:**

- [ ] Bốn tài liệu ghi đúng D35, trỏ về `SPEC-amend-d35.md`.
- [ ] e2e tự bỏ qua phần bộ chọn Muse khi app không có Muse (chạy được cả trên app không có Muse).
- [ ] Gate xanh (e2e không nằm trong gate, chạy ở Task 11).

**Verification:** gate xanh; đọc lại diff tài liệu.

**Phụ thuộc:** Task 1–9.

**Files:** `SPEC-gmail-accounts.md`, `SPEC-proxies.md`, `SPEC-amend-d34.md`, `README.md`, `e2e/test_gmail.py`.

**Cỡ:** S.

---

### Task 11: Soát trên bench

**Mô tả:** Theo quy tắc một bench: gate xanh, mọi thứ đã commit. Lấy khóa `~/.claude/bench-locks/support-creatives` (có chủ thì chờ
hoặc hỏi). Ở `D:\support-creatives`: `git switch main`, `git merge --no-ff vu-diep/import-munty-email` (mang theo commit D34 nếu bench
chưa có; xung đột thì dừng, hỏi). Khởi động lại app, chạy e2e (`SC_E2E_ADMIN_PASSWORD` theo ghi chú bench), báo người dùng chỗ cần xem,
rồi bỏ khóa.

**Acceptance criteria:**

- [ ] e2e xanh trên bench; không có mật khẩu Gmail hay proxy trong log app của lượt nhập.
- [ ] Người dùng dán danh sách thật trên bench và thấy proxy được chia đúng luật; Gmail mới hiện trong bộ chọn Gmail Muse.
- [ ] Khóa bench đã bỏ; chưa push, chưa PR khi người dùng chưa đồng ý.

**Verification:** e2e xanh; người dùng xác nhận trên bench.

**Phụ thuộc:** Task 10.

**Files:** không (chỉ tick plan và todo nếu có sửa).

**Cỡ:** S.

---

### Checkpoint cuối

- [ ] Success Criteria 1–7 của spec đạt
- [ ] Người dùng đồng ý rồi mới push và mở PR (sau PR của D34)
