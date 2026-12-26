# Todo D38

Plan: `tasks/d38-plan.md`. Spec: `SPEC-amend-d38.md`. Mỗi task: test trước, chạy test của module, commit theo pathspec.

## Tình trạng (2026-12-26)

- T1–T11 xong, mỗi task một commit theo pathspec. CP-A và CP-B chạy ở worktree gate (`chat-scratch/…/d38/gate`).
- Phiên "login-cookie-first" commit `c7f1981` lúc 11:39 trên cùng nhánh. Commit đó **cuốn theo phần lớn code T6** đang chưa commit
  của D38 (routes `cookie_texts`, `_row.html`, `_table.html`, CSS, `test_list.py`). Nội dung giống hệt bản D38 viết, nên nhánh
  đúng; commit T6 `a29e3a5` chỉ còn phần còn lại. Không viết lại lịch sử.
- Pha B làm sau `c7f1981` (đề xuất 6). Kết quả thử đi qua `LoginPlan.seed_report`, không qua `LoginResult` như bản nháp (spec đã
  sửa theo).
- T10: không build image mới (ổ D còn 2,5 GB). Chạy trong image có sẵn `support-creatives:test-antidetect` với code mount chỉ
  đọc, không mạng, không publish cổng: test mới xanh. Test cũ `test_login_reset_and_logout_on_a_real_browser` đỏ một lần
  (chờ đăng nhập 10 giây khi Camoucat khởi động nguội), rồi xanh 2 lần liền; trên `ae12d32` cũng xanh.

Lệnh test theo module (trong worktree ticket):
`uv run pytest tests/unit/gmail_accounts tests/integration/gmail_accounts tests/integration/test_migrations.py -q`

## Pha A: gmail-accounts

- [x] T1: Cột mới và model
  - Acceptance: migration `0016` thêm 4 cột (lên, xuống, lên lại được); `GmailAccount` có `extra_code_encrypted`,
    `cookies_encrypted`, `cookie_state`, `cookie_tried_at`, cùng `has_extra_code`, `has_cookie`, `cookie_state_label`;
    `COOKIE_STATES`; repr không lộ bí mật.
  - Verify: `uv run pytest tests/integration/test_migrations.py tests/integration/gmail_accounts/test_models.py -q`
  - Files: `migrations/versions/0016_gmail_cookie.py`, `app/modules/gmail_accounts/models.py`, `tests/integration/test_migrations.py`,
    `tests/integration/gmail_accounts/test_models.py`

- [x] T2: Đọc cookie (logic thuần)
  - Acceptance: `cookie_text.parse` nhận JSON (Playwright, Cookie-Editor, EditThisCookie) và chuỗi `tên=giá trị; …` (gán miền
    theo tên); lỗi `CookieTextError` có chữ tiếng Việt không chứa giá trị; tối đa 20.000 ký tự, 1–200 cookie.
  - Verify: `uv run pytest tests/unit/gmail_accounts/test_cookie_text.py -q`
  - Files: `app/modules/gmail_accounts/cookie_text.py`, `tests/unit/gmail_accounts/test_cookie_text.py`

- [x] T3: Đọc dòng 4 cột
  - Acceptance: từ 3 dấu `|` trở lên thì đọc `email|mật khẩu|mã|cookie`, cookie là phần còn lại; mã tối đa 500 ký tự; cookie đọc
    được hoặc trống; ít dấu `|` hơn thì đọc như cũ; mọi test cũ của `test_parsing.py` không sửa vẫn xanh; nhãn dòng lỗi chỉ là
    email.
  - Verify: `uv run pytest tests/unit/gmail_accounts/test_parsing.py -q`
  - Files: `app/modules/gmail_accounts/parsing.py`, `tests/unit/gmail_accounts/test_parsing.py`

- [x] T4: Nhập: thêm mới và cập nhật
  - Acceptance: Gmail mới lưu mã và cookie (mã hóa, `untried`); Gmail đã có + dòng có mã/cookie thì cập nhật và đếm "Cập nhật
    mã/cookie"; không có thì "Trùng"; kết quả ghi "Thêm mới N (M có cookie)"; panel nhập có dạng 4 cột và giới hạn mật khẩu;
    toast nói cả số cập nhật; D34 chỉ nhận Gmail mới.
  - Verify: `uv run pytest tests/integration/gmail_accounts -q`
  - Files: `app/modules/gmail_accounts/service.py`, `routes.py`, `templates/gmail/_import_panel.html`, `_import_result.html`,
    `tests/integration/gmail_accounts/test_import.py`

- [x] T5: Panel Thêm/Sửa và panel Đăng nhập
  - Acceptance: ô "Mã kèm theo" (mật khẩu) và "Cookie Muse" (ô văn bản) không bao giờ điền sẵn; để trống là giữ; có ô bỏ mã, bỏ
    cookie; cookie hỏng báo lỗi ở ô; cookie mới thì về "Chưa thử"; chữ dưới ô ghi số cookie và tình trạng; panel Đăng nhập hiện
    mã có nút sao chép; HTML của panel không chứa mã hay cookie.
  - Verify: `uv run pytest tests/integration/gmail_accounts -q`
  - Files: `service.py`, `routes.py`, `templates/gmail/_panel.html`, `_login.html`, `tests/integration/gmail_accounts/test_edit.py`,
    `test_reveal.py`

- [x] T6: Bảng danh sách
  - Acceptance: bỏ cột "Email khôi phục" và "2FA"; cột "Cookie" sau "Trạng thái": có `gmail.reveal` thì 16 ký tự đầu, phần tử ẩn
    chứa bản đầy đủ và nút sao chép; chỉ `gmail.view` thì "Có", không ký tự nào; không cookie thì "—"; bộ lọc "2FA" vẫn chạy;
    bấm nút sao chép trên trình duyệt thật thì clipboard có cookie nguyên văn.
  - Verify: `uv run pytest tests/integration/gmail_accounts/test_list.py tests/browser/test_gmail_import.py -q`
  - Files: `routes.py`, `templates/gmail/_table.html`, `_row.html`, `tests/integration/gmail_accounts/test_list.py`,
    `tests/browser/test_gmail_cookie.py`

- [x] T7: Hợp đồng cho muse-login
  - Acceptance: `untried_cookies` trả danh sách đã đọc khi `untried`, `[]` khi không có, đã thử, hoặc đọc không ra;
    `record_cookie_try` ghi `used`/`dead` và giờ thử, Gmail đã xóa thì không lỗi.
  - Verify: `uv run pytest tests/integration/gmail_accounts/test_service.py -q`
  - Files: `service.py`, `tests/integration/gmail_accounts/test_service.py`

- [x] CP-A: gate đầy đủ xanh ở worktree gate (`ruff check`, `ruff format --check`, `pytest --cov` ≥ 80%). `5b95d33`: 2123 passed, 26 skipped, coverage 97,43%.

## Pha B: muse-login (sau khi phiên login-cookie-first đã commit)

- [x] T8: Action đăng nhập dùng cookie đi kèm
  - Acceptance: `LoginPlan.seed`; sau phiên đang có và cookie đã lưu thì nạp cookie đi kèm; 200 thì `used`, không gõ gì; khác 200
    thì gỡ đúng cookie đã nạp, gõ mật khẩu như cũ, `dead`; mật khẩu lỗi thì `LoginFailed.seed_outcome == "dead"`; không có cookie
    đi kèm thì không đổi hành vi. Trang giả nhận `clear_cookies` có bộ lọc.
  - Verify: `uv run pytest tests/unit/muse_login -q`
  - Files: `app/modules/muse_login/actions.py`, `tests/support/muse_browser.py`, `tests/unit/muse_login/test_actions_login.py`

- [x] T9: Service ghi kết quả thử
  - Acceptance: `_login_plan` lấy `untried_cookies`; `ensure_cookies`, `run_after_open`, bước `login` của chuỗi chữa lỗi ghi
    `record_cookie_try`, kể cả khi đăng nhập lỗi; chữ báo bước "(thử cookie đi kèm)"; đã thử thì lần sau không nạp; log không có
    bí mật.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q`
  - Files: `app/modules/muse_login/service.py`, `tests/integration/muse_login/test_ensure_cookies.py`, `test_after_open.py`,
    `test_recover.py`

- [x] T10: Test Linux cho add_cookies và clear_cookies có bộ lọc
  - Acceptance: trên Camoucat thật, nạp cookie `.facebook.com` và `__Host-`, gỡ theo tên, miền, đường dẫn thì chỉ những cookie
    đó mất.
  - Verify: image test Linux, nếu ổ D đủ chỗ; không thì ghi rõ là chưa chạy.
  - Files: `tests/linux/test_muse_login.py`

- [x] T11: Tài liệu và e2e
  - Acceptance: `SPEC-gmail-accounts.md`, `SPEC-muse-login.md` trỏ tới D38; `CAPABILITY-MAP.md` có dòng D38; README nói dạng
    4 cột; `e2e/test_gmail.py` dán một dòng 4 cột giả, xem kết quả, cột Cookie, tình trạng ở panel Sửa; spec D38 đổi trạng thái
    "đã duyệt".
  - Verify: đọc lại; `uv run ruff check .`
  - Files: các file trên

- [x] CP-B: gate đầy đủ xanh ở worktree gate. `e913801` (gồm bản sửa "dán lại cùng danh sách"): 2145 passed, 27 skipped.

- [x] T12: Bench (quy tắc một bench)
  - Acceptance: lấy lock, `git switch main`, `git merge --no-ff` nhánh ticket (xung đột thì dừng hỏi), migration chạy, restart
    app, `e2e/test_gmail.py` xanh, nhả lock, báo người dùng chỗ xem. Đăng nhập Meta thật chỉ khi người dùng đồng ý.
  - Verify: e2e trên bench; xem trang `/gmail`.
  - Files: không

## Kết quả T12 (2026-12-26, lock 14:10–14:31)

- Merge vào bench `main`: `cd68418` (xung đột chỉ ở `CAPABILITY-MAP.md`; người dùng chọn giữ dòng D35 mới của bench và thêm
  dòng D38 sau nó), rồi `5e9e39e`, `71bc31e`, `61589b8` cho ba bản sửa e2e. App build lại, healthy, migration `0016 (head)`.
- Ba bản sửa e2e, đều chỉ ở test: cấp quyền clipboard trước khi kiểm nút sao chép (localhost là trang bảo mật, Chromium không
  đầu cần quyền); chờ panel trượt ra; chờ panel mở hẳn (nội dung vào panel đang ẩn, panel mở ở `htmx:afterSettle`) rồi mới
  bấm Escape.
- `e2e/test_gmail.py`: 8 passed. Toàn bộ e2e: 47 passed, 2 skipped (bench không ở chế độ stream; gửi Muse thật cần
  `SC_E2E_MUSE_GMAIL`). Đã xóa 7 tài khoản giả `e2e-…-k@example.com` của các lần chạy đỏ.
- Chưa đăng nhập Meta thật bằng một dòng thật (câu hỏi mở 5: chờ người dùng chọn Gmail).

## Sau T12: dòng 3 cột (2026-12-26, lock 14:51–14:54)

- File thật `Downloads\import_email.txt` có 8 dòng `email|mật khẩu|cookie`, không có mã. D38 bản đầu báo lỗi cả 8 dòng
  ("Mật khẩu tối đa 200 ký tự"). Người dùng duyệt hai đề xuất: nhận dòng 3 cột khi cột cuối là cookie (từ 2 cookie, hoặc JSON);
  chuỗi `tên=giá trị` có cookie `hatch_*` thì cả chuỗi thuộc `.muse.ai`. Commit `8b9906a`; gate 2157 passed, 27 skipped.
- Bench: merge `a341e42` (cùng xung đột `CAPABILITY-MAP.md`, gỡ đúng như người dùng đã chọn lần trước), build lại, healthy,
  `e2e/test_gmail.py` 8 passed (có dòng 3 cột). Kiểm file thật bằng script chỉ đếm: cả 8 dòng đọc được, 8 cookie mỗi dòng,
  tất cả thuộc `.muse.ai`.
