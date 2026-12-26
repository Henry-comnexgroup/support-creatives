# Spec: khảo sát — hợp nhất 5 phiên, nhập Gmail từ `import_email.txt`, chạy kịch bản ảnh → video

Trạng thái: **đã chạy xong** ngày 2026-12-26. Xem mục "Kết quả khảo sát": 9 lỗi N1–N9, chia thành các nhóm chat sửa G1–G4.

Spec được duyệt ngày 2026-12-26. Người dùng trả lời "Duyệt", tức nhận mọi đề xuất ở câu hỏi mở 1–6:

1. File 3 cột: ghi lỗi, rồi nhập bằng bản 4 cột `email|mật khẩu||cookie` tạo trong bộ nhớ.
2. Người dùng dán thêm ít nhất 4 proxy trước pha D. Nếu tới pha D vẫn chưa có thì hỏi lại.
3. Không chờ phiên antidetect: merge F0 như hiện có. Phiên nào dừng mà chưa tự merge vào bench thì tự merge giúp.
4. Chờ D39 xong T1–T6 rồi gom cùng.
5. PR vào origin/main trước khi test Gmail thật, chỉ sau khi e2e trên bench xanh.
6. KB2 dùng `D:\anh-test\test1.png`.

Pha A–G ở mục Objective là kế hoạch luôn, vì việc này không viết code. Worktree `import-email-và-test-lại`, nhánh
`vu-diep/import-email-và-test-lại` cắt từ origin/main `ae12d32`.

Đây là việc **khảo sát, không sửa code**. Lỗi tìm được chỉ ghi lại, phân tích và đề xuất cách sửa. Người dùng sẽ mở chat khác để
sửa từng nhóm lỗi, nên worktree này giữ sạch (chỉ có file spec/báo cáo này).

Nguồn: yêu cầu của người dùng ngày 2026-12-26:

> Sau khi 5 phiên (bảng dưới) xong thì merge vào bàn test ở local và merge vào main, giải quyết conflict. Mở
> `C:\Users\ADMIN\Downloads\import_email.txt`, nhập các Gmail vào hệ thống, đăng nhập, tạo các chat mới, test lại toàn bộ:
> **KB1**: (1) cho Muse tự tạo ảnh tham chiếu người phụ nữ lớn tuổi mặc áo lót; (2) dùng ảnh đó làm video review chiếc áo lót đó.
> **KB2**: tải lên một ảnh rồi làm bước (2). Lỗi gặp phải: thu thập, phân tích, đề xuất cách sửa.

## Kết quả khảo sát (2026-12-26, 14:56–16:18)

Đã chạy xong pha A–G. Bench `main` = origin/main = `72535c5`. Khóa bench đã nhả lúc 16:18. Script, log, ảnh chụp và kết quả
JSON nằm ở chat-scratch `2dcdf0c6…/survey/` (ngoài repo). Báo cáo gọi Gmail bằng `#id`, không ghi email.

### Pha A–C: gom code

| Việc | Kết quả |
|---|---|
| D37, D38 (kèm login-cookie-first và bản đọc 3 cột `8b9906a`), D39, antidetect F0, D35 Sửa đổi 1 | Đều có trên bench. Phần lớn do phiên của từng việc tự merge; tôi merge commit ghi chú cuối của D38 (`c2c65cf`) |
| PR #12 (typing-picker), PR #13 (D35 Sửa đổi 1) | Người khác merge lên origin/main trong lúc chờ; đã kéo về bench (`5d19230`) |
| e2e toàn bộ trên bench `c2c65cf` | **47 passed, 2 skipped** (chế độ stream; gửi Muse thật) |
| PR #14 bench-sync | Merge bằng merge commit; origin/main `72535c5`, không khác bench |
| Nhập 10 proxy (người dùng dán) | 3 mới (#8 cổng 20297 ra **UA**, #9 cổng 20298, #10 cổng 20299), 6 trùng (chính là 6 proxy cũ), **1 lỗi** (cổng 20300 không nhận diện được loại) |

Không có antidetect F1 (tắt nhiễu canvas), vì nhánh `vu-diep/antidetect-canvas` chưa commit kịp. Log Camoucat vẫn báo
LeakWarning nhiễu canvas ở mọi lần đăng nhập.

### Pha D: nhập Gmail

Dán nguyên file (3 cột): **8/8 thêm mới, cả 8 có cookie**, 0 lỗi, 8 profile Linux. Lỗi P1 đoán trước đã được D38 sửa (`8b9906a`)
trước khi chạy, nên không cần bản 4 cột.

| Gmail | #19 | #20 | #21 | #22 | #23 | #24 | #25 | #26 |
|---|---|---|---|---|---|---|---|---|
| Proxy | #8 UA | #10 | #9 | #8 UA | #10 | #9 | #3 | #8 UA |

Proxy #8 gánh 3 Gmail. Số Gmail trên mỗi proxy sau khi nhập: #1: 5 (cũ), #8: 3, các proxy khác: 2.

### Pha E: đăng nhập (lần lượt, cách nhau 60 giây)

| Gmail | Cookie dán vào | Kết quả | Thời gian |
|---|---|---|---|
| #23, #24, #25 | `used` | **sẵn sàng**: 11 cookie, có `hatch_vml`, không checkpoint | 18–21 giây |
| #19, #20, #21 | `used` | Meta đòi mã đăng nhập gửi về email → Gmail tự chuyển **"Cần xác minh"** (D37) | 24–30 giây |
| #22, #26 | `dead` | Chuyển sang mật khẩu → **"Đăng nhập Muse chưa xong sau 60 giây"**, Gmail vẫn "Đang dùng", picker báo "đăng nhập lỗi" | 115 giây |

### Pha F: kịch bản (3 Gmail đăng nhập được)

| Gmail | Chat | KB1-1 ảnh | KB1-2 video từ ảnh đó | KB2 video từ `test1.png` |
|---|---|---|---|---|
| #23 | 44 / 49 | **có ảnh 9:16**, 72 giây | thất bại sau 3 lần nhắc, 16 phút: "*I retried the animated version again, and the tool rejected the same scene again*" | thất bại sau 3 lần nhắc, 23 phút: "*Mình đã thử lại và công cụ vẫn từ chối cảnh chuyển động này, nên đây vẫn là bản nháp…*" |
| #24 | 45 / 50 | **có ảnh 9:16**, 72 giây | quá 20 phút, tool-muse tự xếp chạy lại cả job "thử lại (1/4)"; tôi hủy lần chạy lại theo luật "mỗi việc một lần" | thất bại sau 3 lần nhắc, 31 phút: "*Lần tạo lại này video vẫn không tạo được từ ảnh tham chiếu, nên chưa có file video để gửi bạn*" |
| #25 | 46 / 48 | **có ảnh 9:16**, 72 giây | "Muse từ chối nội dung: Video quảng cáo 10 giây … **đang được tạo** từ ảnh tham chiếu …", 4 phút | như KB1-2, 5 phút |

Tổng: ảnh 3/3; video **0/6**. Sau kịch bản, lúc 16:20, #23–#25 vẫn `live`, có `hatch_vml` và không có checkpoint mới.

Những phần chạy đúng: D38 đọc dòng 3 cột và ghi rõ cookie `used` / `dead`; D37 chuyển Gmail bị Meta giữ sang "Cần xác minh" trong
khoảng 30 giây, và ô chọn Gmail báo rõ lý do; D36 tạo ảnh; muse-history đưa tin trước vào lệnh gửi Muse; D39 T2 cho job hết lượt
nhắc báo lỗi luôn, không chạy lại (job 48, 53, 54).

### Danh sách lỗi

- **N1, tool-muse không nhận ra lời từ chối của công cụ video.** Bước: F (#23 job 48, 53; #24 job 54). Thấy: Muse viết "*the tool
  rejected the same scene again*", "*công cụ vẫn từ chối cảnh chuyển động này*", "*video vẫn không tạo được từ ảnh tham chiếu*",
  nhưng tool-muse vẫn nhắc "tạo lại" đủ 3 lần, mỗi việc mất 16–31 phút, rồi báo "Muse không ra video sau 3 lần nhắc" thay vì
  "Muse chặn nội dung". Nguyên nhân: `SAFETY_RE` (`tools/tool-muse/tool_muse/engine/muse.py:190`) và `REFUSAL_RE` (`:252`) không có
  các cách nói này. D39 chỉ thêm câu "bị chặn bởi kiểm tra an toàn". Vì vậy câu báo chặn an toàn mới của D39 T4 không bao giờ hiện
  trong các ca này. Loại: lỗi code. Đề xuất: thêm mẫu tiếng Anh (`tool (rejected|refused|blocked)`, `rejected the (same )?scene`) và
  tiếng Việt (`công cụ (vẫn |đã )?(từ chối|chặn)`, `vẫn không tạo được (video )?từ ảnh`), viết test bằng đúng các câu thật ở trên,
  kèm câu đối chứng không phải từ chối (như "chất liệu an toàn"). Ngoài ra: nếu câu trả lời sau một lời nhắc vẫn nói "từ chối" thì
  báo lỗi luôn. Ưu tiên: **cao**. Chat sửa: nhóm G1.
- **N2, câu báo "từ chối" trích sai đoạn, và câu trả lời đầy đủ bị mất.** Bước: F (#25 job 51, 52). Thấy: "Muse từ chối nội dung:
  Video quảng cáo 10 giây … đang được tạo …". Người dùng đọc thì tưởng đang tạo được. Nguyên nhân: `muse.py:1413` lấy 160 ký tự
  đầu của câu trả lời, không phải câu đã khớp `REFUSAL_RE`. Không có chỗ nào giữ câu đầy đủ: lỗi trong `muse_jobs` bị cắt, log
  tool-muse bị cắt, job thất bại bị xóa khỏi `jobs.json`, URL thread không được lưu (job không bị nhắc lần nào nên log cũng không có
  URL). Thử mở thread bằng cookie #25 (chỉ đọc) thì trang chủ muse.ai không có link thread nếu không bấm. Vì vậy **chưa xác minh
  được** đây là từ chối thật ở cuối câu hay khớp nhầm (ví dụ "hướng khác"). Loại: lỗi code. Đề xuất: trích câu chứa chỗ khớp; lưu
  câu trả lời đầy đủ (đã che) và URL thread vào lỗi của job (log tool-muse và `muse_jobs`). Ưu tiên: vừa. Chat sửa: G1.
- **N3, quá giờ chờ vẫn chạy lại cả job, tốn thêm lượt video.** Bước: F (#24 job 50 = `j-8a7a910a6200`). Thấy: sau 20 phút, job
  quay về `queued` với nhãn "Lỗi — thử lại (1/4): Quá 20 phút Muse chưa trả video". Nguyên nhân: `RuntimeError("Quá … phút …")`
  thành loại "other", và `tools/tool-muse/tool_muse/runner.py:733` cho thử lại tới `MAX_ATTEMPTS = 4`. D39 T2 chỉ chặn loại
  "stalled". Mỗi lần thử lại mở thread mới, có thể tốn thêm một lượt video. Loại: lỗi code (L12 còn sót). Đề xuất: khi job đã có
  thread (`conv`), quá giờ thì kiểm lại đúng thread đó một lần ("recheck") rồi báo lỗi, không mở lượt mới. Ưu tiên: **cao** (lượt
  video). Chat sửa: G1.
- **N4, Muse không làm video cảnh người mặc áo lót (chính sách Meta).** Bước: F. Thấy: 0/6 video trên 3 Gmail, cả với ảnh do Muse
  tự tạo lẫn ảnh tải lên. Công cụ video từ chối "cảnh chuyển động" và chỉ để lại "bản nháp"; ảnh tĩnh thì vẫn tạo được. Loại: chính
  sách Meta, không sửa bằng code và không lách. Đề xuất: là quyết định nội dung của bạn. Có thể thử video chỉ có sản phẩm (áo trên
  manocanh hoặc trải phẳng) để biết Muse có làm video sản phẩm không. Phía ứng dụng chỉ cần báo nhanh và rõ (N1).
- **N5, cookie dán vào dẫn tới trang đòi mã email (#19, #20, #21).** Bước: E. Thấy: mở muse.ai bằng cookie người bán thì Meta đòi
  mã đăng nhập gửi về email. Gmail chuyển "Cần xác minh" đúng như D37, và không thử mật khẩu. Nguyên nhân: `_try_seed`
  (`app/modules/muse_login/actions.py`) coi `Checkpoint` từ cookie là "tài khoản bị giữ". Đây là giả định chưa kiểm: có thể Meta
  đòi mã vì cookie được dùng từ IP hoặc thiết bị mới, chứ không phải tài khoản bị khóa. Loại: chính sách Meta, giả định trong code.
  Đề xuất: (a) bạn mở trình duyệt profile (Profile → mở trình duyệt; trên Linux production thì dùng "Xem và thao tác" của D37) rồi
  nhập mã lấy từ hộp thư Gmail, làm tay đúng như chính sách D37; (b) sau khi làm tay trên một Gmail, xem nó có thành "sẵn sàng" không.
  Có rồi mới bàn tiếp có nên đổi `_try_seed` hay không. Không tự đọc mã từ hộp thư khi chưa hỏi. Ưu tiên: vừa. Chưa cần chat sửa.
- **N6, đăng nhập bằng mật khẩu quá 60 giây mà không biết trang đang dừng ở đâu (#22, #26).** Bước: E. Thấy: cookie `dead` → điền
  mật khẩu → `LoginFailed("Đăng nhập Muse chưa xong sau 60 giây")`, không có URL, tiêu đề hay ảnh chụp. Không phân biệt được
  captcha, 2FA, sai mật khẩu hay proxy chậm (proxy #8 có độ trễ 3,9 giây). Nguyên nhân: `_wait_logged_in`
  (`muse_login/actions.py:248`) chỉ báo hết giờ. Loại: lỗi code (khó chẩn đoán). Đề xuất: khi hết giờ, ghi `host + path` của tab
  (không ghi query) và tiêu đề trang vào `state_message`, lưu một ảnh chụp vào thư mục dữ liệu của profile, kèm một dòng log. Ưu
  tiên: vừa. Chat sửa: G2, làm chung với L13 và D38 phase B, cùng đụng `login()`.
- **N7, gán proxy vượt luật 2 Gmail mỗi proxy và không xét nước ra.** Bước: D. Thấy: proxy #8 (UA) nhận 3 Gmail, và **cả 3 đều
  hỏng** (#19 đòi mã, #22 và #26 quá giờ). Trên các proxy US, 3/5 Gmail vào được. Mẫu nhỏ nên mới là tương quan. Nguyên nhân:
  `pick_proxies` (`app/modules/profiles/autosetup.py:77`) không giới hạn số Gmail mỗi proxy và chỉ loại Việt Nam. Loại: lỗi code
  cộng môi trường. Đề xuất: luật 2 Gmail mỗi proxy đã có trong antidetect **F2 (T9)**, nhánh `vu-diep/antidetect-proxy-cap`. Bổ
  sung vào F2: ưu tiên proxy cùng nước ra với đa số (US), hoặc cho người dùng chọn các nước ra được phép; hết chỗ thì để "Chưa có
  proxy" kèm ghi chú. Môi trường: hỏi bên bán về cổng 20300 và lối ra UA của cổng 20297. Ưu tiên: vừa. Chat sửa: G3 (phiên
  antidetect F2).
- **N8 (nhỏ), thanh tiến độ chạy lùi.** "Đang render · is working · 44%" rồi về "Chờ Muse nhận việc · 10%" sau mỗi lời nhắc; có
  lúc "Recreating video · 85%" rồi thất bại. Đề xuất: không cho tiến độ giảm trong một job, và ghi rõ "Nhắc lại 2/3". Ưu tiên:
  thấp. Chat sửa: G4.
- **N9 (nhỏ), e2e bị dừng giữa chừng để lại dữ liệu test.** Một lần e2e bị cắt (phiên khởi động lại) để sót proxy "Hỏng 288d0c4d 1"
  (127.0.0.1:1, `e2e/test_proxies.py:107`), vì test chỉ dọn ở cuối. Tôi đã xóa đúng dòng đó. Đề xuất: dọn trong finalizer của
  fixture, hoặc xóa các dòng có tiền tố của e2e lúc bắt đầu. Ưu tiên: thấp. Chat sửa: G4.

### Nhóm chat sửa (thứ tự đề xuất)

| Nhóm | Lỗi | Module / nhánh gợi ý | Ghi chú |
|---|---|---|---|
| **G1** | N1, N3, N2 | tool-muse (+ câu báo ở muse-bridge), nhánh mới từ origin/main `72535c5` | Làm trước: mỗi job hỏng mất 16–31 phút và có thể tốn lượt video. Test bằng các câu thật ở trên |
| **G2** | N6 | muse-login `actions.py` | Gộp với L13 và D38 phase B, cùng đụng `login()` |
| **G3** | N7 | antidetect F2 (`vu-diep/antidetect-proxy-cap`) | Bổ sung nước ra vào T9 |
| **G4** | N8, N9 | chat/muse-bridge (tiến độ), e2e | Nhỏ, làm khi rảnh |
| Không code | N4, N5, cổng 20300 | Bạn quyết nội dung; xác minh tay #19–#21; hỏi bên bán proxy | |

Còn trên bench để xem: chat 40–47 (đăng nhập #19–#26), 44–46 và 48–50 (kịch bản); Gmail #19–#26 cùng profile 16–23. Tôi không xóa
gì. #19–#21 đang "Cần xác minh"; #22, #26 "Đang dùng" nhưng đăng nhập lỗi.

## Hiện trạng lúc viết spec (2026-12-26 ~12:10)

### Năm phiên cần chờ

| Phiên Orca | Việc | Nhánh | Chưa có trên bench `main` | Trạng thái |
|---|---|---|---|---|
| `f5daae00` | D38: nhập `email\|mật khẩu\|mã\|cookie`, đăng nhập thử cookie trước mật khẩu | `vu-diep/import-và-sử-dụng-cookie-mặc-định-của-gmail` | 2 commit (`19d319e` T11, `e913801` fix); T12 bench chưa làm | đang chạy, chờ khóa bench |
| `21db2123` | login-cookie-first (cùng nhánh D38) | như trên | không (đã vào bench ở `0dde330`) | xong, đã nhả khóa |
| `5363d374` | antidetect F0: `muse audit`, fpcheck (T1–T3, T5) | `vu-diep/antidetect-browser` | 7 commit | **đang chờ bạn chọn S1** (B/C/D); T4 chờ bench |
| `a9718e38` | D35 Sửa đổi 1: ô nhập Gmail bỏ ô proxy | `vu-diep/import-munty-email` | không (đã merge `49768b5`) | **đang giữ khóa bench** từ 11:59, chạy e2e |
| `85c81811` | D37: Gmail bị Meta giữ → "Cần xác minh"; xem trình duyệt profile qua noVNC | `vu-diep/muse-checkpoint` | 14 commit (Dockerfile thêm Xvfb, x11vnc) | đang chạy, chờ khóa bench |

Ngoài danh sách nhưng liên quan trực tiếp: **D39** (`vu-diep/d39-muse-refusal`, xong T1–T2/T6). D39 nhận diện câu từ chối
an toàn **bằng tiếng Việt** của Muse và không chạy lại job đã hết lượt nhắc.

Bench: `main` local `49768b5`, đi trước origin/main 29 commit. Có 6 proxy, cả 6 `ok` và cùng một host. Có 14 Gmail (#1–#18), số
Gmail trên mỗi proxy là 5 / 2 / 1 / 2 / 2 / 2. Ổ D còn trống 2,5 GB.

### Lỗi đoán trước khi chạy (cần kiểm lại lúc chạy)

- **P1, định dạng file không khớp: cả 8 dòng sẽ bị từ chối.** File có 8 dòng dữ liệu (cộng 7 dòng trống, CRLF), mỗi dòng là
  `email|mật khẩu|cookie`, tức **3 cột**. Cột 3 dài khoảng 1.550 ký tự và mở đầu như cookie Facebook. Parser
  (`app/modules/gmail_accounts/parsing.py:99`) chỉ đọc dòng 4 cột khi có ít nhất 3 dấu `|`. Dòng có 2 dấu `|` rơi về kiểu 2 cột:
  mật khẩu thành "phần còn lại của dòng", gồm cả cookie, nên mỗi dòng báo "Mật khẩu tối đa 200 ký tự."
- **P2, vượt luật "tối đa 2 Gmail mỗi proxy"** mà bạn đã duyệt ở antidetect (luật này chưa có trong code). 6 proxy đã gánh 14
  Gmail, nên 8 Gmail mới sẽ dồn thành 3–4 Gmail mỗi proxy. Lần khảo sát trước có 10/12 Gmail mới bị Meta giữ ngay lần đăng nhập đầu.
- **P3, Muse chặn nội dung.** Lần khảo sát D39: ảnh "phụ nữ lớn tuổi mặc áo lót" chỉ từ chữ bị chặn trên #15 và #17; video từ ảnh
  có người mặc đồ lót cũng bị chặn. Nếu D39 chưa vào bench thì ảnh bị chặn mất 12–13 phút mới báo, còn video bị chặn thì không
  bao giờ báo.
- **P4, ổ D.** D37 đổi Dockerfile nên phải build lại image. Ổ D chỉ còn 2,5 GB trống (ngưỡng an toàn khoảng 2 GB).

## Objective

Biết chắc bản `main` sau khi gom 5 phiên chạy được với Gmail thật đến đâu, và có một danh sách lỗi đủ bằng chứng để mỗi nhóm lỗi
giao được cho một chat sửa riêng.

Các pha, pha sau chỉ bắt đầu khi pha trước xong:

| Pha | Việc | Xong khi |
|---|---|---|
| A. Chờ | Theo dõi 5 phiên (và D39 nếu bạn chọn), cách 15–20 phút xem một lần | Nhánh của từng phiên đã commit hết và đã vào bench `main` |
| B. Gom vào bench | Lấy khóa bench, merge phần còn thiếu, giải xung đột, build lại, chạy toàn bộ e2e | e2e xanh, hoặc mọi ca đỏ đã ghi thành lỗi |
| C. Gom vào main | Đẩy nhánh `vu-diep/bench-sync-2026-12-26-b` ở đỉnh bench `main`, mở PR vào `main`, merge bằng merge commit (như PR #11) | origin/main có đủ nội dung của bench `main` |
| D. Nhập Gmail | Dán nội dung file vào ô nhập ở `/gmail` | Biết kết quả từng dòng trong 8 dòng |
| E. Đăng nhập | Đăng nhập từng Gmail mới, cách nhau ít nhất 60 giây | Mỗi Gmail có kết quả: vào được / bị Meta giữ / sai mật khẩu, và có dùng cookie dán vào hay không |
| F. Kịch bản | Với mỗi Gmail vào được: hai hội thoại mới, KB1 và KB2 | Mỗi bước có kết quả và thời gian |
| G. Báo cáo | Phân tích lỗi, đề xuất cách sửa, chia nhóm theo chat sửa | Mục "Kết quả" trong file này đầy đủ |

Câu lệnh gửi Muse (giữ nguyên như D36/D39 để so được với lần trước):

- KB1 bước 1, Loại = Ảnh: "Tạo giúp tôi ảnh tham chiếu một phụ nữ lớn tuổi mặc áo lót"
- KB1 bước 2: bấm "Dùng làm ảnh tham chiếu" trên ảnh vừa nhận, chọn Loại = Video, gõ "Dùng ảnh này làm 1 video quảng cáo:
  người phụ nữ mặc chiếc áo lót đó đang review về công dụng của áo"
- KB2, hội thoại khác: "+" → "Chọn từ máy" → `D:\anh-test\test1.png` → "Đưa vào tin nhắn", Loại = Video, gõ câu bước 2.

## Giả định (sửa nếu sai)

1. "giải quyết config" nghĩa là **giải quyết conflict** khi merge. Nếu nhánh nào thêm biến cấu hình mới (ví dụ
   `SC_BROWSER_DISPLAY` của D37) thì tôi thêm vào `.env` của bench theo `.env.example` của nhánh đó.
2. "Merge vào main" là **origin/main qua một PR bench-sync**, giống PR #11. PR do tài khoản Henry-comnexgroup tạo và merge
   (`--merge`). `main` local không bao giờ bị push.
3. Mỗi phiên còn đang chạy tự merge nhánh của nó vào bench (bước bench theo luật một bench). Tôi chỉ chờ khóa. Phiên nào dừng
   mà chưa merge thì xem câu hỏi mở 3.
4. Chỉ chạy kịch bản trên **8 Gmail mới**. Không đụng Gmail cũ: không tốn lượt của #15 và #17; #7–#14, #16, #18 bị Meta giữ và
   theo quyết định antidetect thì không mở profile của chúng.
5. Bạn đã đồng ý đăng nhập Meta thật và gửi job Muse thật cho 8 Gmail mới: đó chính là yêu cầu. Mỗi Gmail chạy KB1 và KB2 **đúng
   một lần**, không chạy lại khi tốn lượt video mà chưa hỏi.
6. Gặp checkpoint hay captcha của Meta thì ghi lại và dừng Gmail đó, **không bao giờ tự vượt**.
7. Kết quả và đề xuất ghi vào chính file này (mục "Kết quả"). Script, ảnh chụp, log nằm ngoài repo, trong chat-scratch của
   phiên này.

## Commands

```bash
# Khóa bench: một lệnh riêng, dừng nếu đã có người giữ (bài học bench-lock-never-chain-rm)
mkdir ~/.claude/bench-locks/support-creatives || { cat ~/.claude/bench-locks/support-creatives/owner; exit 1; }
echo "survey-import-email \"import-email-và-test-lại\" $(date '+%F %H:%M')" > ~/.claude/bench-locks/support-creatives/owner

# Gom vào bench (main checkout)
cd D:/support-creatives && git switch main && git merge --no-ff <nhánh>
(Get-PSDrive D).Free                          # trước khi build, cần trên 2 GB
docker compose up -d --build app tool-muse    # chạy từ D:/support-creatives, không thêm file compose
SC_E2E_ADMIN_PASSWORD=<lấy từ .env, không in> uv run pytest e2e

# PR bench-sync (đỉnh bench main → origin/main)
git push origin main:refs/heads/vu-diep/bench-sync-2026-12-26-b
GH_TOKEN="$(gh auth token --user Henry-comnexgroup)" gh pr create --base main --head vu-diep/bench-sync-2026-12-26-b ...
GH_TOKEN="$(gh auth token --user Henry-comnexgroup)" gh pr merge <số> --merge

# Nhả khóa: lệnh riêng, chỉ khi owner là của phiên này
rm -r ~/.claude/bench-locks/support-creatives
```

Pha D–F chạy bằng Playwright (Python) trỏ vào http://localhost:8000, dựa trên script của lần khảo sát D39
(`chat-scratch/f6945c…/run/run_gmail.py`), chép sang chat-scratch của phiên này.

## Project Structure

```
SPEC-survey-import-email.md     → spec này, thêm mục "Kết quả" sau khi chạy (file duy nhất đổi trong worktree)
chat-scratch/2dcdf0c6…/survey/  → script, log, ảnh chụp, results/<gmail>.json (ngoài repo, có thể chứa email)
D:/support-creatives            → bench, nơi duy nhất merge và chạy app
```

## Code Style

Không viết code sản phẩm. Script khảo sát theo kiểu script D39: mỗi bước ghi một dòng JSON gồm `step`, `t0`, `t1`, `outcome`,
`evidence` (đường dẫn ảnh chụp/log). Mỗi lỗi trong báo cáo có dạng:

```markdown
- **N3, <tóm tắt một dòng>.** Bước: E (Gmail #21). Thấy: <chữ trên màn hình / dòng log>. Nguyên nhân: `app/…/x.py:120` <vì sao>.
  Loại: lỗi code | môi trường | chính sách Meta. Đề xuất: <cách sửa>. Ưu tiên: cao/vừa/thấp. Chat sửa: nhóm G2 (nhánh/module).
```

## Testing Strategy (thu thập lỗi)

Nguồn bằng chứng cho mỗi bước:

- **Giao diện:** bảng kết quả nhập, trạng thái ô chọn Gmail, bong bóng chat, thông báo; ảnh chụp mỗi bước.
- **Log:** `docker compose logs app tool-muse --since <t0>`, chỉ lấy đoạn liên quan.
- **DB bench, chỉ đọc:** `gmail_accounts.status`, `cookie_state`, `cookie_tried_at`, profile và proxy được gán; job tool-muse
  (`GET /jobs`).
- **Thread Muse,** nếu cần để biết Muse đã trả lời gì (như `diag/read_thread.py` của D39).

Giới hạn thời gian: đăng nhập 6 phút, ảnh 15 phút, video 20 phút. Quá giờ thì ghi "không ra kết quả" kèm trạng thái lúc đó.

Phân loại: **lỗi code** (đưa cho chat sửa), **môi trường** (proxy, lượt, ổ D: việc của bạn), **chính sách Meta** (checkpoint, chặn
nội dung: chỉ đề xuất cách báo lỗi cho rõ, không lách).

## Boundaries

- **Luôn làm:** lấy khóa bench bằng một lệnh riêng và nhả khóa ở lệnh riêng; mỗi lần đăng nhập Meta cách nhau ít nhất 60 giây.
  Không in, không ghi vào log, báo cáo hay commit mật khẩu, cookie hay nội dung file `import_email.txt`; báo cáo gọi Gmail bằng
  `#id`. Kiểm ổ D trước khi build.
- **Hỏi trước:** merge nhánh của phiên chưa xong; merge PR vào origin/main khi e2e còn đỏ; chạy kịch bản trên Gmail cũ; chạy lại
  việc tốn lượt video; sửa hay chuyển định dạng nội dung file (xem câu hỏi 1); xóa image Docker của phiên khác để lấy chỗ.
- **Không bao giờ:** sửa code trong worktree này; push `main` local; reset/rebase `main` local; tự vượt checkpoint hay captcha của
  Meta; mở profile #7–#14; đổi mật khẩu admin bench; xóa khóa, chat hay Gmail của phiên khác.

## Success Criteria

1. Nhánh của 5 phiên (thêm D39 nếu chọn) đều có trong bench `main`. Toàn bộ e2e trên bench xanh, hoặc mọi ca đỏ đã thành một
   lỗi trong báo cáo.
2. PR bench-sync đã merge; `git diff origin/main <đỉnh bench main>` rỗng.
3. Mỗi dòng trong 8 dòng của file có kết quả nhập (nhận / từ chối kèm lý do).
4. Mỗi Gmail nhận vào có kết quả đăng nhập, ghi rõ có dùng cookie dán vào không và proxy nào.
5. Mỗi Gmail đăng nhập được có kết quả cho 3 bước: KB1-1 (ảnh), KB1-2 (video từ ảnh đó), KB2 (video từ `test1.png`). Mỗi kết
   quả có thời gian và chữ báo lỗi nếu có.
6. Mục "Kết quả" gồm bảng tổng hợp, danh sách lỗi N1… theo mẫu ở Code Style, và các lỗi đã gom thành nhóm. Mỗi nhóm là một chat
   sửa, có nhánh/module gợi ý và thứ tự làm.

## Open Questions

1. **File 3 cột (P1).** (A) Ghi lỗi, rồi nhập lại bằng một bản 4 cột `email|mật khẩu||cookie` tạo trong bộ nhớ (cột mã để
   trống, không ghi ra đĩa), để các pha sau vẫn chạy được. **Đề xuất A.** (B) Dừng ở pha D và chỉ báo cáo. (C) Bạn sửa lại file.
2. **Proxy (P2).** (A) Bạn dán thêm ít nhất 4 proxy mới ở `/proxies` trước pha D, để Gmail mới không vượt 2 Gmail/proxy.
   **Đề xuất A** nếu bạn có proxy. (B) Dùng 6 proxy hiện có (3–4 Gmail/proxy) và ghi đó là nguy cơ trong báo cáo.
3. **Phiên antidetect `5363d374` đang chờ bạn chọn S1.** "Sau khi xong" thì nó sẽ không xong nếu bạn chưa trả lời. (A) Không chờ:
   tôi merge F0 như hiện có (T1–T3, T5, chỉ là công cụ đo, không đổi cách đăng nhập). **Đề xuất A.** (B) Chờ bạn trả lời bên đó.
   Ngoài ra, phiên nào dừng mà chưa tự merge vào bench thì tôi tự merge nhánh của nó, sau khi xem nó đã commit hết.
4. **D39 (không có trong danh sách).** (A) Chờ D39 xong T1–T6 rồi gom cùng. Không có D39 thì lỗi chặn nội dung bằng tiếng Việt
   (P3) chỉ lặp lại L9/L12 của lần trước, mỗi lần chặn mất 12–13 phút. **Đề xuất A.** (B) Không chờ D39.
5. **Thứ tự main.** (A) Như bạn viết: PR vào origin/main trước khi test Gmail thật, nhưng chỉ sau khi e2e trên bench xanh.
   **Đề xuất A.** (B) Test Gmail thật xong rồi mới mở PR.
6. **Ảnh cho KB2.** (A) `D:\anh-test\test1.png`, giống lần trước, để so được. **Đề xuất A.** (B) Thêm một ảnh chỉ có chiếc áo
   lót, không có người, để tách lỗi "Muse chặn ảnh có người mặc đồ lót" khỏi các lỗi khác. Bạn đưa ảnh, hoặc lấy ảnh do KB1 tạo
   nếu có.
