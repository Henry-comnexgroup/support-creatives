# Implementation Plan: proxies (support-creatives)

Spec: `SPEC-proxies.md` (đã duyệt 2026-12-24). Bản đồ: `CAPABILITY-MAP.md` (D15). Chi tiết từng task: `tasks/todo.md`.
Plan cũ: `tasks/archive/`. Trạng thái: **xong**, PR #3.

## Overview

Thêm kho proxy:

- thêm, sửa, xóa; dán cả danh sách để nhập một lần;
- kiểm tra một hoặc nhiều proxy: còn sống không, IP ra, quốc gia, độ trễ;
- cung cấp hàm cho `profiles` và `browser-runtime` dùng sau này.

Làm trong worktree `D:\support-creatives-proxies`, nhánh `feat/proxies`, xếp chồng lên `feat/identity`. PR sẽ có nhánh đích là
`feat/identity`; khi các PR trước merge thì rebase `--onto`.

## Architecture Decisions

- **Kiểm tra proxy làm sớm (Phase 1)** vì là phần rủi ro nhất: `httpx2` là bản fork mới, cần xác nhận cách truyền proxy và
  socks5 chạy được.
- **`checker.check(url, settings, transport=None)` là hàm async thuần:** không đụng database, trả về kết quả (thành công hoặc
  lỗi đã dịch). Trong test, phần mạng được thay bằng proxy tạm thật hoặc bằng `MockTransport`.
- **Proxy tạm thật trong test** (thư viện chuẩn Python, luồng riêng, cổng ngẫu nhiên trên 127.0.0.1):
  - proxy HTTP: chuyển tiếp request dạng URL đầy đủ, có thể đòi tên đăng nhập/mật khẩu để sinh lỗi 407;
  - proxy SOCKS5: có và không có tên đăng nhập;
  - một server tạm trả `{"ip": "..."}` làm `SC_PROXY_CHECK_URL`.

  Chạy được trên Windows và trong container `--network none`.
- **Tra quốc gia:**
  - `geoip.py` mở file `.mmdb` lần đầu cần dùng, theo `SC_GEOIP_DB` hoặc tự tìm trong `~/.cache/camoucore/geoip/mmdb/`;
  - không có file thì trả `None` (máy dev Windows thường không có);
  - test dùng một reader giả.
- **Kiểm tra hàng loạt chạy trong event loop của uvicorn:**
  - `asyncio.create_task` cùng `Semaphore(SC_PROXY_CHECK_CONCURRENCY)`;
  - trạng thái lượt chạy (tổng, đã xong, lỗi) giữ ở `app.state.proxy_check_run`; mỗi lúc chỉ một lượt;
  - ghi database qua `run_in_threadpool`;
  - giao diện hỏi lại tiến độ bằng HTMX (`hx-trigger="every 2s"`) và phát `proxiesChanged` khi xong.

  App chạy một worker nên cách này đủ dùng; nếu sau này chạy nhiều worker thì phải đổi.
- **Route async** chỉ dùng cho phần kiểm tra; các thao tác database trong đó chạy qua `run_in_threadpool` để không chặn
  event loop.
- **Đọc dòng proxy** là hàm thuần `parse_line(line, default_scheme)`. Host nhận IPv4 hoặc tên miền; IPv6 để sau.
- **Chặn xóa proxy đang dùng:** danh sách hàm đếm `register_usage_counter(fn)`. Chưa có `profiles` thì danh sách rỗng, xóa
  luôn được.
- **"Hiện mật khẩu":** `GET /proxies/{id}/password` trả một đoạn HTML nhỏ, `Cache-Control: no-store`, cần `proxies.manage`.
- **Tên sự kiện htmx** dạng camelCase (`proxiesChanged`), không có `:` (bài học từ identity).

## Task List

### Phase 1: Dữ liệu và phần rủi ro

- [x] Task 1: Model `Proxy`, migration `0003_proxies`, quyền, đăng ký module
- [x] Task 2: Đọc dòng proxy theo 4 định dạng
- [x] Task 3: Thư viện mới, tra quốc gia offline, `checker.check()` với proxy HTTP/SOCKS5 tạm trong test
- [x] Task 4: Service: thêm/sửa/xóa, mã hóa mật khẩu, `playwright_proxy`, đếm số profile đang dùng

### Checkpoint 1

- [x] Gate xanh; test Linux xanh (proxy tạm chạy được khi container tắt mạng)

### Phase 2: Màn hình

- [x] Task 5: `/proxies`: bảng, tìm, lọc, phân trang, menu
- [x] Task 6: Panel thêm/sửa, "Hiện mật khẩu", xóa một proxy
- [x] Task 7: Panel nhập hàng loạt
- [x] Task 8: Chọn nhiều dòng để xóa

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%

### Phase 3: Kiểm tra trên giao diện

- [x] Task 9: Nút "Kiểm tra" một dòng, thay dòng đó trong bảng
- [x] Task 10: Kiểm tra hàng loạt chạy nền, thanh tiến độ, chặn lượt thứ hai, "Kiểm tra đã chọn" và "Kiểm tra tất cả"

### Checkpoint 3

- [x] Gate xanh; test Linux xanh

### Phase 4: Hoàn tất

- [x] Task 11: e2e proxies, README, đưa lên bench, chuẩn bị PR

### Checkpoint cuối

- [x] Đủ 8 tiêu chí trong `SPEC-proxies.md` → Success Criteria
- [x] Bạn soát bench rồi mới push và mở PR (PR #3)

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| `httpx2` khác `httpx` ở cách truyền proxy hoặc socks5 | Cao | Task 3 làm sớm, chạy với proxy HTTP và SOCKS5 thật trong test |
| Lượt kiểm tra hàng loạt chạy nền khó test với TestClient | Trung bình | Test hỏi lại tiến độ tới khi xong; thời gian chờ ngắn và có giới hạn; logic giới hạn số proxy chạy cùng lúc test riêng ở mức unit |
| Thao tác database đồng bộ trong route async chặn event loop | Trung bình | Dùng `run_in_threadpool` cho mọi thao tác database trong route async |
| Máy dev không có file GeoIP | Thấp | Không có thì trả `None`; test dùng reader giả; container có file thật |
| Windows hỏi tường lửa khi test mở server tạm | Thấp | Chỉ mở trên 127.0.0.1, cổng 0 (hệ điều hành tự chọn) |
| Không có proxy thật để e2e trường hợp thành công | Thấp | Trường hợp thành công đã có test integration với proxy tạm; e2e kiểm tra trường hợp lỗi |

## Open Questions

Không còn.
