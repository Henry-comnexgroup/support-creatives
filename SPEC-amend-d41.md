# Spec: sửa đổi D41 — nhận video thay thế của Muse, lấy lại video đã bỏ lỡ, phiên "unavailable" là Meta giữ

Trạng thái: **đã duyệt** 2026-12-26 ("Duyệt" = mọi đề xuất trong mục "Phương án sửa (đề xuất D41)" của `SPEC-amend-d40.md`).
Nhánh `vu-diep/d41-fallback-video` cắt từ origin/main `a2a61b8`. Plan `tasks/d41-plan.md`, task `tasks/d41-todo.md`.

Nguồn: lần test lại D40 trên bench (`SPEC-amend-d40.md`, mục "Kết quả gộp và test lại"), lỗi N11 và N12.

## Objective

| Lỗi | Hiện nay | Sau D41 |
|---|---|---|
| N12 | Muse không làm được cảnh người mẫu cử động nên gửi **video thay thế** (#24: cận cảnh sản phẩm; #23: bản nháp người mẫu đứng yên, có zoom, phụ đề, giọng đọc), kèm câu "công cụ … chặn/từ chối". Chữ hiện trước khi thẻ video có `src`, nên tool-muse báo từ chối và bỏ mất video. Có lúc tool-muse bỏ cuộc sau 3 lời nhắc, rồi 3 phút sau Muse mới làm xong | Thấy thẻ video đang nạp (phần tử thẻ chưa có `src`, hoặc chữ "Video duration: m:ss") thì chờ thẻ tối đa 60 giây trước khi xếp loại. Có thẻ là **nhận video**, kèm **ghi chú của Muse** hiện dưới video. Trước khi báo "không ra video sau 3 lần nhắc" thì dò lại thread một lần sau 3 phút, chỉ xem |
| N12, video đã mất | 8 việc video thất bại trên bench (job 48, 50–56 của #23, #24, #25) có thể còn video trong thread | Lệnh `python -m app.tools.muse recover-video --job <id>` dò lại đúng thread đó, chỉ xem, không tốn lượt. Có video thì video về hội thoại như mọi video khác |
| N11 | `/api/session` trả 200 + `"unavailable"` kéo dài mà tab không bị chuyển sang `auth.meta.com`: app báo "thử lại sau", Gmail vẫn "Đang dùng" | Coi là **Meta giữ tài khoản**: `Checkpoint`, Gmail sang **"Cần xác minh"** như D37, không điền mật khẩu (điền chỉ làm Meta gửi thêm mã) |

Ngoài phạm vi:
- N13 (không chia lại proxy đang quá giới hạn);
- N4 (chính sách Meta);
- lách bộ lọc an toàn của Muse: video thay thế là thứ Muse **tự** gửi, D41 chỉ không vứt nó đi.

## Spike S1, S2 (2026-12-26, thread #24 `4e3dbde4`, #23 `78eaf6d1`)

- Dấu "Video brief:" tìm đúng tin gốc trong thread (`userIdx = 1`). Thẻ video và chữ "Video duration: 0:10" hiện sau khoảng 15
  giây kể từ khi mở trang.
- **Thẻ video trên giao diện Muse hiện tại không chứa phần tử `video`**, và hàng tin chỉ có các nút React, Share, More options
  (không có "Download video"). Sau 60 giây `src` vẫn rỗng. Cuộn thẻ vào vùng nhìn thấy cũng không đổi gì. Video blob trong bảng
  `hatch-status-panel-sliding-surface` là ảnh động avatar của Muse (480×480, 5 giây), không phải video đã tạo.
- **Bấm vào thẻ** thì thẻ mới dựng `video` (blob, 10 giây, 1080×1920), và hộp xem `media-edit-composer` mở ra với nút
  "View video-quang-cao-ao-lot-10s.mp4". Mạng nhận một `video/mp4` khoảng 2,4 MB.
- Hệ quả: tool-muse chỉ nhận thẻ có `src` (`mine`), nên **không bao giờ nhận được video nào trên giao diện này**, kể cả video bình
  thường. Điều này khớp với cổng S3 (video thật) vẫn mở từ 25/12. N12 vì vậy lớn hơn "chờ thẻ 60 giây": phải **mở thẻ** để nạp
  video, rồi đọc blob trong trang (`_blob_to_file` đã có, là đường dự phòng khi không có nút Download).

## Quyết định (đã duyệt)

1. N11 = A: "unavailable" kéo dài (≥ `timing.held`) ở trình duyệt có sẵn phiên, ở cookie đã lưu hoặc dán vào, hay sau khi điền
   mật khẩu đều là `Checkpoint("unavailable")`. Test D37 "unavailable mà không chuyển trang là lỗi thường" đổi theo.
2. N12 = A: video thay thế là kết quả, kèm ghi chú. Ghi chú gồm câu khớp mẫu từ chối và câu ngay sau nó (thường là câu tả bản thay
   thế), tối đa 400 ký tự.
3. T5: có, lấy lại video đã bỏ lỡ bằng dò lại chỉ xem.
4. N13: không chia lại proxy.
5. Test lại tốn 1 lượt video trên #23 và 1 lượt trên #24.

## Giả định

- Mọi câu lệnh video tool-muse gửi đều có "Video brief:"; lời nhắc "tạo lại" thì không. Việc lấy lại tìm tin gốc trong thread bằng
  dấu đó, vì không dựng lại được câu lệnh có ngữ cảnh muse-history. Spike S1 kiểm điều này trên thread thật.
- Thẻ video của Muse là `[data-testid="hatch-chat-attachment-presentation-video"]`; `src` của `video` trong thẻ là blob, có sau
  khi dữ liệu về.
- Không đổi DB: ghi chú đi theo chữ của tin nhận; `muse_jobs.thread_url` đã có.

## Boundaries

- **Luôn làm:** TDD bằng câu thật của Muse trong `muse.log`; gate xanh trước mỗi commit; khóa bench một lệnh riêng; không in cookie.
- **Hỏi trước:** gửi Muse thật ngoài 2 lượt đã duyệt; push hay mở PR.
- **Không bao giờ:** lách bộ lọc an toàn; tự vượt checkpoint hay đọc mã email; chia lại proxy.

## Success Criteria

1. Test tool-muse:
   - chuỗi trạng thái "chữ có từ chối + Video duration, chưa có src" rồi "thẻ có src" thì việc **xong với video và ghi chú**,
     không bị từ chối;
   - không có thẻ sau 60 giây thì vẫn là từ chối như D40.
2. Test runner:
   - việc "stalled" có thread thì được dò lại chỉ xem một lần sau 180 giây;
   - lần dò thấy thẻ thì xong; không thấy thì thất bại với câu gốc cộng "(đã dò lại thread sau 3 phút)".
3. Test runner và API: `POST /jobs` có `recheck` tạo việc chỉ xem trên thread đó, không gửi gì, tìm tin bằng "Video brief:".
4. Test muse-bridge:
   - video có ghi chú thì tin nhận có thêm dòng "Muse: <ghi chú>";
   - `recover-video` đưa việc thất bại về hàng đợi với id việc mới, rồi giao như thường.
5. Test muse-login: "unavailable" kéo dài ở cả bốn chỗ (trình duyệt có sẵn, cookie lưu, cookie dán, sau mật khẩu) là
   `Checkpoint`, Gmail sang "Cần xác minh".
6. Gate đầy đủ xanh; e2e bench xanh.
7. Bench:
   - `recover-video` chạy cho 8 việc; báo bao nhiêu video lấy lại được;
   - 1 lượt video mới trên #23 và 1 trên #24 nhận được video, hoặc video thay thế có ghi chú.
