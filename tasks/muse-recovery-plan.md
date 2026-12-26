# Plan: muse-recovery (SPEC-muse-recovery.md)

## Thứ tự và phụ thuộc

```
T1 errors + bảng RECOVERIES/STEPS (thuần, không trình duyệt)
 ├─ T2 action clear_browser_cookies (độc lập T1)
 └─ T3 tách logout/reset/login thành bản "đã giữ khóa" (refactor, hành vi cũ không đổi)
        └─ T4 service.recover (cần T1, T2, T3)
              └─ T5 CLI `recover` + tài liệu
```

T2 và T3 làm song song được; còn lại tuần tự.

## Quyết định thiết kế

- **Bước = hàm nhận (app, account, runtime) và chạy trong khóa đã giữ.** `recover` giữ `_gmail_lock` một lần, mở profile một lần
  (`_profile_open`), rồi chạy từng bước qua `runtime.submit_on` trên cùng trình duyệt.
- **Bảng tên bước → hàm chạy** nằm ở `service.py` (cần app/runtime); bảng tên loại lỗi → chuỗi tên bước nằm ở `recovery.py`
  (thuần, test được không cần trình duyệt). Test bảo đảm mọi tên bước trong chuỗi đều có hàm chạy.
- **Xóa cookie DB** dùng lại phần cuối của `logout` (`_save(... cookies="", state="none")`); bước `clear_browser_cookies` xóa
  cookie context rồi cũng xóa DB (logout đã xóa, nhưng bước này không phụ thuộc logout đã chạy hay chưa).
- **Lỗi bước** → bắt ở `recover`, ghi `login_failed` với `"<nhãn bước>: <lý do>"`, ném `RecoveryFailed(step, reason)`.
  `NotLoggedIn` ở bước 1 cũng đi đường này (đúng giả định 2).
- **Rủi ro**: `login` hiện mở profile riêng và gọi `_save_live`; phải tách phần "chạy trên runtime đã mở" ra. Giảm rủi ro bằng cách
  T3 chỉ refactor và chạy lại toàn bộ test `muse_login` hiện có trước khi sang T4.

## Điểm kiểm

- Sau T3: toàn bộ test `muse_login` cũ vẫn xanh (không đổi hành vi).
- Sau T4: integration chạy đủ bốn bước trên một lần mở profile.
- Sau T5: gate (pytest muse_login + ruff) xanh; chạy tay bench theo `CLAUDE.md` (một bench, khóa bench) chỉ khi người dùng yêu cầu.
