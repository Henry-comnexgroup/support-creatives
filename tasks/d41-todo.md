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

- [x] **S1, S2: spike trên thread `4e3dbde4` (#24) và `78eaf6d1` (#23)**: xem mục "Spike S1, S2" của spec. Thẻ không có `video`
  cho tới khi được bấm mở; bấm mở thì có blob 10 giây, 1080×1920.
- [x] **T1: thẻ chưa nạp được mở ra rồi lấy video, trước khi xếp loại từ chối hay im** (M)
  - Chấp nhận:
    - thẻ video sau tin của mình mà chưa có `src` là "thẻ chờ mở";
    - `_visit` và `_cards_of` (dò lại) bấm mở thẻ chờ mở (cuộn vào giữa, bấm), chờ tối đa `CARD_OPEN_SEC` cho `video` trong thẻ có
      `src`, rồi `_finish` lấy video (blob), sau đó Escape đóng hộp xem;
    - mở không được trong thời hạn thì xếp loại như D40;
    - chữ "Video duration: m:ss" mà chưa thấy thẻ thì chờ thẻ tối đa `CARD_SETTLE_SEC`.
  - Kiểm tra: test `_visit` và `_cards_of` bằng chuỗi trạng thái giả (thẻ không `src` → sau khi mở có `src`), dùng câu thật của
    #23 và #24; thử thật ở T8 (lấy lại video, không tốn lượt).
  - File: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_quota.py`.
- [x] **T2: video thay thế mang ghi chú của Muse** (M)
  - Chấp nhận:
    - tool-muse: lấy được thẻ mà chữ trả lời khớp mẫu từ chối thì `result["note"]` = câu khớp cộng câu sau nó (≤ 400 ký tự); runner
      giữ `note`; `job_view` trả `note`;
    - muse-bridge: tin nhận thêm dòng "Muse: <ghi chú>".
  - File: `engine/muse.py`, `runner.py`, test tool-muse; `app/modules/muse_bridge/service.py`, test muse-bridge.
- [x] **T3: dò lại muộn trước khi báo "không ra video"** (S)
  - Chấp nhận: việc "stalled" có thread thì xếp lại chỉ xem sau 180 giây, một lần, không tính lượt; thấy thẻ thì xong; không thì thất
    bại với câu gốc cộng "(đã dò lại thread sau 3 phút)".
  - File: `runner.py`, `tests/test_runner.py`, `tests/fakes.py`.
- [x] **T5a: `POST /jobs` nhận `recheck` (URL thread)** (S)
  - Chấp nhận: việc mới có `conv`, `checkOnly`, `waitedOnce`, `anyBrief`; engine tìm tin bằng "Video brief:"; không gửi gì.
  - File: `runner.py`, `engine/muse.py`, `server.py` (nếu cần), test.

### Checkpoint A

- [x] Gate tool-muse xanh (197 passed); một commit mỗi task: T1 `880fca3`, T2 `5c6a45a`, T3 `a6acb45`, T5a `6f1460d`.

- [x] **T4: N11, phiên "unavailable" kéo dài là Meta giữ** (S)
  - Chấp nhận: `_already_in`, `_session_works` (cookie lưu và cookie dán) và `_wait_logged_in` thấy "unavailable" ≥ `timing.held`
    mà không chuyển trang thì ném `Checkpoint("unavailable")`, kèm câu tiếng Việt riêng. Service chuyển Gmail sang "Cần xác minh"
    (đường D37 có sẵn).
  - File: `app/modules/muse_login/actions.py`, `errors.py`, `tests/unit/muse_login/test_actions_login.py`.
- [x] **T5b: `python -m app.tools.muse recover-video --job <id>`** (M)
  - Chấp nhận: việc video thất bại có `thread_url` thì tạo việc `recheck` trên tool-muse, ghi `runner_job_id` mới, đưa việc và tin
    về "đang gửi"; vòng hỏi có sẵn giao video khi xong. Việc không hợp lệ (chưa thất bại, không có thread, là ảnh) thì báo lý do.
  - File: `app/modules/muse_bridge/service.py`, `client.py`, `app/tools/muse.py`, test.
- [x] **T6: tài liệu** (XS): `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`, `SPEC-muse-login.md`, `CAPABILITY-MAP.md`, README (lệnh mới).

### Checkpoint B

- [x] Gate app và tool-muse đầy đủ xanh (app 2354 passed, coverage 97,28%; tool-muse 197).

- [x] **T7: bench** (M): khóa; merge; build lại; e2e toàn bộ; nhả khóa sau T8.
- [x] **T8: test lại** (M)
  - `recover-video` cho job 48, 50–56; ghi lấy lại được bao nhiêu và ở hội thoại nào.
  - 1 lượt video mới trên #23 (chat 44) và 1 trên #24 (chat 50): nhận được video, hoặc video thay thế có ghi chú.
  - Ghi kết quả vào `SPEC-amend-d41.md`; hỏi trước khi push và mở PR.

- [x] **T1b** (`2b932e8`): bấm thẻ 5 giây sau khi hiện, bấm lại mỗi 6 giây (tìm ra ở T8: bấm ngay bị Muse bỏ qua).
- Kết quả T7–T8 và lỗi còn lại N14, N15: mục "Kết quả bench và test lại" của spec.

## Sửa N15, N14 (duyệt 2026-12-26, "Có sửa")

Spec: mục "Sửa N15, N14" của `SPEC-amend-d41.md`.

- [x] **T9: N15, thẻ không mở được trong tab đang theo dõi** (S)
  - Chấp nhận:
    - bấm thường hết giờ thì log có lý do (không có dòng cookie) rồi bấm `force=True`;
    - thẻ chờ mở quá `CARD_OPEN_SEC` không bị xếp từ chối: lần nạp đầu "released", lần nạp thứ `CARD_LOADS` thì `WaitedTooLong`;
    - `_begin_retry` thấy thẻ không mở được thì `WaitedTooLong`, không nhắn tạo lại.
  - File: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_quota.py`.
- [x] **T10: N14, ghi chú sạch** (XS)
  - Chấp nhận: chữ thật của job 52 cho ghi chú bắt đầu bằng câu "…đã bị công cụ chặn…", có câu tả bản thay thế, không có
    "9:24 AM", không có chữ hoa dính dấu câu; ghi chú của #23, #24 không đổi.
  - File: `engine/muse.py`, `tests/test_quota.py`.
- [x] **T11: bench + 1 lượt video #23** (M): khóa, merge, build lại tool-muse, e2e, gửi 1 video ở chat 44, ghi kết quả vào spec,
  nhả khóa; hỏi trước khi push và mở PR.
  - Kết quả: mục "Kết quả N15, N14" của spec. Thêm T11 (`f0e0774`): "công cụ tạo chuyển động … từ chối" là lời từ chối, để bản
    nháp có ghi chú.
