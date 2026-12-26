# Todo D39: Muse từ chối bằng tiếng Việt được báo ngay; ô chọn Gmail không kẹt sau đăng nhập

Plan: `tasks/d39-plan.md`. Spec: `SPEC-amend-d39.md`. Nhánh `vu-diep/d39-muse-refusal`, cắt từ origin/main `ae12d32`.

Trước mỗi commit:

- chạy gate của phần vừa sửa (xem plan);
- soát diff, không để email, IP, cookie hay token của bench lọt vào. Repo public.

## Phần 1: tool-muse

- [x] **T1: nhận ra câu chặn an toàn tiếng Việt (L9)** (S): gate tool-muse 128 passed
  - Acceptance:
    - `reply_kind` trả `"refusal"` cho cả 6 câu thật ngày 2026-12-26 (spec, mục "Câu trả lời của Muse"): #15 KB1 lần 1, #15 KB1
      lần 2, #15 KB2, câu tiếng Anh của #15, #17 KB1, #17 KB2 trộn hai thứ tiếng; trả như vậy cả khi câu ở dạng NFD;
    - `_visit` với câu #15 KB1 lần 1 (có "Tôi sẽ tạo…") và câu #17 KB1 ném `Refused` có tiền tố "Muse từ chối: bộ lọc an toàn" ngay
      ở lần thăm đầu, không nhắn lại;
    - câu hỏi lại thật vẫn là `"ask"` ("Want me to retry with a shorter brief?", "Tôi sẽ tạo ngay khi bạn xác nhận khung hình.");
    - một câu dùng chữ "an toàn" theo nghĩa khác (ví dụ "Video giới thiệu áo ngực chất liệu an toàn cho da") vẫn ra `""`;
    - test cũ trong `test_quota.py` vẫn xanh, không sửa.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_quota.py -q`, rồi gate tool-muse.
  - Files: `tools/tool-muse/tool_muse/engine/muse.py` (`SAFETY_RE`, chuẩn hóa NFC trong `reply_kind` và `_visit`),
    `tools/tool-muse/tests/test_quota.py`
  - Dependencies: không

- [x] **T2: hết lời nhắc thì báo lỗi luôn (L12)** (S): gate tool-muse 131 passed
  - Acceptance:
    - `_visit`: đã nhắc đủ `retries` lần, Muse đã trả lời bằng chữ, không có thẻ, không phải lỗi máy chủ → `RuntimeError` có
      `kind == "stalled"`, câu "Muse không ra … sau N lần nhắc: …" như cũ;
    - runner: việc lỗi `stalled` → `status == "failed"`, `errorKind == "other"`, không `queued`, không chạy lượt 2;
    - nhánh `toolfail` (chờ rồi tạo lại trong thread cũ), lỗi khác (thử lại 4 lượt) và "lô kết thúc mà chưa có kết quả" giữ nguyên:
      test cũ xanh, không sửa.
  - Cách làm:
    - `FakeEngine` (`tests/fakes.py`) thêm từ khóa `STALL`, ném lỗi `kind="stalled"`;
    - test engine dựng `_Job` có `nudges = retries` như `_visit_once` trong `test_quota.py`.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_quota.py tests/test_runner.py -q`, rồi gate tool-muse.
  - Files: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tool_muse/runner.py`, `tools/tool-muse/tests/fakes.py`,
    `tools/tool-muse/tests/test_quota.py`, `tools/tool-muse/tests/test_runner.py`
  - Dependencies: T1 (cùng tệp engine)

### Checkpoint 1

- [x] Gate tool-muse xanh (pytest, ruff check, ruff format --check): 131 passed, ruff sạch.

## Phần 2: muse-bridge

- [x] **T3: ô chọn Gmail không kẹt "chưa có cookie" sau khi đăng nhập xong (L10)** (S): gate app 2039 passed, coverage 97,42%
  - Acceptance:
    - `_picker` chụp `login_running(selected)` sau `settings_of` và trước mọi lần đọc trạng thái Gmail;
    - nhãn của Gmail đang chọn theo lần chụp đó: chụp được "đang chạy" thì nhãn là "đang đăng nhập…";
    - `polling = running or login_running(selected)`;
    - test: `login_running` trả True ở lần hỏi đầu, False ở các lần sau, trạng thái đọc ra vẫn `none` → HTML có "· đang đăng nhập…",
      không có "· chưa có cookie", và có `hx-trigger="every 2s"`;
    - lần hỏi kế tiếp (trạng thái `live`, không còn chạy) → "· sẵn sàng", không còn `every 2s`;
    - test picker cũ xanh, không sửa.
  - Verify: `uv run pytest tests/integration/muse_bridge/test_picker.py -q`, rồi gate app.
  - Files: `app/modules/muse_bridge/routes.py`, `app/modules/muse_bridge/service.py` (`choice`, `picked`, `options` nhận lần chụp),
    `tests/integration/muse_bridge/test_picker.py`
  - Dependencies: không

- [x] **T4: câu báo chặn an toàn có gợi ý (quyết định 3)** (XS): cùng lần gate với T3
  - Acceptance:
    - `errors.SAFETY` là: "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. Muse hay chặn ảnh kèm hoặc mô tả có người mặc đồ lót; đổi
      sang ảnh sản phẩm không có người, hoặc mô tả trang phục kín hơn, rồi gửi lại.";
    - `classify` một lỗi `refusal` có tiền tố an toàn ra đúng câu đó; lỗi `refusal` khác giữ câu của tool-muse;
    - độ dài dưới `MAX_ERROR`.
  - Verify: `uv run pytest tests/unit/muse_bridge/test_errors.py -q`, `grep` không còn câu cũ trong `app/`, `tests/`, `e2e/`, rồi
    gate app.
  - Files: `app/modules/muse_bridge/errors.py`, `tests/unit/muse_bridge/test_errors.py`
  - Dependencies: không

### Checkpoint 2

- [x] Gate app xanh (ruff check, ruff format --check, pytest --cov ≥ 80%): 2039 passed, 26 skipped, 97,42%; sửa 5 dòng quá 100 ký tự sau đó, ruff sạch, test muse_bridge 108 passed.

## Phần 3: tài liệu và bench

- [x] **T5: tài liệu** (S)
  - Acceptance:
    - `SPEC-tool-muse.md` ghi:
      - câu chặn an toàn tiếng Việt và việc chuẩn hóa NFC;
      - lỗi `stalled` không thử lại;
    - `SPEC-muse-bridge.md` ghi câu SAFETY mới và cách ô chọn chụp `login_running`;
    - `CAPABILITY-MAP.md` thêm mục D39 và dòng spec;
    - `SPEC-amend-d39.md` ghi task đã xong.
  - Verify: đọc lại diff; không có email hay IP.
  - Files: `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`, `CAPABILITY-MAP.md`, `SPEC-amend-d39.md`, `tasks/d39-todo.md`
  - Dependencies: T1–T4

### Checkpoint 3

- [x] Gate đầy đủ, app và tool-muse, xanh trên commit cuối: `0c76b57`, app 2039 passed, 26 skipped, ruff sạch; tool-muse 131 passed, ruff sạch.

- [x] **T6: bench (luật một bench)** (M): merge `0d45c75` vào main (bench) lúc 14:40
  - Kết quả (2026-12-26):
    - D37 merge vào main trước, nên có 5 xung đột kiểu "hai bên cùng thêm dòng" (`errors.py`, `test_errors.py`, `fakes.py`,
      import của engine, `CAPABILITY-MAP.md`). Người dùng duyệt gỡ theo đề xuất ("1"). Gỡ bằng một script kiểm nội dung từng khối;
      ruff sạch trên các tệp đã gỡ;
    - kiểm trên cây merge trong worktree tạm (D37 + D39): tool-muse 141 passed; app 2248 passed, 1 hỏng
      `test_open_many_queues_each_and_close_many_stops_each` (browser_runtime, kiểm đường dẫn dữ liệu profile). Test này chập
      chờn: chạy lại xanh 7/9 trên cây merge, 4/4 trên main không có D39; D39 không sửa phần này;
    - build lại app và tool-muse: cả hai healthy; trong container, câu chặn tiếng Việt ra `refusal`, câu SAFETY mới có mặt;
    - e2e: 47 passed, 2 skipped (chế độ stream; gửi Muse thật);
    - ô chọn Gmail tải đúng: #15, #17 "sẵn sàng"; #7, #8 "Cần xác minh" (D37);
    - **không gửi Muse thật**: người dùng chưa cho. Tiêu chí 2 (≤ 2 phút trên bench) mới được kiểm bằng test.
  - Các bước:
    1. Lấy khóa bench bằng lệnh riêng: `mkdir ~/.claude/bench-locks/support-creatives`, rồi ghi `owner`. Thư mục đã có thì dừng,
       đọc `owner`, chờ hoặc hỏi.
    2. `D:\support-creatives`: `git switch main`, rồi `git merge --no-ff vu-diep/d39-muse-refusal`. Xung đột thì dừng và hỏi.
    3. Kiểm ổ D còn trống, rồi `docker compose up -d --build app tool-muse`. Chờ cả hai healthy.
    4. e2e: `uv run pytest e2e`, với `SC_E2E_ADMIN_PASSWORD` lấy từ `SC_ADMIN_PASSWORD` qua biến môi trường, không in ra.
    5. Mở một hội thoại, chọn #15 hoặc #17, xem ô chọn ra "sẵn sàng" mà không kẹt.
    6. **Hỏi người dùng trước**, rồi gửi lại KB2 (ảnh `test1.png` + câu video) bằng #15 hoặc #17. Mong đợi câu chặn an toàn mới
       trong ≤ 3 phút, không có "nhắn tạo lại" trong log tool-muse.
    7. Trả khóa bằng lệnh riêng, chỉ khi `owner` là của phiên này.
  - Verify: app và tool-muse healthy; e2e xanh; nếu được gửi thật thì thời gian từ lúc gửi tới "Gửi lỗi" ≤ 3 phút.
  - Dependencies: Checkpoint 3
