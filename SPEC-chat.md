# Spec: chat — màn hình chat

Module id: `chat` (xem `CAPABILITY-MAP.md`, D22). Phụ thuộc: `media` (và `identity`).
Trạng thái: **bản nháp, chờ duyệt**. Đã chốt ngày 2026-12-25: bản đồ module, Q1–Q6 theo đề xuất, giả định 4 và 6 theo câu trả
lời của người dùng.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`; tải lên, ảnh đại diện, trình chiếu và tải về
theo `SPEC-media.md`. Spec này chỉ ghi phần riêng của `chat`.

## Objective

Màn hình chat theo hai ảnh mẫu người dùng gửi. Người dùng gõ chữ, đính kèm ảnh/video (chọn từ máy, dán, kéo thả) rồi gửi. Tin
hiện thành bong bóng: tin gửi bên phải, tin nhận bên trái. Trong khung chat, ảnh và video chỉ hiện ảnh đại diện; bấm vào thì mở
trình chiếu các ảnh/video của hội thoại. Ở cả khung chat và trình chiếu đều tải tệp về máy được. Mọi tin nhắn được lưu để xem
lại.

**v1 chưa nối với bên nào.** Bấm "Gửi" chỉ lưu tin. Việc gửi đi và nhận về do một module khác người dùng gắn sau, qua mục
"Hợp đồng" bên dưới. Tin nhận (bên trái) ở v1 chỉ đến từ lệnh demo.

**Người dùng (có quyền) cần:**

- tạo hội thoại, đổi tên, chuyển giữa các hội thoại;
- gửi chữ kèm tối đa 10 ảnh/video mỗi tin;
- xem lại tin cũ (cuộn lên thì tải thêm);
- mở trình chiếu các ảnh/video trong hội thoại, tải về.

**Ngoài phạm vi v1:**

- những phần của ảnh mẫu 1 để sau (Q4): thẻ tệp tài liệu (MD/PDF), nút gợi ý trả lời viền nét đứt, thả cảm xúc, nút micro và
  ghi âm
- sửa, xóa, thu hồi tin; xóa hội thoại
- tìm trong tin nhắn
- định dạng markdown, tự biến link thành liên kết
- trả lời trích dẫn một tin
- chia sẻ hội thoại cho người khác, admin xem hội thoại của người khác
- dòng "đang soạn tin...", thông báo khi có tin mới
- gửi tin ra ngoài (thuộc module gửi/nhận gắn sau)

### Giả định

1. **Hội thoại riêng từng người** (Q2): chỉ người tạo thấy và gửi được; admin cũng không xem được hội thoại của người khác.
   Tệp đính kèm vẫn nằm trong kho chung (giả định 8 của `SPEC-media.md`).
2. **Nhiều hội thoại** (Q1):
   - cột trái liệt kê, hội thoại có tin mới nhất ở trên;
   - tạo mới bằng nút "Hội thoại mới"; đổi tên tại chỗ ở đầu khung (1–100 ký tự);
   - tên mặc định "Hội thoại mới". Gửi tin đầu tiên mà chưa đổi tên thì lấy 60 ký tự đầu của tin làm tên; tin chỉ có tệp thì
     tên là "Ảnh/video dd/mm HH:mm".
3. **Một tin nhắn** có chữ (tối đa 20.000 ký tự), hoặc 1–10 ảnh/video (giả định 4 đã sửa), hoặc cả hai; phải có ít nhất một
   thứ. Chữ hiện nguyên văn, giữ xuống dòng, không định dạng.
4. **Đính kèm:**
   - nút "+" mở hộp chọn tệp (`accept="image/*,video/*"`, chọn nhiều); dán (Ctrl+V) ảnh/video vào ô nhập; kéo thả vào khung
     chat;
   - tệp không phải ảnh/video: báo "Chỉ nhận ảnh và video: <tên>" và bỏ qua tệp đó;
   - vượt 10 tệp: nhận đủ 10, báo "Mỗi tin tối đa 10 tệp";
   - mỗi tệp thành một ô xem trước trong khung ô nhập, được tải lên kho ngay, có thanh tiến trình; nút X để bỏ (đang tải thì
     hủy);
   - còn tệp đang tải thì nút Gửi bị khóa và ghi "Đang tải 2 tệp…"; tệp lỗi hiện viền đỏ kèm lý do, phải bỏ đi mới gửi được;
   - tệp đã tải xong mà bị bỏ trước khi gửi vẫn nằm trong kho (không xóa, Q5).
5. **Gửi:**
   - Enter để gửi, Shift+Enter để xuống dòng; nút Gửi ở bên phải ô nhập, chỗ nút micro trong ảnh mẫu 1;
   - tin hiện ngay ở cuối khung; ô nhập trống lại và giữ focus;
   - gửi lỗi (mất mạng, lỗi server): tin chưa được lưu thì nội dung và tệp vẫn còn trong ô nhập, kèm thông báo lỗi.
6. **Hiển thị** (theo ảnh mẫu 1, 2):
   - cột tin ở giữa, rộng tối đa khoảng 760 px; bong bóng rộng tối đa 75% cột, bo góc 18 px;
   - tin gửi: bên phải, nền xanh nhạt theo màu nhấn `--ac`; tin nhận: bên trái, nền xám nhạt;
   - ảnh/video nằm ngay dưới chữ của tin, cùng phía với bong bóng:
     - 1 tệp: ảnh đại diện giữ tỷ lệ, cao tối đa 280 px (như ảnh mẫu 2)
     - 2–4 tệp: lưới 2 cột, ô vuông
     - 5–10 tệp: lưới 3 cột, ô vuông
   - **chỉ hiện ảnh đại diện** (giả định 6 đã sửa), video không phát trong khung chat: video có biểu tượng phát và thời lượng ở
     góc dưới phải;
   - rê chuột lên một ô: nút **Tải về**; bấm ô: mở trình chiếu mọi ảnh/video của hội thoại (cả tin gửi và tin nhận, theo thứ tự
     thời gian), đúng tệp vừa bấm, lướt được sang các tệp trước và sau;
   - mốc giờ ở giữa khung (như "9:21 AM" trong ảnh mẫu 1): đặt trước tin đầu tiên và trước mỗi tin cách tin trước từ 15 phút
     trở lên. Dạng "09:21" (hôm nay), "Hôm qua 09:21", "24/12/2026 09:21", theo giờ Việt Nam như các trang khác;
   - rê chuột lên bong bóng thì thấy ngày giờ đầy đủ.
7. **Tải tin:** mở hội thoại thì hiện 50 tin mới nhất và cuộn xuống cuối; cuộn lên đầu thì tải thêm 50 tin cũ hơn, giữ nguyên
   chỗ đang đọc.
8. **Tin mới từ module nhận:**
   - trang đang mở hỏi server tin mới mỗi 5 giây, chỉ khi tab đang hiện;
   - người dùng đang ở cuối khung thì cuộn theo tin mới; đang đọc tin cũ thì hiện nút "Tin mới ↓";
   - cột hội thoại cập nhật đoạn tin cuối và thứ tự.
9. **Trạng thái gửi** của tin gửi:
   - `saved`: v1 luôn ở trạng thái này (chưa có module gửi), không hiện gì;
   - `sending`, `sent`, `failed`: do module gửi đặt. `failed` hiện dòng chữ đỏ nhỏ "Gửi lỗi: <lý do>" dưới bong bóng.
10. **Dữ liệu mẫu** (Q3): lệnh `python -m app.tools.chat_demo --email <email>` (chạy trong container bằng `docker compose
    exec`) tạo cho người đó một "Hội thoại mẫu" có tin gửi và tin nhận, kèm ảnh và video mẫu nằm sẵn trong repo, để soát giao
    diện. Chạy lại thì tạo thêm một hội thoại mới, không đụng dữ liệu khác.
11. **Bố cục trang:**
    - trang chat chiếm hết chiều cao vùng nội dung; chỉ khung tin cuộn, cả trang không cuộn;
    - `base.html` thêm một block để trang bỏ lớp `.scroll`/`.pg` mặc định (chỉ thêm, các trang khác giữ nguyên);
    - cửa sổ hẹp hơn 900 px: cột hội thoại ẩn sau nút "Hội thoại".

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `chat.use` | Dùng chat: tạo, đổi tên hội thoại của mình, gửi tin | `member` (và `admin`) |

Đính kèm cần thêm `media.upload`; xem ảnh đại diện, mở trình chiếu, tải về cần `media.view` (của `SPEC-media.md`). Thiếu
`media.upload` thì không có nút "+" và không dán, kéo thả được; thiếu `media.view` thì ô tệp hiện "Không có quyền xem tệp".

## Dữ liệu (migration `00NN_chat`)

Số migration chốt ở bước plan, sau `00NN_media`.

Bảng `chat_conversations`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `owner_id` | Khóa ngoại tới `users`, `RESTRICT` (identity chỉ khóa tài khoản, không xóa) |
| `title` | 1–100 ký tự |
| `title_is_auto` | Đúng khi tên còn là tên mặc định hoặc tên tự đặt từ tin đầu |
| `last_message_at` | Để sắp xếp cột hội thoại; trống khi chưa có tin |
| `last_preview` | Tối đa 120 ký tự: đầu tin cuối, hoặc "[2 ảnh, 1 video]" khi tin chỉ có tệp |
| `created_at`, `updated_at` | Giờ UTC |

Chỉ mục: (`owner_id`, `last_message_at`).

Bảng `chat_messages`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `conversation_id` | Khóa ngoại tới `chat_conversations`, `CASCADE` |
| `direction` | `out` (tin gửi) / `in` (tin nhận) |
| `body` | Chữ, có thể rỗng khi tin chỉ có tệp |
| `status` | `saved` / `sending` / `sent` / `failed`; trống với tin nhận |
| `error` | Lý do gửi lỗi, tối đa 500 ký tự |
| `external_id` | Mã tin ở bên kia, do module gửi/nhận đặt; unique trong một hội thoại (khi có) |
| `sender_user_id` | Người gửi (tin gửi); khóa ngoại tới `users`, `SET NULL` |
| `created_at` | Giờ UTC; tin nhận có thể mang giờ bên kia gửi |

Chỉ mục: (`conversation_id`, `created_at`, `id`). Tin xếp theo `created_at`, rồi theo `id`.

Bảng `chat_message_media`:

| Cột | Ghi chú |
|---|---|
| `message_id` | Khóa ngoại tới `chat_messages`, `CASCADE` |
| `media_id` | Khóa ngoại tới `media_items`, `RESTRICT` |
| `position` | 0–9, thứ tự hiện trong tin |

Khóa chính: (`message_id`, `position`).

## Màn hình `/chat`

Menu "Chat" trong nhóm chính (`order=40`, sau "Gmail"; icon `message-circle` thêm mới), cần `chat.use`.

- `/chat`: mở hội thoại có tin mới nhất. Chưa có hội thoại nào thì hiện khung trống với nút "Bắt đầu hội thoại".
- `/chat/{id}`: hội thoại đó. Hội thoại không có hoặc của người khác → 404.
- **Cột trái** (khoảng 280 px): nút "Hội thoại mới"; mỗi dòng có tên, đoạn tin cuối, giờ; hội thoại đang mở được tô nền.
- **Đầu khung:** tên hội thoại và nút bút để đổi tên tại chỗ (Enter lưu, Esc hủy).
- **Khung tin:** theo giả định 6–8. Hội thoại chưa có tin: "Chưa có tin nhắn. Gõ tin hoặc dán ảnh để bắt đầu."
- **Ô nhập** ở đáy, như ảnh mẫu 1:
  - khối bo tròn, nền trắng, bóng nhẹ, rộng bằng cột tin;
  - "+" bên trái, ô chữ tự giãn tới 8 dòng rồi cuộn, nút Gửi bên phải, chữ mờ "Nhắn tin";
  - các ô xem trước tệp nằm trong khối này, phía trên dòng chữ; kéo thả tệp vào khung chat thì cả khung hiện viền "Thả ảnh
    hoặc video vào đây".

## Hợp đồng cho module gửi/nhận (gắn sau)

```python
from app.modules.chat.service import (
    OutgoingMessage,
    add_incoming,
    create_conversation,
    get_conversation,
    register_outgoing_handler,
    set_delivery,
)

# Chat gọi các handler đã đăng ký sau khi tin gửi đã được lưu (đã commit).
# Handler chạy nền, không chặn request. Lỗi trong handler: ghi log, đặt tin thành failed kèm lý do.
unregister = register_outgoing_handler(handler)  # handler(message: OutgoingMessage) -> None
# OutgoingMessage(id, conversation_id, owner_id, body, media: list[MediaItem])
# Tệp gốc đọc qua media.service.open_original.

set_delivery(db, message_id, status="sent", error=None, external_id="abc")
# status: "sending" | "sent" | "failed"

message = add_incoming(
    db, conversation_id, body="...", media_ids=[12, 13], external_id="xyz", created_at=None
)
# external_id đã có trong hội thoại thì trả None, không thêm (chống trùng khi nhận lại).
# Tệp nhận được lưu vào kho trước bằng media.service.store_file(..., source="incoming").
```

- Chưa có handler nào thì tin gửi ở trạng thái `saved`. Có handler thì chat đặt `sending` trước khi gọi.
- Liên kết một hội thoại với một kênh ở bên ngoài (tài khoản, luồng chat) là bảng riêng của module gửi/nhận, trỏ tới
  `chat_conversations`; chat không giữ cột nào cho việc đó.
- Tin nhận hiện lên trang đang mở nhờ việc hỏi tin mới định kỳ (giả định 8), module gửi/nhận không cần làm gì thêm.

## Tech Stack bổ sung

Không thêm thư viện.

- `static/js/chat.js`: ô nhập, dán, kéo thả, gửi, hỏi tin mới, cuộn và tải tin cũ. Dùng `media.js` để tải lên và mở trình
  chiếu.
- HTMX cho cột hội thoại, đổi tên.
- Tệp mẫu cho lệnh demo: một vài ảnh PNG/JPEG nhỏ và một video MP4 ngắn (vài trăm KB) tự tạo, nằm trong repo.

## Commands

Theo `SPEC-core.md`, thêm một lệnh:

```
docker compose exec app python -m app.tools.chat_demo --email <email>   # tạo hội thoại mẫu trên bench
uv run python -m app.tools.chat_demo --email <email>                    # cùng lệnh, trên máy dev
```

## Code Style

Theo `SPEC-core.md` và phần JS của `SPEC-media.md`. Riêng `chat`: mọi truy vấn hội thoại đi qua một hàm kiểm tra chủ sở hữu,
route không tự lọc theo `owner_id`:

```python
def owned_conversation(db: Session, user_id: int, conversation_id: int) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if conversation is None or conversation.owner_id != user_id:
        raise NotFoundError("Không tìm thấy hội thoại")
    return conversation
```

## Project Structure

```
app/modules/chat/
  __init__.py          → register(app): route, menu, quyền
  permissions.py       → chat.use
  models.py            → Conversation, Message, MessageMedia
  timeline.py          → mốc giờ, tên tự đặt, đoạn xem trước tin cuối (logic thuần)
  service.py           → hội thoại, gửi tin, tải tin (trang, tin mới), danh sách tệp cho trình chiếu,
                         register_outgoing_handler, set_delivery, add_incoming
  routes.py
  templates/chat/      → trang, cột hội thoại, khung tin, bong bóng, ô nhập
app/tools/chat_demo.py
app/tools/chat_demo_assets/        → ảnh, video mẫu
app/web/static/js/chat.js
app/web/static/css/app.css         → thêm phần chat
app/web/templates/base.html        → thêm block cho trang cao hết vùng nội dung
migrations/versions/00NN_chat.py
tests/unit/chat/, tests/integration/chat/
e2e/test_chat.py                   → gồm cả phần kho media
```

## Testing Strategy

- **Unit** (`timeline`):
  - mốc giờ: tin đầu tiên, cách nhau 14 và 15 phút, hôm qua, ngày khác, giờ Việt Nam
  - tên tự đặt: cắt 60 ký tự, tin chỉ có tệp
  - đoạn xem trước: chữ dài, "[2 ảnh, 1 video]", "[1 ảnh]"
- **Integration:**
  - tạo hội thoại; đổi tên rỗng hoặc quá 100 ký tự → 422; đổi tên xong tên không còn tự đặt
  - gửi chữ; gửi chữ kèm 3 tệp; gửi 11 tệp, gửi rỗng, gửi mã tệp không có → 422
  - tin xếp đúng thứ tự, đúng phía; tên hội thoại tự đặt từ tin đầu
  - hội thoại của người khác → 404 ở xem, gửi, đổi tên, tải tin, danh sách tệp
  - tải tin cũ theo trang; hỏi tin mới sau một mã tin
  - danh sách tệp cho trình chiếu đúng thứ tự thời gian, gồm cả tin gửi và tin nhận
  - `register_outgoing_handler`: được gọi sau khi tin đã lưu; handler lỗi → `failed` kèm lý do; `set_delivery` đổi trạng
    thái; `add_incoming` chống trùng theo `external_id`
  - quyền: không có `chat.use` → không có menu, 403; có `chat.use` mà không có `media.upload` → gửi kèm tệp bị 403
  - lệnh demo tạo hội thoại có tin nhận kèm ảnh và video
- **e2e trên bench:**
  - gửi chữ; tải lại trang thấy tin còn nguyên
  - chọn ảnh và video từ máy: thấy tiến trình rồi ảnh đại diện; gửi xong thấy bong bóng bên phải có lưới tệp, video có thời
    lượng
  - dán ảnh vào ô nhập: thấy ô xem trước
  - chọn tệp PDF bị từ chối với đúng câu báo
  - bấm ảnh đại diện: trình chiếu mở đúng tệp, ← → lướt được, tải về đúng tên gốc
  - nút Tải về khi rê chuột trong khung chat
  - hội thoại từ lệnh demo hiện tin nhận bên trái kèm ảnh, video
  - `/media` thấy các tệp vừa gửi
  - tự dọn dữ liệu e2e (hội thoại); tệp trong kho để lại vì kho không xóa
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho chat)

- **Luôn làm:**
  - chỉ trả hội thoại của chính người đang đăng nhập, kiểm tra ở service cho mọi route
  - lấy và lưu tệp qua `media.service`, không truy vấn thẳng bảng `media_items`
  - escape chữ tin nhắn khi hiện
- **Hỏi trước:**
  - cho admin hoặc người khác xem hội thoại không phải của mình
  - xóa tin hoặc hội thoại
  - hiện markdown hay HTML trong tin
  - thay việc hỏi tin mới định kỳ bằng WebSocket hoặc SSE
- **Không bao giờ:**
  - gửi tin ra ngoài trong v1
  - hiện HTML lấy từ nội dung tin

## Success Criteria

1. Tạo hội thoại, gửi "hello": bong bóng bên phải; tải lại trang tin còn nguyên; tên hội thoại thành "hello".
2. Chọn 2 ảnh và 1 video từ máy, dán 1 ảnh chụp màn hình: 4 ô xem trước có tiến trình. Gửi xong: một bong bóng có lưới 2 cột
   4 ô, video có thời lượng; kho có đủ 4 tệp.
3. Chọn tệp PDF, hoặc chọn 11 tệp: báo đúng câu, tin không bao giờ có quá 10 tệp.
4. Bấm ảnh thứ hai: trình chiếu mở đúng ảnh đó; ← → đi qua mọi ảnh/video của hội thoại, kể cả tin cũ và tin nhận; video phát
   được; Tải về cho đúng tên gốc và nội dung giống tệp gốc.
5. Rê chuột lên một ô trong khung chat thấy nút Tải về, bấm tải đúng tệp.
6. Chạy lệnh demo: có "Hội thoại mẫu" với tin nhận bên trái kèm ảnh và video, mốc giờ hiện đúng.
7. Hội thoại 200 tin: mở thấy 50 tin cuối; cuộn lên tải thêm mà không nhảy chỗ đang đọc.
8. Người khác mở hội thoại không phải của mình → 404; người không có `chat.use` không thấy menu "Chat" và bị 403.
9. Gate xanh, coverage ≥ 80%; e2e (các module trước + media + chat) xanh trên bench.

## Open Questions

1. "Bấm vào thì hiển thị slide show nhiều media trước đó **để người dùng sửa**": mình hiểu là trình chiếu để xem lại các
   ảnh/video trước đó (so các bản, rồi nhắn yêu cầu sửa), v1 không có công cụ sửa ảnh/video trong app. Đúng không?
   - Đề xuất thêm (rẻ): trong trình chiếu có nút "Đưa vào tin nhắn" để gắn tệp đang xem vào ô nhập, nhắn kèm yêu cầu sửa mà
     không phải tải về rồi tải lên lại. Có lấy không?
