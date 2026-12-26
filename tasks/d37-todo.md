# Todo: D37: Gmail bị Meta chặn xác minh tự sang "Cần xác minh"; xem và thao tác trình duyệt profile qua web

Plan: `tasks/d37-plan.md`. Spec: `SPEC-amend-d37.md`. Nhánh `vu-diep/muse-checkpoint`, cắt từ `origin/main` (`3644fe1`).

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`. Task chạm `tools/tool-muse`
chạy thêm `uv run --directory tools/tool-muse pytest -q ; uv run --directory tools/tool-muse ruff check . ; uv run --directory
tools/tool-muse ruff format --check .`. Không nối lệnh gate bằng `| tail`, vì nó giấu mã thoát.

Trước mỗi commit: soát diff, không để email, IP, cookie hay token của bench lọt vào (repo public).

## Phần 0: Spike

- [x] **T1: Spike S6** (S): Camoucat vẽ lên Xvfb của app, x11vnc phục vụ màn hình đó. Kết quả ở `tasks/d37-spike.md`: đạt;
  màn hình ảo cố định 1920×1080; khoảng 110 MB RAM mỗi trình duyệt stream; image thêm khoảng 20 MB
  - Acceptance: trả lời được năm câu, ghi vào `tasks/d37-spike.md`:
    - (a) Camoucat mở có cửa sổ trên `Xvfb :N` do script chạy (`-displayfd`), với `virtual_display=":N"`, `headless=False`, vân tay
      sinh mới, profile tạm. Ghi lại: cửa sổ rộng bao nhiêu so với màn hình; `screen.width/height` trong trang có khớp vân tay
      không;
    - (b) `x11vnc -display :N -localhost -rfbport P -shared -forever -nopw` chạy được. Một client Python tối thiểu đọc được dòng
      chào `RFB 003.00x` và kích thước trong ServerInit, và kích thước đó bằng kích thước Xvfb;
    - (c) chi phí: dung lượng gói `xvfb x11vnc` (apt báo), RSS của Xvfb và x11vnc khi có một trình duyệt, thời gian khởi động;
    - (d) `context.close()`: Firefox thoát, còn Xvfb và x11vnc vẫn chạy cho tới khi script tắt chúng. Tức là app phải tự tắt;
    - (e) không có trình quản lý cửa sổ thì cửa sổ nằm đâu, và một popup (`window.open`) hiện ra sao.
  - Cách làm:
    - script nháp ở chat-scratch `d37/s6.py`, không vào repo;
    - chạy trong container bỏ đi từ image bench, không publish cổng:
      `docker run --rm --user root -v <scratch>/d37:/s6:ro --entrypoint bash support-creatives:runtime -c "apt-get update && apt-get install -y --no-install-recommends xvfb x11vnc && su app -s /bin/bash -c 'cd /tmp && python /s6/s6.py'"`;
    - không đi qua proxy, chỉ mở trang trống và `about:` (không cần mạng ngoài, ngoài apt);
    - kiểm ổ D còn trống trước khi chạy; container tự xóa khi xong.
  - Verify:
    - `tasks/d37-spike.md` có (a) tới (e);
    - không có email hay IP trong tệp;
    - `docker ps -a` không còn container của spike.
  - Files: `tasks/d37-spike.md`; nếu kết quả khác plan thì sửa plan và spec
  - Dependencies: không

### Checkpoint 0

- [x] (a) và (b) đạt, làm tiếp Phần C. (Nếu hỏng thì dừng Phần C, báo người dùng, hỏi có chuyển sang phương án ảnh chụp kèm chuyển cú bấm không. Phần A vẫn
  làm.)

## Phần 1: nhận ra checkpoint và tự chuyển "Cần xác minh"

- [x] **T2: `muse_login` nhận ra checkpoint lúc đăng nhập** (M): gate 1844 passed, coverage 97,5%; sau đó sửa 2 dòng
  ruff, và cho test "đi ngang qua trang Meta" một mốc `held` dài để không phụ thuộc đồng hồ
  - Acceptance:
    - `errors.py` có `Checkpoint(LoginFailed)` với `reason` là `"checkpoint"` hoặc `"code"`, cùng hai câu của spec (giả định 2);
    - `_FETCH_STATUS` trả `{status, bodyStatus}` (`bodyStatus` là trường `status` của JSON, hoặc `null`). `_status()` vẫn trả mã
      HTTP. Hàm mới `_session(page) -> (int | None, str | None)`;
    - `_wait_logged_in`, theo thứ tự mỗi vòng:
      - lỗi trên form → `LoginFailed`, như cũ;
      - tab ở `auth.meta.com/checkpoints/…` → `Checkpoint("checkpoint")` ngay;
      - tab ở `auth.meta.com` đường dẫn khác, giữ quá `timing.step` giây → `Checkpoint("code")`;
      - 200, `bodyStatus != "unavailable"` và tab không ở `auth.meta.com` → xong;
      - quá `timing.login` → `LoginFailed`, như cũ;
    - `login()`, bước kiểm đầu: 200 mà `bodyStatus == "unavailable"` thì không coi là đã đăng nhập. Nếu tab đã nằm ở `auth.meta.com`
      thì ném `Checkpoint` mà không điền lại form (điền lại sẽ khiến Meta gửi thêm mã);
    - `require_session` (đăng xuất, reset) không đổi.
  - Cách làm: `tests/support/muse_browser.py` thêm vào `MuseSite`:
    - `session_body` cho `fetch`;
    - địa chỉ trang có thể đặt (`url`);
    - hai cảnh có sẵn: `checkpoint_after_confirm()` và `code_page_after_confirm()`.
  - Verify:
    - unit: đọc nội dung phiên (`assigned`, `unavailable`, không phải JSON);
    - unit: đăng nhập gặp checkpoint, gặp trang nhập mã, đăng nhập bình thường; cookie dở không đi qua bước kiểm đầu;
    - gate.
  - Files: `app/modules/muse_login/actions.py`, `app/modules/muse_login/errors.py`, `tests/support/muse_browser.py`,
    `tests/unit/muse_login/test_actions*.py` (tên tệp đúng xem lúc làm)
  - Dependencies: không

- [x] **T3: `mark_checkpoint` và hook sau khi mở** (M): viết lại sau khi worktree bị xóa dở lúc 10:04–10:07 (không
  rõ ai xóa); commit sau test liên quan + ruff, gate đầy đủ chạy trên commit
  - Acceptance:
    - `gmail_accounts.service.flag_verify(db, gmail_id) -> bool`: Gmail đang `new` hoặc `active` thì sang `verify` và trả True;
      Gmail ở trạng thái khác hoặc không có thì không đổi, trả False;
    - `muse_login.service.mark_checkpoint(db, gmail_id, reason)`: gọi `flag_verify`; trạng thái Muse sang `login_failed`, kèm câu
      lý do; log một dòng có mã Gmail và kết quả `flag_verify`, không có email;
    - `_log_in` (đường của `ensure_cookies`) và `_refresh` (sau khi người mở trình duyệt) bắt `Checkpoint` trước `LoginFailed`, gọi
      `mark_checkpoint`, rồi ném lại;
    - `run_after_open`: Gmail của profile đang `verify` thì chỉ đưa tab tới `https://muse.ai/` qua `submit_on`, không điền gì, rồi
      log. Gmail không dùng được vì lý do khác thì bỏ qua như cũ;
    - ô chọn trong chat xếp Gmail `verify` vào nhóm "Không dùng được cho Muse" với nhãn "Cần xác minh" (hành vi có sẵn, thêm test).
  - Verify:
    - integration: chọn Gmail gặp checkpoint → Gmail `verify`, Muse `login_failed` với đúng câu; Gmail `disabled` gặp checkpoint
      thì vẫn `disabled`;
    - integration: mở profile của Gmail `verify` → tab đi tới muse.ai, không có cú điền nào;
    - integration: bộ chọn hiện Gmail `verify` ở nhóm mờ;
    - gate.
  - Files: `app/modules/gmail_accounts/service.py`, `app/modules/muse_login/service.py`, `app/modules/muse_login/actions.py`
    (hành động `open_home`), `tests/integration/muse_login/…`, `tests/integration/muse_bridge/test_picker.py`
  - Dependencies: T2

- [x] **T4: tool-muse: lỗi `checkpoint` khi mở muse.ai** (M): test tool-muse 117 passed, ruff sạch
  - Acceptance:
    - `engine/muse.py`:
      - có `Checkpoint(RuntimeError)` với `kind = "checkpoint"`;
      - `_wait_page` dừng sớm khi tab đã ở `auth.meta.com` quá 5 giây;
      - `_open`, sau bước nạp lại cookie, thấy tab ở `auth.meta.com` thì đóng context và ném `Checkpoint("Meta đang bắt xác minh tài
        khoản (auth.meta.com); cần người làm tay.")`;
      - `_fresh_thread` cũng thế, thay vì ở lại thread cũ;
    - `runner._on_error("checkpoint")`:
      - ghi `acc["cool"] = {kind: "logout", reason: "Meta bắt xác minh", …}` và `status = "die"`, kèm câu nói rõ checkpoint;
      - `_fail(j, msg, "checkpoint", info)`;
      - không requeue;
    - `GET /jobs?ids=` trả `errorKind: "checkpoint"`; việc mới của nick đó bị chặn tới khi cookie đổi (lịch đã có cho `logout`).
  - Verify:
    - `test_engine_pure`: hàm nhận ra địa chỉ `auth.meta.com` (có, không, chỉ trùng một phần chữ);
    - `test_runner`: việc lỗi `checkpoint` không thử lại, nick bị chặn, cookie mới thì gỡ chặn;
    - `FakeEngine` ném được `Checkpoint`;
    - test và ruff của tool-muse; gate.
  - Files: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tool_muse/runner.py`, `tools/tool-muse/tests/fakes.py`,
    `tools/tool-muse/tests/test_runner.py`, `tools/tool-muse/tests/test_engine_pure.py`
  - Dependencies: không

- [x] **T5: bridge: lỗi `checkpoint` lúc gửi và lúc đăng nhập** (M): không còn Gmail nào thì câu đuôi là "không còn
  Gmail nào khác dùng được: thêm Gmail mới, hoặc xác minh xong Gmail này rồi bấm Gửi lại." (câu L4 của D36 nói "còn lượt",
  không hợp với checkpoint)
  - Acceptance:
    - `errors.py` có `CHECKPOINT` (câu của spec, giả định 4); `classify` đọc `errorKind == "checkpoint"` → `Failure("checkpoint",
      …)`;
    - `service.fail`:
      - `Failure.kind == "checkpoint"` → `muse_login.mark_checkpoint` (không gọi `mark_expired`);
      - nối câu "Không còn Gmail nào…" khi `_others_left` là rỗng;
      - cột `error_kind` lưu `'other'` (plan, quyết định 13);
    - `_login`: bắt `Checkpoint` trước `LoginFailed` → `Failure("checkpoint", CHECKPOINT)`. Gmail đã được đánh dấu ở `muse_login`;
    - `tests/support/tool_muse_fake.py` cho một việc lỗi `checkpoint`.
  - Verify:
    - unit `test_errors`: câu checkpoint, có và không có câu L4;
    - integration `test_track`: việc báo `checkpoint` → tin `failed` với câu đúng, Gmail `verify`, cột `error_kind = 'other'`;
    - integration `test_send`: đăng nhập lúc gửi gặp checkpoint → câu checkpoint, không có "Đăng nhập Muse lỗi: …";
    - gate.
  - Files: `app/modules/muse_bridge/errors.py`, `app/modules/muse_bridge/service.py`, `tests/support/tool_muse_fake.py`,
    `tests/unit/muse_bridge/test_errors.py`, `tests/integration/muse_bridge/test_track.py`, `tests/integration/muse_bridge/test_send.py`
  - Dependencies: T3, T4

### Checkpoint 1

- [x] Gate xanh, test tool-muse xanh: gate trên `14b3975` (T2–T4) xanh toàn bộ, 1855 passed, coverage 97,53%.
- [x] Tiêu chí 1 và 2 của spec có test (trang giả).
- [x] Báo người dùng tiến độ (gộp vào lần báo cuối, người dùng bảo chạy hết các task).

## Phần 2: chế độ `stream`

- [x] **T6: cấu hình `SC_BROWSER_DISPLAY`** (S): giá trị lạ báo qua `_browser_problems` như các khóa khác
  - Acceptance:
    - `Settings.browser_display: Literal["window", "stream", "headless"] | None`. Thuộc tính `display_mode` suy từ
      `browser_headed` khi chưa đặt (`True` → `window`, `False` → `headless`). Giá trị lạ thì app không chạy và nói rõ, như các
      khóa khác;
    - `camoucat_options`:
      - `window`: như D20 (kiểm `DISPLAY`);
      - `headless`: `headless=True`;
      - `stream`: `headless=False`, không kiểm `DISPLAY`; `virtual_display` do runtime gộp vào (T7);
    - cảnh báo lúc khởi động trong `browser_runtime/__init__.py` chỉ xét chế độ `window`;
    - `BrowserRuntime` nhận `display_mode` thay cho `headed`; `window` và `stream` đều tính là người đóng được.
  - Verify:
    - unit: bảng suy chế độ; `camoucat_options` cho ba chế độ; giá trị lạ bị từ chối;
    - test runtime hiện có vẫn xanh;
    - gate.
  - Files: `app/config.py`, `app/modules/browser_runtime/options.py`, `app/modules/browser_runtime/__init__.py`,
    `app/modules/browser_runtime/service.py`, `app/modules/browser_runtime/runtime.py`, test tương ứng
  - Dependencies: T1 (Checkpoint 0)

- [x] **T7: `StreamDisplays` và vòng đời mở/đóng** (M): màn hình ảo bật sau `prepare` (proxy lỗi thì không tốn); có
  thêm `tests/linux/test_stream_display.py` (Xvfb + x11vnc thật, chạy trong image Linux)
  - Acceptance:
    - `browser_runtime/display.py`:
      - `StreamDisplays.start(profile_id) -> str` (`":N"`): chạy `Xvfb -displayfd <fd> -screen 0 1920x1080x24 -nolisten tcp`
        (hằng `STREAM_SCREEN`, theo S6), rồi `x11vnc -display :N -localhost -rfbport <cổng trống> -shared -forever -nopw -quiet`;
      - `port(profile_id)`; `stop(profile_id)` tắt x11vnc rồi Xvfb (SIGTERM, chờ, rồi SIGKILL), và không lỗi khi gọi hai lần;
      - `stop_all()` khi runtime tắt;
    - `BrowserRuntime._open`, khi chế độ là `stream`:
      - `start` trước `prepare`;
      - gộp `virtual_display` vào `options`;
      - mở lỗi, quá giờ hay bị hủy thì `stop`;
    - `_close_and_forget`, `_on_browser_closed`, `shutdown` đều gọi `stop`;
    - tiến trình con không ghi gì ra log của app ngoài lỗi khởi động (đã cắt bí mật).
  - Verify:
    - unit: `StreamDisplays` với `Popen` giả (đọc số màn hình, chọn cổng, tắt theo thứ tự, gọi hai lần);
    - integration: runtime với launcher giả ở chế độ `stream` gọi `start` và `stop` đúng lúc ở mọi đường (mở được, mở lỗi, hủy, đóng,
      tự đóng, tắt runtime); `options` có `virtual_display`;
    - gate.
  - Files: `app/modules/browser_runtime/display.py`, `app/modules/browser_runtime/runtime.py`,
    `app/modules/browser_runtime/service.py`, `tests/unit/browser_runtime/test_display.py`, `tests/integration/browser_runtime/…`
  - Dependencies: T6

- [x] **T8: Dockerfile thêm `xvfb x11vnc`** (S): đặt ở stage `stream` riêng trên `deps` (không phải `base`, để khỏi build
  lại 6 GB khi ổ D còn 2,5 GB); `test` và `runtime` build từ `stream`. Layer 16,4 MB, image 6,036 → 6,058 GB (+22 MB);
  `Xvfb` và `x11vnc 0.9.16` có trong image, user vẫn `app`; tag thử đã xóa
  - Acceptance:
    - stage `base` cài thêm `xvfb x11vnc`;
    - image runtime vẫn chạy được ở `window` và `headless`, như trước;
    - ghi kích thước image trước và sau vào todo (spec ước khoảng 30–40 MB; quá 50 MB thì hỏi người dùng).
  - Cách làm: kiểm ổ D còn trống trước khi build. Build bằng `docker compose build app` từ worktree là không được (luật một bench),
    nên build bằng `docker build --target runtime -t sc-d37-check .`. Đo xong thì xóa tag đó.
  - Verify:
    - `docker run --rm sc-d37-check sh -c "command -v Xvfb x11vnc"` in ra hai đường dẫn;
    - `docker image ls` có kích thước;
    - xóa image thử.
  - Files: `Dockerfile`
  - Dependencies: T1

- [x] **T9: WebSocket `/browser/{id}/stream`** (M): log ghi mã người dùng, không ghi tên; thêm trường hợp không có
  runtime (4404) và `Origin` giả dạng `testserver.evil.example`
  - Acceptance:
    - `identity.middleware.websocket_identity(websocket) -> (User | None, frozenset[str])`, dùng chung `_load`. Người phải đổi mật
      khẩu thì coi như chưa đăng nhập;
    - route đóng kết nối, chưa chuyển byte nào, khi:
      - chưa đăng nhập → 4401;
      - thiếu `browser.run`, hoặc `Origin` khác host của app → 4403;
      - profile chưa mở, hoặc chế độ không phải `stream` → 4404;
    - hợp lệ thì nhận kết nối (subprotocol `binary` nếu noVNC xin) và chuyển byte hai chiều với `127.0.0.1:<cổng>`. Một bên đóng thì
      bên kia đóng theo;
    - log mở và đóng kết nối kèm mã profile và tên người dùng, không log nội dung.
  - Verify:
    - integration: `TestClient.websocket_connect` với máy chủ TCP giả dội lại byte: chuyển đúng hai chiều; bốn trường hợp từ chối
      ra đúng mã;
    - gate.
  - Files: `app/modules/identity/middleware.py`, `app/modules/browser_runtime/routes.py` (hoặc `stream.py`),
    `tests/integration/browser_runtime/test_stream.py`, `tests/unit/identity/…`
  - Dependencies: T7

- [x] **T10: trang xem `/browser/{id}/view` với noVNC** (M): noVNC 1.7.0 (tag `v1.7.0`, SHA-256 tarball
  `b1003a11…52c6`), kèm pako (MIT) noVNC tự mang theo; "Gửi chữ" dán qua clipboard rồi Ctrl+V; e2e `e2e/test_browser_stream.py`
  tự bỏ qua khi bench không ở `stream` (đọc `SC_BROWSER_DISPLAY` trong container)
  - Acceptance:
    - noVNC (bản phát hành mới nhất lúc làm, chỉ `core/` và `vendor/pako`) nằm trong `app/web/static/vendor/novnc/`, có ghi phiên
      bản, SHA-256 của gói tải về, và giấy phép MPL-2.0 trong `LICENSES.md` và `licenses/`;
    - `GET /browser/{id}/view` (cần `browser.run`): template toàn trang `runtime/view.html`, gồm:
      - thanh trên: tên profile, trạng thái kết nối, ô dán chữ, nút "Gửi chữ";
      - dòng nhắc "Việc tự động có thể đang chạy trên trình duyệt này";
      - vùng màn hình;
      - profile chưa mở thì trang báo "Trình duyệt chưa mở";
    - `app/web/static/js/browser-view.js`: tạo `RFB`, `scaleViewport = true`; mất kết nối thì báo "Trình duyệt đã tắt hoặc mất kết
      nối" và có nút "Kết nối lại";
    - `_actions.html`: ở chế độ `stream`, trình duyệt đang chạy thì có nút icon `monitor` "Xem và thao tác <tên>", mở trang xem ở tab
      mới. Icon `monitor.svg` lấy từ lucide-static 1.96.0;
    - CSP hoặc header của app (nếu có) cho phép kết nối `ws:`/`wss:` cùng host.
  - Verify:
    - integration: trang xem có quyền thì 200, không quyền thì 403; nút chỉ có ở `stream` và khi đang chạy;
    - browser test (Playwright, launcher giả, không có x11vnc): trang nạp được noVNC và hiện câu mất kết nối;
    - e2e mới `tests/e2e/test_browser_stream.py`, tự bỏ qua khi bench không ở chế độ `stream`: mở profile, mở trang xem, chờ noVNC
      báo đã kết nối, bấm vào màn hình;
    - gate.
  - Files: `app/web/static/vendor/novnc/…`, `app/web/static/LICENSES.md`, `app/web/static/licenses/novnc-MPL-2.0.txt`,
    `app/web/static/icons/monitor.svg`, `app/web/static/js/browser-view.js`,
    `app/modules/browser_runtime/templates/runtime/view.html`, `.../_actions.html`, `app/modules/browser_runtime/routes.py`,
    test
  - Dependencies: T9

### Checkpoint 2

- [x] Gate xanh: trên `d670baf` (T5–T9) 1894 passed, coverage 97,17%; thêm test cho hàm chạy Xvfb/x11vnc thật
  (`74b0084`), gate cuối trên `74b0084`: ruff, format, pytest 1907 passed, coverage 97,57%, tool-muse xanh.
- [x] Image thử build được (T8), ổ D vẫn còn 2,5 GB.
- [x] Báo người dùng trước khi lên bench: đã hỏi về xung đột (người dùng chọn gỡ thẳng trên main bench, kèm sửa `recover()`)
  và về đổi `.env` sang `stream` (cho đổi tạm rồi trả lại).

## Phần 3: tài liệu và bench

- [x] **T11: tài liệu** (S)
  - Acceptance:
    - `SPEC-browser-runtime.md`: ba chế độ, `SC_BROWSER_DISPLAY`, phần stream; bỏ "điều khiển từ xa qua web" khỏi phần chưa làm;
    - `SPEC-muse-login.md`: nhận ra checkpoint, `mark_checkpoint`, hook với Gmail `verify`;
    - `SPEC-muse-bridge.md`: lỗi `checkpoint`, câu mới, cột `error_kind` lưu `other`;
    - `SPEC-tool-muse.md`: lỗi `checkpoint`;
    - `SPEC-gmail-accounts.md`: app tự đổi sang "Cần xác minh";
    - `README.md` và `.env.example`: ba chế độ, cấu hình cho production Linux (`SC_BROWSER_DISPLAY=stream`), cách xử lý một Gmail
      "Cần xác minh";
    - `CAPABILITY-MAP.md`: mục D37 và dòng trong bảng tài liệu;
    - `SPEC-amend-d37.md`: trạng thái "code xong".
  - Verify: đọc lại; không có email hay IP; gate (tài liệu không làm gãy test nào).
  - Files: các tệp trên
  - Dependencies: T2–T10

- [x] **T12: bench** (M): kết quả 2026-12-26
  - **Khóa và merge:** chờ ba phiên khác dùng bench (khóa giữ từ 10:09 tới 12:08); lấy khóa lúc 12:08. Trong lúc chờ, main local
    đi tiếp (fix-modal-media, PR #11 bench-sync, D38 cookie trước, D35 Sửa đổi 1), nên bản merge làm lại ba lần trong worktree
    tạm, chạy hết pytest trên đó (2137, rồi 2245 passed, 1 test chat chập chờn), rồi main tua tới.
    - xung đột với muse-recovery (`_login_on`) và D38 (7 tệp `muse_login`), gỡ trên main bench theo người dùng chọn;
    - phần chỉ có trên bench: các bước thử cookie của D38 chấm theo quy tắc D37 (`_session_works`), bước `login` của
      `recover()` gọi `mark_checkpoint`.
  - **Build:** cả hai dịch vụ healthy; `alembic current` 0016 (head, không phải của D37); image có Xvfb và x11vnc.
  - **e2e (`window`):** 46 passed, 2 skipped (test stream tự bỏ qua; gửi Muse thật vẫn tắt như trước).
  - **Tiêu chí 1:** chọn Gmail #8 ở chat mới → khoảng 30 giây sau Gmail "Cần xác minh", lý do "Meta bắt xác minh tài khoản…".
    Bench lộ ra ba lỗ, đã sửa trên nhánh (gate xanh) rồi merge lại:
    - `08a745a`: phiên trả "unavailable" ngay, còn tab sang auth.meta.com khoảng 10 giây sau → chờ tới `Timing.held`;
    - `a2b9a8f`: tab chuyển trang đúng lúc hỏi `/api/session` (404 ở auth.meta.com) → đọc địa chỉ tab sau khi hỏi;
    - `b84c78e`: phiên bị giữ trả 401 trên muse.ai trước khi chuyển trang → sau "unavailable" không coi 401 là "điền
      form"; bước điền form không hiện mà tab ở trang của Meta → `Checkpoint`.
  - **Tiêu chí 2:** gửi Loại Ảnh bằng #7 (cookie dở vẫn ghi "sống") → 20 giây sau báo câu checkpoint, không có "thử lại";
    #7 sang "Cần xác minh". Tin cũ sáng nay mất 5 phút mới ra câu sai.
  - **Tiêu chí 3:** gửi Loại Ảnh bằng #1 → ảnh về sau khoảng 45 giây.
  - **Tiêu chí 4:** e2e `test_browser_runtime` mở trình duyệt thật ở `window`.
  - **Tiêu chí 5 (người dùng cho đổi tạm `.env`):** `SC_BROWSER_DISPLAY=stream`, mở profile của #8:
    - trang xem kết nối, canvas 1920, hiện muse.ai "Log into Muse" (hook chỉ mở muse.ai, không điền);
    - bấm và cuộn qua stream đổi được trang;
    - "Gửi chữ" bản đầu (clipboard + Ctrl+V) không dán được gì, đã đổi sang gõ từng phím (`035da44`). Gõ đúng
      `Abc$123-xyz tiếng`, cả chữ có dấu;
    - e2e stream và browser runtime: 6 passed;
    - Xvfb/x11vnc: 1 khi mở, 0 sau khi tắt;
    - trả `.env` về như cũ (so từng byte giống bản trước), dựng lại app ở `window`.
  - **Tiêu chí 6:** chờ người dùng. Trang Meta đòi: #7 "Confirm you're human"; #8 "Upload a verification selfie" (ảnh chụp
    mặt).
  - **Tiêu chí 7:** WebSocket không cookie → 403; `/browser/1/view` không đăng nhập → về trang đăng nhập; chỉ cổng 8000.
  - **Log:** không có email #7/#8, mật khẩu hay giá trị cookie trong log app và tool-muse.
  - **Sự cố do D37 gây ra, đã sửa:**
    - Nguyên nhân: lần thử `stream`, Xvfb dùng `-displayfd` lấy `:0`, mà bench dùng chung thư mục `/tmp/.X11-unix` với WSLg.
      Xvfb thay socket `X0` của WSLg, rồi xóa nó khi tắt.
    - Hậu quả: e2e cuối ở `window` hỏng 4 test mở trình duyệt ("Không mở được"; log "SC_BROWSER_HEADED=1 but there is no
      display").
    - Sửa `2a6a85a` (gate xanh, 1914 passed): màn hình ảo dùng số từ `:100`, bỏ qua số đã có khóa hoặc socket.
    - Khôi phục WSLg: người dùng cho chạy `wsl --shutdown`; Docker Desktop tự dựng lại, `X0` có lại; build lại bench
      (`ec2f3c4`).
    - Kiểm lại: e2e đầy đủ 46 passed, 2 skipped. `StreamDisplays` thật trong container tạm có mount thư mục WSLg: lấy `:100`,
      `X0` còn nguyên khi chạy và sau khi tắt.
  - **Gate cuối trên nhánh:** `2a6a85a`: ruff, format, pytest 1914 passed, tool-muse xanh.
  - **Test chập chờn ngoài D37:** `tests/integration/chat/test_conversations.py::test_my_conversations_newest_activity_first`
    (chạy riêng: qua, hỏng, qua; module chat, D37 không đụng).
  - Acceptance:
    - lấy khóa bench trong một lệnh riêng; `git switch main`; `git merge --no-ff vu-diep/muse-checkpoint`. Gặp xung đột (nhất là với
      muse-recovery ở `muse_login`, hay muse-history ở `muse_bridge/service.py`) thì dừng và hỏi người dùng;
    - kiểm ổ D, rồi `docker compose up -d --build` cả hai dịch vụ; healthy; `alembic current` không đổi (không migration);
    - e2e với `SC_E2E_ADMIN_PASSWORD` lấy từ `SC_ADMIN_PASSWORD` (không in ra): xanh. `test_browser_stream` bỏ qua ở `window`;
    - tiêu chí 1: chọn #7 rồi #8 ở chat mới → Gmail "Cần xác minh", ô chọn xếp vào nhóm mờ;
    - tiêu chí 2: nếu còn dựng được cookie dẫn tới `auth.meta.com`, gửi một tin → câu checkpoint trong khoảng 90 giây, không có "thử
      lại". Không dựng được thì ghi lại, và dựa vào test;
    - tiêu chí 3: gửi Loại Ảnh bằng #1 → ra ảnh;
    - tiêu chí 4: bấm Mở ở `window` → cửa sổ hiện trên Windows;
    - tiêu chí 5: **hỏi người dùng trước**, rồi đổi `.env` sang `SC_BROWSER_DISPLAY=stream`, dựng lại `app`, mở profile của #7, xem
      và bấm thử, chạy `test_browser_stream`, đếm tiến trình Xvfb/x11vnc trước và sau khi tắt; rồi trả `.env` về như cũ và dựng lại;
    - tiêu chí 7: `curl` WebSocket không có cookie → bị từ chối; `docker compose ps` không có cổng mới;
    - không có bí mật trong log app;
    - ghi kết quả vào todo; trả khóa; báo người dùng xem gì trên bench và hướng dẫn tiêu chí 6 (người dùng tự qua xác minh #7 hoặc
      #8 qua stream, đổi về "Đang dùng", chọn lại trong chat).
  - Files: `tasks/d37-todo.md`
  - Dependencies: T11

### Checkpoint 3: xong

- [x] Tiêu chí 1–5 và 7–8 đạt; tiêu chí 6 chờ người dùng.
- [ ] PR chỉ mở khi người dùng bảo.
