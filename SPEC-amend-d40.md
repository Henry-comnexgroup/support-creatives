# Spec: sửa đổi D40 — sửa các lỗi của đợt khảo sát `import_email.txt` (2026-12-26)

Trạng thái: **đã duyệt** 2026-12-26 cùng plan (`tasks/d40-plan.md`, `tasks/d40-todo.md`). Người dùng trả lời "Duyệt", tức nhận mọi đề xuất ở câu hỏi mở 1–5 của plan: N7 cắt từ F2; `SC_PROXY_EXIT_COUNTRIES` (bench `US`); test lại tốn 1 video #23, 1 video #24, 1 lần đăng nhập #22; N6 không chụp ảnh; hỏi trước khi push/PR. Nhánh `vu-diep/d40-survey-fixes`,
cắt từ origin/main `72535c5`.

Nguồn: báo cáo "Kết quả khảo sát" trong `SPEC-survey-import-email.md`, ở worktree `import-email-và-test-lại`. Người dùng
nói: "Lên plan sửa lỗi đấy. Sau khi sửa xong thì test lại lỗi đấy." Spec này lấy các đề xuất của báo cáo làm yêu cầu, và chỉ
ghi phần thay đổi. Quy ước chung theo `SPEC-core.md`; phần tool-muse theo `SPEC-tool-muse.md`; phần đăng nhập theo
`SPEC-muse-login.md`.

## Objective

Lỗi của Muse phải được báo **nhanh và đúng**, và lỗi đăng nhập phải **chẩn đoán được**. Cụ thể:

| Lỗi | Hiện nay (bench 2026-12-26) | Sau D40 |
|---|---|---|
| N1 | Công cụ video từ chối ("*the tool rejected the same scene again*", "*công cụ vẫn từ chối cảnh chuyển động này*") nhưng tool-muse vẫn nhắc đủ 3 lần, mất 16–31 phút, rồi báo "Muse không ra video sau 3 lần nhắc" | Nhận ra ngay lần đọc đầu, không nhắc. Người dùng thấy câu chặn an toàn của D39 ("…đổi sang ảnh sản phẩm không có người…") |
| N2 | Câu báo trích 160 ký tự đầu ("…đang được tạo…") nên đọc như đang tạo; câu đầy đủ và thread không được lưu ở đâu | Trích đúng câu đã khớp; log tool-muse ghi câu trả lời đầy đủ (đã che) và URL thread của mọi việc thất bại |
| N3 | Quá 20 phút thì chạy lại cả việc ("thử lại (1/4)"), mở thread mới, có thể tốn thêm lượt video | Việc đã có thread: dò lại đúng thread đó một lần rồi báo lỗi; không mở lượt mới |
| N8 | Tiến độ tụt từ 44–85% về 10% sau mỗi lời nhắc | Trong một lượt chạy, tiến độ không giảm; dòng trạng thái ghi "nhắc lại n/3" |
| N6 | "Đăng nhập Muse chưa xong sau 60 giây", không biết tab đang ở đâu | Câu lỗi kèm host + đường dẫn của tab (bỏ query) và tiêu đề trang |
| N9 | e2e bị dừng giữa chừng để lại proxy "Hỏng …" trên bench | e2e dọn các dòng của e2e lúc bắt đầu; dọn trong `finally` lúc kết thúc |
| N7 | Gán proxy không xét nước ra: 3 Gmail lên proxy UA và cả 3 hỏng | Chỉ tự gán proxy thuộc các nước ra được phép (`SC_PROXY_EXIT_COUNTRIES`); để trống thì như cũ |

Ngoài phạm vi: N4 (chính sách Meta: video người mặc đồ lót), N5 (nhập mã email bằng tay cho #19–#21), cổng proxy 20300. Không
sửa bằng code.

## Giả định (sửa nếu sai)

1. Các mẫu câu mới của N1 vào `SAFETY_RE`, nên muse-bridge hiện câu `SAFETY` của D39 mà không phải sửa muse-bridge.
   "Video vẫn không tạo được từ ảnh tham chiếu" là lời báo hỏng, không chắc là bộ lọc an toàn, nên vào `REFUSAL_RE`.
2. Không đổi DB: N2 ghi câu đầy đủ vào log tool-muse, không thêm cột vào `muse_jobs`.
3. N6 chỉ ghi chữ (host + đường dẫn + tiêu đề), **không chụp ảnh**: ảnh trang đăng nhập có thể lộ email, và phải chọn chỗ lưu.
4. N7 nằm ở nhánh riêng `vu-diep/d40-proxy-country`, **cắt từ `vu-diep/antidetect-proxy-cap` (F2)**, vì F2 viết lại
   `pick_proxies`. PR đi sau PR của F2. Đây là ngoại lệ của luật "cắt từ origin/main", cần duyệt.
5. Trên bench đặt `SC_PROXY_EXIT_COUNTRIES=US`. Proxy ngoài danh sách vẫn gán tay được.

## Boundaries

- **Luôn làm:** viết test trước (TDD), dùng đúng các câu thật của Muse trong báo cáo, kèm câu đối chứng không phải từ chối;
  gate xanh trước mỗi commit; lấy khóa bench bằng một lệnh riêng; không in mật khẩu hay cookie.
- **Hỏi trước:** mọi lần gửi Muse thật hay đăng nhập Meta thật ngoài những lần đã ghi ở phần test lại; push hay mở PR.
- **Không bao giờ:** lách bộ lọc an toàn của Muse; tự vượt checkpoint hay đọc mã từ hộp thư; mở profile #7–#14; sửa code ở
  worktree khảo sát.

## Success Criteria

1. Test đơn vị: 3 câu thật của N1 cho `reply_kind == "refusal"`, và lỗi bắt đầu bằng `SAFETY_PREFIX`. Các câu tiến độ
   ("Video … đang được tạo …", "Recreating video") và "chất liệu an toàn cho da" thì không.
2. Test đơn vị: lỗi "từ chối" trích câu chứa chỗ khớp, tối đa 300 ký tự; log ghi câu đầy đủ và URL thread.
3. Test runner: quá giờ chờ với việc đã có thread thì không quay về `queued` (không thấy "thử lại (n/4)"); việc chưa có thread
   thì vẫn như cũ.
4. Test runner: chuỗi tiến độ 44 → 10 sau lời nhắc vẫn hiện 44.
5. Test đơn vị muse-login: hết 60 giây thì `LoginFailed` có dạng "… (tab ở facebook.com/login/…, «tiêu đề»)", không có query.
6. Test đơn vị autosetup (nhánh N7): với `SC_PROXY_EXIT_COUNTRIES=US`, proxy UA không bao giờ được chọn; danh sách trống thì
   chọn như F2.
7. Gate đầy đủ xanh (app + tool-muse + ruff). e2e toàn bộ trên bench xanh sau khi merge.
8. **Test lại trên bench** (xem plan, T10): N1/N2/N8 ra lỗi trong vòng 5 phút với câu `SAFETY`, không nhắc; N6 có tab trong
   câu lỗi; N7 Gmail giả không vào proxy UA; N9 dòng "Hỏng" giả bị dọn.

## Open Questions

Xem `tasks/d40-plan.md`, mục "Câu hỏi mở".
