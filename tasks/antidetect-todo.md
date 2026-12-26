# Todo: antidetect-audit, giảm số Gmail mới bị Meta checkpoint

Plan: `tasks/antidetect-plan.md`. Spec: `SPEC-antidetect-audit.md`.

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`. Task chạm
`tests/linux` chạy thêm `docker build --target test -t support-creatives:test . ; docker run --rm --shm-size=1g
support-creatives:test`. Task chạm `tools/tool-muse` chạy thêm `uv run --directory tools/tool-muse pytest -q ; uv run
--directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .`

Trước mỗi commit: soát diff, không để email, IP, cookie hay token của bench lọt vào (repo public).

## Phần 0 (F0): đo. Nhánh `vu-diep/antidetect-browser`

- [x] **T1: Dấu checkpoint trong cookie và `muse audit`** (S)
  - Acceptance:
    - `cookies.flags(cookies)` trả `{session, vml, checkpoint}`, đọc theo tên `hatch_sess`, `hatch_vml`,
      `__Host-hatch_checkpoint_resume`;
    - `python -m app.tools.muse audit` in mỗi Gmail có dòng Muse: mã Gmail, email, trạng thái, ba dấu trên. Không in giá
      trị cookie. Không mở trình duyệt. Không cần `--email`;
    - các lệnh `login`/`logout`/`reset` vẫn chạy như cũ.
  - Verify: `uv run pytest tests/unit/muse_login -q` và test của lệnh; gate xanh
  - Files: `app/modules/muse_login/cookies.py`, `app/tools/muse.py`, `tests/unit/muse_login/test_cookies.py`, test của
    `app.tools.muse`
  - Dependencies: không

- [x] **T2: Script đo fingerprint** (M)
  - Acceptance:
    - `browser_runtime/fpcheck.py` có `PROBE` (JS) trả đủ các trường ở quyết định 2 của plan. Hash canvas đọc hai lần, cùng
      một hình vẽ cố định;
    - hàm thuần `report(probes, warnings)` ghép JSON. `canvas_stable` đúng khi hai lần đọc trong một lần mở trùng nhau;
      `canvas_same_across_launches` có khi đo từ hai lần mở;
    - test Linux mở Camoucat thật với fingerprint Linux, chạy `PROBE` trên trang 127.0.0.1, và có đủ trường. Lúc này
      `canvas_stable` là False (nhiễu đang bật): test ghi đúng điều đó, F1 sẽ lật lại.
  - Verify: `uv run pytest tests/unit/browser_runtime/test_fpcheck.py -q`; image test chạy `tests/linux/test_fpcheck.py` xanh
  - Files: `app/modules/browser_runtime/fpcheck.py`, `tests/unit/browser_runtime/test_fpcheck.py`, `tests/linux/test_fpcheck.py`
  - Dependencies: không

- [x] **T3: Lệnh `python -m app.tools.fpcheck`** (M)
  - Acceptance:
    - `--profile <id> [--launches 1|2]`: mở profile bằng runtime riêng với `actor=None`, mở tab `about:blank`, chạy `PROBE`,
      tắt, in JSON của `report`;
    - LeakWarning lúc mở có trong JSON;
    - URL các tab lúc vừa mở cũng được ghi, để thấy nếu Firefox mở lại tab cũ;
    - profile đang mở ở trang Profiles thì báo lỗi rõ (như `app.tools.muse`), mã thoát 1;
    - không in proxy, mật khẩu hay cookie.
  - Verify: test với launcher giả (`tests/support/browser.py`); gate xanh
  - Files: `app/tools/fpcheck.py`, `tests/unit/tools/test_fpcheck_cli.py` (hoặc thư mục test tools hiện có)
  - Dependencies: T2

- [x] **T4: Lên bench, ghi mốc** (S)
  - Acceptance:
    - các bước bench theo quyết định 8 của plan: lấy khóa, merge, `docker compose up -d --build`, chờ healthy, e2e xanh, trả
      khóa;
    - `muse audit` khớp bảng số liệu của spec;
    - tạo profile thử "fpcheck-linux" (Linux, không Gmail, có proxy);
    - `fpcheck --launches 2` chạy trên profile 1, profile 2 và "fpcheck-linux";
    - kết quả ghi vào `tasks/antidetect-baseline.md`, che IP, không email.
  - Verify: tệp mốc có ba profile; log app có LeakWarning `canvas_noise` cho cả ba (đúng như spec P1)
  - Files: `tasks/antidetect-baseline.md`, `tasks/antidetect-todo.md`
  - Dependencies: T1, T3

### Checkpoint 0

- [ ] Gate xanh, bench healthy, e2e xanh, mốc đã ghi
- [ ] Người dùng xem mốc. Đồng ý thì mở PR F0 (`vu-diep/antidetect-browser` → `main`, qua tài khoản Henry-comnexgroup)

## Phần 1 (S1 + F1): hết nhiễu canvas. Nhánh `vu-diep/antidetect-canvas` (từ F0)

- [x] **T5: Spike S1, GPU máy trong container** (S)
  - Acceptance: trả lời cho hai chế độ:
    - (a) chạy ngầm không có `DISPLAY` (như server);
    - (b) có cửa sổ với socket X của WSLg (như bench);

    Mỗi chế độ ghi:
    - `host_gpu()` trả gì, và có trong `firefox_gpus("linux")` không;
    - mở Camoucat với fingerprint Linux và `webgl_config=<GPU đó>` thì còn LeakWarning `canvas_noise` không;
    - `PROBE` cho canvas ổn định không, và renderer là gì.

    Kết quả vào `tasks/antidetect-spike.md`.
  - Cách làm: container bỏ đi từ image `support-creatives:runtime`, không mở cổng. Chế độ (b) gắn thư mục socket X ghi
    trong `.env` của bench và đặt `DISPLAY`. Script nháp để ở chat-scratch, không vào repo.
  - Verify: tệp spike có đủ (a), (b); không có IP
  - Files: `tasks/antidetect-spike.md`
  - Dependencies: T2

Kết quả T5 (2026-12-26, làm sớm trong lúc bench bận): cả hai chế độ đều vẽ bằng `llvmpipe` (`Mesa/X.org`), không có trong
danh sách Linux của Camoucat. `canvas_noise=False` cho canvas ổn định. Chi tiết và ba cách ở `tasks/antidetect-spike.md`.

### Checkpoint S1

- [x] GPU của chế độ (a) hoặc (b) không có trong danh sách: dừng, hỏi người dùng (câu hỏi mở 1 của plan). Có ở cả hai thì
  làm tiếp T6. **Kết quả:** không có ở cả hai; người dùng chọn cách B (`canvas_noise=False` cho profile Linux), T6 làm theo
  cách đó thay cho `webgl_config`.

- [x] **T6: Profile Linux khai GPU máy (`webgl_config`)** → làm theo cách B: `canvas_noise=False` cho profile Linux (M)
  - Acceptance:
    - `browser_runtime/gpu.py` dò GPU máy theo đúng chế độ của lần mở, trả None khi không có WebGL hoặc GPU không có trong
      danh sách;
    - `camoucat_options(..., host_gpu)` thêm `webgl_config` cho profile Linux khi có GPU, không thêm cho Windows/macOS;
    - `_prepare` dò GPU (một lần mỗi chế độ) rồi truyền vào;
    - test Linux: profile Linux không có LeakWarning `canvas_noise`, `canvas_stable` đúng, canvas giống nhau giữa hai lần mở,
      renderer bằng GPU máy, font không đổi so với trước;
    - profile Windows vẫn bị nhiễu (test giữ nguyên).
  - Verify: `uv run pytest tests/unit/browser_runtime -q`; image test xanh
  - Files: `app/modules/browser_runtime/gpu.py`, `app/modules/browser_runtime/options.py`,
    `app/modules/browser_runtime/service.py`, `tests/unit/browser_runtime/test_options.py`, `tests/linux/test_fpcheck.py`
  - Dependencies: T5

- [x] **T7: Cảnh báo trên dòng profile không phải Linux** (S)
  - Acceptance:
    - dòng profile Windows/macOS có nhãn cảnh báo, rê chuột hiện "Profile giả <hệ điều hành> trên máy Linux: canvas bị nhiễu
      ngẫu nhiên. Tạo lại fingerprint Linux để hết.";
    - profile Linux không có nhãn.
  - Verify: `uv run pytest tests/integration/profiles -q`; gate xanh
  - Files: `app/modules/profiles/templates/profiles/_row.html`, `tests/integration/profiles/test_list.py` (hoặc tệp test danh
    sách hiện có)
  - Dependencies: không (làm sau T6 cho cùng PR)

- [x] **T8: Lên bench F1** (S)
  - Acceptance:
    - các bước bench theo quyết định 8 của plan;
    - `fpcheck --launches 2` trên profile 1 và "fpcheck-linux": không có LeakWarning `canvas_noise`, canvas ổn định cả trong
      một lần mở lẫn giữa hai lần;
    - profile 2 (Windows) vẫn bị nhiễu và có nhãn cảnh báo;
    - so với mốc, ghi vào `tasks/antidetect-baseline.md`;
    - người dùng mở profile 1 bằng nút Mở: cửa sổ vẫn hiện, duyệt web bình thường.
  - Verify: e2e xanh; log app không còn `canvas_noise` cho profile Linux
  - Files: `tasks/antidetect-baseline.md`, `tasks/antidetect-todo.md`
  - Dependencies: T6, T7

### Checkpoint 1

- [ ] Gate và image test xanh; bench đạt tiêu chí 2 của spec (gate và image test xanh trên `c1cd511`, đã gộp `origin/main` có D37)
- [ ] Báo người dùng: profile 1 (#1) đã đổi GPU khai một lần. Đồng ý thì mở PR F1 (đích: nhánh F0, hoặc `main` nếu F0 đã
  merge)

## Phần 2 (F2): luật proxy. Nhánh `vu-diep/antidetect-proxy-cap` (từ `origin/main` `e7336b8`, nay đã có D34/D35)

- [x] **T9: Tự gán tối đa 2 Gmail mỗi proxy, ưu tiên khác /24** (M)
  - Acceptance:
    - cấu hình `SC_MAX_GMAIL_PER_PROXY` (mặc định 2, từ 1 tới 50), có trong `.env.example`;
    - `pick_proxies` và `rank` bỏ qua proxy đã đủ giới hạn; không còn proxy nào thì trả None (Gmail chưa có proxy, câu báo
      như khi không có proxy sống);
    - thứ tự chọn tính thêm số Gmail của các proxy khác cùng /24 (theo `exit_ip`); proxy chưa có IP ra thì coi như dải riêng;
    - D34 (thêm một Gmail) và D35 (nhập hàng loạt) đều theo luật này.
  - Verify: `uv run pytest tests/unit/profiles/test_autosetup.py tests/integration/profiles -q`; gate xanh
  - Files: `app/config.py`, `.env.example`, `app/modules/profiles/autosetup.py`, `tests/unit/profiles/test_autosetup.py`, test
    tích hợp của nhập Gmail
  - Dependencies: không

- [x] **T10: Form profile báo lỗi khi vượt giới hạn** (M)
  - Acceptance:
    - thêm/sửa profile làm proxy vượt giới hạn (gán mới, đổi proxy, thêm Gmail) thì báo dưới ô proxy:
      "Proxy này đã có N Gmail (tối đa M).";
    - sửa profile không đổi proxy và không thêm Gmail thì lưu được, kể cả trên proxy đã vượt từ trước;
    - "Gắn proxy" (`attach_proxy`) cũng theo luật;
    - danh sách chọn proxy trong form ghi số Gmail của mỗi proxy.
  - Verify: `uv run pytest tests/integration/profiles -q`; gate xanh
  - Files: `app/modules/profiles/service.py`, `app/modules/profiles/routes.py`, `app/modules/profiles/autosetup.py`,
    `app/modules/profiles/templates/profiles/_proxy_options.html`, `tests/integration/profiles/test_profiles_form.py` (hoặc tệp
    hiện có)
  - Dependencies: T9

- [x] **T11: Trang Proxy hiện số Gmail và cảnh báo** (M)
  - Acceptance:
    - mỗi dòng proxy có cột "Gmail" (số Gmail đang dùng proxy, đếm qua bộ đếm `profiles` đăng ký như số profile hiện nay);
    - quá giới hạn thì có nhãn "Vượt giới hạn";
    - IP ra cùng /24 với proxy khác đang có Gmail thì có nhãn "Trùng dải với <tên proxy>".
  - Verify: `uv run pytest tests/integration/proxies tests/unit/proxies -q`; gate xanh
  - Files: `app/modules/proxies/service.py`, `app/modules/proxies/routes.py`, `app/modules/proxies/templates/proxies/_row.html`,
    `app/modules/profiles/service.py` (đăng ký bộ đếm), test proxies
  - Dependencies: T9

- [x] **T12: Log khi IP ra của proxy đổi** (XS)
  - Acceptance:
    - `apply_check_result` thấy IP ra mới khác IP đã lưu (cả hai đều có) thì ghi WARNING với mã proxy và hai IP đã che
      (`a.b.x.x`);
    - lần kiểm đầu (chưa có IP cũ) không ghi.
  - Verify: `uv run pytest tests/unit/proxies -q`; gate xanh
  - Files: `app/modules/proxies/service.py`, `tests/unit/proxies/test_service.py` (hoặc tệp hiện có)
  - Dependencies: không

- [x] **T13: Lên bench F2** (S)
  - Acceptance:
    - các bước bench theo quyết định 8 của plan;
    - trang Proxy: proxy 1 hiện 5 Gmail và "Vượt giới hạn"; proxy 1 và 4 có "Trùng dải";
    - thêm một Gmail giả (không đăng nhập) bằng D34: nó được gán proxy có dưới 2 Gmail và khác dải nếu còn; xóa Gmail giả và
      profile của nó sau khi xong;
    - form: gán proxy đã đủ 2 Gmail cho một profile có Gmail thì bị báo lỗi.
  - Verify: e2e xanh; ảnh chụp trang Proxy (ngoài repo)
  - Files: `tasks/antidetect-todo.md`
  - Dependencies: T10, T11, T12

### Checkpoint 2

- [ ] Gate xanh; bench đạt tiêu chí 3 của spec
- [ ] Hỏi người dùng khi nào mở PR cho D34/D35/profile-linux. PR F2 mở sau các PR đó.

## Phần 3 (F3): nhịp và cách đăng nhập. Nhánh `vu-diep/antidetect-login-pace` (từ `origin/main` `72535c5`, đã có F0)

Trước khi làm: đọc diff của muse-recovery và muse-history trên local `main` ở `muse_login/service.py` và
`muse_bridge/service.py`, để biết chỗ sẽ xung đột.

- [x] **T14: Hàng đợi đăng nhập chung (`LoginGate`)** (M)
  - Acceptance:
    - cấu hình `SC_LOGIN_MIN_GAP_SECONDS` (mặc định 60, từ 0 tới 3600), có trong `.env.example`;
    - `muse_login/pacing.py`: mỗi lúc một lượt, hai lượt cách nhau ít nhất số giây đó (tính từ lúc bắt đầu), đồng hồ thay
      được, biết Gmail nào đang chờ;
    - `actions.login` tách làm `check_session` và `password_login`. `ensure_cookies` và `_refresh` kiểm phiên trước, chỉ lấy
      lượt khi phải đăng nhập bằng mật khẩu;
    - phiên đã 200 thì không phải chờ lượt.
  - Verify: `uv run pytest tests/unit/muse_login tests/integration/muse_login -q` (hai Gmail đăng nhập cùng lúc thì lượt
    thứ hai bắt đầu sau ≥ 60 giây theo đồng hồ giả); gate xanh
  - Files: `app/config.py`, `.env.example`, `app/modules/muse_login/pacing.py`, `app/modules/muse_login/actions.py`,
    `app/modules/muse_login/service.py`
  - Dependencies: không

- [x] **T15: Ô chọn Gmail ghi "Đang chờ lượt đăng nhập"** (S)
  - Acceptance:
    - Gmail đang chờ lượt thì ô chọn và câu trạng thái của tin ghi "Đang chờ lượt đăng nhập";
    - tới lượt thì ghi lại "Đang đăng nhập Muse bằng …" như cũ.
  - Verify: `uv run pytest tests/integration/muse_bridge -q`; gate xanh
  - Files: `app/modules/muse_bridge/service.py`, template ô chọn của muse_bridge, `tests/integration/muse_bridge/test_picker.py`
  - Dependencies: T14

- [x] **T16: Gõ từng phím, dừng tự nhiên, kiểm phiên thưa hơn** (M)
  - Acceptance:
    - email và mật khẩu nhập bằng `press_sequentially` với độ trễ ngẫu nhiên 60–180 ms mỗi phím;
    - sau khi trang tải xong, dừng ngẫu nhiên 2–5 giây trước khi điền; giữa các bước dừng 0,5–1,5 giây;
    - trong lúc chờ đăng nhập xong, kiểm `/api/session` mỗi 2,5 giây;
    - `camoucat_options` bật `humanize` (Camoucat tự di chuột khi Playwright click);
    - test Linux với trang Muse giả: ô email nhận đúng số sự kiện `keydown` bằng số ký tự.
  - Verify: `uv run pytest tests/unit/muse_login -q`; image test chạy `tests/linux/test_muse_login.py` xanh
  - Files: `app/modules/muse_login/actions.py`, `app/modules/browser_runtime/options.py`, `tests/unit/muse_login/test_actions.py`,
    `tests/linux/test_muse_login.py`, `tests/linux/muse_site/` (trang giả đếm phím)
  - Dependencies: T14

- [x] **T17: Bridge không đăng nhập lại khi cookie đã có dấu checkpoint** → chặn sớm hơn: cookie có dấu thì không gửi tool-muse, tin dừng như checkpoint của D37 (S)
  - Acceptance:
    - bước 4.5 (`tool-muse` báo `die`): cookie đang lưu có dấu checkpoint (`cookies.flags`) thì không đăng nhập lại; tin báo
      "Meta đang giữ Gmail này ở bước xác minh, cần xác minh tay";
    - không có dấu thì vẫn đăng nhập lại một lần như cũ.
  - Verify: `uv run pytest tests/integration/muse_bridge -q`; gate xanh
  - Files: `app/modules/muse_bridge/service.py`, `tests/integration/muse_bridge/test_send.py` (hoặc tệp hiện có)
  - Dependencies: T1 (có sẵn trên nhánh F0)

- [x] **T18: Lên bench F3** (S)
  - Acceptance:
    - các bước bench theo quyết định 8 của plan;
    - e2e xanh;
    - cấu hình mới có hiệu lực (ghi giá trị đang dùng vào log khởi động);
    - không đăng nhập thật nếu người dùng chưa đồng ý. Nhịp đăng nhập thật được xem ở lần thử thực tế.
  - Verify: e2e xanh; log khởi động có `SC_LOGIN_MIN_GAP_SECONDS`
  - Files: `tasks/antidetect-todo.md`
  - Dependencies: T15, T16, T17

### Checkpoint 3

- [ ] Gate và image test xanh; tiêu chí 4 của spec đạt trong test
- [ ] Người dùng xem. Đồng ý thì mở PR F3

## Phần 4 (F4): Chrome của tool-muse bớt khác. Nhánh `vu-diep/antidetect-tool-muse` (từ `origin/main` `72535c5`, đã gộp F3)

Phát hiện thêm khi làm F4: Camoucat bốc ngôn ngữ cho IP ra ở **mỗi lần mở**. Với IP Mỹ là en-US 88%, es-US 9%, còn lại zh/ru/ko..., nên cùng một profile có thể đổi ngôn ngữ giữa các lần mở. Sửa: lần mở truyền ngôn ngữ phổ biến nhất của nước đó (en-US cho Mỹ) làm `locale` của Camoucat (commit `7a92f10`). Chrome của tool-muse nhận đúng ngôn ngữ đó.

- [x] **T19: `python -m tool_muse fpcheck --account <id>`** (M)
  - Acceptance:
    - mở Chrome bằng đúng cách khởi chạy của nick (`_launch`, có proxy), ở `about:blank`, không bao giờ vào muse.ai;
    - chạy bản chép của `PROBE`, in JSON cùng dạng với bản của app;
    - nick đang chạy việc thì báo "busy" và không mở.
  - Verify: `uv run --directory tools/tool-muse pytest -q`; gate tool-muse xanh
  - Files: `tools/tool-muse/tool_muse/__main__.py`, `tools/tool-muse/tool_muse/engine/fpcheck.py`,
    `tools/tool-muse/tests/test_fpcheck.py`
  - Dependencies: không (làm đầu Phần 4 để có mốc Chrome)

- [x] **T20: App gửi múi giờ và ngôn ngữ cho tool-muse** (M)
  - Acceptance:
    - app tra múi giờ và ngôn ngữ từ IP ra của proxy bằng GeoIP của Camoucat, giống Firefox của profile;
    - `put_account` gửi thêm `timezone`, `locale`. Thiếu IP ra thì không gửi hai trường đó;
    - Fake tool-muse trong test nhận được đúng giá trị.
  - Verify: `uv run pytest tests/unit/muse_bridge tests/integration/muse_bridge -q`; gate xanh
  - Files: `app/modules/muse_bridge/client.py`, `app/modules/muse_bridge/service.py`, `tests/support/tool_muse_fake.py`, test
    muse_bridge
  - Dependencies: không

- [x] **T21: tool-muse dùng múi giờ và ngôn ngữ đó** (M)
  - Acceptance:
    - `PUT /accounts/{id}` nhận `timezone`, `locale` (không bắt buộc, kiểm định dạng) và lưu vào `accounts.json`;
    - `_launch` đặt `timezone_id` và `locale` theo nick. Không có thì như cũ;
    - Accept-Language và `navigator.languages` giống Chrome thật (`en-US,en;q=0.9` / `["en-US","en"]`), đo bằng `fpcheck`.
  - Verify: gate tool-muse xanh
  - Files: `tools/tool-muse/tool_muse/server.py`, `tools/tool-muse/tool_muse/runner.py`, `tools/tool-muse/tool_muse/engine/muse.py`,
    `tools/tool-muse/tests/test_runner.py`, `tools/tool-muse/tests/test_server.py`
  - Dependencies: T20

- [x] **T22: Bỏ dấu tự động, kiểm phiên trong trang** (S)
  - Acceptance:
    - `ignore_default_args=["--enable-automation"]`;
    - `_session` hỏi `/api/session` bằng `fetch` trong một tab của chính Chrome, không dùng `ctx.request`;
    - `check_account` chạy cửa sổ ngoài màn hình như việc thường, không headless (UA không có `HeadlessChrome`).
  - Verify: gate tool-muse xanh
  - Files: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_engine_pure.py`
  - Dependencies: T19

- [x] **T23: Lên bench F4** (S)
  - Acceptance:
    - các bước bench theo quyết định 8 của plan (build cả app và tool-muse);
    - `fpcheck` của tool-muse trên nick `gmail-1` và `gmail-6`: múi giờ khớp IP proxy, ngôn ngữ như Chrome thật, không có
      `HeadlessChrome`, `webdriver` là false;
    - so với mốc Chrome (chạy T19 trên bench trước khi merge T20–T22), ghi vào `tasks/antidetect-baseline.md`.
  - Verify: e2e xanh; selfcheck tool-muse chạy
  - Files: `tasks/antidetect-baseline.md`, `tasks/antidetect-todo.md`
  - Dependencies: T21, T22

### Checkpoint 4

- [ ] Gate app và gate tool-muse xanh; bench đạt tiêu chí 5 của spec
- [ ] Người dùng xem. Đồng ý thì mở PR F4

## Checkpoint cuối: thử thực tế

- [ ] Người dùng chọn số Gmail mới và thời điểm (câu hỏi mở 3 của plan). Nhập theo luật mới. Đăng nhập thật chỉ chạy khi
  người dùng đồng ý
- [ ] `muse audit` sau đợt đó: tỉ lệ có dấu checkpoint so với 8/10 (tiêu chí 6), ghi vào `tasks/antidetect-baseline.md`
- [ ] Xóa profile thử "fpcheck-linux"
