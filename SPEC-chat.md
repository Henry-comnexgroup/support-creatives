# Spec: chat — màn hình chat

Module id: `chat` (xem `CAPABILITY-MAP.md`, D22). Phụ thuộc: `media` (và `identity`).
Trạng thái: **đã duyệt** ngày 2026-12-25 (D22): bản đồ module, Q1–Q6 theo đề xuất, giả định 4 và 6 theo câu trả lời của người
dùng, tên hội thoại không trùng (giả định 3), hai câu hỏi mở theo đề xuất.

Sửa đổi (`SPEC-amend-d26-d31.md`, đã duyệt 2026-12-25): **D28** xóa hội thoại; **D29** nút "+" mở một modal chung (khu tải
lên ở trên, kho media ở dưới); **D26** bỏ dòng mô tả dưới "Chưa có hội thoại nào". Các chỗ đổi có ghi "(D2x)".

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
- sửa, xóa, thu hồi tin (xóa cả hội thoại có từ D28)
- tìm trong tin nhắn
- định dạng markdown, tự biến link thành liên kết
- trả lời trích dẫn một tin
- chia sẻ hội thoại cho người khác, admin xem hội thoại của người khác
- dòng "đang soạn tin...", thông báo khi có tin mới
- gửi tin ra ngoài (thuộc module gửi/nhận gắn sau)

### Giả định

1. **Hội thoại riêng từng người** (Q2): chỉ người tạo thấy và gửi được; admin cũng không xem được hội thoại của người khác.
   Tệp đính kèm vẫn nằm trong kho chung (giả định 8 của `SPEC-media.md`).
2. **Nhiều hội thoại** (Q1): cột trái liệt kê, hội thoại có tin mới nhất ở trên; tạo mới bằng nút "Hội thoại mới".
3. **Tên hội thoại** (bổ sung theo yêu cầu người dùng ngày 2026-12-25):
   - mỗi hội thoại có một tên riêng, **không trùng** với hội thoại khác trong danh sách của cùng người dùng. Hội thoại là riêng
     từng người (giả định 1), nên hai người khác nhau có thể cùng có "Hội thoại 1" (đã chốt ở câu 2);
   - so sánh tên không phân biệt hoa thường và bỏ khoảng trắng hai đầu ("Đơn áo" trùng với " đơn ÁO ");
   - **hệ thống đặt tên lúc tạo:** "Hội thoại N", với N là số thứ tự hội thoại của người đó (hội thoại thứ ba là "Hội thoại 3").
     Tên đó đã bị chính người dùng đặt cho hội thoại khác thì tăng N tới số chưa dùng. Tên không tự đổi theo nội dung tin
     nhắn;
   - **người dùng đổi tên** tại chỗ ở đầu khung (bấm tên hoặc nút bút; Enter lưu, Esc hủy): 1–100 ký tự sau khi bỏ khoảng trắng
     hai đầu. Tên trùng thì báo ngay dưới ô "Bạn đã có hội thoại tên này", giữ nguyên chữ đã gõ, không lưu. Lưu lại đúng tên
     cũ (kể cả chỉ đổi hoa thường) thì được;
   - đổi tên xong thì cột hội thoại cập nhật theo.
4. **Một tin nhắn** có chữ (tối đa 20.000 ký tự), hoặc 1–10 ảnh/video (theo câu trả lời của người dùng ngày 2026-12-25), hoặc
   cả hai; phải có ít nhất một thứ. Chữ hiện nguyên văn, giữ xuống dòng, không định dạng.
5. **Đính kèm:**
   - nút "+" mở hộp chọn tệp (`accept="image/*,video/*"`, chọn nhiều); dán (Ctrl+V) ảnh/video vào ô nhập; kéo thả vào khung
     chat. (D29) Nút "+" mở modal "Thêm ảnh, video": chọn từ máy, dán, kéo thả ở trên, chọn tệp có sẵn trong kho ở dưới;
     dán vào ô chữ và kéo thả vào khung chat vẫn đính kèm thẳng;
   - tệp không phải ảnh/video: báo "Chỉ nhận ảnh và video: <tên>" và bỏ qua tệp đó;
   - vượt 10 tệp: nhận đủ 10, báo "Mỗi tin tối đa 10 tệp";
   - mỗi tệp thành một ô xem trước trong khung ô nhập, được tải lên kho ngay, có thanh tiến trình; nút X để bỏ (đang tải thì
     hủy);
   - còn tệp đang tải thì nút Gửi bị khóa và ghi "Đang tải 2 tệp…"; tệp lỗi hiện viền đỏ kèm lý do, phải bỏ đi mới gửi được;
   - tệp đã tải xong mà bị bỏ trước khi gửi vẫn nằm trong kho (không xóa, Q5).
6. **Gửi:**
   - Enter để gửi, Shift+Enter để xuống dòng; nút Gửi ở bên phải ô nhập, chỗ nút micro trong ảnh mẫu 1;
   - tin hiện ngay ở cuối khung; ô nhập trống lại và giữ focus;
   - gửi lỗi (mất mạng, lỗi server): tin chưa được lưu thì nội dung và tệp vẫn còn trong ô nhập, kèm thông báo lỗi.
7. **Hiển thị** (theo ảnh mẫu 1, 2):
   - cột tin ở giữa, rộng tối đa khoảng 760 px; bong bóng rộng tối đa 75% cột, bo góc 18 px;
   - tin gửi: bên phải, nền xanh nhạt theo màu nhấn `--ac`; tin nhận: bên trái, nền xám nhạt;
   - ảnh/video nằm ngay dưới chữ của tin, cùng phía với bong bóng:
     - 1 tệp: ảnh đại diện giữ tỷ lệ, cao tối đa 280 px (như ảnh mẫu 2)
     - 2–4 tệp: lưới 2 cột, ô vuông
     - 5–10 tệp: lưới 3 cột, ô vuông
   - **chỉ hiện ảnh đại diện** (theo câu trả lời của người dùng ngày 2026-12-25), video không phát trong khung chat: video có
     biểu tượng phát và thời lượng ở góc dưới phải;
   - rê chuột lên một ô: nút **Tải về**; bấm ô: mở trình chiếu mọi ảnh/video của hội thoại (cả tin gửi và tin nhận, theo thứ tự
     thời gian), đúng tệp vừa bấm, lướt được sang các tệp trước và sau, để xem lại các bản trước rồi nhắn yêu cầu sửa;
   - trình chiếu trong chat có thêm nút **"Đưa vào tin nhắn"** (cần `media.upload`): gắn tệp đang xem vào ô nhập như một tệp đã
     tải xong (không tải lên lại), đóng trình chiếu và đặt focus vào ô nhập. Vẫn tối đa 10 tệp; tệp đã có trong ô nhập thì
     không thêm lần hai;
   - (D36) rê chuột lên **ảnh** của một tin (gửi hay nhận) còn có nút **"Dùng làm ảnh tham chiếu"** dưới nút Tải về (cần
     `media.upload`): làm đúng như "Đưa vào tin nhắn" mà không phải mở trình chiếu. Video không có nút này;
   - mốc giờ ở giữa khung (như "9:21 AM" trong ảnh mẫu 1): đặt trước tin đầu tiên và trước mỗi tin cách tin trước từ 15 phút
     trở lên. Dạng "09:21" (hôm nay), "Hôm qua 09:21", "24/12/2026 09:21", theo giờ Việt Nam như các trang khác;
   - rê chuột lên bong bóng thì thấy ngày giờ đầy đủ.
8. **Tải tin:** mở hội thoại thì hiện 50 tin mới nhất và cuộn xuống cuối; cuộn lên đầu thì tải thêm 50 tin cũ hơn, giữ nguyên
   chỗ đang đọc.
9. **Tin mới từ module nhận:**
   - trang đang mở hỏi server tin mới mỗi 5 giây, chỉ khi tab đang hiện;
   - người dùng đang ở cuối khung thì cuộn theo tin mới; đang đọc tin cũ thì hiện nút "Tin mới ↓";
   - cột hội thoại cập nhật đoạn tin cuối và thứ tự.
10. **Trạng thái gửi** của tin gửi:
   - `saved`: v1 luôn ở trạng thái này (chưa có module gửi), không hiện gì;
   - `sending`, `sent`, `failed`: do module gửi đặt. `failed` hiện dòng chữ đỏ nhỏ "Gửi lỗi: <lý do>" dưới bong bóng;
   - v1 chỉ hỏi tin mới, không hỏi lại trạng thái của tin đã hiện: trạng thái đổi sau khi gửi (ví dụ thành `failed`) hiện khi
     mở lại hội thoại. Module gửi/nhận cần cập nhật ngay thì làm thêm ở bước đó.
11. **Dữ liệu mẫu** (Q3): lệnh `python -m app.tools.chat_demo --email <email>` (chạy trong container bằng `docker compose
    exec`) tạo cho người đó một "Hội thoại mẫu" có tin gửi và tin nhận, kèm ảnh và video mẫu nằm sẵn trong repo, để soát giao
    diện. Chạy lại thì tạo thêm một hội thoại mới, không đụng dữ liệu khác; tên trùng thì thêm số ("Hội thoại mẫu 2").
12. **Bố cục trang:**
    - trang chat chiếm hết chiều cao vùng nội dung; chỉ khung tin cuộn, cả trang không cuộn;
    - `base.html` thêm một block để trang bỏ lớp `.scroll`/`.pg` mặc định (chỉ thêm, các trang khác giữ nguyên);
    - cửa sổ hẹp hơn 900 px: cột hội thoại ẩn sau nút "Hội thoại".

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `chat.use` | Dùng chat: tạo, đổi tên, xóa (D28) hội thoại của mình, gửi tin | `member` (và `admin`) |

Đính kèm cần thêm `media.upload`; xem ảnh đại diện, mở trình chiếu, tải về cần `media.view` (của `SPEC-media.md`). Thiếu
`media.upload` thì không có nút "+" và không dán, kéo thả được; thiếu `media.view` thì ô tệp hiện "Không có quyền xem tệp".

## Dữ liệu (migration `00NN_chat`)

Số migration chốt ở bước plan, sau `00NN_media`.

Bảng `chat_conversations`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `owner_id` | Khóa ngoại tới `users`, `RESTRICT` (identity chỉ khóa tài khoản, không xóa) |
| `title` | 1–100 ký tự, đã bỏ khoảng trắng hai đầu |
| `title_key` | `title` chữ thường; unique theo (`owner_id`, `title_key`) để không trùng tên trong danh sách của một người |
| `last_message_at` | Để sắp xếp cột hội thoại; trống khi chưa có tin |
| `last_preview` | Tối đa 120 ký tự: đầu tin cuối, hoặc "[2 ảnh, 1 video]" khi tin chỉ có tệp |
| `created_at`, `updated_at` | Giờ UTC |

Chỉ mục: (`owner_id`, `last_message_at`); unique (`owner_id`, `title_key`).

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
- **Đầu khung:** tên hội thoại và nút bút để đổi tên tại chỗ theo giả định 3 (Enter lưu, Esc hủy, tên trùng báo ngay dưới ô).
- **Khung tin:** theo giả định 7–9. Hội thoại chưa có tin: "Chưa có tin nhắn. Gõ tin hoặc dán ảnh để bắt đầu."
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

conversation = create_conversation(db, owner_id, title=None)
# title=None: hệ thống đặt "Hội thoại N" (giả định 3).
# Có title thì kiểm tra như khi người dùng đổi tên; trùng → DuplicateTitleError, không tạo.
```

- Chưa có handler nào thì tin gửi ở trạng thái `saved`. Có handler thì chat đặt `sending` trước khi gọi.
- Liên kết một hội thoại với một kênh ở bên ngoài (tài khoản, luồng chat) là bảng riêng của module gửi/nhận, trỏ tới
  `chat_conversations`; chat không giữ cột nào cho việc đó.
- Tin nhận hiện lên trang đang mở nhờ việc hỏi tin mới định kỳ (giả định 9), module gửi/nhận không cần làm gì thêm.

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
  timeline.py          → mốc giờ, đoạn xem trước tin cuối (logic thuần)
  naming.py            → tên do hệ thống đặt ("Hội thoại N"), chuẩn hóa và khóa so trùng của tên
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

- **Unit:**
  - `timeline`: mốc giờ cho tin đầu tiên, cách nhau 14 và 15 phút, hôm qua, ngày khác, giờ Việt Nam; đoạn xem trước cho chữ
    dài, "[2 ảnh, 1 video]", "[1 ảnh]"
  - `naming`: tên hệ thống "Hội thoại N" lấy số kế tiếp, bỏ qua số đã bị người dùng đặt; chuẩn hóa tên (bỏ khoảng trắng hai
    đầu, rỗng, quá 100 ký tự); khóa so trùng không phân biệt hoa thường
- **Integration:**
  - tạo ba hội thoại → "Hội thoại 1", "Hội thoại 2", "Hội thoại 3"; tên không đổi sau khi gửi tin
  - đổi tên: tên rỗng hoặc quá 100 ký tự → 422; trùng tên hội thoại khác của mình (khác hoa thường, thừa khoảng trắng) → 422
    với câu "Bạn đã có hội thoại tên này", giữ chữ đã gõ; lưu lại tên cũ hoặc chỉ đổi hoa thường → được
  - đổi một hội thoại thành "Hội thoại 4" rồi tạo hội thoại mới → hệ thống đặt "Hội thoại 5"
  - hai người khác nhau cùng có "Hội thoại 1" được; ràng buộc unique trong database chặn trùng khi hai request chạy cùng lúc
  - gửi chữ; gửi chữ kèm 3 tệp; gửi kèm tệp đã có trong một tin cũ; gửi 11 tệp, gửi rỗng, gửi mã tệp không có → 422
  - tin xếp đúng thứ tự, đúng phía
  - hội thoại của người khác → 404 ở xem, gửi, đổi tên, tải tin, danh sách tệp
  - tải tin cũ theo trang; hỏi tin mới sau một mã tin
  - danh sách tệp cho trình chiếu đúng thứ tự thời gian, gồm cả tin gửi và tin nhận
  - `register_outgoing_handler`: được gọi sau khi tin đã lưu; handler lỗi → `failed` kèm lý do; `set_delivery` đổi trạng
    thái; `add_incoming` chống trùng theo `external_id`
  - quyền: không có `chat.use` → không có menu, 403; có `chat.use` mà không có `media.upload` → gửi kèm tệp bị 403
  - lệnh demo tạo hội thoại có tin nhận kèm ảnh và video
- **e2e trên bench:**
  - tạo hội thoại thấy tên "Hội thoại N"; đổi tên tại chỗ; đổi sang tên trùng thấy câu báo dưới ô
  - gửi chữ; tải lại trang thấy tin còn nguyên
  - chọn ảnh và video từ máy: thấy tiến trình rồi ảnh đại diện; gửi xong thấy bong bóng bên phải có lưới tệp, video có thời
    lượng
  - dán ảnh vào ô nhập: thấy ô xem trước
  - chọn tệp PDF bị từ chối với đúng câu báo
  - bấm ảnh đại diện: trình chiếu mở đúng tệp, ← → lướt được, tải về đúng tên gốc
  - "Đưa vào tin nhắn" trong trình chiếu: ô nhập có tệp đó, gửi xong tin mới có đúng tệp đó
  - nút Tải về khi rê chuột trong khung chat
  - hội thoại từ lệnh demo hiện tin nhận bên trái kèm ảnh, video
  - `/media` thấy các tệp vừa gửi
  - hội thoại e2e đặt tên `e2e-<mã>`; từ D28 e2e xóa hội thoại của mình khi xong; tệp trong kho ở lại vì kho không xóa
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho chat)

- **Luôn làm:**
  - chỉ trả hội thoại của chính người đang đăng nhập, kiểm tra ở service cho mọi route
  - lấy và lưu tệp qua `media.service`, không truy vấn thẳng bảng `media_items`
  - escape chữ tin nhắn khi hiện
- **Hỏi trước:**
  - cho admin hoặc người khác xem hội thoại không phải của mình
  - xóa tin (xóa hội thoại đã làm ở D28)
  - hiện markdown hay HTML trong tin
  - thay việc hỏi tin mới định kỳ bằng WebSocket hoặc SSE
- **Không bao giờ:**
  - gửi tin ra ngoài trong v1
  - hiện HTML lấy từ nội dung tin

## Success Criteria

1. Tạo hội thoại đầu tiên: tên là "Hội thoại 1". Gửi "hello": bong bóng bên phải; tải lại trang tin còn nguyên; tên vẫn là
   "Hội thoại 1".
2. Đổi tên thành "Đơn áo beige": cột hội thoại cập nhật. Đổi một hội thoại khác thành " đơn ÁO BEIGE " → báo "Bạn đã có hội
   thoại tên này", không lưu. Một người dùng khác vẫn đặt được tên "Đơn áo beige".
3. Chọn 2 ảnh và 1 video từ máy, dán 1 ảnh chụp màn hình: 4 ô xem trước có tiến trình. Gửi xong: một bong bóng có lưới 2 cột
   4 ô, video có thời lượng; kho có đủ 4 tệp.
4. Chọn tệp PDF, hoặc chọn 11 tệp: báo đúng câu, tin không bao giờ có quá 10 tệp.
5. Bấm ảnh thứ hai: trình chiếu mở đúng ảnh đó; ← → đi qua mọi ảnh/video của hội thoại, kể cả tin cũ và tin nhận; video phát
   được; Tải về cho đúng tên gốc và nội dung giống tệp gốc. Bấm "Đưa vào tin nhắn" trên một video của tin cũ: trình chiếu đóng,
   ô nhập có video đó (không tải lên lại); gửi kèm chữ thì tin mới có đúng video đó.
6. Rê chuột lên một ô trong khung chat thấy nút Tải về, bấm tải đúng tệp.
7. Chạy lệnh demo hai lần: có "Hội thoại mẫu" và "Hội thoại mẫu 2", tin nhận bên trái kèm ảnh và video, mốc giờ hiện đúng.
8. Hội thoại 200 tin: mở thấy 50 tin cuối; cuộn lên tải thêm mà không nhảy chỗ đang đọc.
9. Người khác mở hội thoại không phải của mình → 404; người không có `chat.use` không thấy menu "Chat" và bị 403.
10. Gate xanh, coverage ≥ 80%; e2e (các module trước + media + chat) xanh trên bench.

## Open Questions

Không còn. Hai câu đã chốt ngày 2026-12-25, đều theo đề xuất:

1. "Slide show nhiều media trước đó để người dùng sửa" là trình chiếu để xem lại các ảnh/video trước đó (so các bản, rồi nhắn
   yêu cầu sửa); app không có công cụ sửa ảnh/video. Trình chiếu trong chat có thêm nút "Đưa vào tin nhắn" (giả định 7).
2. Tên hội thoại không trùng trong danh sách của từng người (giả định 3), không phải trên toàn hệ thống.
