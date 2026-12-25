# Spec: sniffing — ghi request/response của trình duyệt profile ra file

Module id: `sniffing` (module mới, chưa có trong `CAPABILITY-MAP.md`; thêm khi spec được duyệt). Phụ thuộc: `browser-runtime`
(qua đó `profiles`).
Trạng thái: **bản nháp, chờ duyệt** (đã chốt câu 5 và 7 ngày 2026-12-25).

Công cụ này chỉ dùng ở máy local khi phát triển, do chính người dùng xem, nên dữ liệu ghi nguyên văn, không che, không tự dọn.

Quy ước chung theo `SPEC-core.md`; quyền theo `SPEC-identity.md`; trình duyệt do `SPEC-browser-runtime.md` mở. Spec này chỉ ghi
phần riêng của `sniffing`.

## Objective

Trên trang `/profiles`, với một profile **đang chạy trình duyệt**, người dùng bấm **"Bắt đầu Sniff"** trước khi thao tác một tác vụ
trên web, làm tác vụ đó, rồi bấm **"Dừng Sniff"**. Mọi request và response của trình duyệt trong khoảng đó được ghi vào **một file**
để phân tích sau (xem tác vụ gọi API nào, tham số gì, server trả gì).

**Người dùng (có quyền):** bắt đầu/dừng sniff trên profile đang chạy; xem sniff đang chạy (số request đã ghi); tải hoặc xóa file
của các lần sniff trước.

**Ngoài phạm vi v1:**

- sửa, chặn hoặc giả lập request (đây là ghi thụ động, không phải proxy can thiệp)
- nội dung từng frame WebSocket (v1 chỉ ghi việc mở kết nối WebSocket: URL và header)
- request của service worker và của `fetch` trong worker: Firefox không báo qua context (đã kiểm ở spike T1), nên app dùng service worker để cache sẽ thiếu request trong file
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

## Giao diện (gắn vào `/profiles`)

Qua `register_row_extension` của profiles, cùng cách browser-runtime đã làm:

- **Nút ở mỗi dòng** (`sniffing.run`), chỉ hiện khi trình duyệt của dòng đó đang chạy:
  - "Bắt đầu Sniff" (icon `circle-dot`) khi chưa ghi
  - "Dừng Sniff" (icon `square`, màu đỏ) khi đang ghi
- **Ô trạng thái:** thêm dòng phụ ở cột "Trình duyệt": "● Đang ghi · 57 request · 1,2 MB" (cập nhật mỗi 2 giây bằng cơ chế hỏi lại
  sẵn có của dòng). Dừng xong hiện "Đã lưu `20261225-100000.jsonl`" kèm nút tải (nếu có `sniffing.download`).
- **Panel "Các lần sniff"** (icon `file-down`, mở bằng panel bên hiện có): liệt kê file của profile: giờ bắt đầu, thời lượng, số
  request, dung lượng, người bắt đầu, nút Tải, nút Xóa từng file, và nút **"Xóa tất cả"** (xóa hết file của profile, có hộp xác nhận). Chỉ cần `sniffing.download`.
- **Tiêu đề trang:** thêm "N đang sniff" khi N > 0.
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

- **Móc vào trình duyệt đang chạy qua một cửa hẹp trong browser-runtime.** Sniffing cần `BrowserContext` của profile, mà
  `Handle` hiện chỉ có `close/screenshot/on_closed/current_page_info`. Đề xuất thêm vào `BrowserRuntime`:
  `async attach(profile_id, hook)` với `hook` là hàm nhận `context` và trả hàm `detach`; runtime gọi `detach` khi trình duyệt
  đóng. Đây cũng chính là "module hook" D20 đang chờ duyệt, nên **sniffing dùng đúng hook của D20 nếu D20 được duyệt**, và chỉ thêm
  hàm riêng nếu D20 bị bỏ (Câu hỏi 1). Sniffing không đụng `Handle` hay Playwright trực tiếp ngoài hook đó.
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

## Tech Stack bổ sung

Không thêm thư viện (stdlib `json`, `asyncio`, `pathlib`; Playwright có sẵn qua Camoucat).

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
- **Không bao giờ:**
  - ghi nội dung request/response vào log của app, vào thông báo lỗi hay vào toast (chỉ ghi số lượng và tên file)
  - sửa, chặn hoặc chèn request của trang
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
