# Implementation Plan: gmail-accounts (support-creatives)

Spec: `SPEC-gmail-accounts.md` (đã duyệt 2026-12-24). Bản đồ: `CAPABILITY-MAP.md` (D16). Chi tiết từng task: `tasks/todo.md`.
Plan cũ: `tasks/archive/`. Trạng thái: **code xong, đang ở bench chờ bạn soát** (chưa push).

## Overview

Thêm kho tài khoản Gmail (chỉ lưu trữ, D7):

- thêm, sửa, xóa; dán danh sách `email|mật khẩu` để nhập một lần;
- đổi trạng thái và xóa hàng loạt;
- panel thông tin đăng nhập: mật khẩu, mã 2FA tự đổi theo chu kỳ 30 giây, mã dự phòng, mỗi thứ sao chép được;
- hàm cho `profiles` dùng sau này (lấy tài khoản, chặn xóa tài khoản đang gán).

Làm trong worktree `D:\support-creatives-gmail`, nhánh `feat/gmail-accounts`, xếp chồng lên `feat/proxies`. PR sẽ có nhánh
đích là `feat/proxies`; khi các PR trước merge thì rebase `--onto`.

## Architecture Decisions

- **Đi theo khuôn của `proxies`:** model + service + routes + template, panel bên phải, bảng tự làm mới qua sự kiện
  `gmailChanged`, chọn nhiều dòng bằng thanh `bulk-bar` có sẵn. Không thêm thư viện.
- **Chép, chưa gom phần giống `proxies`:** `register_usage_counter` và khung nhập hàng loạt chỉ khoảng chục dòng. Khi
  `profiles` là nơi dùng thứ ba thì mới cân nhắc gom thành helper chung.
- **TOTP là hàm thuần** trong `totp.py`:
  - `normalize(secret)` bỏ dấu cách, đổi chữ hoa, kiểm tra base32, sai thì báo lỗi tiếng Việt;
  - `code(secret, at)` trả 6 số; `seconds_left(at)` trả số giây còn lại của chu kỳ;
  - giờ lấy qua `totp.now()` để test đặt được thời điểm (thời điểm 59 của RFC 6238).
- **Ô mã 2FA tự đổi:**
  - server trả một đoạn HTML có `hx-trigger="load delay:<số giây còn lại>s"` để tự lấy mã mới đúng lúc hết chu kỳ;
  - số giây hiển thị do `app.js` đếm lùi mỗi giây (`data-countdown`), không gọi server;
  - đóng panel thì đoạn HTML bị gỡ, htmx tự thôi gọi.
- **Bí mật chỉ đi qua panel thông tin đăng nhập** (`gmail.reveal`, `Cache-Control: no-store`). Bảng và panel sửa không bao
  giờ chứa bí mật; panel sửa chỉ hiện chữ "Đã lưu".
- **Sửa bí mật:** ô để trống là giữ nguyên; ô "Bỏ giá trị đang lưu" (khóa 2FA, mã dự phòng) xóa giá trị. Mật khẩu bắt
  buộc nên không bỏ được.
- **Sao chép có đường dự phòng:** Clipboard API chỉ chạy trên HTTPS hoặc localhost. Ngoài hai trường hợp đó, `app.js` chép
  qua một `textarea` tạm và `document.execCommand("copy")`. Nút sao chép ở trang proxy cũng hưởng luôn.
- **Đọc dòng dán** là hàm thuần `parse_line(line)`: email kết thúc ở ký tự đầu tiên thuộc `|` `:` `;` `,` hoặc tab; phần còn
  lại là mật khẩu. Kiểm tra trùng bằng một truy vấn lấy các email đã có, cộng một tập email đã gặp trong lần dán.
- **Kiểm tra email:** một `@`, phần trước không rỗng và không có khoảng trắng hay dấu ngăn, tên miền có dấu chấm; tối đa
  254 ký tự; lưu chữ thường.
- **Route đồng bộ** (không có việc mạng), giống phần thêm/sửa của `proxies`.

## Task List

### Phase 1: Dữ liệu và hàm lõi

- [x] Task 1: Model `GmailAccount`, migration `0004_gmail_accounts`, quyền, đăng ký module
- [x] Task 2: Hàm thuần: TOTP và đọc dòng dán
- [x] Task 3: Service: thêm/sửa/xóa, mã hóa bí mật, nhập hàng loạt, đổi trạng thái hàng loạt, xem bí mật, đếm profile đang
      dùng, lọc

### Checkpoint 1

- [x] Gate xanh

### Phase 2: Màn hình

- [x] Task 4: `/gmail`: bảng, tìm, lọc, phân trang, menu
- [x] Task 5: Panel thêm/sửa, xóa một tài khoản
- [x] Task 6: Panel thông tin đăng nhập, ô mã 2FA tự đổi, sao chép có đường dự phòng
- [x] Task 7: Panel dán danh sách
- [x] Task 8: Chọn nhiều dòng: đổi trạng thái, xóa

### Checkpoint 2

- [x] Gate xanh, coverage ≥ 80%; test Linux xanh

### Phase 3: Hoàn tất

- [x] Task 9: e2e Gmail, README, đưa lên bench, chuẩn bị PR

### Checkpoint cuối

- [x] Đủ 8 tiêu chí trong `SPEC-gmail-accounts.md` → Success Criteria
- [ ] Bạn soát bench rồi mới push và mở PR

## Risks and Mitigations

| Rủi ro | Mức | Cách xử lý |
|---|---|---|
| Bí mật lọt ra bảng, panel sửa, thông báo lỗi hoặc log | Cao | Test integration tìm chuỗi bí mật trong mọi trang không phải panel đăng nhập và trong log (`caplog`); `repr(GmailAccount)` không có bí mật; form lỗi không trả lại ô bí mật đã gõ |
| Nút sao chép không chạy khi mở app qua `http://<IP LAN>` | Trung bình | Đường dự phòng `execCommand`; e2e chạy trên `localhost` nên kiểm tra thêm bằng tay qua IP máy |
| Mã 2FA lệch vì đồng hồ server sai | Thấp | Container dùng đồng hồ máy chủ; README ghi cần đồng bộ giờ (NTP) |
| Ô mã 2FA cứ gọi server mãi khi panel mở | Thấp | Mỗi 30 giây một request nhỏ; đóng panel là dừng |
| Migration `0004` nối sau `0003` của nhánh `feat/proxies`; thứ tự merge PR đổi thì sai chuỗi | Thấp | PR xếp chồng đúng thứ tự; nếu đổi thì sửa `down_revision` |
| Nhập 5.000 dòng chậm vì mã hóa từng mật khẩu | Thấp | Fernet mã hóa nhanh; một truy vấn lấy email đã có; một lần commit |

## Open Questions

Không còn.
