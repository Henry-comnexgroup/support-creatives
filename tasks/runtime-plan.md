# Implementation Plan: browser-runtime (support-creatives)

Spec: `SPEC-browser-runtime.md` (**đã duyệt 2026-12-25**, D19). Bản đồ: `CAPABILITY-MAP.md`. Chi tiết từng task:
`tasks/runtime-todo.md`. Chia việc cho nhiều agent: `tasks/runtime-parallel.md`. Trạng thái: **đã duyệt 2026-12-25**. Spec
đổi thì sửa plan trước khi làm.

Plan của runtime nằm ở `tasks/runtime-*.md`, không ở `tasks/plan.md`/`tasks/todo.md`. Hai file đó là của `profiles`, đang
làm song song ở nhánh bên dưới. Nhờ vậy, rebase runtime lên `feat/profiles` không bao giờ xung đột ở `tasks/*`.

## Overview

Mở/tắt trình duyệt Camoucat theo profile ngay trên bảng `/profiles`:

- luôn qua proxy, kiểm tra proxy ngay trước khi mở;
- kiểm tra đĩa, `/dev/shm` trước khi mở; thiếu RAM thì báo lỗi, không kiểm tra trước;
- trạng thái tự làm mới; mở nhiều, tắt nhiều;
- xem ảnh màn hình; chế độ có cửa sổ qua WSLg bằng biến môi trường.

Làm trong worktree `D:\support-creatives-runtime`, nhánh `feat/browser-runtime`, xếp chồng lên `feat/profiles`. Không có
migration. `profiles` do session khác làm trên `feat/profiles`. Runtime rebase lên nhánh đó ở các mốc ghi trong
`tasks/runtime-parallel.md`, và không sửa file nào của profiles.

## Architecture Decisions

- **Một luồng nền `BrowserRuntime`** chạy vòng lặp asyncio riêng (trên Windows dùng `ProactorEventLoop` để mở được tiến trình
  con), trong đó có một phiên `async_playwright()`.
  - Route gọi `runtime.submit_open(...)`/`submit_close(...)` qua `asyncio.run_coroutine_threadsafe` rồi trả lời ngay.
  - Trạng thái (`RunState`: `starting`/`running`/`stopping`/`failed` + lý do, giờ, người, cờ `direct` khi mở bằng IP máy)
    nằm trong một dict có khóa
    `threading.Lock`.
- **`Launcher` là giao diện:** `async launch(options) -> Handle`; `Handle` có `close()`, `screenshot()`, `on_closed(cb)`,
  `current_page_info()`.
  - `CamoucatLauncher` dùng `AsyncNewBrowser(playwright, persistent_context=True, **options)`.
  - `FakeLauncher` cho test: mở ngay, lỗi theo kịch bản, đếm số lần chạy song song.
- **Các bước mở** nằm trong `service.open_profile`, chạy trong luồng nền theo thứ tự:
  1. guard (đang mở hay chưa);
  2. tài nguyên;
  3. `launch_spec`;
  4. chưa có proxy: tra IP máy bằng `proxies.checker.check(None, ...)`, lỗi thì dừng (không đụng kho proxy);
  5. có proxy: kiểm tra proxy bằng `proxies.checker.check` + `apply_check_result`, lỗi thì dừng (không bao giờ chuyển sang IP
     máy);
  6. `camoucat_options`;
  7. `launcher.launch` (trong `asyncio.wait_for` với `SC_BROWSER_LAUNCH_TIMEOUT`);
  8. `mark_opened`.

  Mỗi bước lỗi thì chuyển `failed` kèm câu tiếng Việt.
- **Database trong luồng nền:** mỗi lần mở mở một `Session` riêng từ `app.state.sessionmaker`. Không dùng chung session với
  request.
- **Giới hạn số lần mở cùng lúc:** một `asyncio.Semaphore(SC_BROWSER_LAUNCH_CONCURRENCY)` trong luồng nền. Lần chờ đến lượt
  vẫn hiện "Đang mở…".
- **Tắt app:** lifespan của app gọi `runtime.shutdown(timeout_each=10)`. Hàm này đóng mọi `Handle`, dừng Playwright rồi dừng
  vòng lặp. Lifespan hiện có trong `app/main.py` cần cho module gắn việc dọn dẹp vào, nên thêm `app.state.shutdown_hooks`.
- **Gắn vào profiles** qua `register_row_extension` và `register_delete_guard` (spec profiles). Không sửa template của
  profiles.
- **Không chờ `LaunchSpec` của profiles để bắt đầu.**
  - `options.py` khai báo một `Protocol` chỉ gồm các thuộc tính nó đọc: `fingerprint`, `data_dir`, `proxy`.
  - `LaunchSpec` của profiles (có ở P4) khớp Protocol này mà không cần sửa gì.
  - R2, R3, R5 test bằng một dataclass nhỏ trong `tests/support/browser.py`.
  - Từ R4 trở đi dùng `launch_spec` thật của profiles.
- **Hỏi lại tự động:** ô trạng thái ở trạng thái chuyển tiếp có `hx-get=/browser/{id}/cell hx-trigger="every 2s"`; ô ổn định
  thì không có `hx-trigger`, nên tự thôi hỏi.
- **Cảnh báo Camoucat:** `warnings.catch_warnings` quanh lần mở, ghi `LeakWarning` vào log mức cảnh báo.
- **Không truyền `i_know_what_im_doing`**, trừ khi Task 5 cho thấy kiểm tra fingerprint tự sinh của Camoucat từ chối bản của
  chính nó. Nếu phải truyền thì ghi lý do trong code.
- **Chế độ có cửa sổ:** `compose.yaml` thêm volume `${SC_X11_SOCKET_DIR:-./var/no-x11}:/tmp/.X11-unix`. Khi
  `SC_BROWSER_HEADED=1`, `options` đặt `headless=False`; thiếu `DISPLAY` thì báo lỗi trước khi gọi Camoucat.

## Task List

### Phase 1: Lõi chạy được với launcher giả

- [x] Task 1: Khung module, quyền `browser.run`, biến môi trường, `resources.py`
- [x] Task 2: `options.py` (`camoucat_options`) và giao diện `Launcher` + `FakeLauncher`
- [x] Task 3: `runtime.py`: luồng nền, trạng thái, giới hạn song song, timeout, trình duyệt tự đóng, tắt app
- [x] Task 4: `service.open_profile` (các bước mở), tắt, guard với profiles

### Checkpoint 1

- [x] Gate xanh

### Phase 2: Trình duyệt thật

- [x] Task 5: `CamoucatLauncher` + test Linux (qua proxy, cookie và fingerprint còn sau khi mở lại, proxy chết, chụp màn hình, đo RAM)

### Checkpoint 2

- [x] Gate xanh; test Linux xanh

### Phase 3: Giao diện

- [x] Task 6: Cột trạng thái, nút Mở/Tắt, mở nhiều/tắt nhiều, số đang chạy, hỏi lại tự động
- [x] Task 7: Chế độ có cửa sổ (compose, `.env.example`), thử tay qua WSLg
- [x] Task 8: Panel xem màn hình

- [ ] Task 10: Bỏ ngưỡng RAM, báo lỗi rõ khi thiếu RAM; thêm `libavcodec59` vào image (làm trước Task 9)

### Checkpoint 3

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh

### Phase 4: Hoàn tất

- [ ] Task 9: e2e browser-runtime (proxy tạm trên máy Windows qua `host.docker.internal`), README, đưa lên bench

### Checkpoint cuối

- [ ] Đủ 12 tiêu chí trong `SPEC-browser-runtime.md` → Success Criteria
- [ ] Bạn soát bench rồi mới push và mở PR

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Playwright async trong luồng riêng xung đột với uvicorn hoặc TestClient | Trung bình | Luồng có vòng lặp riêng, không đụng vòng lặp của uvicorn; Task 3 test bằng `FakeLauncher` qua đúng luồng đó; Task 5 test thật trong image |
| Trình duyệt treo khi tắt, làm app không tắt được | Trung bình | Mỗi trình duyệt chờ tối đa 10 giây rồi bỏ qua; `init: true` dọn tiến trình còn sót |
| `geoip=<IP>` cần database GeoIP; thiếu thì Camoucat lỗi | Thấp | Image đã có (`test_geoip_db.py`); lỗi thì báo "Không tra được vị trí của IP ra" |
| Proxy HTTP không mang UDP (WebRTC, QUIC) | Thấp | Camoucat tự xử lý và cảnh báo `proxy_http_no_udp`; cảnh báo vào log; test Linux kiểm tra không có request đi thẳng |
| Mở có cửa sổ không chạy trên máy khác (không có WSLg) | Thấp | Mặc định tắt; lỗi rõ ràng khi thiếu `DISPLAY`; README ghi cách bật trên Windows |
| e2e cần proxy mà bench gọi tới được | Trung bình | Proxy tạm trên máy Windows mở `0.0.0.0` ở cổng ngẫu nhiên; bench gọi qua `host.docker.internal`; tắt khi xong |
| Thiếu RAM khi mở nhiều trình duyệt | Trung bình | Không có ngưỡng (bạn chốt); Task 10 báo lỗi rõ khi mở thất bại hoặc trình duyệt chạy ngầm bị dừng; Task 9 ghi số đo RAM vào README |
| Phải chờ profiles (do session khác làm) ở R4, R6, R9 | Trung bình | R1–R3, R5, R7 không cần code profiles và làm trước; chờ thì lane runtime tạm nghỉ, không tự sửa nhánh profiles |
| Coverage giảm vì phần chỉ chạy trên Linux | Thấp | `CamoucatLauncher` mỏng, logic nằm ở `runtime`/`service`, được test bằng launcher giả |

## Open Questions

Xem `SPEC-browser-runtime.md` → Open Questions (5 câu, đều có phương án đề xuất).
