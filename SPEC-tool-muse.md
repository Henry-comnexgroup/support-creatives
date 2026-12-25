# Spec: tool-muse — bộ chạy TOOL-MUSE rút gọn cho hệ thống

Module id: `tool-muse` (xem `CAPABILITY-MAP.md`, D32). Không phụ thuộc module nào của app: là một chương trình riêng, chạy
trên Windows cạnh Docker. `muse-bridge` gọi nó qua HTTP.
Trạng thái: **chờ duyệt** (2026-12-25).

## Objective

Ngày 2026-12-25 người dùng đồng ý sửa TOOL-MUSE và bỏ những gì không cần để tích hợp vào hệ thống. Module đưa vào repo một bản
rút gọn của TOOL-MUSE (gói `MUSE-VIDEO-JELLY (2)/TOOL-MUSE`, phần bộ chạy của "Seedance Studio Pro"). Bản này chỉ còn đúng việc
hệ thống cần:

- nhận nick (cookie và proxy) và việc tạo video từ `muse-bridge`;
- chạy việc trên muse.ai bằng Chrome;
- trả video về, hoặc trả lỗi đã phân loại.

Giữ nguyên phần engine đã được đo và chỉnh từ tháng 10/2026: selector, đọc trạng thái trang, duyệt hộp xin phép, nhắc lại, trả
lời xác nhận khung hình, chờ lỗi máy chủ Muse rồi tạo lại, tải video. Code gốc nhiều chỗ ghi rõ ngày đo và lý do; giữ các ghi chú
đó.

Chạy trên máy Windows có Chrome (bench), cạnh Docker. Máy chủ Linux để sau (người dùng chốt ngày 2026-12-25).

### Giữ, sửa, bỏ

| Phần gốc | Quyết định |
|---|---|
| `backend/engines/muse.py` (2.091 dòng) | **Giữ** phần gửi việc, theo dõi thread, tải video, kiểm phiên, nạp cookie. **Bỏ:** tạo ảnh, kéo video từ Library, mở cửa sổ đăng nhập tay, "Mở trình duyệt", đăng xuất, "Xem trực tiếp", chế độ khung đầu–cuối và nối dài (cần ffmpeg), gửi tiếp vào thread có sẵn |
| `backend/engines/dola.py` (3.484 dòng) | **Bỏ** engine Dola. Tách ra `engine/browser.py` khoảng 15 hàm và hằng mà `muse.py` dùng: tìm Chrome/Edge, cửa sổ ngoài màn hình, nhận lỗi trình duyệt bị đóng, đọc cookie dán, ghi ảnh data URL ra tệp, đặt tên tệp video, các lỗi `BadInput`, `LoggedOut` |
| `dola_chat.py`, `dola_media.py`, `mock.py`, `multi.py`, `engines/__init__.py` | **Bỏ** |
| `backend/media.py` | **Giữ** `safe_name`, `slug`, `file_size_mb`, đo video bằng ffprobe khi có. **Bỏ** ảnh thu nhỏ, ghép video, cắt khung cuối |
| `backend/proxycheck.py`, `mcp/bridges.py` | **Giữ**, vì Chrome không tự gửi mật khẩu SOCKS5. `proxycheck` đổi từ `requests` sang `httpx2[socks]` (thư viện app đang dùng) |
| `backend/state.py` | **Bỏ** đọc `state.json`/`config.json` của Seedance Studio Pro; cấu hình bằng biến môi trường |
| `backend/refsets.py`, `add_folder` | **Bỏ** (kho kịch bản để sau) |
| `mcp/runner.py` (1.398 dòng) | **Sửa:** chỉ còn nick, hàng việc và API. **Bỏ:** nick lấy từ tool, cầu nối chung 127.0.0.1:1081, tự chia việc cho nick rảnh, tự kiểm phiên mỗi 12 giờ, ghép mẫu v<k>, mở thư mục, phục vụ dashboard |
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
4. **Từ chối nội dung:** `failed` với `errorKind = refusal`, không nhắc lại (như bản gốc).
5. **Lỗi máy chủ Muse và lỗi khác:** giữ cách của bản gốc.
   - Lỗi máy chủ: nhắn tạo lại trong thread sau 2, 6, 15 phút; rồi tạo lại sau 20 phút, tối đa 4 vòng.
   - Lỗi khác: thử lại tối đa 4 lần, vẫn trên nick đó.
   - Hết lượt thử thì `errorKind` là `toolfail` hoặc `other`.
6. **Mỗi nick một video một lúc** (quy trình mục 2: không gửi dồn). `museParallel` mặc định 1, đổi được bằng biến môi trường.
7. **An toàn API:**
   - mọi request phải có `Authorization: Bearer <TOOL_MUSE_TOKEN>`;
   - chỉ nhận Host `127.0.0.1`, `localhost`, `host.docker.internal`;
   - từ chối mọi request có header `Origin`, để trang web không gọi được;
   - mặc định nghe `127.0.0.1:8766`, khác cổng 8765 của TOOL-MUSE gốc mà nhân viên đang dùng.
8. **Dữ liệu riêng:** `%LOCALAPPDATA%\support-creatives\tool-muse\`, gồm `jobs.json`, `accounts.json`, hồ sơ Chrome
   `profiles\gmail-<id>`, video và log. Không đụng `%APPDATA%\SeedanceStudio` của TOOL-MUSE gốc, nên hai bản chạy cùng máy được.
9. **`POST /jobs/{id}/ack`:** hệ thống đã lưu video thì xóa tệp video và việc khỏi tool-muse.
10. Câu lệnh gửi Muse giữ mẫu gốc: "Generate a video: duration … AUTONOMY … Video brief: <prompt>" kèm quy tắc bám ảnh tham chiếu.
    Hộp "Allow Muse to access…" giữ mặc định gốc: bấm "Always allow this site".

## API (hợp đồng cho `muse-bridge`)

Mọi request cần `Authorization: Bearer <token>`. Thân request và phản hồi là JSON; lỗi trả `{"error": "…"}`.

| Request | Thân / tham số | Trả |
|---|---|---|
| `GET /health` | | `{version, museOk, browser, parallel}` |
| `PUT /accounts/{id}` | `{name, cookies, proxy}`: `cookies` là danh sách cookie dạng Playwright; `proxy` dạng `socks5://user:pass@host:port` hoặc `http://…` | `{id, changed: ["cookies", "proxy"], proxyExit: {ip, country}, warn}`. 400 khi cookie không đọc được hay thiếu `hatch_sess`, hoặc proxy chết |
| `GET /accounts/{id}` | | `{id, name, status, limitUntil, limitKind, limitReason, limitMsg, busy}`, với `status` là `ready`, `die` hoặc rỗng (chưa kiểm) |
| `POST /accounts/{id}/check` | | `{status: "ready" \| "die" \| "busy", message}` |
| `POST /jobs` | `{account_id, prompt, images: [data URL, tối đa 9], duration, ratio, ref}` | `{id}`. 409 khi nick đang nghỉ (kèm `errorKind`, `limitUntil`…); 400 khi dữ liệu sai |
| `GET /jobs?ids=a,b` | | `[{id, status, stage, progress, thread, error, errorKind, limitUntil, limitReason, limitMsg, account, duration, width, height}]` |
| `GET /jobs/{id}/video` | | MP4 |
| `POST /jobs/{id}/ack` | | `{ok: true}` |
| `POST /jobs/{id}/cancel` | | `{ok: true}` (có sẵn ở bản gốc; chat chưa dùng) |

`status` của việc là `queued`, `running`, `done`, `failed` hoặc `cancelled`. `ref` là chuỗi tự do của người gọi, ví dụ
`msg-123`, chỉ để ghi log.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `TOOL_MUSE_TOKEN` | (bắt buộc) | Khóa dùng chung với app (`SC_TOOL_MUSE_TOKEN`); thiếu thì không chạy |
| `TOOL_MUSE_HOST`, `TOOL_MUSE_PORT` | `127.0.0.1`, `8766` | Địa chỉ nghe |
| `TOOL_MUSE_DATA_DIR` | `%LOCALAPPDATA%\support-creatives\tool-muse` | Thư mục dữ liệu |
| `TOOL_MUSE_PARALLEL` | `1` | Số video gửi cùng lúc mỗi nick |
| `TOOL_MUSE_BROWSER` | `auto` | `auto` (Chrome, rồi Edge, rồi Chromium của Playwright), `chrome`, `edge`, `chromium` |
| `TOOL_MUSE_HIDDEN` | `offscreen` | `offscreen` (Chrome thật, cửa sổ ngoài màn hình, như bản gốc) hoặc `headless` |

## Tech Stack

- Python 3.12, chạy bằng uv, là một project riêng trong repo (`tools/tool-muse/pyproject.toml`, `uv.lock` riêng).
- Playwright bản sync, ghim một phiên bản; Chrome cài sẵn trên máy, hoặc Chromium của Playwright.
- `httpx2[socks]` để kiểm proxy.
- ffmpeg/ffprobe không bắt buộc: chỉ dùng để đo video. Không có thì lấy kích thước và thời lượng từ thẻ video trên trang.

## Commands

```
uv sync --project tools/tool-muse
uv run --project tools/tool-muse python -m playwright install chromium   # chỉ khi máy không có Chrome
tools\tool-muse\run.cmd                                                   # đọc TOOL_MUSE_TOKEN từ tools\tool-muse\.env rồi chạy
uv run --project tools/tool-muse python -m tool_muse serve                # cùng việc, không qua run.cmd
uv run --project tools/tool-muse pytest
uv run --project tools/tool-muse ruff check tools/tool-muse ; uv run --project tools/tool-muse ruff format --check tools/tool-muse
```

**Gate của repo** thêm hai lệnh cuối. Ruff gốc của repo bỏ qua `tools/tool-muse` (`extend-exclude`); project này có cấu hình
ruff riêng, line-length 150 như code gốc, để bản rút gọn còn so được với bản gốc.

## Project Structure

```
tools/tool-muse/
  pyproject.toml, uv.lock, README.md, run.cmd, .env.example   → .env thật bị gitignore
  src/tool_muse/
    __main__.py        → serve
    config.py          → biến môi trường ở trên
    server.py          → API HTTP (ThreadingHTTPServer như bản gốc), token, Host, Origin
    runner.py          → nick, hàng việc, lịch theo nick, phân loại lỗi, lưu jobs.json/accounts.json
    bridges.py         → giữ nguyên
    proxycheck.py      → chuyển sang httpx2
    files.py           → phần còn lại của media.py
    engine/
      base.py          → Engine, Cancelled, QuotaExceeded
      browser.py       → các hàm tách từ dola.py
      muse.py          → engine Muse đã rút gọn
  tests/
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
        waiting = [j for j in self.jobs.values() if j["status"] == "queued" and (j.get("holdUntil") or 0) <= now]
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
    mà code gốc ghi trong ghi chú;
  - `framing_reply`;
  - `limit_until`: "in 3 hours", "week", "daily", câu không rõ;
  - `parse_cookies` với danh sách cookie Playwright;
  - `parse_line` cho các dạng proxy.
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
- **Coverage ≥ 80%** cho `runner.py`, `server.py`, `config.py`, `files.py`. `engine/muse.py` và `engine/browser.py` chỉ có
  test cho phần logic thuần; phần lái trình duyệt kiểm bằng spike.
- **Spike trên bench, bằng tay** (cùng `SPEC-muse-bridge.md`): S1 container gọi được `/health`; S2 cookie từ Camoucat được nhận
  là `ready`; S3 một video thật 10 giây 9:16 có 2 ảnh.

## Boundaries (thêm cho tool-muse)

- **Luôn làm:**
  - đòi token ở mọi request
  - không ghi cookie, mật khẩu proxy hay data URL ảnh ra log
  - giữ việc trên đúng nick của nó
- **Hỏi trước:**
  - chạy trên Linux hoặc trong Docker
  - thêm lại phần đã bỏ (dashboard, kéo video từ Library, tạo ảnh, MCP)
  - đổi mẫu câu lệnh gửi Muse, hoặc cách bấm hộp xin phép
- **Không bao giờ:**
  - đưa việc sang nick khác
  - nghe trên địa chỉ khác máy này mà không có token
  - đăng xuất hay "Đặt lại agent" trên Muse

## Success Criteria

1. Trên bench, `tools\tool-muse\run.cmd` chạy ở `127.0.0.1:8766`. `/health` có token trả `museOk: true`; không có token trả 401.
2. Từ container app, `GET http://host.docker.internal:8766/health` kèm token trả 200 (S1).
3. `PUT /accounts/gmail-1` với cookie `muse-login` xuất từ Camoucat, rồi `/check`, trả `ready` (S2).
4. `POST /jobs` (10 giây, 9:16, 2 ảnh) đi tới `done`. `/video` cho MP4 khoảng 720×1280, dài khoảng 10 giây; `ack` xóa tệp (S3).
5. Nick đang nghỉ vì hết lượt: việc mới trả 409 kèm `limitUntil`; không việc nào chạy trên nick khác.
6. Không còn tệp Dola, MCP, dashboard trong `tools/tool-muse`. Test và ruff của project xanh.

## Open Questions

Không còn. Các câu đã chốt ngày 2026-12-25: sửa và bỏ phần thừa của TOOL-MUSE (câu 1), chạy trên bench Windows, Linux để sau
(câu 5).
