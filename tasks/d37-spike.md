# Spike S6 (D37): Camoucat trên Xvfb của app, x11vnc phục vụ màn hình đó

Ngày 2026-12-26. Chạy trong container bỏ đi dựng từ image bench `support-creatives:runtime` (`docker run --rm`, không publish
cổng). Gói `xvfb x11vnc` (và `x11-utils` để đo) được cài tạm bằng root. Script nháp ở chat-scratch `d37/s6.py`, không vào repo.
Không đi qua proxy, chỉ mở trang dựng sẵn. Container bench không bị đụng tới.

## Kết quả

**(a) Camoucat có cửa sổ trên Xvfb do app chạy: được.**
- Xvfb chạy bằng `-displayfd`, báo số màn hình sau khoảng 0,1–0,4 giây.
- `AsyncNewBrowser(..., headless=False, virtual_display=":N", fingerprint=<vân tay app sinh>)` mở trong khoảng 3–5 giây.
- Hai lần đo:

| Xvfb | Vân tay (screen / window.outer) | Trong trang (screen / outer) | Cửa sổ X (`xwininfo`) |
|---|---|---|---|
| 1280×1024 (bằng vân tay) | 1280×1024 / 1296×1000 | **1366**×1024 / 1296×976 | 1296×976+0+0, **rộng hơn màn hình 16 px** |
| 1920×1080 (cố định) | 1920×1080 / 1936×1056 | 1920×1080 / 1920×1032 | 1920×1032+0+0, vừa màn hình |

- Màn hình ảo vừa khít vân tay thì cửa sổ (vân tay cho rộng hơn màn hình) tràn ra ngoài, và Camoucat đổi `screen.width` thành 1366,
  tức là profile báo khác vân tay đã lưu.
- **Kết luận: dùng màn hình ảo cố định 1920×1080.** App đã giới hạn vân tay tối đa 1920×1080 (`profiles/fingerprint.py`), nên màn
  hình ảo luôn lớn bằng hoặc hơn màn hình giả. Đây đúng là tình huống của chế độ `window` trên một màn hình Full HD.

**(b) x11vnc phục vụ được.**
- `x11vnc -display :N -localhost -rfbport P -shared -forever -nopw -quiet` nghe sau khoảng 0,1 giây.
- Client Python tối thiểu đọc được dòng chào `RFB 003.008`, kiểu bảo mật `[1]` (None), kết quả 0, và ServerInit có kích thước
  bằng Xvfb.
- Một khung hình Raw lấy qua RFB (1920×1080, ghi ra PNG ở chat-scratch `d37/out/s6-frame.png`) hiện đủ cửa sổ Camoucat: thanh
  tab, ô địa chỉ, nội dung trang.

**(c) Chi phí.**
- Gói `xvfb x11vnc`: tải 10,3 MB, cài thêm **20,4 MB** (27 gói mới), dưới mức ước 30–40 MB của spec.
- RSS khi có một trình duyệt (Xvfb 1280×1024): Xvfb khoảng 86 MB, x11vnc khoảng 22 MB, tức **khoảng 108 MB** mỗi trình duyệt
  stream. Spec ước 30–60 MB là thấp; con số đúng được sửa vào spec. Vẫn nhỏ so với khoảng 1 GB của chính trình duyệt.
- Khởi động: Xvfb dưới 0,5 giây, x11vnc khoảng 0,1 giây.

**(d) Đóng trình duyệt.** Sau `context.close()`, Xvfb và x11vnc vẫn chạy. App phải tự tắt chúng. SIGTERM tắt được cả hai (Xvfb
mã 0, x11vnc mã 2).

**(e) Không có trình quản lý cửa sổ.**
- Cửa sổ chính nằm ở `+0+0`.
- Popup `window.open(…, 'width=400,height=300')` mở được, nằm ở `0,0`, cỡ 400×341, đè lên góc trên trái cửa sổ chính.
- Không có thanh tiêu đề, nên người dùng không bấm X đóng cửa sổ được; đóng tab cuối thì trình duyệt đóng. Đủ cho việc xác minh,
  nên chưa thêm trình quản lý cửa sổ.

## Thay đổi cho spec và plan

- Spec giả định 9 và 10: màn hình ảo cố định 1920×1080, không lấy theo vân tay; RAM khoảng 110 MB mỗi trình duyệt stream; image
  thêm khoảng 20 MB.
- Plan và todo, T7: `StreamDisplays.start(profile_id)` không nhận kích thước; hằng `STREAM_SCREEN = (1920, 1080)`.
- Camoucat vẫn ghi `LeakWarning` "Passing your own fingerprint …" như mọi lần mở hiện nay. Launcher đã chuyển cảnh báo này vào log.

Checkpoint 0: đạt, làm tiếp Phần C.
