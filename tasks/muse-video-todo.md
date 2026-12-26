# Todo: tool-muse + muse-bridge

Plan: `tasks/muse-video-plan.md`. Spec: `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`.

Gate (trước mỗi commit):

- app: `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`
- tool-muse (từ M2): `uv run --directory tools/tool-muse pytest ; uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .`

## Phần 1: tool-muse (nhánh `vu-diep/tool-muse`, worktree riêng cắt từ `origin/main`)

- [x] **M1: Project `tools/tool-muse` và nhập nguyên văn code gốc** (S) — nhánh `vu-diep/tool-muse`, commit 9cdcf55, 27894a5
  - Acceptance:
    - `tools/tool-muse/pyproject.toml` (Python 3.12, `playwright==1.66.*`, `httpx2[socks]`; dev: `pytest`, `ruff` line-length
      150), `uv.lock`, `src/tool_muse/__init__.py`, README ngắn;
    - một commit riêng chép nguyên văn từ gói `MUSE-VIDEO-JELLY (2)/TOOL-MUSE`: `engines/muse.py`, `engines/base.py`,
      `mcp/runner.py`, `mcp/bridges.py`, `proxycheck.py`, `media.py`, và các hàm `muse.py` lấy từ `dola.py` (chép vào
      `engine/browser.py`). Mỗi tệp có dòng nguồn ở đầu;
    - `pyproject.toml` gốc thêm `extend-exclude = ["tools/tool-muse"]`.
  - Verify: `uv sync --directory tools/tool-muse`; gate của app vẫn xanh
  - Files: `tools/tool-muse/{pyproject.toml,uv.lock,README.md}`, `tools/tool-muse/src/tool_muse/**` (chép), `pyproject.toml`
  - Dependencies: không

- [x] **M2: Rút gọn engine, bỏ Dola và phần riêng Windows** (M) — nhánh `vu-diep/tool-muse`, commit 592fec6, 6ed351e
  - Acceptance:
    - `muse.py` không còn tạo ảnh, kéo Library, đăng nhập tay, Mở trình duyệt, đăng xuất, Xem trực tiếp, khung đầu–cuối, nối
      dài, gửi tiếp thread; không import `dola`, `state`, `refsets`;
    - `engine/browser.py` chỉ còn các hàm `muse.py` dùng; tìm Chrome cả đường Linux (`/opt/google/chrome/chrome`) và Windows;
      không còn `ctypes.windll`;
    - watchdog và kiểm hồ sơ dò `/proc/*/cmdline`; `_avail_mb` đọc `/proc/meminfo`; `files.py` là phần còn lại của `media.py`;
    - `python -m tool_muse selfcheck` mở Chrome, vào `about:blank`, in phiên bản trình duyệt.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_engine_pure.py tests/test_proc.py -q`; gate của `tool-muse`
    xanh
  - Files: `src/tool_muse/engine/{muse,browser,base}.py`, `src/tool_muse/{files,__main__}.py`,
    `tests/{test_engine_pure,test_proc}.py`
  - Dependencies: M1

- [x] **M3: Nhận hết lượt trước lỗi máy chủ, và log sạch** (S) — nhánh `vu-diep/tool-muse`, commit c200d77
  - Acceptance:
    - mẫu hết lượt mạnh thắng mẫu lỗi máy chủ, kiểm ở mọi lần đọc trang. Đúng câu Muse trả lời ở S3 ra `quota`, và
      `limit_until` ra "limit tuần";
    - "try again later" đi cùng câu 502 vẫn là lỗi máy chủ;
    - `redact.py` cắt "Call log" và header `cookie`/`authorization`. Mọi chỗ ghi log hay đưa lỗi vào việc đều đi qua nó.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_quota.py tests/test_redact.py -q`
  - Files: `src/tool_muse/engine/muse.py`, `src/tool_muse/redact.py`, `tests/{test_quota,test_redact}.py`
  - Dependencies: M2

- [x] **M4: Runner: nick do hệ thống đặt mã, việc gắn đúng nick, lỗi phân loại** (M) — nhánh `vu-diep/tool-muse`, commit a2983ea
  - Acceptance:
    - `config.py` đọc biến môi trường của spec; thiếu `SC_TOOL_MUSE_TOKEN` thì không chạy và ghi rõ lý do;
    - upsert nick (`changed` rỗng khi không đổi; cookie mới gỡ "hết phiên"; proxy mới kiểm rồi mới đổi; thiếu `hatch_sess` là
      lỗi); `jobs.json`/`accounts.json` nằm trong `TOOL_MUSE_DATA_DIR`;
    - việc chỉ chạy trên nick của nó. Hết lượt/hết phiên: việc `failed` kèm `errorKind`, `limitUntil`, `limitReason`,
      `limitMsg`; các việc chờ của nick đó `failed`; việc mới bị từ chối (để server trả 409). Từ chối nội dung, lỗi máy chủ
      (các vòng tạo lại), lỗi khác (4 lần) đúng spec;
    - khởi động lại thì việc đang chạy về `queued` trên đúng nick; `ack` xóa tệp và việc; `cancel` dừng việc.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_runner.py -q` (engine giả)
  - Files: `src/tool_muse/{runner,config}.py`, `tests/{conftest,test_runner}.py`
  - Dependencies: M1 (song song với M2–M3)

### Checkpoint 1: sau M1–M4

- [x] Gate của `tool-muse` xanh; gate của app không đổi
- [x] Câu hết lượt của S3 ra `quota` loại tuần ngay ở lần đọc đầu

- [x] **M5: API HTTP có token** (S) — nhánh `vu-diep/tool-muse`, commit 8cfcdb5
  - Acceptance:
    - đủ các request ở bảng API của spec, đúng mã trả (200, 400, 401, 403, 404, 409) và dạng JSON;
    - thiếu hoặc sai token → 401; Host khác `tool-muse`/`localhost`/`127.0.0.1` → 403; có `Origin` → 403;
    - `GET /jobs/{id}/video` có hỗ trợ `Range` như bản gốc.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_server.py -q` (server thật trên cổng trống, engine giả)
  - Files: `src/tool_muse/server.py`, `src/tool_muse/__main__.py`, `tests/test_server.py`
  - Dependencies: M3, M4

- [x] **M6: Image, service trong compose, token** (M) — nhánh `vu-diep/tool-muse`, commit 085fecd
  - Acceptance:
    - `tools/tool-muse/Dockerfile`: `python:3.12-slim-bookworm`, `xvfb`, `xauth`, `libatomic1`, `fonts-liberation`, uv,
      `playwright install --with-deps chrome`, user `app`, lệnh `xvfb-run -a … python -m tool_muse serve`; có `.dockerignore`;
    - `compose.yaml` thêm service `tool-muse` (env_file `.env`, volume `tool-muse-data:/data`, `shm_size: 1gb`, `init: true`,
      healthcheck gọi `/health` kèm token, **không có `ports`**) và volume;
    - `.env.example` thêm `SC_TOOL_MUSE_TOKEN`; `app.tools.genkeys` in thêm token; test của `genkeys` cập nhật.
  - Verify:
    - `docker build -t support-creatives-tool-muse:runtime tools/tool-muse`;
    - `docker run --rm --init -e SC_TOOL_MUSE_TOKEN=x support-creatives-tool-muse:runtime python -m tool_muse selfcheck` (cần
      Xvfb: chạy qua `xvfb-run`) in phiên bản Chrome;
    - `docker compose config -q`; gate của app xanh.
  - Files: `tools/tool-muse/{Dockerfile,.dockerignore}`, `compose.yaml`, `.env.example`, `app/tools/genkeys.py`,
    `tests/unit/test_genkeys.py` (hoặc test hiện có của genkeys)
  - Dependencies: M5

### Checkpoint 2: sau M5–M6

- [x] Gate xanh cả hai; image dựng được; `selfcheck` chạy trong container (2026-12-25: Chrome 159, user app, Xvfb)
- [ ] Mở PR hoặc merge `vu-diep/tool-muse` vào nhánh ticket trước B6 (hỏi bạn chọn cách)

## Phần 2: muse-bridge (nhánh `vu-diep/select-gmail-per-chat`, sau checkpoint 1 của `muse-login`)

- [x] **B1: Khung module, bảng và quyền** (M) — commit 4030059
  - Acceptance:
    - `app/modules/muse_bridge/` có `register(app)`, `permissions.py` (`muse.use`, mặc định `member` + `admin`), `models.py`;
      module đứng sau `chat` và `muse_login` trong `MODULES`;
    - migration `0013_muse_bridge` nối sau `0012`: tạo `muse_conversations`, `muse_jobs`, cột `chat_messages.delivery_note`;
      cấp `muse.use` cho nhóm `member` trên database đang chạy; downgrade gỡ đủ;
    - xóa hội thoại thì `muse_conversations` và `muse_jobs` mất theo.
  - Verify: `uv run pytest tests/integration/test_migrations.py tests/integration/muse_bridge/test_models.py -q`
  - Files: `app/modules/muse_bridge/{__init__,permissions,models}.py`, `app/modules/__init__.py`,
    `migrations/versions/0013_muse_bridge.py`, `app/modules/chat/models.py`, `tests/integration/muse_bridge/test_models.py`
  - Dependencies: `muse-login` T1

- [x] **B2: Chat C1–C2: handler theo hội thoại, ghi chú dưới tin** (M) — commit 14424d9
  - Acceptance:
    - `register_outgoing_handler(handler, applies=None)`: tin chỉ `sending` khi có handler áp dụng cho hội thoại đó, không thì
      `saved`; handler cũ (không có `applies`) chạy như trước;
    - `set_delivery(..., note=...)` ghi `delivery_note`; `_message.html` hiện ghi chú dưới tin `sending`, và "Gửi lỗi: …" như
      cũ;
    - test cũ của chat vẫn xanh.
  - Verify: `uv run pytest tests/integration/chat tests/unit/chat -q`
  - Files: `app/modules/chat/service.py`, `app/modules/chat/templates/chat/_message.html`,
    `tests/integration/chat/test_delivery.py`
  - Dependencies: B1

- [x] **B3: Chat C3–C5: hỏi lại trạng thái, nút Gửi lại, chỗ gắn bộ chọn** (M) — commit ee6b9c6
  - Acceptance:
    - trang đang mở hỏi lại trạng thái các tin gửi chưa xong cùng nhịp 5 giây (route trả mã tin, trạng thái, ghi chú, lỗi);
      `chat.js` cập nhật dòng dưới bong bóng mà không tải lại tin;
    - `register_retry_handler(handler)`; nút "Gửi lại" trên tin `failed` khi hội thoại có handler áp dụng; bấm thì tin về
      `sending` và handler được gọi;
    - block `conversation_tools` ở đầu khung chat; trang khác không đổi.
  - Verify: `uv run pytest tests/integration/chat -q`; mở trang chat trên máy dev thấy không lỗi JS
  - Files: `app/modules/chat/{service,routes}.py`, `app/modules/chat/templates/chat/{chat,_header,_message}.html`,
    `app/web/static/js/chat.js`, `tests/integration/chat/test_status_poll.py`
  - Dependencies: B2

- [x] **B4: Logic thuần: câu lỗi và kiểm tệp** (S) — commit 40ff9c0
  - Acceptance:
    - `errors.classify`: `logout`, `quota` + "limit tuần" → tuần, `quota` khác → theo thời gian, 409 → cùng cách, lỗi khác cắt
      500 ký tự; câu có email và giờ Việt Nam đúng mẫu của spec;
    - `payload`: video, 10 ảnh, GIF, không có chữ bị từ chối với đúng lý do; data URL đúng thứ tự; dòng proxy cho SOCKS5 có mật
      khẩu, HTTP có mật khẩu, không mật khẩu.
  - Verify: `uv run pytest tests/unit/muse_bridge -q`
  - Files: `app/modules/muse_bridge/{errors,payload}.py`, `tests/unit/muse_bridge/{test_errors,test_payload}.py`
  - Dependencies: không (làm bất cứ lúc nào)

- [x] **B5: Client `tool-muse` và `tool-muse` giả** (S) — commit aee9c99
  - Acceptance:
    - `ToolMuseClient` gọi đủ API của spec, mọi request có `Authorization: Bearer`, không có `Origin`; timeout riêng cho
      `POST /jobs`;
    - lỗi kết nối, 401, 409, `museOk: false` thành ngoại lệ có loại rõ ràng; không ghi token hay data URL ra log;
    - `tests/support/tool_muse_fake.py` (httpx MockTransport) giữ nick và việc trong bộ nhớ, chạy được kịch bản xong, hết lượt,
      hết phiên, từ chối.
  - Verify: `uv run pytest tests/unit/muse_bridge/test_client.py -q`
  - Files: `app/modules/muse_bridge/client.py`, `tests/support/tool_muse_fake.py`, `tests/unit/muse_bridge/test_client.py`,
    `app/config.py` (`SC_TOOL_MUSE_URL`, `SC_TOOL_MUSE_TOKEN`, `SC_TOOL_MUSE_POLL_SECONDS`)
  - Dependencies: không

### Checkpoint 3: sau B1–B5

- [x] Gate của app xanh, coverage ≥ 80%
- [x] Hội thoại chưa chọn Gmail gửi "hello" vẫn `saved` (success criteria 1)

- [x] **B6: Bộ chọn Gmail và khung** (M) — commit a180b37
  - Acceptance:
    - bộ chọn trong `conversation_tools` (cần `muse.use`): danh sách `eligible_accounts` kèm nhãn trạng thái của spec; ô khung
      9:16/16:9/1:1; lưu theo hội thoại; `POST /muse/conversations/{id}`;
    - chọn Gmail chưa có cookie sống thì gọi `start_login`, bộ chọn hiện "đang đăng nhập…" và hỏi lại mỗi 2 giây tới khi xong;
    - không có `muse.use` thì không có bộ chọn và POST bị 403; hội thoại của người khác bị 404; `SC_TOOL_MUSE_TOKEN` trống thì
      ghi "Chưa cấu hình tool-muse".
  - Verify: `uv run pytest tests/integration/muse_bridge/test_picker.py -q`
  - Files: `app/modules/muse_bridge/{routes,service}.py`, `app/modules/muse_bridge/templates/muse_bridge/_picker.html`,
    `tests/integration/muse_bridge/test_picker.py`
  - Dependencies: B1, B3, `muse-login` T5; nhánh ticket đã merge `vu-diep/tool-muse`

- [x] **B7: Gửi việc** (M) — commit 248452d
  - Acceptance:
    - handler đăng ký với `applies` (hội thoại đã chọn Gmail), chỉ đưa vào hàng đợi rồi trả ngay;
    - luồng gửi làm đúng bước 4.1–4.6 của spec: mốc hết lượt → `/health` → `ensure_cookies` (ghi chú "Đang đăng nhập…") →
      `PUT /accounts/gmail-<id>` → `die` thì `mark_expired` và đăng nhập lại đúng một lần → `POST /jobs` (`duration = 10`,
      khung của hội thoại); 409 thì `set_blocked` và `failed`;
    - mọi lỗi trước khi gửi được ra đúng câu (không kết nối, sai token, `museOk: false`, đăng nhập lỗi, tệp không hợp lệ).
  - Verify: `uv run pytest tests/integration/muse_bridge/test_send.py -q`
  - Files: `app/modules/muse_bridge/{service,worker}.py`, `app/modules/muse_bridge/__init__.py`,
    `tests/integration/muse_bridge/{conftest,test_send}.py`
  - Dependencies: B4, B5, B6

- [x] **B8: Theo dõi việc, video về, ba lỗi** (M) — commit 42eb6ee
  - Acceptance:
    - vòng theo dõi hỏi `GET /jobs?ids=` theo `SC_TOOL_MUSE_POLL_SECONDS`, ghi `stage` và `progress` vào ghi chú;
    - `done`: video vào kho (`source="incoming"`, tên `muse-<hội thoại>-<tin>.mp4`), `add_incoming` với `external_id`, tin gửi
      `sent`, gọi `ack`;
    - `logout` → câu cookie hết hạn + `mark_expired`; `quota` tuần và theo thời gian → câu và mốc + `set_blocked`; lỗi khác →
      nguyên câu;
    - app khởi động lại khi việc đang chạy thì vẫn nhận video; hội thoại bị xóa thì hủy hoặc `ack` việc ở `tool-muse`, không
      lỗi.
  - Verify: `uv run pytest tests/integration/muse_bridge/test_track.py -q`
  - Files: `app/modules/muse_bridge/{worker,service}.py`, `tests/integration/muse_bridge/test_track.py`
  - Dependencies: B7

- [x] **B9: Gửi lại, README, e2e** (S) — commit 6d3ceff
  - Acceptance:
    - "Gửi lại" gửi đúng chữ và ảnh của tin bằng Gmail và khung đang chọn, tạo việc mới; gửi bằng Gmail còn trong mốc hết lượt
      thì báo ngay, không gọi `tool-muse`;
    - README có mục Muse (chạy `tool-muse`, token, cách soát); `.env.example` có ba biến của bridge;
    - `e2e/test_muse.py`: bộ chọn hiện Gmail kèm trạng thái; hội thoại chưa chọn Gmail chỉ lưu tin. Không gửi video thật trong
      e2e.
  - Verify: `uv run pytest tests/integration/muse_bridge -q`; gate xanh
  - Files: `app/modules/muse_bridge/service.py`, `tests/integration/muse_bridge/test_retry.py`, `README.md`, `.env.example`,
    `e2e/test_muse.py`
  - Dependencies: B8

### Checkpoint 4: sau B6–B9

- [x] Gate xanh, coverage ≥ 80% (1656 passed, 97,5%)
- [x] Success criteria 1–7 của `SPEC-muse-bridge.md` có test integration với `tool-muse` giả

- [ ] **B10: Soát trên bench** (theo luật một bench)
  - Acceptance:
    - lấy khóa bench; ở `D:\support-creatives` `git switch main`, `git merge --no-ff vu-diep/select-gmail-per-chat`;
      `docker compose up -d --build`; cả `app` và `tool-muse` `healthy`; `tool-muse` không mở cổng ra máy;
    - chọn Gmail #1 trong một hội thoại: bộ chọn ra trạng thái đúng. Gửi prompt kèm 2 ảnh: dưới tin hiện câu hết lượt tuần
      nhanh, không qua 3 vòng nhắc (Gmail #1 đã hết lượt, không tốn gì);
    - cổng S3: với một Gmail còn lượt (bạn cung cấp), một tin chat ra video MP4 9:16 khoảng 10 giây ở bên trái, có trong
      `/media`;
    - log của `tool-muse` không có cookie, token hay mật khẩu proxy; chạy e2e của ticket; trả khóa; báo bạn xem gì.
  - Verify: theo luật một bench; `docker compose logs tool-muse` không có `hatch_sess=`
  - Files: (không sửa code; lỗi thì sửa trên nhánh ticket rồi merge lại)
  - Dependencies: M6, B9, `muse-login` T10
  - Kết quả 2026-12-25 (còn mở cổng S3):
    - đạt: `app` và `tool-muse` `healthy`, `docker compose port tool-muse 8766` không ra cổng; `selfcheck` dưới
      `xvfb-run -a` ra Chrome 159, `navigator.webdriver` false;
    - đạt: Gmail #1 "sẵn sàng" trong bộ chọn; gửi prompt kèm 2 ảnh, sau khoảng 4 phút dưới tin hiện "đã hết lượt video
      tuần này, dùng lại từ 01/01 23:03" (Muse: "weekly video generation limit"; ngày là ước tính bây giờ + 7 ngày như bản
      gốc, vì Muse không ghi ngày). Lô đầu kết thúc chưa có câu trả lời, `tool-muse` xếp lại sau 30 giây, lô hai đọc ra hết lượt;
    - đạt: log compose của `app` và `tool-muse`, `/data/logs/*.log`, `jobs.json` không có `hatch_sess`, token, `Bearer`,
      mật khẩu proxy hay data URL; `tool-muse` khoảng 800 MiB khi chạy một Chrome;
    - đạt: e2e `test_muse.py` + `test_chat.py` 5 passed (gồm lượt gửi thật với `SC_E2E_MUSE_GMAIL`);
    - sửa trong lúc soát: `selfcheck` không có DISPLAY báo dùng `xvfb-run -a` (README, SPEC sửa lệnh); e2e gửi thật đợi ảnh
      tải xong rồi bấm Gửi;
    - mở: cổng S3 (video MP4 thật) cần một Gmail còn lượt.
