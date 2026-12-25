# Implementation Plan: xpaths, mã định danh tự sinh (support-creatives)

Spec: `SPEC-xpaths.md` → "Sửa đổi 2026-12-25" (**đã duyệt 2026-12-25**, ghi ở D17). Chi tiết từng task:
`tasks/xpaths-auto-code-todo.md`. Trạng thái: **đã duyệt**.

Plan nằm ở `tasks/xpaths-auto-code-*.md`. `tasks/plan.md`/`tasks/todo.md` là của `profiles`, nhánh bên dưới.

## Overview

Panel "Thêm XPath" không còn ô gõ mã. Mã sinh từ nhóm + mô tả, trùng thì thêm `_2`, `_3`…, và mã đã cấp không bao giờ cấp
lại, kể cả sau khi xóa.

Làm trong worktree `D:\support-creatives-xpaths-autocode`, nhánh `feat/xpaths-auto-code`, cắt từ `feat/profiles`. Lý do
cắt từ đó: migration `0007_xpath_codes` phải nối sau `0006_profiles`. Nhánh này là anh em với `feat/browser-runtime`
(cũng cắt từ `feat/profiles`, không có migration), nên hai nhánh không chờ nhau.

PR sau này: `feat/xpaths-auto-code` → `feat/profiles`. Không đụng PR #5, nhánh profiles hay nhánh runtime.

## Architecture Decisions

- **Hàm thuần `slugify_description(text) -> str`** trong `validation.py`: bỏ dấu (NFD, bỏ dấu kết hợp, `đ` → `d`), thường
  hóa, nối bằng `_`, cắt 40 ký tự ở ranh giới `_`, rỗng thì `xpath`. Thêm `validate_group(group) -> str`.
- **`propose_code(db, group, description) -> str`** trong `service.py`: mã đầu tiên trong `base`, `base_2`, `base_3`… chưa có
  trong `xpath_codes`. Dùng cho cả bản xem trước lẫn lúc lưu.
- **`create_xpath`**:
  1. kiểm tra nhóm, mô tả, giá trị;
  2. `propose_code`;
  3. thêm `XPathCode` và `XPath` trong cùng một giao dịch;
  4. `IntegrityError` thì rollback và thử lại từ bước 2, tối đa 20 lần, rồi mới báo lỗi.

  `XPathForm` bỏ `code`, thêm `group`.
- **Model `XPathCode`** (`xpath_codes`: `code` primary key, `issued_at`) không có khóa ngoại tới `xpaths`. Xóa XPath không
  xóa dòng này.
- **Migration `0007_xpath_codes`**: tạo bảng và chép `code` của mọi dòng `xpaths` đang có. `downgrade` xóa bảng.
- **Xem trước:** `GET /xpaths/_code-preview?group=&description=` (`xpaths.manage`) trả đoạn HTML chứa mã dự kiến. Ô nhóm và
  ô mô tả gọi nó bằng `hx-trigger="input changed delay:300ms"`. Nhóm sai dạng thì hiện câu lỗi thay cho mã.
- **Gợi ý nhóm:** `<datalist>` lấy các nhóm đang có (đã có hàm tính nhóm cho bộ lọc).

## Task List

- [x] Task 1: Lõi: `slugify_description`, `validate_group`, `XPathCode`, migration `0007`, `propose_code`, `create_xpath` mới
- [x] Task 2: Panel thêm: ô nhóm (datalist), mô tả bắt buộc, mã xem trước chỉ đọc, thông báo nêu mã vừa cấp
- [x] Task 3: e2e xpaths sửa theo luồng mới, README mục XPath, đưa lên bench

### Checkpoint cuối

- [ ] Gate xanh, coverage ≥ 80%; test Linux xanh (migration chạy trong image)
- [ ] Success Criteria 1 của `SPEC-xpaths.md` (bản đã sửa) đạt trên bench
- [ ] Bạn soát bench rồi mới push và mở PR

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Hai nhánh anh em (runtime và nhánh này) cùng merge vào `main` của bench, xung đột ở `CAPABILITY-MAP.md` hoặc README | Thấp | Nhánh này chỉ sửa dòng D17 (không thêm dòng ở cuối bảng D) và mục XPath của README |
| Test cũ của xpaths gửi `code` khi thêm | Chắc chắn | Task 1 và 2 sửa các test đó theo luồng mới; test `get_xpath`, sửa, xóa, lịch sử giữ nguyên |
| Mô tả rất dài hoặc toàn ký hiệu | Thấp | Cắt 40 ký tự; rỗng thì dùng `xpath` |
| Có migration khác cũng lấy số `0007` | Thấp | Hiện chỉ nhánh này có migration mới; runtime không có migration |
