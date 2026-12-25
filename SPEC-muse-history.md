# Spec: muse-history — đổi Gmail giữa chừng vẫn giữ ngữ cảnh hội thoại

Module id: `muse-bridge` (sửa bổ sung cho `SPEC-muse-bridge.md`, không thêm module mới). Phụ thuộc: `chat`, `media`, `muse-login`,
`tool-muse` (không đổi hợp đồng HTTP của `tool-muse`).
Trạng thái: **đã duyệt** (2026-12-26, bản 2: mọi tin đều kèm lịch sử; tin Muse từ chối được giữ trong lịch sử).

## Objective

Hiện mỗi tin gửi sang Muse chạy trong một thread Muse **mới**, chỉ mang chữ và ảnh của đúng tin đó (`SPEC-muse-bridge.md` mục 3).
Ngữ cảnh của hội thoại (các prompt, ảnh tham chiếu trước đó) chỉ nằm trong database của app và trong thread Muse gắn với Gmail
cũ. Khi Gmail cũ hỏng (cookie hết hạn, hết lượt) và người dùng đổi Gmail rồi bấm "Gửi lại" hoặc gửi tin tiếp, Muse của Gmail mới
không biết gì về các tin trước.

Mục tiêu: **mọi tin gửi sang Muse tự mang theo lịch sử hội thoại** (prompt và ảnh tham chiếu), có ghi chú dưới tin, để đổi Gmail
giữa chừng Muse vẫn làm tiếp như chưa hề đổi tài khoản.

Người dùng đã chốt (2026-12-26): ngữ cảnh = dựng lại nội dung ở thread mới (không mở được thread cũ bằng Gmail khác); đưa
**toàn bộ hội thoại kể cả ảnh**; **luôn kèm ở mọi tin** (không phụ thuộc đổi Gmail, không công tắc); **giữ cả tin Muse từ
chối** trong lịch sử.

## Giả định (sửa ngay nếu sai)

1. "Lịch sử" lấy từ bảng `chat_messages` của hội thoại, không lấy từ Muse.
2. Tin cũ được tính: tin gửi `sent` (có video), và tin `failed` có việc cuối `error_kind = "other"` **đã tới tool-muse** (`runner_job_id` có; Muse từ chối hoặc lỗi nội
   dung), ghi là "Muse produced no video". Không tính: tin `failed` vì `logout`/`quota_*` (lỗi do Gmail, người dùng gửi lại cùng
   nội dung), tin `saved`/`sending`, chính tin đang gửi. Tin nhận (video) chỉ xuất hiện dưới dạng một dòng chữ, vì Muse không
   nhận video làm tham chiếu.
3. Lịch sử đi bằng **chữ trong prompt** cộng **ảnh trong danh sách ảnh**; `tool-muse` và `POST /jobs` giữ nguyên.
4. Giới hạn 9 ảnh mỗi việc của `tool-muse` vẫn đúng, nên "toàn bộ ảnh" thực tế là "tối đa 9, ưu tiên ảnh của tin hiện tại rồi ảnh
   mới nhất". Ảnh bị bớt được ghi trong lời dẫn của prompt (xem mục Luật cắt).
5. Không thêm cột lưu trữ, không migration, không công tắc, không quyền mới.
6. Giới hạn mặc định (chưa đo, đo lại trên bench; người dùng không phản đối): 20 tin cũ gần nhất, 6000 ký tự prompt.

## Hành vi

1. **Khi nào mang lịch sử theo.** Mọi lần gửi (lần đầu hoặc Gửi lại) của hội thoại có Gmail, miễn có ít nhất một tin cũ được tính
   (giả định 2). Hội thoại chưa có tin cũ nào chạy y như hiện nay.
2. **Dựng prompt** (thứ tự): lời dẫn một đoạn ngắn → từng tin cũ theo thời gian → tin hiện tại. Ví dụ:

   ```
   Context from earlier in this conversation (same project, an earlier account was used):
   [1] User: <prompt tin 1> (reference images: Image 1, Image 2)
   [1] Result: video, 10 s
   [2] User: <prompt tin 2> (no images)
   [2] Result: video, 10 s
   Now continue with the new request:
   <prompt tin hiện tại> (reference images: Image 3)
   ```

3. **Đánh số ảnh** liên tục theo thứ tự xuất hiện trong prompt; danh sách `images` gửi `tool-muse` đúng thứ tự đó.
4. **Luật cắt** khi vượt giới hạn:
   - ảnh của tin hiện tại luôn giữ (tối đa 9, như cũ);
   - phần còn lại điền bằng ảnh của tin cũ, **mới nhất trước**; hết chỗ thì bỏ ảnh cũ nhất, và tin chữ vẫn giữ, kèm
     "(reference image omitted)" ở chỗ ảnh đó;
   - prompt quá dài: bỏ tin cũ nhất trước, giữ ít nhất tin hiện tại; lời dẫn nói rõ "earlier messages omitted".
5. **Ghi chú dưới tin** (`delivery_note`): "Đã kèm lịch sử N tin, M ảnh (bớt K ảnh cũ)" ngay khi dựng xong, và "Đã gửi tool-muse · đã kèm lịch sử …" sau khi gửi; tracker ghi đè bằng tiến trình như thường.
6. **Gửi lại** dùng chung luật: người dùng đổi Gmail rồi bấm "Gửi lại" trên tin lỗi thì tin đó mang lịch sử các tin **trước nó**.
7. Không đổi: thời lượng 10 giây, khung, xử lý lỗi, theo dõi, giao video về chat.

## Commands

```
Gate:  uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov
Chạy test module: uv run pytest tests/unit/muse_bridge tests/integration/muse_bridge -q
e2e (chỉ trên bench, sau khi xong ticket): uv run pytest e2e/test_muse.py
```

## Project Structure

```
app/modules/muse_bridge/history.py   → MỚI: chọn tin cũ, quyết định có mang lịch sử, dựng prompt + danh sách ảnh (hàm thuần)
app/modules/muse_bridge/service.py   → send(): gọi history trước payload.check; ghi chú Stage
app/modules/muse_bridge/payload.py   → check() nhận prompt đã dựng; giữ MAX_IMAGES
tests/unit/muse_bridge/test_history.py          → luật cắt, đánh số ảnh, lời dẫn
tests/integration/muse_bridge/test_history_send.py → gửi sau khi đổi Gmail (tool-muse giả)
```

## Code Style

Hàm thuần, kiểu rõ, chữ người dùng thấy bằng tiếng Việt, chữ gửi Muse bằng tiếng Anh như prompt hiện có:

```python
@dataclass(frozen=True, slots=True)
class Built:
    prompt: str
    images: list[MediaItem]
    messages: int  # số tin cũ đã đưa vào
    dropped_images: int


def build(history: list[Turn], current: Turn, max_images: int = MAX_IMAGES) -> Built: ...
```

## Testing Strategy

- **Unit** (`test_history.py`): hội thoại 1 tin; 3 tin có ảnh; vượt 9 ảnh (ảnh hiện tại giữ, ảnh cũ nhất bỏ); prompt quá dài; tin
  `failed` bị bỏ; số thứ tự ảnh khớp danh sách.
- **Integration** (`test_history_send.py`, tool-muse giả như `test_send.py`): Gmail A gửi xong, đổi sang B, tin kế tiếp có lịch
  sử trong `POST /jobs`; tin lỗi vì Muse từ chối có trong lịch sử, tin lỗi vì logout/quota thì không; hội thoại chưa có tin cũ nào
  chạy như cũ; Gửi lại sau lỗi của A mang lịch sử các tin trước nó.
- **e2e** trên bench: đổi Gmail ở bộ chọn, gửi, thấy ghi chú "Đã kèm lịch sử…". Video thật cần Gmail còn lượt (cổng S3 vẫn mở).
- Độ phủ không giảm so với hiện tại.

## Boundaries

- Always: chạy gate trước mỗi commit; giữ `tool-muse` không đổi; lịch sử chỉ lấy từ hội thoại của chính người gửi.
- Ask first: đổi hợp đồng `POST /jobs`; thêm cột hoặc migration; thêm công tắc hoặc quyền mới.
- Never: gửi tin của hội thoại khác; đưa email Gmail cũ vào prompt gửi Muse; đẩy `main`.

## Success Criteria

1. Hội thoại dùng Gmail A (đã có 2 tin `sent`, 1 tin có 2 ảnh), A hết hạn, người dùng chọn B và gửi tin mới: `POST /jobs` có prompt
   chứa cả hai prompt cũ và tin mới, ảnh theo đúng thứ tự đánh số. Tin tiếp theo bằng B cũng vẫn kèm lịch sử.
   Tin cũ bị Muse từ chối có mặt trong lịch sử; tin cũ lỗi vì hết hạn/hết lượt thì không.
2. Cùng hội thoại, bấm "Gửi lại" trên tin lỗi sau khi đổi sang B: tin mang lịch sử các tin trước nó, không mang chính nó hai lần.
3. Tổng ảnh gửi không vượt 9; ảnh của tin hiện tại không bao giờ bị bỏ vì lịch sử.
4. Hội thoại chưa có tin cũ nào được tính: `POST /jobs` giống hệt hiện nay (không lời dẫn, không ảnh thêm).
5. Dưới tin hiện ghi chú nói số tin và ảnh đã kèm, và số ảnh bị bớt nếu có.
6. Gate xanh, độ phủ không giảm; e2e bench xanh.

## Open Questions

Không còn câu hỏi mở (đã chốt 2026-12-26: mọi tin kèm lịch sử; giữ tin Muse từ chối). Hai con số ở giả định 6 cần đo trên bench.
