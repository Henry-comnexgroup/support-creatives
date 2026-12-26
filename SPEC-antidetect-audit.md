# Spec: antidetect-audit, vì sao Gmail mới bị Meta checkpoint và sửa ở đâu

Module: sửa đổi `profiles`, `browser-runtime`, `muse-login`, `tool-muse` (không tạo module mới).
Trạng thái: **đã duyệt** 2026-12-26 (người dùng trả lời 6 câu hỏi mở, xem "Quyết định đã chốt"). Plan:
`tasks/antidetect-plan.md`, task: `tasks/antidetect-todo.md`. Nhánh `vu-diep/antidetect-browser`, cắt từ `origin/main` `3644fe1`.
Liên quan: `SPEC-amend-d37.md` (worktree `muse-checkpoint`) lo phần **nhận ra** Gmail bị giữ và xử lý tay. Spec này lo
phần **phòng**: giảm số lần bị giữ ngay từ đầu.

## Kết quả nghiên cứu (2026-12-26)

Cách làm: đọc code tạo profile, mở trình duyệt, đăng nhập Muse, `tool-muse`, và thư viện `camoucat` 0.5.12 (Firefox 159
beta.48). Đối chiếu với bench (`D:\support-creatives`, local `main` `17863a1`, đã có D34/D35 và profile-linux) bằng truy vấn
chỉ đọc vào database, log app và log `tool-muse`. Cookie chỉ đọc **tên**, không in giá trị. Không đăng nhập, không mở thêm
trình duyệt, không gửi gì tới Meta.

### Số liệu bench

| Gmail | Profile | Proxy | OS | Cookie có `__Host-hatch_checkpoint_resume` | Lưu cookie lúc | Việc đầu tiên trên tool-muse | Kết quả trên tool-muse |
|---|---|---|---|---|---|---|---|
| #1 | 1 | 1 | linux (tạo lại) | không | 26/12 02:23 | trước khi log bắt đầu | chạy được, đang hết lượt tuần |
| #6 | 2 | 1 | windows | không | 26/12 02:32 | 25/12 23:47 | chạy được, đang hết lượt tuần |
| #7 | 3 | 1 | linux | **có** | 02:11 | 01:47 | 4 lần "Không thấy ô soạn tin" |
| #8 | 4 | 1 | linux | **có** | 02:00 | 02:00 | 4 lần, app ghi `login_failed` |
| #9 | 5 | 1 | linux | **có** | 03:08 | 02:54 | 8 lần |
| #10 | 6 | 6 | linux | **có** | 03:11:59 | 03:12:14 | 8 lần |
| #11 | 7 | 4 | linux | **có** | 03:12:04 | 03:12:16 | 8 lần |
| #12 | 8 | 5 | linux | **có** | 03:12:35 | 03:12:50 | 8 lần |
| #13 | 9 | 2 | linux | **có** | 03:24:50 | 03:25:00 | đang lỗi |
| #14 | 10 | 3 | linux | **có** | 03:25:15 | 03:25:26 | đang lỗi |
| #15 | 11 | 6 | linux | không | 03:25:34 | 03:25:44 | chưa lỗi |

App vẫn ghi #7, #9–#14 là `live` vì `/api/session` trả 200 cả khi tài khoản bị giữ (lỗi đã ghi ở D37).

### Kết luận

1. **Checkpoint xảy ra ngay ở lần đăng nhập đầu tiên trong Camoucat**, trước khi `tool-muse` đụng tới. Với #10–#14, cookie
   lưu ngay sau khi đăng nhập đã có dấu checkpoint, và việc đầu tiên trên `tool-muse` đến sau đó 10–15 giây. Như vậy cookie
   chuyển sang Chrome **không** gây ra lần checkpoint đầu của các Gmail mới này. (#7 và #9 không kết luận được, vì cookie được
   lưu lại sau khi Chrome đã dùng.)
2. 8 trên 10 Gmail mới bị giữ ngay. Hai Gmail cũ (#1, #6) vẫn dùng được nhiều ngày dù cùng code, cùng proxy 1 với #7–#9, và
   #6 còn là profile Windows. Vậy **không có một lỗi code duy nhất nào giải thích hết**. Code cộng thêm nhiều dấu hiệu rủi ro
   vào đúng lúc Meta xét kỹ nhất (thiết bị mới, IP mới, tài khoản chưa có lịch sử ở đây). Độ tin cậy của chính tài khoản
   (tuổi, nơi tạo, đã từng dùng Meta chưa) nằm ngoài code, và có thể là yếu tố lớn nhất (xem Câu hỏi mở 1).
3. Bị giữ rồi thì hệ thống còn đánh tiếp: mỗi tin gửi đi làm `tool-muse` mở Chrome và tải muse.ai 4 lần. Bridge còn đăng nhập
   lại bằng mật khẩu khi `tool-muse` báo `die`. Mỗi lần như vậy là thêm một lượt truy cập bất thường vào tài khoản đang bị giữ.

### Các vấn đề tìm thấy, xếp theo mức nghi ngờ

**P1. Nhiễu canvas/WebGL bật ở mọi lần mở (đã chứng minh).** Log app trong 39 phút gần nhất: 13/13 lần mở có
`Camoucat LeakWarning: Canvas and WebGL readback return random data … reads as a privacy-hardened Firefox`.
- Nguyên nhân: `fingerprint.generate` (`app/modules/profiles/fingerprint.py:23`) bốc ngẫu nhiên một GPU (ví dụ
  "Intel(R) HD Graphics 400", "Radeon R9 200 Series"). Container lại vẽ bằng GPU khác: WSLg khi có cửa sổ, phần mềm khi chạy
  ngầm. `camoucat_options` (`app/modules/browser_runtime/options.py:49`) không truyền `webgl_config` hay `canvas_noise`, nên
  Camoucat tự bật nhiễu (`camoucore/camoucat/utils.py` `plan_rendering`). Profile Windows trên máy Linux thì luôn bị nhiễu.
- Tác động: Firefox thường không bao giờ trả canvas ngẫu nhiên. Đọc canvas hai lần ra hai kết quả khác nhau, đúng kiểu Tor
  hay LibreWolf, là dấu hiệu "trình duyệt chống theo dõi" mà hệ thống chống gian lận để ý.
- Profile-linux trên bench (mọi profile mới là Linux) chưa gỡ được việc này, vì GPU trong fingerprint vẫn khác GPU thật.

**P2. Nhiều Gmail trên một IP, mọi proxy cùng một nhà cung cấp (đã chứng minh).**
- 6 proxy SOCKS5 có **cùng một host** (một cổng của nhà cung cấp). Proxy 1 và 4 ra IP cùng dải /24, proxy 3 và 5 cùng /16.
- Proxy 1 gánh 5 Gmail (#1, #6, #7, #8, #9). Proxy 2, 4, 5, 6 gánh 2 Gmail mỗi cái.
- `autosetup.pick_proxies` (D34/D35, local `main`) chia đều nhưng **không có giới hạn** Gmail trên mỗi IP, và không xét dải IP.
- Không biết IP ra có giữ cố định giữa các lần mở hay không: app chỉ giữ IP lần kiểm cuối, không có lịch sử.

**P3. Đăng nhập dồn dập (đã chứng minh).** 9 profile được tạo trong khoảng 1,3 giây (02:59:48–49). 9 lần đăng nhập bằng mật
khẩu diễn ra trong 17 phút (03:08–03:25), đều trên profile trắng (chưa cookie, chưa lịch sử), qua cùng một nhà cung cấp proxy.

**P4. Cách đăng nhập giống máy (đọc code).** `app/modules/muse_login/actions.py`:
- vào thẳng muse.ai rồi điền form ngay, không có thời gian dừng nào;
- `fill()` đặt cả email và mật khẩu trong một sự kiện, không có phím nào được gõ (`_fill`, dòng 135–142);
- click ngay lập tức, chuột không di chuyển (Camoucat có `humanize` nhưng app không bật);
- trong lúc chờ, gọi `/api/session` mỗi 0,5 giây, tối đa 60 giây, tức tới 120 request (`Timing.poll`, `_wait_logged_in`).

**P5. Một phiên dùng trên hai trình duyệt khác nhau (đọc code, tác động chưa đo).** Cookie phiên (`hatch_sess`) và cookie thiết
bị (`datr`) xuất từ Camoucat được nạp vào Google Chrome của `tool-muse`
(`tools/tool-muse/tool_muse/engine/muse.py:551-602`). Cùng một phiên, Meta thấy hai thiết bị:

| | Camoucat (lúc đăng nhập) | Chrome của tool-muse |
|---|---|---|
| Trình duyệt | Firefox 159, Linux (hoặc Windows) | Chrome, Linux, UA mặc định |
| Múi giờ | theo IP proxy (Mỹ) | không đặt, container là UTC |
| Ngôn ngữ | theo IP proxy | `en-US`, không có `,en;q=0.9` như Chrome thật |
| Màn hình | theo fingerprint, ví dụ 1920×1080 | viewport 1280×900, cửa sổ ở tọa độ -16000 |
| Dấu tự động | đã giấu | chỉ có `--disable-blink-features=AutomationControlled`; Playwright vẫn thêm `--enable-automation` |
| Kiểm phiên | fetch trong trang | `ctx.request` (TLS của Node). `check_account` chạy Chrome headless, UA có chữ `HeadlessChrome` (app v1 chưa gọi tới) |

#1 và #6 sống qua nhiều ngày với cách này. Vậy đây không phải thứ làm Gmail mới bị giữ ngay, nhưng vẫn là rủi ro lâu dài cho
Gmail còn tốt (#15).

**P5b. Chrome của tool-muse vẽ WebGL bằng SwiftShader (đo trên bench sau F4, 2026-12-26).** Trang đọc được renderer
"ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device …))". Đó là bộ vẽ phần mềm của Chrome khi máy không có GPU, dấu hiệu quen
thuộc của máy ảo hay bot. Cờ khởi chạy không đổi được nó. Hướng xử lý cần người dùng chọn (`tasks/antidetect-baseline.md`).

**P8. Camoucat bốc ngôn ngữ ở mỗi lần mở (phát hiện khi làm F4, đã sửa).** Với IP Mỹ là en-US 88%, es-US 9%, còn lại
zh/ru/ko... Một profile có thể đổi ngôn ngữ giữa các lần mở. Nay lần mở truyền ngôn ngữ phổ biến nhất của nước đó.

**P6. Thử lại liên tục trên tài khoản đã bị giữ (đọc code và log).** Mỗi việc `tool-muse` thử tối đa 4 lần, mỗi lần mở Chrome
mới. Bridge đăng nhập lại bằng mật khẩu khi thấy `die` (`app/modules/muse_bridge/service.py:318-324`). Phần nhận ra
checkpoint rồi dừng hẳn là việc của D37.

**P7. Mọi profile giống nhau (rủi ro, chưa đo).** Mọi profile mới đều là Firefox trên Linux, nhóm rất hiếm trên web. 7/14
profile khai cùng GPU "Intel(R) HD Graphics 400". Hai điều này làm các tài khoản trông như cùng một nhóm. Đổi lại thì mất sự
khớp với máy thật (P1). Chỉ ghi nhận ở đây, chưa đề xuất sửa.

### Đã kiểm và thấy ổn

- Fingerprint sinh một lần, lưu, dùng lại. Font, tham số WebGL và thiết bị media được Camoucat bốc theo hạt giống của chính
  fingerprint, nên giữ nguyên qua các lần mở.
- User agent tự đổi theo bản Firefox thật (159), dù database còn ghi `rv:140`/`rv:146`.
- `geoip` lấy từ IP ra của proxy, nên múi giờ, ngôn ngữ, vị trí và IP WebRTC của Camoucat khớp proxy.
- Proxy kiểm trước mỗi lần mở; lỗi thì không mở, không bao giờ dùng IP máy. SOCKS5 có mật khẩu đi qua Juggler. DNS phân giải
  ở proxy.
- Image có `libavcodec59`, nên không dính cảnh báo thiếu H.264.

## Objective

Giảm số Gmail mới bị Meta giữ ở lần đăng nhập đầu, và giữ Gmail đang tốt được lâu, bằng cách gỡ những dấu hiệu code tự gây
ra. Người dùng: người vận hành tool, nhập Gmail rồi dùng chat Muse.

Thành công đo được ở hai mức:
- **Kỹ thuật:** trang tự kiểm (F0) chứng minh từng dấu hiệu ở trên đã hết, trước và sau khi sửa.
- **Thực tế:** đợt Gmail mới tiếp theo, nhập theo luật mới, có tỉ lệ bị giữ thấp hơn mức hiện tại (8/10). Không hứa 0,
  vì độ tin cậy của tài khoản nằm ngoài code.

## Các nhóm việc đề xuất (tách được, duyệt từng nhóm)

**F0. Trang tự kiểm fingerprint (làm đầu tiên).** Lệnh `python -m app.tools.fpcheck --profile <id>` mở profile, vào một trang
cục bộ (`about:blank` cộng script, không gọi trang ngoài), rồi in JSON:
- hash canvas đọc 2 lần trong một lần mở, và so với lần mở trước;
- vendor/renderer WebGL;
- `navigator.platform`, `userAgent`, `hardwareConcurrency`, `webdriver`;
- kích thước màn hình, múi giờ (`Intl`), ngôn ngữ.

Thêm lệnh `fpcheck` tương tự trong `tool-muse` cho Chrome. Lệnh `python -m app.tools.muse audit` liệt kê mỗi Gmail có dấu
checkpoint trong cookie hay không (chỉ in tên cookie).

**F1. Hết nhiễu canvas: identity khai đúng GPU máy đang vẽ.**
- Chạy spike S1 trước: trong container app, Firefox thấy GPU gì ở cả hai chế độ (cửa sổ WSLg, chạy ngầm), và GPU đó có trong
  `camoucat.webgl.firefox_gpus("linux")` không.
- Có: `camoucat_options` truyền `webgl_config=<GPU máy>` cho profile Linux. Camoucat khi đó tắt nhiễu và khai đúng GPU.
- Không có: chọn giữa `canvas_noise=False` (canvas ổn định nhưng pixel là của GPU phần mềm) và gắn GPU thật vào container trên
  server (`/dev/dri`). Hỏi người dùng sau S1.
- Profile Windows/macOS cũ vẫn bị nhiễu. Hiện cảnh báo trên dòng profile, gợi ý "Tạo lại fingerprint".
- Cần phối hợp với D37 phần C (stream qua Xvfb sẽ đổi GPU vẽ).
- **Kết quả S1 và quyết định (2026-12-26):**
  - S1: cả hai chế độ đều vẽ bằng `llvmpipe` (`Mesa/X.org`), không có trong danh sách (`tasks/antidetect-spike.md`).
  - Người dùng chọn **B**: profile Linux mở với `canvas_noise=False`. Trên máy có GPU Camoucat biết thì identity vẫn tự khai
    GPU đó.
  - Firefox 159 thật có lớp bảo vệ mặc định gắn khóa canvas theo phiên và theo trang. Vì vậy trên trang thật, canvas khác nhau
    giữa các phiên với mọi người dùng Firefox: giữ nguyên, không tắt (`tasks/antidetect-baseline.md`).

**F2. Luật proxy.**
- `SC_MAX_GMAIL_PER_PROXY` (mặc định **2**, người dùng chốt) là luật cứng, đếm theo Gmail như D35:
  - tự gán (D34/D35) không vượt giới hạn. Hết chỗ thì Gmail chưa có proxy, kèm câu báo như khi không có proxy sống;
  - form profile (thêm, sửa, đổi proxy, thêm Gmail) báo lỗi dưới ô proxy khi vượt giới hạn;
  - proxy đã vượt từ trước (proxy 1 đang có 5 Gmail) giữ nguyên, không tự chuyển Gmail đi (đổi IP cũng là một dấu hiệu
    rủi ro). Sửa profile mà không đổi proxy hay Gmail thì vẫn lưu được. Trang Proxy hiện số Gmail và cảnh báo "vượt giới hạn".
- Tự gán ưu tiên proxy có IP ra không cùng /24 với proxy đã có Gmail: tính Gmail của cả dải vào thứ tự chọn. Không chặn hẳn.
  Trang Proxy cảnh báo trùng dải.
- Proxy là loại cố định (người dùng xác nhận), nên IP ra phải đứng yên. Lần kiểm nào thấy IP ra khác IP đã lưu thì ghi cảnh
  báo vào log (không lưu lịch sử, không migration).

**F3. Nhịp và cách đăng nhập.**
- Hàng đợi đăng nhập chung toàn app: mỗi lúc một lần đăng nhập bằng mật khẩu, hai lần cách nhau ít nhất
  `SC_LOGIN_MIN_GAP_SECONDS` (mặc định **60**, người dùng chốt). Nhập hàng loạt chỉ tạo profile, không đăng nhập dồn.
  Câu trạng thái trong ô chọn Gmail ghi "Đang chờ lượt đăng nhập" khi phải chờ.
- Vào muse.ai rồi chờ trang tải xong và dừng vài giây ngẫu nhiên trước khi điền.
- Gõ từng phím có độ trễ (`press_sequentially(delay=…)`) thay cho `fill()`. Bật `humanize` của Camoucat cho chuột.
- Kiểm `/api/session` mỗi 2–3 giây thay vì 0,5 giây.
- Đăng nhập lỗi thì không tự thử lại bằng mật khẩu. Riêng bước "đăng nhập lại khi `die`" của bridge chỉ chạy khi cookie
  không có dấu checkpoint.

**F4. Chrome của tool-muse bớt khác (bản tối thiểu).**
- Đặt `timezone_id` theo nước/vùng của IP proxy (đã tra lúc kiểm proxy).
- Gửi Accept-Language như Chrome thật.
- Bỏ `--enable-automation` (`ignore_default_args`).
- Kiểm phiên bằng trang đang mở thay cho `ctx.request`. `check_account` không chạy headless.
- Bản đầy đủ (chạy việc Muse ngay trên trình duyệt Camoucat của profile, một thiết bị cho một phiên) là việc lớn: cần chuyển
  engine 2.000 dòng sang Camoucat. Để spec riêng nếu sau F0–F3 Gmail tốt vẫn bị giữ khi dùng.

**Không làm ở đây:** nhận ra checkpoint và chuyển "Cần xác minh" (D37), stream trình duyệt (D37), đổi hệ điều hành mặc định
(P7).

## Giả định (sửa ngay nếu sai)

1. Gmail ở đây đăng nhập Meta bằng email cộng mật khẩu, và tài khoản Meta đã có sẵn.
2. Bench là chỗ đo. Đợt Gmail mới để thử thực tế do người dùng cung cấp.
3. F2 sửa `autosetup.py` của D34/D35. Lúc viết spec, code đó chưa có trên `origin/main`. Đến 2026-12-26 15:00 nó đã lên (PR #11, #13), nên F2 cắt thẳng từ `origin/main`.
4. Không thêm thư viện. Camoucat đã có sẵn `webgl_config`, `canvas_noise`, `humanize`.

## Tech Stack

Python 3.12, FastAPI, SQLAlchemy + Alembic, Playwright, `camoucat[geoip]==0.5.12` (Firefox 159 beta.48), pytest, ruff, uv.
`tool-muse`: project riêng, Playwright sync và Google Chrome.

## Commands

```
Gate app:       uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov
Test Linux:     docker build --target test -t support-creatives:test . ; docker run --rm --shm-size=1g support-creatives:test
Gate tool-muse: uv run --directory tools/tool-muse pytest ; uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .
Tự kiểm (F0):   docker compose exec app python -m app.tools.fpcheck --profile <id>
                docker compose exec app python -m app.tools.muse audit
```

Spike S1 chạy trong container bỏ đi từ image bench, không mở cổng.

## Project Structure

```
app/modules/browser_runtime/options.py   → F1: webgl_config / canvas_noise
app/modules/profiles/fingerprint.py      → F1: GPU khai theo máy (nếu S1 cho phép)
app/modules/profiles/autosetup.py        → F2: giới hạn Gmail mỗi proxy, tránh trùng /24 (nhánh D34/D35)
app/modules/muse_login/actions.py        → F3: gõ phím, dừng, nhịp kiểm phiên
app/modules/muse_login/service.py        → F3: hàng đợi đăng nhập chung
app/modules/muse_bridge/service.py       → F3: không đăng nhập lại khi cookie có dấu checkpoint
app/tools/fpcheck.py, app/tools/muse.py  → F0
app/config.py, .env.example              → SC_MAX_GMAIL_PER_PROXY, SC_LOGIN_MIN_GAP_SECONDS
tools/tool-muse/tool_muse/engine/muse.py → F4
tests/unit, tests/integration, tests/linux, tools/tool-muse/tests
```

## Code Style

Theo `SPEC-core.md`: ghi chú bằng tiếng Anh trong code, câu cho người dùng bằng tiếng Việt, không log cookie, mật khẩu hay
chuỗi proxy. Ví dụ F1:

```python
def camoucat_options(
    spec: SpecLike, exit_ip: str, settings: Settings, host_gpu: Gpu | None
) -> dict:
    """... A Linux identity claims the GPU this machine draws with, so Camoucat keeps stock canvas
    (no random readback, which reads as a privacy-hardened Firefox)."""
    options = {...}
    if spec.os == "linux" and host_gpu is not None:
        options["webgl_config"] = host_gpu
    return options
```

## Testing Strategy

- Unit: chọn proxy theo giới hạn và dải /24; nhịp hàng đợi đăng nhập (đồng hồ giả); `camoucat_options` có hay không có
  `webgl_config`; actions gõ phím (trang giả).
- Linux (`tests/linux`, trong image test): mở Camoucat thật với profile Linux, không có LeakWarning `canvas_noise`, hash canvas
  đọc hai lần giống nhau.
- tool-muse: test option khởi chạy (timezone, ignore_default_args).
- Bench: F0 trên mọi profile trước và sau khi sửa; e2e như cũ.
- Không viết test nào đăng nhập Meta thật.

## Boundaries

- **Luôn:** gate xanh trước commit; đo bằng F0 trước và sau; chỉ đọc tên cookie; che IP khi ghi vào tài liệu.
- **Hỏi trước:** mọi migration database; đổi giới hạn mặc định; đăng nhập thật bằng Gmail của người dùng; gắn GPU vào
  container; làm F4 bản đầy đủ.
- **Không bao giờ:** tự giải checkpoint, captcha hay mã email của Meta; tạo tài khoản hàng loạt; đổi fingerprint của profile
  đang có Gmail tốt mà không hỏi; push `main`.

## Success Criteria

1. F0 chạy được và in đủ các trường trên cho mọi profile. `muse audit` khớp bảng số liệu ở trên.
2. Sau F1 (cách B), profile Linux mở không còn LeakWarning `canvas_noise`. Ở `about:blank`, hash canvas giống nhau giữa hai
   lần đọc và giữa hai lần mở. Trên trang thật, canvas đứng yên trong một lần mở; giữa hai lần mở thì có thể khác, như Firefox
   thật (lớp bảo vệ mặc định của Firefox).
3. Sau F2, cả tự gán lẫn form không bao giờ đưa một proxy vượt `SC_MAX_GMAIL_PER_PROXY` Gmail (proxy đã vượt từ trước thì
   giữ nguyên). Khi còn proxy ở dải /24 khác, tự gán chọn nó trước proxy cùng dải với proxy đã có Gmail. Trang Proxy hiện số
   Gmail mỗi proxy kèm cảnh báo vượt giới hạn và trùng dải.
4. Sau F3, log cho thấy không có hai lần đăng nhập bằng mật khẩu cách nhau dưới `SC_LOGIN_MIN_GAP_SECONDS`, ô email và mật khẩu
   nhận sự kiện từng phím, và `/api/session` được gọi không quá một lần mỗi 2 giây.
5. Sau F4, `fpcheck` của tool-muse cho múi giờ khớp IP proxy và không có `HeadlessChrome`.
6. Thử thực tế: một đợt Gmail mới (số lượng do người dùng chọn) nhập theo luật mới có tỉ lệ dấu checkpoint thấp hơn 8/10.
   `muse audit` cho số liệu.
7. Gate app và gate tool-muse xanh, coverage không giảm.

## Quyết định đã chốt (2026-12-26, câu trả lời của người dùng)

| # | Câu hỏi | Quyết định |
|---|---|---|
| 1 | Gmail #7–#18 từ đâu ra | Mua về dùng, không rõ nguồn gốc. Coi mọi Gmail mua là tài khoản độ tin cậy thấp: càng cần F2, F3 |
| 2 | Loại proxy | Proxy cố định: IP ra phải đứng yên (F2 chỉ ghi log khi đổi) |
| 3 | Gmail mỗi proxy | Tối đa **2**, luật mới (`SC_MAX_GMAIL_PER_PROXY=2`) |
| 4 | Khoảng cách hai lần đăng nhập | Tối đa 1 phút: `SC_LOGIN_MIN_GAP_SECONDS=60` |
| 5 | Nhóm và thứ tự | Duyệt: F0 → S1 → F1 → F2 → F3 → F4 tối thiểu, mỗi nhóm một PR |
| 6 | Gmail #7–#14 đang bị giữ | Để nguyên (mẫu cho D37), không đụng tới |

Với 6 proxy và giới hạn 2, tự gán chứa được 12 Gmail. Proxy 1 đang có 5 Gmail, giữ nguyên.

## Câu hỏi mở

Không còn. Câu hỏi sau S1 đã có trả lời: cách B (2026-12-26).
