# Todo: sniffing

Plan: `tasks/sniffing-plan.md`. Spec: `SPEC-sniffing.md`. Gate: `bash var/gate.sh`.

- [x] **T1: Spike Camoucat — sự kiện thật** (S, ngoài repo: `C:\Users\ADMIN\sc-spike`)
  - Acceptance: báo cáo ngắn nói với Camoucat thật: (a) `context.on("request"/"response"/"requestfinished"/"requestfailed")`
    thấy tab mới và popup; (b) có thấy request của service worker không; (c) `response.body()` với JSON, ảnh, 302, request bị hủy
    cho kết quả gì; (d) `request.post_data` với JSON và form; (e) `context.on("websocket")` có chạy không.
  - Verify: chạy script spike với server tạm cục bộ, ghi kết quả vào `tasks/sniffing-spike.md`
  - Files: `tasks/sniffing-spike.md` (và script ngoài repo)

- [x] **T2: Phần thuần — `entry.py` và `store.py`** (M)
  - Acceptance: `entry_from` dựng đúng entry (header khóa chữ thường, `post_data`, redirect, lỗi `response: null`);
    `body_policy` (text/omitted/skip-fetch, cắt theo `max_body_bytes`); `store` kiểm tên file bằng regex `\d{8}-\d{6}\.jsonl`, ghép đường dẫn
    trong `sniffs/{profile_id}`, liệt kê (đọc dòng `meta`, chịu được file thiếu dòng `end`), xóa một file, xóa hết.
  - Verify: `uv run pytest tests/unit/sniffing -q -p no:cacheprovider`
  - Files: `app/modules/sniffing/{__init__,entry,store}.py`, `tests/unit/sniffing/test_entry.py`, `test_store.py`
  - Dependencies: không

- [x] **T3: `SniffSession` — ghi JSONL** (M)
  - Acceptance: dòng `meta` → các `entry` → dòng `end` (`reason`: user/browser-closed/size/app-stop); hàng đợi đầy thì đếm `dropped`;
    quá `SC_SNIFF_MAX_FILE_MB` thì tự dừng; `stop()` chờ request đang bay tối đa 5 giây rồi chốt; gỡ hết listener; thêm 3 biến môi trường
    vào `app/config.py` và `.env.example`.
  - Verify: `uv run pytest tests/unit/sniffing -q -p no:cacheprovider` (context giả phát sự kiện, không cần trình duyệt)
  - Files: `app/modules/sniffing/session.py`, `app/config.py`, `.env.example`, `tests/unit/sniffing/test_session.py`
  - Dependencies: T2; điều chỉnh theo kết quả T1 (body, popup)

### Checkpoint 1: sau T1–T3
- [ ] Gate xanh; báo cáo spike đã đọc, spec cập nhật nếu spike đổi giả định (service worker, websocket)

- [x] **T4: Hook trong runtime + `service.py` + quyền** (M)
  - Acceptance: `BrowserRuntime.attach(profile_id, hook)` chạy hook trên vòng lặp runtime, gọi `detach` khi trình duyệt đóng hoặc app
    tắt; `sniffing.service.start/stop/status/running_ids`; từ chối khi trình duyệt chưa chạy hoặc đang ghi; quyền `sniffing.run`,
    `sniffing.download` (mặc định `admin`); `register(app)` được nạp; tắt trình duyệt khi đang ghi thì file có `end.reason = "browser-closed"`.
  - Verify: `uv run pytest tests/integration/sniffing tests/integration/browser_runtime -q -p no:cacheprovider` (launcher giả)
  - Files: `app/modules/browser_runtime/runtime.py`, `app/modules/sniffing/{permissions,service}.py`, `app/main.py` hoặc nơi nạp module,
    `tests/integration/sniffing/test_service.py`
  - Dependencies: T3

- [x] **T5: Nút Bắt đầu/Dừng + ô trạng thái** (M)
  - Acceptance: nút hiện khi trình duyệt dòng đó đang chạy và người dùng có `sniffing.run`; "● Đang ghi · N request · size" hỏi lại
    mỗi 2 giây, thôi hỏi khi dừng; tiêu đề trang thêm "N đang sniff"; tắt trình duyệt khi đang sniff có xác nhận; route
    start/stop/cell; không có quyền thì không có nút, route 403.
  - Verify: `uv run pytest tests/integration/sniffing -q -p no:cacheprovider`; chạy app với launcher giả và nhìn tay
  - Files: `app/modules/sniffing/{routes,__init__}.py`, `templates/sniffing/*`, `tests/integration/sniffing/test_routes.py`
  - Dependencies: T4

- [x] **T6: Panel "Các lần sniff": tải, xóa, xóa tất cả, dọn khi xóa profile** (M)
  - Acceptance: panel liệt kê (giờ, thời lượng, số request, dung lượng, người bắt đầu); tải với `attachment` + `no-store`; xóa
    từng file; "Xóa tất cả" có xác nhận; tên sai hoặc của profile khác trả 404; xóa profile thì thư mục `sniffs/{id}` mất; cần
    `sniffing.download`.
  - Verify: `uv run pytest tests/integration/sniffing -q -p no:cacheprovider`
  - Files: `app/modules/sniffing/{routes,service,__init__}.py`, `templates/sniffing/_files.html`, `tests/integration/sniffing/test_files.py`
  - Dependencies: T5

- [x] **T7: Test Linux với Camoucat thật** (M, song song được với T5–T6)
  - Acceptance: mở profile, sniff một trang thử: fetch POST JSON, ảnh, redirect 302, request tới cổng đóng, popup; file có đủ entry,
    ảnh `omitted`, `redirected_from` nối đúng, `failure` có lý do; request trước "Bắt đầu" và sau "Dừng" không có.
  - Verify: chạy trong image test như browser-runtime (không publish port); ghi số test vào checkpoint
  - Files: `tests/linux/test_sniffing.py`, có thể thêm route vào `tests/support` server tạm
  - Dependencies: T4

- [ ] **T8: e2e, tài liệu, bản đồ** (S)
  - Acceptance: `e2e/test_sniffing.py` (mở, bắt đầu, thao tác trang thử, dừng, tải, kiểm URL trong file, xóa tất cả, tự dọn);
    README ghi cách dùng và 3 biến; `CAPABILITY-MAP.md` thêm module `sniffing` và quyết định mới (D21).
  - Verify: gate xanh; e2e trên bench theo quy tắc một bench (khóa bench, merge `--no-ff` vào `main` cục bộ, chạy, bỏ khóa)
  - Files: `e2e/test_sniffing.py`, `README.md`, `CAPABILITY-MAP.md`, `SPEC-sniffing.md` (trạng thái)
  - Dependencies: T6, T7

### Checkpoint 2: sau T8
- [ ] Gate, Linux, e2e xanh; bạn soát trên bench http://localhost:3000; chưa push, chưa mở PR cho đến khi bạn duyệt
