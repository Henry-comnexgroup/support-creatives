# Todo: sniffing D25, ghi nội dung WebSocket (support-creatives)

Plan: `tasks/sniffing-d25-plan.md`. Spec: `SPEC-sniffing.md` (D25). Worktree
`C:\Users\ADMIN\orca\workspaces\support-creatives\plankton`, nhánh `vu-diep/analyze-sniffed-jsonl-api`. T1–T8 nằm ở
`tasks/sniffing-todo.md`; D25 đánh số từ 9.

Lệnh dùng chung:

- **Gate:** `bash var/gate.sh` (`ruff check` + `ruff format --check` + `pytest --cov`)
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit; xong thì tick
  task trong plan và todo.
- **Unit/integration riêng:** `uv run pytest tests/unit/sniffing tests/integration/sniffing -q -p no:cacheprovider`
- **Test Linux:** `docker build --target test -t support-creatives:test-d25 . && docker run --rm --shm-size=1g --network none support-creatives:test-d25 pytest tests/linux/test_sniffing.py -q`
  (không publish cổng, chạy được trong worktree)

**Chuẩn bị (trước Task 9):**

- Chép `gate.sh`, `commit.sh`, `tick.py` từ `D:\support-creatives-xpaths-autocode\var\` sang `var\` của worktree này (`var/`
  bị gitignore). Không sửa bản của session khác.
- Trong bản chép: `tick.py` trỏ tới `tasks/sniffing-d25-plan.md` và `tasks/sniffing-d25-todo.md`; dòng `Co-Authored-By` trong
  `commit.sh` đổi theo model của session này.
- Commit riêng các file spec, plan và bản đồ đang sửa dở (`SPEC-sniffing.md`, `CAPABILITY-MAP.md`, `tasks/sniffing-d25-*.md`)
  bằng `bash var/commit.sh - "docs(sniffing): D25 spec and plan for WebSocket frames"`.

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase A: Ghi được frame

### Task 9: File sniff ghi frame WebSocket

**Mô tả:**

- `entry.py`: thêm `import base64` và ba hàm thuần `frame_line`, `ws_close_line`, `ws_error_line`, đúng định dạng ở mục
  "WebSocket (D25)" của spec.
- `session.py`:
  - `FORMAT_VERSION = 2`; `Stats.ws_frames: int = 0`.
  - `_on_websocket` ghi dòng mở kết nối như cũ, rồi gắn `framesent`/`framereceived`/`close`/`socketerror` vào WebSocket. Mỗi
    closure kiểm `_closing` rồi `_enqueue`. Lưu `(ws, handlers)` vào `self._sockets`.
  - `_detach` gỡ thêm listener của mọi WebSocket.
  - `_write_loop` đếm theo `type`.
  - Dòng `end` thêm `ws_frames`.
- `tests/unit/sniffing/fakes.py`: thêm `FakeWebSocket`.

**Acceptance criteria:**

- [x] `frame_line`:
  - `"hi"` ra `text`, `payload_size: 2`. `b"\x00\xff\x01\x02"` ra `base64`, giải ra đúng 4 byte đó.
  - Frame dài hơn giới hạn thì cắt, `payload_truncated: true`, `payload_size` là kích thước gốc.
  - Chữ nhiều byte bị cắt giữa ký tự vẫn là UTF-8 hợp lệ.
- [x] Session với `FakeWebSocket`:
  - Phát `framesent`, `framereceived`, `socketerror`, `close` thì có các dòng `ws_frame` (`sent`, `received`), `ws_error`,
    `ws_close`, cùng `ws_id` bằng `id` của dòng mở kết nối và đúng thứ tự.
  - `meta.version == 2`; `end.ws_frames == 2`; `end.entries` chỉ đếm dòng `entry`.
- [x] Frame phát sau `stop()` không vào file. Sau `stop()`, `ws.listener_count() == 0`, cùng các kiểm tra page/context sẵn có.
  Hàng đợi đầy (`queue_max` nhỏ) thì frame được đếm vào `dropped`.

**Verification:**

- [x] `uv run pytest tests/unit/sniffing -q -p no:cacheprovider` xanh (gồm test WebSocket cũ đã đổi sang `FakeWebSocket`)
- [x] Gate xanh

**Dependencies:** Chuẩn bị

**Files likely touched:** `app/modules/sniffing/entry.py`, `app/modules/sniffing/session.py`,
`tests/unit/sniffing/fakes.py`, `tests/unit/sniffing/test_entry.py`, `tests/unit/sniffing/test_session.py`

**Estimated scope:** M (5 file)

### Task 10: Kiểm với Camoucat thật (test Linux)

**Mô tả:**

Thêm vào `tests/linux/test_sniffing.py`:

- Fixture server `websockets` (thread riêng, `127.0.0.1`, cổng 0). Server echo frame chữ thành `echo:<chữ>`, trả nguyên frame
  nhị phân, frame `close-me` thì đóng kết nối.
- Kịch bản 1:
  - Trước "Bắt đầu": trang mở một WebSocket A.
  - Bắt đầu ghi. Trang mở WebSocket B, gửi `hi`, gửi `[0,255,1,2]`, gửi một frame chữ dài hơn `max_body_bytes` (session tạo
    với giới hạn nhỏ, ví dụ 1000), rồi gửi `close-me`.
  - A gửi `a-hi` trong lúc ghi.
  - Popup mở WebSocket C và gửi `pop`.
  - Dừng ghi; sau đó B' (mở lại) gửi `late`.
- Kịch bản 2 (tải): trang gửi 500 frame/giây trong 10 giây, server echo. Đo thời gian vòng gửi trong trang.
- Kịch bản 3 (ghi nhận, không bắt buộc): WebSocket mở trong dedicated `Worker`. In ra có frame hay không, assert mềm
  (`pytest.skip` kèm kết quả nếu không thấy), để README ghi đúng sự thật.

**Acceptance criteria:**

- [x] B có dòng `entry` `websocket` và các `ws_frame` đúng chiều và nội dung (`hi`/`echo:hi`; base64 của `[0,255,1,2]` ở cả
  hai chiều; frame dài có `payload_truncated: true`), rồi `ws_close`. C (popup) có frame `pop`.
- [x] A không có frame nào trong file (`a-hi` không có). `late` không có. `end.ws_frames` khớp số dòng `ws_frame`.
- [x] Bài tải: `page.evaluate` trả về trong thời gian hợp lý (vòng gửi không chậm quá 2 lần so với khi không ghi). Trình duyệt
  vẫn trả lời. `dropped` được đếm nếu hàng đợi đầy. Ghi số đo vào ghi chú của commit.

**Verification:**

- [x] Lệnh "Test Linux" ở đầu file xanh
- [x] Gate xanh (test Linux bị bỏ qua trên host như các test Linux khác)

**Dependencies:** Task 9

**Files likely touched:** `tests/linux/test_sniffing.py`

**Estimated scope:** S (1 file, nhưng rủi ro cao)

### Checkpoint A: sau Task 9–10

- [ ] Gate xanh, test Linux xanh
- [ ] Frame nhị phân là `bytes` và mọi sự kiện chạy như spec. Không đúng thì **dừng**, báo bạn, sửa spec trước khi làm tiếp

---

## Phase B: Thấy được trong app

### Task 11: Panel "Các lần sniff" hiện số frame WS

**Mô tả:**

- `store.py`: thêm `SniffFile.ws_frames: int | None`. `describe` đọc `meta.version`. Có `end` thì lấy `entries` và
  `ws_frames` ở đó. Thiếu `end` thì đếm theo tiền tố dòng (xem plan). `version < 2` thì `ws_frames = None`.
- `routes.py`: thêm `FileRow.ws_frames`.
- `_files.html`: cột "Frame WS" sau "Request"; giá trị `None` hiện "—".

**Acceptance criteria:**

- [ ] File v2 có `end` (do `SniffSession` thật ghi, không viết tay): `entries`, `ws_frames` khớp. File v2 thiếu `end`: đếm đúng
  theo loại dòng, không đếm `ws_close`/`ws_error`.
- [ ] File v1 (có và thiếu `end`): `entries` như cũ, `ws_frames is None`.
- [ ] Panel có cột "Frame WS": file v2 hiện số, file v1 hiện "—". Tải và xóa file v1, v2 vẫn chạy.

**Verification:**

- [ ] `uv run pytest tests/unit/sniffing/test_store.py tests/integration/sniffing/test_files.py -q -p no:cacheprovider` xanh
- [ ] Gate xanh

**Dependencies:** Task 9

**Files likely touched:** `app/modules/sniffing/store.py`, `app/modules/sniffing/routes.py`,
`app/modules/sniffing/templates/sniffing/_files.html`, `tests/unit/sniffing/test_store.py`,
`tests/integration/sniffing/test_files.py`

**Estimated scope:** M (5 file)

### Task 12: Ô "Sniff" hiện số frame, nút "Bắt đầu Sniff" gợi ý tải lại trang

**Mô tả:**

- `service.py`: thêm `SniffInfo.ws_frames` lấy từ `stats.ws_frames`.
- `_cell.html`: cả trạng thái "Đang ghi" và "Đã lưu" thêm "· N frame WS" khi N > 0.
- `_actions.html`: label nút bắt đầu là "Bắt đầu Sniff {tên}. WebSocket đã mở trước khi bấm sẽ không ghi được, bấm xong hãy tải
  lại trang (F5)."
- `test_routes.py:45`: đổi sang kiểm phần đầu `aria-label="Bắt đầu Sniff Máy 1.`.

**Acceptance criteria:**

- [ ] Session đang ghi có 340 frame: ô hiện "… request · 340 frame WS · …". Có 0 frame: không có chữ "frame WS". Trạng thái
  "Đã lưu" cũng vậy.
- [ ] Nút "Bắt đầu Sniff" có câu gợi ý F5 trong `title` và `aria-label`. Vẫn không có nút khi trình duyệt chưa chạy hoặc khi
  thiếu `sniffing.run`.

**Verification:**

- [ ] `uv run pytest tests/integration/sniffing -q -p no:cacheprovider` xanh
- [ ] Gate xanh

**Dependencies:** Task 9

**Files likely touched:** `app/modules/sniffing/service.py`, `app/modules/sniffing/templates/sniffing/_cell.html`,
`app/modules/sniffing/templates/sniffing/_actions.html`, `tests/integration/sniffing/test_routes.py`,
`tests/integration/sniffing/test_service.py`

**Estimated scope:** M (5 file)

### Task 13: README

**Mô tả:**

Mục Sniffing của `README.md`:

- Bỏ câu "nội dung từng frame WebSocket (chỉ ghi lúc mở kết nối)" khỏi phần "Không thấy".
- Thêm: định dạng `version: 2` (`ws_frame`, `ws_close`, `ws_error`, `end.ws_frames`; frame nhị phân là base64).
- Thêm: WebSocket mở trước "Bắt đầu" không ghi được, bấm xong hãy F5.
- Thêm: kết quả thật của WebSocket trong worker (theo Task 10).
- Thêm một dòng `jq` lọc frame của một kết nối, ví dụ `jq -c 'select(.type=="ws_frame" and .ws_id==9)'`.

**Acceptance criteria:**

- [ ] README khớp spec D25 và kết quả Task 10. Không còn câu nói WebSocket chỉ ghi lúc mở.

**Verification:**

- [ ] Đọc lại mục Sniffing; gate xanh

**Dependencies:** Task 10, 11, 12

**Files likely touched:** `README.md`

**Estimated scope:** XS

### Checkpoint B: sau Task 11–13

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh; mọi thứ đã commit (`git status` sạch)

---

## Phase C: Bench

### Task 14: Lên bench, e2e, bạn soát

**Mô tả:** theo luật "một bench" của bạn:

1. Lấy khóa: `mkdir ~/.claude/bench-locks/support-creatives`, ghi `owner` (`D25 <tên session> <giờ>`). Thư mục đã có thì chờ
   hoặc hỏi bạn.
2. Ở `D:\support-creatives`: `git switch main`, rồi `git merge --no-ff vu-diep/analyze-sniffed-jsonl-api`. Xung đột thì dừng,
   hỏi bạn.
3. `docker compose up -d --build`, chờ `healthy`, `curl http://localhost:8000/healthz`.
4. `uv run pytest e2e/test_sniffing.py -q` (đọc `var/e2e.env` của bench).
5. Gỡ khóa. Báo bạn chỗ cần xem trên http://localhost:8000/profiles.
6. Bạn thử tiêu chí 21: mở profile, "Bắt đầu Sniff", F5 muse.ai, gửi một prompt ngắn, chờ trả lời xong, "Dừng Sniff". Sau đó
   tôi phân tích file mới.

**Acceptance criteria:**

- [ ] Merge sạch; bench `healthy`; e2e sniffing xanh; khóa đã gỡ.
- [ ] Ô "Sniff" và panel hiện đúng trên bench; file mới có `version: 2`.

**Verification:**

- [ ] Kết quả e2e; bạn soát trên bench

**Dependencies:** Checkpoint B

**Files likely touched:** không có (merge và dựng lại bench)

**Estimated scope:** S

### Checkpoint C

- [ ] Bạn đã soát trên bench và thử muse.ai. Chưa push, chưa mở PR cho tới khi bạn duyệt
