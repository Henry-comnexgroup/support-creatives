# Tasks: muse-recovery (kế hoạch ở `tasks/muse-recovery-plan.md`)

- [x] T1: `errors.py` thêm `RecoveryFailed(step, reason)` và `UnknownErrorKind`; `recovery.py` có `STEPS`, `RECOVERIES`
      (`muse_session_broken` = reset_agent, logout, clear_browser_cookies, login), `steps_for(kind)`.
  - Acceptance: `steps_for` trả đúng chuỗi; kind lạ → `UnknownErrorKind`; mọi tên trong `RECOVERIES` có trong `STEPS`.
  - Verify: `uv run pytest tests/unit/muse_login/test_recovery.py -q`
  - Files: app/modules/muse_login/errors.py, recovery.py, tests/unit/muse_login/test_recovery.py

- [x] T2: `actions.clear_browser_cookies(context)` xóa mọi cookie của context (không cần XPath); mở rộng `MuseContext` giả.
  - Acceptance: sau khi chạy, `context.cookies()` rỗng; không đụng tab của người dùng.
  - Verify: `uv run pytest tests/unit/muse_login/test_actions_clear_cookies.py -q`
  - Files: app/modules/muse_login/actions.py, tests/support/muse_browser.py, tests/unit/muse_login/test_actions_clear_cookies.py

- [x] T3: Refactor `service.py`: `logout`, `reset_agent`, `ensure_cookies` gọi các hàm `_do_*` chạy trên runtime đã mở và khóa đã giữ.
  - Acceptance: hành vi và thông báo cũ không đổi; mọi test `muse_login` hiện có vẫn xanh.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q`
  - Files: app/modules/muse_login/service.py

- [x] T4: `service.recover(app, gmail_id, kind, on_stage)`: một khóa, một lần mở profile, chạy từng bước, dừng tại bước lỗi,
      ghi `login_failed` kèm nhãn bước, ném `RecoveryFailed`; thành công thì Gmail `live` với cookie mới.
  - Acceptance: tiêu chí 1, 2, 3, 4 của spec (gồm test loại lỗi giả chỉ thêm một dòng bảng; hai `recover` cùng Gmail không song song).
  - Verify: `uv run pytest tests/integration/muse_login/test_recover.py -q`
  - Files: app/modules/muse_login/service.py, tests/integration/muse_login/test_recover.py

- [x] T5: CLI `python -m app.tools.muse recover --kind ... --email ...`; thêm phần "muse-recovery" vào `SPEC-muse-login.md`
      (một dòng trỏ sang spec mới) và README nếu có mục lệnh.
  - Acceptance: in từng bước và kết quả, không in cookie/mật khẩu; kind lạ in lỗi và thoát mã khác 0.
  - Verify: `uv run pytest tests/integration/muse_login/test_tool.py -q` và `uv run ruff check . && uv run ruff format --check .`
  - Files: app/tools/muse.py, tests/integration/muse_login/test_tool.py, SPEC-muse-login.md
