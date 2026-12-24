# Implementation Plan: core (support-creatives)

Spec: `SPEC-core.md` (đã duyệt 2026-12-24). Bản đồ: `CAPABILITY-MAP.md`. Chi tiết từng task: `tasks/archive/core-todo.md`.
Trạng thái: **xong**, PR #1.

## Overview

Dựng khung dự án mà mọi module sau dùng chung:

- app FastAPI chạy được trên Windows (để test) và trong Docker (Linux)
- SQLite + Alembic, dữ liệu nằm trên volume
- khung giao diện theo bản demo
- image có sẵn Camoucat, kèm test chứng minh trình duyệt mở được

Làm trong worktree `D:\support-creatives-core`, nhánh `feat/core`. Khi xong thì đưa lên bench `D:\support-creatives`
(`main` local, cổng 8000) và mở PR vào `origin/main`.

## Architecture Decisions

- **App factory `create_app(settings)`.** Settings được truyền vào, nên test tự tạo cấu hình riêng mà không đụng biến
  môi trường của máy.
- **Engine DB gắn vào `app.state`, không để biến toàn cục.** Mỗi test có DB riêng, và test được trường hợp DB hỏng
  (`/healthz` trả 503).
- **SQLite được bật sẵn `journal_mode=WAL` và `foreign_keys=ON`** mỗi khi mở kết nối.
- **Test dựng DB bằng chính migration Alembic.** Mỗi phiên test chạy migration một lần ra một DB mẫu, rồi chép file đó
  cho từng test để chạy nhanh.
- **Migration baseline rỗng (`0001_baseline`).** `core` chưa có bảng nào; các module sau nối migration của mình vào sau
  baseline này.
- **Template dùng `ChoiceLoader`:** thư mục template chung, cộng thư mục `templates/` của từng module khi module đăng ký.
  Một hàm `render(request, name, **ctx)` dùng chung cho mọi route.
- **Menu sidebar dùng registry `app/nav.py`.**
  - Mỗi mục là `NavItem(label, href, icon, section, permission=None)`; module tự đăng ký mục của mình.
  - `identity` sau này lọc menu theo quyền của người dùng.
- **Docker:**
  - `uv` chép từ image chính thức, virtualenv đặt ở `/app/.venv`.
  - `HOME=/home/app`, nên Camoucat lưu trình duyệt ở `/home/app/.cache/camoucat`.
  - `camoucat fetch` chạy bằng user `app` lúc build image.
- **`.gitattributes` ép xuống dòng kiểu LF.** Repo đang ở Windows với `autocrlf`; nếu `entrypoint.sh` bị đổi sang CRLF
  thì container Linux không chạy được.
- **Test Linux tự bỏ qua ngoài Linux:** `tests/conftest.py` bỏ qua mọi test đánh dấu `linux` khi
  `sys.platform != "linux"`.
- **e2e dùng Playwright có sẵn**, vì `camoucat` đã kéo Playwright về. Trên máy dev chỉ cần cài thêm Chromium cho
  Playwright, không thêm thư viện mới.

## Task List

### Phase 1: Nền móng và rủi ro lớn nhất

- [x] Task 1: Khung dự án và gate chạy được
- [x] Task 2: Image test có Camoucat và mở được trình duyệt trong container

### Checkpoint 1

- [x] Gate xanh trên Windows
- [x] Image test xanh khi chạy với `--network none`
- [x] Báo bạn kết quả rồi mới làm tiếp

### Phase 2: Cấu hình, database, health, image chạy thật

- [x] Task 3: Cấu hình `SC_*`, chặn khóa thiếu hoặc khóa mẫu, lệnh sinh khóa
- [x] Task 4: Mã hóa dữ liệu bí mật (`app/crypto.py`)
- [x] Task 5: Lớp database và migration baseline
- [x] Task 6: Endpoint `/healthz`
- [x] Task 7: Image runtime, entrypoint và `compose.yaml`

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%
- [x] Image runtime trả `/healthz` 200, chạy bằng uid 1000, dừng đúng khi thiếu khóa

### Phase 3: Khung giao diện

- [x] Task 8: Asset tự host: font, HTMX, icon, giấy phép
- [x] Task 9: Layout chung, sidebar, registry menu, trang chủ tạm
- [x] Task 10: Thành phần tĩnh và trang `/_ui`
- [x] Task 11: Thành phần tương tác: panel trượt, hộp xác nhận, toast
- [x] Task 12: Trang lỗi 404/500

### Checkpoint 3

- [x] Gate xanh
- [x] Test của các thành phần giao diện xanh (soát bằng mắt để dành cho bench ở Task 13)

### Phase 4: Hoàn tất

- [x] Task 13: e2e, README, đưa lên bench và chuẩn bị PR

### Checkpoint cuối

- [x] Đủ 8 tiêu chí trong `SPEC-core.md` → Success Criteria, kể cả ảnh `/` và `/_ui` khớp token của demo
- [x] Bạn soát bench http://localhost:8000 rồi mới push và mở PR (PR #1)

## Làm song song

Chỉ có một người làm nên các task chạy tuần tự. Những chỗ có thể tách nếu cần:

- Task 3, 4 không phụ thuộc Task 2.
- Phase 3 (Task 8–12) chỉ cần Task 1, không cần Task 5–7.

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Camoucat cần thư viện Linux mà tài liệu không liệt kê, nên image build được nhưng trình duyệt không mở | Cao | Làm Task 2 đầu tiên. Thêm dần gói apt cho tới khi test mở trình duyệt xanh, rồi ghi danh sách cuối cùng vào Dockerfile. |
| Lần chạy đầu tải thêm model fingerprint hoặc trình duyệt, khiến môi trường không có mạng chạy lỗi | Trung bình | `camoucat fetch` lúc build. Chạy test với `--network none` để chứng minh không tải gì lúc chạy. |
| `camoucat fetch` bị GitHub giới hạn số lần gọi API khi build nhiều lần | Thấp | Nếu gặp, truyền `GITHUB_TOKEN` vào bước build bằng build secret, không ghi token vào image. |
| Camoucat vừa đổi tên 11 ngày trước, phiên bản thay đổi nhanh | Trung bình | Ghim `==0.5.12` và khóa bằng `uv.lock`. Nâng cấp phải hỏi trước. |
| Xuống dòng CRLF làm hỏng `entrypoint.sh` trong container | Trung bình | `.gitattributes` ở Task 1. Task 7 kiểm tra container khởi động thật. |
| Chạy headless trên server không có GPU thì render bằng phần mềm, sinh cảnh báo về fingerprint | Thấp với `core` | `core` chỉ kiểm tra trình duyệt mở được; cách xử lý thuộc spec `browser-runtime`. |
| Image lớn (Firefox vài trăm MB) | Thấp | Base slim, cài apt không giữ cache. Chấp nhận kích thước. |
| Docker Desktop bị treo | Thấp | Theo rule: tự khởi động lại Docker Desktop rồi báo bạn. |

## Open Questions

1. Task 13 cần cài Chromium cho Playwright trên máy dev (`uv run playwright install chromium`, khoảng 150 MB) để chạy e2e.
   Bạn đồng ý chứ?
