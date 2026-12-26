# D41 todo: video thay thế của Muse, lấy lại video bỏ lỡ, phiên "unavailable"

Spec `SPEC-amend-d41.md`. Trạng thái: **đã duyệt** 2026-12-26. Plan ngắn: mục "Thứ tự" dưới đây (đã nêu trong đề xuất D41 của
`SPEC-amend-d40.md`).

Gate app:

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest --cov
```

Gate tool-muse:

```bash
uv run --directory tools/tool-muse pytest -q && uv run --directory tools/tool-muse ruff check . && uv run --directory tools/tool-muse ruff format --check .
```

## Thứ tự

S1 → T1 → T2 → T3 → T5a (tool-muse) → CP-A → T4 (muse-login) → T5b (app) → T6 (tài liệu) → CP-B → T7 (bench) → T8 (test lại).

- [ ] **S1: spike chỉ đọc trên thread `4e3dbde4` (#24) và `78eaf6d1` (#23)** (XS)
  - Kiểm: `_state(page, "Video brief:")` cho `userIdx ≥ 0` và thẻ video có `idx > userIdx`; tính từ lúc mở trang, mất bao lâu thì
    phần tử thẻ có và `src` có (đo mỗi 2 giây trong 60 giây).
  - Ra: giá trị `CARD_SETTLE_SEC` và dấu "thẻ đang nạp" dùng cho T1.
- [ ] **T1: thẻ trước, từ chối sau** (S)
  - Chấp nhận: trong `_visit`, có thẻ chưa `src` sau tin của mình, hoặc chữ trả lời có "Video duration: m:ss", thì chờ tối đa
    `CARD_SETTLE_SEC` trước khi xếp loại; thẻ có `src` thì xong; hết giờ thì xếp loại như D40.
  - Kiểm tra: test `_visit` bằng chuỗi trạng thái giả (câu thật của #23, #24).
  - File: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_quota.py`.
- [ ] **T2: video thay thế mang ghi chú của Muse** (M)
  - Chấp nhận:
    - tool-muse: lấy được thẻ mà chữ trả lời khớp mẫu từ chối thì `result["note"]` = câu khớp cộng câu sau nó (≤ 400 ký tự); runner
      giữ `note`; `job_view` trả `note`;
    - muse-bridge: tin nhận thêm dòng "Muse: <ghi chú>".
  - File: `engine/muse.py`, `runner.py`, test tool-muse; `app/modules/muse_bridge/service.py`, test muse-bridge.
- [ ] **T3: dò lại muộn trước khi báo "không ra video"** (S)
  - Chấp nhận: việc "stalled" có thread thì xếp lại chỉ xem sau 180 giây, một lần, không tính lượt; thấy thẻ thì xong; không thì thất
    bại với câu gốc cộng "(đã dò lại thread sau 3 phút)".
  - File: `runner.py`, `tests/test_runner.py`, `tests/fakes.py`.
- [ ] **T5a: `POST /jobs` nhận `recheck` (URL thread)** (S)
  - Chấp nhận: việc mới có `conv`, `checkOnly`, `waitedOnce`, `anyBrief`; engine tìm tin bằng "Video brief:"; không gửi gì.
  - File: `runner.py`, `engine/muse.py`, `server.py` (nếu cần), test.

### Checkpoint A

- [ ] Gate tool-muse xanh; một commit mỗi task.

- [ ] **T4: N11, phiên "unavailable" kéo dài là Meta giữ** (S)
  - Chấp nhận: `_already_in`, `_session_works` (cookie lưu và cookie dán) và `_wait_logged_in` thấy "unavailable" ≥ `timing.held`
    mà không chuyển trang thì ném `Checkpoint("unavailable")`, kèm câu tiếng Việt riêng. Service chuyển Gmail sang "Cần xác minh"
    (đường D37 có sẵn).
  - File: `app/modules/muse_login/actions.py`, `errors.py`, `tests/unit/muse_login/test_actions_login.py`.
- [ ] **T5b: `python -m app.tools.muse recover-video --job <id>`** (M)
  - Chấp nhận: việc video thất bại có `thread_url` thì tạo việc `recheck` trên tool-muse, ghi `runner_job_id` mới, đưa việc và tin
    về "đang gửi"; vòng hỏi có sẵn giao video khi xong. Việc không hợp lệ (chưa thất bại, không có thread, là ảnh) thì báo lý do.
  - File: `app/modules/muse_bridge/service.py`, `client.py`, `app/tools/muse.py`, test.
- [ ] **T6: tài liệu** (XS): `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`, `SPEC-muse-login.md`, `CAPABILITY-MAP.md`, README (lệnh mới).

### Checkpoint B

- [ ] Gate app và tool-muse đầy đủ xanh.

- [ ] **T7: bench** (M): khóa; merge; build lại; e2e toàn bộ; nhả khóa sau T8.
- [ ] **T8: test lại** (M)
  - `recover-video` cho job 48, 50–56; ghi lấy lại được bao nhiêu và ở hội thoại nào.
  - 1 lượt video mới trên #23 (chat 44) và 1 trên #24 (chat 50): nhận được video, hoặc video thay thế có ghi chú.
  - Ghi kết quả vào `SPEC-amend-d41.md`; hỏi trước khi push và mở PR.
