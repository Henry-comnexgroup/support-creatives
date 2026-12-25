# Spec: sniffing — ghi request/response của trình duyệt profile ra file

Module id: `sniffing` (D21 trong `CAPABILITY-MAP.md`). Phụ thuộc: `browser-runtime`
(qua đó `profiles`).
Trạng thái: **đã duyệt 2026-12-25** (D21), các mặc định câu 1–4 và 6 được giữ.
Sửa đổi **D25** (ghi nội dung WebSocket): **đã duyệt 2026-12-25**, giữ đề xuất câu 8–11. Các chỗ đổi có ghi "(D25)". Plan
`tasks/sniffing-d25-plan.md`, task `tasks/sniffing-d25-todo.md`.

Công cụ này chỉ dùng ở máy local khi phát triển, do chính người dùng xem, nên dữ liệu ghi nguyên văn, không che, không tự dọn.

Quy ước chung theo `SPEC-core.md`; quyền theo `SPEC-identity.md`; trình duyệt do `SPEC-browser-runtime.md` mở. Spec này chỉ ghi
phần riêng của `sniffing`.

## Objective

Trên trang `/profiles`, với một profile **đang chạy trình duyệt**, người dùng bấm **"Bắt đầu Sniff"** trước khi thao tác một tác vụ
trên web, làm tác vụ đó, rồi bấm **"Dừng Sniff"**. Mọi request và response của trình duyệt trong khoảng đó được ghi vào **một file**
để phân tích sau (xem tác vụ gọi API nào, tham số gì, server trả gì).

**Người dùng (có quyền):** bắt đầu/dừng sniff trên profile đang chạy; xem sniff đang chạy (số request đã ghi); tải hoặc xóa file
của các lần sniff trước.

**(D25) Nội dung WebSocket.** Nhiều web app gửi thao tác chính qua WebSocket chứ không qua HTTP. Ví dụ: muse.ai gửi prompt và
nhận câu trả lời qua `wss://gateway.meta.ai`. File sniff `20261225-065231.jsonl` (5 phút, có thao tác trên muse.ai) chỉ có file
JS và `/api/auth/check`, không có prompt nào. Từ D25, mỗi WebSocket **mở trong lúc đang ghi** có thêm các dòng ghi từng frame
gửi và nhận (nội dung, chiều, giờ) và lúc đóng. Nhờ vậy người dùng thấy được trang gửi gì, nhận gì qua WebSocket.

**Ngoài phạm vi v1:**

- sửa, chặn hoặc giả lập request (đây là ghi thụ động, không phải proxy can thiệp); với WebSocket cũng vậy: không sửa, không
  chặn, không chèn frame (D25)
- (D25) frame của WebSocket **đã mở trước khi bấm "Bắt đầu"**: Playwright chỉ báo WebSocket mở sau khi đã gắn listener, không có
  cách bám vào kết nối đang mở. Muốn ghi thì tải lại trang sau khi bấm "Bắt đầu" (gợi ý ngay ở nút, xem Giao diện).
  "Mở trước" tính theo lúc Playwright báo, trễ hơn lúc trang thấy kết nối mở một chút: kết nối mở ngay sát lúc bấm vẫn có thể
  được ghi
- (D25) header bắt tay của WebSocket: Playwright không cho xem, dòng mở kết nối chỉ có URL (`request.headers` rỗng)
- (D25) giải mã giao thức bên trong frame (MQTT, protobuf, socket.io...): file ghi nội dung thô, phân tích là việc của người đọc
- request của service worker và của `fetch` trong worker: Firefox không báo qua context (đã kiểm ở spike T1), nên app dùng service worker để cache sẽ thiếu request trong file. (D25) Riêng WebSocket mở trong dedicated worker thì
  **có** được báo: test Linux với Camoucat 0.5.12 thấy dòng mở kết nối và đủ frame (`test_websocket_of_a_worker`)
- giao diện xem/lọc/phân tích file trong app (v1 chỉ tạo file và cho tải)
- sniff nhiều profile bằng một lần bấm
- giải mã HTTPS bằng proxy MITM: không cần, vì ghi từ bên trong trình duyệt nên đã thấy nội dung đã giải mã

### Giả định

1. Ghi bằng sự kiện Playwright trên `BrowserContext` của profile (`request`, `response`, `requestfinished`, `requestfailed`,
   `websocket` gắn theo từng tab vì Firefox không báo ở context), nên bao mọi tab và popup mở trong lúc đang ghi, không cần proxy và không đổi fingerprint.
2. Chỉ ghi được khi trình duyệt của profile **đang chạy** (trạng thái `running` của browser-runtime). Tắt trình duyệt (hoặc trình
   duyệt chết) khi đang ghi thì tự dừng và chốt file với những gì đã có.
3. Mỗi profile có tối đa một lần sniff đang chạy.
4. Trạng thái "đang sniff" chỉ nằm trong bộ nhớ (như trạng thái trình duyệt, giả định 7 của browser-runtime). App khởi động lại
   thì trình duyệt cũng đã đóng, nên không có sniff đang chạy; file dở dang còn lại trên đĩa vẫn đọc được (xem định dạng).
5. Chỉ ghi các request từ lúc bấm "Bắt đầu" đến lúc bấm "Dừng". Request đã bay lúc bấm "Dừng" thì chờ tối đa 5 giây cho xong,
   quá hạn thì ghi dạng chưa hoàn tất.
6. Nội dung file **chứa dữ liệu nhạy cảm** (cookie, token, `Authorization`, mật khẩu trong body form). v1 ghi nguyên văn, không
   che, vì mục đích là phân tích; bù lại quyền riêng, tải file cần quyền và file không bao giờ vào log (xem Boundaries).
7. Định dạng file là **JSON Lines** (`.jsonl`): crash-safe (ghi từng dòng), không giữ cả phiên trong RAM, đọc được bằng `jq`,
   Python, pandas. Xuất HAR là câu hỏi mở (Câu hỏi 2).
8. (D25) Frame WebSocket lấy từ sự kiện `framesent`, `framereceived`, `close`, `socketerror` của đối tượng `WebSocket` mà
   `page.on("websocket")` đưa ra. Spike T1 (e) đã thấy `framesent`/`framereceived`/`close` chạy trên Camoucat. Frame nhị phân
   chưa kiểm; test Linux kiểm.
9. (D25) Chỉ ghi frame từ lúc bấm "Bắt đầu" đến lúc bấm "Dừng". Không chờ thêm như với request đang bay (giả định 5): frame đến sau
   lúc bấm "Dừng" thì bỏ. WebSocket còn mở lúc dừng thì không có dòng đóng.
10. (D25) Mỗi frame là một dòng trong file, đi qua cùng hàng đợi và cùng giới hạn với entry (`SC_SNIFF_QUEUE_MAX`,
    `SC_SNIFF_MAX_FILE_MB`). Nội dung một frame cắt ở `SC_SNIFF_MAX_BODY_KB` (Câu hỏi 10). Không thêm biến môi trường mới.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `sniffing.run` | Bắt đầu/dừng sniff, xem trạng thái | `admin` |
| `sniffing.download` | Tải và xóa file sniff | `admin` |

Khác với `browser.run`, **không cấp mặc định cho `member`** vì file chứa token và cookie của tài khoản (Câu hỏi 3).

## Dữ liệu

Không có bảng mới, không migration. File nằm ở:

```
{SC_DATA_DIR}/sniffs/{profile_id}/{YYYYmmdd-HHMMSS}.jsonl
```

Danh sách file của một profile = liệt kê thư mục (tên file chứa giờ bắt đầu; dòng đầu của file chứa phần còn lại).
Xóa profile thì xóa luôn thư mục `sniffs/{profile_id}` (qua guard xóa của profiles, giống thư mục dữ liệu trình duyệt).

### Định dạng file

Dòng 1 là `meta`, các dòng sau là một entry mỗi request, dòng cuối là `end` (không có nếu app chết giữa chừng).

```jsonl
{"type":"meta","version":1,"profile_id":12,"profile_name":"shop-a","started_at":"2026-12-25T10:00:00Z","started_by":"admin@x.local","options":{"max_body_bytes":1048576}}
{"type":"entry","id":1,"started_at":"2026-12-25T10:00:01.120Z","duration_ms":182,"method":"POST","url":"https://x.com/api/login","resource_type":"fetch","frame_url":"https://x.com/","request":{"headers":{"content-type":"application/json"},"post_data":"{\"u\":\"a\"}","post_data_truncated":false},"response":{"status":200,"status_text":"OK","headers":{"set-cookie":"..."},"mime":"application/json","body":"{\"ok\":true}","body_encoding":"text","body_size":11,"body_truncated":false},"redirected_from":null,"failure":null}
{"type":"end","stopped_at":"2026-12-25T10:00:40Z","reason":"user","entries":57,"dropped":0}
```

- Body dạng chữ (JSON, HTML, form, text, XML, JS, CSS) ghi nguyên văn (`body_encoding: "text"`). Body nhị phân (ảnh, font,
  video, zip) **không ghi nội dung**, chỉ ghi `mime` và `body_size`, `body_encoding: "omitted"`. Body chữ lớn hơn `max_body_bytes`
  thì cắt và đặt `body_truncated: true`.
- Request lỗi (DNS, bị chặn, hủy) có `response: null` và `failure: "<lý do>"`.
- Redirect: mỗi bước là một entry riêng; entry sau có `redirected_from` trỏ `id` entry trước. Response 3xx không có body.
- Thứ tự dòng theo lúc **hoàn tất**, mỗi entry có `started_at` để sắp lại theo lúc bắt đầu.

#### WebSocket (D25, file `version: 2`)

`meta.version` lên `2`. Thêm ba loại dòng; các dòng cũ giữ nguyên:

```jsonl
{"type":"entry","id":9,"started_at":"2026-12-25T10:00:02.000Z","duration_ms":null,"method":"GET","url":"wss://gw.x.com/ws?v=1","resource_type":"websocket","frame_url":null,"request":{"headers":{},"post_data":null,"post_data_truncated":false,"post_data_size":null},"response":null,"redirected_from":null,"failure":null}
{"type":"ws_frame","ws_id":9,"at":"2026-12-25T10:00:02.010Z","direction":"sent","payload":"{\"method\":\"chat.send\",\"params\":{\"text\":\"hi\"}}","payload_encoding":"text","payload_size":45,"payload_truncated":false}
{"type":"ws_frame","ws_id":9,"at":"2026-12-25T10:00:02.480Z","direction":"received","payload":"AP8BAg==","payload_encoding":"base64","payload_size":4,"payload_truncated":false}
{"type":"ws_error","ws_id":9,"at":"2026-12-25T10:00:29.900Z","error":"<lý do Playwright báo>"}
{"type":"ws_close","ws_id":9,"at":"2026-12-25T10:00:30.000Z"}
{"type":"end","stopped_at":"2026-12-25T10:00:40Z","reason":"user","entries":57,"ws_frames":2,"dropped":0}
```

- Dòng mở kết nối vẫn là `entry` với `resource_type: "websocket"` như v1. `ws_id` của các dòng sau trỏ về `id` của dòng này.
- `direction`: `"sent"` (trang gửi đi) hoặc `"received"` (server gửi về).
- Frame chữ (Playwright đưa `str`): `payload_encoding: "text"`, nội dung nguyên văn. Frame nhị phân (Playwright đưa `bytes`):
  `payload_encoding: "base64"` (Câu hỏi 8). `payload_size` là số byte gốc (frame chữ tính theo UTF-8). Frame lớn hơn
  `max_body_bytes` thì cắt phần gốc ở `max_body_bytes` byte (frame nhị phân cắt rồi mới mã base64), đặt `payload_truncated: true`.
- `ws_error` khi Playwright báo `socketerror`; `ws_close` khi kết nối đóng.
- Dòng `ws_frame` của cùng một `ws_id` theo đúng thứ tự trình duyệt báo và luôn nằm sau dòng `entry` mở kết nối đó. Dòng của các
  request HTTP có thể chen vào giữa. Mỗi dòng có `at` để sắp lại.
- Dòng `end`: `entries` đếm dòng `entry` (như v1), `ws_frames` đếm dòng `ws_frame`. `dropped` đếm mọi dòng bị bỏ vì hàng đợi
  đầy, kể cả frame.
- File thiếu dòng `end` (app chết giữa chừng): số request và số frame đếm theo `type` của từng dòng, không đếm tổng số dòng.
- File `version: 1` cũ vẫn liệt kê, tải và xóa được như trước (không có `ws_frames` thì coi là 0).

## Giao diện (gắn vào `/profiles`)

Qua `register_row_extension` của profiles, cùng cách browser-runtime đã làm:

- **Nút ở mỗi dòng** (`sniffing.run`), chỉ hiện khi trình duyệt của dòng đó đang chạy:
  - "Bắt đầu Sniff" (icon `circle-dot`) khi chưa ghi. (D25) Chữ hiện khi rê chuột thêm: "WebSocket đã mở trước khi bấm sẽ
    không ghi được, bấm xong hãy tải lại trang (F5)." (Câu hỏi 9)
  - "Dừng Sniff" (icon `square`, màu đỏ) khi đang ghi
- **Cột "Sniff"** (cột riêng sau "Trình duyệt"): "● Đang ghi" kèm "57 request · 1,2 MB", cập nhật mỗi 2 giây và khi trình
  duyệt đổi trạng thái (sự kiện `browserChanged`); dừng xong hiện "Đã lưu" kèm tên file. (D25) Có frame WebSocket thì thêm
  "· 340 frame WS" ("57 request · 340 frame WS · 1,2 MB"); chưa có frame nào thì không hiện phần này.
- **Panel "Các lần sniff"** (icon `file-down`, mở bằng panel bên hiện có): liệt kê file của profile: giờ bắt đầu, thời lượng, số
  request, (D25) số frame WS (file v1 hiện "—"), dung lượng, người bắt đầu, nút Tải, nút Xóa từng file, và nút **"Xóa tất cả"** (xóa hết file của profile, có hộp xác nhận). Chỉ cần `sniffing.download`.
- **Thanh chọn nhiều:** thêm "N đang sniff" (chỉ thấy khi có quyền `profiles.manage`, như cả thanh).
- Tắt trình duyệt khi đang sniff: hộp xác nhận "Đang sniff, tắt sẽ dừng và lưu file". Có thì tắt, không thì giữ nguyên.

Route của module:

- `POST /sniff/{profile_id}/start`, `POST /sniff/{profile_id}/stop`
- `GET /sniff/{profile_id}/cell`: phần dòng để hỏi lại (số request, dung lượng)
- `GET /sniff/{profile_id}/files`: panel danh sách file
- `GET /sniff/{profile_id}/files/{name}`: tải file (`Content-Disposition: attachment`, `Cache-Control: no-store`)
- `POST /sniff/{profile_id}/files/{name}/delete`
- `POST /sniff/{profile_id}/files/delete-all`

`name` chỉ nhận đúng dạng `\d{8}-\d{6}\.jsonl` và luôn ghép với thư mục của profile (chống đi ra ngoài thư mục, xem Boundaries).

## Kiến trúc

- **Móc vào trình duyệt đang chạy bằng hook D20** (`BrowserRuntime.submit_on(profile_id, action)`): `action(context)` chạy
  trên vòng lặp của runtime, gắn các listener rồi trả về. Sniffing nghe sự kiện `close` của chính context để chốt file khi
  trình duyệt đóng (người dùng tắt, cửa sổ đóng, app tắt). Sniffing không đụng `Handle` hay sửa `runtime.py`.
- **Chạy trên vòng lặp asyncio của runtime** (luồng riêng đã có). Bộ nghe sự kiện chỉ đẩy việc vào hàng đợi; một task ghi
  file tuần tự đọc hàng đợi, nên request nhiều không làm chậm trang. Hàng đợi đầy (`SC_SNIFF_QUEUE_MAX`) thì bỏ entry mới và đếm
  vào `dropped` ở dòng `end`, không làm trình duyệt đứng.
- **Lấy body:** `response.body()` chạy trong task riêng cho từng response, bọc `try/except` (redirect, response bị hủy, trang đóng
  thì không có body: ghi `body_encoding: "unavailable"`). Chỉ gọi khi `mime` thuộc nhóm chữ và `Content-Length` (nếu có) không vượt
  `max_body_bytes` quá nhiều.
- **`SniffSession`** (một đối tượng cho mỗi lần ghi): giữ file mở, bộ đếm, danh sách listener để gỡ. `stop()` gỡ listener, chờ
  request đang bay tối đa 5 giây, ghi dòng `end`, đóng file.
- **Hàm thuần `entry_from(request, response)`** dựng dict của một entry từ các thuộc tính Playwright, để test không cần
  trình duyệt. Bộ ghi file nhận dict, không biết Playwright.
- **(D25) Frame WebSocket:** `_on_websocket` (đang gắn theo từng page) ghi dòng mở kết nối như cũ, rồi gắn thêm 4 listener
  (`framesent`, `framereceived`, `close`, `socketerror`) vào chính đối tượng `WebSocket` đó và giữ nó trong danh sách để gỡ.
  Listener đồng bộ, chỉ dựng dict bằng hàm thuần `frame_line(ws_id, direction, payload, at, limit)` (và `ws_close_line`,
  `ws_error_line`) trong `entry.py`, rồi `put_nowait` vào hàng đợi chung. Không `await`, không đọc gì thêm từ trình duyệt.
  `stop()` đặt cờ đóng trước (frame đến sau đó bị bỏ), rồi gỡ listener khỏi mọi WebSocket cùng lúc gỡ listener của page.
  Chỉ nghe sự kiện: không dùng `page.route_web_socket` (nó chen vào giữa kết nối).

## Tech Stack bổ sung

Không thêm thư viện (stdlib `json`, `asyncio`, `pathlib`; Playwright có sẵn qua Camoucat). (D25) Thêm stdlib `base64`. Server
WebSocket cho test Linux dùng `websockets`, đã có sẵn trong `uv.lock` (đi kèm `uvicorn[standard]`), không thêm dependency.

**Biến môi trường mới:**

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_SNIFF_MAX_BODY_KB` | `1024` | Body chữ lớn hơn thì cắt |
| `SC_SNIFF_MAX_FILE_MB` | `200` | File vượt mức này thì tự dừng, `reason: "size"` |
| `SC_SNIFF_QUEUE_MAX` | `2000` | Số entry chờ ghi tối đa |

## Commands

```
Gate (host):  bash var/gate.sh        # ruff check + ruff format --check + pytest --cov
Unit:         uv run pytest tests/unit/sniffing -q -p no:cacheprovider
Integration:  uv run pytest tests/integration/sniffing -q -p no:cacheprovider
Linux image:  (như browser-runtime: container test không publish port, Camoucat thật)
e2e (bench):  uv run pytest e2e/test_sniffing.py -q    # chỉ khi xong cả ticket, sau khi merge vào main cục bộ
```

## Project Structure

```
app/modules/sniffing/
  __init__.py       → register(app): route, quyền, gắn vào bảng profile, xóa thư mục khi xóa profile
  permissions.py    → sniffing.run, sniffing.download
  entry.py          → entry_from(request, response) và quy tắc body (hàm thuần)
  session.py        → SniffSession: listener, hàng đợi, ghi JSONL, stop
  store.py          → đường dẫn, liệt kê/đọc meta/xóa file, kiểm tra tên file
  service.py        → start/stop/status theo profile_id, dùng hook của browser-runtime
  routes.py
  templates/sniffing/   → nút, dòng trạng thái, panel danh sách file
tests/unit/sniffing/, tests/integration/sniffing/, tests/linux/test_sniffing.py
e2e/test_sniffing.py
```

Sửa ở chỗ khác (chỉ thêm):

- `browser_runtime/runtime.py`: hook gắn/gỡ theo profile (hoặc dùng hook D20)
- `.env.example`, `README.md`: biến mới và cách dùng
- `CAPABILITY-MAP.md`: thêm module `sniffing` và quyết định mới
- (D25) `README.md`: định dạng `version: 2`, giới hạn "WebSocket mở trước khi bấm Bắt đầu không ghi được, hãy tải lại trang";
  `CAPABILITY-MAP.md`: dòng D25 và trạng thái spec. Code D25 chỉ đụng `entry.py`, `session.py`, `store.py`, template của
  sniffing, không đụng module khác.

## Code Style

Theo repo (ruff, Python 3.12, type hints, tên hàm/biến tiếng Anh, chuỗi hiển thị tiếng Việt):

```python
def body_policy(mime: str, size: int | None, limit: int) -> str:
    """'text' | 'omitted' | 'skip-fetch': whether to read the body and how to store it."""
    if not is_textual(mime):
        return "omitted"
    if size is not None and size > limit * 4:
        return "skip-fetch"
    return "text"


def frame_line(ws_id: int, direction: str, payload: str | bytes, at: datetime, limit: int) -> dict:
    """One `ws_frame` line (D25): text frames kept as text, binary ones as base64, both cut at `limit` bytes."""
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    cut = raw[:limit]
    if isinstance(payload, str):
        body, encoding = cut.decode("utf-8", errors="ignore"), "text"
    else:
        body, encoding = base64.b64encode(cut).decode("ascii"), "base64"
    return {
        "type": "ws_frame",
        "ws_id": ws_id,
        "at": iso(at),
        "direction": direction,
        "payload": body,
        "payload_encoding": encoding,
        "payload_size": len(raw),
        "payload_truncated": len(raw) > limit,
    }
```

## Testing Strategy

- **Unit:**
  - `entry_from` với request/response giả: method, header (khóa chữ thường), `post_data`, redirect, request lỗi (`response: null`)
  - `body_policy`: JSON/HTML/form → text; image/font/video → omitted; vượt giới hạn → cắt, `body_truncated`
  - `store`: tên file hợp lệ/không hợp lệ (`../x`, `a.jsonl`, tên Windows), liệt kê, đọc meta khi thiếu dòng `end`
  - `SniffSession` với hàng đợi giả: đầy thì đếm `dropped`; quá `SC_SNIFF_MAX_FILE_MB` thì tự dừng
- **Integration** (launcher giả có `context` giả phát sự kiện): start → ghi → stop ra file đúng định dạng; start lần hai khi đang
  ghi bị từ chối; start khi trình duyệt chưa chạy bị từ chối; tắt trình duyệt khi đang ghi thì file có dòng `end` với
  `reason: "browser-closed"`; quyền (không có `sniffing.run` thì không thấy nút, route 403; không có `sniffing.download` thì không
  tải được); tải/xóa file; xóa profile xóa thư mục `sniffs`; `name` độc hại bị 404.
- **Linux** (image test, Camoucat thật, `--network none`, server tạm trong `tests/support`): mở profile, bắt đầu sniff, trang gọi
  `fetch` POST JSON, tải ảnh, tạo redirect 302, một request tới cổng đóng; dừng; file có đủ entry, body JSON đúng, ảnh `omitted`,
  redirect nối bằng `redirected_from`, request lỗi có `failure`. Một popup (`window.open`) cũng được ghi.
- **e2e trên bench:** tạo profile, "Mở", "Bắt đầu Sniff", bấm vào trang thử của e2e, "Dừng Sniff", tải file, kiểm entry có URL của
  trang thử; tự dọn dữ liệu.
- **(D25) Unit:**
  - `frame_line`: `str` → `text`; `bytes` → `base64` giải ra đúng byte gốc; frame dài hơn giới hạn → cắt, `payload_truncated`,
    `payload_size` là kích thước gốc; frame chữ có ký tự nhiều byte bị cắt giữa ký tự vẫn ra UTF-8 hợp lệ; `ws_close_line`,
    `ws_error_line`
  - `SniffSession` với page và WebSocket giả (như `test_websocket_is_recorded_by_url_on_old_and_new_pages`): phát
    `framesent`/`framereceived`/`socketerror`/`close` → các dòng đúng `ws_id` và thứ tự; frame phát sau `stop()` không vào file
    và listener đã gỡ khỏi WebSocket; hàng đợi đầy thì frame được đếm vào `dropped`; `end.ws_frames` đúng
  - `store.describe`: file v2 thiếu `end` đếm request và frame theo `type`; file v1 vẫn đọc đúng
- **(D25) Integration:** ô "Sniff" hiện "· N frame WS" khi N > 0 và không hiện khi N = 0; panel hiện số frame (file v1 hiện "—");
  nút "Bắt đầu Sniff" có chữ gợi ý tải lại trang.
- **(D25) Linux** (Camoucat thật, server `websockets` trên 127.0.0.1 cùng container): trang mở WebSocket **sau** "Bắt đầu", gửi
  chữ `hi`, nhận `echo:hi`, gửi nhị phân `[0,255,1,2]`, nhận lại đúng 4 byte, gửi một frame lớn hơn giới hạn, đóng → file có đủ
  dòng như mục WebSocket ở Định dạng file. WebSocket mở **trước** "Bắt đầu" không có frame nào trong file. WebSocket trong popup
  được ghi. Ghi lại kết quả thật cho WebSocket mở trong dedicated worker (không bắt buộc thấy).
- **(D25) e2e trên bench:** e2e không điều khiển được trang trong trình duyệt của bench (xem `e2e/test_sniffing.py`), nên không có
  e2e riêng cho frame. e2e cũ phải vẫn xanh với file `version: 2`.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - kiểm quyền ở mọi route; tên file qua regex rồi mới ghép đường dẫn, sau đó kiểm đường dẫn cuối vẫn nằm trong
    `sniffs/{profile_id}`
  - gỡ listener và đóng file trong mọi đường dừng (người dùng, tắt trình duyệt, tự dừng vì quá dung lượng, app tắt)
  - tải file với `Content-Disposition: attachment`, `no-store`
- **Hỏi trước:**
  - thêm bảng/migration (nếu muốn danh sách có lọc, tìm kiếm)
  - xuất HAR
  - thêm thư viện, thêm cổng, service hay file compose
  - (D25) thêm biến môi trường riêng cho frame, hay công tắc bật/tắt ghi WebSocket
- **Không bao giờ:**
  - ghi nội dung request/response vào log của app, vào thông báo lỗi hay vào toast (chỉ ghi số lượng và tên file)
  - sửa, chặn hoặc chèn request của trang; (D25) sửa, chặn hoặc chèn frame WebSocket, dùng `route_web_socket`, hay tự tải lại
    trang thay người dùng (trừ khi Câu hỏi 9 chọn khác)
  - (D25) ghi nội dung frame vào log, thông báo lỗi hay toast (giống body request)
  - giữ cả phiên trong RAM
  - cho `member` mặc định dùng (Câu hỏi 3)
  - cho tải file qua đường dẫn do client chọn tự do

## Success Criteria

1. Profile đang chạy: bấm "Bắt đầu Sniff" thì dòng hiện "● Đang ghi" trong 2 giây; số request tăng khi thao tác trên web.
2. Bấm "Dừng Sniff": file `.jsonl` xuất hiện trong panel, dòng đầu là `meta`, dòng cuối là `end` với `reason: "user"`, số entry
   khớp bộ đếm đã hiện.
3. Trang làm một `fetch` POST JSON: entry có đúng `method`, `url`, header request, `post_data`, `status`, header response và body
   JSON trả về.
4. Ảnh/font/video: có entry với `mime`, `body_size`, không có nội dung. Body chữ quá `SC_SNIFF_MAX_BODY_KB` bị cắt, `body_truncated: true`.
5. Redirect 302 sinh hai entry nối nhau bằng `redirected_from`; request lỗi có `failure` và `response: null`.
6. Tab mới và popup mở trong lúc ghi cũng được ghi; request trước "Bắt đầu" và sau "Dừng" không có trong file.
7. Bấm "Bắt đầu" khi đang ghi, hoặc khi trình duyệt chưa chạy: bị từ chối với lý do rõ.
8. Tắt trình duyệt khi đang ghi: file được chốt, `end.reason = "browser-closed"`, không mất entry đã ghi.
9. Ghi hơn 20 request/giây trong một phút: trang không bị chậm rõ rệt, `dropped` = 0 ở mức tải thường; hàng đợi đầy thì `dropped`
   được đếm và trình duyệt không đứng.
10. Người không có `sniffing.run` không thấy nút và bị 403; không có `sniffing.download` thì không tải được file.
11. Tên file ngoài định dạng, hoặc của profile khác, bị 404; không đi ra ngoài thư mục `sniffs/{profile_id}`.
12. Xóa profile thì thư mục sniff của nó biến mất.
13. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e xanh trên bench.

**D25 (nội dung WebSocket):**

14. Trang mở WebSocket sau khi bấm "Bắt đầu", gửi `hi` và nhận `echo:hi`: file có dòng `entry` `websocket`, sau đó hai dòng
    `ws_frame` (`sent` `hi`, `received` `echo:hi`) với `ws_id` bằng `id` của entry; đóng kết nối thì có `ws_close`.
15. Frame nhị phân `[0,255,1,2]`: `payload_encoding: "base64"`, giải ra đúng 4 byte đó, `payload_size: 4`.
16. Frame lớn hơn `SC_SNIFF_MAX_BODY_KB`: bị cắt, `payload_truncated: true`, `payload_size` là kích thước gốc.
17. Frame đến sau khi bấm "Dừng" không có trong file. WebSocket mở trước khi bấm "Bắt đầu" không có frame nào trong file, và giới
    hạn này được nói ở chữ gợi ý của nút và trong README.
18. WebSocket của tab mới và popup mở trong lúc ghi cũng có frame.
19. Dòng `end` có `ws_frames` khớp số dòng `ws_frame`. Ô "Sniff" hiện "· N frame WS" khi N > 0. Panel hiện số frame; file v1
    hiện "—" và vẫn tải, xóa được.
20. Trang gửi 500 frame/giây trong 10 giây: trang không chậm rõ rệt; hàng đợi đầy thì `dropped` được đếm và trình duyệt không đứng.
21. Kiểm tay trên muse.ai (mục tiêu thật của D25, bạn làm trên bench sau khi merge): "Bắt đầu Sniff", F5, gửi một prompt ngắn,
    chờ trả lời xong, "Dừng Sniff". File phải có frame `sent` chứa prompt (dạng chữ, hoặc base64 nếu trang gửi nhị phân) và các
    frame `received` chứa câu trả lời. Nếu không thấy thì báo rõ lý do (ví dụ WebSocket nằm trong worker); không coi là lỗi của D25
    khi test Linux đã xanh.

## Open Questions

1. **Hook vào trình duyệt đang chạy:** dùng chung hook D20 (đang chờ duyệt) hay thêm hàm `attach` riêng cho sniffing? Đề xuất:
   dùng chung D20, làm sniffing sau khi D20 vào. Nếu D20 bị bỏ, thêm `attach` nhỏ như mô tả ở Kiến trúc.
2. **Định dạng file:** JSONL (đề xuất) hay HAR 1.2 (mở được trong DevTools, Charles, các công cụ phân tích HAR, nhưng phải giữ
   cả phiên trong RAM hoặc dựng lại lúc dừng)? Có thể làm JSONL trước, thêm "Tải dạng HAR" sau.
3. **Quyền mặc định:** đề xuất chỉ `admin` vì file chứa token/cookie. Có cho `member` không?
4. **Phạm vi ghi:** "tất cả request" gồm cả ảnh/CSS/font (đề xuất, body nhị phân chỉ ghi kích thước). Muốn thêm công tắc "chỉ
   XHR/fetch/document" để file gọn không?
5. **Che dữ liệu nhạy cảm: ĐÃ CHỐT, không che.** Chỉ dùng local khi phát triển, dữ liệu của chính người dùng; ghi nguyên văn.
6. **Service worker/worker: ĐÃ CHỐT (spike T1), ngoài phạm vi.** Firefox không bắn sự kiện nào cho chúng; README ghi rõ giới hạn này.
7. **Giữ file: ĐÃ CHỐT, không tự dọn.** Người dùng bấm xóa (từng file hoặc "Xóa tất cả") thì xóa hết, không đặt số ngày.

**D25: ĐÃ CHỐT 2026-12-25 theo đề xuất** (base64; chỉ gợi ý F5; dùng chung `SC_SNIFF_MAX_BODY_KB`; không có công tắc):

8. **Frame nhị phân:** đề xuất ghi nội dung dạng base64 (cắt ở `SC_SNIFF_MAX_BODY_KB`). Lý do: frame nhị phân thường là chính giao
   thức của app (protobuf, MQTT), chỉ ghi kích thước thì không phân tích được gì. Giá phải trả: file lớn hơn khi trang truyền âm
   thanh hay video qua WebSocket (muse.ai có WebSocket nhận giọng nói `wss://shortwave.meta.ai/...`). Khi đó file chạm
   `SC_SNIFF_MAX_FILE_MB` thì tự dừng như v1. Cách khác: chỉ ghi `payload_size`, giống ảnh/video trong HTTP.
9. **WebSocket đã mở trước "Bắt đầu":** đề xuất chỉ gợi ý bằng chữ ở nút và README, người dùng tự F5. Cách khác: thêm nút "Bắt đầu
   Sniff và tải lại trang" để app tự tải lại tab đang mở sau khi gắn listener. Cách này tiện hơn nhưng app phải tự điều hướng
   trang (đổi nguyên tắc chỉ nghe) và người dùng mất chữ đang gõ dở.
10. **Giới hạn một frame:** đề xuất dùng chung `SC_SNIFF_MAX_BODY_KB` (1 MB). Cách khác: biến riêng `SC_SNIFF_MAX_FRAME_KB`.
11. **Công tắc ghi WebSocket:** đề xuất luôn ghi, không có công tắc. Frame thường nhỏ, và giới hạn dung lượng file đã chặn trường
    hợp xấu.
