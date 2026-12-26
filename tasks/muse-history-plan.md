# Plan: muse-history

Spec: `SPEC-muse-history.md` (đã duyệt 2026-12-26). Danh sách task: `tasks/muse-history-todo.md`.

## Overview

Mọi tin gửi sang Muse kèm lịch sử hội thoại (prompt, ảnh tham chiếu, dòng "video đã tạo") để đổi Gmail vẫn giữ ngữ cảnh. Chỉ sửa
`muse-bridge`; `tool-muse`, chat và database không đổi.

## Dependency graph

```
H1 history.py (hàm thuần: dựng prompt, đánh số ảnh, luật cắt) ─┐
H2 lấy tin cũ từ database (lọc sent / failed-other) ───────────┴─> H3 nối vào send() + ghi chú ─> H4 docs + soát bench
```

H1 và H2 độc lập, làm song song được; H3 cần cả hai.

## Quyết định kiến trúc

- **Nhánh `vu-diep/muse-history`, xếp chồng trên `vu-diep/select-gmail-per-chat`** (nơi `muse_bridge` đang nằm, chưa vào `main`).
  Không cắt từ `origin/main` vì thiếu module. PR sau khi nhánh bên dưới được merge. Worktree riêng, không có stack riêng; kiểm
  trên bench theo luật một bench khi xong cả ticket.
- **`history.py` thuần**: nhận danh sách `Turn` (chữ, ảnh, kết quả) và tin hiện tại, trả `Built`. Không đụng database hay HTTP,
  nên test hết luật cắt bằng unit test.
- **Truy vấn ở `service.py`**, không ở `history.py`: tin cũ = tin `out` cùng hội thoại có `id` nhỏ hơn tin đang gửi (nhờ đó Gửi
  lại chỉ mang các tin **trước** nó), `status = sent`, hoặc `failed` với `MuseJob` cuối `error_kind = "other"`. Sắp theo `id`,
  lấy 20 tin gần nhất.
- **Ảnh cũ chỉ đọc khi cần.** Chọn ảnh theo luật cắt trước, rồi mới `open_original` các ảnh được giữ, để không đọc file bị bỏ.
- **`payload.check` giữ nguyên** (kiểm tin hiện tại như cũ: có chữ, ảnh hợp lệ, tối đa 9). Lịch sử đi sau bước kiểm, nên lỗi của
  tin hiện tại không bị che bởi lịch sử.
- **Giới hạn là hằng số** (`MAX_TURNS = 20`, `MAX_PROMPT_CHARS = 6000`) ở `history.py`, đo lại trên bench ở H4.

## Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Muse chê prompt dài hoặc nhiều ảnh (chưa đo) | hằng số dễ chỉnh; H4 đo trên bench, có Gmail còn lượt mới thử video thật (cổng S3 vẫn mở) |
| Lịch sử làm Muse vẽ lại cảnh cũ thay vì làm cảnh mới | lời dẫn nói rõ "bối cảnh, không lặp lại"; đánh giá bằng mắt ở H4, chỉnh lời dẫn nếu cần |
| Ảnh tin cũ đã bị xóa khỏi kho media | bỏ ảnh đó, ghi "(reference image omitted)", không làm tin gửi lỗi |
| Tin gửi bị đọc ảnh tốn thời gian | ảnh đọc ở luồng gửi nền, đã vậy từ trước; tối đa 9 ảnh |

## Checkpoint

Sau H3: gate xanh, một test tích hợp chứng minh `POST /jobs` có lịch sử sau khi đổi Gmail. Duyệt trước khi sang H4.
