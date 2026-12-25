# Todo: sửa đổi D26–D31 (support-creatives)

Plan: `tasks/d26-d31-plan.md`. Spec: `SPEC-amend-d26-d31.md` (đã duyệt 2026-12-25). Worktree `sablefish`, nhánh `vu-diep/remove-description-fix-user`.

Lệnh dùng chung:

- **Gate** (trước mỗi commit): `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov`
  (gồm cả `tests/browser`, Chromium đã cài trên máy)
- **Test trình duyệt riêng:** `uv run pytest tests/browser -m browser`
- **Test Linux:** `docker build --target test -t support-creatives:test-d26 . && docker run --rm --shm-size=1g --network none support-creatives:test-d26`
  (không cổng công khai)
- **Commit:** mỗi task một commit, gate xanh trước; tick ô trong plan và todo cùng commit.

Mỗi task: viết test hỏng trước, làm cho xanh, rồi commit.

---

## Phase 1: D26 — bỏ mô tả dưới tiêu đề

### Task 1: Macro `page_header`/`empty_row` bỏ tham số mô tả, sửa mọi chỗ gọi

**Mô tả:** `page_header(title)` bỏ `sub`; `empty_row(colspan, text)` bỏ `hint`. Sửa mọi template gọi hai macro này trong cùng commit:
đầu trang Nhóm quyền, Profile, XPath, `/_ui`, Kho media (`stats.label` tạm bỏ ở đây, Task 2 đưa sang hàng lọc); bảng trống của
Tài khoản, Proxy, Gmail, Profile, XPath, bảng mẫu ở `/_ui`. Xóa CSS `.pg-h .sub`. Đây là sửa máy móc nhiều file (khoảng 13
template, mỗi file một dòng), không tách được vì đổi macro làm mọi chỗ gọi cũ lỗi ngay.

**Acceptance criteria:**

- [ ] Đầu trang `/roles`, `/profiles`, `/xpaths`, `/_ui` chỉ có tiêu đề (và nút); không còn `p.sub` trong `.pg-h` ở trang nào.
- [ ] Bảng trống của Tài khoản, Proxy, Gmail, Profile, XPath chỉ còn dòng chính, không còn dòng gợi ý.
- [ ] Gọi `page_header("X", "y")` hay `empty_row(1, "a", "b")` thì lỗi render (test macro).

**Verification:** test mới `tests/integration/test_no_descriptions.py` (đầu trang, bảng trống; dùng `client` admin); gate xanh.

**Files:** `app/web/templates/_macros.html`, `app/web/templates/ui_kit.html`, `app/modules/identity/templates/identity/{roles,_users_table}.html`,
`app/modules/{profiles,xpaths,proxies,gmail_accounts}/templates/**/{*.html}` (trang và `_table.html`), `app/modules/media/templates/media/media.html`,
`app/web/static/css/app.css`, test mới.

**Phụ thuộc:** không.

---

### Task 2: Bỏ mô tả ở đăng nhập, trang lỗi, trang chủ, chat, đầu khối; số liệu kho sang hàng lọc

**Mô tả:** Bỏ các câu còn lại ở bảng "Bỏ" của D26: câu dưới "Đăng nhập"; câu xám ở trang 403, 404, 500; câu sau "Chọn một mục ở menu
bên trái." ở trang chủ; câu dưới "Chưa có hội thoại nào" ở chat; dòng gợi ý ở hai khung trống của kho (`_grid.html`); câu mở đầu
panel Lịch sử XPath; câu dưới tiêu đề khối Fingerprint. Bỏ dòng nhắc "Kho dùng chung…" và CSS `.media-note`; đưa `stats.label`
vào hàng lọc của `/media`, bên phải.

**Acceptance criteria:**

- [ ] Không trang nào trong các trang trên còn câu bị bỏ; tiêu đề, nút và dòng chính vẫn còn.
- [ ] `/media` có "N tệp · X GB" trong `form.filters`, không còn dưới tiêu đề.
- [ ] Dữ liệu nhóm K1 vẫn hiện: email dưới tên người dùng, mô tả XPath dưới mã, mô tả nhóm quyền dưới tên nhóm.

**Verification:** thêm vào `tests/integration/test_no_descriptions.py` (đăng nhập dùng `anon_client`; 403 bằng `client_with()`;
404, 500 theo test lỗi có sẵn); sửa `tests/integration/media/test_page.py` (dòng 36–37, 93); gate xanh.

**Files:** `app/modules/identity/templates/identity/login.html`, `app/web/templates/{home.html,errors/403.html,errors/404.html,errors/500.html}`,
`app/modules/chat/templates/chat/chat.html`, `app/modules/media/templates/media/{media,_grid}.html`,
`app/modules/xpaths/templates/xpaths/_history.html`, `app/modules/profiles/templates/profiles/_fingerprint.html`, `app/web/static/css/app.css`, test.

**Phụ thuộc:** Task 1.

---

### Checkpoint 1: D26

- [ ] Gate xanh, coverage ≥ 80%
- [ ] Mọi câu ở bảng "Bỏ" của spec có test chứng minh vắng mặt

---

## Phase 2: D27 — nhóm Thành viên chỉ có Chat và Kho media

### Task 3: Migration dữ liệu `0010_member_chat_media`

**Mô tả:** Revision `"0010"`, `down_revision = "0009"`, chỉ SQL dữ liệu, không đổi bảng. `upgrade`: với nhóm `member`, xóa dòng
`role_permissions` có `permission_key` ngoài `KEEP = ("chat.use", "media.view", "media.upload", "media.manage")`
(`media.manage` là quyền mới của Task 7; chưa có dòng `permissions` thì không thêm); thêm dòng cho khóa trong `KEEP`
đã có ở `permissions` mà `member` chưa có. `downgrade`: thêm lại cho `member` 8 khóa `proxies.view`, `proxies.manage`,
`gmail.view`, `gmail.manage`, `gmail.reveal`, `profiles.view`, `profiles.manage`, `browser.run` (khóa nào đã có ở `permissions`).
Không có nhóm `member` thì không làm gì.

**Acceptance criteria:**

- [ ] Database ở `0009` có `member` mang 11 quyền cũ cộng `xpaths.view` tick tay, một nhóm tự tạo mang `proxies.view` → `upgrade`
  → `member` có đúng `chat.use`, `media.view`, `media.upload`; nhóm tự tạo giữ `proxies.view`.
- [ ] `member` thiếu `media.upload` trước `upgrade` → có sau `upgrade`.
- [ ] `downgrade` về `0009` → `member` có lại 8 quyền cũ; `upgrade` lần nữa chạy sạch. Database rỗng: `upgrade` không lỗi.

**Verification:** `uv run pytest tests/integration/test_migrations.py -q` (theo mẫu `test_0007_...` có sẵn: `upgrade(url, "0009")`,
chèn dữ liệu bằng SQL, `upgrade(url)`); `test_models_match_migrations` vẫn xanh; gate xanh.

**Files:** `migrations/versions/0010_member_chat_media.py`, `tests/integration/test_migrations.py`.

**Phụ thuộc:** không.

---

### Task 4: Bỏ `default_roles` của 8 quyền; Thành viên chỉ thấy Chat, Kho media; sửa test cũ

**Mô tả:** Bỏ `default_roles=("member",)` ở `proxies/permissions.py`, `gmail_accounts/permissions.py`, `profiles/permissions.py`,
`browser_runtime/permissions.py` (sửa docstring đầu file theo D27). Test HTTP cho tài khoản Thành viên trên database mới. Sửa các
test đang dựa vào quyền mặc định cũ:

- đổi kỳ vọng: `proxies/test_models.py::test_member_gets_both_proxy_permissions_by_default`,
  `gmail_accounts/test_models.py::test_member_gets_all_three_gmail_permissions_by_default`,
  `profiles/test_models.py::test_members_may_view_and_manage_profiles_by_default`,
  `browser_runtime/test_service.py::test_the_member_group_has_browser_run`;
- chuyển sang `client_with(...)`: `proxies/test_list.py::test_members_see_proxies_but_people_without_permissions_do_not`,
  `profiles/test_list.py::test_a_member_gets_the_page_by_default`;
- `tests/browser/test_smoke.py`: Thành viên thấy "Chat" và "Kho media", không thấy "Proxy".

Rà thêm bằng `uv run pytest` sau khi đổi: test nào đỏ vì Thành viên mất quyền thì sửa theo một trong hai cách trên, không xóa.

**Acceptance criteria:**

- [ ] Database mới: `member` có đúng `chat.use`, `media.view`, `media.upload`.
- [ ] Thành viên: `/chat`, `/media`, `/account` → 200; `/proxies`, `/gmail`, `/profiles`, `POST /browser/{id}/open` → 403; menu chỉ có
  "Chat" và "Kho media".
- [ ] Admin tick lại `proxies.view` cho `member` rồi tạo app mới trên cùng database (giả lập khởi động lại) → vẫn còn.

**Verification:** test mới `tests/integration/identity/test_member_defaults.py`; gate xanh (cả `tests/browser`).

**Files:** 4 file `permissions.py`, test mới, các test ở danh sách trên.

**Phụ thuộc:** Task 3 (để thứ tự commit khớp với migration; về code thì độc lập).

---

### Checkpoint 2: D27

- [ ] Gate xanh
- [ ] Trên bản sao database dev: `uv run alembic upgrade head`, `uv run alembic downgrade 0009`, `uv run alembic upgrade head` chạy sạch

---

## Phase 3: D28 — xóa hội thoại

### Task 5: `delete_conversation` và `POST /chat/{id}/delete`

**Mô tả:** `service.delete_conversation(db, user_id, conversation_id) -> str` (theo Code Style của spec, đi qua
`owned_conversation`). Route `POST /chat/{conversation_id}/delete` (form, trường ẩn `current` không bắt buộc), cần `chat.use` và
CSRF: xóa xong trả `redirect_with_toast` 303 "Đã xóa hội thoại “<tên>”" về `/chat/{current}` khi `current` khác hội thoại vừa xóa
và vẫn là của người đó, không thì về `/chat`.

**Acceptance criteria:**

- [ ] Xóa hội thoại của mình có 3 tin, 2 tin kèm tệp → 303; hội thoại, tin, `chat_message_media` của nó không còn; `media_items` và tệp
  trên volume còn nguyên; hội thoại khác không đổi.
- [ ] Hội thoại của người khác hoặc không có → 404; không có `chat.use` → 403; thiếu CSRF → 403.
- [ ] Sau khi xóa: tạo hội thoại cùng tên được; `GET /chat/{id}/messages?after=0` và `POST /chat/{id}/messages` → 404;
  `set_delivery` với tin đã xóa → `ChatNotFoundError`; đích chuyển hướng đúng theo `current`.

**Verification:** `uv run pytest tests/integration/chat/test_delete.py -q`; gate xanh.

**Files:** `app/modules/chat/service.py`, `app/modules/chat/routes.py`, `tests/integration/chat/test_delete.py`.

**Phụ thuộc:** không.

---

### Task 6: Nút xóa ở đầu khung và ở cột hội thoại; tab khác gặp hội thoại đã xóa

**Mô tả:**

- `_header.html`: form xóa với nút thùng rác (`icon_button` kiểu, `trash-2`, nhãn "Xóa hội thoại") cạnh nút bút; `data-confirm`
  đúng câu của spec, `data-confirm-ok="Xóa"`.
- `_sidebar.html`: mỗi dòng thành `<div class="chat-item">` chứa `<a>` (giữ `data-conversation-id`, `aria-current`) và form xóa với
  `current` = hội thoại đang mở; nút hiện khi rê chuột hoặc focus trong dòng.
- `chat.js`: hỏi tin mới nhận 404 → ngừng hỏi, dòng thông báo của ô nhập hiện "Hội thoại này đã bị xóa." kèm liên kết `/chat`;
  gửi nhận 404 → cùng câu, giữ chữ đã gõ.
- `app.css`: vị trí nút trong dòng, trạng thái rê chuột.

**Acceptance criteria:**

- [ ] Bấm thùng rác ở đầu khung → hộp xác nhận đúng câu; "Hủy" → không xóa; "Xóa" → về hội thoại mới nhất còn lại, có thông báo
  nhanh, hội thoại biến mất khỏi cột. Xóa hội thoại cuối cùng → khung "Chưa có hội thoại nào".
- [ ] Rê chuột lên một dòng khác ở cột → nút thùng rác hiện; xóa → ở nguyên hội thoại đang mở, cột cập nhật.
- [ ] Hai tab cùng hội thoại: xóa ở tab 1 → tab 2 trong vòng một lần hỏi tin mới hiện "Hội thoại này đã bị xóa."

**Verification:** `uv run pytest tests/browser/test_chat_delete.py -m browser`; test render `tests/integration/chat/test_page.py` (có
form xóa, `<a>` vẫn mang `data-conversation-id`); gate xanh.

**Files:** `app/modules/chat/templates/chat/{_header,_sidebar}.html`, `app/web/static/js/chat.js`, `app/web/static/css/app.css`,
`tests/browser/test_chat_delete.py`, `tests/integration/chat/test_page.py`.

**Phụ thuộc:** Task 5.

---

### Checkpoint 3: D28

- [ ] Gate xanh, kể cả `tests/browser`

---

## Phase 4: D30–D31 — loại, nguồn, tên tệp trong kho

### Task 7: Migration `0011`, cột `name`, quyền `media.manage`, đổi tên tệp ở server (D31)

**Mô tả:**

- `migrations/versions/0011_media_types.py` (`down_revision = "0010"`): bảng `media_types`; `media_items` thêm `name` (thêm với
  `server_default=""`, `UPDATE ... SET name = original_name`, bỏ `server_default`) và `type_id` (FK `SET NULL`); chỉ mục
  (`type_id`, `created_at`), (`source`, `created_at`). `downgrade` bỏ hết.
- `models.py`: `MediaType`; `MediaItem.name`, `MediaItem.type_id` (+ relationship đọc tên loại). `permissions.py`: `media.manage`
  ("Đổi tên tệp, gắn loại cho tệp, thêm/sửa/xóa loại", `default_roles=("member",)`).
- `naming.py` mới (logic thuần): `split_name(name, format)`, `clean_base(raw)` (1–200 ký tự, bỏ ký tự điều khiển, `/`, `\`),
  `rename_value(item, raw_base)`.
- `service.py`: `_commit` đặt `name = original_name` cho tệp mới; `name_key = search_key(name)`; `viewer_entry` thêm `name` (từ
  `name`), `base_name`, `extension`, `original_name`; `rename_item(db, item, raw_base) -> MediaItem` (tên sai → `MediaNameError`
  kèm câu báo). Route `download` dùng `name`.
- `routes.py`: `POST /media/{id}/name` (form `name`, cần `media.manage`, CSRF) → JSON `viewer_entry`; sai → 422 `{"error": ...}`.

**Acceptance criteria:**

- [ ] Database ở `0010` có 2 tệp → `upgrade` → `name` = `original_name`, `type_id` trống; `downgrade 0010` rồi `upgrade` sạch;
  `test_models_match_migrations` xanh.
- [ ] Đổi tên "IMG_1234" (tệp `IMG_1234.jpg`) thành " Áo beige mặt trước " → `name` = "Áo beige mặt trước.jpg", `original_name`
  không đổi; tìm "ao beige" ra tệp; `download` có `filename*` theo tên mới; tải lên lại tệp trùng không đổi `name`.
- [ ] Tên rỗng → 422 "Tên tệp không được trống"; quá 200 ký tự → 422; `/` và ký tự điều khiển bị bỏ; không có `media.manage` → 403;
  thiếu CSRF → 403. Database mới: `member` có thêm `media.manage` (sửa `test_member_defaults.py` của Task 4 thành 4 quyền).

**Verification:** `uv run pytest tests/unit/media/test_naming.py tests/integration/media/test_rename.py tests/integration/test_migrations.py -q`;
`grep -rn original_name app` chỉ còn ở model, migration, `_commit`, `viewer_entry`; gate xanh.

**Files:** `migrations/versions/0011_media_types.py`, `app/modules/media/{models,permissions,naming,service,routes}.py`, test unit,
test integration, `tests/integration/test_migrations.py`, `tests/integration/identity/test_member_defaults.py`.

**Phụ thuộc:** Task 3 (migration nối sau `0010`), Task 4.

---

### Task 8: Loại ở server: danh sách loại, gắn loại, lọc theo loại và nguồn, tải lên có loại (D30)

**Mô tả:**

- `naming.py`: `normalize_type_name(raw)` (1–50 ký tự sau khi bỏ khoảng trắng hai đầu), `type_key(name)` (chữ thường).
- `service.py`: `list_types(db) -> list[(MediaType, count)]` theo tên A→Z; `create_type`, `rename_type` (trùng →
  `DuplicateTypeError` "Đã có loại tên này"; bắt `IntegrityError` khi hai request chạy cùng lúc), `delete_type` (tệp về
  `type_id = NULL` nhờ FK); `set_item_type(db, item, type_id | None)`; `MediaFilter` thêm `type`, `source`; `viewer_entry` thêm
  `type_id`, `type_name`, `source`, `source_label`; `store_upload(..., type_id=None)` gắn khi tệp mới hoặc tệp đã có mà chưa có loại.
- `routes.py`: `GET /media/types` (JSON, `media.view`); `POST /media/types`, `POST /media/types/{id}`, `POST /media/types/{id}/delete`
  (JSON cho JS; panel HTML ở Task 9), `POST /media/{id}/type` (`media.manage`); `GET /media` và `/media/entries` nhận `type`, `source`;
  `POST /media/uploads` đọc `X-Media-Type` (bỏ qua khi không có `media.manage` hoặc loại không có).

**Acceptance criteria:**

- [ ] Tạo "Mẫu áo"; tạo " mẫu ÁO " → 422 "Đã có loại tên này"; đổi tên, xóa; xóa loại → tệp thành Chưa phân loại, tệp còn nguyên;
  `GET /media/types` có số tệp đúng.
- [ ] Gắn, bỏ loại một tệp; loại không có → 422; lọc `type=<id>`, `type=none`, `source=paste`, kết hợp `kind` và `q`: `/media` và
  `/media/entries` cùng tập và cùng thứ tự; giá trị lọc lạ bị bỏ qua.
- [ ] `X-Media-Type` gắn cho tệp mới và tệp cũ chưa có loại, không đổi loại của tệp cũ đã có loại; người không có `media.manage` gửi
  header → tải lên vẫn 201, không gắn loại. Mọi route sửa: không có `media.manage` → 403, thiếu CSRF → 403.

**Verification:** `uv run pytest tests/unit/media/test_naming.py tests/integration/media/test_types.py -q`; gate xanh.

**Files:** `app/modules/media/{naming,service,routes}.py`, `tests/unit/media/test_naming.py`, `tests/integration/media/test_types.py`.

**Phụ thuộc:** Task 7.

---

### Task 9: Trang `/media`: tên dưới ô, chip loại, ô lọc Loại và Nguồn, panel "Loại"

**Mô tả:**

- `media/_macros.html` `media_thumb`: tên luôn hiện dưới ô khi `caption` (CSS), `title` có tên và dung lượng; chip `entry.type_name`
  ở góc trên trái.
- `media.html`: hai ô chọn `type` (Tất cả loại / Chưa phân loại / từng loại) và `source` (Tất cả nguồn / Tải lên / Dán / Nhận về /
  Mẫu) trong `form.filters`, HTMX như bộ lọc hiện có; nút "Loại" ở đầu trang (cần `media.manage`) mở panel.
- `media/_types_panel.html` + route `GET /media/types/panel` và nhánh HTML của các route tạo/đổi tên/xóa loại (HTMX trả lại panel):
  ô "Thêm loại", mỗi dòng tên, số tệp, đổi tên tại chỗ, xóa với `hx-confirm` đúng câu của spec, `data-confirm-ok="Xóa"`; sửa xong
  `HX-Trigger` để lưới và ô chọn Loại trên trang tải lại.
- `app.css`: chip loại, tên dưới ô, ô chọn trong hàng lọc.

**Acceptance criteria:**

- [ ] Lưới `/media` hiện tên dưới mọi ô (cắt "…" khi dài) và chip loại ở ô có loại; lọc Loại và Nguồn đổi lưới và giữ trong địa chỉ
  trang, phân trang giữ bộ lọc.
- [ ] Panel "Loại": thêm, đổi tên (trùng báo dưới ô), xóa có hộp xác nhận; sau mỗi việc ô chọn Loại trên trang cập nhật.
- [ ] Không có `media.manage` → không có nút "Loại"; vẫn lọc được theo loại và nguồn.

**Verification:** `uv run pytest tests/integration/media/test_page.py tests/integration/media/test_thumb_macro.py -q`;
`uv run pytest tests/browser/test_media_types.py -m browser`; gate xanh.

**Files:** `app/modules/media/templates/media/{_macros,media,_types_panel}.html`, `app/modules/media/routes.py`,
`app/web/static/css/app.css`, test integration, `tests/browser/test_media_types.py`.

**Phụ thuộc:** Task 8.

---

### Task 10: Trình chiếu: đổi tên tại chỗ, ô chọn loại, "+ Loại mới…", "Tên lúc tải lên"

**Mô tả:**

- `media/_viewer.html`: tên ở thanh trên thành nút sửa được (bút) khi trang cho phép; ô chọn "Loại"; template ô sửa tên với đuôi
  cố định và dòng lỗi.
- `media.js`: trang có `data-media-manage` (đặt ở `base.html` khi `can("media.manage")`, hoặc trên template trình chiếu) thì trình
  chiếu bật sửa. Đổi tên: Enter → `POST /media/{id}/name`, Esc hủy, 422 hiện lỗi dưới ô và giữ chữ; ô chọn loại: lấy
  `GET /media/types` một lần mỗi trang, đổi → `POST /media/{id}/type`; "+ Loại mới…" hỏi tên (ô nhỏ), `POST /media/types`, gắn
  luôn; thông báo nhanh đúng câu của spec; cập nhật `viewer.entries[index]` và ô cùng `data-media-id` trên trang (tên, chip).
  `metaLine` thêm "Tên lúc tải lên: …" khi `original_name` khác `name`. Không có quyền: tên và loại hiện dạng chữ.
- `app.css`: ô sửa tên, ô chọn loại trong thanh trên của trình chiếu.

**Acceptance criteria:**

- [ ] Ở `/media`: đổi tên trong trình chiếu → thanh trên và ô dưới lưới đổi theo; tải về có tên mới; rỗng báo "Tên tệp không được
  trống"; Esc hủy; dòng thông tin có "Tên lúc tải lên: …".
- [ ] Ở `/media` và trong trình chiếu của chat: gắn loại bằng ô chọn; "+ Loại mới…" tạo và gắn luôn; ô trên trang có chip mới.
- [ ] Người không có `media.manage`: không có nút bút, không có ô chọn; test trình chiếu chat có sẵn (`test_chat_viewer.py`,
  `test_viewer.py`) vẫn xanh.

**Verification:** `uv run pytest tests/browser/test_viewer_manage.py tests/browser/test_chat_viewer.py tests/browser/test_viewer.py -m browser`;
gate xanh.

**Files:** `app/modules/media/templates/media/_viewer.html`, `app/web/static/js/media.js`, `app/web/templates/base.html` (thuộc tính
quyền), `app/web/static/css/app.css`, `tests/browser/test_viewer_manage.py`.

**Phụ thuộc:** Task 8 (route), Task 9 (ô có tên và chip để cập nhật).

---

### Checkpoint 4: D30–D31

- [ ] Gate xanh, kể cả `tests/browser`
- [ ] Trên bản sao database dev có tệp: `upgrade head` → `downgrade 0010` → `upgrade head` chạy sạch

---

## Phase 5: D29 — modal thêm ảnh/video

### Task 11: `GET /media/picker` và chế độ `pick` của `media_thumb`

**Mô tả:** Route `GET /media/picker?kind=&type=&source=&q=&page=` (cần `media.view`) dùng `service.list_media` (60 ô, cùng bộ lọc
và thứ tự với `/media`), trả `media/_picker_page.html`: các ô `media_thumb(entry, fill=can("media.upload"), caption=True,
pick=True)`, header `X-Has-More: 1|0`. Trang vượt quá số trang → trả rỗng, `X-Has-More: 0` (không lùi về trang cuối như `paginate`
đang làm). Macro thêm `pick`: ô là `<button class="mt-pick" data-media-pick>` mang `data-entry` (JSON `viewer_entry`, escape thuộc
tính), có tên dưới ô và chip loại, không có nút mở trình chiếu, không có nút tải về.

**Acceptance criteria:**

- [ ] Lọc kiểu, loại, nguồn, tìm không dấu; trang 1 có 60 ô và `X-Has-More: 1` khi có 61 tệp; trang 2 có 1 ô và `X-Has-More: 0`;
  trang 3 rỗng.
- [ ] Thứ tự ô trùng thứ tự của `/media` với cùng bộ lọc; `data-entry` đọc ra đúng `viewer_entry` (có `name`, `type_name`).
- [ ] Không có `media.view` → 403. Ô chế độ `pick` không có `data-media-open` và không có liên kết tải về.

**Verification:** `uv run pytest tests/integration/media/test_picker.py tests/integration/media/test_thumb_macro.py -q`; gate xanh.

**Files:** `app/modules/media/routes.py`, `app/modules/media/templates/media/{_macros,_picker_page}.html`,
`tests/integration/media/test_picker.py`, `tests/integration/media/test_thumb_macro.py`.

**Phụ thuộc:** Task 8, Task 9.

---

### Task 12: Modal, phần kho: mở từ "+", lọc, cuộn tải thêm, chọn, giới hạn 10, "Đưa vào tin nhắn"

**Mô tả:**

- `media/_picker.html`: `<template id="media-picker-template">` với `<dialog>`: đầu (tiêu đề "Thêm ảnh, video", X), khu tải lên
  (khung tĩnh ở task này, Task 13 gắn việc), phần kho (nhóm nút Tất cả/Ảnh/Video, ô chọn Loại và Nguồn, ô tìm, lưới, phần tử canh),
  chân ("Đã chọn N", "Hủy", "Đưa vào tin nhắn").
- `media.js`: `Media.openPicker({ max, exclude, canBrowse, canManage, onPick })`: lấy `GET /media/types` cho ô chọn Loại; tải trang 1,
  tìm trễ 300 ms, đổi lọc tải lại trang 1, cuộn tới cuối tải trang sau (cờ chống gọi trùng), `fillMissing` sau khi chèn; giữ bộ lọc
  giữa các lần mở trong cùng trang; bấm ô chọn/bỏ chọn với số thứ tự; ô trong `exclude` mờ, nhãn "Đã có trong tin"; quá `max` → báo
  "Mỗi tin tối đa 10 tệp"; trống: "Kho chưa có tệp nào." / "Không có tệp nào khớp."; "Đưa vào tin nhắn" gọi `onPick([{ entry }...])`
  theo thứ tự chọn rồi đóng; Esc, X, "Hủy" đóng không gọi `onPick`.
- `_composer.html`: nút "+" đổi nhãn "Thêm ảnh, video" và mở modal; `data-can-browse` khi có `media.view`, `data-can-manage` khi có
  `media.manage`. `chat.html` include `media/_picker.html`. **Tạm thời** giữ `<input data-composer-input>` ẩn trong ô nhập: nút
  "Chọn từ máy" của modal ở task này gọi nó (tệp vào thẳng ô nhập như cũ, modal đóng), để chọn tệp từ máy không bị mất giữa Task 12
  và Task 13.
- `chat.js`: "+" gọi `openPicker` với `max = 10 − số tệp trong ô nhập`, `exclude` = id các tệp đã xong trong ô nhập; `onPick` →
  `addEntry` từng tệp, focus ô chữ. Dán vào ô chữ và kéo thả vào khung chat giữ nguyên.
- `app.css`: modal, khu tải lên, lưới chọn, ô đã chọn (viền màu nhấn, số thứ tự), ô mờ.

**Acceptance criteria:**

- [ ] Bấm "+" mở modal (không mở hộp chọn tệp của máy); lọc Video, lọc một loại, tìm theo tên, cuộn tải thêm chạy; ô có tên và chip;
  chọn 2 tệp → "Đưa vào tin nhắn" → ô nhập có 2 tệp đã xong đúng thứ tự, không có request `POST /media/uploads`; gửi → tin có
  đúng 2 tệp.
- [ ] Ô nhập đã có 9 tệp → chỉ chọn được 1, chọn thêm thấy "Mỗi tin tối đa 10 tệp"; tệp đã có trong ô nhập hiện "Đã có trong tin".
- [ ] "Hủy"/Esc → ô nhập không đổi; mở lại thấy bộ lọc lần trước. Dán ảnh vào ô chữ và kéo thả vào khung chat vẫn đính kèm thẳng.

**Verification:** `uv run pytest tests/browser/test_chat_picker.py -m browser` (đếm request bằng `page.on("request")`);
`tests/browser/test_chat_attach.py` vẫn xanh không cần sửa (còn input tạm); gate xanh.

**Files:** `app/modules/media/templates/media/_picker.html`, `app/web/static/js/media.js`, `app/web/static/js/chat.js`,
`app/modules/chat/templates/chat/{chat,_composer}.html`, `app/web/static/css/app.css`, `tests/browser/test_chat_picker.py`.

**Phụ thuộc:** Task 11.

---

### Task 13: Modal, khu tải lên: chọn từ máy, dán, kéo thả, gắn loại, ghim đầu lưới, chuyển tệp đang tải, hủy

**Mô tả:**

- `media.js` `upload`: thêm `typeId` (header `X-Media-Type`), `job.progress` và `job.onProgress(fn)` (nhiều người nghe), giữ tham
  số `onProgress` cũ.
- Khu tải lên trong modal: nút "Chọn từ máy" (`<input type=file accept="image/*,video/*" multiple>`), dán khi modal mở, kéo thả vào
  bất kỳ đâu trong modal (khu sáng viền "Thả ảnh hoặc video vào đây"); tệp không phải ảnh/video → "Chỉ nhận ảnh và video: <tên>";
  ô chọn "Gắn loại cho tệp tải lên" (khi `canManage`, có "+ Loại mới…"), loại đang chọn lúc bắt đầu tải được gửi kèm tệp đó.
- Mỗi tệp nhận được: `Media.upload` ngay, ô ghim ở đầu lưới, chọn sẵn, ảnh xem trước từ máy, thanh tiến trình; xong thì cập nhật ô
  theo `entry` (`refreshTile`, tên, chip); `existed` và ô của tệp đó đang có trong lưới → bỏ ô ghim, chọn ô sẵn có ở đúng vị trí thứ
  tự; lỗi → viền đỏ kèm lý do, bỏ chọn, không chọn lại được; bỏ chọn khi đang tải → `abort`; quá chỗ còn lại → nhận đủ số chỗ, báo
  "Mỗi tin tối đa 10 tệp". Trang server trả bỏ qua id đã ghim. `canBrowse=false` → chỉ có khu tải lên.
- "Đưa vào tin nhắn": pick đang tải → `onPick` nhận `{ file, job }`; `chat.js` thêm `addUpload(file, job, objectUrl)` tạo ô ở trạng
  thái đang tải, nghe `job.onProgress`, dùng `markDone`/`markError`; nút Gửi khóa "Đang tải N tệp…" tới khi xong.
- "Hủy"/Esc/X: `abort` mọi tệp đang tải của modal.
- Bỏ `<input data-composer-input>` tạm của Task 12 khỏi `_composer.html` và phần gắn nó trong `chat.js`; sửa
  `tests/browser/test_chat_attach.py` (4 chỗ `set_input_files` trên `[data-composer-input]`) sang input "Chọn từ máy" của modal rồi
  "Đưa vào tin nhắn", hoặc sang dán/kéo thả khi bài test đang kiểm ô nhập.

**Acceptance criteria:**

- [ ] "Chọn từ máy" 1 ảnh, dán 1 ảnh, kéo thả 1 video → 3 ô ở đầu lưới, đã chọn, có tiến trình; tệp PDF bị báo đúng câu; tải lại một
  tệp đã có trong kho → không thêm ô, ô sẵn có được chọn. Chọn "Gắn loại cho tệp tải lên: Mẫu áo" rồi thả 1 ảnh mới → ảnh có loại
  "Mẫu áo" và chip trên ô.
- [ ] Chọn 1 tệp kho, rồi thả 1 tệp lớn (bóp băng thông bằng `page.route`) → "Đưa vào tin nhắn" ngay khi đang tải → ô nhập có 2 tệp
  đúng thứ tự, tệp lớn tiếp tục tiến trình, Gửi khóa tới khi xong; gửi → tin có 2 tệp.
- [ ] Bỏ chọn tệp đang tải → request tải lên bị hủy; "Hủy" khi còn tệp đang tải → request bị hủy, ô nhập không đổi. Người có
  `media.upload` mà không có `media.view` → modal chỉ có khu tải lên, không gọi `/media/picker`.

**Verification:** thêm vào `tests/browser/test_chat_picker.py` (hoặc `test_chat_picker_upload.py`); gate xanh; image test Linux xanh.

**Files:** `app/web/static/js/media.js`, `app/web/static/js/chat.js`, `app/modules/media/templates/media/_picker.html`,
`app/modules/chat/templates/chat/_composer.html`, `app/web/static/css/app.css`, `tests/browser/test_chat_picker.py`,
`tests/browser/test_chat_attach.py`. (7 file; phần CSS và template nhỏ, phần chính là `media.js`/`chat.js`.)

**Phụ thuộc:** Task 12.

---

### Checkpoint 5: D29

- [ ] Gate xanh, kể cả `tests/browser`, coverage ≥ 80%
- [ ] Image test Linux xanh

---

## Phase 6: Hoàn tất

### Task 14: Tài liệu và e2e

**Mô tả:**

- Spec module: dòng "(D2x)" trỏ về `SPEC-amend-d26-d31.md` ở `SPEC-identity.md` (D27), `SPEC-proxies.md`, `SPEC-gmail-accounts.md`,
  `SPEC-profiles.md`, `SPEC-browser-runtime.md` (D27: bảng quyền "Mặc định"), `SPEC-chat.md` (D28 bỏ "xóa hội thoại" khỏi ngoài
  phạm vi và "Hỏi trước"; D29 giả định 5; ghi chú e2e ở lại bench), `SPEC-media.md` (D26 dòng nhắc dưới tiêu đề; D29 modal; D30
  loại, nguồn, quyền `media.manage`; D31 cột `name`, tải về theo tên mới, `viewer_entry`).
- `README.md`: các dòng "nhóm Thành viên có ... theo mặc định" (dòng 42, 93, 108, 208), phần chat (xóa hội thoại, modal), phần kho
  (loại, nguồn, đổi tên).
- e2e: `e2e/test_identity.py` (đăng nhập lần đầu của Thành viên về `/` chứ không phải `/profiles`; Thành viên thấy đúng "Chat" và
  "Kho media"), `e2e/test_core_shell.py` (chú thích dòng 25), `e2e/test_chat.py` (gửi tin kèm tệp chọn trong modal; xóa hội thoại
  `e2e-<mã>` ở cuối mỗi test), e2e cho kho: tạo loại `e2e-<mã>`, gắn cho một tệp, lọc theo loại, đổi tên tệp rồi trả tên cũ, xóa
  loại.

**Acceptance criteria:**

- [ ] Không spec module nào còn ghi Thành viên mặc định có quyền Proxy/Gmail/Profile/Trình duyệt mà không kèm "(D27)"; `SPEC-media.md`
  ghi đủ D30, D31.
- [ ] e2e đã sửa chạy được trên bench (kiểm ở Task 15), `uv run ruff check e2e` xanh; e2e trả kho về như trước (tên, loại).

**Verification:** gate xanh; `uv run pytest e2e --collect-only -q` không lỗi.

**Files:** các `SPEC-*.md` trên, `README.md`, `e2e/test_identity.py`, `e2e/test_core_shell.py`, `e2e/test_chat.py`, `e2e/test_media.py` (mới).

**Phụ thuộc:** Task 1–13.

---

### Task 15: Soát trên bench

**Mô tả:** Theo quy tắc một bench:

1. `mkdir ~/.claude/bench-locks/support-creatives`, ghi `owner` (`D26-D31 sablefish <giờ>`). Thư mục đã có → chờ hoặc hỏi người
   dùng; khóa cũ hơn 2 giờ → hỏi trước khi gỡ.
2. Trong `D:\support-creatives`: `git switch main`, `git merge --no-ff vu-diep/remove-description-fix-user`. Xung đột → dừng, hỏi.
3. `docker compose up -d --build` (dựng lại image vì code nằm trong image; `entrypoint.sh` chạy migration `0010`, `0011`), chờ
   healthcheck.
4. `SC_BASE_URL=http://localhost:8000 uv run pytest e2e` từ bench; đỏ thì sửa ở nhánh trong worktree, gate, merge lại.
5. Gỡ thư mục khóa. Báo người dùng chỗ cần xem trên http://localhost:8000 và việc Thành viên trên bench đã mất quyền
   Proxy/Gmail/Profile/Trình duyệt.

**Acceptance criteria:**

- [ ] e2e xanh trên bench; Success Criteria 1–7 của spec kiểm tay được trên bench.
- [ ] Khóa bench đã gỡ; người dùng nhận được danh sách chỗ cần xem.

**Verification:** kết quả e2e; ảnh chụp hoặc mô tả từng tiêu chí.

**Phụ thuộc:** Task 14.

---

### Checkpoint 6: xong

- [ ] Mọi Success Criteria của spec đạt
- [ ] Người dùng đã xem bench
- [ ] Hỏi người dùng trước khi push nhánh và mở PR vào `origin/main`
