# Spec: tool-muse — bộ chạy TOOL-MUSE rút gọn, chạy cùng app trong Docker

Module id: `tool-muse` (xem `CAPABILITY-MAP.md`, D32). Không phụ thuộc module nào của app: là một chương trình riêng, chạy thành
service thứ hai trong `compose.yaml`. `muse-bridge` gọi nó qua HTTP trên mạng nội bộ của compose.
Trạng thái: **đã duyệt** ngày 2026-12-25 (bản 2: chạy trên Linux theo kết quả thử cùng ngày). (D36, 2026-12-26) Thêm lại
phần tạo ảnh, xem `SPEC-amend-d36.md` và mục "Tạo ảnh (D36)" bên dưới.

## Objective

Ngày 2026-12-25 người dùng đồng ý sửa TOOL-MUSE và bỏ những gì không cần để tích hợp vào hệ thống. Người dùng cũng muốn deploy
code lên server thì `tool-muse` lên cùng, và chọn hướng thử trên cả Windows lẫn Linux.

Module đưa vào repo một bản rút gọn của TOOL-MUSE (gói `MUSE-VIDEO-JELLY (2)/TOOL-MUSE`, phần bộ chạy của "Seedance Studio
Pro"). Bản này chạy trong một container Linux có Google Chrome và màn hình ảo Xvfb, và chỉ còn đúng việc hệ thống cần:

- nhận nick (cookie và proxy) và việc tạo video từ `muse-bridge`;
- chạy việc trên muse.ai bằng Chrome;
- trả video về, hoặc trả lỗi đã phân loại.

Giữ nguyên phần engine đã được đo và chỉnh từ tháng 10/2026: selector, đọc trạng thái trang, duyệt hộp xin phép, nhắc lại, trả
lời xác nhận khung hình, chờ lỗi máy chủ Muse rồi tạo lại, tải video. Code gốc nhiều chỗ ghi rõ ngày đo và lý do; giữ các ghi chú
đó.

`docker compose up -d --build` bật cả app và `tool-muse`, trên bench cũng như trên server Linux.

### Kết quả thử (2026-12-25, bản TOOL-MUSE gốc, không sửa)

| # | Kiểm | Kết quả |
|---|---|---|
| S1 | Container Docker gọi một cổng chỉ nghe `127.0.0.1` trên Windows qua `host.docker.internal` | Đạt (không còn dùng: bản 2 chạy trong compose) |
| S2 Windows | Cookie xuất từ profile Camoucat #1 (proxy SOCKS5 Mỹ) → Chrome 159 trên Windows → `check_account` | `ready` |
| S2 Linux | Cùng cookie → container Linux, Google Chrome 159 và Chromium của Playwright, chạy trên Xvfb | `ready` cả hai |
| Mở trình duyệt Linux | Engine mở Chrome theo cách của lô (cửa sổ thật trên Xvfb) | Được; `navigator.webdriver = false` |
| S3 Windows | Một việc thật: cảnh A, 2 ảnh, 10 giây 9:16 | Gửi tới Muse được, nhưng sau khoảng 25 phút Muse báo "weekly video generation limit". Gmail #1 hết lượt tuần, chưa ra video |
| S3 Linux | Một video thật | Chưa chạy vì không còn Gmail có lượt |

Bài học từ lần thử, đã đưa vào phần "Thay đổi hành vi":

- container phải chạy với `init` (tini), nếu không `xvfb-run` treo khi là tiến trình số 1;
- lần đính ảnh đầu tiên quá 3 phút vì máy ảo Muse của nick còn ngủ; chạy lại thì đính được trong 5 giây;
- câu báo hết lượt bị nhận nhầm thành lỗi máy chủ, nên mất khoảng 25 phút (3 lần nhắc tạo lại) mới báo hết lượt;
- lỗi của Playwright in cả header `Cookie` trong phần "Call log".

### Giữ, sửa, bỏ

| Phần gốc | Quyết định |
|---|---|
| `backend/engines/muse.py` (2.091 dòng) | **Giữ** phần gửi việc, theo dõi thread, tải video, kiểm phiên, nạp cookie. **Bỏ:** tạo ảnh (thêm lại ở D36), kéo video từ Library, mở cửa sổ đăng nhập tay, "Mở trình duyệt", đăng xuất, "Xem trực tiếp", chế độ khung đầu–cuối và nối dài (cần ffmpeg), gửi tiếp vào thread có sẵn |
| `backend/engines/dola.py` (3.484 dòng) | **Bỏ** engine Dola. Tách ra `engine/browser.py` khoảng 15 hàm và hằng mà `muse.py` dùng: tìm Chrome, nhận lỗi trình duyệt bị đóng, đọc cookie dán, ghi ảnh data URL ra tệp, đặt tên tệp video, các lỗi `BadInput`, `LoggedOut`. **Bỏ** phần riêng Windows (giấu cửa sổ bằng `ctypes.windll`, trả focus) |
| Phần riêng Windows trong `muse.py` | **Viết lại cho Linux:** watchdog đóng Chrome kẹt (`_kill_profile_browser`) và kiểm hồ sơ còn mở (`_profile_alive`) dò `/proc/*/cmdline` tìm `--user-data-dir=<hồ sơ>` thay cho PowerShell; đo RAM trống (`_avail_mb`) đọc `/proc/meminfo` |
| `dola_chat.py`, `dola_media.py`, `mock.py`, `multi.py`, `engines/__init__.py` | **Bỏ** |
| `backend/media.py` | **Giữ** `safe_name`, `slug`, `file_size_mb`, đo video bằng ffprobe khi có. **Bỏ** ảnh thu nhỏ, ghép video, cắt khung cuối |
| `backend/proxycheck.py`, `mcp/bridges.py` | **Giữ**, vì Chrome không tự gửi mật khẩu SOCKS5. `proxycheck` đổi từ `requests` sang `httpx2[socks]` (thư viện app đang dùng) |
| `backend/state.py` | **Bỏ** đọc `state.json`/`config.json` của Seedance Studio Pro; cấu hình bằng biến môi trường |
| `backend/refsets.py`, `add_folder` | **Bỏ** (kho kịch bản để sau) |
| `mcp/runner.py` (1.398 dòng) | **Sửa:** chỉ còn nick, hàng việc và API. **Bỏ:** nick lấy từ tool, cầu nối chung 127.0.0.1:1081, tự chia việc cho nick rảnh, tự kiểm phiên mỗi 12 giờ, ghép mẫu v<k>, mở thư mục, phục vụ dashboard, tự bật tiến trình nền kiểu Windows |
| `mcp/dashboard.html`, `mcp/seedance_mcp.py`, `dashboard.bat`, `CAI-DAT-TOOL.bat`, `MO-TOOL.bat` | **Bỏ**. Giao diện là chat của app; không có MCP vì hệ thống không cần AI |

### Thay đổi hành vi so với bản gốc

1. **Hệ thống đặt mã nick:** `PUT /accounts/{id}` với id = `gmail-<mã Gmail>`.
   - Gửi lại đúng cookie và proxy cũ: không làm gì.
   - Cookie mới: gỡ trạng thái "hết phiên".
   - Proxy mới: kiểm xong mới đổi, như `set_proxy` gốc.
2. **Việc luôn gắn đúng một nick.** Không còn việc "lỏng"; không bao giờ chạy việc trên nick khác.
3. **Hết lượt, hết phiên:**
   - việc thành `failed`, kèm `errorKind` (`quota` hoặc `logout`), `limitUntil`, `limitReason`, `limitMsg`. Mốc và loại vẫn
     tính bằng `limit_until` gốc;
   - nick nghỉ tới mốc; hết phiên thì nghỉ tới khi có cookie mới;
   - các việc đang chờ của nick đó cũng `failed` ngay, cùng loại;
   - gửi việc mới cho nick đang nghỉ thì bị từ chối ngay (409, cùng các trường trên).
4. **Nhận hết lượt trước lỗi máy chủ** (bài học S3). Bản gốc bỏ qua câu hết lượt nếu câu đó cũng khớp mẫu lỗi máy chủ. Tách mẫu
   hết lượt làm hai:
   - **mẫu mạnh** luôn thắng lỗi máy chủ: "weekly/daily/usage/generation/video … limit", "limit reached", "reached your … limit",
     "Upgrade now", "your video limit for the last 7 days";
   - **mẫu yếu** chỉ tính khi không có dấu hiệu lỗi máy chủ: "try again later", "too many requests" (giữ ghi chú ngày 28/10 của
     bản gốc).

   Mỗi lần đọc trạng thái trang, kể cả trước khi nhắc tạo lại, đều tìm câu mẫu mạnh. Thấy là báo `quota` ngay, không nhắc lại.
   - (D37) **Meta giữ tài khoản ở bước xác minh**:
     - engine thấy tab ở `auth.meta.com` (sau khi chờ trang, hoặc khi mở thread mới) thì ném `Checkpoint`;
     - `_wait_page` thôi chờ ô soạn tin khi tab đã nằm ở đó 5 giây;
     - runner cho việc `failed` với `errorKind = checkpoint`, không thử lại;
     - nick nghỉ như `logout` cho tới khi cookie đổi, và `limitKind` của nick là `checkpoint`.
5. **Từ chối nội dung:** `failed` với `errorKind = refusal`, không nhắc lại (như bản gốc).
6. **Lỗi máy chủ Muse và lỗi khác:** giữ cách của bản gốc.
   - Lỗi máy chủ: nhắn tạo lại trong thread sau 2, 6, 15 phút; rồi tạo lại sau 20 phút, tối đa 4 vòng.
   - Lỗi khác, kể cả đính ảnh quá 3 phút khi máy ảo Muse còn ngủ: thử lại tối đa 4 lần, vẫn trên nick đó.
   - **Trừ khi đã nhắc đủ số lần** (D39): Muse vẫn chỉ trả lời bằng chữ, không có thẻ, không phải lỗi máy chủ → engine ném lỗi
     `stalled`, runner báo `failed` (`errorKind = other`) ngay, không chạy lại cả lượt.
   - **Quá giờ chờ** (D40, `SPEC-amend-d40.md`): quá `maxWaitMin` (20 phút) trong một thread đã gửi, engine ném
     `WaitedTooLong` (`kind = waited`). Runner cho **dò lại đúng thread đó một lần ở chế độ chỉ xem** (task `checkOnly`, không
     tính là một lượt): có thẻ thì nhận; agent đang chạy thì chờ, không nhắc; còn lại báo `failed` (`errorKind = other`). Không
     bao giờ gửi lời tạo lại hay mở chat mới ở chế độ này, nên không tốn thêm lượt.
   - **Tiến độ** (D40): trong một lượt chạy tiến độ chỉ tăng; dòng chờ sau lời nhắc ghi "Chờ Muse nhận việc · đã nhắc n/3".
   - Hết lượt thử thì `errorKind` là `toolfail` hoặc `other`.
7. **Mỗi nick một video một lúc** (quy trình mục 2: không gửi dồn). `museParallel` mặc định 1, đổi được bằng biến môi trường.
8. **An toàn API:**
   - mọi request phải có `Authorization: Bearer <SC_TOOL_MUSE_TOKEN>`;
   - chỉ nhận Host `tool-muse` (tên service), `localhost`, `127.0.0.1`;
   - từ chối mọi request có header `Origin`, để trang web không gọi được;
   - trong compose nghe `0.0.0.0:8766` nhưng **không mở cổng ra máy** (`ports` trống); chỉ app trong cùng mạng compose gọi được.
9. **Log sạch:** trước khi ghi log hay trả lỗi, cắt phần "Call log" của lỗi Playwright và mọi header `Cookie`/`Authorization`.
   Không ghi cookie, mật khẩu proxy, token hay data URL ảnh.
10. **Dữ liệu** ở volume `tool-muse-data` gắn vào `/data`, gồm `jobs.json`, `accounts.json`, hồ sơ Chrome `profiles/gmail-<id>`,
    video và log. Cookie và mật khẩu proxy nằm trong `accounts.json` của volume này, như bản gốc. Volume chỉ container `tool-muse`
    đọc.
11. **`POST /jobs/{id}/ack`:** hệ thống đã lưu video (hoặc ảnh, D36) thì xóa tệp kết quả và việc khỏi `tool-muse`.
12. Câu lệnh gửi Muse giữ mẫu gốc: "Generate a video: duration … AUTONOMY … Video brief: <prompt>" kèm quy tắc bám ảnh tham chiếu.
    Hộp "Allow Muse to access…" giữ mặc định gốc: bấm "Always allow this site".

## API (hợp đồng cho `muse-bridge`)

Mọi request cần `Authorization: Bearer <token>`. Thân request và phản hồi là JSON; lỗi trả `{"error": "…"}`.

| Request | Thân / tham số | Trả |
|---|---|---|
| `GET /health` | | `{version, museOk, browser, parallel}` |
| `PUT /accounts/{id}` | `{name, cookies, proxy}`: `cookies` là danh sách cookie dạng Playwright; `proxy` dạng `socks5://user:pass@host:port` hoặc `http://…` | `{id, changed: ["cookies", "proxy"], proxyExit: {ip, country}, warn}`. 400 khi cookie không đọc được hay thiếu `hatch_sess`, hoặc proxy chết |
| `GET /accounts/{id}` | | `{id, name, status, limitUntil, limitKind, limitReason, limitMsg, imageLimit, busy}`, với `status` là `ready`, `die` hoặc rỗng (chưa kiểm). `limit*` là hết lượt video hoặc hết phiên; `imageLimit` (D36) là `{limitUntil, limitReason, limitMsg}` khi hết lượt ảnh, không thì `{}` |
| `POST /accounts/{id}/check` | | `{status: "ready" \| "die" \| "busy", message}` |
| `POST /jobs` | `{account_id, prompt, images: [data URL, tối đa 9], kind, duration, ratio, ref}`. `kind` (D36): `video` (mặc định) hoặc `image`; việc `image` bỏ qua `duration` | `{id}`. 409 khi nick đang nghỉ với đúng loại việc (kèm `errorKind`, `limitUntil`…); 400 khi dữ liệu sai |
| `GET /jobs?ids=a,b` | | `[{id, kind, status, stage, progress, thread, error, errorKind, limitUntil, limitReason, limitMsg, account, duration, width, height, contentType}]` |
| `GET /jobs/{id}/file` | | (D36) tệp kết quả, `Content-Type` đúng loại: `video/mp4`, `image/webp`, `image/png`, `image/jpeg` |
| `GET /jobs/{id}/video` | | MP4, chỉ cho việc video (tên cũ, giữ để bản app cũ không gãy) |
| `POST /jobs/{id}/ack` | | `{ok: true}` |
| `POST /jobs/{id}/cancel` | | `{ok: true}` (có sẵn ở bản gốc; chat chưa dùng) |

`status` của việc là `queued`, `running`, `done`, `failed` hoặc `cancelled`. `ref` là chuỗi tự do của người gọi, ví dụ
`msg-123`, chỉ để ghi log.

### Tạo ảnh (D36)

Theo spike S5 ngày 2026-12-26 (`tasks/d36-spike.md`):

- **Câu gửi:** `IMAGE_TEMPLATE` lấy từ bản gốc: "Generate 1 image, aspect ratio 9:16 (vertical portrait).{images} Do not ask
  questions and do not answer with text only: generate now and send the image file here.\nImage brief: <prompt>". Có ảnh kèm thì
  thêm `REFS_NOTE` và `MUSE_RULES` như video. `museTemplate` (mẫu video tuỳ chỉnh) không áp cho ảnh.
- **Chờ thẻ ảnh** (`hatch-chat-attachment-presentation-image`) thay vì thẻ video. Thẻ chỉ có bản xem trước 498×885; bản đầy đủ
  1152×2048 nằm trong hộp xem ảnh mở bằng nút "Open generated image …". Engine mở hộp, đọc blob của ảnh lớn nhất, rồi đóng hộp.
  Không mở được thì lấy ảnh của thẻ. Đuôi tệp theo `Content-Type`.
- **Lượt ảnh tách khỏi lượt video.** Nick hết lượt video vẫn tạo được ảnh:
  - hết lượt video (`cool`) chỉ chặn việc video;
  - hết lượt ảnh ghi vào `imageCool` và chỉ chặn việc ảnh;
  - hết phiên (`logout`) chặn cả hai.
- **Câu chặn an toàn** của Muse ("… blocked the request on its safety check …") là từ chối (`refusal`), xét trước mẫu lỗi máy
  chủ, nên không tự tạo lại. Lỗi của việc ghi "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. <câu của Muse>". Muse chặn mọi ảnh
  kèm có người mặc đồ lót, kể cả ảnh do chính Muse tạo.
- **Câu chặn an toàn tiếng Việt** (D39, `SPEC-amend-d39.md`):
  - Muse trả lời theo ngôn ngữ của brief, nên brief tiếng Việt nhận câu chặn tiếng Việt ("… bị chặn bởi kiểm tra an toàn …", "…
    bị chặn ở bước kiểm tra an toàn của công cụ video …");
  - `SAFETY_RE` có các mẫu đó, xét trước "hỏi lại" (câu mở đầu "Tôi sẽ tạo…" không thắng được);
  - chữ trả lời được chuẩn hóa Unicode về NFC trước khi so mẫu.
- **Công cụ video từ chối cảnh** (D40, khảo sát 2026-12-26): Muse có khi không nói "safety"/"an toàn" mà nói "*the tool
  rejected the same scene again*", "*công cụ vẫn từ chối cảnh chuyển động này*" hay (D41) "*công cụ tạo chuyển động vẫn từ chối
  cảnh này*". Các câu đó nằm trong `SAFETY_RE` (luôn cần
  "tool"/"công cụ" đi kèm, để câu tiến độ không khớp). "*… vẫn không tạo được (video) từ ảnh …*" (hỏng lặp lại sau lời nhắc)
  nằm trong `REFUSAL_RE`.
- **Câu lỗi và log** (D40): lỗi từ chối trích **câu chứa chỗ khớp** (tối đa 300 ký tự), không phải phần đầu câu trả lời.
  `muse.log` ghi câu trả lời đầy đủ (đã che) và thread của mọi việc bị từ chối, hết lời nhắc hay lỗi máy chủ; dòng "lỗi" trong
  `tool-muse.log` có thread của việc.
- **Thẻ video phải được mở** (D41, `SPEC-amend-d41.md`, spike S1–S2): trên giao diện Muse hiện tại, thẻ
  `hatch-chat-attachment-presentation-video` không có `video` cho tới khi được bấm (chỉ có chữ "Video duration: 0:10").
  - Thẻ sau tin của mình mà chưa có `src` thì được bấm mở: thẻ hiện được `CARD_CLICK_DELAY` (5 giây) mới bấm (bấm ngay thì Muse
    bỏ qua), chưa mở thì bấm lại sau `CARD_RECLICK_SEC` (6 giây). Tab ở lại tối đa `CARD_OPEN_SEC` (40 giây) cho tới khi
    `video` có `src` (blob), rồi video được đọc bằng blob trong trang. Hộp xem được đóng bằng Escape.
  - Cú bấm thường hết giờ (N15) thì `muse.log` ghi lý do Playwright đưa ra (chỉ các dòng lý do, không bao giờ cả Call log) rồi
    bấm `force=True`. Spike S5: Muse cần chuột thật, `dispatch_event("click")` không mở được thẻ.
  - Thẻ có mà không mở được trong `CARD_OPEN_SEC` thì **không xếp loại theo chữ** (đã có thẻ là đã có video): tab rời đi, lần
    thăm sau là trang mới; `CARD_LOADS` (2) lần nạp vẫn không được thì lỗi "waited", runner dò lại chỉ xem một lần. Dò lại
    thấy thẻ không mở được thì cũng là "waited", không nhắn tạo lại.
  - Chữ "Video duration" mà chưa thấy thẻ thì chờ tối đa `CARD_SETTLE_SEC` (60 giây).
  - Chỉ sau đó mới xếp loại từ chối, im lặng hay hỏi lại. Đường dò lại (`_cards_of`) cũng mở thẻ như vậy.
- **Video thay thế** (D41): Muse không làm được cảnh xin thì gửi bản khác (cận cảnh sản phẩm, hoặc bản nháp người mẫu đứng
  yên có zoom, phụ đề, giọng đọc) kèm câu "công cụ … chặn/từ chối". Video đó là kết quả. `result.note` (và `note` trong
  `GET /jobs`) là câu từ chối **cuối cùng trước dòng "Video duration"** (tức của tin có video) cộng câu ngay sau nó, tối đa 400
  ký tự, cắt ở ranh giới từ. Giờ của giao diện ("9:24 AM") bị bỏ; dấu câu dính liền chữ hoa ("từ chối.Tôi") được tách (N14).
- **Dò lại muộn** (D41): việc hết lời nhắc mà có thread thì được xếp lại một lần ở chế độ chỉ xem sau 180 giây, không tính lượt.
  Không thấy thẻ thì thất bại, câu lỗi thêm "(đã dò lại thread sau 3 phút)".
- **Lấy lại video** (D41): `POST /jobs` nhận `recheck` (URL `https://muse.ai/thread/…`). Việc đó chỉ xem thread, tìm tin gốc
  bằng "Video brief:", không gửi gì, không dò lại muộn, không thử lại. Nhận cả khi nick đang hết lượt.

## Chạy trong Docker

**Image** `support-creatives-tool-muse:runtime`, dựng từ `tools/tool-muse/Dockerfile`. Image tách khỏi image app, để app không
phải mang thêm Chrome.

- Nền `python:3.12-slim-bookworm`, như image app.
- Cài `xvfb`, `xauth`, `libatomic1` (Playwright cần), `fonts-liberation`.
- Thư viện Python cài bằng uv theo `tools/tool-muse/uv.lock`.
- Google Chrome bản ổn định cài bằng `playwright install --with-deps chrome`. Bản thử là Chrome 159; ghim theo phiên bản
  Playwright.
- Chạy bằng user `app`, không phải root.
- Lệnh chạy: `xvfb-run -a -s "-screen 0 1366x900x24" python -m tool_muse serve`. Chrome mở cửa sổ thật trên màn hình ảo, như cách
  bản gốc chạy Chrome ngoài màn hình trên Windows.

**Service trong `compose.yaml`:**

```yaml
  tool-muse:
    build:
      context: tools/tool-muse
    image: support-creatives-tool-muse:runtime
    environment:
      SC_TOOL_MUSE_TOKEN: ${SC_TOOL_MUSE_TOKEN:-}  # chỉ nhận token, không nhận các khóa khác của app trong .env
    volumes:
      - tool-muse-data:/data
    shm_size: 1gb      # Chrome cần /dev/shm lớn
    init: true         # bắt buộc: không có thì xvfb-run treo khi là tiến trình số 1 (thử ngày 2026-12-25)
    restart: unless-stopped
    healthcheck:       # gọi /health kèm token từ trong container
      ...
# không có "ports": chỉ app gọi được, qua http://tool-muse:8766
volumes:
  tool-muse-data:
```

App gọi `http://tool-muse:8766` (`SC_TOOL_MUSE_URL`, `SPEC-muse-bridge.md`). Hai service dùng chung một biến token
`SC_TOOL_MUSE_TOKEN` trong `.env`, nên không có chuyện lệch khóa. Thiếu token thì `tool-muse` không chạy và ghi rõ "Thiếu
SC_TOOL_MUSE_TOKEN".

Muốn chạy `tool-muse` ngoài Docker để gỡ lỗi (Linux có Chrome, hoặc Windows) thì dùng `uv run --directory tools/tool-muse python -m
tool_muse serve`. `engine/browser.py` vẫn tìm được Chrome trên Windows và Linux.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_TOOL_MUSE_TOKEN` | (bắt buộc) | Khóa dùng chung với app; thiếu thì không chạy |
| `TOOL_MUSE_HOST`, `TOOL_MUSE_PORT` | `0.0.0.0`, `8766` trong image; `127.0.0.1` khi chạy ngoài Docker | Địa chỉ nghe |
| `TOOL_MUSE_DATA_DIR` | `/data` trong image | Thư mục dữ liệu |
| `TOOL_MUSE_PARALLEL` | `1` | Số video gửi cùng lúc mỗi nick |
| `TOOL_MUSE_BROWSER` | `chrome` | `chrome` (Google Chrome) hoặc `chromium` (Chromium của Playwright, dự phòng; S2 cũng đạt) |

## Tech Stack

- Python 3.12, chạy bằng uv, là một project riêng trong repo (`tools/tool-muse/pyproject.toml`, `uv.lock` riêng).
- Playwright bản sync, ghim 1.66.x như bản đã thử; Google Chrome cho Linux trong image.
- `httpx2[socks]` để kiểm proxy.
- Xvfb làm màn hình ảo.
- ffmpeg/ffprobe không bắt buộc: chỉ dùng để đo video. Không có thì lấy kích thước và thời lượng từ thẻ video trên trang.

## Commands

```
docker compose up -d --build                     # ở D:\support-creatives (bench) hoặc trên server: bật app + tool-muse
docker compose logs -f tool-muse
docker compose exec tool-muse xvfb-run -a python -m tool_muse selfcheck   # mở Chrome trên Xvfb, vào about:blank, in phiên bản; không vào muse.ai (exec không có DISPLAY nên phải có xvfb-run -a)
uv run --directory tools/tool-muse pytest       # chạy trong thư mục tool-muse, không đọc testpaths của repo gốc
uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .
```

**Gate của repo** thêm hai lệnh cuối. Ruff gốc của repo bỏ qua `tools/tool-muse` (`extend-exclude`). Project này có cấu hình
ruff riêng, line-length 150 như code gốc, để bản rút gọn còn so được với bản gốc. `.env.example` thêm `SC_TOOL_MUSE_TOKEN`;
`uv run python -m app.tools.genkeys` in thêm một token ngẫu nhiên.

## Project Structure

```
tools/tool-muse/
  pyproject.toml, uv.lock, README.md, Dockerfile, .dockerignore
  tool_muse/           → để phẳng, không có src/ (project uv package = false, như repo gốc)
    __main__.py        → serve, selfcheck
    config.py          → biến môi trường ở trên
    server.py          → API HTTP (ThreadingHTTPServer như bản gốc), token, Host, Origin
    runner.py          → nick, hàng việc, lịch theo nick, phân loại lỗi, lưu jobs.json/accounts.json
    bridges.py         → giữ nguyên
    proxycheck.py      → chuyển sang httpx2
    files.py           → phần còn lại của media.py
    redact.py          → cắt "Call log", header Cookie/Authorization khỏi chuỗi lỗi
    engine/
      base.py          → Engine, Cancelled, QuotaExceeded
      browser.py       → các hàm tách từ dola.py + dò /proc cho watchdog
      muse.py          → engine Muse đã rút gọn
  tests/
compose.yaml           → thêm service tool-muse và volume tool-muse-data
.env.example           → thêm SC_TOOL_MUSE_TOKEN
app/tools/genkeys.py   → in thêm token
pyproject.toml (gốc)   → extend-exclude tools/tool-muse
```

Đầu mỗi tệp lấy từ bản gốc ghi một dòng nguồn: "Từ TOOL-MUSE (gói MUSE-VIDEO-JELLY, 25/12/2026), <tệp gốc>".

## Code Style

Giữ cách viết của bản gốc (ghi chú tiếng Việt, kèm ngày đo) cho phần lấy lại. Code mới viết theo `SPEC-core.md`. Ví dụ phần lịch
mới, thay cho việc chia việc cho nick rảnh:

```python
def schedule(self) -> None:
    """Mỗi nick lấy việc của chính nó, theo thứ tự gửi. Không bao giờ đưa việc sang nick khác."""
    now = time.time()
    with self.lock:
        waiting = [j for j in self.jobs.values() if is_due(j, now)]  # queued, hết giờ giữ
    for account_id, jobs in group_by_account(waiting).items():
        account = self.accounts.get(account_id)
        cool = self._cooling(account) if account else {"kind": "missing"}
        if cool:
            self._fail_all(jobs, cool)  # hết lượt / hết phiên / nick đã xóa → báo ngay, không chờ
        elif account_id not in self.busy:
            self.start_batch(account, jobs[:BATCH_MAX])
```

## Testing Strategy

- **Unit**, không cần trình duyệt:
  - các bộ regex đọc câu trả lời của Muse (hỏi lại, xác nhận khung hình, lỗi máy chủ, hết lượt, từ chối), với những câu thật
    mà code gốc ghi trong ghi chú. Thêm đúng câu Muse trả lời trong S3 ("…You’ve reached your weekly video generation limit.
    Upgrade now…") đi kèm câu lỗi máy chủ: kết quả phải là `quota` loại tuần;
  - "try again later" đi cùng câu lỗi 502 vẫn là lỗi máy chủ, không phải hết lượt;
  - `framing_reply`;
  - `limit_until`: "in 3 hours", "week", "last 7 days", "daily", câu không rõ;
  - `parse_cookies` với danh sách cookie Playwright;
  - `parse_line` cho các dạng proxy;
  - `redact`: lỗi Playwright có "Call log" và header `cookie:` thì không còn giá trị cookie;
  - dò `/proc`: tìm đúng tiến trình theo `--user-data-dir`.
- **Runner với engine giả:**
  - việc chỉ chạy trên nick của nó;
  - hết lượt: việc `failed` kèm loại và mốc, nick nghỉ, việc đang chờ của nick đó `failed`, việc mới bị 409;
  - hết phiên: cookie mới thì gỡ nghỉ;
  - từ chối nội dung;
  - các vòng tạo lại khi lỗi máy chủ;
  - khởi động lại khi đang chạy: việc trở về `queued` trên đúng nick;
  - `ack` xóa tệp và việc.
- **API:** thiếu hoặc sai token → 401; Host lạ → 403; có `Origin` → 403; `PUT /accounts` gửi hai lần cùng nội dung thì
  `changed` rỗng.
- **Coverage ≥ 80%** cho `runner.py`, `server.py`, `config.py`, `files.py`, `redact.py`. `engine/muse.py` và `engine/browser.py`
  chỉ có test cho phần logic thuần; phần lái trình duyệt kiểm trên bench.
- **Trên bench, sau khi merge vào `main` local** (theo luật một bench):
  - `docker compose up -d --build`: cả hai service `healthy`; `selfcheck` mở được Chrome trên Xvfb;
  - S2 trong container `tool-muse`: cookie từ `muse-login` → `check` trả `ready`;
  - **S3 trên Linux là cổng để coi module là xong:** một video thật 10 giây 9:16 có 2 ảnh. Cần một Gmail còn lượt video.

## Boundaries (thêm cho tool-muse)

- **Luôn làm:**
  - đòi token ở mọi request
  - cắt "Call log" và header bí mật trước khi ghi log hay trả lỗi
  - giữ việc trên đúng nick của nó
  - không mở cổng `tool-muse` ra ngoài máy
- **Hỏi trước:**
  - thêm lại phần đã bỏ (dashboard, kéo video từ Library, MCP; tạo ảnh đã thêm lại ở D36)
  - đổi mẫu câu lệnh gửi Muse, hoặc cách bấm hộp xin phép
  - mở cổng `tool-muse` ra máy để gỡ lỗi
- **Không bao giờ:**
  - đưa việc sang nick khác
  - đăng xuất hay "Đặt lại agent" trên Muse (việc của `muse-login`, chỉ khi được gọi)

## Success Criteria

1. Trên bench, `docker compose up -d --build` bật `app` và `tool-muse`, cả hai `healthy`. `docker compose port tool-muse 8766`
   không trả gì (không mở cổng ra máy).
2. Từ container app, `GET http://tool-muse:8766/health` kèm token trả `museOk: true`; không có token trả 401.
3. `PUT /accounts/gmail-1` với cookie `muse-login` xuất từ Camoucat, rồi `/check`, trả `ready`.
4. `POST /jobs` (10 giây, 9:16, 2 ảnh) bằng một Gmail còn lượt đi tới `done`. `/video` cho MP4 khoảng 720×1280, dài khoảng 10
   giây; `ack` xóa tệp.
5. Gmail hết lượt tuần: việc `failed` với `errorKind = quota` ngay từ lần trả lời đầu chứa câu hết lượt, không qua 3 vòng nhắc
   tạo lại. Việc mới cho nick đó trả 409 kèm `limitUntil`. Không việc nào chạy trên nick khác.
6. Log của `tool-muse` không có giá trị cookie, mật khẩu proxy hay token, kể cả khi Playwright báo lỗi.
7. Không còn tệp Dola, MCP, dashboard, phần riêng Windows trong `tools/tool-muse`. Test và ruff của project xanh.

## Open Questions

1. **Gmail còn lượt cho S3:** bench chỉ có profile #1 / Gmail #1, đã hết lượt tuần. Cần thêm một profile (1 Gmail còn lượt, proxy
   Mỹ) trước khi chạy cổng S3, hoặc chờ Gmail #1 được đặt lại lượt.
