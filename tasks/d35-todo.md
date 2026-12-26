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

- [x] Nhập `127.0.0.1:<cổng proxy thử>` loại "Tự nhận" (máy chủ thử `tests/support/proxies.py`) → proxy `http`, trạng thái `ok`,
      có `exit_ip`, `latency_ms`, `last_checked_at` (Success Criteria 4).
- [x] Dòng có ghi loại (`http://…`) → vẫn `unchecked`, không có request kiểm nào.
- [x] Dòng "Tự nhận" dò không ra → dòng lỗi như cũ, không lưu; dòng trùng → đếm trùng, không kiểm; test nhập cũ của `/proxies` xanh.

**Verification:** `uv run pytest tests/integration/proxies -q`; gate xanh.

**Phụ thuộc:** không.

**Files:** `app/modules/proxies/service.py`, `app/modules/proxies/routes.py`, `tests/integration/proxies/test_import.py`.

**Cỡ:** S.

---

### Checkpoint 1: sau Task 1–2

- [x] Gate xanh
- [x] Nếu D34 chưa commit Task 1 và Task 9 thì theo dõi nhánh D34 rồi làm tiếp (câu hỏi 1 của plan, đã chốt)

---

## Phase 2: cần D34 Task 1 và Task 9

### Task 3: `import_and_check(check_known_schemes=True)`: kiểm dòng có loại, kiểm lại proxy đã có, trả id

**Mô tả:** Rebase lên D34 (cần `find_existing` của D34 Task 9). Với `check_known_schemes=True`:

- mỗi dòng tìm proxy có sẵn bằng `find_existing` (dòng "Tự nhận" thì không lọc loại);
- có sẵn → kiểm lại bằng loại đã lưu, lưu kết quả, đếm trùng;
- chưa có, "Tự nhận" → dò loại; không ra thì là dòng lỗi;
- chưa có, có ghi loại → lưu rồi kiểm.

Một `Semaphore(proxy_check_concurrency)` cho mọi lần dò/kiểm. Trả `ImportResult` (Task 2 đã thêm `ids`, `new_ids`, `alive`, `dead`).

**Acceptance criteria:**

- [x] Kho có proxy X ("Chưa kiểm tra"); dán X (không loại), Y `http://` sống, Z `http://127.0.0.1:<cổng đóng>` → X được kiểm lại
      và đếm trùng, Y thêm "Hoạt động", Z thêm "Lỗi"; `ids` = [X, Y, Z], `new_ids` = [Y, Z], `alive` 2, `dead` 1 (Success Criteria 3).
- [x] Hai dòng cùng một proxy trong một lần dán → một id, một lần kiểm.
- [x] Không có tới quá `proxy_check_concurrency` lần dò/kiểm cùng lúc (đếm bằng checker giả); `errors` không chứa mật khẩu.

**Verification:** `uv run pytest tests/integration/proxies/test_import_check.py -q`; gate xanh.

**Phụ thuộc:** Task 2, D34 Task 9.

**Files:** `app/modules/proxies/service.py`, `tests/integration/proxies/test_import_check.py` (mới).

**Cỡ:** M.

---

### Task 4: Tự chọn proxy đếm theo số Gmail

**Mô tả:** Rebase lên D34 (cần `autosetup.py` của D34 Task 1). Chỗ D34 đếm người dùng proxy (`load_candidates` hoặc tên thật trong
code) đếm số `ProfileGmailAccount` của các profile dùng proxy đó thay vì số profile. `pick_proxies` không đổi.

**Acceptance criteria:**

- [x] Proxy chỉ có profile tạo tay không Gmail → `users` = 0, được chọn trước proxy có 1 Gmail.
- [x] Proxy có một profile giữ 3 Gmail → `users` = 3, xếp sau proxy có 2 profile mỗi profile 1 Gmail.
- [x] Test của D34 xanh; ca nào dựa vào cách đếm cũ thì sửa theo luật mới và ghi trong commit.

**Verification:** `uv run pytest tests/unit/profiles tests/integration/profiles -q`; gate xanh.

**Phụ thuộc:** D34 Task 1.

**Files:** `app/modules/profiles/autosetup.py`, `tests/integration/profiles/test_autosetup.py`.

**Cỡ:** S.

---

### Checkpoint 2: sau Task 3–4

- [x] Gate xanh; test của D34 vẫn xanh
- [x] Nếu D34 chưa commit Task 11–12 thì theo dõi nhánh D34 rồi làm tiếp

---

## Phase 3: panel nhập (cần D34 Task 11–12)

### Task 5: Ô "Trạng thái của tài khoản mới" và chữ hướng dẫn dấu cách

**Mô tả:** Rebase lên D34. `import_accounts(db, cipher, text, status="active")`. Panel nhập có ô chọn bốn trạng thái, mặc định "Đang
dùng"; route đọc `status`, giá trị lạ → 422 ở panel. Chữ hướng dẫn và ví dụ trong ô ghi thêm dấu cách (`ten.ba@example.org  mat-khau`).
Form thêm một Gmail không đổi.

**Acceptance criteria:**

- [x] Nhập không chọn gì → mọi Gmail mới "Đang dùng"; chọn "Cần xác minh" → mọi Gmail mới "Cần xác minh"; Gmail trùng không đổi
      trạng thái.
- [x] `status=abc` → 422, không lưu gì.
- [x] Form "Thêm tài khoản" vẫn mặc định "Chưa dùng" (test cũ xanh).

**Verification:** `uv run pytest tests/integration/gmail_accounts -q`; gate xanh.

**Phụ thuộc:** Task 1, D34 Task 11.

**Files:** `app/modules/gmail_accounts/service.py`, `app/modules/gmail_accounts/routes.py`,
`app/modules/gmail_accounts/templates/gmail/_import_panel.html`, `tests/integration/gmail_accounts/test_import.py`.

**Cỡ:** S.

---

### Task 6: Chỗ gắn `prepare_import`, `after_import(prepared)`, `import_result_template`; route nhập thành async

**Mô tả:** Đọc `AccountExtension` của D34 thật rồi thêm:

- `prepare_import` (async, trước khi lưu Gmail; `None` khi phần của nó trống; `ExtFormError` → 422; 403 đi thẳng);
- `ExtContext.prepared` để `after_import` nhận giá trị đó (chốt lúc làm: không đổi chữ ký `after_import` của D34);
- `import_input_template` (ô nhập đặt cạnh ô Gmail);
- `import_result_template` (render với `info` = giá trị `prepare_import` trả; `after_import` được thêm vào đó).

`POST /gmail/import` thành `async def` theo thứ tự ở plan (trạng thái → đọc ô Gmail → `prepare_import` → kiểm "cả hai trống" → lưu
Gmail trong threadpool → `after_import`). `after_import` của D34 vẫn trả `list[str]`, phần gắn của `profiles` không phải sửa.

**Acceptance criteria:**

- [x] Phần gắn giả: `prepare_import` chạy trước khi có Gmail trong database; `ExtFormError` → 422 và không có Gmail; giá trị trả về
      tới đúng `after_import`; `import_result_template` hiện trong bảng kết quả.
- [x] Ô Gmail trống, `prepare_import` trả `None` → 422 "Dán ít nhất một dòng proxy hoặc Gmail."; ô Gmail trống, `prepare_import` có
      dữ liệu → 200, 0 Gmail; không có phần gắn → câu 422 cũ.
- [x] Người không có `manage_permission` của phần gắn → `prepare_import` không chạy; test nhập của D34 xanh.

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

- [x] Chỉ ô Proxy (2 dòng) → 2 proxy thêm và kiểm, 0 Gmail, kết quả có khối Proxy.
- [x] Không có `proxies.manage` → không có ô Proxy; gửi `proxy_text` có chữ → 403, không có proxy hay Gmail mới; không có
      `profiles.manage` → không có ô Proxy, nhập Gmail vẫn được (Success Criteria 5).
- [x] Ô Proxy quá 5.000 dòng → 422, không lưu gì; phản hồi không chứa mật khẩu proxy nào (kể cả dòng lỗi).

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_import_proxies.py -q`; gate xanh.

**Phụ thuộc:** Task 3, Task 6.

**Files:** `app/modules/profiles/gmail_extension.py`,
`app/modules/profiles/templates/profiles/{_gmail_import_proxies,_gmail_import_result}.html` (mới),
`tests/integration/profiles/test_gmail_import_proxies.py` (mới).

**Cỡ:** M.

---

### Task 8: `profiles`: bảng email → proxy; luồng đủ của Success Criteria 2

**Mô tả:** `create_for_gmails` (D34) đã trả `Made(gmail_id, email, proxy_id)` theo thứ tự. `after_import` đưa danh sách này và nhãn
proxy (`get_proxies`, một truy vấn) vào giá trị `prepare_import` đã trả. `_gmail_import_result.html` thêm bảng: email → proxy (tên hoặc
`host:cổng`, nước), nhãn "mới", "Chưa có proxy". Bảng tối đa 100 dòng vì D34 giới hạn 100 profile mỗi lần nhập (chốt lúc làm, thay
mức cắt 200 dòng). Phần gắn khai báo `import_input_fields` để route từ chối "cả hai ô trống" trước `prepare_import`, nhờ vậy bảng
hiện cả khi ô Proxy trống.

**Acceptance criteria:**

- [x] Success Criteria 2 của spec: kho có A ("Hoạt động", 1 Gmail), B ("Lỗi"); dán C, D sống (`127.0.0.1:<cổng>:u:p`, máy chủ thử có
      xác thực), E `http://127.0.0.1:<cổng đóng>`, 5 dòng Gmail → C, D "Hoạt động", E "Lỗi"; 5 Gmail "Đang dùng"; Gmail 1–2 nhận C,
      D; Gmail 3–5 mỗi proxy A, C, D thêm một; B, E không nhận; bảng kết quả ghi đúng từng email → proxy.
- [x] Không có proxy sống → mọi dòng "Chưa có proxy", có câu cảnh báo của D34.
- [x] Bảng hiện cả khi ô Proxy trống (giới hạn 100 dòng là của D34, đã có test ở D34); phản hồi không chứa mật khẩu Gmail hay proxy
      (Success Criteria 6).

**Verification:** `uv run pytest tests/integration/profiles/test_gmail_import_proxies.py -q`; gate xanh.

**Phụ thuộc:** Task 4, Task 7.

**Files:** `app/modules/profiles/autosetup.py`, `app/modules/profiles/gmail_extension.py`,
`app/modules/profiles/templates/profiles/_gmail_import_result.html`, `tests/integration/profiles/test_gmail_import_proxies.py`.

**Cỡ:** M.

---

### Checkpoint 3: sau Task 5–8

- [x] Gate xanh (1665 passed). Bộ test trên image Linux **bỏ qua** (2026-12-26): ổ D còn 2,4 GB, như lựa chọn của người dùng cho
      D34 ở Checkpoint 3; D35 không chạm code chỉ chạy trên Linux. Chạy lại khi ổ D có chỗ.
- [x] Success Criteria 1–6 của spec có test integration tương ứng

---

## Phase 4: giao diện, tài liệu, bench

### Task 9: Hai ô cạnh nhau, xếp dọc khi hẹp; nút "Nhập" đang chạy

**Mô tả:** `_import_panel.html` đặt `import_input_template` (ô Proxy, trái) và ô Gmail (phải) trong một lưới; lớp CSS mới cho panel
rộng hơn và lưới hai cột, một cột dưới 720 px. Nút "Nhập" có `hx-disabled-elt="this"` và chỉ báo đang chạy có sẵn.

**Acceptance criteria:**

- [x] Màn hình 1280 px: hai ô cùng hàng; 600 px: ô Proxy nằm trên ô Gmail.
- [x] Trong lúc chờ phản hồi (route giả chậm), nút "Nhập" bị khóa và có chỉ báo; xong thì bảng kết quả hiện.
- [x] Người không có quyền ô Proxy: chỉ một ô Gmail, chiếm cả chiều rộng.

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

- [x] Bốn tài liệu ghi đúng D35, trỏ về `SPEC-amend-d35.md`.
- [x] e2e tự bỏ qua phần bộ chọn Muse khi app không có Muse (chạy được cả trên app không có Muse). Chạy thật ở Task 11.
- [x] Gate xanh (e2e không nằm trong gate, chạy ở Task 11).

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

- [x] e2e xanh trên bench; không có mật khẩu Gmail hay proxy trong log app của lượt nhập. (2026-12-26: merge `d4a6afb` không xung
      đột; test các module liên quan trên code bench 1342 passed; app dựng lại, healthy; e2e 44 passed, 1 skipped, với
      `SC_E2E_ADMIN_PASSWORD` ghi đè như ghi chú bench; log app không có mật khẩu)
- [ ] Người dùng dán danh sách thật trên bench và thấy proxy được chia đúng luật; Gmail mới hiện trong bộ chọn Gmail Muse. (dời sang
      Task 16: người dùng xem D35 trên bench rồi yêu cầu bỏ ô Proxy, xem Sửa đổi 1)
- [x] Khóa bench đã bỏ; chưa push, chưa PR khi người dùng chưa đồng ý.

**Verification:** e2e xanh; người dùng xác nhận trên bench.

**Phụ thuộc:** Task 10.

**Files:** không (chỉ tick plan và todo nếu có sửa).

**Cỡ:** S.

---

### Checkpoint cuối

- [ ] Success Criteria 1–7 của spec đạt
- [ ] Người dùng đồng ý rồi mới push và mở PR (sau PR của D34)

---

## Sửa đổi 1 (2026-12-26): bỏ ô Proxy khỏi panel nhập

Spec: mục "Sửa đổi 1" đầu `SPEC-amend-d35.md` (đã duyệt 2026-12-26). Plan: mục "Sửa đổi 1" cuối `tasks/d35-plan.md`. Làm tiếp trên
nhánh `vu-diep/import-munty-email`, chỉ thêm commit (nhánh đã vào `main` của bench). Lệnh như đầu file. Test của phần bị bỏ thì xóa
cùng phần đó, đúng danh sách dưới đây; test của phần giữ lại thì sửa cho khớp.

### Phase 5: bỏ ô Proxy

### Task 12: Panel nhập chỉ còn ô Gmail; bảng "Proxy của từng Gmail" lấy từ kho

**Mô tả:**

- `gmail_accounts/service.py`:
  - thêm `ImportPart(notes, info)`; `AfterImport` trả `ImportPart`;
  - bỏ `import_input_template`, `import_input_fields`, `prepare_import`, `PrepareImport`, `ExtContext.prepared`.
- `gmail_accounts/routes.py`:
  - `import_submit`: ô trống → 422 `EMPTY_PASTE`; trạng thái lạ → 422; lưu; gọi `after_import`; `part.info` khác None và extension có
    `import_result_template` thì thêm vào `result.sections`;
  - bỏ `EMPTY_BOXES` và `ext_inputs`/`ext_errors` của `_import_panel`;
  - toast luôn là "Đã thêm N tài khoản.".
- `gmail/_import_panel.html`: bỏ khung `.import-boxes` và vòng `ext_inputs`; dấu `*` luôn có; chữ chờ "Đang nhập…".
- `profiles/gmail_extension.py`:
  - `PastedProxies` → `ImportAssignments(made, proxy_labels)`;
  - `after_import` trả `ImportPart`;
  - bỏ `prepare_import`, `_safe_error`, `BAD_HOST` và các import không còn dùng;
  - `EXTENSION` bỏ ba trường của ô.
- `profiles/_gmail_import_result.html`: chỉ còn phần "Proxy của từng Gmail", không nhãn "(mới)". Xóa
  `profiles/_gmail_import_proxies.html`.

Test:

- `tests/integration/profiles/test_gmail_import_proxies.py` đổi tên thành `test_gmail_import_assignments.py` (`git mv`):
  - xóa: `test_only_proxies_are_stored_and_checked`, `test_no_password_of_a_pasted_proxy_is_ever_shown`,
    `test_without_proxies_manage_there_is_no_box_and_sending_one_is_refused`,
    `test_too_many_proxy_lines_are_refused_with_nothing_saved`;
  - thay `test_the_panel_has_the_proxy_box` bằng "panel không có ô proxy" (Success Criteria 1, với admin và nhóm chỉ có
    `gmail.manage`);
  - thay `test_success_criterion_2_live_proxies_go_first_to_the_new_accounts` bằng Success Criteria 2 của sửa đổi (kho A, B, C; gộp
    luôn `test_the_table_shows_up_without_a_pasted_proxy_too`);
  - thêm Success Criteria 4: gửi kèm `proxy_text` có dòng proxy → không proxy nào được thêm, `checker.check` không được gọi, Gmail
    vẫn vào;
  - sửa cho khớp: nhóm không có `profiles.manage`, ô "Tạo profile" tắt, không có proxy sống, kết quả không chứa mật khẩu Gmail.
- `tests/integration/gmail_accounts/test_import_extension.py`:
  - xóa: `test_the_panel_has_the_extension_box`, `test_a_wrong_box_is_refused_and_nothing_is_saved`, `test_only_the_box_is_enough`;
  - thay `test_the_box_is_read_before_any_account_is_saved_and_reaches_after_import` bằng "`info` của `after_import` tới phần kết
    quả của nó; `info` None thì không có phần, nhưng notes vẫn hiện";
  - thay `test_both_boxes_empty_asks_for_a_line_of_either` bằng "ô trống báo `EMPTY_PASTE` cả khi có extension";
  - sửa cho khớp: Gmail sai thì dừng trước extension; không có quyền thì `after_import` không chạy; không extension thì câu cũ.
- `tests/integration/gmail_accounts/test_extension.py` (D34): fake `after_import` trả `ImportPart`.
- `tests/browser/test_gmail_import.py` (dời từ Task 14 lúc làm: test bố cục hai ô sẽ đỏ ngay khi ô Proxy mất, nên phải đi cùng
  commit này): ba test bố cục hai ô thay bằng "một ô, panel độ rộng thường (≤ 480 px), ô Gmail chiếm hết bề ngang"; test nút chờ
  dùng bộ sinh fingerprint chậm thay cho proxy không trả lời.

**Acceptance criteria:**

- [x] `/gmail/import` không có ô "Danh sách proxy" với mọi nhóm quyền; `proxy_text` gửi lên bị bỏ qua (không thêm, không kiểm proxy).
- [x] Kho A ("Hoạt động", 1 Gmail), B ("Hoạt động", 0 Gmail), C ("Lỗi"), dán 3 Gmail → Gmail 1 nhận B, Gmail 2 và 3 mỗi Gmail một
      trong A, B; C không nhận; bảng ghi đúng email → proxy.
- [x] Không còn `prepare_import`, `import_input_`, `PastedProxies`, `proxy_text` trong `app/`; `gmail-accounts` vẫn không import
      `profiles` hay `proxies` (test ranh giới module xanh).

**Verification:** `uv run pytest tests/integration/gmail_accounts tests/integration/profiles tests/unit/test_module_boundaries.py -q`;
rồi gate đầy đủ.

**Phụ thuộc:** Task 1–10.

**Files:** `app/modules/gmail_accounts/{service,routes}.py`, `gmail/_import_panel.html`, `app/modules/profiles/gmail_extension.py`,
`profiles/_gmail_import_result.html`, `profiles/_gmail_import_proxies.html` (xóa); bốn file test trên.

**Cỡ:** M (sáu file nguồn, phần lớn là xóa; phải đi cùng nhau vì ô Proxy được gắn qua chính chỗ gắn bị bỏ).

---

### Task 13: `proxies.import_and_check` bỏ nhánh kiểm cả dòng có ghi loại

**Mô tả:** `proxies/service.py`:
- bỏ tham số `check_known_schemes`, hàm `_match_stored`, cờ `check_all` của `_check_lines`;
- bỏ `ImportResult.new_ids` nếu grep không còn chỗ nào dùng (lúc làm: `ids`, `new_ids`, `alive`, `dead` đều chỉ ô Proxy dùng, nên
  bỏ cả bốn; `ImportResult` về lại ba trường của D34);
- docstring chỉ còn luật của `/proxies`: dòng "Tự nhận" dò loại và giữ kết quả, dòng có ghi loại lưu "Chưa kiểm tra".

`proxies/routes.py` gọi `import_and_check(state, parsed)`.

`tests/integration/proxies/test_import_check.py`:
- xóa `test_new_and_stored_proxies_are_all_checked`, `test_a_stored_proxy_is_found_whatever_type_it_was_stored_with`;
- sửa `test_the_same_proxy_twice_is_listed_and_checked_once` và `test_no_more_proxies_are_checked_at_once_than_the_setting_allows`
  sang dòng "Tự nhận";
- đổi tên `test_without_the_flag_lines_naming_their_type_are_not_checked` thành
  `test_lines_naming_their_type_are_stored_unchecked`;
- `tests/integration/proxies/test_detect_scheme.py` (D35 Task 2): test cuối bỏ các assert về `ids`, `new_ids`, `alive`, `dead`,
  kiểm trạng thái lưu thay vào, đổi tên thành `test_import_and_check_stores_each_proxy_of_the_paste_once`.

**Acceptance criteria:**

- [x] `/proxies` → "Nhập hàng loạt" như cũ: dòng "Tự nhận" sống → "Hoạt động" kèm IP, nước, độ trễ; dòng có ghi loại → "Chưa kiểm tra"
      (test D35 Task 2 và `tests/integration/proxies` xanh).
- [x] Không còn `check_known_schemes`, `_match_stored` trong `app/`.

**Verification:** `uv run pytest tests/integration/proxies -q`; rồi gate đầy đủ.

**Phụ thuộc:** Task 12.

**Files:** `app/modules/proxies/service.py`, `tests/integration/proxies/test_import_check.py`,
`tests/integration/proxies/test_detect_scheme.py` (`routes.py` đã gọi `import_and_check(state, parsed)`, không phải sửa).

**Cỡ:** S.

---

### Checkpoint 5

- [x] Gate xanh; `rg "proxy_text|prepare_import|check_known_schemes|import_input_" app` không ra gì; ranh giới module giữ nguyên
      (2026-12-26: gate `3c3e363` 1662 passed; gate `bea6aae` 1660 passed, coverage 96,67%; hai test của cờ bỏ ở Task 13; chỉ còn
      `proxy_text` là tên hàm của D34 trong `profiles`, không phải ô Proxy)

---

### Phase 6: giao diện, tài liệu, bench

### Task 14: Bỏ CSS của hai ô

**Mô tả:**
- `app.css`: bỏ `.import-boxes` và `.panel:has(.import-boxes > .field + .field)`; giữ `.import-busy`.
- Test trình duyệt đã làm cùng Task 12 (xem ghi chú ở đó). Từ Task 12 không còn phần tử `.import-boxes` nào, nên hai luật này đã
  là code chết.

**Acceptance criteria:**

- [x] Panel nhập có cùng độ rộng với panel thêm một Gmail; không có luật CSS nào nhắc `.import-boxes`.
- [x] Nút "Nhập" hiện "Đang nhập…" khi chờ.

**Verification:** `uv run pytest tests/browser/test_gmail_import.py -q`; rồi gate đầy đủ.

**Phụ thuộc:** Task 12.

**Files:** `app/web/static/css/app.css`, `tests/browser/test_gmail_import.py`.

**Cỡ:** S.

---

### Task 15: Tài liệu và e2e chỉ dán Gmail

**Mô tả:**
- `SPEC-amend-d35.md`: QĐ 4, 5, bảng giao diện, phần "Proxy" của bảng kết quả, hợp đồng, Success Criteria 2 và 5, mỗi chỗ ghi "Bỏ bởi
  Sửa đổi 1"; sửa khối hợp đồng theo `ImportPart`.
- `SPEC-gmail-accounts.md`: bỏ ý ô "Danh sách proxy", ghi chỗ gắn `after_import` → `ImportPart`.
- `SPEC-proxies.md`: chỉ sửa nếu có nhắc nhánh kiểm cả dòng có ghi loại.
- `README.md`: bỏ đoạn "Dán proxy cùng lúc"; ghi proxy nhập ở `/proxies` rồi nhập Gmail.
- `CAPABILITY-MAP.md`: dòng D35 ghi Sửa đổi 1.

`e2e/test_gmail.py`: thay `test_pasting_proxies_beside_gmails_hands_out_only_live_ones` bằng một test chỉ dán Gmail:
- panel không có ô "Danh sách proxy";
- dán 2 Gmail `e2e-<mã>@example.com  p#1` → 2 Gmail "Đang dùng", có profile;
- bảng "Proxy của từng Gmail" có 2 dòng (bench có proxy sống thì là proxy, không thì "Chưa có proxy");
- Gmail mới có trong bộ chọn Gmail Muse (không chọn nó);
- tự dọn Gmail kèm profile.

Lúc làm: bộ chọn Muse chỉ kiểm các Gmail đã nhận proxy (Muse cần profile có proxy), nên e2e vẫn đúng trên bench không có proxy
sống. `SPEC-proxies.md` có nhắc cờ `check_known_schemes`, đã sửa.

**Acceptance criteria:**

- [x] Tài liệu không còn mô tả ô Proxy như đang có; mọi chỗ bị bỏ trỏ về Sửa đổi 1.
- [x] e2e tự bỏ qua phần bộ chọn Muse khi app không có Muse. Chạy thật ở Task 16.
- [x] Gate xanh.

**Verification:** gate xanh; đọc lại diff tài liệu.

**Phụ thuộc:** Task 12–14.

**Files:** `SPEC-amend-d35.md`, `SPEC-gmail-accounts.md`, `SPEC-proxies.md`, `README.md`, `CAPABILITY-MAP.md`, `e2e/test_gmail.py`.

**Cỡ:** S (tài liệu) + S (e2e).

---

### Task 16: Soát trên bench

**Mô tả:** Theo quy tắc một bench:
1. Gate xanh, mọi thứ đã commit.
2. Lấy khóa `~/.claude/bench-locks/support-creatives` bằng một lệnh `mkdir` riêng. Có chủ thì chờ hoặc hỏi; không bao giờ xóa khóa
   của người khác.
3. Ở `D:\support-creatives`: kiểm cây sạch, thử `git merge-tree`, rồi `git switch main` và
   `git merge --no-ff vu-diep/import-munty-email`. Xung đột thì dừng, hỏi.
4. Kiểm ổ D còn chỗ, rồi `docker compose up -d --build app`. Chờ healthy.
5. Chạy e2e (`SC_E2E_ADMIN_PASSWORD` theo ghi chú bench, không in ra). Kiểm log app không có mật khẩu.
6. Bỏ khóa, báo người dùng chỗ cần xem.

**Acceptance criteria:**

- [x] e2e xanh trên bench; log app của lượt nhập không có mật khẩu.
      (2026-12-26: `main` của bench đã có D38 (cookie Muse, chưa vào origin/main), xung đột ở `gmail/_import_panel.html` và
      `gmail_accounts/routes.py`; người dùng chọn gộp cả hai: panel một ô với chữ hướng dẫn 2 và 4 cột của D38, toast "Cập nhật
      mã/cookie" của D38. Merge `49768b5`; test gmail, profiles, proxies trên cây đã merge 603 passed; app dựng lại, healthy;
      e2e 46 passed, 1 skipped (gửi Muse thật); log app không có mật khẩu. PR nào vào origin/main sau thì giải lại hai chỗ đó.)
- [ ] Người dùng dán danh sách Gmail thật trên bench: không có ô proxy, mỗi Gmail mới có profile và proxy sống từ kho, Gmail hiện
      trong bộ chọn Gmail Muse.
- [x] Khóa bench đã bỏ; chưa push, chưa PR khi người dùng chưa đồng ý.

**Verification:** e2e xanh; người dùng xác nhận trên bench.

**Phụ thuộc:** Task 15.

**Files:** không (chỉ tick plan và todo).

**Cỡ:** S.

---

### Checkpoint cuối của sửa đổi

- [ ] Success Criteria 1–7 của Sửa đổi 1 đạt
- [ ] Người dùng đồng ý rồi mới push và mở PR (sau PR của D34)
