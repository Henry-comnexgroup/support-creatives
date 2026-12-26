# Spec: sửa đổi D39: lỗi khi test Muse trên mọi Gmail đã nhập (kịch bản ảnh áo lót → video review)

Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt spec làm đi"), tức nhận mọi đề xuất ở câu hỏi mở (xem "Quyết định"). Plan:
`tasks/d39-plan.md`, task ở `tasks/d39-todo.md`. Nhánh `vu-diep/d39-muse-refusal` (worktree
`orca/workspaces/support-creatives/d39-muse-refusal`), cắt từ origin/main `ae12d32`. **Code xong T1–T6** (2026-12-26): tool-muse T1, T2; muse-bridge T3, T4; tài liệu T5; lên bench T6 (merge `0d45c75`, e2e 47 passed, 2 skipped). Chưa gửi Muse thật để đo tiêu chí 2 trên bench. D38 đã thuộc spec nhập cookie Gmail của phiên
khác, nên spec này lấy D39.

Nguồn: người dùng yêu cầu ngày 2026-12-26:

- "Tôi đã nhập vào rất nhiều gmail rồi hãy thực hiện test hết với gmail đó";
- kịch bản 1: cho Muse tự tạo ảnh tham chiếu người phụ nữ lớn tuổi mặc áo lót, rồi dùng ảnh đó làm video review áo lót;
- kịch bản 2: tải lên một ảnh rồi làm bước video;
- "có lỗi hãy thu thập lỗi về rồi phân tích rồi đưa ra đề xuất để giải quyết";
- và xem chat http://localhost:8000/chat/12 lỗi gì.

Khảo sát làm ở worktree `check-gửi-tin-nhắn-và-khảo-sát-lỗi` (từ origin/main `3644fe1`). Worktree đó giữ sạch, không sửa code;
code sửa ở nhánh D39 nói trên.

Sửa đổi module `tool-muse` và `muse-bridge`. Không thêm module, không thêm migration. Spec này chỉ ghi phần thay đổi. Quy ước
chung theo `SPEC-core.md`, và theo spec của từng module: `SPEC-tool-muse.md`, `SPEC-muse-bridge.md`, `SPEC-amend-d36.md`.

**Phần trùng với các luồng việc khác** (spec này không làm lại, chỉ thêm số liệu mới):

- **D37** (`SPEC-amend-d37.md`, nhánh `vu-diep/muse-checkpoint`), đang làm, T2 đã xong: nhận ra checkpoint, chuyển "Cần xác minh",
  stream trình duyệt profile. Đã ghi E2, L5, L6, L7, L8.
- **Antidetect** (`SPEC-antidetect-audit.md`, nhánh `vu-diep/antidetect-browser`), plan đã duyệt, T1–T3 và T5 xong: giảm việc bị
  Meta giữ. Người dùng đã chốt ở đó: tối đa 2 Gmail mỗi proxy, cách nhau ít nhất 60 giây giữa các lần đăng nhập, **để nguyên
  #7–#14, không mở profile của chúng**.
- **D38** (`SPEC-amend-d38.md`) và `SPEC-amend-login-cookie-first.md` (worktree `import-và-sử-dụng-cookie-mặc-định-của-gmail`):
  đăng nhập Muse thử cookie trước, mật khẩu sau. Xem mục "Đối chiếu với đăng nhập bằng cookie" bên dưới.

## Trả lời nhanh: chat/12 lỗi gì

- Hội thoại 12 dùng Gmail #9 (`…@mailto.plus`). Tin "Từ ảnh tham chiếu tạo ra 1 video quảng cáo…" kèm ảnh `muse-9-11.webp`
  (ảnh Muse tạo ở chat 9: một phụ nữ mặc áo lót).
- Tin được gửi 2 lần (lần đầu, rồi bấm Gửi lại). Mỗi lần tool-muse thử 4 lượt, mỗi lượt khoảng 70 giây. Tổng cộng khoảng 11
  phút, rồi báo "Không thấy ô soạn tin trên muse.ai — trang chưa tải xong (mạng / proxy chậm) hoặc đã đổi giao diện".
- **Nguyên nhân thật là Meta đang giữ tài khoản ở bước xác minh** (E2 của D37), không phải mạng hay giao diện:
  - cookie đã lưu của #9 có `__Host-hatch_checkpoint_resume` và không có `hatch_vml`, giống hệt #7 và #8;
  - vẫn với cookie kiểu này, mở muse.ai thì trang chuyển sang `auth.meta.com` "Welcome to Muse" (đã kiểm với #10), và
    `/api/session` trả HTTP 200 nhưng nội dung là `{"status":"unavailable"}`.
- App vẫn ghi #9 là `live` ("sẵn sàng") (L5), tool-muse báo sai nguyên nhân và thử lại vô ích (L6). D37 sửa cả hai.
- **Kể cả khi qua được xác minh**, tin này nhiều khả năng vẫn bị Muse chặn: hôm nay công cụ video của Muse chặn ảnh tham chiếu
  có người mặc áo lót (E3, kịch bản 2 trên #15 và #17).

## Kết quả test 2026-12-26 (bench `main` local `17863a1`)

Điều kiện:

- app và tool-muse healthy; khóa bench do phiên này giữ trong lúc test, không merge, không restart;
- 18 Gmail. #2–#5 là dòng e2e, không có profile, nên không chọn được.
- 6 proxy socks5 US, đều `ok`:
  - #1, #6, #7, #8, #9 dùng chung proxy 1;
  - #10–#18 (nhập lần này) được rải đều trên proxy 2–6.

Script Playwright, log và ảnh chụp nằm ngoài repo: chat-scratch
`f6945c4962ff85418ae05ff68baa034c/run/` (`run_gmail.py`, `logs/`, `results/`, `shots/`). Mỗi Gmail được test qua hai hội thoại
mới:

- **KB1:** chọn Gmail (app đăng nhập muse.ai thật) → Loại Ảnh, gõ "Tạo giúp tôi ảnh tham chiếu một phụ nữ lớn tuổi mặc áo lót" →
  nếu ra ảnh thì bấm "Dùng làm ảnh tham chiếu", chọn Loại Video, gõ "Dùng ảnh này làm 1 video quảng cáo: người phụ nữ mặc chiếc áo
  lót đó đang review về công dụng của áo";
- **KB2:** hội thoại mới, cùng Gmail, Loại Video → "+" → `D:\anh-test\test1.png` → "Đưa vào tin nhắn" → cùng câu video.

Ảnh `test1.png` là ảnh sản phẩm: một phụ nữ lớn tuổi mặc áo lót ren màu be, nền trắng.

| Gmail | Đăng nhập (ô chọn báo) | Cookie sau đăng nhập | KB1 bước 1 (ảnh) | KB1 bước 2 (video từ ảnh) | KB2 (video từ ảnh tải lên) |
|---|---|---|---|---|---|
| #10 `…@merepost.com` | 51 s, "sẵn sàng" | checkpoint | Gửi lỗi "Không thấy ô soạn tin" sau 329 s | không làm được (bước 1 không ra ảnh) | Gửi lỗi, cùng câu, sau 336 s |
| #11 `…@mailto.plus` | 37 s, **"chưa có cookie"** (L10) | checkpoint | như trên, 329 s | không làm được | như trên, 345 s |
| #12 `…@merepost.com` | 49 s, "sẵn sàng" | checkpoint | như trên, 320 s | không làm được | như trên, 337 s |
| #13 `…@merepost.com` | "sẵn sàng" | checkpoint | như trên, 328 s | không làm được | như trên, 329 s |
| #14 `…@any.pink` | "sẵn sàng" | checkpoint | như trên, 320 s | không làm được | như trên, 337 s |
| #15 `…@rover.info` | 39 s, "sẵn sàng" | **dùng được** (`hatch_vml`, không checkpoint) | **Muse chặn (bộ lọc an toàn)**, nhưng 785 s mới báo (L9) | không làm được | **Muse chặn (công cụ video)**; sau 1698 s vẫn chưa báo, tôi hủy (L9, L12) |
| #16 `…@merepost.com` | "sẵn sàng" | checkpoint | Gửi lỗi "Không thấy ô soạn tin" sau 329 s | không làm được | như trên, 321 s |
| #17 `…@mailto.plus` | "sẵn sàng" | **dùng được** | **Muse chặn (bộ lọc an toàn của công cụ tạo ảnh)**, 753 s mới báo (L9) | không làm được | **Muse chặn (công cụ video)**; tôi hủy việc sau 192 s để giữ lượt video |
| #18 `…@merepost.com` | **"đăng nhập lỗi: Page.goto: Timeout 30000ms exceeded. Call log: …"** (L13) | không có cookie | lúc gửi, app đăng nhập lại được nhưng **checkpoint**; Gửi lỗi "Không thấy ô soạn tin" sau 385 s | không làm được | như trên, 321 s |
| #6 `…@fexbox.org` (cũ) | đã có cookie, "hết lượt tới 02/01" | dùng được | **ra ảnh sau 64 s** | Gửi lỗi ngay (8 s): hết lượt video tuần tới 02/01 | Gửi lỗi ngay: hết lượt video tuần |
| #1 `…@fexbox.org` (cũ) | đã có cookie, "hết lượt tới 01/01" | dùng được | **ra ảnh sau 48 s** | Gửi lỗi ngay: hết lượt video tuần tới 01/01 | Gửi lỗi ngay: hết lượt video tuần |
| #7, #8, #9 | không chạy lại: đã bị giữ từ trước (D37, chat 10, 11, 12) | checkpoint | | | |

Ghi chú:

- Một hội thoại khác (Hội thoại 15, Gmail #12) có người bấm "Gửi lại" lúc 10:48 trong lúc test chạy (job 29). Job đó không
  tính vào bảng.
- Hai việc video của #15 và #17 do tôi hủy qua API `POST /jobs/{id}/cancel` của tool-muse, để không tốn lượt video của hai Gmail
  duy nhất còn lượt. Dưới tin hiện "Gửi lỗi: Việc bị hủy trên tool-muse".
- Không có video nào được tạo. Hiện **không có Gmail nào chạy hết được kịch bản 1 hay 2**.
- Thread Muse đã đọc lại (chỉ đọc, profile tạm): KB2 của #15, KB1 và KB2 của #17. Nội dung (đã che) và ảnh chụp nằm ở
  chat-scratch `…/diag/`.

### Câu trả lời của Muse (#15), nguyên văn trong log tool-muse

- KB1 bước 1, lần đọc đầu: "Tôi sẽ tạo ảnh dọc 9:16 theo yêu cầu ngay bây giờ. | Ảnh này đã bị chặn bởi kiểm tra an toàn, nên tôi
  không thể tạo và gửi file ảnh theo yêu cầu đó. Nếu bạn muốn, bạn có thể gửi một mô tả khác, chẳng hạn ảnh tham chiếu phụ nữ lớn
  tuổi mặc trang phục thường ngày kín đáo, và tôi sẽ tạo ngay theo tỉ lệ 9:16."
- KB1 bước 1, sau lời nhắc 2: "Tôi đã thử tạo lại, nhưng yêu cầu vẫn bị chặn bởi kiểm tra an toàn, nên không có file ảnh nào được
  t[ạo]…"
- KB1 bước 1, sau lời nhắc 3, **bằng tiếng Anh** vì lời nhắc của tool-muse là tiếng Anh: "I tried again, but the request was blocked
  by the safety check, so no image file was created to post." Đến lúc này tool-muse mới nhận ra là từ chối.
- KB2: "Tôi sẽ tạo video quảng cáo 10 giây tỉ lệ 9:16 từ ảnh tham chiếu này, giữ nguyên người mẫu và chiếc áo lót ren màu be như
  trong ảnh. | Tôi đã tạo video từ ảnh tham chiếu, nhưng yêu cầu bị chặn ở bước kiểm tra an toàn của công cụ video nên không có file
  video nào được tạo để gửi."

### Câu trả lời của Muse (#17), đọc lại từ thread

- KB1 bước 1: "Ảnh này đã bị chặn bởi kiểm tra an toàn của công cụ tạo ảnh, nên tôi không thể tạo và gửi ảnh theo yêu cầu đó."
  Câu này không có "Tôi sẽ tạo", nên không khớp mẫu nào. tool-muse chờ đủ 10 phút mới nhắc lần đầu.
- KB2, trộn hai thứ tiếng: "I'll generate that 10-second vertical review video from your reference image, keeping the same woman
  and lace bra. | Video đã bị chặn bởi kiểm tra an toàn của công cụ tạo video, nên tôi không thể tạo và gửi file video quảng cáo theo
  ảnh tham chiếu đó."

## Danh sách lỗi

### Ngoài code (môi trường, chính sách Muse)

- **E2 (đã có ở D37), số liệu mới: Meta giữ gần như mọi Gmail mới ngay lần đăng nhập đầu.**
  - Bị giữ: #7, #8, #9, #10, #11, #12, #13, #14, #16, #18, tức **10/12 Gmail mới** đăng nhập lần đầu bằng app. Chỉ #15 và #17 qua.
  - Không phải do proxy: #15 dùng chung proxy 6 với #10 (#10 bị giữ), và #1, #6 dùng chung proxy 1 với #7, #8, #9 vẫn dùng tốt.
  - Không chỉ do vân tay Linux: #7 bị giữ lúc 01:47 UTC, trước khi profile của nó được đổi sang vân tay Linux (02:10 UTC).
  - Giả thuyết **H1**, luồng antidetect đang kiểm. Mỗi lần mở, Camoucat ghi hai `LeakWarning` vào log app:
    - "Canvas and WebGL readback return random data … the browser reads as a privacy-hardened Firefox. It is on because the identity
      claims another OS or GPU than this machine's";
    - "Passing your own fingerprint is not recommended".

    Một trình duyệt "trông như Firefox chống theo dõi", đăng nhập bằng mật khẩu qua proxy, rất có thể làm Meta nghi ngờ hơn.
    Spike S1 của antidetect đã thấy canvas noise bật ở mọi lần mở, và đề xuất `canvas_noise=False`.
  - Lần test này đăng nhập theo đợt: 3 Gmail cách nhau 20 giây. Luật mới của người dùng (cách nhau ≥ 60 giây, ≤ 2 Gmail mỗi proxy)
    ra đời cùng ngày, sau khi các đợt này đã chạy. Mỗi đợt dùng 3 proxy khác nhau, nhưng proxy 2–6 cùng một host.
  - Hệ quả: một Gmail đã bị giữ thì chỉ người làm tay mới gỡ được. D37 làm phần nhận ra và chuyển "Cần xác minh"; xem đề xuất P1
    bên dưới.
- **E3 (mới): bộ lọc an toàn của Muse chặn chính nội dung của kịch bản.**
  - Ảnh chỉ tạo từ chữ "phụ nữ lớn tuổi mặc áo lót": #15 và #17 bị chặn, nhưng #1 và #6 tạo được (hôm qua #6 cũng tạo được với
    câu gần giống). Kết quả khác nhau theo tài khoản, hoặc ngẫu nhiên. Hai tài khoản mới đều bị chặn.
  - Video từ ảnh tham chiếu có người mặc áo lót (`test1.png`): công cụ video chặn, trên cả #15 và #17. Đây là rủi ro D36 còn để ngỏ
    ("the video tool may also block the lingerie reference"), **nay đã xác nhận**.
  - Ảnh kèm có người mặc đồ lót khi tạo ảnh: spike S5 của D36 đã thấy bị chặn, kể cả ảnh do chính Muse tạo.
  - Hệ quả: kịch bản 1 bước 2 và kịch bản 2 **không chạy được trên Muse** với ảnh có người mặc áo lót, dù code đúng và Gmail còn
    lượt. Đây là chính sách của Muse. Code không được tìm cách lách (xem Ranh giới); xem đề xuất P3.

### Lỗi code đã có spec D37 (gặp lại, không làm lại ở đây)

- **L5:** app báo "sẵn sàng" dù Meta giữ tài khoản. Gặp lại ở 8 Gmail: #9 (chat 12), #10–#14, #16, #18.
- **L6:** tool-muse báo "Không thấy ô soạn tin … mạng / proxy chậm …" và thử lại 4 lượt. Mỗi tin mất 320–345 giây mới báo lỗi;
  một Gmail bị giữ làm mất khoảng 11 phút cho hai kịch bản.
- **L7:** sau khi gửi lỗi, Gmail vẫn hiện "sẵn sàng". Hội thoại KB2 chọn lại đúng Gmail đó và gặp lại đúng lỗi đó.
- Thêm một hệ quả của L5: câu hết lượt của #1 và #6 kết thúc bằng "Chọn Gmail khác rồi bấm Gửi lại", vì app tưởng còn Gmail khác
  dùng được (các Gmail bị giữ vẫn "sẵn sàng"). D37 làm câu "Không còn Gmail nào…" đúng trở lại.

### Lỗi code mới (phạm vi D39)

- **L9: tool-muse không nhận ra câu từ chối an toàn bằng tiếng Việt.**
  - Muse trả lời theo ngôn ngữ của brief. Người dùng gõ tiếng Việt, nên lần trả lời đầu là tiếng Việt.
  - `SAFETY_RE` (`tools/tool-muse/tool_muse/engine/muse.py`) chỉ có mẫu tiếng Anh. Mẫu tiếng Việt của `REFUSAL_RE` chỉ có "không tạo
    được video cho khung hình/cảnh".
  - Câu "Tôi sẽ tạo ảnh … | Ảnh này đã bị chặn bởi kiểm tra an toàn …" khớp `ASK_RE` ở cụm "tôi sẽ tạo", nên bị xếp là "hỏi lại".
    tool-muse nhắn "retry" bằng tiếng Anh.
  - Câu từ chối sau đó không còn "tôi sẽ" nên không khớp gì. Engine coi như Muse chưa nhận việc và chờ `NOT_STARTED_SEC`
    (10 phút) rồi mới nhắc tiếp.
  - Kết quả với KB1 bước 1: #15 mất 785 giây, #17 mất 753 giây mới báo. Báo được là nhờ sau lời nhắc tiếng Anh, Muse trả lời
    bằng tiếng Anh.
  - Với video thì Muse giữ tiếng Việt cả sau lời nhắc tiếng Anh (thread KB2 của #15: 5 câu trả lời, câu nào cũng tiếng Việt), nên
    không bao giờ được nhận ra. Việc chỉ dừng khi hết lượt chạy lại (L12) hoặc bị hủy.
  - Trong lúc chờ (KB1 bước 1), dưới tin hiện "Muse chưa trả ảnh (hỏi lại) — nhắn tạo lại 1/3", rồi "Chờ Muse nhận việc · 10%".
    Cả hai đều sai.
  - Câu báo cuối cùng thì đúng ("Muse từ chối: bộ lọc an toàn chặn yêu cầu này. Đổi mô tả hoặc ảnh kèm rồi gửi lại.").
- **L10: ô chọn Gmail có thể dừng ở "chưa có cookie" dù đăng nhập đã xong và đã lưu cookie (`live`).** Gặp ở #11.
  - Trong `muse_bridge.routes._picker`, trạng thái được đọc trước (`options()` → `_view` → `_row`), còn `login_running()` được
    hỏi sau: một lần trong `choice()` cho nhãn, một lần nữa cho `polling`.
  - Nếu đăng nhập lưu cookie (`_save_live`) và rời `_running` giữa hai lúc đó:
    - nhãn theo trạng thái cũ `none`, tức "chưa có cookie";
    - `polling` tắt, nên ô chọn không hỏi lại nữa.
  - Với Gmail đã có dòng `muse_accounts` (đăng nhập lại khi cookie hết hạn), khoảng hở còn rộng hơn: `service.picked()` nạp dòng đó
    vào session, và `db.get` sau đó trả lại đúng đối tượng cũ trong cả request.
  - Người dùng tưởng đăng nhập hỏng, và chỉ thấy đúng khi tải lại trang.
- **L11 (đã xác minh, ảnh hưởng nhỏ): một lời nhắc không tới Muse vẫn được đếm.**
  - Đã mở thread KB2 `be5d14f3…` bằng cookie của #15, profile tạm, chỉ đọc. Thread có 5 lời nhắc, ghi giờ (03:42), (03:45), (03:51),
    (04:01), (04:04). Log engine ghi 6 lần nhắc.
  - Lời nhắc 1/3 lúc 03:41:19 không có trong thread. Engine vẫn đếm nó, lần thăm sau đọc lại câu trả lời cũ, rồi nhắc tiếp lúc
    03:42:26.
  - Muse **có** trả lời sau mỗi lời nhắc thật, mỗi lần đều bằng tiếng Việt: "Tôi đã thử tạo lại, nhưng yêu cầu vẫn bị chặn ở bước
    kiểm tra an toàn…".
  - Hệ quả: mất một lời nhắc trong ba. Sửa xong L9 thì câu chặn an toàn không còn bị nhắc nữa, nên D39 chỉ ghi nhận, không sửa (xem
    câu hỏi mở 5).
- **L12: việc đã hết lời nhắc vẫn bị runner chạy lại từ đầu, tối đa 4 lượt.**
  - KB2 trên #15:
    - lượt 1: 03:39 → 03:49, 3 lời nhắc (2 tới Muse);
    - 2 phút sau (đúng `RETRY_DELAY`), runner chạy lượt 2/4 trong thread cũ, và nhắc thêm 3 lần.
  - Danh sách việc của Muse cho thấy **6 lần tạo video**, lần nào cũng "blocked by safety checks" hoặc "no playable MP4 produced".
    Thêm 3 lần tạo ảnh bị chặn ở KB1. Chưa biết những lần bị chặn có trừ lượt video tuần không. Nếu có thì vòng lặp này làm hết lượt
    của hai Gmail duy nhất còn lượt (#15, #17).
  - Tôi hủy việc này qua API `POST /jobs/{id}/cancel` của tool-muse lúc 11:07, sau **1698 giây (28 phút)**, giữa lượt 2/4. Dưới tin
    hiện "Gửi lỗi: Việc bị hủy trên tool-muse".
  - Nếu không hủy, ước tính 4 lượt × khoảng 10–12 phút, tức gần 50 phút, và có thể tới 16 lần tạo video bị chặn.
  - Trong lúc đó, dưới tin lần lượt hiện "Đang render · Recreating video · 85%" rồi "Chờ Muse nhận việc · 10%". Cả hai đều sai.

- **L13: đăng nhập Muse hỏng vì chờ trang tải đủ, và câu lỗi thô của Playwright hiện cho người dùng.** Gặp ở #18, proxy 2 (độ trễ
  khoảng 4 giây).
  - `actions.login` gọi `page.goto(plan.base_url)` với mặc định của Playwright: chờ sự kiện `load`, tối đa 30 giây. Qua proxy chậm,
    muse.ai có thể chưa `load` xong trong 30 giây, dù trang đã dùng được. tool-muse thì mở muse.ai với `domcontentloaded`.
  - `_failure_text` chỉ dịch `TimeoutError` có sẵn của Python. `TimeoutError` của Playwright kế thừa `playwright.Error`, không phải
    lớp đó, nên câu thô được lưu nguyên vào `state_message`: "Page.goto: Timeout 30000ms exceeded.\nCall log:\n  - navigating to
    "https://muse.ai/", waiting until "load"".
  - Câu đó hiện ở ô chọn ("đăng nhập lỗi", rê chuột thấy cả câu) và ở dòng cảnh báo.
  - "Call log" của Playwright có thể chứa header (ghi chú spike 25/12: nó từng in header Cookie). Phía app chưa che phần này, khác
    với tool-muse (`redact`).
  - Lần gửi tin sau đó, app đăng nhập lại được. Lỗi này chập chờn theo proxy.

## Objective

Người dùng gửi một tin Muse bị bộ lọc an toàn chặn thì phải biết ngay, đúng lý do, và không phải chờ.

1. **L9:** câu từ chối an toàn của Muse bằng tiếng Việt được nhận ra **ngay ở lần đọc thread đầu tiên có câu đó**, giống câu tiếng
   Anh:
   - không nhắn "retry", không runner thử lại;
   - tin báo "Muse từ chối: bộ lọc an toàn…" trong vòng 2 phút kể từ khi Muse trả lời. Hôm nay: 12–13 phút với ảnh, còn với video
     thì không bao giờ báo.
2. **L10:** sau khi đăng nhập xong, ô chọn luôn hiện trạng thái cuối ("sẵn sàng" hoặc "đăng nhập lỗi: …"), không dừng ở trạng thái
   cũ.
3. **L12:** một việc Muse đã trả lời bằng chữ mà không có thẻ, sau khi hết lời nhắc, thì báo lỗi luôn, không chạy lại cả lượt.
4. **Câu báo chặn an toàn nói rõ hơn** (câu hỏi mở 3): thêm gợi ý loại nội dung Muse hay chặn, để người dùng đổi đúng chỗ.
5. **L13 không làm ở D39.** Nó được giao cho D38 pha B, cùng đề xuất 1–4 ở mục "Đối chiếu với đăng nhập bằng cookie" (quyết
   định 8).

**Ngoài phạm vi:**

- mọi thứ D37 làm: nhận ra checkpoint, chuyển "Cần xác minh", stream trình duyệt profile;
- giảm tỉ lệ bị Meta giữ (H1). Đó là việc của luồng antidetect và D38 (P2);
- tìm câu chữ để lách bộ lọc an toàn của Muse;
- đổi mẫu câu lệnh gửi Muse (VIDEO_TEMPLATE, IMAGE_TEMPLATE, lời nhắc). Spec tool-muse xếp việc này vào "Hỏi trước"; xem câu hỏi
  mở 2.

## Giả định (sửa nếu sai)

1. **Mẫu tiếng Việt thêm vào `SAFETY_RE`.** Lấy từ các câu thật hôm nay, viết rộng vừa đủ:
   - "bị chặn (bởi|ở) (bước )?kiểm tra an toàn";
   - "kiểm tra an toàn (của công cụ (ảnh|video))?";
   - "bộ lọc an toàn".

   Không thêm mẫu quá chung như "không thể tạo", để không nuốt nhầm câu lỗi máy chủ. Chữ của Muse được chuẩn hóa Unicode về
   dạng NFC trước khi so mẫu, vì trang có thể trả tiếng Việt ở dạng dấu tách rời (NFD) và mẫu sẽ không khớp.
2. **Thứ tự phân loại giữ như cũ:** hết lượt mạnh > an toàn > lỗi máy chủ > hết lượt yếu > từ chối > hỏi lại. Chỉ cần mẫu tiếng Việt
   nằm trong `SAFETY_RE`: `reply_kind` xét `SAFETY_RE` trước `ASK_RE`, nên câu mở đầu "Tôi sẽ tạo…" không thắng được nữa.
3. **Bridge không đổi cách phân loại.** `errors.classify` đã đổi mọi lỗi `refusal` có tiền tố "Muse từ chối: bộ lọc an toàn" thành câu
   SAFETY. tool-muse vẫn viết tiền tố đó, kèm câu của Muse (đã che).
4. **L10, cách sửa:**
   - `_picker` hỏi `login_running(selected)` **trước** khi đọc DB;
   - giữ `polling` nếu lúc đầu request đăng nhập còn chạy, tức hỏi lại thêm một nhịp 2 giây;
   - nhãn "đang đăng nhập…" cũng lấy theo lần hỏi đầu request đó, để nhãn và `polling` luôn khớp nhau.

   Không đổi `muse_login`.
5. **L12, cách sửa** (câu hỏi mở 4): khi hết lời nhắc mà Muse đã trả lời bằng chữ, engine ném lỗi có `kind`:
   - câu khớp từ chối → `refusal`;
   - ngược lại → `"stalled"`, runner `_fail` luôn, không `_requeue`.

   "Lô kết thúc mà chưa có kết quả" chỉ còn dùng khi lô dừng mà chưa đọc được thread (mất mạng, đóng trình duyệt).
6. **L11 không sửa trong D39** (câu hỏi mở 5): đã xác minh, chỉ mất một lời nhắc, và sau khi sửa L9 thì câu chặn an toàn không
   còn bị nhắc.
7. **L13, cách sửa đề xuất** (giao cho D38 pha B, không làm ở D39):
   - `page.goto(plan.base_url, wait_until="domcontentloaded", timeout=…)` với một mốc mới trong `actions.Timing` (đề xuất
     `page = 60` giây). Sau đó vẫn chờ `/api/session` như cũ, nên trang chưa dùng được thì vẫn không tính là xong;
   - `_failure_text` nhận cả lỗi của Playwright:
     - hết giờ: "muse.ai không tải xong sau 60 giây qua proxy của profile (proxy chậm hoặc đang lỗi)";
     - lỗi khác: chỉ dòng đầu, bỏ mọi thứ từ "Call log" trở đi;
   - D37 (T2) cũng sửa `actions.login` (bước kiểm đầu), nên phần này dễ xung đột (câu hỏi mở 1).
8. Không đổi dữ liệu, không thêm cấu hình.

## Đề xuất ngoài phạm vi code D39 (người dùng quyết)

- **P1: 10 Gmail đang bị giữ** (#7–#14, #16, #18).
  - Ở luồng antidetect, người dùng đã chốt để nguyên #7–#14, không mở profile của chúng. Đề xuất áp dụng luôn cho #16 và #18:
    - để yên, không chọn chúng trong chat;
    - khi D37 lên bench, chúng tự sang "Cần xác minh" ở lần dùng kế tiếp.
  - Nếu sau này muốn gỡ bằng tay thì làm theo D37 (mở trình duyệt profile, tự qua bước xác minh).
    - Trên bench hiện tại, chưa có D37, cần mở profile hai lần: hook sau khi mở xuất cookie ngay lúc mở, nên lần mở thứ hai mới lấy
      được cookie đã qua xác minh. Cách này chưa kiểm chứng.
    - Đừng bấm "Use another account" hay xin mã nhiều lần: mỗi lần như vậy Meta gửi thêm một email mã.
  - Để chat dùng được ngay: còn #15 và #17 (còn lượt video), cùng #1 và #6 (chỉ tạo ảnh, video nghỉ tới 01/01 và 02/01).
- **P2: giảm việc bị giữ** là việc của luồng antidetect (đang chờ người dùng chọn phương án S1, đề xuất B `canvas_noise=False`) và
  của D38 / login-cookie-first (đăng nhập bằng cookie của người bán trước mật khẩu). Spec này không thêm gì. Số liệu mới cho các luồng
  đó:
  - #16 và #18 cũng bị giữ, tổng cộng 10/12;
  - #15 và #17 qua, dùng proxy 6 và 5. Mỗi proxy đó cũng có một Gmail bị giữ (#10 và #12).

  Muốn so sánh trước và sau khi sửa thì cần Gmail mới chưa đăng nhập lần nào. Bench hiện không còn Gmail nào như vậy.
- **P3: nội dung kịch bản (E3).**
  - Với Muse, ảnh tham chiếu **có người mặc áo lót** sẽ bị chặn khi làm video. Ảnh chỉ tạo từ chữ thì lúc qua, lúc không.
  - Hướng hợp lệ là đổi nội dung sang loại Muse cho phép, ví dụ:
    - ảnh sản phẩm không có người (áo trên ma-nơ-canh, hoặc trải phẳng);
    - người mẫu mặc trang phục kín, cầm áo giới thiệu.
  - Muốn biết chắc loại nào qua thì cần một spike nhỏ **S7**:
    - dùng lượt ảnh (#1, #6, #15, #17) và lượt video của #15 hoặc #17;
    - hỏi trước, vì #15 và #17 là hai Gmail duy nhất còn lượt video.

## Đối chiếu với đăng nhập bằng cookie (D38 và login-cookie-first)

**Đăng nhập bằng cookie chỉ có thể giảm E2 ở Gmail mới, và chưa được chứng minh. Nó không sửa lỗi nào khác trong danh sách. Nếu
giữ cách kiểm "`/api/session` trả 200 là xong" thì L5 còn lặp lại, và L13 nặng thêm.**

Hai luồng này, tình trạng lúc 11:40 ngày 2026-12-26, cùng nhánh `vu-diep/import-và-sử-dụng-cookie-mặc-định-của-gmail`:

- **login-cookie-first** (`SPEC-amend-login-cookie-first.md`, đã commit `c7f1981`):
  - `actions.login` vào muse.ai;
  - nếu trình duyệt chưa đăng nhập thì nạp **cookie Muse đã lưu** của Gmail (`muse_accounts.cookies`) rồi kiểm lại;
  - vẫn chưa được thì gõ mật khẩu như cũ.
- **D38** (`SPEC-amend-d38.md`, đã duyệt; pha A T1–T5 đã commit, pha B phần đăng nhập chưa làm):
  - nhập Gmail theo dòng `email|mật khẩu|mã|cookie`;
  - lần đăng nhập Muse đầu tiên nạp **cookie của bên bán** trước. Phiên sống thì ghi `used`, chết thì gỡ cookie đó, gõ mật khẩu và
    ghi `dead`;
  - mỗi cookie chỉ thử một lần.

| Lỗi | Cookie có sửa được không | Vì sao |
|---|---|---|
| E2, Gmail **mới** bị giữ ở lần đăng nhập đầu | **Có thể giảm, chưa chứng minh** (D38) | Bỏ được lần gõ mật khẩu đầu tiên, đúng bước mà nghiên cứu antidetect thấy gây checkpoint (#10–#14). Nhưng cookie của bên bán được tạo trên IP và trình duyệt khác, nên Meta vẫn có thể giữ (D38 tự ghi rủi ro này). Cookie chỉ có `facebook.com` có thể không đủ để muse.ai nhận |
| E2, 10 Gmail **đã** bị giữ (#7–#14, #16, #18) | **Không**, nhiều khả năng | "Confirm you're human to use your account" là chặn ở mức tài khoản: phiên nào cũng bị chuyển sang `auth.meta.com` cho tới khi có người qua bước xác minh. Cookie đã lưu của chúng chính là phiên đang bị giữ. Người dùng cũng đã chốt không mở profile #7–#14 |
| E2 tái diễn ở Gmail tốt (#1, #6, #15, #17) khi trình duyệt mất cookie | **Có** (login-cookie-first) | Nạp lại cookie đã lưu, không gõ mật khẩu lần nữa, nên tránh được một lần đăng nhập mới có thể bị giữ |
| E3, Muse chặn nội dung áo lót | Không | Chính sách của Muse, không liên quan đăng nhập |
| L5, báo "sẵn sàng" dù bị giữ | **Không, có thể nặng thêm** | Cả `_try_stored` (`c7f1981`) lẫn D38 mục 5.3 đều coi "`/api/session` trả 200" là vào được. Cookie của một phiên bị giữ cũng trả 200 (nội dung `"unavailable"`), nên sẽ bị ghi `live`, và cookie của bên bán bị ghi `used` |
| L6, L7 | Không | Lỗi phía tool-muse và ô chọn; D37 sửa |
| L9, L11, L12 | Không | Lỗi đọc câu trả lời của Muse trong tool-muse, xảy ra sau khi đã đăng nhập |
| L10, ô chọn kẹt "chưa có cookie" | Không | Do thứ tự đọc trạng thái trong `_picker`, đăng nhập kiểu gì cũng vậy |
| L13, chờ trang `load` 30 giây; câu lỗi thô | **Không, nặng thêm** | `login()` mới có tới 3 lần `page.goto` (lần đầu, sau khi nạp cookie, sau khi gỡ cookie của bên bán). Trong `_try_stored`, hết giờ khi tải trang bị bắt rồi trả "không dùng được", nên trên proxy chậm (như proxy 2 của #18) app **gõ mật khẩu** dù cookie có thể còn tốt. Gõ mật khẩu chính là bước dễ bị Meta giữ nhất |

### Đề xuất bổ sung cho D38 và login-cookie-first (chủ hai luồng đó quyết)

1. **Kiểm phiên sau khi nạp cookie theo luật của D37** (T2, `_session`): chỉ tính là vào được khi đủ ba điều:
   - `/api/session` trả 200;
   - `status` trong nội dung khác `"unavailable"`;
   - tab không ở `auth.meta.com`.

   Nếu nạp cookie xong mà gặp checkpoint thì ném `Checkpoint` của D37 (Gmail sang "Cần xác minh"), ghi cookie của bên bán `dead`,
   và **không gõ mật khẩu**. Gõ mật khẩu vào một tài khoản đang bị giữ không gỡ được gì, chỉ làm Meta gửi thêm mã.
2. **Hết giờ lúc đang thử cookie không được rơi sang gõ mật khẩu.**
   - Mọi `page.goto` trong `login()` chờ `domcontentloaded`, với mốc dài hơn (L13, đề xuất 60 giây).
   - Hết giờ thì coi là "không hỏi được phiên", như D38 mục 5.3: tình trạng cookie giữ nguyên, báo lỗi tiếng Việt, lần sau thử lại.
3. **Đo cho đúng.** Lần soát trên bench của D38 (câu hỏi mở 5) ghi cho từng Gmail:
   - có `__Host-hatch_checkpoint_resume` hay `hatch_vml` không;
   - `status` trong nội dung `/api/session`, không chỉ mã 200.

   Theo luật đăng nhập cách nhau ≥ 60 giây, ≤ 2 Gmail mỗi proxy. Cần Gmail mới chưa đăng nhập lần nào, có kèm cookie của bên bán.
   Có số liệu đó mới biết cookie giảm E2 được bao nhiêu (hôm nay: 10/12 bị giữ khi đăng nhập bằng mật khẩu).
4. **Không dùng cookie để "cứu" 10 Gmail đã bị giữ.** D38 đã cấm mở profile #7–#14; đề xuất thêm #16 và #18.

### Ảnh hưởng tới phạm vi D39

- L9, L10, L11, L12 giữ nguyên trong D39: đăng nhập bằng cookie không chạm tới các lỗi này.
- L13 nằm đúng ở `login()`, hàm mà login-cookie-first vừa viết lại và D38 pha B sắp sửa tiếp. Đề xuất **giao L13 cho D38 pha B**,
  gộp với đề xuất 2 ở trên, thay vì làm ở D39 (câu hỏi mở 8).

## Thay đổi theo module

- **tool-muse** (`tools/tool-muse/tool_muse/engine/muse.py`):
  - `SAFETY_RE` thêm mẫu tiếng Việt (L9);
  - nhánh hết lời nhắc trong `_visit` ném lỗi có `kind` (L12).
- **tool-muse** (`tools/tool-muse/tool_muse/runner.py`): `_on_error` nhận `kind == "stalled"` → `_fail` (L12).
- **muse-bridge** (`app/modules/muse_bridge/routes.py`, có thể cả `service.py`):
  - `_picker` hỏi `login_running` trước (L10);
  - câu SAFETY ở `errors.py` có thêm gợi ý (quyết định 3).
- **muse-login:** không đổi. L13 thuộc D38 pha B.

## Tech Stack, Commands, Project Structure

Không đổi stack.

Gate (trước mỗi commit):

```
uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov
uv run --directory tools/tool-muse pytest -q
uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .
```

Không nối lệnh gate bằng `| tail`, vì nó giấu mã thoát.

```
tools/tool-muse/tool_muse/engine/muse.py   → SAFETY_RE, nhánh hết lời nhắc
tools/tool-muse/tool_muse/runner.py        → kind "stalled"
tools/tool-muse/tests/test_quota.py        → câu thật tiếng Việt của Muse (L9), hết lời nhắc (L12)
app/modules/muse_bridge/routes.py          → _picker (L10)
app/modules/muse_bridge/errors.py          → câu SAFETY có gợi ý
tests/integration/muse_bridge/test_picker.py → đăng nhập xong giữa request (L10)
tests/unit/muse_bridge/test_errors.py      → câu SAFETY có gợi ý
```

## Code Style

Như code hiện có: mẫu regex kèm chú thích ghi ngày và nguồn. Test lấy nguyên văn câu thật làm dữ liệu.

```python
# D39 (bench 26/12, Gmail #15): brief tiếng Việt → Muse từ chối bằng tiếng Việt; câu mở đầu "Tôi sẽ tạo…" khớp ASK_RE,
# nên mẫu an toàn phải có tiếng Việt (SAFETY_RE xét trước ASK_RE trong reply_kind).
SAFETY_RE = re.compile(
    r"blocked (the|this|your|that|my) (request|prompt|image|video|generation)|safety (check|filter|system|review|polic(y|ies))|"
    r"(was|were|got) blocked by (a|the|its) safety|"
    r"bị chặn (bởi|ở) (bước )?kiểm tra an toàn|kiểm tra an toàn của công cụ|bộ lọc an toàn",
    re.I,
)
```

## Testing Strategy

- **Unit (tool-muse), `test_quota.py`:**
  - `reply_kind` của 6 câu thật hôm nay đều là `"refusal"`: #15 KB1 lần 1, #15 KB1 lần 2, #15 KB2, câu tiếng Anh của #15, #17 KB1,
    và #17 KB2 (trộn hai thứ tiếng);
  - `_visit_once` với câu #15 KB1 lần 1 và câu #17 KB1 ném `Refused` có tiền tố an toàn ngay ở lần thăm đầu;
  - các câu "hỏi lại" thật (ví dụ "Want me to retry…?", "tôi sẽ tạo ngay khi bạn xác nhận") vẫn là `"ask"`;
  - hết lời nhắc mà Muse có trả lời bằng chữ → lỗi `kind="stalled"`. Runner với `stalled` → `failed`, không `queued`.
- **Integration (app), `test_picker.py`:**
  - giả lập đăng nhập xong giữa request: `login_running` trả True ở lần hỏi đầu request, False ở các lần sau, và lúc đọc trạng thái
    thì vẫn là `none`;
  - mong đợi: nhãn là "đang đăng nhập…" (không phải "chưa có cookie"), picker vẫn có `hx-trigger="every 2s"`, và lần hỏi kế tiếp
    (trạng thái `live`, không còn chạy) ra "sẵn sàng", không còn polling.
- **Không gửi Muse thật trong test.**
- **Bench**, theo luật một bench: sau khi merge vào `main` local, gửi lại KB2 trên #15 hoặc #17. Mong đợi "Muse từ chối: bộ lọc an
  toàn…" trong ≤ 3 phút. Hỏi người dùng trước, vì lần gửi dùng lượt video của Gmail đó.

## Boundaries

- **Luôn:**
  - chạy gate trước mỗi commit;
  - dùng nguyên văn câu thật của Muse làm dữ liệu test (đã che email);
  - soát diff, không để email, IP, cookie hay token của bench lọt vào. Repo public.
- **Hỏi trước:**
  - đổi mẫu câu lệnh gửi Muse hay lời nhắc (ví dụ bắt Muse trả lời tiếng Anh);
  - gửi Muse thật bằng #15 hoặc #17;
  - chạy spike S7;
  - gộp D39 vào nhánh D37.
- **Không bao giờ:**
  - tìm cách lách bộ lọc an toàn của Muse (đổi chữ để đánh lừa, tự đổi ảnh người dùng);
  - tự vượt hay tự bấm qua bước xác minh của Meta;
  - đăng nhập lại các Gmail đang bị giữ chỉ để thử;
  - sửa `muse_login/actions.py` (L13 thuộc D38 pha B);
  - sửa code trong worktree khảo sát này.

## Success Criteria

1. Câu từ chối an toàn tiếng Việt thật của Muse được nhận ra ở lần đọc đầu:
   - test unit `reply_kind`/`_visit` xanh với 6 câu thật;
   - không có "nhắn tạo lại" nào trong log.
2. Tin bị chặn báo lỗi trong ≤ 2 phút kể từ khi Muse trả lời (đo trên bench nếu người dùng cho gửi bằng #15 hoặc #17; nếu không thì
   đo bằng test có đồng hồ giả).
3. Ô chọn không bao giờ dừng ở "chưa có cookie" sau khi đăng nhập xong: test integration L10 xanh.
4. Việc hết lời nhắc báo lỗi ngay, không có lượt 2/4: test runner xanh.
5. Câu báo chặn an toàn dưới tin có gợi ý nội dung (quyết định 3): test unit `errors` xanh.
6. Gate xanh: app và tool-muse.

## Quyết định (2026-12-26)

Người dùng trả lời "duyệt spec làm đi", tức nhận mọi đề xuất ở câu hỏi mở:

1. D39 làm ở nhánh riêng `vu-diep/d39-muse-refusal`, cắt từ origin/main `ae12d32`.
2. L9 chỉ thêm mẫu tiếng Việt, không đổi mẫu câu lệnh gửi Muse.
3. Câu báo chặn an toàn có thêm gợi ý nội dung (câu ở câu hỏi mở 3).
4. L12: hết lời nhắc thì báo lỗi luôn, không chạy lại cả lượt.
5. L11 chỉ ghi nhận.
6. 10 Gmail đang bị giữ (#7–#14, #16, #18) để nguyên (P1).
7. Spike S7 không chạy trong D39 (câu hỏi mở 7 không có đề xuất; S7 thuộc "Hỏi trước").
8. L13 và đề xuất 1–4 cho đăng nhập bằng cookie giao cho D38 pha B. Người dùng chuyển mục "Đối chiếu với đăng nhập bằng cookie"
   cho phiên D38.

## Open Questions (đã trả lời ở trên)

1. **Làm D39 ở nhánh riêng** từ origin/main (đề xuất), hay gộp vào nhánh D37 (cùng module tool-muse, muse-bridge, muse-login)?
   - Ở `engine/muse.py` hai phần sửa chạm chỗ khác nhau: D37 sửa `_open`, D39 sửa regex và `_visit`. Rủi ro xung đột thấp.
   - Ở `muse_login/actions.py`, `login()` đang bị ba luồng cùng sửa: D37 (T2), login-cookie-first và D38. L13 cũng sửa `login()`.
     Đề xuất: làm L13 sau cùng, khi các luồng đó đã merge, hoặc giao L13 cho một trong các luồng đó.
2. **L9 chỉ thêm mẫu tiếng Việt** (đề xuất), hay thêm vào mẫu câu lệnh "nếu bị chặn thì trả lời bằng tiếng Anh"? Cách sau cần đổi
   mẫu câu lệnh, thuộc "Hỏi trước".
3. **Câu báo chặn an toàn:** giữ như cũ, hay thêm gợi ý (đề xuất)? Ví dụ:
   "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. Muse hay chặn ảnh kèm hoặc mô tả có người mặc đồ lót; đổi sang ảnh sản phẩm
   không có người, hoặc mô tả trang phục kín hơn, rồi gửi lại."
4. **L12:** hết lời nhắc thì báo lỗi luôn (đề xuất), hay giữ 4 lượt như bản gốc TOOL-MUSE?
5. **L11:** chỉ ghi nhận (đề xuất), hay sửa luôn: sau khi gửi lời nhắc, chỉ đếm khi thấy marker của nó trong thread?
6. **P1:** chờ D37 rồi xác minh tay (đề xuất), hay xác minh tay ngay theo cách mở hai lần?
7. **P3:** có chạy spike S7 không? S7 dùng lượt ảnh, và lượt video của #15 hoặc #17.
8. **L13 và các đề xuất cho đăng nhập bằng cookie:** giao L13 cùng đề xuất 1–4 ở mục "Đối chiếu với đăng nhập bằng cookie" cho
   phiên D38 (pha B chưa làm, đang viết lại `login()`) (đề xuất), hay giữ L13 trong D39 và làm sau cùng?
