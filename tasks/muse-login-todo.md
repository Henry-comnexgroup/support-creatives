# Todo: muse-login

Plan: `tasks/muse-login-plan.md`. Spec: `SPEC-muse-login.md`.
Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`.

- [x] **T0: Đưa nhánh lên `origin/main` và commit spec** (XS)
  - Acceptance: nhánh `vu-diep/select-gmail-per-chat` chứa `origin/main` mới nhất; một commit docs gồm `CAPABILITY-MAP.md`,
    3 spec Muse và plan/todo này; `CAPABILITY-MAP.md` có cả D26–D31 của `origin/main` lẫn mục D32.
  - Verify: `git merge-base --is-ancestor origin/main HEAD`; `git log --oneline origin/main..HEAD` chỉ có commit docs;
    `uv run pytest -q` xanh
  - Files: `CAPABILITY-MAP.md`, `SPEC-muse-login.md`, `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`, `tasks/muse-login-*.md`
  - Dependencies: không

- [x] **T1: Khung module và bảng `muse_accounts`** (M)
  - Acceptance:
    - `git mv app/modules/login app/modules/muse_login`; `register(app)` nạp model; module nằm trong `MODULES` ngay sau
      `browser_runtime`;
    - migration `0012_muse_login` nối sau `0011` của `origin/main`: upgrade tạo đủ cột, downgrade xóa bảng;
    - xóa Gmail thì dòng `muse_accounts` bị xóa theo (CASCADE); app khởi động bình thường.
  - Verify: `uv run pytest tests/integration/test_migrations.py tests/integration/muse_login -q`
  - Files: `app/modules/muse_login/{__init__,models}.py`, `app/modules/__init__.py`, `migrations/versions/0012_muse_login.py`,
    `app/modules/browser_runtime/service.py` (đường import trong `_start_login`), `tests/integration/muse_login/test_models.py`
  - Dependencies: T0

- [x] **T2: Logic thuần: điều kiện Gmail, cookie, nhãn trạng thái** (M)
  - Acceptance:
    - `eligibility`: "Chưa dùng"/"Đang dùng" được; "Cần xác minh"/"Bị khóa" không; không thuộc profile; profile có 2 Gmail; profile
      chưa có proxy; proxy dùng chung vẫn được. Mỗi trường hợp có đúng câu lý do của spec;
    - `cookies`: chỉ giữ `muse.ai`, `meta.com`, `facebook.com`; thiếu `hatch_sess` thì lỗi; mã hóa rồi giải mã ra đúng danh sách;
      giữ đủ trường `parse_cookies` của TOOL-MUSE đọc;
    - nhãn bốn trạng thái; mốc hết lượt đã qua thì hết bị chặn.
  - Verify: `uv run pytest tests/unit/muse_login -q`
  - Files: `app/modules/muse_login/{eligibility,cookies}.py`, `tests/unit/muse_login/{test_eligibility,test_cookies}.py`
  - Dependencies: T0 (song song với T1)

- [x] **T3: Trang muse.ai giả và action đăng nhập** (M)
  - Acceptance:
    - `tests/support/muse_browser.py`: context/page/locator giả cắm qua `FakeLauncher(context_factory=...)`: `evaluate` trả mã
      `/api/session` theo kịch bản (kể cả lỗi "context destroyed"), `cookies()`, chữ, hiện sau N lần kiểm, hết khóa sau N lần
      kiểm, không có phần tử, `first`/`last`, `close()`; ghi lại thứ tự bấm/điền;
    - `actions.py`: `session_status` (fetch trong tab, thử lại), `require_session`, `visible` (lỗi nêu mã XPath), `login`: các
      bước của người dùng cho đúng email, chờ phiên 200 tối đa 60 giây, `login.error_login` → `LoginFailed` mang chữ của thông
      báo, trả cookie đã lọc;
    - phiên 200 ngay từ đầu thì không điền gì.
  - Verify: `uv run pytest tests/unit/muse_login/test_actions_login.py -q` (chạy action trên context giả, không cần runtime)
  - Files: `app/modules/muse_login/actions.py`, `tests/support/muse_browser.py`, `tests/unit/muse_login/test_actions_login.py`
  - Dependencies: T2

- [x] **T4: Service đăng nhập: `ensure_cookies`** (M)
  - Acceptance:
    - success criteria 1–5 với launcher giả: lưu cookie mã hóa (`live`); `live` thì trả ngay, không mở trình duyệt; sau
      `mark_expired` thì đăng nhập lại; mật khẩu sai → `login_failed`; không đủ điều kiện → `NotEligible`;
    - `eligible_accounts(db, cipher)`, `muse_account(db, cipher, id)`, `set_blocked`, `on_stage`;
    - khóa theo Gmail: hai lời gọi cùng lúc chỉ đăng nhập một lần;
    - `_profile_open`: tự mở thì tự đóng và chờ đóng xong, kể cả khi lỗi; profile đang chạy từ trước thì để nguyên;
    - không có cookie hay mật khẩu trong log (`caplog`).
  - Verify: `uv run pytest tests/integration/muse_login -q`
  - Files: `app/modules/muse_login/service.py`, `tests/integration/muse_login/{conftest,test_ensure_cookies}.py`
  - Dependencies: T1, T3

- [x] **T5: `_start_login` và `start_login`** (M)
  - Acceptance:
    - `browser_runtime`: `register_after_open(hook)`; `open_profile` gọi `_start_login` chỉ khi lệnh mở được nhận **và** có
      `actor`; `_start_login` chạy các hook trong luồng `login-<id>`; không còn import `muse_login`;
    - `run_after_open`: phiên 200 → xuất và lưu cookie mới; 401 → đăng nhập; không đủ điều kiện → chỉ ghi log; không bao giờ raise,
      profile vẫn "Đang chạy";
    - `actor=None` thì không có hook nào chạy;
    - `start_login` trả ngay; gọi lần hai khi đang chạy thì trả False; `login_running` đúng; lỗi ghi `login_failed`;
    - bỏ `main`, `run_after_open` cũ và `active_gmails_of_profile` trong file của người dùng (đã có bản mới thay); test của
      `browser_runtime` vẫn xanh.
  - Verify: `uv run pytest tests/integration/muse_login tests/integration/browser_runtime -q`
  - Files: `app/modules/browser_runtime/service.py`, `app/modules/muse_login/{__init__,service}.py`,
    `tests/integration/muse_login/{test_after_open,test_start_login}.py`
  - Dependencies: T4

### Checkpoint 1: sau T1–T5
- [x] Gate xanh, coverage ≥ 80%; success criteria 1–6 có test và xanh (1586 passed, 96,6%)

- [x] **T6: Đăng xuất** (S)
  - Acceptance:
    - `actions.logout`: tab mới (đóng trong `finally`) → kiểm phiên → `settings.settings` → chờ `logout.logout` → bấm → chờ tối
      đa 15 giây cho phiên hết 200;
    - `service.logout`: khóa, điều kiện Gmail, đọc XPath trước khi mở trình duyệt; xong thì xóa cookie, trạng thái `none`;
    - chưa đăng nhập → `NotLoggedIn`, không bấm gì, đang `live` thì thành `expired`; không thấy phần tử → `ActionFailed` nêu mã;
      vẫn đăng nhập sau 15 giây → `ActionFailed`, cookie vẫn còn;
    - đăng xuất trên profile do module mở không kéo theo lần đăng nhập tự động nào.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q`
  - Files: `app/modules/muse_login/{actions,service}.py`, `tests/unit/muse_login/test_actions_logout.py`,
    `tests/integration/muse_login/test_logout.py`
  - Dependencies: T5

- [x] **T7: Reset agent** (M)
  - Acceptance:
    - `agent_name_from`: "Reset Muse" → "Muse"; "  Reset  Jelly Bean " → "Jelly Bean"; "Reset", "Delete Muse", "reset Muse" → lỗi;
    - `actions.reset`: Settings → Data controls → đọc chữ của `settings.reset_muse` (phần tử đầu) → bấm → điền tên vào
      `settings.input_agent_name` → chờ phần tử **cuối** của `settings.button_reset` hết khóa (10 giây) → bấm → chờ ô tên biến mất
      (15 giây); trả tên agent;
    - chữ không bắt đầu bằng "Reset" → không bấm `settings.reset_muse`; nút khóa quá 10 giây → không bấm; hết khóa sau 2 lần kiểm
      → bấm được; cookie và trạng thái không đổi.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q`
  - Files: `app/modules/muse_login/{actions,service}.py`, `tests/unit/muse_login/{test_agent_name,test_actions_reset}.py`,
    `tests/integration/muse_login/test_reset.py`
  - Dependencies: T6

- [x] **T8: Lệnh dev `app.tools.muse` và README** (S)
  - Acceptance: `login|logout|reset --email`; in từng bước và kết quả (trạng thái, tên agent); lỗi thì in lý do và thoát mã 1;
    email không có → báo rõ; không in cookie hay mật khẩu; README có mục Muse ghi ba lệnh và điều kiện "profile phải đang tắt".
  - Verify: `uv run pytest tests/integration/muse_login/test_tool.py -q` (chạy thật trên launcher giả, cần database nên nằm ở integration)
  - Files: `app/tools/muse.py`, `README.md`, `tests/unit/muse_login/test_tool.py`
  - Dependencies: T7

- [x] **T9: Test Linux với Camoucat thật** (M)
  - Acceptance: server tạm trên `127.0.0.1` có trang giả với form đăng nhập (đúng các `data-pel-click`), Settings → Log out,
    Settings → Data controls → "Reset Muse" → hộp xác nhận (nút Reset khóa tới khi tên khớp; có hai nút cùng khớp XPath hiện tại),
    và `/api/session` trả 200 hoặc 401 theo cookie. Cả ba action chạy đúng trên Camoucat thật; `fetch` trong tab trả đúng mã.
  - Verify: `docker build --target test -t support-creatives:test .` rồi `docker run --rm --shm-size=1g support-creatives:test`
    (container tạm, không mở cổng)
  - Files: `tests/linux/test_muse_login.py`, `tests/linux/muse_site/index.html`
  - Dependencies: T7 (song song với T8)

### Checkpoint 2: sau T6–T9
- [x] Gate và test Linux xanh; success criteria 1–10 có test; mọi thay đổi đã commit (gate 1590 passed, 97,7%; Linux 14 passed)

- [x] **T10: Soát trên bench** (theo luật một bench của người dùng)
  - **Kết quả 2026-12-25**, Gmail #1 (profile "test"), người dùng duyệt soát đủ ba việc:
    - bench lấy `8aad6ca` (không lấy đầu nhánh, vì nhánh đã có B1–B3 của muse-bridge), rồi bản sửa `vu-diep/muse-login-t10`;
      hai thay đổi tay trên bench (bỏ comment `_start_login`, xóa `login/__init__.py`) lưu ở
      `D:\support-creatives\var\bench-manual-start-login-2026-12-25.patch` rồi trả về bản đã commit (người dùng duyệt);
    - bấm Mở trên `/profiles`: tự đăng nhập, `live`, có `hatch_sess`;
    - lần soát đầu thấy `settings.settings` (nút ≡ ở dock) chỉ mở menu; thêm bước `settings.menu_settings`
      (`//*[@role="menuitem"][@data-pel-click="settings_nav_click"]`, tạo trên `/xpaths`), commit `458a1db`, người dùng duyệt;
    - `settings.button_reset` trong hộp thật chỉ khớp một nút; vẫn thu hẹp thành
      `//*[@role="dialog"]//button[.//*[starts-with(normalize-space(text()), "Reset")]]` (lịch sử giữ bản cũ);
    - reset: agent "a1" được đặt lại. Lần chạy đầu báo "Không thấy settings.settings sau 10 giây" (chưa bấm gì), chạy lại thì
      được; không lặp lại ở các lần sau;
    - đăng xuất: `none`, reset ngay sau đó bị từ chối "chưa đăng nhập"; đăng nhập lại bằng mật khẩu: `live`, 16 cookie;
    - e2e 40/40 xanh trên bench.
  - Trước khi làm: hỏi bạn dùng Gmail thật nào (reset xóa agent của Gmail đó, đăng xuất làm mất phiên của nó).
  - Các bước:
    - lấy khóa `~/.claude/bench-locks/support-creatives`;
    - trong `D:\support-creatives`: `git switch main`, `git merge --no-ff vu-diep/select-gmail-per-chat` (xung đột thì dừng, hỏi
      bạn);
    - `docker compose up -d --build` (entrypoint chạy migration `0012`), chờ app healthy.
  - Acceptance:
    - bấm Mở profile của Gmail đó: sau "Đang chạy", dòng `muse_accounts` thành `live` và có `hatch_sess` (chỉ đọc tên cookie,
      không in giá trị);
    - tắt profile, chạy `app.tools.muse reset`: hộp xác nhận đóng, agent được đặt lại, Gmail vẫn đăng nhập. Soát DOM hộp xác nhận,
      thu hẹp `settings.button_reset` trên trang `/xpaths` (lịch sử giữ lại để "Dùng lại");
    - chạy `app.tools.muse logout`: mở lại muse.ai thấy trang đăng nhập; dòng thành `none`;
    - bộ e2e hiện có vẫn xanh trên bench;
    - bỏ khóa; báo bạn xem gì trên http://localhost:8000; cập nhật trạng thái ở `CAPABILITY-MAP.md` và todo này.
  - Sửa lỗi: làm trên nhánh ticket ở worktree, chạy gate, rồi merge lại vào `main` local.
  - Dependencies: T8, T9
