# Implementation Plan: sửa đổi D26–D31 (support-creatives)

Spec: `SPEC-amend-d26-d31.md` (D26–D31 đã duyệt 2026-12-25). Bản đồ: `CAPABILITY-MAP.md` (D26–D31). Chi tiết
từng task: `tasks/d26-d31-todo.md`. Trạng thái: **đã duyệt** ngày 2026-12-25 (câu hỏi trang chủ: giữ như spec). Spec đổi thì sửa plan trước khi làm.

Plan nằm ở file riêng (không dùng `tasks/plan.md`), như các nhánh trước, để không đụng file của nhánh khác khi gộp vào `main`
của bench.

## Overview

Sáu sửa đổi trên các module đã có, làm nối tiếp trong worktree này (`sablefish`), nhánh `vu-diep/remove-description-fix-user`
cắt từ `origin/main` (`e3e7c46`):

- **D26** (Task 1–2): bỏ câu mô tả cố định dưới tiêu đề; macro dùng chung không nhận tham số mô tả nữa.
- **D27** (Task 3–4): nhóm Thành viên chỉ còn quyền Chat và Kho media; migration dữ liệu `0010`.
- **D28** (Task 5–6): xóa hội thoại.
- **D30–D31** (Task 7–10): kho media có loại do người dùng gắn, lọc theo loại và nguồn, tên tệp luôn hiện và đổi được; migration
  `0011`; quyền mới `media.manage`.
- **D29** (Task 11–13): nút "+" mở một modal chung: trên là khu dán/tải/kéo thả, dưới là kho media (có lọc loại, nguồn, tên tệp,
  ô gắn loại cho tệp tải lên).
- Task 14: tài liệu và e2e. Task 15: soát trên bench.

Một PR từ nhánh này vào `origin/main` khi xong (push chỉ khi người dùng đồng ý). Soát trên bench một lần ở cuối, theo quy
tắc một bench.

## Architecture Decisions

### D26

- **Chặn bằng chữ ký macro:** `page_header(title)` và `empty_row(colspan, text)` bỏ tham số thứ hai. Jinja báo lỗi khi gọi macro
  với thừa tham số, nên template nào còn truyền mô tả sẽ hỏng ngay ở test render. Đổi macro và mọi chỗ gọi trong **cùng một
  commit** (Task 1).
- **Dòng số liệu kho** (`stats.label`) chuyển vào `<form class="filters">` của `/media`, bên phải, lớp `muted`.

### D27

- **Migration dữ liệu, không phải code khởi động.** `sync_permissions` chỉ cấp `default_roles` khi quyền mới xuất hiện, nên
  database đang chạy cần `0010`. SQL trên `roles`, `permissions`, `role_permissions` (không import model):
  - `upgrade`: xóa mọi dòng `role_permissions` của `member` có khóa ngoài `KEEP = (chat.use, media.view, media.upload,
    media.manage)`; thêm dòng cho khóa trong `KEEP` đã có ở `permissions` mà `member` chưa có;
  - `downgrade`: thêm lại 8 quyền cũ cho `member` (chỉ khóa đã có ở `permissions`);
  - `media.manage` (Task 7) chưa có dòng `permissions` lúc `0010` chạy trên bench, nên được cấp lúc khởi động nhờ
    `default_roles=("member",)`. Database mới: lúc `0010` chạy bảng `permissions` trống, khởi động cấp đúng bốn quyền.
  - thứ tự: `entrypoint.sh` chạy `alembic upgrade head` rồi mới khởi động app; test dùng `migrated_db_template` rồi
    `create_app`, cùng thứ tự.
- **Test cũ dựa vào quyền mặc định của Thành viên** chuyển sang fixture `client_with(...)` có sẵn, hoặc đổi kỳ vọng. Không xóa
  test nào.

### D28

- **Form thường, không HTMX:** `POST /chat/{id}/delete` với `<form data-confirm=... data-confirm-ok="Xóa">` (hộp xác nhận có sẵn
  trong `app.js`), trả 303 bằng `redirect_with_toast`. Xóa hội thoại đang mở → `/chat`. Xóa từ cột hội thoại → trường ẩn
  `current` → `/chat/{current}` nếu còn là của người đó, không thì `/chat`.
- **Dòng hội thoại** đổi từ `<a>` thành `<div class="chat-item">` chứa `<a>` phủ cả dòng và `<form>` nút thùng rác đặt tuyệt đối
  bên phải (HTML không cho phần tử tương tác lồng trong `<a>`). Giữ `data-conversation-id`, `aria-current` trên `<a>`.
- **Xóa nhờ cascade của database:** `db.delete(conversation)`; `PRAGMA foreign_keys=ON` và `ON DELETE CASCADE` từ `0009` xóa tin
  và liên kết tin–tệp.
- **Tab khác của hội thoại đã xóa:** `chat.js` nhận 404 khi hỏi tin mới hoặc khi gửi → ngừng hỏi, hiện "Hội thoại này đã bị xóa."
  kèm liên kết `/chat`; chữ đã gõ giữ nguyên.

### D30–D31

- **Dữ liệu (`0011_media_types`):** bảng `media_types` (`name`, `name_key` unique, `created_by_id`, thời điểm); `media_items` thêm
  `name` (chép từ `original_name` trong migration) và `type_id` (FK `SET NULL`), chỉ mục (`type_id`, `created_at`), (`source`,
  `created_at`). Thêm cột bằng `batch_alter_table`: thêm `name` có `server_default=""`, `UPDATE media_items SET name =
  original_name`, rồi bỏ `server_default` để model và migration khớp (`test_models_match_migrations`).
- **`name` thay `original_name` ở mọi chỗ hiển thị và tải về:** `viewer_entry["name"]`, `Content-Disposition` của `download`,
  `name_key = search_key(name)`. `_commit` tạo tệp mới đặt `name = original_name`. Tệp trùng nội dung không đổi `name`.
- **Tách tên và đuôi** (`app/modules/media/naming.py`, logic thuần, như `chat/naming.py`): `split_name(name, format) -> (base,
  ext)`: đuôi là phần sau dấu chấm cuối nếu dài 1–5 ký tự chữ/số, không thì `"." + đuôi chuẩn của format`. Đổi tên: `base` làm
  sạch như `clean_name` (bỏ ký tự điều khiển, `/`, `\`), 1–200 ký tự, rồi `name = base + ext`. Cùng file: `normalize_type_name`
  và `type_key` cho tên loại.
- **Bộ lọc:** `MediaFilter` thêm `type` (`""`, `"none"`, mã loại dạng chuỗi số) và `source` (`""` hoặc một giá trị của
  `SOURCES`); giá trị lạ bỏ qua như `kind` hiện nay; `params()` mang theo để phân trang, `entries`, `picker` cùng bộ lọc.
- **Tải lên có loại:** `POST /media/uploads` đọc `X-Media-Type`; người có `media.manage` và loại tồn tại thì gắn khi tệp mới hoặc
  tệp đã có mà `type_id` trống. Không có quyền hoặc loại không có → bỏ qua header, vẫn tải lên (không làm hỏng tải lên vì loại).
- **Panel "Loại"** theo khuôn panel bên phải có sẵn (`panel` macro, HTMX vào `#panel-body`, như panel proxy/XPath): danh sách loại
  kèm số tệp, ô thêm, đổi tên tại chỗ, xóa có `hx-confirm`. Sửa xong trả lại panel và `HX-Trigger` để lưới và ô chọn lọc trên
  trang tải lại.
- **Trình chiếu dùng chung có thêm tên sửa được và ô chọn loại** khi trang báo `canManage` (thuộc tính `data-media-manage` trên
  `<body>` hoặc template trình chiếu, đặt theo quyền). Danh sách loại lấy một lần mỗi trang qua `GET /media/types`, cập nhật sau
  "+ Loại mới…". Đổi xong: cập nhật `viewer.entries[index]` và ô cùng `data-media-id` trên trang (tên dưới ô, chip loại). Áp
  dụng cho cả trang kho và chat vì hai nơi dùng chung `Media.openViewer`.
- **Chip loại và tên dưới ô:** macro `media_thumb` vẽ chip khi `entry.type_name`; `caption` đổi thành luôn hiện tên (CSS), rê chuột
  thêm dung lượng qua `title`.

### D29

- **Modal là thành phần của `media`** (như trình chiếu): `<template id="media-picker-template">` trong `media/_picker.html`, mở
  bằng `Media.openPicker({ max, exclude, canBrowse, canManage, onPick })`. Chat chỉ include template và gọi hàm.
- **Phần kho của modal** tải bằng `fetch` `GET /media/picker?kind=&type=&source=&q=&page=`: server trả HTML các ô (macro
  `media_thumb` chế độ `pick`: ô là một nút chọn, không có nút mở trình chiếu hay tải về; có tên dưới ô và chip loại) và header
  `X-Has-More`. Mỗi ô mang `data-entry` là JSON `viewer_entry`. Cuộn tới cuối: `IntersectionObserver` trên phần tử canh ở đáy
  lưới, cờ chống gọi trùng. Ảnh đại diện còn thiếu: `Media.fillMissing(grid)` sau mỗi lần chèn. Ô chọn Loại lấy từ
  `GET /media/types`.
- **Trạng thái chọn nằm ở JS:** mảng `picks` theo thứ tự chọn, mỗi phần tử `{ entry }` hoặc `{ file, job, tile }`. Lưới vẽ lại (đổi
  bộ lọc) thì đánh dấu lại ô theo `picks`. Tệp tải lên trong lần mở modal được **ghim ở đầu lưới**, không theo bộ lọc; trang từ
  server bỏ qua id đã ghim. Bộ lọc được giữ giữa các lần mở modal trong cùng trang.
- **Chuyển tệp đang tải sang ô nhập:** `Media.upload(file, { source, typeId, onProgress })` thêm `typeId` (header
  `X-Media-Type`), `job.progress` (lần báo gần nhất) và `job.onProgress(fn)` để thêm người nghe; giữ tham số `onProgress` cũ.
  `chat.js` thêm `addUpload(file, job, objectUrl)` tạo ô đang tải và nghe tiếp `job`, dùng lại `markDone`/`markError`.
- **Dán vào ô chữ và kéo thả vào khung chat giữ nguyên.** Nút "+" thôi mở hộp chọn tệp; `<input type=file>` chuyển vào modal ở
  Task 13. Giữa Task 12 và 13, nút "Chọn từ máy" của modal tạm gọi input cũ của ô nhập để chọn tệp từ máy vẫn dùng được.

### Mức test

Route và service ở `tests/integration`; logic thuần ở `tests/unit`; JS ở `tests/browser` (app chạy trong tiến trình pytest, cổng
ngẫu nhiên ở `127.0.0.1`, không Docker, không cổng công khai; Chromium đã có trên máy). e2e trên bench chỉ ở Task 15.

## Task List

### Phase 1: D26 — bỏ mô tả dưới tiêu đề

- [x] Task 1: Macro `page_header`/`empty_row` bỏ tham số mô tả, sửa mọi chỗ gọi
- [x] Task 2: Bỏ mô tả ở đăng nhập, trang lỗi, trang chủ, chat, đầu khối, kho; số liệu kho sang hàng lọc

### Checkpoint 1: D26

- [x] Gate xanh; mọi câu ở bảng "Bỏ" của spec có test chứng minh vắng mặt

### Phase 2: D27 — nhóm Thành viên chỉ có Chat và Kho media

- [x] Task 3: Migration dữ liệu `0010_member_chat_media`
- [x] Task 4: Bỏ `default_roles` của 8 quyền; Thành viên chỉ thấy Chat, Kho media; sửa test cũ dựa vào quyền mặc định

### Checkpoint 2: D27

- [x] Gate xanh; trên bản sao database dev `upgrade head` → `downgrade 0009` → `upgrade head` chạy sạch

### Phase 3: D28 — xóa hội thoại

- [x] Task 5: `delete_conversation` và `POST /chat/{id}/delete`
- [x] Task 6: Nút xóa ở đầu khung và ở cột hội thoại; tab khác gặp hội thoại đã xóa

### Checkpoint 3: D28

- [x] Gate xanh, kể cả `tests/browser`

### Phase 4: D30–D31 — loại, nguồn, tên tệp trong kho

- [x] Task 7: Migration `0011`, cột `name`, quyền `media.manage`, đổi tên tệp ở server (D31)
- [x] Task 8: Loại ở server: danh sách loại, gắn loại, lọc theo loại và nguồn, tải lên có loại (D30)
- [x] Task 9: Trang `/media`: tên dưới ô, chip loại, ô lọc Loại và Nguồn, panel "Loại"
- [x] Task 10: Trình chiếu: đổi tên tại chỗ, ô chọn loại, "+ Loại mới…", "Tên lúc tải lên"

### Checkpoint 4: D30–D31

- [x] Gate xanh, kể cả `tests/browser`; `upgrade head` → `downgrade 0010` → `upgrade head` trên bản sao database dev có tệp chạy sạch

### Phase 5: D29 — modal thêm ảnh/video

- [x] Task 11: `GET /media/picker` và chế độ `pick` của `media_thumb`
- [x] Task 12: Modal, phần kho: mở từ "+", lọc (loại, nguồn, kiểu, tên), cuộn tải thêm, chọn, giới hạn 10, "Đưa vào tin nhắn"
- [x] Task 13: Modal, khu tải lên: chọn từ máy, dán, kéo thả, gắn loại, ghim đầu lưới, chuyển tệp đang tải sang ô nhập, hủy

### Checkpoint 5: D29

- [x] Gate xanh, kể cả `tests/browser`, coverage ≥ 80%; image test Linux xanh
  Image Linux (2026-12-25, commit 4a75335): 1472 passed; đỏ 3: hai test
  `tests/integration/browser_runtime/test_docs_sample.py` vì stage `test` của Dockerfile không copy `docs/` (có sẵn trên
  `main`, nhánh này không đụng), và `tests/linux/test_sniffing.py` chập chờn (popup), chạy lại 2 lần đều xanh.

### Phase 6: Hoàn tất

- [x] Task 14: Tài liệu (spec module, README) và e2e
- [x] Task 15: Soát trên bench (khóa bench, merge vào `main`, dựng lại, e2e, báo người dùng)
  - 2026-12-25: lần dựng đầu, `0011` dừng giữa chừng trên database bench (dựng lại `media_items` vướng khóa ngoại
    `RESTRICT` của `chat_message_media`; SQLite đã commit `media_types`, mỗi lần khởi động lại đều dừng ở đó). Sửa ở commit
    `36438f5` (dựng lại với `PRAGMA foreign_keys=OFF`, kiểm `foreign_key_check`, dọn phần sót), thử trên bản sao database bench,
    merge lại, bench healthy ở `0011`.
  - e2e: 38 passed, 2 hết giờ chập chờn (proxy, XPath), chạy lại 2/2 xanh. Mật khẩu admin của bench lúc đó là
    `SC_ADMIN_PASSWORD`, không phải `SC_E2E_ADMIN_PASSWORD` của `var/e2e.env`; lần chạy dùng mật khẩu đúng qua biến môi
    trường, không đổi gì trên bench.

### Checkpoint 6: xong

- [ ] Mọi Success Criteria của spec đạt; e2e xanh trên bench; người dùng đã xem bench
- [ ] Hỏi người dùng trước khi push nhánh và mở PR vào `origin/main`

## Thứ tự và lý do

- D26 → D27 → D28 theo thứ tự trong spec; ba phần độc lập về code.
- **D30–D31 làm trước D29** (khác thứ tự đánh số): modal của D29 cần bộ lọc Loại/Nguồn, tên dưới ô, chip loại và ô "Gắn loại cho
  tệp tải lên". Làm loại và tên trước thì modal được dựng một lần với đủ các phần đó, không phải quay lại sửa.
- Trong D30–D31: server trước (Task 7–8), rồi giao diện trang kho (Task 9), rồi trình chiếu (Task 10, rủi ro hơn vì chat dùng
  chung).
- D29 rủi ro nhất (JS nhiều trạng thái); Task 13 tách khỏi Task 12 để phần kho chạy được trước khi thêm khu tải lên.
- Hai chỗ chạm cùng file giữa các phần (`media/_macros.html`, `chat.html`, `_composer.html`, `media.js`, `app.css`) không xung
  đột vì làm nối tiếp trong một worktree.

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Thành viên trên bench mất quyền Proxy/Gmail/Profile/Trình duyệt ngay khi merge vào `main` local | Med | Là ý của D27. Báo người dùng ở Task 15; admin tạo nhóm thay thế nếu cần. `downgrade 0009` trả lại 8 quyền (không trả quyền tick tay đã gỡ) |
| e2e của nhánh khác chạy trên bench sau khi merge (ví dụ test đăng nhập lần đầu chờ về `/profiles`) đỏ | Med | Task 14 sửa e2e ở nhánh này; ghi vào báo cáo Task 15 để session khác biết |
| Đổi chữ ký macro gây lỗi render ở nhánh khác còn gọi `page_header(title, sub)` | Low | Hiện chỉ nhánh này gọi với `sub`; lỗi hiện ngay ở test render của nhánh kia khi gộp |
| Migration `0011` thêm cột NOT NULL trên bảng đã có dữ liệu (SQLite) | Med | `batch_alter_table` + `server_default` tạm + `UPDATE`; test trên database có tệp ở `0010`; `test_models_match_migrations` |
| Đổi `original_name` → `name` bỏ sót một chỗ hiển thị hay tải về | Med | `grep original_name` sau Task 7; test `download` theo tên mới, `viewer_entry["name"]`, tìm theo tên mới |
| Trình chiếu dùng chung: thêm tên sửa được và ô chọn loại làm hỏng trình chiếu của chat | Med | Test trình duyệt có sẵn của chat (`test_chat_viewer.py`) phải xanh; thêm test đổi tên/gắn loại từ trình chiếu của chat |
| Đổi tên, gắn loại trên kho dùng chung: hai người sửa cùng lúc | Low | Người lưu sau thắng; chấp nhận ở v1 (spec) |
| Chuyển job đang tải sang ô nhập sai trạng thái (tiến trình đứng, Gửi không mở khóa) | Med | `job.onProgress` nhiều người nghe; test trình duyệt với tệp vài MB và bóp băng thông bằng `page.route` |
| Ô trùng khi tệp vừa tải lên cũng có trong trang server trả | Low | Bỏ id đã ghim khi chèn trang; test "tải lại tệp đã có trong kho" |
| e2e tạo loại và đổi tên trên kho dùng chung của bench làm bẩn dữ liệu người dùng soát | Low | e2e dùng loại `e2e-<mã>`, đổi tên rồi trả tên cũ, xóa loại ở cuối |

## Open Questions

Không còn. Hai câu dưới đây đã chốt khi người dùng duyệt ngày 2026-12-25, theo đề xuất.

1. **Trang chủ của Thành viên**. Spec giữ Trang chủ như cũ, nên sau D27 Thành viên đăng nhập xong
   thấy "Chọn một mục ở menu bên trái." (trang chủ chỉ tự chuyển sang `/profiles` cho người có `profiles.view`). Có muốn trang chủ
   tự chuyển Thành viên sang `/chat` không? Đề xuất: **giữ như spec**; muốn thì thêm một task nhỏ.
2. Câu 9–13 của spec (D30–D31) cần trả lời trước khi làm Phase 4. Phase 1–3 làm được ngay khi plan được duyệt.
