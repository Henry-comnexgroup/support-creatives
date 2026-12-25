# Implementation Plan: profiles (support-creatives)

Spec: `SPEC-profiles.md` (đã duyệt 2026-12-25). Bản đồ: `CAPABILITY-MAP.md`. Chi tiết từng task: `tasks/todo.md`.
Plan cũ: `tasks/archive/`. Trạng thái: **chờ duyệt plan**. Spec đổi thì sửa plan trước khi làm.

## Overview

Thêm profile trình duyệt:

- fingerprint cố định sinh một lần, lưu nén;
- thư mục dữ liệu riêng;
- gán 1 proxy và nhiều Gmail (mỗi Gmail thuộc tối đa 1 profile);
- thêm, sửa, xóa, nhân bản, tạo lại fingerprint;
- điểm gắn để `browser-runtime` thêm cột trạng thái và nút Mở/Tắt.

Làm trong worktree `D:\support-creatives-profiles`, nhánh `feat/profiles`, xếp chồng lên `feat/xpaths` để migration `0006`
nối sau `0005` (revision id `0006`, nối vào `0005`). Nhánh đã được rebase lên `feat/xpaths` ngày 2026-12-25; khi nó có
commit mới thì rebase lại, giữ bản của profiles cho `tasks/*` và gộp tay bảng "Tài liệu" (plan của xpaths đã chuyển vào `tasks/archive/`).

## Architecture Decisions

- **Đi theo khuôn của `proxies` và `gmail-accounts`:** model + service + routes + template, panel bên phải, bảng tự làm mới
  qua sự kiện `profilesChanged`.
- **`fingerprint.py` tách khỏi Camoucat bằng một hàm sinh truyền vào được:**
  - `generate(os) -> dict` mặc định gọi `camoucat.fingerprints.generate_fingerprint(os=..., screen=Screen(max_width=1920,
    max_height=1080))`;
  - test thường dùng fingerprint mẫu trong `tests/fixtures/profiles/` (cắt gọn, vài KB);
  - một test gọi hàm thật.
  - `pack(dict) -> bytes` (JSON + zlib), `unpack(bytes) -> dict`, `summarize(dict) -> Summary` (user agent, màn hình, số
    nhân, GPU).
- **Luôn mở bằng bản đã giải nén từ database**, không dùng bản vừa sinh trong bộ nhớ: Camoucat tính "muối" của danh tính từ
  chính dict này, nên dict phải giống nhau ở mọi lần mở.
- **`storage.py` là chỗ duy nhất đụng tới thư mục:**
  - `data_dir(settings, data_key)` kiểm tra `data_key` khớp `^[0-9a-f]{32}$`, và đường dẫn sau `resolve()` nằm trong
    `<SC_DATA_DIR>/profiles`;
  - `remove(...)` dùng `shutil.rmtree` sau đúng phép kiểm tra đó.
- **Xóa profile:** xóa dòng trong database trước rồi mới xóa thư mục. Xóa thư mục lỗi thì ghi log và báo, dòng đã mất là
  được (thư mục mồ côi vô hại hơn dòng trỏ tới thư mục đã mất).
- **Ranh giới module:**
  - tìm theo email Gmail hoặc host proxy: lấy danh sách id qua `filtered_ids` của module đó rồi lọc `IN (...)`;
  - ô chọn Gmail: `gmail_accounts.service` thêm `exclude_ids` vào `GmailFilter`;
  - không truy vấn thẳng bảng của module khác.
- **Một Gmail thuộc tối đa 1 profile:** ràng buộc unique ở database, và service kiểm tra trước để báo lỗi tiếng Việt.
- **Đăng ký hàm đếm** với `proxies` và `gmail_accounts` trong `register(app)`. Cơ chế chặn xóa có sẵn ở hai module đó.
- **Điểm gắn cho `browser-runtime`:**
  - `register_delete_guard(fn)`: danh sách hàm trả lý do chặn hoặc `None`;
  - `register_row_extension(RowExtension)`: tiêu đề cột và tên template; `_row.html` `include` các template đó.

  Chưa có module nào đăng ký thì bảng giữ nguyên.
- **Ô chọn proxy và Gmail:** một ô `input` có `hx-get` tới `/profiles/_proxy-options?q=` và `/profiles/_gmail-options?q=`
  (tối đa 20 kết quả). Chọn rồi thì ghi vào ô ẩn. Không thêm thư viện JS.
- **Trang chủ:** `web/routes.py` chuyển sang `/profiles` nếu người dùng có `profiles.view`.

## Task List

### Phase 1: Dữ liệu và lõi

- [x] Task 1: Model `Profile` + `ProfileGmailAccount`, migration `0006_profiles`, quyền, đăng ký module và hàm đếm
- [x] Task 2: `fingerprint.py` (sinh, nén, tóm tắt) và `storage.py` (thư mục dữ liệu an toàn)
- [x] Task 3: Service phần 1: thêm/sửa/xóa, gán proxy và Gmail, tìm và lọc, xóa nhiều
- [x] Task 4: Service phần 2: nhân bản, tạo lại fingerprint, guard, `launch_spec`, `mark_opened`, điểm gắn giao diện

### Checkpoint 1

- [ ] Gate xanh; test Linux xanh (sinh fingerprint thật trong image)

### Phase 2: Màn hình

- [ ] Task 5: `/profiles`: bảng, tìm, lọc, phân trang, menu, trang chủ chuyển hướng
- [ ] Task 6: Panel thêm/sửa với ô chọn proxy, ô chọn Gmail, khối fingerprint
- [ ] Task 7: Tạo lại fingerprint, nhân bản, xóa một và xóa nhiều

### Checkpoint 2

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh

### Phase 3: Hoàn tất

- [ ] Task 8: e2e profiles, README, đưa lên bench

### Checkpoint cuối

- [ ] Đủ 9 tiêu chí trong `SPEC-profiles.md` → Success Criteria
- [ ] Bạn soát bench rồi mới push và mở PR

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Sinh fingerprint chậm (lần đầu tải mô hình fpgen khoảng 8 giây trên máy dev) | Thấp | Image đã có mô hình; test thường dùng fingerprint mẫu; tạo profile chờ được vài giây |
| `generate_fingerprint` đổi API ở bản Camoucat sau | Thấp | Gói đã ghim `==0.5.12`; chỉ gọi ở `fingerprint.py`; có test gọi hàm thật |
| Xóa nhầm thư mục ngoài vùng dữ liệu | Cao nếu xảy ra | Kiểm tra định dạng `data_key` và đường dẫn sau `resolve()`; unit test với `..` và đường dẫn tuyệt đối |
| Database phình vì fingerprint | Thấp | Nén còn khoảng 25 KB một profile; 1.000 profile khoảng 25 MB |
| Trang chủ `/` chuyển sang `/profiles` làm vỡ test cũ giả định `/` là trang chủ | Trung bình | Đã liệt kê ở Task 5 (`test_layout`, `identity/test_flow`, `e2e/test_core_shell`, `e2e/test_identity`); e2e chạy ở Task 8 |
| Ô chọn tự làm (HTMX) khó dùng bằng bàn phím | Trung bình | Dùng `input` + danh sách nút thật (tab được), Enter chọn, có e2e |

## Open Questions

Xem `SPEC-profiles.md` → Open Questions (4 câu, đều có phương án đề xuất).
