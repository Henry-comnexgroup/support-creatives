# Todo: chỉ báo "đang trả lời" trong chat, sửa ô đã chọn trong modal thêm ảnh/video

Plan: `tasks/typing-picker-plan.md`. Spec: `SPEC-chat-typing-picker.md`.
Nhánh `vu-diep/fix-modal-media-và-hiệu-ứng-loading-khi-chat`, cắt từ `origin/main` `3644fe1`.

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`.

Test trình duyệt cần Chromium cho Playwright (`uv run playwright install chromium`), thiếu thì test tự bỏ qua. Kiểm số test
"skipped" trước khi tin là gate xanh.

Trước mỗi commit: soát diff, không để email, IP, cookie hay token của bench lọt vào (repo public). Ảnh chụp để ở `var/` hoặc
chat-scratch, không commit.

## Phần B: modal thêm ảnh/video

- [x] **B1: ô đã chọn giữ nguyên cỡ (ô media mang class riêng `mt-picked`; sửa lúc lên bench, bản đầu đổi class Profile)** (S)
  - Acceptance:
    - chọn một ô trong kho của modal: cỡ của ô, của ảnh và vị trí tên tệp giống hệt lúc chưa chọn (±1 px). Hiện tại nút ảnh co từ
      145 px còn 54 px;
    - ô vừa tải lên (ở đầu lưới, chọn sẵn) có cùng cỡ với ô trong kho;
    - ô proxy đã chọn ở panel Profile vẫn `display: flex`, viền 1px, nền `--bg`.
  - Test trước (phải đỏ khi chưa sửa):
    - `test_chat_picker.py`: `test_choosing_a_tile_keeps_its_size` (ô trong kho), và `test_a_new_upload_tile_has_the_store_tile_size`;
    - `test_profile_panel_picked_box.py` (mới, admin, `/profiles` → "Thêm profile"): `[data-picked]` vẫn có kiểu cũ.
  - Verify: `uv run pytest tests/browser/test_chat_picker.py tests/browser/test_profile_panel_picked_box.py -q`.
  - Files:
    - `app/web/static/css/app.css` (dòng 348);
    - `app/web/static/js/media.js` (bản đầu sửa `_panel.html`, đã trả lại);
    - `tests/browser/test_chat_picker.py`;
    - `tests/browser/test_profile_panel_picked_box.py`.
  - Phụ thuộc: không.

- [x] **B2: ảnh vuông, tên tệp nằm dưới ảnh, ở modal và `/media`** (S)
  - Acceptance:
    - mỗi ô có tên: |rộng − cao| của `.mt-open` ≤ 1 px; đỉnh `.mt-cap` ≥ đáy `.mt-open`; đáy `.mt-cap` ≤ đỉnh ô ở hàng dưới;
    - đúng với ảnh ngang, ảnh dọc, và ô chưa có ảnh đại diện (`.mt-ph`);
    - đúng ở modal và ở trang `/media`;
    - ô trong khung chat (không có tên) không đổi cỡ.
  - Test trước:
    - `test_chat_picker.py`: `test_tiles_are_square_with_the_name_below`;
    - `test_media_page.py`: `test_store_tiles_are_square_with_the_name_below`;
    - kiểm lại `test_chat_attach.py` (cỡ ô trong tin).
  - Verify:
    `uv run pytest tests/browser/test_chat_picker.py tests/browser/test_media_page.py tests/browser/test_chat_attach.py -q`.
  - Files:
    - `app/web/static/css/app.css` (khối `.mt:has(.mt-cap)`);
    - `tests/browser/test_chat_picker.py`;
    - `tests/browser/test_media_page.py`.
  - Phụ thuộc: B1 (đo trên ô đã chọn cần B1 xong).

- [x] **B3: viền chọn, viền focus, viền lỗi tải lên vẽ trên ảnh** (S)
  - Acceptance:
    - ô đã chọn: `::after` của `.mt-open` có `box-shadow` viền 3px màu `--ac` và nằm trên ảnh. Không còn `box-shadow` inset trên
      chính `.mt-open`. Huy hiệu số thứ tự vẫn ở góc trên phải;
    - Tab tới một ô: `::after` có viền focus;
    - ô tải lên lỗi: viền đỏ (`--rd`) trên ảnh;
    - nút Phát, nhãn thời lượng, thanh tải của ô video trong khung chat và modal không xê dịch.
  - Test trước:
    - `test_chat_picker.py`: `test_the_chosen_ring_is_drawn_over_the_picture`, kèm một assert cho focus bằng bàn phím;
    - kiểm lại `test_chat_viewer.py`, `test_chat_reuse.py`.
  - Verify:
    `uv run pytest tests/browser -q` (toàn bộ test trình duyệt), rồi chạy gate.
  - Files:
    - `app/web/static/css/app.css` (`.mt-open`, `.mt.picked`, `.mt.upload-error`);
    - `tests/browser/test_chat_picker.py`.
  - Phụ thuộc: B1, B2.

### Checkpoint B

- [x] Gate: 1830 passed, coverage 97,54%, 61 test trình duyệt chạy đủ. 2 test `test_fingerprint.py` đỏ chỉ vì đường dẫn worktree có dấu
  (`indexed_zstd` không mở được tệp dưới thư mục "và-hiệu-ứng"); chạy bằng venv ở đường dẫn không dấu thì 13 passed.
- [x] Tự xem ảnh chụp modal sau khi chọn (viền xanh, số thứ tự, viền focus) và trang `/media` (ô vuông, tên dưới ảnh).
- [x] Commit phần B: `fix(media): ô đã chọn trong modal giữ nguyên cỡ, ảnh vuông, tên tệp hiện dưới ảnh`.

## Phần A: chỉ báo "đang trả lời"

- [x] **A1: dòng ba chấm ở cuối khung tin khi còn tin `sending`** (M)
  - Acceptance:
    - hội thoại có handler (giả): gửi tin, dòng `[data-chat-typing]` hiện, là phần tử cuối của `#chat-messages`, nằm bên trái
      (class `chat-typing`), có `role="status"` và chữ ẩn "Đang trả lời";
    - test thêm tin nhận và đặt tin gửi `sent`: sau một lần hỏi, tin nhận hiện, dòng ba chấm mất, không tin nào bị lặp;
    - một tin `failed`: dòng ba chấm mất, "Gửi lỗi" hiện;
    - hai tin cùng `sending`: chỉ một dòng ba chấm. Một tin nhận về khi tin kia vẫn `sending`: dòng ba chấm vẫn ở cuối, dưới tin
      nhận;
    - tải lại trang khi còn `sending`: dòng ba chấm hiện;
    - hội thoại không có handler (`saved`): không bao giờ hiện.
  - Test trước: `tests/browser/test_chat_typing.py` (mới).
    - Fixture `answering(live_app)` đăng ký handler và retry handler cho một tập mã hội thoại, gỡ ở teardown.
    - Hàm `poll_now(page)` phát `visibilitychange`.
  - Verify: `uv run pytest tests/browser/test_chat_typing.py tests/browser/test_chat_send.py tests/browser/test_chat_scroll.py -q`.
  - Files:
    - `app/web/static/js/chat.js`;
    - `app/web/static/css/app.css` (khối chat);
    - `tests/browser/test_chat_typing.py`.
  - Phụ thuộc: không (độc lập với phần B).

- [x] **A2: "Gửi lại" làm hiện lại, cuộn theo, vòng xoay trên nút Gửi** (S)
  - Acceptance:
    - tin `failed` có nút "Gửi lại" (có retry handler giả): bấm thì tin về `sending`, dòng ba chấm hiện lại;
    - đang ở đáy khung khi dòng ba chấm xuất hiện: khung cuộn để thấy nó. Đã cuộn lên đọc tin cũ: vị trí cuộn không đổi;
    - route gửi bị làm chậm bằng `page.route`: trong lúc chờ, nút Gửi có `aria-busy="true"` và class `busy`. Server trả lời xong
      thì gỡ cả hai.
  - Test trước: thêm vào `tests/browser/test_chat_typing.py`.
  - Verify: `uv run pytest tests/browser/test_chat_typing.py -q`, rồi chạy gate.
  - Files:
    - `app/web/static/js/chat.js`;
    - `app/web/static/css/app.css`;
    - `tests/browser/test_chat_typing.py`.
  - Phụ thuộc: A1.

### Checkpoint A

- [x] Gate: 1838 passed, coverage 97,54%. Vẫn chỉ 2 test `test_fingerprint.py` đỏ vì đường dẫn worktree có dấu (như Checkpoint B).
- [x] Commit phần A: `feat(chat): hiện "đang trả lời" khi chờ bên kia, vòng xoay trên nút Gửi`.
- [x] Plan ghi hai chỗ sửa khi code (class `chat-typing`, `MutationObserver`); commit cùng phần A.

## Phần C: bench

- [x] **T6: lên bench, e2e, ảnh chụp** (S). Làm 2026-12-26 11:28–11:56: `main` local `b5f89bb`, build `app`, e2e toàn bộ 45 passed,
  1 skipped (gửi Muse thật), 1 lỗi chập chờn ở `test_xpaths.py` (chạy lại 5/5 xanh). Lần merge đầu (`4016504`) lộ ra `.picked` còn dùng
  ở `_gmail_setup.html`, nên B1 đổi hướng (`bcfb818`) trước khi build; bench chưa từng chạy bản đầu.
  - Acceptance:
    - lấy khóa: chạy riêng `mkdir ~/.claude/bench-locks/support-creatives`, mkdir lỗi thì dừng. Ghi `owner`;
    - ở `D:\support-creatives`: `git switch main`, rồi `git merge --no-ff vu-diep/fix-modal-media-và-hiệu-ứng-loading-khi-chat`.
      Đụng code thì dừng và hỏi;
    - xem ổ D còn chỗ, rồi `docker compose up -d --build app` và chờ `/healthz` 200;
    - `uv run pytest e2e/test_chat.py e2e/test_media.py e2e/test_profiles.py -q` xanh;
    - chụp modal trước và sau khi chọn ở `/chat/9`, và trang `/media`, để ở chat-scratch;
    - trả khóa;
    - báo người dùng: xem gì ở http://localhost:8000/chat/9, cần Ctrl+F5 nếu trình duyệt giữ CSS cũ, gửi thử một tin trong hội
      thoại có Gmail Muse để thấy ba chấm.
  - Verify: e2e xanh; ảnh chụp đúng tiêu chí 1–3 của spec; `git -C D:/support-creatives log -1 main` là commit merge.
  - Phụ thuộc: Checkpoint A, Checkpoint B.

- [ ] **Sau khi người dùng xem bench:** hỏi trước khi push nhánh và mở PR vào `origin/main` qua `Henry-comnexgroup`.
