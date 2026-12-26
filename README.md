# support-creatives

Công cụ nội bộ quản lý profile trình duyệt chống phát hiện Camoucat (tên mới của Camoufox), kèm proxy, tài khoản
Gmail và kho XPath. Giao diện web FastAPI + Jinja2 + HTMX, chạy trong Docker trên Linux.

- Bản đồ module và các quyết định: [`CAPABILITY-MAP.md`](CAPABILITY-MAP.md)
- Spec từng module: `SPEC-<module>.md` ([`SPEC-core.md`](SPEC-core.md), [`SPEC-identity.md`](SPEC-identity.md), [`SPEC-profiles.md`](SPEC-profiles.md))
- Kế hoạch của module đang làm: [`tasks/plan.md`](tasks/plan.md), [`tasks/todo.md`](tasks/todo.md); plan cũ trong
  `tasks/archive/`

## Cài đặt trên máy dev

Cần [uv](https://docs.astral.sh/uv/) và Docker Desktop.

```
uv sync
cp .env.example .env
uv run python -m app.tools.genkeys      # dán hai dòng in ra vào .env
```

## Đăng nhập

- Cả app nằm sau đăng nhập; chỉ `/login`, `/healthz` và `/static/*` mở công khai.
- **Admin đầu tiên:** đặt `SC_ADMIN_EMAIL` và `SC_ADMIN_PASSWORD` trong `.env` trước lần khởi động đầu.
  - App chỉ tạo admin khi chưa có tài khoản nào; lần đăng nhập đầu sẽ bị bắt đổi mật khẩu.
  - Sau đó có thể xóa hai biến này khỏi `.env`.
- **Mất mật khẩu:** lệnh dưới đây in mật khẩu tạm mới và đăng xuất mọi phiên của tài khoản đó.

  ```
  docker compose exec app python -m app.tools.reset_password <email>
  ```

- Phiên đăng nhập có hiệu lực 7 ngày (`SC_SESSION_DAYS`).
- **Thêm quyền cho một module mới:** khai báo bằng `registry.declare(Permission(...))` trong `permissions.py` của module,
  chặn route bằng `require("module.hanh_dong")`, và ẩn/hiện nút bằng `can("module.hanh_dong")` trong template
  (xem `SPEC-identity.md`).

## Profile

Mỗi profile là một "máy" riêng: **fingerprint cố định**, một thư mục dữ liệu riêng, tối đa một proxy và nhiều Gmail.
Trang `/profiles` (mục đầu của menu; người có quyền xem profile vào trang chủ thì được chuyển sang đây). Hai quyền
`profiles.view` và `profiles.manage`; từ D27 nhóm Thành viên không có theo mặc định (admin cấp qua nhóm quyền).

- **Thêm profile:** tên (duy nhất, không phân biệt hoa thường), hệ điều hành luôn là Linux (ứng dụng chạy trên Linux), proxy, Gmail, ghi chú.
  - Ô chọn proxy tìm theo tên, host, IP ra hoặc quốc gia (tối đa 20 kết quả); có "Không dùng proxy". Chọn proxy đang lỗi thì
    được, kèm cảnh báo. Một proxy dùng chung được cho nhiều profile; xóa proxy đang được profile dùng thì bị chặn.
  - Ô chọn Gmail chỉ hiện tài khoản chưa thuộc profile nào; mỗi Gmail chỉ ở một profile.
- **Fingerprint** do Camoucat sinh **một lần lúc tạo** và giữ nguyên ở mọi lần mở (nhiễu canvas, WebGL, âm thanh… của
  profile dựa trên chính fingerprint này). Panel sửa hiện user agent, màn hình, số nhân CPU, GPU, ngày sinh; hệ điều hành
  chỉ đọc.
  - Màn hình bị giới hạn **tối đa 1920×1080**: lớn hơn thì khi mở trình duyệt có cửa sổ, Camoucat thu về màn hình thật và
    profile thành một máy khác.
  - "Tạo lại fingerprint" (chọn lại được hệ điều hành) đổi sang một fingerprint mới nhưng **giữ thư mục dữ liệu**; trang web
    sẽ thấy một máy khác, nên một số trang đòi đăng nhập lại.
- **Thư mục dữ liệu** của profile nằm ở `<SC_DATA_DIR>/profiles/<mã ngẫu nhiên>/` (cookie, đăng nhập, lịch sử của trình duyệt).
  Mã không phải tên profile nên đổi tên không đụng tới thư mục. App chỉ tạo và xóa thư mục trong `profiles/`.
- **Nhân bản** chép hệ điều hành, proxy và ghi chú. **Không chép** fingerprint (bản sao có fingerprint mới), cookie và đăng nhập
  (thư mục trống) và Gmail (mỗi Gmail chỉ thuộc một profile). Xong thì panel sửa của bản sao mở ra.
- **Xóa** một dòng hoặc "Xóa đã chọn": xóa cả thư mục dữ liệu, nên cookie và đăng nhập mất, không khôi phục được. Proxy được
  giữ lại, Gmail của profile thành chưa có chủ. Profile đang mở trình duyệt thì bị bỏ qua và toast báo số dòng bị bỏ qua.
  Nếu dòng đã xóa mà thư mục chưa xóa được thì toast báo để xóa thủ công trên máy chủ.
- Trang chưa có nút mở/tắt trình duyệt và cột trạng thái: phần đó do module `browser-runtime` gắn vào (`RowExtension`, xem
  [`SPEC-profiles.md`](SPEC-profiles.md), mục "Hợp đồng cho module khác").
- Fingerprint được lưu nén trong DB (khoảng 25 KB một profile). **Không** chép fingerprint ra log hay màn hình; trang chỉ
  hiện bản tóm tắt.

## Sniffing

Ghi lại mọi request và response của trình duyệt một profile ra file, để phân tích sau. Công cụ cho máy phát triển: file
chứa nguyên văn cookie, token, `Authorization` và body của các request (không che).

- Cột **Sniff** trên `/profiles` (quyền `sniffing.run`; tải và xóa file cần `sniffing.download`; **chỉ `admin` có theo mặc
  định**, không cấp cho `member`). Mở trình duyệt của profile, bấm "Bắt đầu Sniff", thao tác trên web, rồi "Dừng Sniff".
- **WebSocket:** chỉ ghi được WebSocket mở **sau** lúc bấm "Bắt đầu Sniff". Trang mở WebSocket ngay khi tải (chat, AI, ứng dụng
  thời gian thực) thì bấm "Bắt đầu Sniff" rồi **tải lại trang (F5)**, sau đó mới thao tác. Nút có ghi gợi ý này khi rê chuột.
- Tắt trình duyệt (hay trình duyệt tự đóng, hay app tắt) khi đang ghi thì file vẫn được chốt, giữ những gì đã ghi. Tắt từ
  nút của app thì có hộp xác nhận.
- Nút "Các lần sniff" (icon file) mở panel: tải file, xóa từng file, hoặc "Xóa tất cả". File đang ghi không tải và không xóa
  được. Không có tự dọn: bạn xóa thì xóa hết.
- File ở `<SC_DATA_DIR>/sniffs/<id profile>/<YYYYmmdd-HHMMSS>.jsonl`, mỗi dòng một JSON: dòng đầu `meta` (`version: 2`), mỗi
  request một `entry` (method, url, header, `post_data`, status, header response, body), dòng cuối `end` (lý do dừng, số
  entry, `ws_frames`, số bị bỏ). Đọc bằng `jq`, hoặc Python: `[json.loads(l) for l in open(f, encoding="utf-8")]`.
  - WebSocket: lúc mở là một `entry` có `resource_type: "websocket"` (chỉ có URL). Mỗi frame là một dòng `ws_frame` với `ws_id`
    (trỏ `id` của dòng mở), `direction` (`sent`/`received`), `payload`, `payload_encoding` (`text`, hoặc `base64` cho frame
    nhị phân), `payload_size`, `payload_truncated`; thêm `ws_error` khi lỗi và `ws_close` khi đóng. Frame của một kết nối:
    `jq -c 'select(.type=="ws_frame" and .ws_id==9)' file.jsonl`.
  - Body chữ (JSON, HTML, form, text) ghi nguyên văn, cắt ở `SC_SNIFF_MAX_BODY_KB` (mặc định 1024); một frame WebSocket cũng
    cắt ở mức này. Ảnh, font, video chỉ ghi `mime` và `body_size`.
  - Redirect: mỗi chặng là một entry, `redirected_from` trỏ tới `id` của chặng trước. Request lỗi có `response: null` và
    `failure`.
  - File vượt `SC_SNIFF_MAX_FILE_MB` (200) thì tự dừng; hàng chờ ghi đầy (`SC_SNIFF_QUEUE_MAX`, 2000) thì bỏ dòng mới (entry
    hay frame) và đếm vào `dropped`.
  - File cũ `version: 1` (trước D25) không có frame; panel hiện "—" ở cột "Frame WS".
- **Không thấy:** request của service worker và của `fetch` trong worker (Firefox không báo chúng); trang dùng service worker
  để cache sẽ thiếu request trong file. WebSocket mở trong worker thì vẫn thấy. Header bắt tay của WebSocket cũng không có
  (Playwright không cho xem).
- Chi tiết: [`SPEC-sniffing.md`](SPEC-sniffing.md).

## Proxy

- Trang `/proxies` (quyền `proxies.view`; thêm, sửa, nhập, kiểm tra cần `proxies.manage`). Từ D27 nhóm Thành viên không
  có theo mặc định.
- **Nhập danh sách:** dán mỗi dòng một proxy, tối đa 5.000 dòng. Nhận các dạng `host:port`, `host:port:user:pass`,
  `user:pass@host:port` và `scheme://user:pass@host:port`. Dòng để "Tự nhận" loại mà dò ra loại thì proxy vào kho với trạng
  thái "Hoạt động" luôn (D35).
- **Kiểm tra:** gửi một request qua proxy tới `SC_PROXY_CHECK_URL` (mặc định `https://api.ipify.org?format=json`) để lấy
  IP ra.
  - Quốc gia tra offline bằng database GeoIP có sẵn trong image Camoucat (`SC_GEOIP_DB` để chỉ file khác).
  - Kiểm tra nhiều proxy thì chạy nền, tối đa `SC_PROXY_CHECK_CONCURRENCY` (mặc định 20) proxy cùng lúc, mỗi proxy chờ
    tối đa `SC_PROXY_CHECK_TIMEOUT` giây.
- Mật khẩu proxy được mã hóa khi lưu và chỉ hiện khi bấm "Hiện mật khẩu đang lưu".

## Gmail

Kho tài khoản Gmail, chỉ để lưu trữ: app không tự đăng nhập hay kiểm tra tài khoản.

- Trang `/gmail`. Ba quyền riêng (từ D27 nhóm Thành viên không có theo mặc định):
  - `gmail.view`: xem danh sách (không thấy mật khẩu);
  - `gmail.manage`: thêm, sửa, xóa, nhập, đổi trạng thái;
  - `gmail.reveal`: xem mật khẩu, mã 2FA, mã dự phòng.
- **Nút "Đăng nhập" ở mỗi dòng** mở panel có email, mật khẩu, mã dự phòng, email và số điện thoại khôi phục, mỗi thứ có nút
  sao chép. Có khóa 2FA thì panel hiện mã 6 số kèm đếm ngược và tự đổi mã khi hết 30 giây.
  - Mã tính ngay trên server theo chuẩn TOTP (RFC 6238), không gửi khóa đi đâu. **Giờ máy chủ phải đúng** (bật đồng bộ giờ
    NTP trên máy chạy Docker), lệch quá vài chục giây thì Google từ chối mã.
  - Nút sao chép chạy cả khi mở app qua `http://` bằng IP trong mạng nội bộ.
- **Nhập danh sách:** dán mỗi dòng `email|mật khẩu`, tối đa 5.000 dòng. Dấu ngăn có thể là `|`, `:`, `;`, dấu phẩy, tab hoặc
  dấu cách (D35, ví dụ `ten@example.org  mat-khau`); mật khẩu có chứa các ký tự này vẫn đúng. Email đã có thì bỏ qua, không ghi
  đè. Email khôi phục và khóa 2FA thêm sau ở phần Sửa. Danh sách dòng lỗi không in lại mật khẩu.
  - **Dòng 4 cột (D38):** `email|mật khẩu|mã|cookie`, ngăn bằng `|` (mật khẩu không được chứa `|`); cũng nhận dòng 3 cột
    `email|mật khẩu|cookie` khi cột cuối là cookie (từ 2 cookie, hoặc JSON). Mã và cookie Muse được lưu
    mã hóa; Gmail đã có thì chỉ mã và cookie được cập nhật. Lần đăng nhập Muse đầu tiên thử cookie này (sau cookie đã lưu,
    trước mật khẩu), một lần; kết quả ghi ở panel Sửa ("Chưa thử", "Đã đăng nhập Muse được", "Không vào được Muse").
  - Bảng Gmail có cột **Cookie** (D38): 16 ký tự đầu và nút sao chép cho người có quyền xem bí mật. Hai cột "Email khôi phục" và
    "2FA" đã bỏ khỏi bảng (vẫn sửa và xem được ở panel).
  - Tài khoản mới mang trạng thái chọn ở ô "Trạng thái của tài khoản mới", mặc định **Đang dùng** (D35).
  - **Proxy cho Gmail mới (D35)**, cho người có thêm `profiles.manage`: mỗi Gmail mới có profile riêng gắn một proxy
    "Hoạt động" trong kho: proxy chưa có Gmail nào trước, hết thì dùng chung proxy đang ít Gmail nhất. Bảng kết quả ghi proxy
    của từng Gmail. Panel chỉ có ô Gmail: nhập proxy trước ở trang Proxy ("Nhập danh sách", để "Tự nhận" thì proxy sống vào kho
    là "Hoạt động" luôn).
- Bốn trạng thái đặt bằng tay: Chưa dùng, Đang dùng, Cần xác minh, Bị khóa. Chọn nhiều dòng để đổi trạng thái hoặc xóa.
- Mật khẩu, khóa 2FA và mã dự phòng được mã hóa khi lưu bằng `SC_ENCRYPTION_KEY`. Mất khóa này thì không giải mã lại được,
  nên sao lưu cùng `.env`.
- **Thêm Gmail là xong (D34)**, cho người có thêm `profiles.manage`: chỉ gõ email + mật khẩu rồi "Thêm tài khoản" là có một
  profile riêng (tên = email, Linux, chỉ giữ Gmail đó) gắn proxy "Sống" đang ít Gmail dùng nhất (D35), dùng được ngay trong
  chat. Phần "Profile và proxy" của form cho chọn: tự chọn (mặc định, kiểm sống 3 proxy đầu, bỏ proxy Việt Nam), chọn trong
  kho, dán proxy mới (cần `proxies.manage`, proxy mới vào kho), hoặc không gắn. Các ô khác nằm trong "Thông tin khác".
  - Không có proxy sống thì profile chưa có proxy, thông báo nói cách sửa; bấm "Gắn proxy" ở cột Profile khi đã có proxy sống.
  - Gmail đã có mà chưa có profile: nút "Tạo profile" ở cột Profile, hoặc lọc "Profile: Chưa có", chọn nhiều rồi "Tạo
    profile đã chọn".
  - Nhập danh sách cũng tự tạo profile, chia đều proxy sống, tối đa 100 profile mỗi lần nhập (khoảng 20 giây vì mỗi
    fingerprint Camoucat mất khoảng 180 ms).
  - Xóa Gmail xóa luôn profile chỉ giữ Gmail đó (cả thư mục dữ liệu và cookie); profile dùng chung hoặc đang mở thì từ chối.

## XPath

Kho XPath cho code tự động hóa trình duyệt: mỗi XPath có một **mã định danh cố định** và một **giá trị**. Code chỉ nhắc tới
mã định danh, nên khi trang web đổi giao diện thì sửa giá trị ở màn hình, không sửa code và không deploy lại.

- Trang `/xpaths` (menu Quản trị). Hai quyền `xpaths.view` và `xpaths.manage`, **chỉ nhóm Quản trị viên có** theo mặc định;
  gán thêm cho nhóm khác ở trang Nhóm quyền.
- **Thêm mới:** nút "Thêm XPath" mở panel ba ô: **Nhóm** (bắt buộc; gợi ý các nhóm đang có, gõ được nhóm mới), **Mô tả**
  (bắt buộc) và **Giá trị**. Không gõ mã tay: mã hiện sẵn dưới ba ô, tự cập nhật khi gõ, và chỉ được chốt khi lưu; thông báo
  sau khi lưu nêu mã vừa cấp.
- **Mã định danh** có dạng `nhóm.phần_từ_mô_tả`, ví dụ nhóm `gmail` và mô tả "Ô nhập email ở trang đăng nhập" cho
  `gmail.o_nhap_email_o_trang_dang_nhap`.
  - Nhóm: chữ thường không dấu, số và `_`, bắt đầu bằng chữ cái, tối đa 30 ký tự. Dùng để lọc.
  - Phần sau nhóm: mô tả bỏ dấu tiếng Việt, chữ thường, ký tự lạ thành `_`, tối đa 40 ký tự (rỗng thì là `xpath`).
  - Trùng thì thêm số: `…_2`, `…_3`.
  - **Mã đã cấp không bao giờ cấp lại**, kể cả khi XPath đã bị xóa (bảng `xpath_codes` ghi mọi mã từng cấp). Xóa
    `gmail.o_nhap_email_2` rồi thêm lại cùng mô tả thì được `_3`; code đang gọi mã cũ vẫn báo không tìm thấy thay vì lấy nhầm
    một XPath khác.
  - Mã tối đa 100 ký tự và **không đổi được sau khi tạo**, vì code đang gọi nó; sửa mô tả không đổi mã. Muốn đổi tên thì
    thêm mã mới, sửa code, rồi xóa mã cũ.
- **Giá trị** là XPath 1.0, tối đa 2.000 ký tự. Lưu được khi biểu thức đọc được theo cú pháp (kiểm bằng `lxml`) và không dùng
  biến (`$…`), tiền tố chưa khai báo (`ns:`) hay hàm của XPath 2.0 như `lower-case()` mà trình duyệt không chạy được.
  Việc kiểm **không** biết trang thật có phần tử đó hay không; chỉ khi chạy trên trình duyệt mới biết.
- Đổi giá trị có hiệu lực ngay, không có bộ nhớ đệm.
- **Lịch sử:** mỗi lần đổi giá trị được giữ lại cùng giờ và người đổi. Nút lịch sử ở mỗi dòng (ai xem được trang cũng thấy)
  liệt kê 50 lần gần nhất; "Dùng lại" đưa một giá trị cũ về làm giá trị hiện tại bằng cách thêm một dòng mới, không xóa dòng nào.
  Xóa một XPath là xóa cả lịch sử của nó, và code đang gọi mã đó sẽ báo lỗi cho tới khi mã được thêm lại.

Code lấy giá trị bằng hai hàm trong `app.modules.xpaths.service`. Mã không có thì báo `XPathNotFound`, không bao giờ trả chuỗi
rỗng:

```python
from app.modules.xpaths.service import get_xpath, get_xpaths

email_input = get_xpath(db, "gmail.login.email_input")
steps = get_xpaths(db, ["gmail.login.email_input", "gmail.login.next"])  # {mã: giá trị}
```

## Trình duyệt

Cột "Trình duyệt" và các nút trên `/profiles` do module `browser-runtime` gắn vào. Quyền `browser.run` cho phép mở, tắt và
xem màn hình; không có quyền này vẫn thấy cột trạng thái nhưng không có nút nào.

- **Nút chỉ có icon** (D20): rê chuột để thấy chữ ("Mở trình duyệt <tên>", "Tắt trình duyệt <tên>", "Xem màn hình <tên>").
- **Mở / tắt:** nút ▶ "Mở trình duyệt" ở cuối dòng. Ô trạng thái chạy qua "Đang mở…" → "Đang chạy", và tự cập nhật mỗi 2 giây
  khi còn đang chuyển. "Tắt trình duyệt" đóng trình duyệt của riêng profile đó. Dòng trên đầu bảng cho biết có bao nhiêu
  trình duyệt đang chạy.
- **Mở nhiều:** chọn các dòng rồi bấm ▶ / ■ trên thanh chọn nhiều ("Mở/Tắt trình duyệt các profile đã chọn"). Việc mở xếp hàng và chạy tối đa
  `SC_BROWSER_LAUNCH_CONCURRENCY` (mặc định 3) trình duyệt cùng lúc; mỗi lần mở chờ tối đa `SC_BROWSER_LAUNCH_TIMEOUT` giây.
- **Xem màn hình:** nút con mắt hiện ảnh chụp, địa chỉ và tiêu đề của trình duyệt đang chạy; "Chụp lại" lấy ảnh mới. Ảnh chụp
  lúc bấm và không bao giờ ghi xuống đĩa.
- **Proxy:** profile có proxy thì app kiểm tra proxy trước khi mở. Proxy lỗi thì **không mở**: ô ghi "Không mở được", lý do
  nằm trong tooltip khi rê chuột. Profile **không gán proxy** vẫn mở, chạy bằng IP của chính máy chủ, và ô ghi
  "Đang chạy · IP máy".
  - Proxy **SOCKS5 có tên đăng nhập/mật khẩu** dùng được (D23). Firefox không tự gửi mật khẩu SOCKS5; app trao mật khẩu
    cho trình duyệt qua cơ chế có sẵn của Camoucat ngay sau khi mở, trang web không thấy nó, và tên miền do proxy tra.
- **Tài nguyên:** trước mỗi lần mở app kiểm tra ổ đĩa chứa `SC_DATA_DIR` còn trống ít nhất `SC_BROWSER_MIN_FREE_DISK_MB`
  (mặc định 1024 MB) và `/dev/shm` còn trống ít nhất `SC_BROWSER_MIN_FREE_SHM_MB` (mặc định 256 MB); thiếu thì không mở và
  nói rõ thiếu gì. `/dev/shm` của container là 1 GB (`shm_size` trong `compose.yaml`).
  - **Không có ngưỡng RAM.** Thiếu RAM thì lần mở báo lỗi (hoặc trình duyệt bị hệ điều hành tắt và ô ghi lý do) thay vì bị
    chặn trước.
  - Số đo ở Task 5, một trình duyệt Camoucat mở trang bình thường: RSS 1,1–1,4 GB, PSS 0,8–1,1 GB. Tính khoảng 1 GB RAM cho
    mỗi trình duyệt khi quyết định mở bao nhiêu cái cùng lúc.
- **Có cửa sổ là mặc định** (D20, `SC_BROWSER_HEADED=1`): cửa sổ Camoucat hiện trên màn hình máy chạy Docker, qua WSLg
  của Docker Desktop. Cần WSLg chạy (`wsl --status`) và ba dòng này trong `.env` (có sẵn trong `.env.example`):

  ```
  SC_BROWSER_HEADED=1
  SC_X11_SOCKET_DIR=/run/desktop/mnt/host/wslg/.X11-unix
  DISPLAY=:0
  ```

  và dựng lại bằng `docker compose up -d`. Từ Git Bash, lệnh nào có đường dẫn `/run/...` cần thêm `MSYS_NO_PATHCONV=1`
  phía trước.
  - Thiếu màn hình (`DISPLAY` trống, hoặc thiếu socket X trong `/tmp/.X11-unix`): lần mở báo "Chưa có màn hình cho chế độ có
    cửa sổ…", và log có một cảnh báo lúc app khởi động. App không tự chuyển sang chạy ngầm.
  - Chạy ngầm (máy chủ không có màn hình): đặt `SC_BROWSER_HEADED=0` rồi `docker compose up -d` lại; xem trình duyệt bằng
    "Xem màn hình".
- **H.264:** image có `libavcodec59` nên trình duyệt phát được video H.264.

### Xem và thao tác qua web (D37, `SC_BROWSER_DISPLAY=stream`)

Trên máy chủ không có màn hình, đặt `SC_BROWSER_DISPLAY=stream` trong `.env` rồi `docker compose up -d`.

- **Cách chạy:** mỗi trình duyệt mở trên một màn hình ảo 1920×1080 trong container.
- **Cách xem:** dòng của profile đang chạy có nút "Xem và thao tác", mở một tab hiện màn hình trực tiếp. Bấm, kéo, cuộn, gõ như
  trên máy mình. Ô "Gửi chữ" dán chữ (mật khẩu, mã) vào ô đang chọn.
- **Quyền:** cần `browser.run`. Kênh xem đi qua app (WebSocket `/browser/{id}/stream`), không mở thêm cổng nào.
- **Chi phí:** mỗi trình duyệt `stream` tốn thêm khoảng 110 MB RAM cho màn hình ảo.

## Chat và kho media

Màn hình chat kiểu trợ lý: tin gửi bên phải, tin nhận bên trái, chữ kèm ảnh và video. **v1 chưa nối với bên nào**: bấm Gửi
chỉ lưu tin. Module gửi/nhận gắn sau qua hợp đồng trong [`SPEC-chat.md`](SPEC-chat.md) (`register_outgoing_handler`,
`add_incoming`, `set_delivery`). Quyền: `chat.use`, `media.view`, `media.upload`, `media.manage`; nhóm Thành viên có cả bốn
theo mặc định, và từ D27 chỉ có bốn quyền này (Chat và Kho media; migration `0010` đặt lại nhóm trên database đang chạy).

- **Hội thoại** (`/chat`) là riêng từng người, kể cả admin cũng không xem được của người khác. Hệ thống đặt tên "Hội thoại N"
  lúc tạo; bấm vào tên (hoặc nút bút) để đổi. Tên không trùng trong danh sách của một người (không phân biệt hoa thường).
  Xóa hội thoại bằng nút thùng rác ở đầu khung hoặc ở dòng của cột hội thoại (hỏi xác nhận; xóa hẳn mọi tin, ảnh và video vẫn
  ở trong kho).
- **Gửi:** Enter gửi, Shift+Enter xuống dòng. Chỉ nhận ảnh và video, tối đa 10 tệp một tin; còn tệp đang tải thì chưa gửi được.
  - Nút "+" mở modal "Thêm ảnh, video": phía trên chọn từ máy, dán hoặc kéo thả (tệp tải lên kho ngay, hiện ở đầu, chọn sẵn,
    gắn được loại); phía dưới là kho media để chọn lại tệp đã có (lọc kiểu, loại, nguồn, tìm theo tên), không tải lên lại.
  - Dán (Ctrl+V) vào ô chữ hoặc kéo thả vào khung chat vẫn đính kèm thẳng.
- **Xem:** trong khung chat chỉ có ảnh đại diện (video có thời lượng ở góc). Bấm vào thì mở trình chiếu mọi ảnh/video của hội
  thoại: ← → để lướt, Esc để đóng, nút Tải về, và "Đưa vào tin nhắn" để gắn tệp đang xem vào tin mới mà không tải lên lại.
  Rê chuột lên ảnh trong khung chat cũng có nút tải về, và nút **Dùng làm ảnh tham chiếu** (D36) để gắn ảnh đó vào tin mới.
- **Kho media** (`/media`) dùng chung: ai có `media.view` thấy mọi tệp. Lọc ảnh/video, theo loại và nguồn, tìm theo tên không
  dấu, 60 ô mỗi trang, tên tệp hiện dưới mỗi ô, trình chiếu đi qua mọi kết quả lọc. v1 không xóa tệp.
  - **Loại** (D30, quyền `media.manage`): nút "Loại" mở panel thêm, đổi tên, xóa loại (tệp của loại bị xóa thành Chưa phân
    loại). Gắn loại cho tệp trong trình chiếu, hoặc lúc tải lên trong modal của chat. Mỗi tệp tối đa một loại.
  - **Nguồn:** Tải lên, Dán, Nhận về, Mẫu: app tự biết, không gắn tay.
  - **Đổi tên** (D31, `media.manage`): bấm tên trong trình chiếu; chỉ đổi phần tên, giữ đuôi; tải về dùng tên mới; tên lúc tải
    lên vẫn được giữ và hiện trong dòng thông tin.
  - Tệp giữ nguyên bản gốc, không giới hạn dung lượng, nằm ở `<SC_DATA_DIR>/media/originals/`; thông tin ở bảng `media_items`.
    Cùng nội dung chỉ lưu một bản (SHA-256). App nhận biết ảnh/video theo nội dung tệp, không theo đuôi tên; SVG bị từ chối.
  - Ảnh đại diện do trình duyệt tạo khi tải lên (hoặc lần đầu có người xem tệp nhận từ nơi khác). Định dạng trình duyệt không
    đọc được (HEIC, AVI, WMV, MOV quay iPhone mã HEVC...) chỉ hiện biểu tượng kèm tên định dạng, vẫn tải về được.
- **Dữ liệu mẫu** để xem giao diện khi chưa có module nhận: mỗi lần chạy thêm một "Hội thoại mẫu" (2, 3...) có tin hai phía,
  ảnh và video:

  ```
  docker compose exec app python -m app.tools.chat_demo --email <email>
  ```

- Trang đang mở hỏi tin mới mỗi 5 giây. Trạng thái gửi đổi sau đó (ví dụ "Gửi lỗi") hiện khi mở lại hội thoại.

## Muse: đăng nhập, đăng xuất, reset agent

Module `muse-login` (D32, `SPEC-muse-login.md`) giữ phiên muse.ai của từng Gmail. Module không có màn hình.

- **Gmail dùng được cho Muse:** trạng thái "Chưa dùng" hoặc "Đang dùng", thuộc một profile chỉ có Gmail đó, và profile có proxy
  (dùng chung proxy được).
- **Bấm Mở** một profile như vậy: sau "Đang chạy", trình duyệt tự đăng nhập muse.ai theo các mã XPath `input.input`,
  `login.button_continue`, `login.use_password`, `input.password`, `login.password_confirm`, `login.error_login`, rồi lưu cookie
  đã mã hóa (bảng `muse_accounts`). Đã đăng nhập sẵn thì chỉ lưu cookie mới. Đăng nhập lỗi không làm hỏng việc mở.
- **Đăng xuất và reset agent** là hàm để luồng tự động gọi sau này, chưa có nút. Cả hai chỉ chạy khi trình duyệt đang đăng nhập
  Muse, theo các mã `settings.settings`, `settings.menu_settings`, `logout.logout`, `settings.data_controls`,
  `settings.reset_muse`, `settings.input_agent_name`, `settings.button_reset`. Không thấy phần tử thì lỗi nêu mã XPath, để sửa
  giá trị ở trang XPath.
- **Thử trên bench** (profile của Gmail phải đang tắt trên trang profile):

  ```
  docker compose exec app python -m app.tools.muse login  --email <gmail>
  docker compose exec app python -m app.tools.muse logout --email <gmail>
  docker compose exec app python -m app.tools.muse reset  --email <gmail>   # Muse xóa dữ liệu agent, không hoàn tác
  docker compose exec app python -m app.tools.muse recover --kind muse_session_broken --email <gmail>   # reset, đăng xuất, xóa cookie, đăng nhập lại
  docker compose exec app python -m app.tools.muse recover-video --job 48,50   # D41: lấy video Muse đã làm trong thread của việc thất bại (không tốn lượt)
  ```

### Gmail bị Meta chặn ở bước xác minh (D37)

Khi Meta giữ một Gmail ở trang `auth.meta.com` ("Confirm you're human", hay mã gửi về email), app tự đổi Gmail đó sang "Cần
xác minh". Gmail rời ô chọn trong chat, và tin đang gửi báo "Meta đang bắt xác minh …" thay vì thử lại.

Cách xử lý:

1. Mở trình duyệt của profile chứa Gmail đó ở trang Profiles. App chỉ mở sẵn muse.ai, không điền gì.
2. Làm bước xác minh bằng tay:
   - máy local: trên cửa sổ hiện ra;
   - máy chủ Linux: bấm "Xem và thao tác" (chế độ `stream`).

   Mật khẩu xem ở trang Gmail.
3. Đổi Gmail về "Đang dùng" ở trang Gmail, rồi chọn lại trong chat: app đăng nhập lại và lấy cookie mới.

## Muse: tạo video từ chat

Module `muse-bridge` (D32, `SPEC-muse-bridge.md`) gửi tin chat sang `tool-muse` để tạo video trên muse.ai, rồi đưa video về
chat. `tool-muse` (`SPEC-tool-muse.md`, thư mục `tools/tool-muse/`) là service thứ hai của `compose.yaml`: Google Chrome
trên màn hình ảo, không mở cổng ra máy, app gọi qua `http://tool-muse:8766`.

- **Cài:** đặt `SC_TOOL_MUSE_TOKEN` trong `.env` (`uv run python -m app.tools.genkeys` in một token), rồi
  `docker compose up -d --build`. Thiếu token thì `tool-muse` không chạy và trang chat ghi "Chưa cấu hình tool-muse".
  Soát Chrome trong image: `docker compose exec tool-muse xvfb-run -a python -m tool_muse selfcheck` (`exec` không có
  màn hình X nên phải có `xvfb-run -a`). Mỗi Gmail đang chạy một video là một Chrome: đo trên bench khoảng 800 MiB RAM.
- **Dùng:** trong một hội thoại, chọn **Gmail Muse**, **Loại** và **Khung** ở đầu khung chat (cần quyền `muse.use`, nhóm
  `member` có sẵn). Gmail chưa có cookie sống thì tự đăng nhập ngay. Gõ prompt, đính tối đa 9 ảnh JPG/PNG/WEBP, bấm Gửi. Dưới
  tin hiện tiến độ ("Đang đăng nhập Muse…", "Đã gửi tool-muse", "Đang render · 45%"); xong thì video 10 giây (Loại = Video)
  hoặc một ảnh 1152×2048 (Loại = Ảnh, D36) hiện bên trái và có trong `/media`. Hội thoại chưa chọn Gmail chỉ lưu tin như trước.
- **Ảnh rồi video (D36):** để Loại = Ảnh và gõ mô tả để có ảnh tham chiếu. Rê chuột lên ảnh nhận về, bấm **Dùng làm ảnh tham
  chiếu**, đổi Loại = Video rồi gõ prompt. Muse tính lượt ảnh riêng với lượt video: Gmail hết lượt video vẫn tạo ảnh được. Bộ lọc
  an toàn của Muse chặn ảnh kèm có người mặc đồ lót; khi đó dưới tin ghi "Muse từ chối: bộ lọc an toàn…".
- **Lỗi:** cookie hết hạn, hết lượt tuần, hết lượt theo thời gian hiện dưới tin kèm giờ dùng lại; chọn Gmail khác rồi bấm
  **Gửi lại**. Hệ thống không tự chuyển Gmail. Lỗi khác hiện nguyên câu `tool-muse` báo.
- **Gate của `tool-muse`:** `uv run --directory tools/tool-muse pytest` và
  `uv run --directory tools/tool-muse ruff check .` (project uv riêng, ruff của repo bỏ qua thư mục này).

## Claude (MCP)

App là một MCP server ở `/mcp` (D33, `SPEC-mcp.md`). Claude Code nối vào để làm việc thay bạn: tải ảnh lên kho, gửi prompt
tạo video Muse, chờ video rồi tải về, xem profile, proxy, Gmail. Hướng dẫn đầy đủ: [`docs/mcp.md`](docs/mcp.md).

- **Nối:** cần quyền `mcp.use` (mặc định chỉ Quản trị viên). Ở `/account`, khối **Kết nối Claude (MCP)**, tạo token rồi dán
  lệnh hiện ra (`claude mcp add --transport http support-creatives …/mcp --header "Authorization: Bearer scm_…"`) vào
  terminal. Token chỉ hiện một lần, hết hạn sau `SC_MCP_TOKEN_DAYS` (90) ngày; khóa tài khoản hay đặt lại mật khẩu thì xóa
  token.
- **Quyền:** Claude làm việc với đúng quyền của bạn và chỉ thấy tool bạn có quyền. Không có tool xóa. Bí mật (mật khẩu
  Gmail, 2FA, cookie, mật khẩu proxy, fingerprint) không bao giờ đi qua MCP.
- **Tệp:** Claude tải lên và tải về bằng link ngắn hạn và `curl`; token không nằm trong lệnh `curl`.

## Kiểm tra (gate)

Phải xanh trước mỗi commit:

```
uv run ruff check . && uv run ruff format --check . && uv run pytest --cov
```

Các test cần Linux và trình duyệt Camoucat chạy trong image test. Image này không mở cổng nào nên chạy được cả trong
worktree:

```
docker build --target test -t support-creatives:test .
docker run --rm --shm-size=1g --network none support-creatives:test
```

## Bench

Chỉ có một bench: thư mục `D:\support-creatives`, nhánh `main` local (không bao giờ push), http://localhost:8000.

```
docker compose up -d --build
docker compose ps                       # chờ tới khi báo "healthy"
curl http://localhost:8000/healthz
```

- `/_ui` hiện mọi thành phần giao diện; trang này chỉ có khi `SC_ENV` khác `prod`.
- **e2e:** cài Chromium cho Playwright một lần bằng `uv run playwright install chromium`, rồi chạy `uv run pytest e2e`.
  - e2e đọc `var/e2e.env` (không commit) gồm `SC_E2E_ADMIN_EMAIL`, `SC_E2E_ADMIN_PASSWORD`, `SC_ADMIN_PASSWORD`, và
    `SC_BASE_URL` (tùy chọn).
  - Lần đầu, e2e tự đổi mật khẩu khởi tạo của admin sang `SC_E2E_ADMIN_PASSWORD`.
  - Mỗi lần chạy tạo vài tài khoản `e2e-…@example.com` trên bench (bài test khóa tài khoản khóa một trong số đó) và
    tự đăng xuất phiên admin của nó khi xong.

## Quy trình làm một module

1. `git fetch origin`, rồi `git worktree add --no-track -b feat/<module> D:/support-creatives-<module> origin/main`.
2. Làm trong worktree, chạy gate, commit.
3. Xong thì merge `--no-ff` vào `main` ở bench, dựng lại bench và chạy e2e.
4. Push nhánh `feat/<module>` và mở PR vào `main` (lệnh ở `SPEC-core.md`, mục "Git và PR").

## Cấu trúc

```
app/                 mã nguồn: main.py (create_app), config.py, db.py, crypto.py, health.py, nav.py,
                     pagination.py, text.py (search_key: tìm không dấu)
app/web/             template, static (font, htmx, icon, css, js), render(), toast, trang lỗi, /_ui
app/modules/         các module nghiệp vụ; identity: đăng nhập, phiên, tài khoản, nhóm quyền, quyền
app/tools/           lệnh dòng lệnh: genkeys, reset_password, chat_demo, muse (thử đăng nhập/đăng xuất/reset/chữa lỗi Muse)
migrations/          Alembic
tests/               unit, integration, linux (chạy trong container)
e2e/                 Playwright, chạy với bench
docker/              entrypoint của container
docs/                hướng dẫn cho dev: browser-modules.md (viết module dùng trình duyệt)
```

Asset bên thứ ba và giấy phép: [`app/web/static/LICENSES.md`](app/web/static/LICENSES.md).

## Module dùng trình duyệt

Module chạy việc trên trình duyệt đang mở của một profile qua `runtime.submit_on` và `wait_running` (D20). Cách viết, trình
duyệt giả cho test và một module mẫu có test: [`docs/browser-modules.md`](docs/browser-modules.md).
