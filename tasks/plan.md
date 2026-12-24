# Implementation Plan: xpaths (support-creatives)

Spec: `SPEC-xpaths.md` (đã duyệt 2026-12-25). Bản đồ: `CAPABILITY-MAP.md` (D17). Chi tiết từng task: `tasks/todo.md`.
Plan cũ: `tasks/archive/`. Trạng thái: **code xong, đang ở bench chờ bạn soát** (chưa push).

## Overview

Thêm kho XPath cho phần tự động hóa trình duyệt, chỉ admin dùng:

- thêm, sửa giá trị, xóa; mã định danh cố định không đổi được;
- kiểm tra giá trị là XPath 1.0 hợp lệ khi lưu;
- lịch sử đổi giá trị, "Dùng lại" giá trị cũ;
- hàm `get_xpath` / `get_xpaths` cho `browser-runtime` dùng sau này.

Làm trong worktree `D:\support-creatives-xpaths`, nhánh `feat/xpaths`, xếp chồng lên `feat/gmail-accounts`. PR sẽ có nhánh
đích là `feat/gmail-accounts`; khi các PR trước merge thì rebase `--onto`.

## Architecture Decisions

- **Đi theo khuôn của `proxies` và `gmail-accounts`:** model + service + routes + template, panel bên phải, bảng tự làm mới
  qua sự kiện `xpathsChanged` (tên không có dấu `:` vì htmx).
- **Kiểm tra làm sớm (Phase 1)** vì `lxml` là thư viện mới duy nhất và là phần rủi ro nhất: cài được trong image Linux không,
  và có bắt đúng các ca đã thử không (đã thấy một ca: hàm nằm trong `[...]` không bị bắt khi chạy thử trên tài liệu rỗng).
- **`validation.py` là hàm thuần:**
  - `validate_code(code)` trả mã đã chuẩn hóa hoặc ném `XPathCodeError` (tiếng Việt);
  - `validate_value(value)` biên dịch bằng `lxml` (chỉ biên dịch, không chạy) để bắt lỗi cú pháp, rồi đọc biểu thức đã bỏ
    phần trong dấu nháy để tìm hàm ngoài XPath 1.0, tiền tố, biến; ném `XPathValueError` kèm lý do dễ hiểu. Không chạy thử
    trên tài liệu mẫu vì hàm trong `[...]` chỉ bị tra khi có phần tử khớp.
- **Mã định danh không đổi được:** form sửa không có ô mã, và route sửa không đọc trường `code` nên gửi kèm mã khác cũng bị
  bỏ qua; `update_xpath` không nhận mã.
- **Ghi lịch sử cùng giao dịch với thay đổi giá trị** (một `commit`), để không có giá trị nào đổi mà thiếu dòng lịch sử.
  Lúc tạo ghi dòng đầu; lúc sửa chỉ ghi khi giá trị khác giá trị đang có.
- **"Dùng lại" đi qua cùng đường với "Sửa"** (`revert_xpath` gọi `update_xpath` với giá trị cũ), nên được kiểm tra lại bằng
  `lxml` và ghi dòng lịch sử mới như mọi lần đổi.
- **Tên người sửa:** `xpaths` không truy vấn thẳng bảng `users` (ranh giới module). Thêm vào identity một hàm đọc nhỏ
  `service_users.display_names(db, ids) -> dict[int, str]`; `xpaths.service` gọi hàm đó.
- **Nhóm tính từ mã** (`code.partition(".")[0]`), không có cột riêng. Danh sách nhóm cho bộ lọc lấy bằng một truy vấn
  `SUBSTR` trên cột `code`.
- **`get_xpath` đọc database mỗi lần gọi**, không có cache: SQLite cục bộ đủ nhanh, và sửa giá trị có hiệu lực ngay (tiêu chí 3).
- **Admin-only qua quyền không có `default_roles`**, không cần mã đặc biệt: admin có mọi quyền (`ALL`).
- **Menu ở nhóm `admin`** của thanh bên, `order=30` (sau Tài khoản, Nhóm quyền).
- **Icon `history`** lấy từ `lucide-static` 1.96.0, cùng phiên bản các icon có sẵn; cập nhật `LICENSES.md` nếu cần.

## Task List

### Phase 1: Dữ liệu và phần rủi ro

- [x] Task 1: Model `XPath` + `XPathRevision`, migration `0005_xpaths`, quyền, đăng ký module
- [x] Task 2: Thư viện `lxml`, `validation.py`: mã định danh và kiểm tra giá trị
- [x] Task 3: Service: thêm/sửa/xóa, lịch sử, "Dùng lại", `get_xpath`/`get_xpaths`, tìm và lọc; hàm `display_names` ở identity

### Checkpoint 1

- [x] Gate xanh; test Linux xanh (image cài được `lxml`)

### Phase 2: Màn hình

- [x] Task 4: `/xpaths`: bảng, tìm, lọc nhóm, phân trang, menu
- [x] Task 5: Panel thêm/sửa, xóa một XPath
- [x] Task 6: Panel lịch sử và "Dùng lại"

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%; test Linux xanh

### Phase 3: Hoàn tất

- [x] Task 7: e2e xpaths, README, đưa lên bench, chuẩn bị PR

### Checkpoint cuối

- [x] Đủ 8 tiêu chí trong `SPEC-xpaths.md` → Success Criteria
- [ ] Bạn soát bench rồi mới push và mở PR

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| `lxml` không cài được trong image Linux hoặc làm image phình | Trung bình | Task 2 thêm thư viện; Checkpoint 1 build image test và chạy; lockfile ghim bản có wheel |
| `lxml` nhận một biểu thức mà trình duyệt từ chối (hoặc ngược lại) | Thấp | Spec đã nói chỉ kiểm tra cú pháp XPath 1.0; test có danh sách XPath thường dùng của Google và các hàm XPath 2.0 bị từ chối; không hứa tìm ra phần tử |
| Admin lưu nhầm giá trị làm hỏng tự động hóa | Trung bình | Lịch sử giữ mãi và "Dùng lại" một thao tác; mọi lần đổi đều có người và giờ |
| Hai admin sửa cùng lúc, lần lưu sau đè lần trước | Thấp | Chấp nhận ở v1 (spec); cả hai giá trị đều có trong lịch sử |
| Sửa thêm vào module identity (hàm `display_names`) | Thấp | Chỉ thêm một hàm đọc, có test riêng; không đổi hành vi cũ |
| Icon `history` không lấy được từ `lucide-static` | Thấp | Dùng icon có sẵn thay thế (`refresh-cw` hoặc `eye`) và ghi chú |
| Migration `0005` nối sau `0004` của nhánh `feat/gmail-accounts`; thứ tự merge PR đổi thì sai chuỗi | Thấp | PR xếp chồng đúng thứ tự; nếu đổi thì sửa `down_revision` |

## Open Questions

Không còn.
