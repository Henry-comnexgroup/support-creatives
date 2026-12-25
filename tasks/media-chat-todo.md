# Todo: media + chat (support-creatives)

Plan: `tasks/media-chat-plan.md`. Spec: `SPEC-media.md`, `SPEC-chat.md`. Worktree `D:\support-creatives-media`; Task 1–8 trên
nhánh `feat/media`, Task 9–16 trên nhánh `feat/chat` (cắt từ `feat/media` ở Checkpoint 2).

Lệnh dùng chung:

- **Gate:** `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov` (có Task 5 thì gồm cả `tests/browser`)
- **Commit:** `bash var/commit.sh <task|-> "<subject>" ["<body>"]`: chạy gate trước, gate đỏ thì không commit; số task thì
  tick ô trong plan và todo.
- **Test Linux:** `docker build --target test -t support-creatives:test-media . && docker run --rm --shm-size=1g --network none support-creatives:test-media`
- **Test trình duyệt** (Task 5): `uv run pytest tests/browser -m browser`; cần Chromium một lần: `uv run playwright install chromium`

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit qua `var/commit.sh`.

---

## Phase 1: Kho media, phần lõi

### Task 1: Nhận biết định dạng (`sniff.py`) và đường dẫn lưu (`storage.py`)

**Mô tả:**

- `sniff.py`: `detect(head: bytes) -> Detected | None` với `Detected(format, kind, mime)`; bảng `SIGNATURES` theo mục Code
  Style của spec; `HEAD_BYTES = 64` (đủ cho mọi chữ ký; MPEG-TS cần thêm thì đọc tới 376 byte); `previewable(format) -> bool`
  theo giả định 7.
- `storage.py`: `media_root(settings)`, `original_path(settings, sha256)`, `thumb_path(settings, sha256, fmt)`, `tmp_dir`;
  `sha256` phải khớp `^[0-9a-f]{64}$`; mọi đường dẫn sau `resolve()` nằm trong `<SC_DATA_DIR>/media`.
- Làm sạch tên gốc: `clean_name(raw, fmt, now)`: bỏ phần đường dẫn (`/`, `\`), ký tự điều khiển; cắt 255 ký tự mà giữ đuôi;
  rỗng thì `anh-dan-YYYYmmdd-HHMMSS.<đuôi>` (giờ Việt Nam).

**Acceptance criteria:**

- [ ] Mỗi định dạng ở giả định 3 nhận đúng `format` và `kind` từ byte đầu tự dựng trong test.
- [ ] MP4, M4V, MOV, 3GP, HEIC, AVIF (cùng hộp `ftyp`) phân biệt đúng; WebM khác MKV; WebP khác AVI.
- [ ] SVG (cả có và không có `<?xml`), PDF, văn bản, zip, tệp rỗng, tệp ngắn hơn chữ ký → `None`.
- [ ] `sha256` lạ (`..`, `/`, sai độ dài, chữ hoa) → `ValueError`; tên gốc được làm sạch đúng các trường hợp trên.

**Verification:** `uv run pytest tests/unit/media`, gate xanh.

**Dependencies:** Không

**Files:** `app/modules/media/__init__.py` (chỉ docstring), `app/modules/media/sniff.py`, `app/modules/media/storage.py`,
`tests/unit/media/test_sniff.py`, `tests/unit/media/test_storage.py`

**Scope:** M

### Task 2: Bảng `media_items`, migration `0008`, quyền, đăng ký module

**Mô tả:**

- Model `MediaItem` theo mục Dữ liệu của spec; migration `0008_media` (sinh tự động rồi soát lại, `revision = "0008"`,
  `down_revision = "0006"`, xem plan).
- Quyền `media.view`, `media.upload` (`group="Kho media"`, `default_roles=("member",)`).
- `register(app)`: nạp template, router (còn trống), thêm `media` vào `MODULES` sau `profiles`. Menu thêm ở Task 7, khi có
  trang.

**Acceptance criteria:**

- [ ] `upgrade`/`downgrade` sạch; `test_models_match_migrations` xanh; `alembic heads` chỉ có một head.
- [ ] Trùng `sha256` → `IntegrityError`; `kind`, `thumb_status`, `source` ngoài danh sách bị chặn (CHECK).
- [ ] Sau khi khởi động, nhóm `member` có `media.view` và `media.upload`.

**Verification:** `uv run pytest tests/integration/media/test_models.py tests/integration/test_migrations.py`, gate xanh.

**Dependencies:** Task 1

**Files:** `app/modules/media/{__init__,permissions,models,routes}.py`, `app/modules/__init__.py`,
`migrations/versions/0008_media.py`, `tests/integration/media/test_models.py`

**Scope:** M

### Task 3: `store_file`, hàm hợp đồng, dọn tệp tạm

**Mô tả:**

- `service.store_file(db, settings, stream, original_name, source, created_by_id) -> StoreResult(item, existed)`: đọc từng
  khúc 1 MB từ `stream` (sync, cho code; bản async cho route ở Task 4 dùng chung lõi), ghi tệp tạm, băm, `sniff` khúc đầu;
  không phải ảnh/video → `NotMediaError` và xóa tệp tạm; trùng → xóa tệp tạm, trả dòng cũ; ENOSPC → `DiskFullError`, xóa tệp
  tạm.
- `get_items`, `open_original`, `viewer_entry` theo mục Hợp đồng của spec.
- `cleanup_tmp(settings)` gọi trong `register` lúc khởi động: xóa mọi tệp trong `media/tmp`.

**Acceptance criteria:**

- [ ] Lưu một ảnh: tệp ở `originals/<ab>/<sha256>`, `sha256` khớp; dòng có `format`, `mime`, `size_bytes`, `thumb_status =
      pending`, đúng `source`.
- [ ] Lưu lại cùng nội dung (tên khác) → `existed = True`, vẫn một dòng, tên gốc giữ lần đầu.
- [ ] Hai lần lưu cùng nội dung chạy song song (giả lập `IntegrityError` ở lần hai) → lần hai trả dòng của lần một, không còn
      tệp tạm.
- [ ] Không phải ảnh/video và ENOSPC (giả lập) → lỗi đúng loại, thư mục `tmp` trống.
- [ ] `viewer_entry` đủ các khóa trong spec; `cleanup_tmp` xóa tệp tạm sót.

**Verification:** `uv run pytest tests/integration/media/test_service.py`, gate xanh.

**Dependencies:** Task 2

**Files:** `app/modules/media/service.py`, `app/modules/media/__init__.py`, `tests/integration/media/test_service.py`,
`tests/integration/media/conftest.py`

**Scope:** M

### Task 4: Route tải lên dạng luồng, đọc tệp, nhận ảnh đại diện

**Mô tả:** các route trong mục HTTP của spec, trừ `GET /media` và `/media/entries` (Task 7).

- `POST /media/uploads`: đọc `request.stream()` qua lõi của Task 3; header `X-Filename` (giải mã URL), `X-Media-Source`
  (`upload`/`paste`, khác thì 422); 201 kèm `viewer_entry` + `existed`; 415 kèm câu "Chỉ nhận ảnh và video"; 507 kèm câu
  "Ổ đĩa đầy, không lưu được <tên>".
- `PUT /media/{id}/thumb`: body ≤ 1 MB, `sniff` phải là `webp` hoặc `jpeg`; ghi `thumb_path`, đặt `ready`, `thumb_format`,
  `width`, `height`, `duration_ms` (số âm hay quá lớn → 422). Đã `ready`/`unsupported` → 409.
- `POST /media/{id}/thumb-unsupported`: `pending` → `unsupported`; trạng thái khác → 409.
- `GET /media/{id}/thumb`, `/file`, `/download` theo spec (header, Range, cache).

**Acceptance criteria:**

- [ ] Tải lên ảnh → 201; tải lại → `existed: true`; PDF, SVG, `.txt` đổi đuôi → 415, không còn tệp tạm; tải lên 200 MB (luồng
      tạo trong test) cho `sha256` đúng.
- [ ] Client ngắt giữa chừng (luồng ném lỗi) → không thêm dòng, không còn tệp tạm.
- [ ] `file` với `Range: bytes=0-99` → 206 đúng 100 byte, có `nosniff` và CSP `sandbox`; `download` → `attachment` và
      `filename*` UTF-8 đúng tên có dấu.
- [ ] Ảnh đại diện: lần đầu → `ready`; lần hai → 409; body PNG hoặc 2 MB → 422; `thumb-unsupported` đổi trạng thái.
- [ ] Quyền: không có `media.view` → 403 ở `thumb`/`file`/`download`; chỉ có view → 403 ở tải lên và hai route ảnh đại diện;
      thiếu CSRF → 403; `id` không có → 404.

**Verification:** `uv run pytest tests/integration/media/test_routes.py`, gate xanh.

**Dependencies:** Task 3

**Files:** `app/modules/media/routes.py`, `app/modules/media/service.py`, `tests/integration/media/test_routes.py`

**Scope:** M

### Checkpoint 1: lõi media

- [ ] Gate xanh, coverage ≥ 80%.
- [ ] Image test Linux xanh.

---

## Phase 2: Kho media, giao diện

### Task 5: Mức test trình duyệt `tests/browser/` (chỉ làm nếu Open Questions 1 của plan được duyệt)

**Mô tả:**

- Fixture `live_server` (phạm vi session): `create_app(settings)` với database SQLite tạm đã chạy migration (dùng lại
  `migrated_db_template`), chạy `uvicorn.Server` trong một thread ở `127.0.0.1`, cổng do hệ điều hành cấp (`port=0`), dừng
  khi xong.
- Fixture `page_as(user)`: tạo người dùng, đăng nhập qua form, trả `Page` của Playwright Chromium.
- Marker `browser` trong `pyproject.toml`; tự bỏ qua (skip có lý do) khi chưa cài Chromium hoặc khi chạy trong image test.

**Acceptance criteria:**

- [ ] Một test mẫu: đăng nhập, mở `/`, thấy menu; chạy dưới 15 giây.
- [ ] Image test Linux vẫn xanh (test trình duyệt bị bỏ qua, có lý do).
- [ ] Không có tiến trình hay cổng nào còn lại sau khi pytest xong.

**Verification:** `uv run pytest tests/browser -m browser`, gate xanh.

**Dependencies:** Task 4

**Files:** `tests/browser/__init__.py`, `tests/browser/conftest.py`, `tests/browser/test_smoke.py`, `pyproject.toml`

**Scope:** S

### Task 6: Ô `media_thumb`, icon, CSS; `media.js` tạo ảnh đại diện và `Media.upload`

**Mô tả:**

- Macro `media_thumb(entry)` trong `templates/media/_macros.html` theo mục "Thành phần dùng chung" của spec: ba trạng thái
  (`ready`, `pending`, `unsupported`), biểu tượng phát, thời lượng `m:ss`, nút Tải về khi rê chuột (thẻ `<a download>` trỏ
  `download_url`), thuộc tính `data-media-id`, `data-thumb-status`.
- Icon Lucide mới: `image`, `film`, `download`, `paperclip`, `send`, `message-circle`, `chevron-left`, `arrow-down`.
- `media.js`: `Media.upload(file, opts)` (XHR, tiến trình, `abort`, lỗi 415/507 thành câu tiếng Việt từ server);
  `Media.makeThumb(entry, file?)` theo plan; tạo bù cho các ô `pending` trên trang (lần lượt, chỉ khi `data-can-upload`).
- CSS cho ô trong `app.css` (phần "media").

**Acceptance criteria:**

- [ ] Test render macro: đúng HTML cho ba trạng thái; video hiện `0:10` khi `duration_ms = 10400`; ảnh không có thời lượng.
- [ ] Test icon có sẵn (`tests/unit/test_icons.py`) xanh với icon mới.
- [ ] (Test trình duyệt) `Media.upload` một ảnh PNG và một video WebM tự tạo trong trang → dòng `ready`, có
      `width`/`height`, video có `duration_ms`; tệp `.heic` giả (đầu tệp đúng, thân rác) → `unsupported`.

**Verification:** `uv run pytest tests/integration/media/test_thumb_macro.py tests/browser/test_media_upload.py`, gate xanh.

**Dependencies:** Task 4 (và Task 5 cho test trình duyệt)

**Files:** `app/modules/media/templates/media/_macros.html`, `app/web/static/js/media.js`, `app/web/static/css/app.css`,
`app/web/static/icons/*.svg`, `tests/integration/media/test_thumb_macro.py`, `tests/browser/test_media_upload.py`

**Scope:** M

### Task 7: Trang `/media`

**Mô tả:** theo mục "Màn hình `/media`" của spec.

- Service: `MediaFilter(kind, q)`, `list_media(db, filter, page)` (60 mỗi trang, mới nhất trước, tìm theo `name_key`),
  `stats(db)` (số tệp, tổng dung lượng), `filtered_ids(db, filter)` cho trình chiếu.
- Route `GET /media` (trang và phần lưới cho HTMX), `GET /media/entries` (JSON `viewer_entry` theo bộ lọc, đúng thứ tự trang).
- Template trang, lưới, ô trống; dòng nhắc kho dùng chung; menu "Kho media" (`image`, nhóm chính, `order=50`, cần
  `media.view`).

**Acceptance criteria:**

- [ ] Lọc Ảnh/Video, tìm không dấu ("ao" ra "Áo beige.mp4"), phân trang, thống kê "N tệp · X GB" đúng.
- [ ] `/media/entries` cùng bộ lọc trả đúng thứ tự với trang.
- [ ] Không có `media.view` → không có menu, 403; trang trống hiện đúng câu.
- [ ] (Test trình duyệt) tệp `pending` nạp bằng `store_file` có ảnh đại diện sau khi mở trang.

**Verification:** `uv run pytest tests/integration/media/test_page.py tests/browser/test_media_page.py`, gate xanh.

**Dependencies:** Task 6

**Files:** `app/modules/media/{service,routes,__init__}.py`, `app/modules/media/templates/media/{media,_grid}.html`,
`tests/integration/media/test_page.py`, `tests/browser/test_media_page.py`

**Scope:** M

### Task 8: Trình chiếu `Media.openViewer`

**Mô tả:** theo mục "Trình chiếu" của spec.

- Khung toàn màn hình (một `<dialog>` trong `base.html`, hoặc tạo bằng JS lần đầu mở): thanh trên (tên, dung lượng, kích thước
  hoặc thời lượng, thời điểm, nút Tải về, các `actions`), vùng xem (ảnh gốc hoặc `<video controls autoplay>`), mũi tên, số thứ
  tự, dải ảnh đại diện ở đáy.
- Phím ←/→/Esc; dừng video khi chuyển; tải trước ảnh kề bên; trả focus về ô đã bấm.
- `entries` nhận mảng hoặc URL; trang kho truyền `/media/entries?<bộ lọc>`.

**Acceptance criteria:**

- [ ] (Test trình duyệt) bấm ô thứ hai trên trang kho → trình chiếu mở đúng tệp, "2 / N"; → và ← đổi tệp, kể cả tệp ở trang
      sau của lưới; Esc đóng và focus về ô.
- [ ] (Test trình duyệt) video WebM phát; chuyển sang tệp khác thì video dừng; tệp `unsupported` hiện câu "Trình duyệt không
      xem trước được định dạng ..." và nút Tải về.
- [ ] (Test trình duyệt) nút Tải về tải đúng tên gốc, đúng nội dung; một `action` truyền vào được gọi với đúng `entry`.

**Verification:** `uv run pytest tests/browser/test_viewer.py`, gate xanh.

**Dependencies:** Task 7

**Files:** `app/web/static/js/media.js`, `app/web/static/css/app.css`, `app/modules/media/templates/media/_viewer.html`,
`app/web/templates/base.html` (chỉ khi đặt `<dialog>` ở đây), `tests/browser/test_viewer.py`

**Scope:** M

### Checkpoint 2: media xong

- [ ] Gate (gồm test trình duyệt) xanh; image test Linux xanh.
- [ ] `git switch -c feat/chat` (từ `feat/media`).

---

## Phase 3: Chat, hội thoại và tin chữ

### Task 9: Bảng chat, migration `0009`, quyền, `naming.py`, service hội thoại

**Mô tả:**

- Model `Conversation`, `Message`, `MessageMedia` theo mục Dữ liệu của `SPEC-chat.md`; migration `0009_chat`
  (`down_revision = "0008"`).
- Quyền `chat.use` (`group="Chat"`, `default_roles=("member",)`); thêm `chat` vào `MODULES` sau `media`.
- `naming.py`: `normalize_title(raw) -> str` (lỗi khi rỗng hoặc quá 100 ký tự), `title_key(title)`,
  `system_title(existing_keys, count)`.
- Service: `owned_conversation`, `create_conversation(db, owner_id, title=None)`, `rename_conversation`,
  `list_conversations(db, owner_id)`; lỗi `DuplicateTitleError`, `NotFoundError`.

**Acceptance criteria:**

- [ ] Migration sạch, một head; `(owner_id, title_key)` unique ở database; `external_id` unique trong một hội thoại.
- [ ] Ba lần tạo → "Hội thoại 1/2/3"; đổi một hội thoại thành "Hội thoại 4" rồi tạo → "Hội thoại 5".
- [ ] Đổi tên trùng (khác hoa thường, thừa khoảng trắng) → `DuplicateTitleError`; lưu lại tên cũ hoặc chỉ đổi hoa thường → được;
      hai người cùng có "Hội thoại 1" được.
- [ ] `owned_conversation` với hội thoại của người khác → `NotFoundError`.

**Verification:** `uv run pytest tests/unit/chat/test_naming.py tests/integration/chat/test_models.py
tests/integration/chat/test_conversations.py`, gate xanh.

**Dependencies:** Checkpoint 2

**Files:** `app/modules/chat/{__init__,permissions,models,naming,service}.py`, `app/modules/__init__.py`,
`migrations/versions/0009_chat.py`, tests như trên

**Scope:** M

### Task 10: Trang `/chat`: khung, cột hội thoại, tạo mới, đổi tên

**Mô tả:**

- `base.html`: bọc `.scroll > .pg` trong `{% block main %}`; HTML của các trang khác không đổi.
- Route `GET /chat` (chuyển tới hội thoại có tin mới nhất, hoặc khung trống "Bắt đầu hội thoại"), `GET /chat/{id}`,
  `POST /chat` (tạo, chuyển tới hội thoại mới), `POST /chat/{id}/title` (HTMX; 422 giữ chữ đã gõ, câu "Bạn đã có hội thoại tên
  này"; thành công thì cập nhật đầu khung và cột hội thoại qua sự kiện `chatConversationsChanged`).
- Template: trang, cột hội thoại (tên, đoạn tin cuối, giờ, dòng đang mở), đầu khung có ô đổi tên tại chỗ; `chat.js` phần đổi
  tên (Enter lưu, Esc hủy); CSS khung; menu "Chat" (`message-circle`, `order=40`, cần `chat.use`); cửa sổ dưới 900 px thì cột
  hội thoại ẩn sau nút "Hội thoại".

**Acceptance criteria:**

- [ ] `test_layout` có sẵn vẫn xanh (trang khác không đổi); trang chat không có lớp `.pg`.
- [ ] Tạo, chuyển hội thoại, đổi tên (cả trùng tên) đúng như spec; hội thoại của người khác → 404; không có `chat.use` → không
      menu, 403.
- [ ] (Test trình duyệt) bấm tên, gõ tên trùng, Enter → thấy câu báo dưới ô, chữ còn nguyên; Esc trả tên cũ.

**Verification:** `uv run pytest tests/integration/chat/test_page.py tests/browser/test_chat_rename.py`, gate xanh.

**Dependencies:** Task 9

**Files:** `app/web/templates/base.html`, `app/modules/chat/routes.py`, `app/modules/chat/templates/chat/{chat,_sidebar,_header}.html`,
`app/web/static/js/chat.js`, `app/web/static/css/app.css`, tests như trên

**Scope:** M (nhiều template nhỏ)

### Task 11: Gửi và hiện tin chữ

**Mô tả:**

- `timeline.py`: `separator_label(prev, current, now)` (mốc 15 phút; "09:21", "Hôm qua 09:21", "24/12/2026 09:21"),
  `preview(body, kinds)` ("[2 ảnh, 1 video]").
- Service `send_message(db, user_id, conversation_id, body, media_ids=())`: kiểm tra (có chữ hoặc tệp, chữ ≤ 20.000 ký tự),
  lưu `direction=out`, `status=saved`, cập nhật `last_message_at`, `last_preview`.
- Route `POST /chat/{id}/messages` trả HTML bong bóng (kèm mốc giờ nếu cần); `GET /chat/{id}` hiện 50 tin mới nhất.
- Template bong bóng hai phía, mốc giờ, giờ đầy đủ khi rê chuột; ô nhập (khối bo tròn, ô chữ tự giãn tới 8 dòng, nút Gửi);
  `chat.js`: Enter gửi, Shift+Enter xuống dòng, chèn bong bóng, cuộn cuối, lỗi thì giữ nội dung và báo.

**Acceptance criteria:**

- [ ] Unit `timeline`: các trường hợp trong Testing Strategy của spec.
- [ ] Gửi chữ → bong bóng bên phải, thứ tự đúng; gửi rỗng hoặc quá 20.000 ký tự → 422; chữ có `<b>` hiện nguyên văn (đã
      escape); xuống dòng giữ nguyên.
- [ ] Cột hội thoại cập nhật đoạn tin cuối và đưa hội thoại lên đầu.
- [ ] (Test trình duyệt) gõ "hello", Enter → bong bóng hiện, ô nhập trống, focus còn; Shift+Enter xuống dòng.

**Verification:** `uv run pytest tests/unit/chat/test_timeline.py tests/integration/chat/test_messages.py
tests/browser/test_chat_send.py`, gate xanh.

**Dependencies:** Task 10

**Files:** `app/modules/chat/{timeline,service,routes}.py`, `app/modules/chat/templates/chat/{_messages,_message,_composer}.html`,
`app/web/static/js/chat.js`, `app/web/static/css/app.css`, tests như trên

**Scope:** M

### Task 12: Tải tin cũ, hỏi tin mới

**Mô tả:**

- Service `page_before(db, user_id, conversation_id, before_id, limit=50)`, `messages_after(..., after_id)`.
- Route `GET /chat/{id}/messages?before=` và `?after=` (HTML các bong bóng; mốc giờ tính đúng ở chỗ nối).
- `chat.js`: cuộn tới đầu thì tải trang cũ và giữ chỗ đang đọc; hỏi tin mới mỗi 5 giây khi tab đang hiện; đang ở cuối thì cuộn
  theo, không thì hiện nút "Tin mới ↓"; làm mới cột hội thoại khi có tin mới.

**Acceptance criteria:**

- [ ] Hội thoại 200 tin: trang đầu 50 tin cuối; `before` trả đúng 50 tin kế, không trùng, không sót; `after` chỉ trả tin mới.
- [ ] Mốc giờ không lặp hay mất ở chỗ nối giữa hai trang.
- [ ] (Test trình duyệt) cuộn lên tải thêm mà tin đang nhìn không nhảy; tin thêm bằng `add_incoming` (bản tạm của service) hiện
      bên trái trong vòng 6 giây; đang đọc tin cũ thì thấy nút "Tin mới ↓".

**Verification:** `uv run pytest tests/integration/chat/test_paging.py tests/browser/test_chat_scroll.py`, gate xanh.

**Dependencies:** Task 11

**Files:** `app/modules/chat/{service,routes}.py`, `app/web/static/js/chat.js`, tests như trên

**Scope:** S–M

### Checkpoint 3: chat chữ

- [ ] Gate xanh; image test Linux xanh.

---

## Phase 4: Chat, ảnh và video

### Task 13: Ô nhập đính kèm và gửi kèm tệp

**Mô tả:**

- Nút "+" (chỉ khi có `media.upload`) mở `<input type="file" multiple accept="image/*,video/*">`; dán trong ô chữ
  (`clipboardData.files`); kéo thả vào khung chat (viền "Thả ảnh hoặc video vào đây").
- Lọc phía trình duyệt: `type` bắt đầu bằng `image/` hoặc `video/`, trừ `image/svg+xml`; báo "Chỉ nhận ảnh và video: <tên>";
  quá 10 thì nhận đủ 10, báo "Mỗi tin tối đa 10 tệp". Ảnh dán gửi `X-Media-Source: paste`.
- Ô xem trước: tiến trình, X để bỏ hoặc hủy, viền đỏ kèm lý do khi lỗi (415 từ server cũng vậy); nút Gửi khóa và ghi
  "Đang tải N tệp…" khi còn tệp đang tải.
- Service `send_message` nhận `media_ids` (1–10, phải có trong kho, giữ thứ tự `position`); route kiểm tra `media.upload` khi có
  tệp.

**Acceptance criteria:**

- [ ] Gửi chữ + 3 tệp → `chat_message_media` đúng thứ tự; tệp đã có trong tin cũ gửi lại được; 11 tệp, mã tệp không có → 422;
      có tệp mà thiếu `media.upload` → 403.
- [ ] (Test trình duyệt) chọn 2 ảnh + 1 video → 3 ô có tiến trình rồi ảnh đại diện; dán một ảnh → ô thứ 4; chọn tệp PDF → câu
      báo đúng, không có ô; chọn 11 tệp → 10 ô và câu báo; Gửi khóa khi đang tải.
- [ ] (Test trình duyệt) bỏ một ô khi đang tải → yêu cầu bị hủy, không còn ô.

**Verification:** `uv run pytest tests/integration/chat/test_attachments.py tests/browser/test_chat_attach.py`, gate xanh.

**Dependencies:** Task 12

**Files:** `app/modules/chat/{service,routes}.py`, `app/modules/chat/templates/chat/_composer.html`,
`app/web/static/js/chat.js`, `app/web/static/css/app.css`, tests như trên

**Scope:** M

### Task 14: Lưới tệp trong bong bóng, tải về, trình chiếu theo hội thoại, "Đưa vào tin nhắn"

**Mô tả:**

- Bong bóng có tệp: lưới 1 / 2–4 / 5–10 theo giả định 7, dùng `media_thumb`; 1 tệp giữ tỷ lệ (theo `width`/`height`, cao tối
  đa 280 px).
- Route `GET /chat/{id}/media` (JSON `viewer_entry` mọi tệp của hội thoại, theo thứ tự thời gian rồi `position`).
- Bấm ô → `Media.openViewer({entries: "/chat/{id}/media", startId, actions})`; action "Đưa vào tin nhắn" (khi có
  `media.upload`) thêm ô đã tải xong vào ô nhập, không thêm trùng, tôn trọng giới hạn 10, đóng trình chiếu, focus ô chữ.
- Thiếu `media.view`: ô hiện "Không có quyền xem tệp".

**Acceptance criteria:**

- [ ] Render: 1, 3, 7 tệp ra đúng lớp lưới; video có thời lượng; `/chat/{id}/media` đúng thứ tự, gồm cả tin nhận; hội thoại của
      người khác → 404.
- [ ] (Test trình duyệt) bấm ảnh thứ hai → trình chiếu mở đúng tệp, lướt qua mọi tệp của hội thoại; nút Tải về khi rê chuột
      trên ô tải đúng tên gốc.
- [ ] (Test trình duyệt) "Đưa vào tin nhắn" trên video của tin cũ → ô nhập có video đó, không gọi tải lên; gửi kèm chữ → tin mới
      có đúng video đó.

**Verification:** `uv run pytest tests/integration/chat/test_media_grid.py tests/browser/test_chat_viewer.py`, gate xanh.

**Dependencies:** Task 13, Task 8

**Files:** `app/modules/chat/routes.py`, `app/modules/chat/templates/chat/_message.html`, `app/web/static/js/chat.js`,
`app/web/static/css/app.css`, tests như trên

**Scope:** M

### Checkpoint 4: chat có ảnh/video

- [ ] Gate xanh; image test Linux xanh.

---

## Phase 5: Hợp đồng gửi/nhận, dữ liệu mẫu, hoàn tất

### Task 15: Hợp đồng gửi/nhận, dòng "Gửi lỗi", lệnh demo

**Mô tả:**

- `register_outgoing_handler(handler) -> unregister`, `OutgoingMessage`; sau khi lưu tin gửi: có handler thì đặt `sending` và
  chạy các handler bằng `BackgroundTasks` (session riêng); lỗi → `failed` + `error`.
- `set_delivery(db, message_id, status, error=None, external_id=None)`; `add_incoming(...)` (chống trùng `external_id`, cập
  nhật đoạn tin cuối). Bong bóng `failed` hiện "Gửi lỗi: <lý do>".
- `app/tools/chat_demo.py --email <email>`: tạo "Hội thoại mẫu" (trùng thì "Hội thoại mẫu 2"...), khoảng 12 tin hai phía trải
  qua hai ngày để có mốc giờ, kèm ảnh và video mẫu lưu qua `store_file(source="demo")`.
- Tệp mẫu trong `app/tools/chat_demo_assets/`: 2–3 ảnh PNG/JPEG nhỏ và một video WebM + một MP4 ngắn (vài trăm KB), tự tạo
  (ảnh vẽ bằng code; video tạo một lần bằng ffmpeg trong container dùng xong bỏ, không mở cổng), ghi nguồn trong README của thư
  mục.

**Acceptance criteria:**

- [ ] Handler được gọi một lần sau khi tin đã commit, nhận đủ tệp; handler ném lỗi → `failed` kèm lý do, request gửi vẫn 200;
      không có handler → `saved`.
- [ ] `add_incoming` lần hai cùng `external_id` → `None`, không thêm tin; `set_delivery` đổi trạng thái và `external_id`.
- [ ] Lệnh demo chạy hai lần → hai hội thoại "Hội thoại mẫu", "Hội thoại mẫu 2" của đúng người, có tin nhận kèm ảnh và video;
      email không có → thoát mã khác 0 kèm câu báo.

**Verification:** `uv run pytest tests/integration/chat/test_contract.py tests/integration/chat/test_demo.py`, gate xanh.

**Dependencies:** Task 14

**Files:** `app/modules/chat/service.py`, `app/modules/chat/templates/chat/_message.html`, `app/tools/chat_demo.py`,
`app/tools/chat_demo_assets/*`, tests như trên

**Scope:** M

### Task 16: e2e, README, trạng thái tài liệu, lên bench

**Mô tả:**

- `e2e/test_chat.py` theo mục e2e của `SPEC-chat.md` (gồm phần kho media); tự dọn hội thoại e2e. Dùng video WebM.
- README: mục "Chat và kho media" (menu, quyền, lệnh demo, nơi lưu tệp, giới hạn: video lạ không có ảnh đại diện).
- Cập nhật `CAPABILITY-MAP.md` (bảng Tài liệu) và hai spec.
- Lên bench theo quy tắc: khóa bench, `git switch main` trong `D:\support-creatives`, `git merge --no-ff feat/chat` (xung đột
  thì dừng và hỏi), sửa `down_revision` nếu `main` đã có `0007`, dựng lại bench, chạy e2e hai lần, kiểm tay các mục Checkpoint
  5, báo bạn những gì cần xem, gỡ khóa.

**Acceptance criteria:**

- [ ] e2e mọi module xanh hai lần trên bench.
- [ ] Image test Linux xanh trên `feat/chat`.
- [ ] Kiểm tay ghi lại kết quả: MP4 trên 1 GB, HEIC, MOV từ iPhone, dán ảnh chụp màn hình trong Chrome thật.

**Verification:** `uv run pytest e2e` (hoặc `var/run_e2e.py` như ở worktree profiles), gate xanh.

**Dependencies:** Task 15

**Files:** `e2e/test_chat.py`, `README.md`, `CAPABILITY-MAP.md`, `SPEC-media.md`, `SPEC-chat.md`

**Scope:** M

### Checkpoint 5: xong

- [ ] Bạn đồng ý sau khi soát bench.
- [ ] Push `feat/media` và `feat/chat`, mở hai PR (đích `feat/profiles` và `feat/media`) khi bạn bảo.
