# Implementation Plan: sniffing D25, ghi nội dung WebSocket (support-creatives)

Spec: `SPEC-sniffing.md`, các chỗ có ghi "(D25)": Objective, Ngoài phạm vi, giả định 8–10, Định dạng file mục WebSocket,
Giao diện, Kiến trúc, Testing, Boundaries, Success Criteria 14–21, Open Questions 8–11. Bản đồ: `CAPABILITY-MAP.md` (D25).
Chi tiết task: `tasks/sniffing-d25-todo.md`. Trạng thái: **chờ duyệt**.

Làm trong worktree `C:\Users\ADMIN\orca\workspaces\support-creatives\plankton`, nhánh `vu-diep/analyze-sniffed-jsonl-api`,
tách từ `origin/main` `e3e7c46` (đã fetch: `origin/main` vẫn ở `e3e7c46`). Không có migration, không thêm thư viện, không thêm
biến môi trường, không đổi `compose.yaml`. Task đánh số tiếp sau T1–T8 của `tasks/sniffing-todo.md`, bắt đầu từ 9.

## Overview

Khi đang sniff, mỗi WebSocket mở trong lúc ghi có thêm các dòng `ws_frame` (frame gửi và nhận), `ws_close` và `ws_error`. File
lên `version: 2`, dòng `end` có thêm `ws_frames`. Ô "Sniff" và panel hiện số frame. Nút "Bắt đầu Sniff" gợi ý tải lại trang,
vì WebSocket đã mở trước lúc bấm thì không ghi được. Mục tiêu thật: lần sniff sau trên muse.ai thấy được prompt và câu trả lời.

## Architecture Decisions

- **Phần dựng dòng là hàm thuần trong `entry.py`:** `frame_line(ws_id, direction, payload, at, limit)`, `ws_close_line(ws_id,
  at)`, `ws_error_line(ws_id, at, error)`.
  - Frame chữ (`str`): cắt bằng `_cut` sẵn có, `payload_encoding: "text"`.
  - Frame nhị phân (`bytes`): cắt `raw[:limit]` rồi mới `base64`, `payload_encoding: "base64"`.
  - `payload_size` là số byte gốc (frame chữ tính theo UTF-8).
- **`SniffSession` gắn listener vào từng WebSocket:**
  - `_on_websocket` vẫn ghi dòng `entry` mở kết nối như cũ.
  - Sau đó gắn 4 closure (`framesent`, `framereceived`, `close`, `socketerror`) giữ sẵn `ws_id`. Lưu `(ws, handlers)` vào
    `self._sockets`.
  - Mỗi closure kiểm `self._closing` trước, rồi `put_nowait` qua `_enqueue` sẵn có. Không `await`, không đọc thêm gì từ trình
    duyệt.
  - Listener không gỡ lúc WebSocket đóng, chỉ gỡ ở `_detach` cùng listener của page. Lý do: tránh gỡ listener ngay trong lúc
    pyee đang phát sự kiện `close`.
- **Đếm theo loại dòng:** `_write_loop` hiện tăng `stats.entries` cho mọi dòng.
  - Đổi thành: `entry` thì tăng `entries`, `ws_frame` thì tăng `stats.ws_frames` (trường mới).
  - `ws_close`, `ws_error` không đếm.
  - `FORMAT_VERSION = 2`; dòng `end` thêm `ws_frames`.
- **`FakeWebSocket` trong `tests/unit/sniffing/fakes.py`:** có `url`, `on`, `remove_listener`, `emit`, `listener_count`, giống
  `FakePage`. Test `test_websocket_is_recorded_by_url_on_old_and_new_pages` đang dùng một lớp chỉ có `url`, nên đổi sang
  `FakeWebSocket`.
- **`store.describe` đọc file v2:**
  - `SniffFile.ws_frames: int | None`. `None` khi `meta.version < 2`; panel hiện "—".
  - Có dòng `end` thì lấy `entries` và `ws_frames` ở đó.
  - Thiếu `end` thì đếm theo tiền tố dòng `b'{"type": "entry"'` và `b'{"type": "ws_frame"'`, không parse JSON từng dòng (file
    tới 200 MB). Đếm được như vậy vì bộ ghi dùng `json.dumps` mặc định và `type` luôn là khóa đầu.
  - File v1 thiếu `end` vẫn ra đúng số, vì mọi dòng sau `meta` đều là `entry`.
- **Giao diện chỉ sửa template của sniffing:**
  - `SniffInfo.ws_frames` (service) và `FileRow.ws_frames` (routes).
  - `_cell.html` thêm "· N frame WS" khi N > 0. `_files.html` thêm cột "Frame WS".
  - `_actions.html` nối câu gợi ý vào label của nút "Bắt đầu Sniff". Macro `icon_button` dùng chung một label cho `title` và
    `aria-label`; không sửa macro dùng chung.
  - e2e tìm nút bằng `get_by_role(name=…)` (khớp một phần) nên vẫn chạy. Assert ở `test_routes.py:45` đổi sang kiểm phần đầu
    của label.
- **Test Linux dùng server `websockets`** (có trong image test qua `uvicorn[standard]`).
  - Chạy trong thread riêng trên `127.0.0.1` cổng 0, cùng container `--network none` với server HTTP sẵn có của
    `tests/linux/test_sniffing.py`.
  - Server: echo frame chữ thành `echo:<chữ>`, trả nguyên frame nhị phân, frame `close-me` thì đóng kết nối.

## Dependency Graph

```
Task 9 (file ghi frame: entry + session + fake)
   │
   ├── Task 10 (Camoucat thật, Linux)          ← rủi ro cao nhất, làm ngay sau 9
   │
   ├── Task 11 (panel: store + routes + _files)
   │
   └── Task 12 (ô Sniff + gợi ý F5: service + _cell + _actions)
            │
Task 13 (README) ─── sau 11, 12
            │
Task 14 (bench: merge vào main local, e2e, bạn soát)
```

Task 11 và 12 không phụ thuộc nhau. Làm tuần tự trong một session vì cùng chạm `tests/integration/sniffing`.

## Task List

### Phase A: Ghi được frame
- [x] Task 9: File sniff ghi frame WebSocket (entry, session, fake, unit)
- [x] Task 10: Kiểm với Camoucat thật (test Linux)

### Checkpoint A
- [ ] Gate xanh; test Linux xanh
- [ ] Frame nhị phân ra `bytes` và `framesent`/`framereceived` chạy như spike. Không đúng thì dừng, báo bạn, sửa spec trước

### Phase B: Thấy được trong app
- [x] Task 11: Panel "Các lần sniff" hiện số frame WS (store, routes, `_files.html`)
- [x] Task 12: Ô "Sniff" hiện số frame, nút "Bắt đầu Sniff" gợi ý tải lại trang
- [x] Task 13: README

### Checkpoint B
- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh; mọi thứ đã commit

### Phase C: Bench
- [ ] Task 14: Merge vào `main` local ở bench, dựng lại, e2e sniffing, bạn soát và thử muse.ai

### Checkpoint C
- [ ] Bạn soát trên http://localhost:8000 và thử tiêu chí 21 trên muse.ai. Chưa push, chưa mở PR cho tới khi bạn duyệt

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Juggler của Camoucat đưa frame nhị phân dạng `str` (base64 hay chữ lỗi) thay vì `bytes` | Cao | Task 10 kiểm thẳng `[0,255,1,2]`. Sai thì dừng ở Checkpoint A, báo bạn, đổi spec (ví dụ thêm trường `opcode`) |
| Trang nhiều frame (stream câu trả lời, âm thanh) làm đầy hàng đợi hoặc chậm trang | Trung bình | Listener đồng bộ, chỉ dựng dict. Hàng đợi đầy thì đếm `dropped`. Task 10 có bài tải 500 frame/giây trong 10 giây |
| base64 frame lớn (tới 1 MB) chạy trên vòng lặp của runtime | Thấp | Tới 1 MB thì mất cỡ mili giây. Bài tải ở Task 10 cho thấy có chậm hay không |
| Listener của WebSocket còn sót sau khi dừng | Trung bình | `_detach` gỡ cả listener của WebSocket. Unit test kiểm `listener_count() == 0`; frame phát sau `stop()` không vào file |
| Đếm tiền tố sai nếu sau này đổi cách `json.dumps` | Thấp | Unit test của `store` ghi file bằng chính `SniffSession`, không viết tay chuỗi JSON |
| muse.ai mở WebSocket trong worker, nên vẫn không thấy prompt | Trung bình | Ngoài khả năng của D25 (Firefox không báo). Task 10 ghi kết quả thật cho WebSocket trong worker. Tiêu chí 21 nói rõ cách báo lại |
| Thiếu `var/gate.sh`, `var/commit.sh`, `var/tick.py` trong worktree này | Thấp | Chuẩn bị: chép từ `D:\support-creatives-xpaths-autocode\var`, sửa đường dẫn plan/todo trong `tick.py` và dòng `Co-Authored-By` |

## Open Questions

Không còn. Câu 8–11 của spec đã chốt theo đề xuất.
