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

## Kết quả bench và test lại (2026-12-26, 19:08–19:38)

| Bước | Kết quả |
|---|---|
| Gate nhánh D41 | app **2354 passed**, 33 skipped, coverage 97,28%; tool-muse 197 passed (198 sau T1b); ruff sạch |
| Bench | `main` local `cffb301` rồi `63cf44d` (T1b); build lại app và tool-muse; e2e **47 passed, 2 skipped** |
| `recover-video` lần 1 (job 48, 50–56) | **0/8**: tool-muse bấm thẻ ngay khi thẻ vừa hiện, Muse bỏ qua cú bấm. Tái hiện bằng `_find_msg` thật: bấm ở giây 16,2 thì 30 giây không có `src`; bấm muộn 8 giây thì 2 giây sau có `src`. Sửa **T1b** (`2b932e8`): thẻ hiện được 5 giây mới bấm, bấm lại mỗi 6 giây, tối đa 40 giây |
| `recover-video` lần 2 (sau T1b) | **6/8 lấy lại được video**, mỗi video có ghi chú của Muse: job 48 (#23, bản nháp), 52 (#25), 53 (#23), 54 và 56 (#24, cùng một file `video-quang-cao-ao-lot-10s.mp4`: Muse đăng lại cùng file ở hai thread, đã đo mã băm trong cả hai thread), 55 (#23). Job 50 và 51: thread không có thẻ video nào (đã mở kiểm), nên thất bại là đúng |
| Video mới #24 (chat 50, `test1.png`) | **Nhận được video** (1,39 MB) sau 385 giây qua đường gửi thường: tool-muse mở thẻ, đọc blob, giao vào chat. Đây là video thật đầu tiên bench nhận được (cổng S3) |
| Video mới #23 (chat 44, ảnh KB1) | Muse gửi bản nháp kèm câu "công cụ vẫn từ chối cảnh này…", nhưng **3 lần bấm thẻ đều hết 8 giây** (`Locator.click: Timeout`) trong tab đang theo dõi, nên việc bị xếp từ chối. `recover-video --job 57` sau đó lấy được video và ghi chú trong 40 giây |

### Lỗi còn lại

- **N15 (vừa), bấm thẻ không được trong tab đang theo dõi việc.** Đường dò lại trên trang vừa nạp thì bấm được (8/8 thread có
  thẻ). Tab đang theo dõi thì cú bấm của Playwright hết giờ, nhiều khả năng do một lớp khác che thẻ (bảng hoạt động trượt ra lúc
  agent làm việc). Lỗi Playwright bị cắt ở "Call log", nên không biết chắc lớp nào.
  - Đề xuất: thẻ có mà không mở được thì **không xếp loại**; xếp lại việc ở chế độ chỉ xem (như `recheck`, trang nạp mới), đường
    này đã chạy tốt trên bench.
  - Thêm: thử `dispatch_event("click")` khi bấm thường hết giờ; ghi vào log lý do Playwright đưa ra ("intercepts pointer
    events", "not visible"…) thay vì câu bị cắt.
- **N14 (thấp), ghi chú dính chữ của giao diện.** Job 52: "…khiến công cụ từ chối.Tôi có thể… 9:24 AM" (dính giờ, thiếu dấu
  cách). Đề xuất: bỏ giờ ở cuối (`\d{1,2}:\d{2} (AM|PM)`) và chèn dấu cách sau dấu câu đứng sát chữ hoa.

## Sửa N15, N14 (duyệt 2026-12-26: "Có sửa", tốn thêm 1 lượt video của #23)

Spike S5 (thread #23 `3310fcda`, mỗi cách một lần nạp trang mới, không gửi gì): thẻ không có animation, điểm giữa thẻ là nút
"Open animated video …" của chính thẻ.

| Cách mở thẻ | `video` có `src` |
|---|---|
| `click()` thường | sau 1 giây |
| `click(force=True)`: chuột thật, bỏ các kiểm tra "ổn định / nhận chuột" của Playwright | sau 1 giây |
| `dispatch_event("click")` trên thẻ, hay trên nút trong thẻ | không |

Muse cần sự kiện chuột thật, nên đường dự phòng là `force=True`, không phải `dispatch_event`.

- **T9 (N15):**
  - `_open_card`: bấm thường hết giờ thì ghi lý do Playwright đưa ra rồi bấm `force=True`. Lý do chỉ gồm các dòng đã biết trong
    Call log ("intercepts pointer events", "element is not stable/visible/enabled", "outside of the viewport"); `redact()` vẫn cắt
    cả Call log vì có thể chứa header Cookie.
  - Lần bấm tính từ lúc bấm xong, nên một lần bấm chậm không kéo theo cú bấm lại ngay.
  - `_visit`: thẻ chờ mở quá `CARD_OPEN_SEC` trên một lần nạp trang thì **không xếp loại** theo chữ (đã có thẻ là đã có video).
    Lần nạp đầu: rời tab, thăm lại trên trang mới. Sau `CARD_LOADS` (2) lần nạp vẫn không mở được: `WaitedTooLong`, runner dò lại
    chỉ xem một lần (trang mới, đường đã lấy được 8/8 thẻ ở T8).
  - Dò lại (`_begin_retry`) thấy thẻ có mà không mở được: `WaitedTooLong` "có thẻ video mà không mở được", **không** nhắn tạo
    lại (nhắn tạo lại là tốn lượt cho một video đã có) và không báo "Muse vẫn chưa trả video".
- **T10 (N14), ghi chú:**
  - chèn dấu cách sau dấu câu dính liền chữ hoa ("từ chối.Tôi" thành "từ chối. Tôi") trước khi tách câu;
  - giờ của giao diện ("9:24 AM") không phải câu sau, và bị bỏ khỏi ghi chú;
  - lấy câu từ chối **cuối cùng trước dòng "Video duration"**, tức câu của tin có video. Job 52 có câu từ chối ở tin trước của
    Muse ("…khiến công cụ từ chối"), còn tin có video nói "…đã bị công cụ chặn…" rồi tả bản thay thế ("Nên mình làm cho bạn một
    bản quảng cáo khác…"). Câu sau dòng "Video duration" là gợi ý trả lời của Muse, không tính.
- **T11:** bench, e2e, 1 lượt video trên #23 (chat 44) qua đường gửi thường: nhận video hoặc video thay thế có ghi chú; log có lý
  do nếu cú bấm thường hỏng.

### Kết quả N15, N14 (2026-12-26, 19:50–20:55)

| Bước | Kết quả |
|---|---|
| Gate | tool-muse **207 passed** (T9 203, T10 206, T11 207), ruff sạch; app **2354 passed**, 33 skipped, coverage 97,27% |
| Bench | `main` local `6db17dc` (T9, T10) rồi `7d241d1` (T11); build lại tool-muse; e2e **47 passed, 2 skipped** cả hai lần |
| Video mới #23 (chat 44, job 60, thread `0d35d35c`) | **Nhận được video qua đường gửi thường** sau 160 giây (720×1280, 10 giây, 1,0 MB). Lần này cú bấm thường mở được thẻ ngay (log không có dòng "bấm thường … không được"), nên chưa cần đến bấm force hay thăm lại trang mới |
| Ghi chú của job 60 | Muse gửi **bản nháp thay thế** kèm câu "Công cụ tạo chuyển động vẫn từ chối cảnh này, nên đây là bản nháp…", nhưng tin trong chat 44 **không có ghi chú**: mẫu chỉ biết "công cụ tạo video/ảnh". Sửa **T11** (`f0e0774`): thêm "tạo chuyển động", test bằng câu thật. Tin đã giao của job 60 giữ nguyên |

Còn lại:

- N15 không tái hiện trong lượt này. Đường bấm force đã được kiểm bằng spike S5 (trang mới) và test; nguyên nhân hết giờ trong tab
  đang theo dõi vẫn chưa biết, lần sau gặp thì `muse.log` có dòng lý do của Playwright.
