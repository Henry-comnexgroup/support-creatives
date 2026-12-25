# Spike T1: sự kiện mạng Playwright trên Camoucat thật

Môi trường: Camoucat 0.5.12 (Firefox), Playwright 1.62.0, headless, persistent context, mở bằng `AsyncNewBrowser` như `launcher.py`.
Chạy trong container `support-creatives:test-runtime` với `--network none` (ổ C: máy host đầy nên không tải được trình duyệt lên host);
server thử là `http.server` + `websockets` 17.4 trong cùng container. Script: `C:\Users\ADMIN\sc-spike\sniff\sniff_spike.py`,
kết quả thô: `sniff\out2.txt`. Mọi cột "quan sát" là giá trị in ra thật.

## Bảng sự kiện thật

| | Câu hỏi | Quan sát |
|---|---|---|
| a | `context.on(request/response/requestfinished/requestfailed)` với tab mới và popup | **Có.** Tab mới (`new_page`): document + `fetch` + `<img>` đều có đủ 3 sự kiện. Popup (`window.open`): document `/popup` và `fetch` trong popup đều có (`frame.url == "/popup"`). `requestfailed` chạy cho cả hủy lẫn lỗi kết nối. |
| b | Service worker | **KHÔNG thấy.** Đăng ký SW thành công (`ready`), SW `fetch('/sw-fetched?x=1')` chạy thật (server nhận request, trang nhận `sw-got:from-sw`) nhưng **không có** request/response nào trên context cho `/sw-fetched`, cả `GET /sw.js` (script SW) cũng không. `context.on("serviceworker")` không bắn; `context.service_workers == []` trước và sau. `request.service_worker` luôn `None`. Dedicated `Worker('/worker.js')`: request tải `worker.js` thấy (rt `script`), nhưng `fetch('/json?from=worker')` **bên trong worker không thấy** (server có nhận). |
| c | `response.body()` | JSON 200: `b'{"ok": true, "n": 1}'` (20 byte). PNG: đủ 70 byte, bắt đầu `\x89PNG`. **302** (response của chính 302): ném `Response.body: Response body is unavailable for redirect responses`. **Bị hủy** (`AbortController.abort()`): `request.response()` trả `None`, `requestfailed` với `failure == "NS_BINDING_ABORTED"`, không có `response`/`requestfinished`. **Cổng đóng** (127.0.0.1:8799): có `request`, rồi `requestfailed` với `failure == "NS_ERROR_CONNECTION_REFUSED"`, `response() == None`, `timing` toàn `-1`/`0`. (Lưu ý: Firefox chặn cổng "xấu" như 9; request tới đó không sinh sự kiện nào, không phải lỗi hook.) |
| d | post_data, header | `fetch` POST JSON: `post_data == '{"a":1,"b":"x"}'`, `post_data_buffer == b'{"a":1,"b":"x"}'`. Form urlencoded: `post_data == 'u=bob&p=pw%20x'` (nguyên văn, chưa giải mã). Nhị phân `[0,255,1,2]`: `post_data` **ném `UnicodeDecodeError`**, `post_data_buffer == b'\x00\xff\x01\x02'` đúng. GET: cả hai `None`. **`request.headers` == `await all_headers()`** (cùng tập khóa, đã chữ thường; `cookie` có ở cả hai; `only_in_all == []`), kể cả header tự đặt `x-custom`. `response.headers` == `all_headers()`; `set-cookie` có ở cả hai, nhiều cookie nối bằng `"\n"` (`"srv=1; Path=/\nsrv2=2; Path=/"`); `headers_array()` tách đúng thành 2 mục. Request tới origin khác có thêm `origin`; ảnh `<img>` không có `cookie` khi chưa đặt cookie. |
| e | websocket | **`context.on("websocket")` đăng ký không lỗi nhưng KHÔNG BAO GIỜ bắn** (Playwright không có sự kiện này ở context). **`page.on("websocket")` bắn** với `ws.url == "ws://127.0.0.1:8766/"`, kèm `framesent` (`"hi"`) và `framereceived` (`"echo:hi"`), `close`. Cần gắn listener cho từng page (`context.on("page")` + `context.pages` hiện có). |
| f | redirect, resource_type, frame, timing | `/redir` (302 → `/json?after=redirect`): request 302 có `redirected_to` = request đích; request đích có `redirected_from` = request 302. Cả hai đều có `request`, `response` (302 và 200) và `requestfinished` riêng. `resource_type`: `document`, `fetch`, `image`, `script` (worker.js) đúng. `request.frame.url`: `/`, `/newtab`, `/popup` đúng cho sub-request. **`request.frame` NÉM `Error`** ("Frame for this navigation request is not available...") với request document đầu tiên của popup lúc phát sự kiện `request` (đã gặp thêm ở lần chạy đầu cho tab đầu: `frame.url == "about:blank"` cho document tab mới). `timing` có sẵn: `startTime` là epoch ms, các mốc khác tương đối (ms), request lỗi/bị hủy toàn `-1` và `startTime 0`. |
| g | thứ tự | Thứ tự điển hình: `request` → `response` → `requestfinished`. **`requestfinished` bắn sau khi body có sẵn**: `await response.body()` trong handler `requestfinished` thành công mọi trường hợp (HTML, JSON, PNG, POST, redirect-đích: đủ byte), chỉ 302 báo lỗi như (c). Các request chạy song song nên sự kiện của các request xen kẽ (ví dụ `requestfinished` của `/redir` đến sau `request` của `/json?after=redirect`). |

## Ảnh hưởng tới spec/thiết kế

1. **Open Question 6 (service worker/worker): xác nhận thiếu.** Request của service worker và của `fetch` trong dedicated worker không qua
   `context.on(...)`; `serviceworker` không bắn trên Firefox. Chốt: đưa vào "Ngoài phạm vi" ở bản cuối, ghi trong UI/README
   rằng sniffing không thấy traffic của service worker/worker (nhiều app dùng SW cache sẽ thiếu request).
2. **WebSocket:** SPEC (T1 acceptance (e)) nghĩ tới `context.on("websocket")`: **không dùng được.** Muốn bắt WS phải `page.on("websocket")` cho từng page
   (kể cả page mở sau, qua `context.on("page")`). Nếu bản đầu không ghi WS thì liệt vào ngoài phạm vi; nếu có thì `SniffSession` phải gắn listener theo page và gỡ khi dừng.
3. **`request.frame` có thể ném** ở request document đầu của page/popup: `entry_from` phải bọc `try/except` (hoặc kiểm `is_navigation_request()`)
   và đừng lấy frame trong hàm đồng bộ của sự kiện mà không bảo vệ, nếu không listener nổ (pyee in lỗi "Error occurred in event listener" và có thể làm mất entry).
4. **`post_data` ném với body nhị phân:** `entry_from` phải dùng `post_data_buffer` rồi tự quyết giải mã (utf-8 thử, không được thì base64), không gọi `post_data` trần.
5. **Header:** `headers` và `all_headers()` giống nhau trên Firefox, nên có thể dùng `request.headers`/`response.headers` đồng bộ trong `entry_from` (test thuần dễ hơn);
   không cần `await all_headers()`. Nhưng `set-cookie` nhiều giá trị bị nối bằng `"\n"` trong dict; muốn giữ từng cookie thì dùng `await headers_array()` (SPEC nói header khóa chữ thường: đúng).
6. **Body:** gọi `response.body()` từ handler `requestfinished` là hợp lệ và đủ (body luôn sẵn lúc đó). Với 302 bắt `Error` → `body_encoding: "unavailable"` đúng như SPEC; request bị hủy/lỗi
   không có response (`request.response()` là `None`): dòng `response: null` + `failure` (chuỗi `NS_BINDING_ABORTED`, `NS_ERROR_CONNECTION_REFUSED`, tên Firefox chứ không phải mã Chromium).
7. **Redirect:** mỗi chặng là một request/response riêng với `redirected_from/redirected_to`; entry theo từng request, dựng chuỗi redirect từ hai thuộc tính này (khớp thiết kế "redirect" trong T2).
8. Thời gian `timing.startTime` là epoch ms; các mốc khác tương đối từ đó (không phải epoch), cần chuẩn hóa nếu ghi `duration`.
9. Ghi chú vận hành: popup lần đầu có độ trễ vài giây ở lần chạy đầu của spike (không liên quan sự kiện), không ảnh hưởng kết luận.
10. Chưa kiểm (ngoài phạm vi spike): HTTPS/CONNECT qua proxy, body lớn/stream, `Content-Encoding` gzip (Playwright giải nén sẵn khi gọi `body()`), request từ iframe cross-origin.
