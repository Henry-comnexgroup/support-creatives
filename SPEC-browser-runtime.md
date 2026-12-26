# Spec: browser-runtime — mở/tắt trình duyệt theo profile

Module id: `browser-runtime` (xem `CAPABILITY-MAP.md`, D1, D2, D6, D8). Phụ thuộc: `profiles` (qua đó `proxies`).
Trạng thái: **đã duyệt 2026-12-25** (D19). Câu hỏi 2 đổi theo ý bạn: profile chưa gán proxy vẫn mở được, bằng IP của máy.
Sửa đổi **D20** duyệt cùng ngày: mặc định có cửa sổ, chỗ gắn cho module sau (`submit_on`), nút Mở/Tắt chỉ có icon.
Sửa đổi **D23** duyệt cùng ngày (mục ngay dưới): proxy SOCKS5 có mật khẩu dùng được trong trình duyệt.

Quy ước chung theo `SPEC-core.md`; quyền theo `SPEC-identity.md`. Profile, fingerprint, thư mục dữ liệu theo
`SPEC-profiles.md`. Spec này chỉ ghi phần riêng của `browser-runtime`.

## Sửa đổi D23 (2026-12-25, đã duyệt): proxy SOCKS5 có mật khẩu

Lúc duyệt gọi là D21; đổi sang D23 vì `main` đã có D21 (sniffing, và media cũng dùng D21) và `chat` dùng D22.

### Vấn đề (đã kiểm chứng trên bench 2026-12-25)

- Camoucat (Firefox điều khiển qua Playwright) **không gửi tên/mật khẩu cho proxy SOCKS5**. Một relay ghi log cho thấy
  Firefox chỉ chào `05 01 00`, tức chỉ đề nghị "không xác thực".
- Proxy SOCKS5 bắt buộc mật khẩu thì cắt kết nối, nên mọi trang báo `NS_ERROR_CONNECTION_REFUSED`. Ví dụ: proxy
  139.162.36.175 của profile "test", loại chỉ nói SOCKS5.
- Phép kiểm tra proxy của app (httpx) có gửi mật khẩu nên vẫn báo "Sống". Vì vậy profile vẫn mở được, nhưng không vào được
  trang nào.
- IP thật không lộ: trình duyệt báo lỗi chứ không đi thẳng ra mạng.
- Test cũ dùng trang đích trên 127.0.0.x không phát hiện ra lỗi này: Firefox không dùng proxy cho địa chỉ loopback, nên đi
  thẳng tới trang.

### Cách làm (bạn chọn ngày 2026-12-25)

Lúc đầu bạn duyệt cách làm cầu nối SOCKS5 trong app. Sau đó tìm ra Camoucat đã có sẵn cơ chế, chỉ chưa gắn cho kiểu mở của
app, nên bạn chọn dùng cơ chế có sẵn thay cho cầu nối:

- Juggler (phần điều khiển của Playwright nằm trong Firefox) nhận tên/mật khẩu SOCKS5 qua một init script có nhãn
  `camoufoxProxyAuth:`. Nó gỡ script này ra khỏi danh sách nên script không bao giờ tới trang web, rồi gắn mật khẩu vào proxy
  của context (RFC 1929). Camoucat tự gắn script này cho `new_context()`, nhưng **không** gắn cho persistent context mà app dùng.
- **Sửa:** `CamoucatLauncher.launch`, ngay sau khi mở, nếu proxy là `socks5` có tên đăng nhập thì gọi
  `context.add_init_script(proxy_auth_init_script(auth))`, với `auth` lấy bằng `socks5_auth(proxy)` của Camoucat. Proxy
  `http`/`https`, và `socks5` không mật khẩu, không đổi.
- Tên miền vẫn do proxy tra (Juggler dùng `TRANSPARENT_PROXY_RESOLVES_HOST`), DNS không tra từ máy.
- Mật khẩu nằm trong tiến trình chính của Firefox, không tới trang web hay tiến trình nội dung. Không ghi vào log.
- Không mở thêm cổng, không thêm thư viện. Dùng hai hàm nội bộ của Camoucat (`camoucore.camoucat.ip`), đã ghim bản (D1); test
  Linux sẽ đỏ nếu bản mới đổi cách này.
- Đã thử trên bench ngày 2026-12-25 với proxy của profile "test": https://api.ipify.org trả về IP của proxy, Google mở được,
  `window.camoufoxProxyAuth` là `undefined` trong trang.
- Không đổi: phép kiểm tra proxy trước khi mở, `geoip`, giao diện, quyền, database.

### D23 — sửa ở đâu

`app/modules/browser_runtime/launcher.py` (một hàm thuần `socks5_auth_script(proxy)` và lời gọi `add_init_script`), test unit
và `tests/linux/test_browser_runtime.py`, README mục "Trình duyệt" một dòng.

### D23 — Testing

- **Unit:** `socks5_auth_script`: `socks5` có tên/mật khẩu → script có nhãn `camoufoxProxyAuth:` và đúng host, cổng;
  `socks5` không mật khẩu, `http`, `https`, không proxy → `None`. Lỗi mở không lộ mật khẩu (như cũ).
- **Linux (Camoucat thật, `--network none`):** trang đích trên 127.0.0.2 và pref `network.proxy.allow_hijacking_localhost =
  true` để Firefox buộc phải đi qua proxy.
  - Qua proxy SOCKS5 giả bắt buộc mật khẩu: trang tải được, proxy giả nhận CONNECT theo tên miền.
  - Đối chứng: cùng proxy nhưng không gắn script → trang lỗi (chứng minh test thật sự đi qua proxy).
  - Proxy HTTP có mật khẩu: trang tải được và proxy giả ghi nhận request. Nếu hỏng thì báo bạn trước khi sửa.
- **Bench:** mở profile "test", vào https://api.ipify.org thấy IP của proxy, không phải IP máy (bạn kiểm tay).

### D23 — Boundaries

- **Luôn làm:** chỉ gắn script cho proxy `socks5` có mật khẩu; không ghi mật khẩu vào log hay vào câu báo lỗi.
- **Hỏi trước:** nâng bản Camoucat; thêm thư viện proxy.
- **Không bao giờ:** để trình duyệt đi thẳng khi proxy lỗi; để script mật khẩu tới trang web.

### D23 — Success Criteria

1. Profile "test" trên bench vào được mọi trang; https://api.ipify.org hiện IP của proxy, không phải IP máy.
2. Test unit và Linux ở trên xanh; test đối chứng chứng minh trang đi qua proxy.
3. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e đủ các module xanh trên bench.

## Sửa đổi D37 (2026-12-26, đã duyệt): xem và thao tác trình duyệt qua web (`stream`)

Chi tiết ở `SPEC-amend-d37.md`, spike ở `tasks/d37-spike.md`. Cấu hình mới `SC_BROWSER_DISPLAY` chọn một trong ba cách hiện:

| Giá trị | Cách hiện | Dùng ở |
|---|---|---|
| `window` | có cửa sổ trên màn hình máy chạy Docker (WSLg), như D20 | máy local, bench |
| `stream` | có cửa sổ trên màn hình ảo trong container; xem và thao tác qua trang "Xem và thao tác" | máy chủ Linux (production) |
| `headless` | chạy ngầm, chỉ có "Xem màn hình" (ảnh chụp) | image test |

Để trống thì suy từ `SC_BROWSER_HEADED` như cũ (`1` → `window`, `0` → `headless`). Giá trị khác thì app không chạy và nói rõ.

- **Màn hình ảo:** mỗi trình duyệt `stream` có một Xvfb riêng (số màn hình từ `:100`, không đụng màn hình của máy như WSLg `:0`;
  cỡ cố định 1920×1080, lớn bằng hoặc hơn vân tay)
  và một x11vnc chỉ nghe `127.0.0.1`, không mật khẩu (`browser_runtime/display.py`). Camoucat vẽ lên đó qua
  `virtual_display=":N"`. Runtime tắt cả hai ở mọi đường thoát: mở lỗi, hủy, Tắt, người dùng đóng trình duyệt, tắt app.
- **Kênh web:** WebSocket `/browser/{id}/stream` chuyển byte giữa noVNC và x11vnc. `AuthMiddleware` bỏ qua WebSocket, nên route
  tự kiểm tra cookie phiên (`identity.middleware.websocket_identity`), quyền `browser.run` và `Origin` trước khi nhận kết nối:
  4401 chưa đăng nhập (hoặc phải đổi mật khẩu), 4403 thiếu quyền hoặc `Origin` lạ, 4404 profile không có stream.
- **Trang xem:** `/browser/{id}/view` mở ở tab mới, dùng noVNC 1.7.0 đóng gói trong `app/web/static/vendor/novnc` (MPL-2.0).
  Có trạng thái kết nối, nút "Kết nối lại", và ô "Gửi chữ" (dán qua clipboard rồi Ctrl+V). Dòng của profile đang chạy ở chế độ
  `stream` có thêm nút icon `monitor` "Xem và thao tác".
- **Image:** stage `stream` (trên `deps`) cài `xvfb x11vnc`, khoảng 22 MB. Mỗi trình duyệt `stream` tốn thêm khoảng 110 MB RAM.
- **Đóng từ bên trong:** ở `stream`, trình duyệt người dùng đóng (đóng tab cuối) được coi như đóng cửa sổ ở `window`, không báo
  "dừng bất ngờ".
- Không thêm cổng publish nào.

## Objective

Từ bảng profile, bấm "Mở" để chạy một trình duyệt Camoucat của profile đó, và "Tắt" để đóng nó:

- trình duyệt dùng đúng fingerprint và thư mục dữ liệu của profile, nên cookie và đăng nhập còn lại giữa các lần mở;
- profile có proxy thì luôn đi qua proxy đó (D8), proxy không dùng được thì không mở; profile chưa gán proxy thì mở bằng
  IP của máy (D19);
- mặc định trình duyệt có cửa sổ trên màn hình của máy chạy Docker, để bạn nhìn thấy (D20, không dùng noVNC). Máy không có
  màn hình (máy chủ) đặt một biến môi trường để chạy ngầm (headless);
- module làm sau chạy được việc của nó trên trình duyệt đang mở của một profile, qua `submit_on` (D20);
- không giới hạn số trình duyệt mở cùng lúc; máy thiếu tài nguyên thì từ chối mở và nói rõ thiếu gì (D6).

**Người dùng (có quyền):** mở, tắt một hoặc nhiều profile; xem profile nào đang chạy; xem ảnh màn hình của trình duyệt đang
chạy (cần khi chạy ngầm, hoặc khi mở app từ máy khác).

**Module khác (code):** chạy việc trên trình duyệt của một profile đang mở (D20).

**Ngoài phạm vi v1:**

- thao tác trên một trang web cụ thể: để các module sau; chúng dùng `get_xpath` và `submit_on` theo
  `docs/browser-modules.md`
- giao diện chạy việc, hàng đợi việc lưu database, chọn có cửa sổ hay chạy ngầm theo từng lần bấm (D20)
- điều khiển trình duyệt từ xa qua web (noVNC, stream màn hình): D2. **D37 đã làm** (chế độ `stream`, xem đầu file)
- hẹn giờ tự tắt, tự mở lại khi trình duyệt chết
- giới hạn số trình duyệt theo người dùng

### Giả định

1. **Mở một profile** = một tiến trình Camoucat với `persistent_context=True`:
   - `user_data_dir` là thư mục dữ liệu của profile;
   - `fingerprint` là bản đã lưu;
   - luôn có `telemetry=False` (D1);
   - mở ra một tab trống.

   Cảnh báo `LeakWarning` của Camoucat không bị tắt mà ghi vào log.
2. **Profile có proxy: trước khi mở, kiểm tra proxy** bằng đúng phép kiểm tra của `proxies` (một request qua proxy tới
   `SC_PROXY_CHECK_URL`), và cập nhật luôn trạng thái proxy trong kho.
   - Lỗi: không mở, báo "Proxy lỗi: <lý do>. Không mở trình duyệt để tránh lộ IP thật."
   - Được: truyền IP ra cho Camoucat (`geoip=<IP ra>`, tra offline bằng database GeoIP có sẵn), để múi giờ, ngôn ngữ, vị trí
     và IP WebRTC khớp với nước của proxy.
3. **Profile chưa có proxy thì mở bằng IP của máy** (bạn chốt 2026-12-25, D19).
   - Trước khi mở, tra IP ra của máy bằng chính phép kiểm tra của `proxies` nhưng không qua proxy (`check(None, ...)` tới
     `SC_PROXY_CHECK_URL`). Sau đó truyền `geoip=<IP máy>`, để múi giờ, ngôn ngữ và vị trí khớp với IP thật.
   - Tra lỗi (máy không ra được Internet) thì không mở, báo "Không tra được IP của máy: <lý do>".
   - Ô trạng thái ghi "Đang chạy · IP máy", để không nhầm với profile có proxy.
   - Profile **có** proxy mà proxy lỗi thì không bao giờ chuyển sang IP máy (D8).
4. **Kiểm tra tài nguyên trước mỗi lần mở (D6).** Thiếu một trong hai thứ dưới đây thì từ chối, báo số còn và số cần, ví dụ
   "Ổ đĩa chứa dữ liệu còn 640 MB trống, cần tối thiểu 1024 MB để mở thêm trình duyệt".
   - **RAM không kiểm tra trước** (bạn chốt 2026-12-25): dựa vào hạ tầng đang chạy. Thiếu RAM thì lần mở thất bại, hoặc
     trình duyệt đang chạy ngầm bị dừng; cả hai đều báo lỗi rõ ở ô trạng thái (giả định 8).
   - **Ổ đĩa** chứa `SC_DATA_DIR` còn ≥ `SC_BROWSER_MIN_FREE_DISK_MB` (mặc định 1024).
   - **`/dev/shm`** còn ≥ `SC_BROWSER_MIN_FREE_SHM_MB` (mặc định 256). Compose đặt `shm_size: 1gb`, và mọi trình duyệt dùng
     chung phần này.

   Không có giới hạn cứng về số trình duyệt.
5. **Mỗi profile chỉ mở một lần tại một thời điểm.** Bấm "Mở" khi profile đang mở hoặc đang chạy thì báo "Profile đang
   mở".
6. **Mở chạy nền.** Bấm "Mở" thì dòng chuyển sang "Đang mở…" ngay. Bảng tự hỏi lại mỗi 2 giây cho tới khi xong.
   - Xong: "Đang chạy" kèm giờ mở và người mở.
   - Lỗi: pill đỏ "Không mở được", rê chuột xem lý do.
   - Tối đa `SC_BROWSER_LAUNCH_CONCURRENCY` (mặc định 3) lần mở chạy cùng lúc; các lần khác chờ đến lượt.
   - Mỗi lần mở chờ tối đa `SC_BROWSER_LAUNCH_TIMEOUT` (mặc định 60) giây, tính cả bước kiểm tra proxy hoặc tra IP máy.
7. **Trạng thái nằm trong bộ nhớ của tiến trình app**, không lưu database: Đang mở, Đang chạy, Đang tắt, Không mở được
   (kèm lý do, giữ đến lần mở sau).
   - App dùng đúng một tiến trình uvicorn, như hiện nay.
   - Lúc app tắt, nó đóng lần lượt từng trình duyệt, mỗi cái chờ tối đa 10 giây, để cookie kịp ghi xuống đĩa.
   - Container chết đột ngột thì trình duyệt chết theo (`init: true` dọn tiến trình con); lần sau mở lại bình thường.
8. **Trình duyệt tự đóng:**
   - chế độ có cửa sổ (người dùng có thể bấm X): bỏ profile khỏi danh sách đang chạy, ghi log;
   - chạy ngầm (không ai bấm X được, nên đó là crash, kể cả bị hệ điều hành dừng vì hết RAM): chuyển "Không mở được" với
     lý do "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM.", ghi log mức cảnh báo;
   - mở thất bại vì tiến trình trình duyệt bị dừng giữa chừng: lý do kèm "Có thể máy không đủ RAM."
9. **Xem màn hình:**
   - nút "Xem màn hình" ở dòng đang chạy mở panel có ảnh chụp tab đang hiện, kèm địa chỉ và tiêu đề trang;
   - nút "Chụp lại" để chụp ảnh mới;
   - ảnh chụp lúc bấm, trả thẳng về trình duyệt của người xem, không lưu.

   Khi chạy ngầm, hoặc khi mở app từ máy khác, đây là cách duy nhất để thấy trình duyệt đang ở đâu.
10. **Chế độ có cửa sổ là mặc định** (D20): `SC_BROWSER_HEADED` mặc định `1`; đặt `0` thì chạy ngầm.
    - Cửa sổ hiện trên màn hình của **máy chạy Docker**, qua WSLg của Docker Desktop. Đã thử ngày 2026-12-25 trên máy này:
      mở được có cửa sổ, chụp được màn hình, fingerprint giống lúc chạy ngầm.
    - Ai mở app từ máy khác trong mạng nội bộ thì không thấy cửa sổ đó, chỉ dùng được "Xem màn hình".
    - `compose.yaml` có một volume `${SC_X11_SOCKET_DIR:-./var/no-x11}:/tmp/.X11-unix` (socket X của WSLg); `DISPLAY` lấy
      từ `.env`. Không thêm file compose, không thêm cổng (D2, `SPEC-core.md` → Docker).
    - `.env.example` ghi sẵn bộ giá trị cho WSLg: `SC_BROWSER_HEADED=1`,
      `SC_X11_SOCKET_DIR=/run/desktop/mnt/host/wslg/.X11-unix`, `DISPLAY=:0`. `.env` của bench có đúng ba dòng này.
    - Trước khi mở có cửa sổ, kiểm tra có `DISPLAY`, và với màn hình cục bộ (`:0`, `:0.0`, `unix:0`) thì kiểm tra cả socket
      `/tmp/.X11-unix/X<số>`. `DISPLAY` dạng `máy:số` (qua mạng) thì không kiểm tra socket.
    - Thiếu màn hình thì **không mở** và không tự chuyển sang chạy ngầm (D20-1), báo "Chưa có màn hình cho chế độ có cửa sổ.
      Cấu hình WSLg theo README, hoặc đặt SC_BROWSER_HEADED=0 để chạy ngầm." Lúc khởi động, app ghi một cảnh báo nếu gặp cấu
      hình này.
    - Máy chủ chạy thật (không có màn hình) và image test đặt `SC_BROWSER_HEADED=0`; README ghi rõ.
    - e2e trên bench bật cửa sổ thật trên màn hình trong lúc chạy, vài giây mỗi profile.
11. **Đổi proxy hay Gmail của profile đang chạy** thì có hiệu lực ở lần mở sau. Xóa profile đang chạy và "Tạo lại
    fingerprint" khi đang chạy đều bị chặn, qua `register_delete_guard` của profiles.
12. **Quyền:** `browser.run` (mở, tắt, xem màn hình); nhóm `member` mặc định có (đến D27; từ D27, `SPEC-amend-d26-d31.md`, không cấp mặc định cho ai). Không có quyền này thì vẫn thấy cột trạng
    thái, nhưng không có nút.
13. **Chỗ gắn cho module sau** (D20): module khác chạy việc trên trình duyệt đang mở qua `submit_on` (xem "Hợp đồng cho
    module khác"). `browser-runtime` không tự thao tác trên trang nào, và không thêm quyền cho việc này: module gọi
    `submit_on` tự kiểm tra quyền của nó. Cách viết một module như vậy nằm ở `docs/browser-modules.md`. Không tạo sẵn thư
    mục module rỗng trong `app/modules/` (D20-2).

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `browser.run` | Mở, tắt trình duyệt của profile, xem màn hình | không ai (D27, trước đó `member`) (và `admin`) |

## Dữ liệu

Không có bảng mới. Giờ mở gần nhất ghi vào `profiles.last_opened_at` qua `mark_opened` của profiles. Trạng thái chạy chỉ nằm
trong bộ nhớ (giả định 7).

## Giao diện (gắn vào `/profiles`)

Qua `register_row_extension` của profiles:

- **Cột "Trình duyệt":**
  - "Đang chạy" (xanh) kèm giờ mở và người mở; profile không có proxy thì thêm "· IP máy"
  - "Đang mở…" hoặc "Đang tắt…" (vàng)
  - "Không mở được" (đỏ), rê chuột xem lý do
  - "—" khi đang tắt
- **Nút chỉ có icon, rê chuột mới hiện chữ** (D20, bạn yêu cầu 2026-12-25): không có chữ trên nút; chữ nằm trong `title`
  (hiện khi rê chuột) và `aria-label`, qua macro `icon_button` có sẵn.
- **Nút ở mỗi dòng** (`browser.run`), hiện theo trạng thái:
  - icon `play`, title "Mở trình duyệt <tên profile>"
  - icon `square`, title "Tắt trình duyệt <tên profile>"
  - icon `eye`, title "Xem màn hình <tên profile>"
- **Thanh chọn nhiều:** icon `play`, title "Mở trình duyệt các profile đã chọn"; icon `square`, title "Tắt trình duyệt các
  profile đã chọn". Mở nhiều thì từng profile vẫn qua đủ các bước kiểm tra. Dòng nào không mở được thì báo lý do ở chính
  dòng đó.
- **Tiêu đề trang:** "N trình duyệt đang chạy".
- **Hỏi lại tự động:** dòng ở trạng thái "Đang mở…" hoặc "Đang tắt…" tự làm mới mỗi 2 giây; trạng thái ổn định thì thôi hỏi.

Route của module:

- `POST /browser/{profile_id}/open`
- `POST /browser/{profile_id}/close`
- `POST /browser/open-many`, `POST /browser/close-many`
- `GET /browser/{profile_id}/cell`: trả phần dòng để hỏi lại
- `GET /browser/{profile_id}/screen`: panel xem màn hình
- `GET /browser/{profile_id}/screen.png`: ảnh chụp

## Kiến trúc

- **Một luồng riêng chạy vòng lặp asyncio**, trong đó có một phiên Playwright async dùng cho mọi trình duyệt.
  - Route gửi việc sang luồng đó và trả lời ngay, không chờ trình duyệt mở xong.
  - Lý do: tách khỏi vòng lặp của uvicorn, chỉ một tiến trình driver Node cho mọi trình duyệt, chạy được cả trên Windows (máy
    dev) lẫn Linux.
- **Bộ phận mở trình duyệt thay được** (giao diện `Launcher`). Test thường dùng một launcher giả. Test Linux trong image
  test dùng Camoucat thật.
- **Tùy chọn mở là hàm thuần:** `camoucat_options(spec, exit_ip, settings)` trả các tham số cho Camoucat, nên test được
  không cần trình duyệt.

## Hợp đồng cho module khác

```python
from app.modules.browser_runtime.service import ProfileClosed, ProfileNotRunning, runtime_of

runtime = runtime_of(app)
runtime.status(profile_id)  # RunState | None
runtime.running_ids()  # set[int]

# D20: chạy việc trên trình duyệt đang mở
state = runtime.wait_running(profile_id, timeout=90)  # RunState; mở lỗi thì raise kèm lý do
future = runtime.submit_on(profile_id, read_title, timeout=120)  # concurrent.futures.Future[str]
title = future.result()


async def read_title(context: BrowserContext) -> str:
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto("https://example.com")
    return await page.title()
```

Quy tắc của `submit_on` và `wait_running` (D20):

- `action` chạy trên luồng trình duyệt của runtime (cùng vòng lặp asyncio với Playwright) và nhận `BrowserContext` của
  profile. Kết quả hoặc lỗi trả về qua `Future`.
- Profile chưa chạy thì `submit_on` raise `ProfileNotRunning` ngay, không tự mở. Module sau tự gọi `service.open_profile`
  (đủ các bước kiểm tra tài nguyên, proxy) rồi `wait_running`.
- `wait_running` trả `RunState` khi profile "Đang chạy"; profile chuyển sang "Không mở được" thì raise `LaunchError` kèm lý
  do; không có trạng thái nào (chưa ai bấm mở) thì raise `ProfileNotRunning`; quá giờ thì `TimeoutError`.
- Mỗi profile chạy một `action` tại một thời điểm; `action` thứ hai chờ đến lượt, không chen vào cùng tab. Các profile khác
  nhau chạy song song. Thời gian chờ đến lượt tính vào `timeout`.
- Quá `timeout` giây: `action` bị hủy, `Future` báo `TimeoutError`, trình duyệt vẫn mở.
- Bấm "Tắt" hoặc đóng cửa sổ khi `action` đang chạy hay đang chờ: `action` bị hủy, `Future` báo `ProfileClosed`.
- App tắt: hủy các `action` đang chạy và đang chờ, rồi mới đóng trình duyệt.
- Lỗi trong `action` được ghi log (không kèm tham số của `action`) và không làm trình duyệt đóng.
- `Handle` có thêm thuộc tính `context` (`BrowserContext` của Playwright; launcher giả trả context giả).

## Tech Stack bổ sung

Không thêm thư viện:

- ổ đĩa và `/dev/shm` đọc bằng `shutil.disk_usage`;
- trình duyệt dùng `camoucat.async_api`.

**Biến môi trường mới:**

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_BROWSER_HEADED` | `1` (D20) | `1`: trình duyệt có cửa sổ (cần `DISPLAY` và socket X); `0`: chạy ngầm |
| `SC_BROWSER_DISPLAY` | trống (D37) | `window`, `stream` hoặc `headless`; trống thì suy từ `SC_BROWSER_HEADED` |
| `SC_BROWSER_MIN_FREE_DISK_MB` | `1024` | Dung lượng trống tối thiểu ở ổ chứa `SC_DATA_DIR` |
| `SC_BROWSER_MIN_FREE_SHM_MB` | `256` | `/dev/shm` trống tối thiểu |
| `SC_BROWSER_LAUNCH_CONCURRENCY` | `3` | Số lần mở chạy cùng lúc |
| `SC_BROWSER_LAUNCH_TIMEOUT` | `60` | Giây chờ tối đa cho một lần mở |
| `SC_X11_SOCKET_DIR` | `./var/no-x11` | Chỉ dùng trong `compose.yaml`: thư mục socket X gắn vào `/tmp/.X11-unix`; WSLg là `/run/desktop/mnt/host/wslg/.X11-unix` |
| `DISPLAY` | trống | Màn hình X trong container; WSLg là `:0` |

## Project Structure

```
app/modules/browser_runtime/
  __init__.py          → register(app): route, quyền, gắn vào bảng profile, guard, đóng trình duyệt khi app tắt
  permissions.py       → browser.run
  resources.py         → ổ đĩa, /dev/shm; câu báo thiếu tiếng Việt
  options.py           → camoucat_options(spec, exit_ip, settings)
  launcher.py          → Launcher thật (camoucat.async_api) và giao diện cho launcher giả
  runtime.py           → luồng nền, trạng thái từng profile, mở/tắt, giới hạn số lần mở cùng lúc, đóng khi app tắt,
                         submit_on/wait_running và khóa theo profile (D20)
  service.py           → runtime_of, các bước mở: tài nguyên → proxy (hoặc IP máy) → mở → mark_opened;
                         xuất ProfileNotRunning, ProfileClosed
  routes.py
  templates/runtime/   → ô trạng thái, nút, thanh chọn nhiều, panel xem màn hình
tests/unit/browser_runtime/, tests/integration/browser_runtime/, tests/linux/test_browser_runtime.py
tests/support/browser.py → launcher giả; D20 thêm FakeContext/FakePage cho module sau viết test không cần Camoucat
docs/browser-modules.md  → D20: cách viết một module dùng trình duyệt, kèm module mẫu
e2e/test_browser_runtime.py
```

Sửa ở chỗ khác:

- `app/config.py`: `browser_headed` mặc định `True` (D20);
- `compose.yaml`: một volume cho socket X (giả định 10);
- `proxies.checker.check`: nhận thêm `proxy_url=None`, nghĩa là kết nối thẳng (để tra IP máy, giả định 3). Chỉ thêm, không
  đổi hành vi cũ;
- `.env.example`, `README.md`: các biến mới, cách bật chế độ có cửa sổ trên Windows; D20: bộ giá trị WSLg ghi sẵn, máy
  chủ không màn hình đặt `SC_BROWSER_HEADED=0`.

## Testing Strategy

- **Unit:**
  - `resources`: đĩa và `/dev/shm` từ số giả; câu báo thiếu cho từng loại
  - `options`: có proxy → `proxy` và `geoip` đúng; không proxy → không có `proxy`, `geoip` là IP máy; `headless` theo `SC_BROWSER_HEADED`; luôn có `telemetry=False`;
    fingerprint và `user_data_dir` đúng
  - trạng thái: mở → đang chạy → tắt; mở lần hai bị từ chối; lỗi giữ lý do; giới hạn số lần mở cùng lúc; trình duyệt tự đóng
    thì rời danh sách
  - D20, cấu hình: mặc định `browser_headed` là `True`; `SC_BROWSER_HEADED=0` thì chạy ngầm
  - D20, màn hình: có cửa sổ mà thiếu `DISPLAY`, hoặc `DISPLAY=:0` mà thiếu socket `X0` → lỗi với câu mới, launcher không
    được gọi; `DISPLAY` dạng `máy:0` không kiểm tra socket; cảnh báo lúc khởi động
  - D20, `submit_on` (launcher giả, context giả): chạy `action` với đúng context; chưa chạy → `ProfileNotRunning`; hai
    `action` cùng profile chạy lần lượt, khác profile chạy song song; quá `timeout` → `TimeoutError` và profile vẫn "Đang
    chạy"; tắt khi đang chạy hoặc đang chờ → `ProfileClosed`; lỗi trong `action` → `Future` báo lỗi, profile vẫn chạy; app
    tắt → `action` bị hủy trước khi đóng trình duyệt
  - D20, `wait_running`: trả `RunState`; mở lỗi → `LaunchError` kèm lý do; chưa ai mở → `ProfileNotRunning`; quá giờ →
    `TimeoutError`
  - D20, tài liệu: đoạn module mẫu trong `docs/browser-modules.md` chạy được với launcher giả
- **Integration** (launcher giả):
  - route mở và tắt, hỏi lại trạng thái, mở nhiều, tắt nhiều
  - proxy lỗi → không gọi launcher, proxy được cập nhật sang `error`
  - chưa có proxy → tra IP máy rồi mở, không đụng kho proxy; tra lỗi → từ chối; thiếu tài nguyên → từ chối kèm số liệu
  - xóa profile đang chạy và "Tạo lại fingerprint" khi đang chạy đều bị chặn
  - quyền `browser.run`: không có thì không có nút, các route trả 403
  - D20: các nút Mở, Tắt (ở dòng và ở thanh chọn nhiều) không có chữ, có `title` và `aria-label` đúng câu
  - app tắt thì mọi trình duyệt giả được đóng
- **Linux** (image test, Camoucat thật, `--network none`, dùng proxy tạm và server tạm sẵn có trong `tests/support`):
  - mở profile qua proxy HTTP tạm: proxy ghi nhận request, server đích nhận request đi qua proxy
  - tắt rồi mở lại: cookie và localStorage còn; user agent, màn hình, số nhân, GPU, font giống lần trước
  - proxy chết: không mở, và server đích không nhận request nào
  - không proxy: `SC_PROXY_CHECK_URL` trỏ vào server IP tạm, trình duyệt mở và nạp được trang của server tạm đi thẳng
  - chụp màn hình ra PNG hợp lệ
  - D20: mở profile (chạy ngầm), `submit_on` một `action` vào trang của server tạm, đọc đúng tiêu đề
- **e2e trên bench:**
  - e2e chạy một proxy HTTP tạm trên máy Windows; bench gọi tới nó qua `host.docker.internal`
  - tạo profile gán proxy đó, bấm "Mở", chờ "Đang chạy", "Xem màn hình" thấy ảnh, bấm "Tắt"
  - proxy hỏng: "Không mở được" kèm lý do
  - profile không proxy: "Mở" → "Đang chạy · IP máy" → "Tắt"
  - tự dọn dữ liệu e2e
- **Kiểm tra tay chế độ có cửa sổ** trên máy này (WSLg), ghi kết quả và ảnh vào báo cáo bench: bench để mặc định, bấm
  "Mở" thì cửa sổ hiện; bấm X thì cột về "—"; mở lại thì cookie còn; rê chuột vào nút thấy chữ.
- **Coverage:** giữ ngưỡng 80%. Phần chỉ chạy trên Linux được tính khi chạy trong image test.

## Boundaries (thêm cho browser-runtime)

- **Luôn làm:**
  - profile có proxy: kiểm tra proxy ngay trước mỗi lần mở; lỗi thì không mở
  - `telemetry=False`
  - đóng trình duyệt cho sạch khi app tắt
  - ghi log lý do mở thất bại, nhưng không ghi mật khẩu proxy
  - kiểm tra màn hình trước khi mở có cửa sổ (D20)
  - hủy `action` đang chạy trước khi đóng trình duyệt (D20)
- **Hỏi trước:**
  - thêm giới hạn số trình duyệt
  - thêm cổng, service hay file compose
  - tự động thao tác trên trang web
  - thêm giao diện chạy việc, hay thêm quyền cho `submit_on` (D20)
- **Không bao giờ:**
  - mở trình duyệt bằng kết nối thẳng khi profile có proxy (D8)
  - bật telemetry
  - lưu ảnh chụp màn hình xuống đĩa
  - đưa mật khẩu proxy vào log, vào trang hay vào thông báo lỗi
  - viết thao tác cho một trang web cụ thể bên trong `browser-runtime` (D20)
  - cho hai `action` chạy cùng lúc trên một profile (D20)
  - thiếu màn hình mà tự chuyển sang chạy ngầm (D20-1)

## Success Criteria

1. Profile có proxy tốt: bấm "Mở" thì dòng hiện "Đang mở…" rồi "Đang chạy" trong vòng 60 giây. Trình duyệt đi qua proxy
   (test Linux thấy request đi qua proxy tạm), múi giờ theo IP ra.
2. Tắt rồi mở lại cùng profile: cookie còn; user agent, màn hình, số nhân, GPU, font không đổi.
3. Proxy chết: không mở, dòng báo "Không mở được: Proxy lỗi…", proxy chuyển sang "Lỗi" trong kho, không có request nào đi
   thẳng ra ngoài.
4. Profile chưa có proxy: mở bằng IP của máy, ô trạng thái ghi "IP máy", múi giờ theo IP máy. Máy không ra được Internet
   thì không mở, báo lý do.
5. Đặt `SC_BROWSER_MIN_FREE_DISK_MB` cao hơn dung lượng trống: từ chối, báo số MB còn và cần. Trình duyệt chạy ngầm bị
   dừng đột ngột: ô trạng thái báo "Trình duyệt dừng đột ngột. Có thể máy không đủ RAM."
6. Bấm "Mở" lần hai khi đang mở: bị từ chối. Mở 5 profile cùng lúc: không quá `SC_BROWSER_LAUNCH_CONCURRENCY` lần mở chạy
   song song, cả 5 cuối cùng đều chạy.
7. Xóa profile đang chạy bị chặn; tắt xong thì xóa được.
8. "Xem màn hình" của profile đang chạy ngầm trả ảnh PNG của tab hiện tại.
9. Có cửa sổ là mặc định (D20): bench chỉ có ba dòng WSLg trong `.env`, bấm "Mở" ở `/profiles` thì cửa sổ Camoucat hiện
   trên màn hình máy này và dòng thành "Đang chạy" trong vòng 60 giây; fingerprint (màn hình 1920×1080 trở xuống) giống
   lúc chạy ngầm. Đóng cửa sổ bằng X thì dòng về "—". Không có màn hình: "Không mở được" kèm câu hướng dẫn, log có cảnh
   báo lúc khởi động. `SC_BROWSER_HEADED=0`: chạy ngầm như trước.
10. Dừng app (`docker compose stop`) thì mọi trình duyệt được đóng; mở lại profile, cookie vẫn còn.
11. Người không có `browser.run` không thấy nút Mở/Tắt và bị 403 ở các route.
12. Nút Mở, Tắt (ở dòng và ở thanh chọn nhiều) chỉ có icon; rê chuột thấy chữ (D20).
13. `submit_on` và `wait_running` qua đủ các test ở trên; test Linux đọc đúng tiêu đề trang tạm qua `submit_on` (D20).
14. `docs/browser-modules.md` có module mẫu, và test chạy đoạn mẫu xanh (D20).
15. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e đủ các module xanh trên bench.

## Sửa đổi 2026-12-25 (2)

Hai quyết định của bạn sau khi Task 5 đo RAM và thấy image thiếu thư viện mã hóa video:

1. **Bỏ ngưỡng RAM** (`SC_BROWSER_MIN_FREE_MB` không còn). Dựa vào hạ tầng đang chạy; thiếu RAM thì báo lỗi rõ
   (giả định 4 và 8). Ngưỡng đĩa và `/dev/shm` giữ nguyên.
2. **Thêm `libavcodec59` vào image** (Debian bookworm). Nhờ đó Camoucat có bộ mã hóa H.264 như máy Windows thật và không còn
   cảnh báo `no_h264_encoder`. Không đổi bản Camoucat hay base image.

## Quyết định đã chốt (2026-12-25, D19)

1. **Ai thao tác trên trình duyệt:** mặc định chạy ngầm, có "Xem màn hình". Bật `SC_BROWSER_HEADED=1` thì có cửa sổ trên
   máy chạy Docker (WSLg) để bạn tự thao tác, ví dụ đăng nhập Gmail bằng tay. **D20 đổi mặc định thành có cửa sổ.**
2. **Profile chưa có proxy:** vẫn mở được, bằng IP của máy (giả định 3). Bạn đổi so với đề xuất ban đầu. Profile có proxy
   mà proxy lỗi thì vẫn không mở.
3. **Ảnh canvas:** giữ mặc định của Camoucat (ngẫu nhiên mỗi lần mở khi hệ điều hành giả khác máy thật).
4. **Ngưỡng tài nguyên:**
   - đĩa 1024 MB, `/dev/shm` 256 MB, tối đa 3 lần mở cùng lúc;
   - RAM: không có ngưỡng (bạn chốt 2026-12-25 sau khi Task 5 đo được 0,8–1,4 GB một trình duyệt); thiếu RAM thì báo
     lỗi; Task 9 ghi số đo vào README.
5. **"Mở đã chọn" và "Tắt đã chọn":** có trong v1.

## Quyết định đã chốt (2026-12-25, D20)

Bạn yêu cầu và duyệt cùng ngày, chọn các đề xuất mặc định:

1. **Mặc định có cửa sổ** (`SC_BROWSER_HEADED=1`); máy không có màn hình đặt `0`.
2. **D20-1:** thiếu màn hình thì từ chối mở và báo cách sửa, không tự chuyển sang chạy ngầm.
3. **D20-2:** "không gian code" là `submit_on`/`wait_running`, context giả cho test, và `docs/browser-modules.md` có module
   mẫu. Không tạo module khung rỗng trong `app/modules/`.
4. **D20-3:** không có nút "Mở ngầm"; một biến môi trường cho cả app.
5. **Nút Mở, Tắt chỉ có icon**, rê chuột mới hiện chữ (`title`), cả ở dòng lẫn ở thanh chọn nhiều.
