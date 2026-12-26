# Spec: muse-bridge — gửi tin chat sang tool-muse để tạo video

Module id: `muse-bridge` (xem `CAPABILITY-MAP.md`, D32). Phụ thuộc: `muse-login`, `chat`, `media`; gọi `tool-muse` qua
HTTP theo hợp đồng ở `SPEC-tool-muse.md`.
Trạng thái: **đã duyệt** ngày 2026-12-25 (bản 2: `tool-muse` là service trong compose, theo kết quả thử cùng ngày). Các câu
hỏi mở của bản trước đã có trả lời (xem cuối spec). (D36, 2026-12-26) Tin còn có thể tạo **ảnh**: xem mục "Tạo ảnh (D36)" và
`SPEC-amend-d36.md`.

Quy ước chung theo `SPEC-core.md`; chat theo `SPEC-chat.md` (hợp đồng gửi/nhận); kho tệp theo `SPEC-media.md`. Spec này chỉ ghi
phần riêng của `muse-bridge` và các chỗ phải sửa ở chat.

## Objective

Bước 4 trong lưu đồ của người dùng. Trong một hội thoại chat, người dùng chọn Gmail Muse, gõ prompt, đính ảnh tham chiếu rồi bấm
Gửi. Hệ thống làm lần lượt:

1. lấy cookie sống của Gmail (`muse-login`, đăng nhập nếu cần);
2. đưa nick đó vào `tool-muse` kèm cookie và proxy của profile;
3. gửi việc tạo video và theo dõi tới khi xong;
4. khi xong, video hiện thành tin nhận bên trái, như các tin nhận khác của chat.

Ba lỗi được báo ngay dưới tin gửi để người dùng chọn Gmail khác rồi bấm "Gửi lại": cookie hết hạn, hết lượt tuần, hết lượt theo
thời gian. Các lỗi khác chỉ hiện nguyên câu `tool-muse` báo (xử lý riêng để sau).

**Ngoài phạm vi:**

- kho kịch bản, gửi hàng loạt, bảng kết quả (`muse-scenes`, `muse-jobs`, `muse-results`, để sau);
- xử lý riêng từ chối nội dung, lỗi máy chủ Muse quá số vòng, quá giờ;
- video làm tư liệu tham chiếu (`tool-muse` chỉ nhận ảnh);
- hủy việc từ chat.

## Kết quả thử (2026-12-25)

Chi tiết ở `SPEC-tool-muse.md`:

- cookie xuất từ Camoucat dùng được trong Chrome của TOOL-MUSE, cả trên Windows lẫn trong container Linux (S2 `ready`);
- việc thật gửi tới Muse được. Gmail #1 đã hết lượt tuần, nên chưa ra video; đường báo hết lượt chạy đúng nhưng chậm, và sửa ở
  `tool-muse`;
- S4 (đăng nhập muse.ai bằng mật khẩu) người dùng đã chạy được.

Vì vậy `tool-muse` chạy thành service `tool-muse` trong cùng `compose.yaml`, và app gọi `http://tool-muse:8766`. **Cổng để coi
module là xong:** trên bench, một tin chat ra được video thật (cần Gmail còn lượt).

## Giả định

1. **Hội thoại chưa chọn Gmail** chạy như chat v1: chỉ lưu tin, trạng thái `saved`. Chọn Gmail rồi thì mọi tin gửi sau đó đi Muse.
2. **Bộ chọn ở đầu khung chat** (cần `muse.use`) có hai ô:
   - **Gmail Muse:** danh sách `eligible_accounts`, kèm trạng thái: "sẵn sàng"; "chưa có cookie"; "cookie hết hạn"; "đang đăng
     nhập…"; "đăng nhập lỗi: …"; "hết lượt tuần tới 01/01 08:00"; "hết lượt tới 14:30 25/12". Gmail đang hết lượt vẫn chọn được
     nhưng có dòng cảnh báo;
   - **Gmail thuộc một profile mà thiếu điều kiện của `muse-login`** (trạng thái, profile có 2 Gmail, chưa có proxy) hiện mờ,
     không chọn được, trong nhóm "Không dùng được cho Muse", kèm lý do, ví dụ "a@gmail.com — Profile test có 2 Gmail; Muse cần
     mỗi profile 1 Gmail" (sửa sau khi soát trên bench 2026-12-25: trước đó các Gmail này bị ẩn hẳn, ô chọn trống mà không báo
     vì sao). Gmail chưa thuộc profile nào thì không liệt kê. Không có Gmail nào dùng được thì dưới bộ chọn ghi một dòng ngắn:
     "lý do ghi trong ô chọn", hoặc Muse cần gì nếu ô chọn không có Gmail nào. Gmail đã lưu cho hội thoại mà nay không dùng được
     vẫn hiện là đang chọn (mờ), kèm cảnh báo lý do;
   - **chọn Gmail chưa có cookie sống thì đăng nhập ngay** (người dùng duyệt 2026-12-25): bridge gọi `start_login` của
     `muse-login` (chạy nền); bộ chọn hiện "đang đăng nhập…" (`login_running`), hỏi lại mỗi 2 giây cho tới khi xong rồi hiện
     "sẵn sàng" hoặc "đăng nhập lỗi: …". Lúc gửi vẫn gọi `ensure_cookies` (bước 4.3), hàm này trả ngay khi cookie đã sống.
     Bộ chọn hỏi `login_running` **trước** khi đọc trạng thái Gmail; lúc đó còn chạy thì nhãn là "đang đăng nhập…" và hỏi lại thêm
     một nhịp, nên không bao giờ dừng ở trạng thái cũ (D39, L10);
   - **Khung:** 9:16 (mặc định, như quy trình), 16:9, 1:1.

   **Thời lượng cố định 10 giây** như quy trình (người dùng chốt ngày 2026-12-25), không có ô chọn. Đổi bộ chọn lúc nào cũng được,
   áp dụng cho tin gửi sau. Lưu theo hội thoại.
3. **Một tin gửi là một video**, chạy trong một thread Muse mới (`tool-muse` tự mở `thread/new`, đúng mục 2 của quy trình).
   - **Lịch sử đi cùng (2026-12-26):** mọi tin kèm các tin cũ của hội thoại (chữ, ảnh) trong prompt, để đổi Gmail vẫn giữ ngữ cảnh; xem `SPEC-muse-history.md`.
   - Tin phải có chữ (prompt).
   - Tệp kèm: 0–9 ảnh JPG/PNG/WEBP. Thứ tự trong tin là Image 1, 2, 3…
   - Có video hoặc định dạng khác, quá 9 ảnh, hoặc không có chữ: tin `failed` ngay với lý do, không gọi `tool-muse`. Chat vẫn
     cho đính tối đa 10 tệp; bridge kiểm khi gửi.
4. **Gửi** chạy ở luồng nền, không chặn request:
   1. Gmail đang trong mốc hết lượt (`muse-login`): `failed` ngay với câu ở bảng lỗi.
   2. `GET /health`: không kết nối được thì `failed` "Không kết nối được tool-muse ở <địa chỉ>"; sai token thì `failed` "Token
      tool-muse không khớp (SC_TOOL_MUSE_TOKEN)"; `museOk: false` thì `failed` "tool-muse chưa nạp được engine Muse".
   3. Lấy cookie bằng `ensure_cookies`. Ghi chú dưới tin: "Đang đăng nhập Muse bằng a@gmail.com". Lỗi đăng nhập thì `failed`
      "Đăng nhập Muse lỗi: <lý do>".
   4. `PUT /accounts/gmail-<id>`, tên = email, kèm cookie và proxy của profile. Gửi ở mỗi lần gửi; `tool-muse` không làm gì khi
      không có gì đổi.
   5. `GET /accounts/gmail-<id>` báo `die`: `mark_expired`, quay lại bước 3 đúng một lần (bước 3 của lưu đồ: không có cookie sống
      thì đăng nhập).
   6. `POST /jobs` với `duration = 10`, khung của hội thoại, `ref = "msg-<mã tin>"`. Trả 409 (nick đang nghỉ) thì `set_blocked`
      và `failed` với câu hết lượt. Thành công thì tin ở trạng thái `sending`, ghi chú "Đã gửi tool-muse".
5. **Theo dõi:** một luồng nền hỏi `GET /jobs?ids=` mỗi 5 giây cho mọi việc chưa xong, rồi ghi `stage` và `progress` thành ghi
   chú dưới tin, ví dụ "Đang render · 45%". App khởi động lại thì tiếp tục hỏi các việc còn dở (mã việc lưu trong database).
6. **Xong:**
   - tải `GET /jobs/{id}/video` vào kho media bằng `media.service.store_file(source="incoming")`, tên tệp
     `muse-<mã hội thoại>-<mã tin>.mp4`;
   - `add_incoming(conversation_id, body="Video Muse · 10 giây · a@gmail.com", media_ids=[video], external_id="<mã việc>-video")`
     (chat giữ `external_id` không trùng trong một hội thoại, mà tin gửi đã mang mã việc);
   - tin gửi thành `sent`, `external_id` là mã việc. Link thread Muse lưu ở bảng `muse_jobs`;
   - `POST /jobs/{id}/ack` để `tool-muse` xóa bản của nó.
7. **Ba lỗi của bước 4**, xem bảng "Lỗi báo cho người dùng".
8. **Lỗi khác** (`errorKind` là `refusal`, `toolfail`, `other`, hoặc việc bị hủy): `failed` với nguyên câu `error` của
   `tool-muse`, tối đa 500 ký tự. Chưa xử lý riêng.
9. **"Gửi lại"** dưới tin lỗi: gửi lại đúng chữ và ảnh của tin đó bằng Gmail và khung **đang chọn** của hội thoại. Người dùng đổi
   Gmail ở bộ chọn rồi bấm. Mỗi lần gửi lại tạo một việc mới; tin cũ quay về `sending`.
10. Hai người cùng chọn một Gmail được. `tool-muse` chạy lần lượt từng video của mỗi nick.

## Lỗi báo cho người dùng

Giờ hiện theo giờ Việt Nam như các trang khác.

| Trường hợp | Nhận biết (`tool-muse`) | Câu dưới tin | Ghi vào `muse-login` |
|---|---|---|---|
| Cookie hết hạn | việc `failed` với `errorKind = logout` (Muse đăng xuất giữa chừng) | "Cookie Muse của a@gmail.com đã hết hạn. Chọn Gmail khác, hoặc bấm Gửi lại để đăng nhập lại." | `mark_expired` |
| Hết lượt tuần | `errorKind = quota`, `limitReason = "limit tuần"` | "a@gmail.com đã hết lượt video tuần này, dùng lại từ 01/01 08:00. Chọn Gmail khác rồi bấm Gửi lại." | `set_blocked(kind="week")` |
| Hết lượt theo thời gian | `errorKind = quota` với `limitReason` khác ("Muse hẹn giờ", "limit 24 giờ", "chưa rõ loại limit, tạm 24 giờ") | "a@gmail.com đang hết lượt, dùng lại từ 14:30 25/12. Chọn Gmail khác rồi bấm Gửi lại." | `set_blocked(kind="time")` |
| Gửi khi nick đang nghỉ | `POST /jobs` trả 409, cùng các trường trên | câu của loại tương ứng | như trên |
| Gửi bằng Gmail còn trong mốc hết lượt | `muse-login` | câu của loại tương ứng | — |

Câu gốc của Muse (`limitMsg`) lưu ở `block_message`, hiện khi rê chuột lên dòng lỗi.

(D36) Hai thay đổi ở bảng trên:

- **Không còn Gmail nào khác dùng được** (với video: không Gmail nào ngoài Gmail này mà không đang nghỉ): phần cuối "Chọn Gmail
  khác rồi bấm Gửi lại." đổi thành "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại." (không
  có mốc: "… thêm Gmail mới rồi bấm Gửi lại.").
- **Muse chặn vì bộ lọc an toàn** (`errorKind = refusal`, lỗi bắt đầu bằng "Muse từ chối: bộ lọc an toàn"): "Muse từ chối: bộ
  lọc an toàn chặn yêu cầu này. Muse hay chặn ảnh kèm hoặc mô tả có người mặc đồ lót; đổi sang ảnh sản phẩm không có người, hoặc
  mô tả trang phục kín hơn, rồi gửi lại." (D39)

(D37) **Meta giữ Gmail ở bước xác minh**:

- **Khi nào:** `errorKind = checkpoint` từ tool-muse, hoặc `Checkpoint` của `muse-login` lúc đăng nhập để gửi.
- **Câu dưới tin:** 'Meta đang bắt xác minh a@gmail.com. Gmail này đã chuyển sang "Cần xác minh" để xử lý tay; trong lúc chờ,
  chọn Gmail khác rồi bấm Gửi lại.'
- **Không còn Gmail nào khác dùng được:** phần cuối đổi thành "không còn Gmail nào khác dùng được: thêm Gmail mới, hoặc xác minh
  xong Gmail này rồi bấm Gửi lại."
- **Ghi vào `muse-login`:** gọi `mark_checkpoint`, nên Gmail sang "Cần xác minh" và rời ô chọn.
- **Cột `muse_jobs.error_kind`:** lưu `other`, vì ràng buộc CHECK của cột không có `checkpoint` và không chỗ nào đọc lại cột này.

(D41) **Video thay thế và lấy lại video** (`SPEC-amend-d41.md`):

- **Video thay thế:** việc xong có `note` thì tin nhận có thêm dòng "Muse: <ghi chú>" dưới "Video Muse · 10 giây · <gmail>".
- **Lấy lại video:** chạy `python -m app.tools.muse recover-video --job <id>[,<id>]`.
  - Chỉ cho việc video đã thất bại, có `thread_url` muse.ai, tin gửi vẫn còn.
  - Lệnh dùng nick tool-muse đang giữ, không đăng nhập. Nick "die" thì báo lỗi.
  - tool-muse nhận việc `recheck` trên thread đó. Việc và tin về "đang gửi" với ghi chú "Đang dò lại thread để lấy video đã có
    (không gửi gì, không tốn lượt)".
  - Vòng theo dõi giao video như mọi video khác.

## Tạo ảnh (D36)

- **Bộ chọn có ô Loại** (Video mặc định / Ảnh) cạnh ô Khung, lưu ở `muse_conversations.kind`. Đổi lúc nào cũng được, áp dụng cho
  tin gửi sau, như ô Khung.
- **Lúc gửi**, loại của hội thoại được chép vào `muse_jobs.kind`. Việc `image` gửi tool-muse với `kind: "image"`, không có
  `duration`. Ảnh kèm theo luật của video (0–9 JPG/PNG/WEBP); thiếu chữ thì báo "Muse cần chữ mô tả ảnh".
- **Xong**, bridge tải `GET /jobs/{id}/file` theo loại **của việc**, không theo loại hiện tại của hội thoại. Tệp lưu là
  `muse-<hội thoại>-<tin>.<webp|png|jpg>`; tin nhận ghi "Ảnh Muse · 9:16 · <email>" (khung đọc từ kích thước ảnh) với
  `external_id = "<mã việc>-image"`.
- **Lượt ảnh tách khỏi lượt video** (spike S5):
  - mốc hết lượt video của `muse-login` chỉ chặn tin Video trước khi gửi;
  - việc ảnh hết lượt thì báo "<email> đã hết lượt ảnh, dùng lại từ …", **không** gọi `set_blocked`;
  - khi Loại = Ảnh, bộ chọn ghi "<email> hết lượt video … ; tạo ảnh vẫn được" thay vì "gửi sẽ báo lỗi ngay".
- **"Gửi lại"** dùng loại đang chọn, như Gmail và Khung.
- **Tin Video không kèm ảnh:** từ "Đã gửi tool-muse" trở đi, mọi ghi chú dưới tin có thêm đuôi " · Không kèm ảnh tham chiếu: Muse
  tạo video chỉ từ chữ".
- **Chữ trong ô chọn Gmail rút gọn** (L3): "<email> · hết lượt tới 02/01", "<email> · đăng nhập lỗi". Câu đầy đủ nằm ở `title`
  của dòng đó.

## Thay đổi ở chat (cùng PR, mở rộng hợp đồng của `SPEC-chat.md`)

- **C1.** `register_outgoing_handler(handler, applies=None)`, với `applies(db, conversation_id) -> bool`. `send_message` chỉ đặt
  `sending` khi có handler áp dụng cho hội thoại đó; không thì `saved` như v1. Nếu không sửa, mọi tin của hội thoại chưa chọn
  Gmail sẽ đứng ở `sending` mãi.
- **C2.** Cột `chat_messages.delivery_note` (tối đa 200 ký tự) và `set_delivery(..., note=...)`: dòng chữ nhỏ dưới tin gửi đang
  `sending`.
- **C3.** Trang đang mở hỏi lại trạng thái các tin gửi chưa xong, cùng nhịp 5 giây với việc hỏi tin mới, để `failed` và ghi chú
  hiện ngay. Điều này sửa giả định 10 của `SPEC-chat.md` (v1 chỉ hiện trạng thái mới khi mở lại hội thoại).
- **C4.** Nút "Gửi lại" trên tin `failed` khi hội thoại có handler áp dụng. `register_retry_handler(handler)` để module gửi/nhận
  nhận lời gửi lại.
- **C5.** Block `conversation_tools` ở đầu khung chat cho module khác gắn giao diện; bridge đặt bộ chọn Gmail ở đó.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `muse.use` | Chọn Gmail cho hội thoại của mình, gửi tin sang Muse, bấm Gửi lại | `member` (và `admin`) |

Nhóm `member` vì thế có thêm một quyền, ngoài các quyền của D27/D31. Không cần migration dữ liệu: lúc app khởi động, bước đồng
bộ quyền thêm khóa mới và cấp cho nhóm mặc định của nó đúng một lần.

Cần thêm `chat.use`. Đính ảnh cần `media.upload` như chat. Thiếu `muse.use` thì không thấy bộ chọn, hội thoại chạy như chat v1.

## Dữ liệu (migration `0013_muse_bridge`)

Bảng `muse_conversations`:

| Cột | Ghi chú |
|---|---|
| `conversation_id` | Khóa chính, khóa ngoại tới `chat_conversations`, `CASCADE` |
| `gmail_account_id` | Khóa ngoại tới `gmail_accounts`, `SET NULL` (Gmail bị xóa thì hội thoại quay về chưa chọn) |
| `ratio` | `9:16` / `16:9` / `1:1`, mặc định `9:16` |
| `kind` | (D36, migration `0015`) `video` / `image`, mặc định `video` |
| `updated_at` | Giờ UTC |

Bảng `muse_jobs` (một dòng cho mỗi lần gửi hoặc gửi lại một tin):

| Cột | Ghi chú |
|---|---|
| `id` | |
| `message_id` | Khóa ngoại tới `chat_messages`, `SET NULL`: hội thoại bị xóa giữa chừng (D28) thì dòng còn lại, luồng theo dõi hủy rồi dọn việc ở `tool-muse` rồi mới xóa dòng |
| `gmail_account_id` | Gmail dùng cho lần gửi này |
| `runner_job_id` | Mã việc của `tool-muse`; trống khi chưa gửi tới được |
| `status` | `preparing` / `queued` / `running` / `done` / `failed` |
| `error_kind` | `logout` / `quota_week` / `quota_time` / `other` |
| `error` | Tối đa 500 ký tự |
| `thread_url` | Link thread Muse |
| `kind` | (D36) loại của hội thoại lúc gửi: `video` / `image` |
| `result_media_id` | Khóa ngoại tới `media_items` khi xong: video hoặc ảnh (D36 đổi tên từ `video_media_id`) |
| `created_at`, `updated_at` | Giờ UTC |

Chỉ mục: (`status`) cho vòng theo dõi; (`message_id`, `id`).

Thêm cột `chat_messages.delivery_note` (C2).

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_TOOL_MUSE_URL` | `http://tool-muse:8766` | Địa chỉ `tool-muse` trong mạng compose |
| `SC_TOOL_MUSE_TOKEN` | (trống) | Khóa dùng chung: `tool-muse` đọc cùng biến này từ `.env`. Trống thì không có bộ chọn Gmail, và trang chat ghi "Chưa cấu hình tool-muse" cho người có `muse.use` |
| `SC_TOOL_MUSE_POLL_SECONDS` | `5` | Nhịp hỏi trạng thái việc |

Thêm ba dòng vào `.env.example`. `uv run python -m app.tools.genkeys` in thêm một token ngẫu nhiên. Service `tool-muse` và volume
của nó thêm vào `compose.yaml` theo `SPEC-tool-muse.md`.

## Tech Stack bổ sung

Không thêm thư viện: `httpx2` (đã có) để gọi `tool-muse`.

## Commands

Theo `SPEC-core.md`. Lệnh chạy `tool-muse` ở `SPEC-tool-muse.md`.

## Project Structure

```
app/modules/muse_bridge/
  __init__.py          → register(app): route, quyền, handler gửi/gửi lại, bật/tắt luồng nền theo vòng đời app
  permissions.py       → muse.use
  models.py            → MuseConversation, MuseJob
  client.py            → ToolMuseClient: các API của SPEC-tool-muse.md, token, timeout; không giữ trạng thái
  errors.py            → việc tool-muse → loại lỗi + câu báo (logic thuần)
  payload.py           → kiểm tệp, data URL (logic thuần); dòng proxy lấy thẳng `MuseAccount.proxy_url` của muse-login
  service.py           → chọn Gmail cho hội thoại, chuẩn bị và gửi việc, gửi lại
  worker.py            → hàng gửi (luồng nền) + vòng hỏi việc; bật bằng `app.state.startup_hooks` (thêm vào app/main.py)
  routes.py            → POST /muse/conversations/{id} (Gmail, khung)
  templates/muse_bridge/_picker.html
app/modules/chat/      → C1–C5
migrations/versions/0013_muse_bridge.py
tests/unit/muse_bridge/, tests/integration/muse_bridge/   → tool-muse giả bằng httpx MockTransport
```

## Code Style

Theo `SPEC-core.md`. Riêng bridge: mọi câu báo lỗi đi qua `errors.py`, không ghép chuỗi ở chỗ khác.

```python
def classify(job: RunnerJob) -> Failure:
    """A failed tool-muse job → what to tell the user and what to record on the Gmail."""
    if job.error_kind == "logout":
        return Failure("logout", COOKIE_EXPIRED)
    if job.error_kind == "quota":
        kind = "quota_week" if job.limit_reason == WEEKLY_REASON else "quota_time"
        return Failure(kind, QUOTA_TEXT[kind], until=job.limit_until)
    return Failure("other", (job.error or "tool-muse báo lỗi không rõ")[:MAX_ERROR])
```

## Testing Strategy

- **Unit:**
  - `errors`: `logout`; `quota` với từng `limitReason`; 409 khi gửi; lỗi khác cắt ở 500 ký tự; câu báo có email và giờ Việt Nam
  - `payload`: có video, 10 ảnh, ảnh GIF, không có chữ thì bị từ chối với đúng lý do; data URL giữ đúng thứ tự (dòng proxy:
    `tool-muse` giải mã user/mật khẩu %xx của `proxy_url`, test ở `tools/tool-muse/tests/test_bridges.py`)
  - `client`: mọi request có `Authorization: Bearer …`, không có `Origin`
- **Integration**, với `tool-muse` giả và `ensure_cookies` giả:
  - hội thoại chưa chọn Gmail: tin `saved`, không gọi `tool-muse` (C1)
  - chọn Gmail rồi gửi chữ và 2 ảnh: `PUT /accounts/gmail-<id>`; `/jobs` có `account_id`, ảnh đúng thứ tự, `duration = 10`, khung
    của hội thoại; ghi chú tiến độ cập nhật; xong thì video vào kho, tin nhận bên trái có video, tin gửi `sent`, đã gọi `ack`
  - `tool-muse` báo nick `die` trước khi gửi: `mark_expired`, đăng nhập lại một lần, rồi gửi
  - việc lỗi `logout`: tin `failed` với câu cookie hết hạn, Gmail `expired`; bấm Gửi lại thì đăng nhập lại và gửi việc mới
  - `quota` tuần và theo thời gian, và 409 khi gửi: tin `failed` với câu và mốc đúng, Gmail bị chặn; gửi tiếp bằng Gmail đó trước
    mốc thì `failed` ngay, không gọi `tool-muse`; đổi Gmail rồi Gửi lại thì chạy
  - `tool-muse` không chạy, sai token, `museOk: false`: `failed` với đúng câu
  - app khởi động lại khi việc đang `running`: vòng theo dõi nhận tiếp, video vẫn về
  - không có `muse.use`: không có bộ chọn, POST bộ chọn bị 403; hội thoại của người khác bị 404
  - chat (C3): trang hỏi lại trạng thái tin `sending` và nhận `failed` cùng ghi chú
- **Trên bench, sau khi merge vào `main` local:** chọn Gmail còn lượt trong một hội thoại, gửi prompt kèm 2 ảnh, thấy video về;
  chọn Gmail đã hết lượt (Gmail #1), thấy câu hết lượt tuần.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho muse-bridge)

- **Luôn làm:**
  - chỉ gửi bằng Gmail người dùng đã chọn cho hội thoại
  - gửi token ở mọi request tới `tool-muse`
  - không ghi cookie, token, mật khẩu proxy hay data URL ảnh ra log; lỗi của httpx hoặc Playwright cắt phần header trước khi
    ghi
  - kiểm chủ hội thoại ở service cho mọi route, như chat
- **Hỏi trước:**
  - tự chuyển sang Gmail khác khi hết lượt hoặc hết hạn
  - gửi video làm tư liệu tham chiếu
- **Không bao giờ:**
  - tự gửi lại sau khi bị từ chối nội dung hoặc hết lượt
  - gọi đăng xuất hay reset agent của `muse-login` (hai hàm đó chỉ dành cho luồng tự xử lý lỗi làm sau)

## Success Criteria

1. Hội thoại chưa chọn Gmail: gửi "hello" vẫn chỉ lưu tin như chat v1.
2. Chọn Gmail A (chưa có cookie), gõ prompt, đính 2 ảnh, bấm Gửi. Dưới tin lần lượt hiện "Đang đăng nhập Muse bằng A", "Đã gửi
   tool-muse", "Đang render · …%". Khi xong, bên trái có tin nhận kèm video MP4 9:16 khoảng 10 giây, và video có trong `/media`.
3. `tool-muse` báo A hết lượt tuần: dưới tin hiện "A đã hết lượt video tuần này, dùng lại từ …"; bộ chọn ghi A "hết lượt tuần tới
   …". Gửi tiếp bằng A thì báo ngay, không tới `tool-muse`. Chọn Gmail B rồi bấm Gửi lại thì video về.
4. Hết lượt theo thời gian: tương tự, câu "đang hết lượt, dùng lại từ HH:MM dd/mm".
5. Muse đăng xuất A giữa chừng: dưới tin hiện câu cookie hết hạn. Bấm Gửi lại với A thì hệ thống đăng nhập lại A rồi gửi.
6. Trong mọi trường hợp trên, không video nào chạy trên Gmail khác Gmail đã chọn (kiểm bằng trường `account` của `GET /jobs`).
7. Tắt rồi bật lại app khi việc đang render: video vẫn về đúng tin.
8. Gate xanh, coverage ≥ 80%; trên bench một tin chat ra video thật bằng Gmail còn lượt.

## Open Questions

Không còn. Các câu đã chốt ngày 2026-12-25:

1. Sửa và bỏ phần thừa của TOOL-MUSE để tích hợp: thành module `tool-muse` (`SPEC-tool-muse.md`). Bỏ hẳn việc chuyển nick, nên
   không cần bản vá `pin_account`.
2. Thời lượng cố định 10 giây như quy trình. Khung vẫn cho chọn, mặc định 9:16.
3. Chạy được trên server: sau lần thử ngày 2026-12-25, người dùng muốn deploy code lên server thì `tool-muse` lên cùng. Vì vậy
   `tool-muse` là service trong `compose.yaml`, chạy Linux (Chrome + Xvfb), trên bench cũng như trên server.
