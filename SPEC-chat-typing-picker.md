# Spec: chat hiện "đang trả lời" khi chờ AI, sửa lỗi giao diện ô đã chọn trong modal thêm ảnh/video

Module: `chat` (phần A), `media` và `profiles` (phần B). Sửa nhỏ ở giao diện, không thêm module, không đổi API, không có migration.
Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt", nhận mọi đề xuất ở ba câu hỏi mở). Plan `tasks/typing-picker-plan.md`,
task `tasks/typing-picker-todo.md`.
Nhánh: `vu-diep/fix-modal-media-và-hiệu-ứng-loading-khi-chat` (worktree Orca), cắt từ `origin/main` `3644fe1`.
Spec không lấy số D, vì các phiên khác đang dùng D37 trở đi. Tên spec đặt theo tính năng, như `SPEC-muse-history.md`.

Hai yêu cầu của người dùng (2026-12-26):

1. "Trong trang chat/{id}, khi gửi tin nhắn thì phải hiển thị hiệu ứng loading để người dùng biết là phía bên AI đang trả lời."
2. "Trong modal ảnh video, khi click chọn vào 1 cái nó bị lỗi giao diện như ảnh trên. Hãy fix giúp tôi." (ảnh: modal "Thêm ảnh,
   video", ô `e2e-mcp-…` đã chọn bị co lại, ảnh còn một dải hẹp bên trái, tên tệp nằm bên cạnh, khung trắng có viền xám)

Hai phần độc lập: mỗi phần có tiêu chí riêng, commit riêng, và giao được riêng. Cùng một PR vì mỗi phần chỉ vài chục dòng.

## Kết quả điều tra (bench, 2026-12-26, chỉ đọc)

Script Playwright và ảnh chụp để ngoài repo (chat-scratch `repro/`), vì ảnh có email Gmail của bench.
Bench `main` local `79080f4`, hội thoại 9, khung nhìn 1440×900.

**Phần B: lỗi tái hiện được ngay.** Đo ô đầu tiên của lưới trong modal:

| | Khung ô (`figure.mt`) | Ảnh (`.mt-open`) | Tên tệp (`.mt-cap`) |
|---|---|---|---|
| Chưa chọn | 145×168 | 145×168 (không vuông) | đỉnh ở 168, tức nằm ngoài ô, bị hàng dưới che |
| Đã chọn | 145×168, `display: flex`, viền 1px, nền xám, padding 7px 10px | **54×152** | đỉnh ở 73, nằm **bên cạnh** ảnh |

Có ba lỗi, chồng lên nhau:

- **B1 (lỗi người dùng thấy khi bấm chọn): trùng tên class `.picked`.** Ô proxy đã chọn ở panel Profile dùng class chung
  `.picked` (`app/web/static/css/app.css:348`: `display: flex; padding: 7px 10px; border; background; …`). `media.js:758` gắn
  class `picked` lên ô media khi chọn, nên ô media ăn luôn luật của panel Profile: ô thành flex ngang, ảnh co lại, tên tệp
  nhảy sang bên cạnh. Ô vừa tải lên trong modal (ở đầu lưới, được chọn sẵn) cũng dính lỗi này.
- **B2 (có sẵn, cả trang `/media`): tên tệp bị che, ảnh không vuông.** `.mt-open { height: 100% }` ăn theo chiều cao của hàng lưới
  (ảnh cộng tên), nên ảnh cao 168 thay vì 145. Tên tệp bị đẩy ra ngoài ô và bị hàng dưới đè lên. D31 yêu cầu "tên tệp luôn hiện
  dưới ô của kho", nhưng hiện cả modal lẫn `/media` đều không thấy tên (trang `/media` đo được 184×207, tên ở 207).
- **B3: viền xanh của ô đã chọn không thấy.** `.mt.picked .mt-open { box-shadow: inset … }` vẽ dưới ảnh, nên ảnh che mất viền.
  Chỉ còn huy hiệu số thứ tự. Viền focus khi dùng bàn phím (`.mt-open:focus-visible`) cũng bị che y như vậy.

**Phần A: hiện trạng.**

- Gửi tin trong hội thoại đã chọn Gmail Muse: tin gửi ở trạng thái `sending` cho tới khi ảnh hoặc video về. Ảnh mất khoảng
  16 giây, video vài phút. Suốt lúc đó, dấu hiệu duy nhất là một dòng chữ xám 12px dưới tin gửi ("Đã gửi tool-muse",
  "Đang tạo video · 40%"…). Không có gì ở phía tin nhận cho người dùng biết bên kia đang làm.
- Trang đã có sẵn đủ dữ liệu. Mỗi tin gửi mang `data-status`, và cứ 5 giây trang hỏi tin mới một lần, kèm trạng thái các tin
  còn `sending` (C3). Khi việc xong, server thêm tin nhận và đặt tin gửi thành `sent` trong **cùng một transaction**
  (`muse_bridge/service.py`), nên một lần hỏi thấy cả hai.
- Hội thoại chưa chọn Gmail Muse: tin gửi ở `saved`, không có gì trả lời.

## Objective

**A.** Sau khi bấm Gửi trong một hội thoại có bên trả lời (hiện là Muse), người dùng thấy ngay một bong bóng "đang trả lời" ở
phía tin nhận, cuối khung tin, cho tới khi câu trả lời về hoặc tin báo lỗi.

**B.** Chọn ô trong modal "Thêm ảnh, video" không làm vỡ ô. Ô đã chọn có viền xanh rõ và số thứ tự. Mọi ô có ảnh vuông và tên
tệp đọc được ở ngay dưới, cả trong modal lẫn trang `/media`.

**Ngoài phạm vi:**

- đổi luồng gửi, hợp đồng chat, API hay database;
- ước lượng thời gian còn lại;
- hiệu ứng chờ cho hội thoại không có bên trả lời (`saved`);
- đổi cách chọn trong modal (thứ tự, tối đa 10, "Đã có trong tin").

## Giả định (sửa ngay nếu sai)

### Phần A: chỉ báo "đang trả lời"

1. **Khi nào hiện:** khi khung tin có ít nhất một tin gửi trạng thái `sending`, nghĩa là tin đã giao cho handler (Muse).
   - Nhiều tin cùng `sending` thì vẫn chỉ hiện một chỉ báo.
   - Tin `saved` không làm hiện chỉ báo, vì không có ai trả lời.
2. **Trông thế nào:** một dòng tin nhận (bên trái), trong bong bóng xám giống tin nhận có ba chấm lần lượt nhấp nháy.
   - Không có chữ. Tiến độ vẫn ở dòng ghi chú dưới tin gửi, như hiện nay.
   - Trình đọc màn hình nghe "Đang trả lời" (`role="status"`).
   - Người dùng bật giảm chuyển động thì ba chấm đứng yên. Luật chung `prefers-reduced-motion` trong `app.css` đã có sẵn.
3. **Ở đâu:** luôn là dòng cuối của khung tin.
   - Tin mới về thì chỉ báo nằm dưới tin đó, nếu vẫn còn tin `sending`.
   - Người dùng đang ở đáy thì khung tự cuộn để thấy chỉ báo. Đang đọc tin cũ thì không kéo xuống.
4. **Khi nào tắt:** khi không còn tin nào `sending`.
   - Câu trả lời về: tin nhận và chỉ báo đổi chỗ cho nhau trong cùng một lần hỏi (trễ tối đa 5 giây, theo nhịp hỏi hiện có).
   - Tin lỗi: chỉ báo tắt, dòng "Gửi lỗi …" hiện ra.
   - "Gửi lại" đưa tin về `sending`, nên chỉ báo hiện lại.
5. **Tải lại trang** hoặc mở lại hội thoại khi đang chờ: chỉ báo hiện ngay, tính từ các tin có trên trang.
6. **Từ lúc bấm Gửi tới khi server trả lời** (thường dưới 1 giây): nút Gửi đổi mũi tên thành một vòng xoay nhỏ. Nút vẫn khóa như
   hiện nay, để không gửi hai lần.
7. **Chỉ sửa phía trình duyệt:** `chat.js`, `app.css`, và template chat nếu cần.
   - Chỉ báo do JS dựng, không phải tin trong database: không có `data-message-id`, nên không lẫn vào `lastMessageId`, chống
     trùng hay "tin cũ".
   - Chat vẫn không biết Muse là gì: chỉ báo dựa vào trạng thái `sending` của hợp đồng C2, đúng với mọi handler sau này.
8. **Không có hết giờ riêng.** Việc chạy bao lâu thì chỉ báo hiện bấy lâu. Lỗi quá giờ vẫn do `muse-bridge` báo như hiện nay.

### Phần B: modal thêm ảnh/video (và lưới `/media`)

9. **B1: đổi class trạng thái của ô media thành `mt-picked`, giữ nguyên `.picked` của Profile.**
   - Sửa lúc lên bench (2026-12-26). Bản đầu đổi class của Profile thành `.picked-box`. Nhưng `origin/main` (sau PR #11) và
     ít nhất ba nhánh khác có thêm `_gmail_setup.html` cũng dùng `class="picked"`, nên đổi class chung sẽ làm vỡ ô proxy ở đó.
     Class của ô media chỉ có `media.js` dùng, theo tiền tố `mt-` sẵn có.
   - `data-picked`, mà `app.js` và e2e Profile dùng, giữ nguyên.
   - Panel Profile và ô proxy của thiết lập Gmail nhanh trông y như cũ.
10. **B2: ô có tên thì ảnh vuông theo bề rộng ô, tên nằm ngay dưới ảnh, không bị hàng dưới che.**
    - Áp dụng chung cho modal và trang `/media`, vì cùng một luật CSS, và D31 đòi tên luôn hiện.
    - Tên dài vẫn cắt bằng "…", đủ tên hiện khi rê chuột (như hiện nay).
11. **B3: viền xanh 3px của ô đã chọn vẽ trên ảnh.** Viền focus bàn phím của ô cũng vậy. Huy hiệu số thứ tự giữ nguyên.
12. Ô trong khung chat (không có tên) và trình chiếu không đổi.

## Tech Stack

Không đổi: FastAPI + Jinja + htmx, JS thuần (`app/web/static/js/chat.js`, `media.js`), CSS một tệp (`app/web/static/css/app.css`).
Không thêm thư viện.

## Commands

Theo `SPEC-core.md`, chạy trong worktree:

```
uv sync
uv run ruff check . ; uv run ruff format --check .
uv run pytest --cov                                   # gate, ngưỡng 80%
uv run pytest tests/browser/test_chat_picker.py tests/browser/test_media_page.py tests/browser/test_chat_typing.py -q
uv run playwright install chromium                    # một lần, nếu test trình duyệt báo thiếu Chromium
```

E2e chỉ chạy trên bench (`D:\support-creatives`, `main` local, http://localhost:8000) sau khi gate xanh và đã merge vào `main`
local: `uv run pytest e2e/test_chat.py e2e/test_media.py -q`.

## Project Structure

```
app/web/static/js/chat.js                          → A: chỉ báo "đang trả lời", vòng xoay trên nút Gửi
app/web/static/css/app.css                         → A: kiểu chỉ báo, vòng xoay; B: .mt-picked, ảnh vuông + tên dưới, viền trên ảnh
app/web/static/js/media.js                         → B1: ô đã chọn mang class mt-picked thay cho picked
tests/browser/test_chat_typing.py                  → A: test mới (handler giả trong app chạy thật)
tests/browser/test_chat_picker.py                  → B: đo ô trước và sau khi chọn, ô vừa tải lên
tests/browser/test_media_page.py                   → B2: ảnh vuông, tên không bị che
SPEC-chat-typing-picker.md                         → spec này; tasks/typing-picker-{plan,todo}.md ở bước sau
```

## Code Style

Theo `SPEC-core.md` và phần JS của `SPEC-media.md`:

- hàm nhỏ có chú thích tiếng Anh;
- chữ hiện cho người dùng bằng tiếng Việt;
- CSS mỗi luật một dòng, dùng biến màu có sẵn (`--fa`, `--ac`, `--ln2`).

Ví dụ hướng đi, chưa phải code cuối:

```js
  // C2: a message still "sending" means the other side is working on it. One "typing" row stays
  // last in the list while any is; it is no message (no data-message-id), so polls skip it.
  function updateTyping() {
    const list = $("#chat-messages");
    if (!list) return;
    const busy = list.querySelector('.msg.out[data-status="sending"]');
    let row = $("[data-chat-typing]", list);
    if (!busy) {
      if (row) row.remove();
      return;
    }
    if (!row) row = typingRow(); // <div class="chat-typing" data-chat-typing role="status">…
    if (list.lastElementChild !== row) list.append(row);
  }
```

```css
.msg-typing .bubble { display: inline-flex; gap: 4px; padding: 14px 16px; }
.msg-typing .dot { width: 7px; height: 7px; border-radius: 50%; background: var(--fa); animation: typing 1.2s ease-in-out infinite; }
.mt:has(.mt-cap) .mt-open { height: auto; }  /* B2: aspect-ratio 1 decides, the name sits under it */
```

## Testing Strategy

Test trình duyệt (`tests/browser`, Playwright Chromium, app chạy trong tiến trình pytest, không Docker, không mở cổng):

- **A (`test_chat_typing.py`, mới):**
  - Gắn một handler giả vào app chạy thật bằng `register_outgoing_handler(..., applies=…)`, chỉ áp cho hội thoại của test, và
    để tin ở `sending`.
  - Gửi tin: chỉ báo hiện, là dòng cuối, nằm bên trái, có `role="status"`.
  - Test gọi `add_incoming` cùng `set_delivery("sent")`: trong 6 giây tin nhận hiện ra, chỉ báo mất.
  - Một tin khác `set_delivery("failed")`: chỉ báo mất, "Gửi lỗi" hiện.
  - Tải lại trang khi còn `sending`: chỉ báo hiện.
  - Hội thoại không có handler (`saved`): không bao giờ hiện.
  - Nút Gửi có vòng xoay trong lúc chờ server: route gửi được làm chậm bằng `page.route`.
- **B (`test_chat_picker.py`, `test_media_page.py`):**
  - Đo `boundingBox` của ô, ảnh, tên, trước và sau khi chọn (ô trong kho và ô vừa tải lên): ô không đổi cỡ (±1 px), ảnh vuông
    (|rộng − cao| ≤ 1), đỉnh tên ≥ đáy ảnh, đáy tên ≤ đỉnh hàng dưới.
  - Ô đã chọn có lớp vẽ viền xanh nằm trên ảnh (đọc `getComputedStyle` của lớp đó).
  - Panel Profile: ô proxy đã chọn vẫn `display: flex` và có viền. Kiểm trong test trình duyệt nếu dựng được panel bằng dữ liệu
    test; không thì qua e2e Profile trên bench.
- Test cũ giữ nguyên và phải xanh, nhất là `test_chat_picker.py` (`.mt.picked`), `test_chat_send.py`, `test_chat_scroll.py`.
- Gate: `ruff check`, `ruff format --check`, `pytest --cov` (≥ 80%).
- **Trên bench, khi xong:** lấy lock bench, merge vào `main` local. Chỉ sửa CSS/JS và template, nên không cần khởi động lại; tải
  lại trang là đủ. Chạy e2e chat, media, profiles, rồi chụp lại modal trước và sau khi chọn. Người dùng xem ở
  http://localhost:8000/chat/9.

## Boundaries

- **Luôn làm:**
  - gate xanh trước mỗi commit;
  - mỗi tiêu chí có test;
  - phần A và phần B commit riêng;
  - chữ giao diện tiếng Việt;
  - giữ `data-picked`, `.mt.picked` và hợp đồng chat;
  - ảnh chụp bench để ngoài repo.
- **Hỏi trước:**
  - đổi server, API, database hay hợp đồng chat;
  - gửi tin Muse thật trên bench (tốn lượt của Gmail thật);
  - đổi giao diện trang khác ngoài lưới `/media` (B2) và panel Profile (B1).
- **Không bao giờ:**
  - push `main`;
  - sửa worktree hay lock bench của phiên khác;
  - đổi mật khẩu admin bench;
  - commit ảnh chụp có email hay IP của bench.

## Success Criteria

Mọi số đo lấy ở khung nhìn 1440×900.

1. Modal "Thêm ảnh, video": bấm chọn một ô, ô giữ nguyên cỡ (±1 px). Ảnh vẫn phủ kín ô, có viền xanh 3px thấy rõ trên ảnh và số
   thứ tự. Bỏ chọn thì về như cũ. Đúng cho cả ô vừa tải lên (chọn sẵn).
2. Trong modal và trang `/media`: ảnh của mọi ô vuông. Tên tệp nằm ngay dưới ảnh, đọc được, không bị hàng dưới che.
3. Panel Profile: ô "Proxy đã chọn" trông như trước khi sửa.
4. Hội thoại có handler (Muse): sau khi bấm Gửi, chỉ báo ba chấm hiện ở dòng cuối, bên trái, ngay khi server nhận tin. Trước đó,
   lúc chờ server, nút Gửi có vòng xoay.
5. Chỉ báo mất khi câu trả lời về (tin nhận hiện ra trong cùng lần hỏi) hoặc khi tin lỗi. "Gửi lại" làm chỉ báo hiện lại.
6. Tải lại trang khi tin còn `sending` thì chỉ báo vẫn hiện. Hội thoại không có handler thì không bao giờ hiện.
7. Gate xanh (coverage ≥ 80%). E2e chat, media, profiles trên bench xanh sau khi merge vào `main` local.

## Open Questions

Đã chốt ngày 2026-12-26 theo đề xuất: (1) chỉ ba chấm; (2) sửa luôn lưới `/media`; (3) không gửi tin Muse thật trên bench.

1. **Chỉ báo có cần chữ không?** Đề xuất chỉ ba chấm, giống Messenger, vì tiến độ đã có ở dòng dưới tin gửi. Muốn thêm chữ
   ("Đang trả lời…") hoặc đưa tiến độ ("Đang tạo video · 40%") vào trong bong bóng thì báo để sửa giả định 2.
2. **Sửa luôn lỗi tên tệp bị che ở trang `/media` (B2)?** Đề xuất có: cùng một luật CSS, sửa modal là trang `/media` cũng đổi theo.
   Muốn giữ nguyên `/media` thì phải tách luật riêng cho modal.
3. **Kiểm chỉ báo bằng Muse thật trên bench?** Có thể gửi một tin Loại = Ảnh trong hội thoại 9 (Gmail #6 vẫn tạo được ảnh, khoảng
   16 giây, tốn một lượt ảnh). Đề xuất: không gửi; để người dùng tự gửi một tin khi xem bench. Test trình duyệt với handler giả
   đã phủ đủ các trạng thái.
