# Plan: tool-muse + muse-bridge

Spec: `SPEC-tool-muse.md` (bản 2) và `SPEC-muse-bridge.md`, cả hai đã duyệt ngày 2026-12-25 (D32). Danh sách task:
`tasks/muse-video-todo.md`. Module `muse-login` có plan riêng (`tasks/muse-login-plan.md`, T0–T10), do session khác làm.

## Overview

Hai phần, làm theo thứ tự phụ thuộc:

- **`tool-muse` (M1–M6):** đưa bản rút gọn của TOOL-MUSE vào `tools/tool-muse/`, sửa theo spec (việc gắn đúng nick, nhận hết
  lượt trước lỗi máy chủ, log sạch, API có token), rồi chạy thành service Linux thứ hai trong `compose.yaml`. Không phụ thuộc code
  của app, nên làm song song với `muse-login` được ngay.
- **`muse-bridge` (B1–B9):** sửa chat theo C1–C5, rồi làm bộ chọn Gmail và luồng gửi: tin chat → `muse-login` lấy cookie →
  `tool-muse` → video về thành tin nhận, cùng ba lỗi của bước 4. Cần hợp đồng của `muse-login` (`ensure_cookies`, `start_login`,
  `eligible_accounts`, `mark_expired`, `set_blocked`) và migration `0012` của nó.
- **B10:** soát trên bench theo luật một bench.

## Dependency graph

```
                 ┌─> M2 rút gọn engine ─> M3 hết lượt trước + log sạch ─┐
M1 import nguyên ─┤                                                    ├─> M5 API HTTP ─> M6 Docker + compose ─┐
                 └─> M4 runner (nick, lịch, lỗi) ───────────────────────┘                                       │
                                                                                                                 │
muse-login T1 (migration 0012) ─> B1 bảng + khung module ─> B2 chat C1–C2 ─> B3 chat C3–C5 ─┐                    │
B4 logic thuần (errors, payload) ───────────────────────────────────────────────────────────┤                    │
B5 client + tool-muse giả ──────────────────────────────────────────────────────────────────┤                    │
muse-login T5 (start_login) ────────────────────────────────────────────────────────────────┴─> B6 bộ chọn Gmail │
                                                                       B6 ─> B7 gửi việc ─> B8 theo dõi ─> B9 gửi lại + docs
                                                                                                    │
                                                                         M6 + B9 + muse-login T10 ─┴─> B10 soát trên bench
```

- M2 và M4 cùng dựa trên M1, sửa hai tệp khác nhau (`engine/` và `runner.py`), nên làm song song được.
- B4 và B5 không phụ thuộc gì, làm lúc nào cũng được.
- B1 phải đợi migration `0012` của `muse-login` (T1), vì migration chạy nối tiếp nhau.

## Quyết định kiến trúc

- **Nhánh.** `tool-muse` làm ở nhánh riêng `vu-diep/tool-muse`, trong worktree riêng cắt từ `origin/main` mới nhất, theo luật một
  bench. Lý do:
  - nó không đụng code app;
  - worktree `porgy` đang có session `muse-login` làm việc, hai session sửa cùng worktree thì gate của bên này chạy cả code dở
    của bên kia.

  `muse-bridge` làm trên nhánh ticket `vu-diep/select-gmail-per-chat`, sau checkpoint 1 của `muse-login` (T1–T5). Trước B6,
  nhánh ticket merge `vu-diep/tool-muse` vào, để có `compose.yaml` mới và soát chung một lần ở B10.
- **Nhập code gốc thành một commit riêng (M1).** Commit đầu chép nguyên văn các tệp sẽ giữ (`muse.py`, `base.py`, `runner.py`,
  `bridges.py`, `proxycheck.py`, `media.py`) và các hàm cần lấy từ `dola.py`. Các commit sau chỉ là phần sửa, nên `git diff` cho
  thấy đúng mình đã đổi gì so với bản đã chạy thật.
  - Code nhập vào chưa qua được ruff, nên `tools/tool-muse` nằm trong `extend-exclude` của ruff gốc ngay từ M1. Gate của riêng
    `tool-muse` bắt đầu bắt buộc từ M2, khi code đã sạch.
- **Lệnh chạy cho `tool-muse` dùng `uv run --directory tools/tool-muse …`** (không dùng `--project`). Lý do: `pytest` chạy từ gốc
  repo sẽ đọc `testpaths` của `pyproject.toml` gốc và chạy nhầm test của app. Spec đã sửa theo.
- **Engine giữ API sync của Playwright như bản gốc**, chạy trong luồng của runner. Không chuyển sang async: đổi cả engine là rủi
  ro lớn, không có lợi gì cho người dùng.
- **Dò `/proc` thay cho PowerShell** ở watchdog và kiểm hồ sơ: đọc `/proc/<pid>/cmdline`, tìm `--user-data-dir=<hồ sơ>`. Hàm
  nhận thư mục `/proc` làm tham số để test được bằng thư mục giả.
- **Runner viết lại phần lịch và lỗi, giữ phần chạy lô.** `start_batch`/`run_batch` của bản gốc giữ gần như nguyên (gọi
  `engine.submit_batch`). `schedule`, `_on_error`, `add_jobs`, quản lý nick viết lại theo spec. Engine giả trong test thay
  `submit_batch` để chạy kịch bản: xong, hết lượt, hết phiên, từ chối, lỗi máy chủ.
- **Server HTTP giữ `ThreadingHTTPServer`** như bản gốc, không thêm framework. Test dựng server thật trên một cổng trống rồi gọi
  bằng `httpx`.
- **Image `tool-muse` dựng từ `tools/tool-muse/Dockerfile`**, context là `tools/tool-muse`, nên `.dockerignore` gốc (đang bỏ
  `*.md`, `tasks`…) không ảnh hưởng. Trong worktree không chạy `docker compose up` (hook chặn): chỉ `docker build` và
  `docker run --rm --init` không mở cổng để soát image. `docker compose config` để kiểm cú pháp compose.
- **Migration `0013_muse_bridge` (B1)** tạo một lần đủ: `muse_conversations`, `muse_jobs`, cột `chat_messages.delivery_note`,
  và cấp `muse.use` cho nhóm `member` trên database đang chạy. Cấp quyền theo cách D27 đã làm ở `0010`.
  `muse_jobs.video_media_id` là `SET NULL` để không chặn việc xóa tệp sau này.
- **Bridge gọi `muse-login` ở luồng nền của chính nó.** Handler của chat chỉ đưa mã tin vào hàng đợi rồi trả ngay. Worker dùng
  một luồng gửi và một luồng theo dõi, nên handler không chặn `deliver` của chat.
- **Hội thoại bị xóa giữa chừng (D28).** Tin và `muse_jobs` mất theo (CASCADE). Worker thấy việc của nó không còn thì gọi
  `cancel` hoặc `ack` ở `tool-muse` rồi bỏ qua, không ghi lỗi.
- **Giờ hiện theo giờ Việt Nam**, dùng helper giờ sẵn có của app (`timeline`/`clock`), không tự cộng 7.

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| muse.ai không cho Chrome Linux tạo video (S3 trên Linux chưa chạy được vì hết lượt) | Cao | M6 có `selfcheck`; B10 là cổng thật. Hỏng thì thử `TOOL_MUSE_BROWSER=chromium`; vẫn hỏng thì chạy `tool-muse` ngoài Docker trên Windows (code vẫn chạy được ngoài Docker) và báo bạn |
| Không có Gmail còn lượt để chạy cổng video thật ở B10 | Cao | Hỏi bạn từ bây giờ; trong lúc chờ, B10 vẫn soát được đường hết lượt bằng Gmail #1 (không tốn gì) |
| Giao diện muse.ai đổi làm hỏng selector (đo từ tháng 10) | Vừa | Ngày 2026-12-25 đính ảnh và gửi vẫn chạy; selector gom ở đầu `muse.py`; B10 soát thật |
| Một phiên đăng nhập dùng cùng lúc ở Camoucat và Chrome bị Muse hủy | Vừa | `muse-login` đóng profile sau khi xuất cookie; B10 theo dõi; nếu hủy thì báo "cookie hết hạn" như bình thường |
| Nhiều nick chạy cùng lúc trong container tốn RAM (mỗi nick một Chrome) | Vừa | Mỗi nick một video một lúc; ghi số RAM đo được ở B10 vào README; giới hạn số Chrome để sau nếu cần |
| 9 ảnh lớn dạng data URL làm request tới `tool-muse` nặng, hết giờ chờ | Thấp | Timeout riêng cho `POST /jobs` (60 giây); test với 9 ảnh vài MB ở B5/B7 |
| Bỏ phần riêng Windows làm hỏng watchdog | Vừa | Test dò `/proc` bằng thư mục giả (M2); `selfcheck` trong image |
| Hai session sửa cùng worktree `porgy` | Vừa | Tách `tool-muse` sang worktree riêng; B1 trở đi chỉ bắt đầu sau checkpoint 1 của `muse-login` |
| Migration `0013` đụng `0012` của `muse-login` | Thấp | B1 phụ thuộc `muse-login` T1; `down_revision = "0012"` |

## Checkpoint

- **Sau M1–M3:** gate của `tool-muse` xanh (`pytest`, `ruff`); câu hết lượt của S3 ra `quota` loại tuần; không còn import Dola,
  state hay refsets.
- **Sau M4–M6:** gate xanh; image dựng được; `docker run --rm --init … selfcheck` mở được Chrome trên Xvfb; `docker compose
  config` hợp lệ; API có test đủ các bảng của spec.
- **Sau B1–B5:** gate của app xanh (coverage ≥ 80%); hội thoại chưa chọn Gmail vẫn `saved`; trang hỏi lại trạng thái tin
  `sending`.
- **Sau B6–B9:** gate xanh; success criteria 1–7 của `SPEC-muse-bridge.md` có test integration với `tool-muse` giả.
- **Sau B10:** đã soát trên bench; báo bạn xem gì trên bench. PR từ nhánh ticket sang `origin/main` khi bạn bảo.

## Open Questions

1. Tách `tool-muse` sang nhánh/worktree riêng `vu-diep/tool-muse` như ở mục "Quyết định kiến trúc" được không, hay làm chung nhánh
   ticket?
2. Gmail còn lượt video cho cổng S3 ở B10: thêm một profile mới (1 Gmail còn lượt, proxy Mỹ) trên bench, hay chờ Gmail #1 được
   đặt lại lượt?
