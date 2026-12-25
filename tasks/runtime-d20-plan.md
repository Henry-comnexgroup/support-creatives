# Implementation Plan: browser-runtime D20 (support-creatives)

Spec: `SPEC-browser-runtime.md` (D20 duyệt 2026-12-25: giả định 10, 13; Giao diện; Hợp đồng cho module khác; Testing;
Success Criteria 9, 12–15; "Quyết định đã chốt D20"). Bản đồ: `CAPABILITY-MAP.md` (D20). Chi tiết task:
`tasks/runtime-d20-todo.md`. Trạng thái: **đã duyệt 2026-12-25**, bạn bảo chạy hết các task.

Plan D20 nằm ở `tasks/runtime-d20-*.md`, không sửa `tasks/runtime-plan.md`/`runtime-todo.md`. Hai file đó còn Task 8–9 do worker
Orca R8/R9 làm trên `feat/browser-runtime`. Tách file thì ghép nhánh không xung đột ở `tasks/*`.

## Overview

Ba thay đổi trên nền browser-runtime đã có:

1. Bấm "Mở" ở `/profiles` thì mặc định có cửa sổ trên màn hình máy này (WSLg). Thiếu màn hình thì báo cách sửa.
2. Nút Mở, Tắt ở thanh chọn nhiều chỉ còn icon, rê chuột mới hiện chữ. Nút ở dòng đã như vậy từ Task 6.
3. Chỗ gắn cho module sau: `submit_on`, `wait_running`, context giả cho test, `docs/browser-modules.md` có module mẫu.

Làm trong worktree `D:\support-creatives-runtime-d20`, nhánh `feat/browser-runtime-d20`, tách từ `feat/browser-runtime`
`d29faa3`. Không có migration, không thêm thư viện, không đổi `compose.yaml`.

**Ghép nhánh:** session `admin-4d` điều phối `feat/browser-runtime`. Xong Task 16 thì nhắn `admin-4d` để ghép vào giữa hai
worker (rebase rồi fast-forward). Không bao giờ sửa file hay commit trong `D:\support-creatives-runtime`: `commit.sh` của
worker dùng `git add -A`.

## Architecture Decisions

- **Kiểm tra màn hình là hàm thuần** `display_problem(environ, socket_dir) -> str | None` trong `options.py`.
  - `camoucat_options` gọi hàm này khi `browser_headed`; có lỗi thì raise `LaunchError` với câu mới.
  - `register(app)` gọi cùng hàm này để ghi cảnh báo lúc khởi động.
  - Màn hình cục bộ (`:0`, `:0.0`, `unix:0`) thì cần socket `X0` trong `/tmp/.X11-unix`. `DISPLAY` dạng `máy:0` thì không
    kiểm tra socket. Test truyền `environ` và `socket_dir` giả, không đụng môi trường thật.
- **Test luôn chạy ngầm:** mặc định mới là `True`, nên mọi chỗ test tự dựng `Settings` đặt rõ `browser_headed=False`
  (`tests/conftest.py::make_settings`, `make_settings` của `test_options.py`, `Settings(...)` trong test Linux). Riêng các test
  của D20 đặt `True` khi cần.
- **`submit_on` chạy trên vòng lặp của runtime:**
  - `submit_on(profile_id, action, timeout)` kiểm tra profile `running` (có khóa `threading.Lock` sẵn có), rồi đưa coroutine
    `_run_action` sang luồng nền qua `_submit`, và trả về `concurrent.futures.Future`.
  - `_run_action` lấy `asyncio.Lock` của profile (tạo lười trong vòng lặp, dict `_action_locks`), chạy
    `action(handle.context)` trong `asyncio.timeout(timeout)`. Thời gian chờ khóa tính vào `timeout`.
  - Task của mỗi `action` nằm trong `_action_tasks[profile_id]`. `submit_close`, `_on_browser_closed` và `_shutdown` hủy các
    task này trước khi đóng `Handle`. Task bị hủy vì đóng thì `Future` nhận `ProfileClosed`; quá giờ thì `TimeoutError`.
  - Lỗi trong `action` thì ghi `logger.exception` với id profile, không ghi tham số, rồi đẩy lỗi về `Future`.
- **`wait_running` hỏi trạng thái** bằng vòng `status()` mỗi 0,2 giây ở phía người gọi (luồng của module gọi), không cần sự
  kiện trong vòng lặp. Đơn giản, đủ cho thời gian mở tính bằng giây.
- **`Handle` thêm thuộc tính `context`.** `ContextHandle` đã có `self.context`. `FakeHandle` nhận `FakeContext`:
  `pages`, `new_page()`, `FakePage.goto(url)`, `title()`, `url`, `locator(selector)` (ghi lại selector). Đủ cho module mẫu và
  test của module sau. Không giả lập DOM.
- **Module mẫu nằm trong `docs/browser-modules.md`.** Test đọc khối ```` ```python ```` có dấu `# sample-module` trong tài
  liệu, `exec` nó, rồi chạy với runtime dùng launcher giả. Tài liệu đổi mà mẫu hỏng thì test đỏ.
- **Nút thanh chọn nhiều dùng `icon_button`** (macro sẵn có, có cả `title` lẫn `aria-label`), giữ `id` `bulk-browser-open`
  và `bulk-browser-close` để test và e2e chọn theo id.

## Dependency Graph

```
Task 11 (mặc định có cửa sổ)        Task 12 (nút icon ở thanh chọn nhiều)
        │                                   │
        └────────── Checkpoint A ───────────┘
                         │
Task 13 (Handle.context + FakeContext + submit_on)
        │
Task 14 (wait_running)
        │
Task 15 (test Linux submit_on) ── Checkpoint B
        │
Task 16 (docs/browser-modules.md + test mẫu + README) ── Checkpoint C
        │
Task 17 (ghép vào feat/browser-runtime qua admin-4d, bench, bạn soát)
```

Task 11 và 12 độc lập nhau. Task 13–15 không phụ thuộc 11–12 nhưng làm sau, để phần bạn nhìn thấy (cửa sổ, nút) xong trước.
Một session làm tuần tự, không cần worker.

## Task List

### Phase A: Thứ bạn nhìn thấy

- [x] Task 11: Mặc định có cửa sổ, kiểm tra màn hình (DISPLAY + socket), cảnh báo lúc khởi động, `.env.example`
- [x] Task 12: Nút Mở/Tắt ở thanh chọn nhiều chỉ có icon; test `title`/`aria-label` cho cả dòng lẫn thanh chọn nhiều

### Checkpoint A

- [ ] Gate xanh.
- [ ] Chưa thay đổi gì trên bench.

### Phase B: Chỗ gắn cho module sau

- [ ] Task 13: `Handle.context`, `FakeContext`/`FakePage`, `submit_on`, `ProfileNotRunning`/`ProfileClosed`
- [ ] Task 14: `wait_running`
- [ ] Task 15: Test Linux: `submit_on` đọc tiêu đề trang tạm bằng Camoucat thật

### Checkpoint B

- [ ] Gate xanh, coverage ≥ 80%.
- [ ] Test Linux xanh trong image test (`--network none`).

### Phase C: Tài liệu

- [ ] Task 16: `docs/browser-modules.md` có module mẫu, test chạy mẫu, mục D20 trong README

### Checkpoint C

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh.
- [ ] Đủ Success Criteria 12–14 của spec. Tiêu chí 9 và 15 kiểm ở Task 17.

### Phase D: Ghép và bench

- [ ] Task 17: Ghép vào `feat/browser-runtime` qua `admin-4d`, thêm ba dòng WSLg vào `.env` của bench, kiểm tay cửa sổ, bạn
  soát

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Đổi mặc định làm hỏng hàng loạt test đang dựng `Settings` không đặt `browser_headed` | Med | Task 11 sửa mọi chỗ dựng `Settings` trong test trước, rồi mới đổi mặc định; chạy cả bộ test |
| Bench chưa có ba dòng WSLg mà đã nhận code D20 thì mọi lần mở báo "Chưa có màn hình" | Med | Task 17 thêm `.env` cùng lúc với lần ghép lên bench; câu báo lỗi chỉ đúng cách sửa |
| e2e của R9 (Task 9) chạy có cửa sổ trên bench sau khi ghép D20 | Low | Cửa sổ hiện vài giây mỗi profile; báo trước cho bạn. e2e chọn nút theo id hoặc `aria-label`, không theo chữ |
| Hủy `action` khi đóng làm `Handle.close` chạy song song với `action` đang dở | Med | Đóng chỉ chạy sau khi task `action` đã hủy xong (`await` có giới hạn thời gian); test với `action` treo |
| Xung đột khi ghép với R8 (`_actions.html`, `routes.py`) và R9 (`README.md`, `.env.example`) | Low | D20 không sửa `_actions.html` và `routes.py`; README chỉ thêm một mục riêng ở cuối; `admin-4d` rebase rồi chạy gate |
| WSLg không chạy (Docker Desktop cập nhật, máy khởi động lại) | Low | Câu báo lỗi hướng dẫn; đặt `SC_BROWSER_HEADED=0` để chạy ngầm tạm |

## Open Questions

Không còn. D20-1, D20-2, D20-3 đã chốt (giữ đề xuất), cùng yêu cầu nút chỉ có icon.
