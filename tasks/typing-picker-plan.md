# Plan: chỉ báo "đang trả lời" trong chat, sửa ô đã chọn trong modal thêm ảnh/video

Spec: `SPEC-chat-typing-picker.md` (đã duyệt 2026-12-26: "duyệt", nhận mọi đề xuất ở ba câu hỏi mở). Task: `tasks/typing-picker-todo.md`.
Nhánh `vu-diep/fix-modal-media-và-hiệu-ứng-loading-khi-chat`, cắt từ `origin/main` `3644fe1` (worktree Orca).

Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt").

## Tổng quan

Hai phần độc lập, chỉ sửa phía trình duyệt (CSS, JS, một template), không đổi server hay database:

- **Phần B (làm trước):** ô media vỡ khi được chọn. Ba chỗ cần sửa:
  - ô media đã chọn mang class riêng `mt-picked`, hết trùng với `.picked` của Profile (B1);
  - ảnh vuông, tên tệp nằm dưới ảnh (B2);
  - viền chọn và viền focus vẽ trên ảnh (B3).
- **Phần A:** một dòng "đang trả lời" (ba chấm) do `chat.js` dựng ở cuối khung tin khi còn tin `sending`, cộng vòng xoay trên nút
  Gửi trong lúc chờ server.

Làm B trước vì đây là lỗi người dùng đang gặp, và vì B2 có rủi ro bố cục cần đo sớm. Mỗi phần một commit (hoặc vài commit nhỏ),
chung một PR.

## Đồ thị phụ thuộc

```
B1 (mt-picked) ────┐
B2 (ảnh vuông) ────┼──► Checkpoint B ──┐
B3 (viền trên ảnh) ┘   (B3 đo trên ô  │
                        đã sửa B1, B2) ├──► T6 bench (lock, merge main, build, e2e, ảnh chụp) ──► hỏi PR
A1 (dòng đang trả lời) ──► A2 ─────────┘
(gửi lại, cuộn, vòng xoay)
```

B và A không chạm cùng đoạn code: B ở `app.css` dòng 348 và 372–410, 600–615, `media.js` không đổi. A ở `chat.js` và đoạn CSS chat
(500–585). Làm tuần tự trong một worktree, không cần chia worker.

## Quyết định kỹ thuật

1. **B1: đổi class trạng thái của ô media thành `mt-picked`; `.picked` của Profile giữ nguyên.**
   - `media.js:758` gắn `mt-picked`. `app.css`: `.mt.picked` thành `.mt.mt-picked` (viền, huy hiệu số thứ tự). Test modal đổi theo.
   - Sửa lúc lên bench: bản đầu đổi class của Profile thành `.picked-box`. Khi merge vào `main` local mới thấy `_gmail_setup.html`
     (có trên `origin/main` sau PR #11, và trên ba nhánh khác) cũng dùng `class="picked"`. Đổi class chung sẽ làm vỡ ô đó, và cả
     mọi nhánh sau này chép mẫu này. Bench chưa build bản đầu, nên chưa vỡ gì.
   - `data-picked` giữ nguyên, vì `app.js` và e2e Profile dùng nó.
   - Đã grep: ngoài ô proxy này, không chỗ nào khác dùng class `picked`.
2. **B2: `.mt:has(.mt-cap) .mt-open { height: auto; }`.**
   - Bỏ `height: 100%` cho ô có tên. Khi đó `aspect-ratio: 1` quyết định chiều cao, và tên nằm dưới ảnh trong cùng hàng lưới.
   - Ô có `overflow: hidden` nên cỡ tối thiểu tự động bằng 0: ảnh dọc (1152×2048) không đẩy ô cao lên.
   - Cách dự phòng nếu đo thấy sai: `.mt:has(.mt-cap) { align-self: start; }`, để ô không bị kéo giãn theo hàng.
   - Ô trong khung chat (không có tên) giữ `height: 100%`, vì `.msg-one` và `.msg-files` đặt cỡ từ ngoài.
3. **B3: lớp viền là `::after` của `.mt-open`, nằm trên ảnh.**
   - `.mt-open` thêm `position: relative`. Với ô không có tên, nút đã phủ kín `figure.mt`, nên `.mt-play`, `.mt-dur`, `.mt-bar`
     (con của nút) không xê dịch.
   - Hai trạng thái dùng chung một luật `::after { inset: 0; border-radius: inherit; box-shadow: inset 0 0 0 3px …; pointer-events: none }`:
     `.mt.picked` (màu `--ac`) và `.mt-open:focus-visible` (màu `--ac`).
   - Viền đỏ của ô tải lên lỗi (`.mt.upload-error`, màu `--rd`) bị ảnh che cùng một kiểu, nên sửa luôn. Cùng modal, cùng cơ chế,
     không đổi hành vi.
   - Bỏ các `box-shadow: inset` cũ trên `.mt-open`.
4. **A1: dòng "đang trả lời" do JS dựng, không phải tin.**
   - Markup:
     `<div class="chat-typing" data-chat-typing role="status"><div class="bubble"><span class="dot"></span>×3<span class="sr-only">Đang trả lời</span></div></div>`.
   - Sửa khi code A1: class riêng `chat-typing`, không dùng `.msg.in`, vì e2e và JS dùng `.msg.in` để tìm tin nhận thật
     (ví dụ `e2e/test_muse.py:98`).
   - Không có `data-message-id`, nên `lastMessageId`, `fragment` (chống trùng) và `loadOlder` bỏ qua nó.
   - Một hàm `updateTyping()` quyết định hiện hay ẩn, và giữ dòng đó ở cuối: còn `.msg.out[data-status="sending"]` thì hiện và
     chuyển xuống cuối, hết thì gỡ.
   - Sửa khi code A1: `updateTyping()` chạy một lần lúc dựng trang, rồi qua một `MutationObserver` theo dõi các con của
     `#chat-messages`, thay vì gọi ở bốn chỗ (sau `appendMessages`, sau `refreshSending`, lúc dựng trang, sau `htmx:afterSwap`).
     Lý do: nút "Gửi lại" thay tin bằng htmx `outerHTML`, nên sự kiện có thể phát trên phần tử đã bị gỡ. Mọi đường đổi khung
     tin đều là đổi con của danh sách, nên observer bắt được hết.
   - Margin riêng: 16px sau tin gửi, 6px sau tin nhận, như khoảng cách giữa các tin.
   - Ba chấm dùng `@keyframes typing` (đậm nhạt và nảy nhẹ, lệch pha 0,2 s). Giảm chuyển động thì luật chung ở `app.css:317` đã tắt
     animation.
5. **A2: cuộn và vòng xoay.**
   - Khi dòng "đang trả lời" vừa được thêm, nếu người dùng đang ở gần đáy (`nearBottom()` đo trước khi thêm) thì `scrollToEnd()`.
     Đang đọc tin cũ thì không kéo xuống.
   - Nút Gửi: trong `send()`, đặt `aria-busy="true"` và class `busy` lúc bắt đầu, gỡ ở `finally`.
   - CSS `.composer-send.busy`: ẩn icon mũi tên, `::after` là vòng tròn viền 2px khuyết một cạnh, xoay 0,7 s.
6. **Test trình duyệt** (`tests/browser`, app chạy trong tiến trình pytest).
   - **A, bên trả lời giả:** dùng `register_outgoing_handler(handler, applies=…)` và `register_retry_handler`, chỉ áp cho hội thoại
     của test, gỡ ở teardown. Handler không làm gì, nên tin ở `sending`. Test tự gọi `add_incoming` và `set_delivery` qua
     `live_app.state.sessionmaker()`, rồi gọi
     `page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")` để trang hỏi ngay, không chờ đủ 5 giây.
   - **B, đo bằng `bounding_box()`:** ảnh test là BMP tạo bằng `bmp(w, h)`, cả ngang lẫn dọc. Viền B3 đọc bằng
     `getComputedStyle(el, '::after').boxShadow`.
7. **Bench.** Code nằm trong image (compose không mount `app/`), nên sau khi merge phải `docker compose up -d --build app`.
   - Chỉ build `app`, `tool-muse` không đổi.
   - Trước khi build, xem ổ D còn chỗ (memory: đĩa Docker từng đầy).
   - `static_url` dùng `?v=<version>` không đổi theo code, nên người dùng có thể phải Ctrl+F5 để thấy CSS và JS mới.

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| B2: `height: auto` làm ảnh dọc kéo ô cao lên, hoặc placeholder (`.mt-ph`, `min-height: 96px`) lệch | Trung bình | Test đo cả ảnh ngang, ảnh dọc, ô chưa có ảnh đại diện. Sai thì dùng cách dự phòng `align-self: start` |
| B3: `position: relative` trên `.mt-open` làm lệch nút Phát, nhãn thời lượng, thanh tải trong khung chat | Thấp | Chạy lại `test_chat_attach`, `test_chat_viewer`, `test_chat_reuse`. Xem ảnh chụp bench một tin có video |
| B1: còn chỗ khác dùng class `picked` | Đã xảy ra | `_gmail_setup.html` trên `origin/main` mới. Đổi sang `mt-picked` cho ô media, giữ `.picked` (quyết định 1) |
| A: dòng "đang trả lời" lọt vào chống trùng hoặc `lastMessageId`, làm hỏng lần hỏi tin mới | Trung bình | Không gắn `data-message-id`. Test: tin nhận về khi dòng đang hiện, rồi kiểm không có tin nào bị lặp hay mất |
| A: lần hỏi thấy `sent` nhưng chưa thấy tin nhận | Thấp | Muse thêm tin nhận và đặt `sent` trong cùng một transaction. Lần hỏi gọi `appendMessages` trước `refreshSending` |
| Merge vào `main` local đụng `app.css` của muse-history | Thấp | Hai khối của main ở dòng 246 và 278, khác chỗ. Đụng thì dừng lại và hỏi |
| Đĩa D đầy khi build image | Trung bình | Xem dung lượng trống trước khi build. Thiếu chỗ thì báo người dùng, không tự dọn |

## Checkpoint

- **Sau B1–B3:** gate xanh; test cũ của modal, `/media`, chat còn xanh; tự xem ảnh chụp modal từ test trình duyệt (để ở `var/`,
  không commit). Commit phần B.
- **Sau A1–A2:** gate xanh. Commit phần A.
- **T6 bench:**
  - lấy lock, merge vào `main` local, build `app`;
  - chạy e2e chat, media, profiles;
  - chụp modal trước và sau khi chọn, và một tin đang chờ (nếu người dùng tự gửi);
  - báo người dùng xem ở http://localhost:8000/chat/9; trả lock.
- **Sau khi người dùng xem bench:** hỏi có push nhánh và mở PR (qua `Henry-comnexgroup`) không.

## Câu hỏi mở

Không còn. Ba câu của spec đã chốt theo đề xuất:

- chỉ ba chấm, không chữ;
- sửa luôn lưới `/media`;
- không gửi tin Muse thật trên bench.

Thêm một điểm nhỏ ngoài chữ của spec, nêu ở quyết định 3: viền đỏ của ô tải lên lỗi cũng vẽ trên ảnh.
