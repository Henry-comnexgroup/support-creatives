# Plan: D37: Gmail bị Meta chặn xác minh tự sang "Cần xác minh"; xem và thao tác trình duyệt profile qua web

Spec: `SPEC-amend-d37.md` (đã duyệt 2026-12-26). Task: `tasks/d37-todo.md`. Nhánh `vu-diep/muse-checkpoint`, cắt từ
`origin/main` (`3644fe1`), worktree `orca/workspaces/support-creatives/muse-checkpoint`.

Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt chạy tất cả các task").

## Tổng quan

Hai phần độc lập, làm trong cùng một nhánh:

1. **Phần A: nhận ra checkpoint và tự chuyển "Cần xác minh"** (`muse-login`, `muse-bridge`, `tool-muse`).
   - Lúc đăng nhập: `_wait_logged_in` đọc thêm nội dung `/api/session` và địa chỉ tab. Gặp checkpoint thì ném `Checkpoint`.
   - Lúc gửi: engine thấy tab ở `auth.meta.com` thì báo lỗi loại `checkpoint`, runner không thử lại.
   - Cả hai đường cùng đổ về `muse_login.mark_checkpoint`: Gmail sang `verify` (chỉ khi đang new/active), trạng thái Muse sang
     `login_failed` kèm lý do.
2. **Phần C: chế độ hiện trình duyệt `stream`** (`browser-runtime`).
   - Mỗi trình duyệt mở có một Xvfb và một x11vnc riêng, do app tự quản.
   - Camoucat vẽ lên màn hình đó qua tham số `virtual_display`.
   - Kênh WebSocket trong app chuyển byte tới x11vnc; trang noVNC hiện màn hình cho người dùng thao tác.

Phần B của spec (xử lý thủ công) gồm hai chỗ nhỏ: hook sau khi mở trình duyệt đi tới muse.ai cho Gmail `verify` (T3), và đổi trạng
thái bằng tay (đã có sẵn).

## Quyết định kỹ thuật

1. **`Checkpoint` là lớp con của `LoginFailed`** (`muse_login/errors.py`), có thuộc tính `reason` (checkpoint hay trang nhập mã).
   Code đang bắt `LoginFailed` vẫn chạy như cũ. Chỗ nào cần phân biệt thì bắt `Checkpoint` trước.
2. **Đọc nội dung `/api/session` trong cùng một lần `fetch`.** `_FETCH_STATUS` trả `{status, body_status}`, và `_status()` vẫn trả
   mã HTTP cho mọi chỗ đang dùng. Hàm mới `_session()` trả cả hai. Nội dung không phải JSON thì `body_status = None`, tức hành vi
   cũ.
3. **Nhận ra checkpoint chỉ bằng địa chỉ tab**, không bằng chữ, không thêm XPath. Chữ trên trang đổi theo ngôn ngữ, còn địa chỉ thì
   không.
   - Host `auth.meta.com` và đường dẫn bắt đầu bằng `/checkpoints/`: lý do **checkpoint**.
   - Host `auth.meta.com` với đường dẫn khác (trang nhập mã "Check your email", trang chọn tài khoản "Welcome to Muse"): lý do
     **trang nhập mã**.

   Cả hai đều chỉ tính sau bước bấm Confirm mật khẩu. Trước đó, trang đăng nhập bình thường của Muse có thể cũng nằm trên
   `auth.meta.com`; T2 kiểm lại điều này bằng ảnh chụp ở phần điều tra, và chỉ xét dấu hiệu trong `_wait_logged_in`.
4. **`muse_login.mark_checkpoint(db, gmail_id, reason)` là chỗ duy nhất đổi trạng thái.** Bridge (lúc gửi) và `ensure_cookies` /
   `_refresh` (lúc đăng nhập) đều gọi nó.
   - Gmail: hàm mới `gmail_accounts.service.flag_verify(db, gmail_id)` chỉ đổi khi status thuộc (`new`, `active`), và trả về đã
     đổi hay chưa.
   - Không dùng `set_status_many`, vì hàm đó đổi bất kể trạng thái cũ.
5. **tool-muse dùng lại đường `logout` cho `checkpoint`.**
   - Lỗi `Checkpoint(RuntimeError)` có `kind = "checkpoint"`. `submit_batch` đã đọc `getattr(e, "kind", None)`.
   - `_on_error`: `checkpoint` ghi `acc["cool"]` dạng `logout`, với `reason` là "Meta bắt xác minh"; `_fail(j, msg,
     "checkpoint", …)`.
   - Lịch xếp lượt không cần sửa: nó đã chặn nick có `cool.kind == "logout"` cho tới khi cookie đổi.
6. **Màn hình ảo do app quản, không dùng `headless="virtual"` của Camoucat.**
   - `headless="virtual"` tự chạy Xvfb nhưng không cho biết số màn hình, nên không gắn x11vnc vào được.
   - App chạy Xvfb bằng `-displayfd`, giống cách `camoucore.virtdisplay` làm để không tranh số, rồi đưa `virtual_display=":N"` và
     `headless=False` cho Camoucat. Đây là tham số công khai của Camoucat: nó đặt `DISPLAY` cho trình duyệt.
   - Màn hình ảo cố định 1920×1080 (spike S6: cỡ vừa khít vân tay làm cửa sổ tràn và Camoucat đổi `screen.width`).
7. **`StreamDisplays` là một lớp riêng (`browser_runtime/display.py`), cắm vào `BrowserRuntime` qua tham số.**
   - Runtime gọi `start(profile_id)` trước khi chạy `prepare()`, rồi gộp `virtual_display` vào `options`. Mở lỗi hay bị hủy thì
     gọi `stop(profile_id)`; đóng, hoặc trình duyệt tự đóng, cũng gọi `stop(profile_id)`.
   - `port(profile_id)` cho route WebSocket biết cổng x11vnc.
   - Ở chế độ `window` và `headless` không có `StreamDisplays`, nên code hiện tại không đổi.
   - Test dùng bản giả, không chạy Xvfb thật.
8. **`_headed` của runtime thành `display_mode`.** `window` và `stream` đều tính là "người dùng đóng được", nên đóng từ bên trong
   thì không báo "trình duyệt dừng bất ngờ". `headless` giữ như cũ.
9. **WebSocket tự kiểm tra đăng nhập.** `AuthMiddleware` bỏ qua scope không phải `http`, nên kết nối WebSocket không có
   `request.state.user`.
   - Thêm `identity.middleware.websocket_identity(websocket) -> (user, permissions)`. Hàm này dùng chung `_load` với middleware,
     đọc cookie phiên, và kiểm cả việc phải đổi mật khẩu.
   - Route stream đóng kết nối với mã 4401 (chưa đăng nhập), 4403 (thiếu quyền hoặc `Origin` lạ), 4404 (profile chưa mở hoặc
     không ở chế độ `stream`).
   - Test kiểm cả bốn trường hợp từ chối.
10. **Proxy byte hai chiều bằng `asyncio.open_connection("127.0.0.1", port)`.** Hai task chép qua lại: WebSocket → TCP và TCP →
    WebSocket. Bên nào đóng thì đóng bên kia. Không thêm gói Python: `websockets` đã có qua `uvicorn[standard]`.
11. **noVNC đóng gói tĩnh** trong `app/web/static/vendor/novnc/` (bản phát hành mới nhất lúc làm, chỉ thư mục `core/` và
    `vendor/pako`).
    - Ghi phiên bản và giấy phép MPL-2.0 vào `LICENSES.md` và `licenses/`. App không tải gì từ CDN.
    - Trang xem là template riêng, toàn trang, không dùng khung app.
    - `browser-view.js` (ES module) tạo `RFB` với `ws(s)://<host>/browser/{id}/stream`, `scaleViewport = true`, và có ô dán chữ.
12. **Icon `monitor`** lấy từ lucide-static cùng phiên bản đang dùng (1.96.0), giấy phép ISC đã có.
13. **Cột `muse_jobs.error_kind` giữ nguyên ràng buộc CHECK** (`'', logout, quota_week, quota_time, other`), không migration.
    - Việc bị checkpoint lưu `error_kind = 'other'`. `Failure.kind = "checkpoint"` chỉ dùng trong bộ nhớ, để `fail()` gọi
      `mark_checkpoint` thay cho `mark_expired`.
    - Không chỗ nào đọc lại cột này (chỉ `service.fail` ghi), và câu lỗi dưới tin đã nói rõ là checkpoint.
    - Sau này cần lọc theo loại thì thêm migration (hỏi trước).
14. **Spike S6 làm trước mọi code của Phần C**, trong một container bỏ đi chạy từ image bench (`docker run --rm`, không publish
    cổng, cài tạm `xvfb x11vnc` bằng root). Không đụng container bench.

## Đồ thị phụ thuộc

```
Phần A
T2 muse_login: nhận ra checkpoint ─► T3 mark_checkpoint + verify + hook ─┬─► T5 bridge
T4 tool-muse: lỗi checkpoint ────────────────────────────────────────────┘

Phần C
T1 spike S6 ─► T6 cấu hình SC_BROWSER_DISPLAY ─► T7 StreamDisplays + runtime ─┬─► T9 WebSocket ─► T10 trang xem
                                                                             └─► T8 Dockerfile
Cuối
T2…T10 ─► T11 tài liệu ─► T12 bench
```

Phần A và Phần C không đụng nhau, nên làm song song được. Plan vẫn làm tuần tự trong một phiên, vì mỗi task phải qua gate (khoảng
10 phút) trước khi commit. Phần A làm trước: nhỏ hơn, và cho ngay lợi ích (hết "sẵn sàng" sai, hết 5 phút thử lại).

## Danh sách task

### Phần 0: Spike

- [x] T1: Spike S6: Camoucat vẽ lên Xvfb của app qua `virtual_display`, x11vnc phục vụ được màn hình đó (S): `tasks/d37-spike.md`

### Checkpoint 0

- [x] S6 chạy được thì làm tiếp. Không chạy được thì dừng Phần C và hỏi người dùng (phương án ảnh chụp kèm chuyển cú bấm). Phần A
  vẫn làm.

### Phần 1: nhận ra checkpoint và tự chuyển "Cần xác minh"

- [ ] T2: `muse_login` đăng nhập nhận ra checkpoint và trang nhập mã → `Checkpoint` (M)
- [ ] T3: `mark_checkpoint`: Gmail sang `verify`, Muse sang `login_failed`; hook sau khi mở đi tới muse.ai cho Gmail `verify` (M)
- [ ] T4: tool-muse: engine nhận ra `auth.meta.com` → lỗi `checkpoint`, runner không thử lại (M)
- [ ] T5: bridge: lỗi `checkpoint` lúc gửi và lúc đăng nhập → câu mới, gọi `mark_checkpoint` (M)

### Checkpoint 1

- [ ] Gate xanh, test tool-muse xanh; tiêu chí 1 và 2 có test; báo người dùng tiến độ.

### Phần 2: chế độ `stream`

- [ ] T6: cấu hình `SC_BROWSER_DISPLAY` (`window` / `stream` / `headless`), suy từ `SC_BROWSER_HEADED` (S)
- [ ] T7: `StreamDisplays` (Xvfb + x11vnc) và gắn vào vòng đời mở/đóng của runtime (M)
- [ ] T8: Dockerfile thêm `xvfb x11vnc`; đo kích thước image (S)
- [ ] T9: WebSocket `/browser/{id}/stream`: tự kiểm đăng nhập, quyền, `Origin`; proxy byte tới x11vnc (M)
- [ ] T10: trang `/browser/{id}/view` với noVNC; nút "Xem và thao tác" ở chế độ `stream` (M)

### Checkpoint 2

- [ ] Gate xanh; build image local thành công (còn đủ chỗ trên ổ D); báo người dùng trước khi lên bench.

### Phần 3: tài liệu và bench

- [ ] T11: tài liệu: spec các module, README, `.env.example`, `CAPABILITY-MAP.md` (S)
- [ ] T12: bench: merge vào `main` local, build lại, e2e, kiểm tiêu chí 1–5; tiêu chí 6 do người dùng làm (M)

### Checkpoint 3: xong

- [ ] Tiêu chí 1–5 và 7–8 đạt; tiêu chí 6 chờ người dùng; ghi kết quả vào `tasks/d37-todo.md`.

## Rủi ro và cách đỡ

| Rủi ro | Mức | Cách đỡ |
|---|---|---|
| Camoucat trên Xvfb của app khác lúc chạy ngầm: cửa sổ không phủ màn hình, vân tay màn hình lệch | Vừa | S6 đo kích thước cửa sổ và `screen.*` trong trang; Xvfb lấy đúng kích thước vân tay |
| Không có trình quản lý cửa sổ: hộp thoại hay popup nằm lệch, khó bấm | Thấp | S6 xem thử; nếu cần thì thêm một trình quản lý cửa sổ nhẹ (hỏi trước, vì tăng image) |
| WebSocket lọt qua không cần đăng nhập, vì middleware bỏ qua scope `websocket` | Cao | Quyết định 9; test bốn trường hợp từ chối; soát lại ở T12 bằng `curl` không có cookie |
| Tiến trình Xvfb hay x11vnc sót lại khi trình duyệt chết bất ngờ | Vừa | `stop` gọi ở mọi đường thoát (mở lỗi, hủy, đóng, tự đóng, tắt runtime); test bằng `Popen` giả; T12 đếm tiến trình |
| Merge vào `main` local đụng nhánh muse-recovery (`muse_login`) và muse-history (`muse_bridge/service.py`), hai nhánh chỉ có trên bench | Vừa | Giữ phần sửa gọn trong hàm mới; gặp xung đột thì dừng và hỏi người dùng (luật một bench) |
| Ổ D còn khoảng 2,5 GB; build lại image bench cần chỗ | Vừa | Kiểm chỗ trống trước khi build (T8, T12); thiếu thì báo người dùng |
| Meta vẫn chặn sau khi người dùng xác minh tay; hoặc hết hẳn checkpoint trước khi kịp kiểm | Thấp | Tiêu chí 6 do người dùng làm và tùy Meta; tiêu chí 1–2 có test với trang giả |
| Bàn phím tiếng Việt qua VNC gõ sai dấu | Thấp | Ô dán chữ của noVNC (spec giả định 9) |

## Câu hỏi mở

Không còn. Mọi câu của spec đã chốt theo đề xuất.
