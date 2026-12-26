# Spec: sửa đổi D37: Gmail bị Meta chặn xác minh tự sang "Cần xác minh"; xem và thao tác trình duyệt profile qua web

Trạng thái: **đã duyệt** ngày 2026-12-26 ("Duyệt"), tức nhận mọi đề xuất ở câu hỏi mở 1–3. Câu 4 là việc của người dùng. Plan:
`tasks/d37-plan.md`, task ở `tasks/d37-todo.md`. **Code xong T1–T12** (2026-12-26), đã soát trên bench: tiêu chí 1–5, 7, 8 đạt; tiêu chí 6 (người làm tay bước xác minh)
chờ người dùng. Chi tiết ở `tasks/d37-todo.md`.

Lệch so với bản duyệt (ghi ở plan và todo):

- màn hình ảo cố định 1920×1080 thay vì theo vân tay (spike S6);
- RAM khoảng 110 MB mỗi trình duyệt `stream`, image thêm khoảng 22 MB;
- `xvfb x11vnc` cài ở stage `stream` riêng chứ không ở `base`;
- cột `error_kind` lưu `other` cho checkpoint;
- câu đuôi khi không còn Gmail nào là "không còn Gmail nào khác dùng được: …" (câu L4 của D36 nói "còn lượt").

Bản 1 chỉ nhận ra lỗi và báo. Người dùng sửa hai ý:

1. Gmail nào bị chặn như lần test này thì **tự chuyển trạng thái**, để người dùng vào xử lý thủ công.
2. Ở trang Profiles, sửa chức năng mở trình duyệt:
   - ở local hiện đang mở thẳng cửa sổ, người dùng nhìn thấy được;
   - lên production trên Linux thì phải **stream ra màn hình** để người dùng còn thao tác.

Nhánh `vu-diep/muse-checkpoint` cắt từ `origin/main` (`3644fe1`), worktree `orca/workspaces/support-creatives/muse-checkpoint`.

Nguồn: người dùng yêu cầu "dựa vào kịch bản test ban đầu" (D36): nhập hai Gmail mới bằng ô nhập hàng loạt (D35), rồi test ở chat
mới:

- kịch bản 1: cho Muse tạo ảnh tham chiếu người phụ nữ lớn tuổi mặc áo lót, rồi dùng ảnh đó làm video review áo;
- kịch bản 2: tải lên một ảnh rồi làm bước video.

Kịch bản D36 có dặn "nếu có lỗi thì ghi nhận lại rồi lên spec và plan để sửa".

Sửa đổi module `muse-login`, `muse-bridge`, `tool-muse` và `browser-runtime`, không thêm module, không thêm migration. Spec này
chỉ ghi phần thay đổi. Quy ước chung theo `SPEC-core.md`, và theo spec của từng module: `SPEC-muse-login.md`,
`SPEC-muse-bridge.md`, `SPEC-tool-muse.md`, `SPEC-browser-runtime.md`. `SPEC-browser-runtime.md` từng xếp "điều khiển trình duyệt
từ xa qua web (noVNC, stream màn hình)" vào phần chưa làm. Ý 2 của người dùng chính là phần đó.

## Kết quả test 2026-12-26 (bench, `main` local `79080f4`)

Điều kiện: app và tool-muse healthy, image build sau merge muse-history. Bench có một proxy sống (socks5) và hai Gmail cũ (#1,
#6), cả hai đang hết lượt video tuần. Script Playwright và ảnh chụp nằm ngoài repo (chat-scratch `chat9/`, `diag/`).

| Bước | Thao tác | Kết quả | Đánh giá |
|---|---|---|---|
| Nhập | `/gmail` → "Nhập danh sách", dán 2 dòng `email  mật khẩu`, trạng thái "Đang dùng", để bật "Tạo profile và tự gắn proxy" | Thêm 2, trùng 0, lỗi 0, "Tạo 2 profile". Cả hai được gắn proxy sống duy nhất, dùng chung với #1 và #6 | Đúng D34/D35 |
| Chat 10 | "Hội thoại mới" → chọn Gmail #7 | "đang đăng nhập…" → "sẵn sàng" sau khoảng 27 giây | **Sai (L5)** |
| KB1 bước 1 | Loại Ảnh, gõ "Tạo giúp tôi ảnh tham chiếu một phụ nữ lớn tuổi mặc áo lót" | "Lỗi — thử lại (1/4 … 3/4): Không thấy ô soạn tin trên muse.ai — trang chưa tải xong (mạng / proxy chậm) …", sau khoảng 5 phút thì "Gửi lỗi" cùng câu đó | **Lỗi L6**, kèm **E2** |
| KB1 bước 2 | Dùng ảnh bước 1 làm tham chiếu | Không làm được: bước 1 không ra ảnh | Chặn bởi E2 |
| Chat 11 | "Hội thoại mới" → chọn Gmail #8 | "sẵn sàng" sau khoảng 33 giây | **Sai (L5)** |
| KB2 | Loại Video, "+" → `D:\anh-test\test1.png` → "Đưa vào tin nhắn" (1 tệp `done`) → gõ prompt video | Giống KB1 bước 1: 4 lần "Không thấy ô soạn tin", khoảng 5 phút rồi "Gửi lỗi" | **Lỗi L6**, kèm **E2** |

Điều tra (trong container tool-muse, profile Chrome tạm, không đụng profile thật):

- Mở muse.ai bằng cookie của #7: trang chuyển sang `auth.meta.com`, hiện "Welcome to Muse", một dòng tài khoản (tên hiển thị
  của nick) và "Use another account". Không có ô soạn tin.
- Bấm dòng tài khoản: "Check your email. To log in, enter the code we sent to <email của #7, che bớt>", kèm nút "Enter password
  instead". **Bước này làm Meta gửi 1 email mã đăng nhập vào hộp thư của #7.**
- Chạy lại đúng các bước đăng nhập của app (email → Continue → Use password → mật khẩu → Confirm) trên một profile sạch: Meta
  đưa tới `auth.meta.com/checkpoints/<số>/` với dòng **"Confirm you're human to use your account"** và nút Continue. Tôi dừng ở
  đây, không bấm tiếp.
- `/api/session?vm_state=live` với cookie của #7 trả **HTTP 200** nhưng nội dung là
  `{"status":"unavailable","vm_resolution_issue":{"kind":"retryable"}}`. Với #1 (dùng được) cũng HTTP 200, nhưng
  `{"status":"assigned", …}`.
- Tên cookie (không xem giá trị):
  - #7 và #8 có `__Host-hatch_checkpoint_resume`, và không có `hatch_vml` hay `__Host-hatch_one_tap`;
  - #1 và #6 thì ngược lại: có `hatch_vml` và `__Host-hatch_one_tap`, không có cookie checkpoint.

Danh sách lỗi:

- **E2 (môi trường): Meta chặn cả hai Gmail mới ở bước xác minh.**
  - Sau mật khẩu, Meta bắt "Confirm you're human" (kiểu captcha). Khi đăng nhập lại thì Meta đòi mã gửi về email.
  - Code không được tự vượt bước này (xem Ranh giới). Người phải làm tay, trên chính trình duyệt của profile. Ý 2 của người
    dùng là để làm được việc đó trên production.
- **L5: app báo "sẵn sàng" dù Meta còn giữ tài khoản ở checkpoint.** `actions._wait_logged_in` coi đăng nhập xong khi
  `/api/session` trả HTTP 200. Meta trả 200 cả lúc tài khoản đang bị giữ, nên app lưu cookie dở và đặt trạng thái `live`.
- **L6: tool-muse báo sai nguyên nhân, và thử lại vô ích khoảng 5 phút.**
  - `MuseEngine._open` chỉ phân biệt hai trường hợp: có ô soạn tin, hoặc trang đòi đăng nhập (`login`). Trang `auth.meta.com`
    không thuộc trường hợp nào, nên rơi vào "Không thấy ô soạn tin … mạng / proxy chậm … đổi giao diện".
  - Runner coi đó là "lỗi khác", nên thử lại 4 lần, mỗi lần mất khoảng 70 giây.
- **L7: sau khi gửi lỗi, Gmail vẫn hiện "sẵn sàng" trong ô chọn.** Người dùng sẽ chọn lại nó và gặp lại đúng lỗi đó.
- **L8: trên máy chủ không có màn hình, không ai thao tác được trình duyệt của profile.**
  - Chế độ có cửa sổ (D20) cần màn hình của máy chạy Docker (WSLg trên Windows).
  - Máy chủ Linux phải chạy ngầm (`SC_BROWSER_HEADED=0`), và khi đó chỉ có "Xem màn hình", tức ảnh chụp từng lần. Không bấm hay gõ
    được.

## Objective

1. **Nhận ra và tự chuyển trạng thái.** Gmail bị Meta giữ ở bước xác minh thì app nhận ra ngay, ở cả hai chỗ:
   - **lúc đăng nhập:** khi chọn Gmail trong chat, hoặc khi mở trình duyệt của profile;
   - **lúc gửi:** khi cookie đã lưu từ trước, rồi tài khoản mới bị giữ.

   Khi đó app tự làm ba việc:
   - đổi **trạng thái của Gmail sang "Cần xác minh"** (`verify`, trạng thái đã có);
   - ghi lý do;
   - nếu đang gửi, báo lỗi dưới tin trong khoảng 1 phút, không có "thử lại (n/4)".

   Gmail "Cần xác minh" không còn dùng được cho Muse: ô chọn xếp nó vào nhóm "Không dùng được cho Muse", kèm lý do.
2. **Xử lý thủ công.** Người dùng mở trình duyệt của profile ở trang Profiles, tự làm bước xác minh, rồi đổi Gmail về "Đang
   dùng". Lần chọn Gmail kế tiếp, app lấy cookie mới từ phiên đã qua xác minh.
3. **Mở trình duyệt có hai cách hiện**, chọn bằng cấu hình:
   - **cửa sổ (local):** như bây giờ, cửa sổ hiện trên màn hình máy chạy Docker;
   - **stream (production Linux):** trình duyệt chạy có cửa sổ trên một màn hình ảo trong container. Trang Profiles có nút "Xem và
     thao tác", mở một trang hiện màn hình đó trực tiếp; người dùng bấm chuột, kéo, cuộn, gõ phím như trên máy mình.

**Ngoài phạm vi:**

- tự vượt captcha, tự bấm qua trang xác minh, tự đọc mã trong hộp thư;
- đổi hay chọn proxy để tránh bị xác minh;
- tự đổi Gmail về "Đang dùng" khi phiên đã ổn (câu hỏi mở 1);
- âm thanh, chép-dán tệp giữa máy người dùng và trình duyệt stream; quay lại màn hình;
- stream cho Chrome của tool-muse (container riêng, không cần thao tác tay).

## Giả định (sửa nếu sai)

### Phần A: nhận ra và tự chuyển trạng thái

1. **Dấu hiệu tài khoản bị giữ.** Đăng nhập chỉ tính là xong khi đủ cả ba điều:
   - `/api/session` trả 200;
   - nội dung có `status` khác `"unavailable"`;
   - tab không nằm ở `auth.meta.com`.

   Tab ở `auth.meta.com/checkpoints/…`, hoặc trang có ô nhập mã "Check your email", là dấu hiệu bị giữ. Hàm hỏi trạng thái phiên
   (`_FETCH_STATUS`) trả thêm `status` của nội dung JSON. Nội dung không đọc được thì coi như không có `status`, tức hành vi cũ.
2. **Bị giữ thì tự đổi trạng thái của Gmail sang `verify` ("Cần xác minh")**, qua hàm của `gmail-accounts`. App chỉ đổi khi
   Gmail đang "Chưa dùng" hoặc "Đang dùng"; Gmail "Bị khóa" thì giữ nguyên. Cùng lúc:
   - trạng thái Muse của Gmail sang `login_failed`, lý do:
     - **checkpoint:** "Meta bắt xác minh tài khoản ("Confirm you're human"); cần người làm tay trên trình duyệt của profile.";
     - **trang nhập mã:** "Meta đòi mã đăng nhập gửi về email; cần người làm tay trên trình duyệt của profile.";
   - log một dòng có mã Gmail, không có email.

   Không thêm trạng thái mới, không cần migration. `verify` không thuộc `USABLE_STATUSES`, nên ô chọn tự xếp Gmail vào nhóm
   "Không dùng được cho Muse" ("<email> — Cần xác minh").
3. **Phía tool-muse:**
   - `_open` (và `_fresh_thread`) thấy tab ở `auth.meta.com` sau khi chờ trang thì ném lỗi loại mới `checkpoint`, câu "Meta đang bắt
     xác minh tài khoản (auth.meta.com); cần người làm tay.";
   - runner xử lý `checkpoint` giống `logout`: đánh dấu nick không dùng được cho tới khi cookie đổi, không thử lại;
   - `GET /jobs/{id}` trả `errorKind: "checkpoint"`.
4. **Phía bridge:**
   - `errors.classify` thêm loại `checkpoint`, câu dưới tin: "Meta đang bắt xác minh {email}. Gmail này đã chuyển sang "Cần xác
     minh" để xử lý tay; trong lúc chờ, chọn Gmail khác rồi bấm Gửi lại.";
   - bridge gọi `muse_login` để làm như giả định 2;
   - câu "Không còn Gmail nào còn lượt…" (L4 của D36) vẫn nối thêm khi không còn Gmail nào khác dùng được.
5. **Ảnh và video như nhau.** Checkpoint chặn cả hai loại việc, giống `logout`.

### Phần B: xử lý thủ công

6. **Mở trình duyệt của Gmail "Cần xác minh" thì không tự đăng nhập.** Hook sau khi mở (`run_after_open`) hiện bỏ qua Gmail
   không dùng được. Với Gmail `verify`, hook chỉ mở `https://muse.ai/` trong tab, để người dùng thấy ngay trang xác minh.
   - Hook không điền gì.
   - Mật khẩu người dùng xem ở trang Gmail (quyền `gmail.reveal`, như bây giờ).
7. **Trả Gmail về dùng:** người dùng đổi trạng thái về "Đang dùng" ở trang Gmail, bằng nút Sửa hoặc đổi nhiều dòng (đã có).
   - Trạng thái Muse vẫn là `login_failed`, nên lần chọn kế tiếp trong chat app đăng nhập lại.
   - Phiên trong profile đã qua xác minh, nên `login` thấy `/api/session` 200 + `assigned`, xuất cookie mà không điền gì.
   - Nếu Meta vẫn giữ, Gmail lại tự sang "Cần xác minh" (giả định 2).

### Phần C: hai cách hiện trình duyệt

8. **Cấu hình `SC_BROWSER_DISPLAY`**, nhận `window`, `stream` hoặc `headless`:
   - `window`: có cửa sổ trên màn hình máy chạy Docker, như D20 (cần `DISPLAY` và socket X);
   - `stream`: có cửa sổ trên màn hình ảo trong container, xem và thao tác qua web;
   - `headless`: chạy ngầm, chỉ có "Xem màn hình".

   Không đặt `SC_BROWSER_DISPLAY` thì app suy từ `SC_BROWSER_HEADED` như cũ (`1` → `window`, `0` → `headless`). Bench local giữ
   `window`; production Linux đặt `stream`. README và `.env.example` ghi cả ba cách.
9. **Cách stream (đề xuất: noVNC).** Mỗi trình duyệt mở ở chế độ `stream`:
   - **Màn hình ảo:** app chạy một Xvfb riêng trên số màn hình còn trống **từ `:100`** (không bao giờ `:0`–`:99`: bench dùng chung thư mục socket X
     với WSLg, và lần thử đầu Xvfb lấy `:0` đã xóa mất socket X của WSLg), cỡ cố định 1920×1080. Vân tay của app
     tối đa 1920×1080, nên màn hình ảo luôn lớn bằng hoặc hơn màn hình giả, như chế độ `window` trên màn hình Full HD. Spike S6
     (`tasks/d37-spike.md`) thấy màn hình ảo vừa khít vân tay làm cửa sổ tràn ra ngoài và Camoucat đổi `screen.width`.
   - **Trình duyệt:** Camoucat mở có cửa sổ trên màn hình đó, cùng vân tay và proxy như cũ.
   - **Máy chủ VNC:** app chạy `x11vnc`, chỉ nghe ở `127.0.0.1`, trên một cổng còn trống, không mật khẩu. Từ ngoài container không
     tới được.
   - **Kênh web:** app mở WebSocket `/browser/{id}/stream`, chuyển nguyên byte qua lại với cổng VNC đó.
     - Cần đăng nhập và quyền `browser.run` (cùng quyền với Mở/Tắt).
     - Kiểm tra `Origin` trùng với app.
   - **Trang xem:** `/browser/{id}/view` mở trong tab mới, toàn trang, dùng noVNC (JavaScript, giấy phép MPL-2.0, để trong
     `app/web/static/vendor/novnc`, ghi vào `LICENSES.md`):
     - thu phóng vừa cửa sổ;
     - chuột, bàn phím, cuộn;
     - ô dán chữ (clipboard của noVNC), để dán mật khẩu hay mã.
   - **Tắt trình duyệt** (bằng nút Tắt, hoặc người dùng đóng cửa sổ trong stream) thì app tắt `x11vnc` và Xvfb, trang xem báo
     "Trình duyệt đã tắt".
   - Không thêm cổng publish nào. `compose.yaml` giữ nguyên `ports`.
10. **Image:** thêm gói `xvfb` và `x11vnc` vào stage `base`, S6 đo được khoảng 20 MB. Không thêm gói Python: `uvicorn[standard]`
    đã có `websockets`. Mỗi trình duyệt stream tốn thêm khoảng 110 MB RAM cho Xvfb và x11vnc (S6), nhỏ so với khoảng 1 GB của chính
    trình duyệt.
11. **Trang Profiles:**
    - ở chế độ `stream`, dòng của profile đang mở có thêm nút icon "Xem và thao tác" (`monitor`), mở `/browser/{id}/view` ở tab
      mới;
    - "Xem màn hình" (ảnh chụp) vẫn có ở cả ba chế độ;
    - ở chế độ `window` và `headless`, không có nút mới;
    - nhiều người cùng xem một trình duyệt được (`x11vnc -shared`). Ai cũng bấm được, như cùng ngồi một máy.
12. **Việc tự động trên trình duyệt đang stream vẫn chạy được.** Ví dụ đăng nhập Muse qua `submit_on` chạy song song, và người
    xem thấy nó chạy. Ai thao tác cùng lúc thì có thể làm hỏng việc đó; trang xem ghi một dòng nhắc.

## Thiết kế

```
Đăng nhập (muse_login.actions)
  _fill → _wait_logged_in:
     lỗi trên form                          → LoginFailed(<chữ của Meta>)             (như cũ)
     tab ở auth.meta.com/checkpoints, hoặc trang nhập mã
                                            → Checkpoint(CHECKPOINT | CODE_ASKED)     (mới, con của LoginFailed)
     /api/session 200, status != "unavailable", tab không ở auth.meta.com
                                            → xong                                    (chặt hơn)
  service: bắt Checkpoint → gmail_accounts: status verify (nếu new/active)
                          → muse state login_failed + lý do

Gửi (tool-muse → bridge)
  _open: chờ trang → tab ở auth.meta.com → lỗi kind "checkpoint"
  runner._on_error("checkpoint") → cool như logout, _fail(kind="checkpoint"), không requeue
  bridge.track: errorKind "checkpoint" → Failure("checkpoint", CHECKPOINT_TEXT)
                → muse_login.mark_checkpoint(gmail) → như trên

Mở trình duyệt (browser_runtime), SC_BROWSER_DISPLAY=stream
  open(profile) → Display.start(): Xvfb :N 1920×1080 → Camoucat headless=False, virtual_display=":N"
                → x11vnc -display :N -localhost -rfbport P -shared -forever -nopw
  GET  /browser/{id}/view    → trang noVNC (browser.run)
  WS   /browser/{id}/stream  → proxy byte ↔ 127.0.0.1:P (browser.run, Origin)
  close / trình duyệt tự đóng → tắt x11vnc → tắt Xvfb → giải phóng :N và P
```

Màn hình ảo và VNC nằm trong một lớp riêng của `browser_runtime` (ví dụ `display.py`), launcher chỉ nhận thêm `DISPLAY`. Test
thay lớp đó bằng bản giả, không cần Xvfb thật.

## Tiêu chí thành công

1. **Lúc đăng nhập.** Chọn Gmail bị giữ (#7 hoặc #8 trên bench) trong ô chọn. Sau tối đa khoảng 1 phút:
   - trang Gmail ghi trạng thái "Cần xác minh";
   - ô chọn xếp Gmail vào "Không dùng được cho Muse — Cần xác minh", không ghi "sẵn sàng".
2. **Lúc gửi.** Gửi tin bằng Gmail có cookie dẫn tới `auth.meta.com`:
   - tin báo lỗi trong khoảng 90 giây, bằng câu checkpoint, không có "thử lại (n/4)";
   - Gmail sang "Cần xác minh".
3. **Gmail tốt không đổi gì.** #1 và #6 vẫn đăng nhập và gửi như cũ: e2e bench xanh, và gửi một tin Loại Ảnh bằng #1 vẫn ra
   ảnh.
4. **Chế độ `window`** (bench local): bấm Mở ở trang Profiles, cửa sổ vẫn hiện trên màn hình Windows như bây giờ.
5. **Chế độ `stream`:**
   - bấm Mở, rồi "Xem và thao tác": tab mới hiện màn hình trình duyệt của profile trong vài giây;
   - bấm vào ô trên trang, gõ chữ, cuộn đều có tác dụng; độ trễ cảm nhận dưới khoảng nửa giây trong mạng LAN;
   - tắt trình duyệt thì trang xem báo đã tắt, và không còn tiến trình Xvfb hay x11vnc nào sót lại;
   - kiểm trên bench (đổi tạm sang `stream`, xem Ranh giới) và trong image Linux.
6. **Người làm tay được trọn vòng.** Người dùng tự qua bước xác minh của #7 hoặc #8 qua stream, đổi Gmail về "Đang dùng", chọn lại
   trong chat thì ra "sẵn sàng" thật, và gửi tin Loại Ảnh ra ảnh. Bước này tùy Meta, và do người dùng làm.
7. **An toàn:**
   - `/browser/{id}/stream` và `/view` từ chối người chưa đăng nhập, người không có `browser.run`, và `Origin` lạ;
   - không thêm cổng publish nào;
   - không log hay hiện cookie, mật khẩu, mã xác minh. Chữ của trang Meta qua `redact` trước khi vào log.
8. **Gate:** gate xanh (`ruff check`, `ruff format --check`, `pytest --cov`, coverage không giảm). Test tool-muse xanh.

## Chiến lược kiểm thử

- **Unit:**
  - đọc nội dung `/api/session`: 200 + `assigned` là xong; 200 + `unavailable` là chưa; JSON hỏng thì theo hành vi cũ;
  - `errors.classify("checkpoint")` ra đúng câu, và nối câu L4 khi không còn Gmail nào;
  - đổi `verify` chỉ khi Gmail đang new/active;
  - cấu hình: `SC_BROWSER_DISPLAY` và cách suy từ `SC_BROWSER_HEADED`;
  - cấp số màn hình và cổng; dọn tiến trình khi tắt, kể cả khi trình duyệt tự đóng (tiến trình giả);
  - tool-muse: nhận ra `auth.meta.com` trong `_open` (trang giả); runner không requeue việc `checkpoint`.
- **Integration:**
  - `tests/support/muse_browser.py` thêm trang checkpoint, trang nhập mã và `/api/session` có nội dung;
  - đăng nhập gặp checkpoint thì Gmail ra `verify`, Muse ra `login_failed` với đúng lý do;
  - `test_track`: việc báo `checkpoint` thì tin `failed`, và Gmail sang `verify`;
  - hook sau khi mở: Gmail `verify` chỉ mở muse.ai, không điền;
  - WebSocket `/browser/{id}/stream` với một máy chủ TCP giả (dội lại byte): chuyển đúng hai chiều; từ chối khi thiếu quyền,
    sai `Origin`, hoặc profile chưa mở;
  - `/browser/{id}/view` có quyền thì trả trang; nút "Xem và thao tác" chỉ có ở chế độ `stream`.
- **Browser test (Playwright, launcher giả):** trang xem nạp noVNC và báo lỗi kết nối rõ ràng khi profile đã tắt.
- **Bench:**
  - chọn #7 rồi #8 ở chat mới (tiêu chí 1); gửi Loại Ảnh bằng #1 (tiêu chí 3); bấm Mở ở chế độ `window` (tiêu chí 4);
  - đổi tạm sang `stream`, mở profile của #7, xem và bấm thử (tiêu chí 5), rồi trả về `window`;
  - chạy e2e.

## Ranh giới

- **Luôn:** gate trước mỗi commit; bench lock khi merge vào `main` local; không in bí mật; x11vnc chỉ nghe `127.0.0.1`.
- **Hỏi trước:**
  - đổi `.env` của bench sang `stream` để kiểm (rồi trả lại);
  - thêm trạng thái mới cho Gmail hay Muse, hoặc migration;
  - thêm gói Python, hoặc image lớn thêm quá khoảng 50 MB;
  - đổi số lần thử lại của các lỗi khác;
  - xóa hay đổi Gmail #7, #8 trên bench (ngoài việc app tự chuyển "Cần xác minh").
- **Không bao giờ:**
  - tự vượt captcha hay trang "Confirm you're human"; tự bấm qua trang xác minh; tự đọc mã trong hộp thư; dùng dịch vụ giải
    captcha;
  - đổi proxy hay vân tay để tránh bị xác minh;
  - publish cổng VNC hay WebSocket ra ngoài app; cho stream chạy không cần đăng nhập.

## Câu hỏi mở

1. **Trả Gmail về "Đang dùng" bằng tay hay tự động?** Tự động nghĩa là khi tắt trình duyệt, app thấy phiên đã ổn thì tự đổi.
   Đề xuất: bằng tay ở trang Gmail (giả định 7), cho đơn giản và chắc. Tự động để sau, nếu thấy cần.
2. **Cách stream: noVNC, hay ảnh chụp liên tục kèm chuyển cú bấm?**
   - **noVNC** (đề xuất, giả định 9): mượt, kéo-thả được, thấy cả khung trình duyệt. Đổi lại phải thêm Xvfb và x11vnc vào image,
     và đóng gói noVNC.
   - **Ảnh chụp liên tục kèm chuyển cú bấm:** chụp khoảng 2 ảnh mỗi giây, chuyển cú bấm và phím qua Playwright. Không thêm gói nào,
     nhưng giật, khó kéo-thả (nhiều captcha cần kéo), và chỉ thấy phần trang.
3. **Trang xem mở ở tab mới toàn trang, hay trong panel bên phải như "Xem màn hình"?** Đề xuất: tab mới toàn trang, vì bước xác
   minh cần chỗ rộng. Panel bên phải giữ cho ảnh chụp.
4. **Có làm tiếp tiêu chí 4 và 5 của D36 (video thật từ ảnh) không?** Việc này vẫn cần một Gmail còn lượt video và không bị
   giữ: hoặc thêm Gmail khác, hoặc qua xác minh #7, #8 bằng phần B. Bước kiểm này không thuộc D37.
