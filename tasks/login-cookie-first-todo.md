# Todo: đăng nhập Muse thử cookie đã lưu trước

Plan: `tasks/login-cookie-first-plan.md`. Spec: `SPEC-amend-login-cookie-first.md`.

- [ ] T1: Trang giả hỗ trợ `add_cookies`
  - Acceptance: `MuseContext.add_cookies` thêm cookie vào site; site khai được tên cookie nào làm `/api/session` thành 200; có
    chế độ raise `PlaywrightError`; ghi lại số lần gọi và cookie đã nạp. Test cũ không đổi.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q` (còn xanh)
  - Files: `tests/support/muse_browser.py`

- [ ] T2: `actions.login` thử cookie lưu (làm test trước)
  - Acceptance: `LoginPlan.stored_cookies` (mặc định rỗng, `repr=False`); thứ tự: 200 sẵn → xuất; không 200 + có cookie → lọc
    ba miền, `add_cookies`, `goto`, kiểm → 200 thì xuất; còn lại → `_fill` + `_wait_logged_in` như cũ. `add_cookies` raise
    `PlaywrightError` → rơi về điền. Có test cho 6 tình huống ở Testing Strategy (đã đăng nhập sẵn, cookie sống, cookie hết hạn,
    không có cookie, `add_cookies` lỗi, cả hai đường hỏng).
  - Verify: `uv run pytest tests/unit/muse_login/test_actions_login.py -q`
  - Files: `app/modules/muse_login/actions.py`, `tests/unit/muse_login/test_actions_login.py`

- [ ] T3: `_login_plan` nạp cookie đã giải mã
  - Acceptance: plan có `stored_cookies` từ `read_cookies`; giải mã lỗi (khóa đổi, dữ liệu hỏng) → rỗng, không raise, không log
    giá trị. Sau `_forget_cookies` thì rỗng.
  - Verify: `uv run pytest tests/integration/muse_login/test_ensure_cookies.py -q`
  - Files: `app/modules/muse_login/service.py`, `tests/integration/muse_login/test_ensure_cookies.py`

- [ ] T4: Tích hợp mọi đường + log
  - Acceptance: (a) `ensure_cookies` từ trạng thái `expired` có cookie lưu còn sống → không bước điền, `live`, `cookies_at` mới;
    (b) `run_after_open` (mở tay) giống vậy; `actor=None` vẫn không chạy hook; (c) recovery `muse_session_broken`: bước `login`
    đi thẳng đường điền (không nạp cookie); (d) cookie hết hạn → điền → cookie mới thay cookie cũ trong database; (e) cả hai
    hỏng → `login_failed` với lý do của đường điền, cookie cũ còn; (f) `caplog` không có cookie, mật khẩu.
  - Verify: `uv run pytest tests/integration/muse_login tests/unit/muse_login -q`
  - Files: `tests/integration/muse_login/test_after_open.py`, `test_ensure_cookies.py`, `test_recover.py`

- [ ] T5: Ghi chú spec cũ + gate
  - Acceptance: `SPEC-muse-login.md` giả định 2 và 6 trỏ tới spec mới; gate đầy đủ xanh, coverage ≥ 80%; commit trên nhánh ticket.
  - Verify: `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
  - Files: `SPEC-muse-login.md`

- [ ] T6: Bench (luật một bench; sau khi T1–T5 xong và đã commit)
  - Acceptance: lấy lock, `git switch main`, `git merge --no-ff` nhánh ticket, restart nếu cần; Gmail thật có cookie `live`:
    bấm "Delete browsing data" trong profile, đóng, Mở lại → muse.ai đã đăng nhập, không điền mật khẩu. Nhả lock.
  - Verify: tay trên bench; báo người dùng chỗ cần nhìn.
  - Files: không
