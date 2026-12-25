# Spec: browser-runtime — mở/tắt trình duyệt theo profile

Module id: `browser-runtime` (xem `CAPABILITY-MAP.md`, D1, D2, D6, D8). Phụ thuộc: `profiles` (qua đó `proxies`).
Trạng thái: **đã duyệt 2026-12-25** (D19). Câu hỏi 2 đổi theo ý bạn: profile chưa gán proxy vẫn mở được, bằng IP của máy.

Quy ước chung theo `SPEC-core.md`; quyền theo `SPEC-identity.md`. Profile, fingerprint, thư mục dữ liệu theo
`SPEC-profiles.md`. Spec này chỉ ghi phần riêng của `browser-runtime`.

## Objective

Từ bảng profile, bấm "Mở" để chạy một trình duyệt Camoucat của profile đó, và "Tắt" để đóng nó:

- trình duyệt dùng đúng fingerprint và thư mục dữ liệu của profile, nên cookie và đăng nhập còn lại giữa các lần mở;
- profile có proxy thì luôn đi qua proxy đó (D8), proxy không dùng được thì không mở; profile chưa gán proxy thì mở bằng
  IP của máy (D19);
- chạy thật thì trình duyệt chạy ngầm (headless). Bật một biến môi trường thì có cửa sổ trên màn hình của máy chạy Docker
  (D2, không dùng noVNC);
- không giới hạn số trình duyệt mở cùng lúc; máy thiếu tài nguyên thì từ chối mở và nói rõ thiếu gì (D6).

**Người dùng (có quyền):** mở, tắt một hoặc nhiều profile; xem profile nào đang chạy; xem ảnh màn hình của trình duyệt đang
chạy ngầm.

**Ngoài phạm vi v1:**

- tự động hóa (đăng nhập Gmail, điền form): D7, để module sau; module đó sẽ dùng `get_xpath` và trình duyệt do module này mở
- điều khiển trình duyệt từ xa qua web (noVNC, stream màn hình): D2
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

   Chạy ngầm thì đây là cách duy nhất để thấy trình duyệt đang ở đâu. Xem câu hỏi 1.
10. **Chế độ có cửa sổ** bật bằng `SC_BROWSER_HEADED=1`.
    - Cửa sổ hiện trên màn hình của **máy chạy Docker**, qua WSLg của Docker Desktop. Đã thử ngày 2026-12-25 trên máy này:
      mở được có cửa sổ, chụp được màn hình.
    - Ai mở app từ máy khác trong mạng nội bộ thì không thấy cửa sổ đó, chỉ dùng được "Xem màn hình".
    - `compose.yaml` thêm một volume
      `${SC_X11_SOCKET_DIR:-./var/no-x11}:/tmp/.X11-unix` (socket X của WSLg). Biến `DISPLAY` lấy từ `.env`.
    - Mặc định tắt, nên bench và máy chủ vẫn chạy ngầm. Không thêm file compose (D2, `SPEC-core.md` → Docker).
    - Bật mà không có màn hình thì mở thất bại, báo "Đã bật chế độ có cửa sổ nhưng container không có màn hình (DISPLAY)".
11. **Đổi proxy hay Gmail của profile đang chạy** thì có hiệu lực ở lần mở sau. Xóa profile đang chạy và "Tạo lại
    fingerprint" khi đang chạy đều bị chặn, qua `register_delete_guard` của profiles.
12. **Quyền:** `browser.run` (mở, tắt, xem màn hình); nhóm `member` mặc định có. Không có quyền này thì vẫn thấy cột trạng
    thái, nhưng không có nút.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `browser.run` | Mở, tắt trình duyệt của profile, xem màn hình | `member` (và `admin`) |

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
- **Nút ở mỗi dòng** (`browser.run`): "Mở" (icon `play`), "Tắt" (icon `square`), "Xem màn hình" (icon `eye`), hiện theo
  trạng thái.
- **Thanh chọn nhiều:** "Mở đã chọn", "Tắt đã chọn". Mở nhiều thì từng profile vẫn qua đủ các bước kiểm tra. Dòng nào
  không mở được thì báo lý do ở chính dòng đó.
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
from app.modules.browser_runtime.service import runtime_of

runtime = runtime_of(app)
runtime.status(profile_id)  # RunState | None
runtime.running_ids()  # set[int]
```

Module tự động hóa sau này sẽ cần lấy `BrowserContext` của profile đang chạy. Hàm đó viết khi có module ấy.

## Tech Stack bổ sung

Không thêm thư viện:

- ổ đĩa và `/dev/shm` đọc bằng `shutil.disk_usage`;
- trình duyệt dùng `camoucat.async_api`.

**Biến môi trường mới:**

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_BROWSER_HEADED` | `0` | `1`: trình duyệt có cửa sổ (cần `DISPLAY` và socket X) |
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
  runtime.py           → luồng nền, trạng thái từng profile, mở/tắt, giới hạn số lần mở cùng lúc, đóng khi app tắt
  service.py           → runtime_of, các bước mở: tài nguyên → proxy (hoặc IP máy) → mở → mark_opened
  routes.py
  templates/runtime/   → ô trạng thái, nút, thanh chọn nhiều, panel xem màn hình
tests/unit/browser_runtime/, tests/integration/browser_runtime/, tests/linux/test_browser_runtime.py
e2e/test_browser_runtime.py
```

Sửa ở chỗ khác:

- `compose.yaml`: một volume cho socket X (giả định 10);
- `proxies.checker.check`: nhận thêm `proxy_url=None`, nghĩa là kết nối thẳng (để tra IP máy, giả định 3). Chỉ thêm, không
  đổi hành vi cũ;
- `.env.example`, `README.md`: các biến mới, cách bật chế độ có cửa sổ trên Windows.

## Testing Strategy

- **Unit:**
  - `resources`: đĩa và `/dev/shm` từ số giả; câu báo thiếu cho từng loại
  - `options`: có proxy → `proxy` và `geoip` đúng; không proxy → không có `proxy`, `geoip` là IP máy; `headless` theo `SC_BROWSER_HEADED`; luôn có `telemetry=False`;
    fingerprint và `user_data_dir` đúng
  - trạng thái: mở → đang chạy → tắt; mở lần hai bị từ chối; lỗi giữ lý do; giới hạn số lần mở cùng lúc; trình duyệt tự đóng
    thì rời danh sách
- **Integration** (launcher giả):
  - route mở và tắt, hỏi lại trạng thái, mở nhiều, tắt nhiều
  - proxy lỗi → không gọi launcher, proxy được cập nhật sang `error`
  - chưa có proxy → tra IP máy rồi mở, không đụng kho proxy; tra lỗi → từ chối; thiếu tài nguyên → từ chối kèm số liệu
  - xóa profile đang chạy và "Tạo lại fingerprint" khi đang chạy đều bị chặn
  - quyền `browser.run`: không có thì không có nút, các route trả 403
  - app tắt thì mọi trình duyệt giả được đóng
- **Linux** (image test, Camoucat thật, `--network none`, dùng proxy tạm và server tạm sẵn có trong `tests/support`):
  - mở profile qua proxy HTTP tạm: proxy ghi nhận request, server đích nhận request đi qua proxy
  - tắt rồi mở lại: cookie và localStorage còn; user agent, màn hình, số nhân, GPU, font giống lần trước
  - proxy chết: không mở, và server đích không nhận request nào
  - không proxy: `SC_PROXY_CHECK_URL` trỏ vào server IP tạm, trình duyệt mở và nạp được trang của server tạm đi thẳng
  - chụp màn hình ra PNG hợp lệ
- **e2e trên bench:**
  - e2e chạy một proxy HTTP tạm trên máy Windows; bench gọi tới nó qua `host.docker.internal`
  - tạo profile gán proxy đó, bấm "Mở", chờ "Đang chạy", "Xem màn hình" thấy ảnh, bấm "Tắt"
  - proxy hỏng: "Không mở được" kèm lý do
  - profile không proxy: "Mở" → "Đang chạy · IP máy" → "Tắt"
  - tự dọn dữ liệu e2e
- **Kiểm tra tay chế độ có cửa sổ** trên máy này (WSLg), ghi kết quả và ảnh vào báo cáo bench.
- **Coverage:** giữ ngưỡng 80%. Phần chỉ chạy trên Linux được tính khi chạy trong image test.

## Boundaries (thêm cho browser-runtime)

- **Luôn làm:**
  - profile có proxy: kiểm tra proxy ngay trước mỗi lần mở; lỗi thì không mở
  - `telemetry=False`
  - đóng trình duyệt cho sạch khi app tắt
  - ghi log lý do mở thất bại, nhưng không ghi mật khẩu proxy
- **Hỏi trước:**
  - thêm giới hạn số trình duyệt
  - thêm cổng, service hay file compose
  - tự động thao tác trên trang web
- **Không bao giờ:**
  - mở trình duyệt bằng kết nối thẳng khi profile có proxy (D8)
  - bật telemetry
  - lưu ảnh chụp màn hình xuống đĩa
  - đưa mật khẩu proxy vào log, vào trang hay vào thông báo lỗi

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
9. `SC_BROWSER_HEADED=1` với socket WSLg: cửa sổ hiện trên màn hình máy này, fingerprint (màn hình 1920×1080 trở xuống)
   giống lúc chạy ngầm.
10. Dừng app (`docker compose stop`) thì mọi trình duyệt được đóng; mở lại profile, cookie vẫn còn.
11. Người không có `browser.run` không thấy nút Mở/Tắt và bị 403 ở các route.
12. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e đủ các module xanh trên bench.

## Sửa đổi 2026-12-25 (2)

Hai quyết định của bạn sau khi Task 5 đo RAM và thấy image thiếu thư viện mã hóa video:

1. **Bỏ ngưỡng RAM** (`SC_BROWSER_MIN_FREE_MB` không còn). Dựa vào hạ tầng đang chạy; thiếu RAM thì báo lỗi rõ
   (giả định 4 và 8). Ngưỡng đĩa và `/dev/shm` giữ nguyên.
2. **Thêm `libavcodec59` vào image** (Debian bookworm). Nhờ đó Camoucat có bộ mã hóa H.264 như máy Windows thật và không còn
   cảnh báo `no_h264_encoder`. Không đổi bản Camoucat hay base image.

## Quyết định đã chốt (2026-12-25, D19)

1. **Ai thao tác trên trình duyệt:** mặc định chạy ngầm, có "Xem màn hình". Bật `SC_BROWSER_HEADED=1` thì có cửa sổ trên
   máy chạy Docker (WSLg) để bạn tự thao tác, ví dụ đăng nhập Gmail bằng tay.
2. **Profile chưa có proxy:** vẫn mở được, bằng IP của máy (giả định 3). Bạn đổi so với đề xuất ban đầu. Profile có proxy
   mà proxy lỗi thì vẫn không mở.
3. **Ảnh canvas:** giữ mặc định của Camoucat (ngẫu nhiên mỗi lần mở khi hệ điều hành giả khác máy thật).
4. **Ngưỡng tài nguyên:**
   - đĩa 1024 MB, `/dev/shm` 256 MB, tối đa 3 lần mở cùng lúc;
   - RAM: không có ngưỡng (bạn chốt 2026-12-25 sau khi Task 5 đo được 0,8–1,4 GB một trình duyệt); thiếu RAM thì báo
     lỗi; Task 9 ghi số đo vào README.
5. **"Mở đã chọn" và "Tắt đã chọn":** có trong v1.
