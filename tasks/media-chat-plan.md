# Implementation Plan: media + chat (support-creatives)

Spec: `SPEC-media.md` (D21), `SPEC-chat.md` (D22), cả hai đã duyệt 2026-12-25. Bản đồ: `CAPABILITY-MAP.md`. Chi tiết từng task:
`tasks/media-chat-todo.md`. Trạng thái: **chờ duyệt plan**. Spec đổi thì sửa plan trước khi làm.

Plan nằm ở file riêng (không dùng `tasks/plan.md`) vì các nhánh khác cũng sửa `tasks/plan.md`; tên riêng tránh xung đột khi
gộp vào `main` của bench.

## Overview

Hai module, làm nối tiếp:

- **`media`** (Task 1–8, nhánh `feat/media`): kho ảnh/video giữ nguyên bản gốc, nhận biết định dạng theo nội dung, chống trùng
  theo SHA-256, tải lên dạng luồng, ảnh đại diện do trình duyệt tạo, trình chiếu, trang `/media`.
- **`chat`** (Task 9–16, nhánh `feat/chat` cắt từ `feat/media` trong cùng worktree): hội thoại riêng từng người với tên không
  trùng, tin chữ và ảnh/video, lưới ảnh đại diện, trình chiếu theo hội thoại, nút "Đưa vào tin nhắn", hợp đồng cho module
  gửi/nhận, lệnh demo.

Làm trong worktree `D:\support-creatives-media`. `feat/media` cắt từ `origin/feat/profiles` (`980c519`, đỉnh chồng PR đã push),
vì `origin/main` chưa có `core`/`identity` và migration phải nối sau `0006`. Hai PR: `feat/media` → `feat/profiles`,
`feat/chat` → `feat/media`. Soát trên bench một lần khi xong cả hai (gộp `feat/chat`, đã chứa `feat/media`, vào `main`).

## Architecture Decisions

- **Theo khuôn các module trước:** package `app/modules/<id>` có `register(app)`, `permissions.py` khai báo quyền qua
  `registry.declare(..., default_roles=("member",))`, route dùng `Depends(require(...))`, template riêng nạp qua
  `FileSystemLoader`, thêm vào `MODULES` trong `app/modules/__init__.py`.
- **Migration:** revision `"0008"` (media) và `"0009"` (chat). Tạm thời `0008` nối vào `0006`, vì `0007` đang là của
  `feat/xpaths-auto-code` (chưa push, session khác). Lúc gộp vào bench: nếu `main` đã có `0007` thì một commit nhỏ trên nhánh
  này đổi `down_revision` của `0008` thành `"0007"`. Test `test_models_match_migrations` và `alembic upgrade head` bắt được khi
  có hai head.
- **Tải lên dạng luồng:** route đọc `request.stream()`, ghi từng khúc vào tệp tạm `<SC_DATA_DIR>/media/tmp/<uuid>` và băm
  SHA-256 cùng lúc. Khúc đầu (đủ 64 byte) đi qua `sniff` ngay; không phải ảnh/video thì trả 415 và xóa tệp tạm, không đọc
  tiếp. Xong thì `os.replace` vào `originals/`, rồi mới mở giao dịch ghi dòng `media_items`. Không giữ khóa ghi SQLite trong lúc
  nhận tệp. Đã kiểm: `AuthMiddleware` là ASGI thuần, có header `X-CSRF-Token` thì không đọc body; app không có middleware nào
  đệm body; uvicorn không giới hạn kích thước body.
- **Chống trùng có tranh chấp:** hai request cùng nội dung chạy song song thì `sha256` unique ở database bắt request thứ hai.
  Request đó xóa tệp tạm và trả dòng đã có (`existed: true`).
- **`sniff.py` là bảng dữ liệu** (`Signature`), không phải chuỗi `if`. Hộp `ftyp` đọc major brand và brand tương thích để tách
  MP4/M4V, MOV, 3GP, HEIC/HEIF, AVIF; RIFF tách WebP/AVI; EBML đọc `DocType` để tách WebM/MKV; ASF, FLV, MPEG-TS (byte đồng bộ
  `0x47` lặp lại mỗi 188 byte), MPEG-PS. SVG và mọi thứ khác: `None`.
- **Trả tệp bằng `FileResponse`** của Starlette 1.11 (có Range). `file` thêm `X-Content-Type-Options: nosniff` và
  `Content-Security-Policy: sandbox`; `download` dùng `Content-Disposition: attachment; filename*=UTF-8''...`; `thumb` có
  `Cache-Control: private, max-age=31536000, immutable` (nội dung theo `id` không đổi).
- **Ảnh đại diện trong trình duyệt (`media.js`):** ảnh vẽ vào `<canvas>` (cạnh dài 640 px) rồi `toBlob("image/webp")`, trình
  duyệt không ra WebP thì JPEG. Video: `<video preload="metadata" muted>`, tua tới giây 1 (hoặc giữa video), vẽ khung, đọc
  `duration`/`videoWidth`/`videoHeight`. Lỗi giải mã (`error` của phần tử) thì báo `thumb-unsupported`. Quá 15 giây không xong
  thì bỏ, không báo `unsupported` (để lần xem sau thử lại). Tạo bù: trang nào có ô `data-thumb-status="pending"` thì
  `media.js` tạo lần lượt từng tệp (một tệp một lúc), chỉ khi người xem có `media.upload`.
- **JS thuần, một đối tượng toàn cục cho mỗi tệp:** `Media` (`media.js`) và `Chat` (`chat.js`), gắn sự kiện qua `data-*` như
  `app.js`. HTMX cho phần render từ server (cột hội thoại, đổi tên, tải tin cũ, hỏi tin mới). Ô nhập và tải lên dùng
  `fetch`/`XMLHttpRequest` (XHR để có tiến trình tải lên).
- **Chat gửi tin bằng một `POST /chat/{id}/messages`** với `body` và `media_ids` (form urlencoded, CSRF qua header như HTMX).
  Server trả HTML bong bóng của tin vừa lưu; `chat.js` chèn vào cuối khung. Hỏi tin mới: `GET /chat/{id}/messages?after=<id>`
  mỗi 5 giây khi `document.visibilityState === "visible"`. Tin cũ: `?before=<id>` khi cuộn tới đầu.
- **Trang chat cao hết vùng nội dung:** `base.html` thêm `{% block main %}` bọc phần `.scroll > .pg` hiện có. Trang chat ghi
  đè block này; các trang khác giữ nguyên HTML (test layout có sẵn sẽ bắt nếu đổi).
- **Chủ sở hữu hội thoại kiểm ở service:** mọi hàm nhận `user_id` và đi qua `owned_conversation` (spec, Code Style). Route
  không tự lọc theo `owner_id`.
- **Tên hội thoại (`naming.py`):** `title_key = title.strip().lower()`, unique (`owner_id`, `title_key`) ở database. Tên hệ
  thống: N = số hội thoại hiện có của người đó + 1, tăng tới khi `title_key` chưa dùng. Hai lần tạo cùng lúc mà trùng thì bắt
  `IntegrityError` và thử N kế tiếp (tối đa 5 lần).
- **Handler gửi chạy nền** bằng `BackgroundTasks` của FastAPI, với session database riêng. Lỗi trong handler: `logger.exception`
  rồi `set_delivery(..., "failed", error=str(exc)[:500])`.
- **Kiểm JS sớm (chờ duyệt, xem Open Questions 1):** thêm mức test `tests/browser/`: pytest chạy uvicorn trong chính tiến
  trình test, ở `127.0.0.1` với cổng ngẫu nhiên, database SQLite tạm; Playwright Chromium (đã cài cho e2e). Không Docker,
  không mở cổng ra ngoài, không đụng bench. Đánh dấu `@pytest.mark.browser`; image test Linux bỏ qua mức này.

## Task List

### Phase 1: Kho media, phần lõi (nhánh `feat/media`)

- [ ] Task 1: Nhận biết định dạng (`sniff.py`) và đường dẫn lưu an toàn (`storage.py`)
- [ ] Task 2: Bảng `media_items`, migration `0008`, quyền, đăng ký module
- [ ] Task 3: `store_file` (luồng → tệp tạm → băm → chống trùng), hàm hợp đồng, dọn tệp tạm lúc khởi động
- [ ] Task 4: Route tải lên dạng luồng, đọc tệp (ảnh đại diện, tệp gốc có Range, tải về), nhận ảnh đại diện

### Checkpoint 1: lõi media

- [ ] Gate xanh, coverage ≥ 80%; image test Linux xanh
- [ ] Tải lên 200 MB bằng `TestClient` (luồng) cho `sha256` đúng; tệp PDF bị 415 và không còn tệp tạm

### Phase 2: Kho media, giao diện

- [ ] Task 5: Mức test trình duyệt `tests/browser/` (nếu Open Questions 1 được duyệt)
- [ ] Task 6: Ô `media_thumb`, icon, CSS; `media.js` tạo ảnh đại diện (lúc tải lên và tạo bù) và `Media.upload`
- [ ] Task 7: Trang `/media`: lưới, lọc, tìm, phân trang, thống kê, menu, `/media/entries`
- [ ] Task 8: Trình chiếu `Media.openViewer`, gắn vào trang kho

### Checkpoint 2: media xong

- [ ] Gate (gồm test trình duyệt) xanh; image test Linux xanh
- [ ] Mọi mục Success Criteria của `SPEC-media.md` có test tương ứng, trừ mục kiểm tay trên bench (tệp trên 1 GB, MP4 trên
      Chrome thật)
- [ ] Cắt `feat/chat` từ `feat/media`

### Phase 3: Chat, hội thoại và tin chữ (nhánh `feat/chat`)

- [ ] Task 9: Bảng chat, migration `0009`, quyền, `naming.py`, service hội thoại (tạo, đổi tên, danh sách, chủ sở hữu)
- [ ] Task 10: Trang `/chat`: block cao hết vùng nội dung, cột hội thoại, tạo mới, đổi tên tại chỗ, menu
- [ ] Task 11: Gửi và hiện tin chữ: bong bóng hai phía, mốc giờ (`timeline.py`), đoạn tin cuối
- [ ] Task 12: Tải tin cũ khi cuộn lên, hỏi tin mới mỗi 5 giây, nút "Tin mới ↓"

### Checkpoint 3: chat chữ

- [ ] Gate xanh; tạo, đổi tên (cả trùng tên), gửi, cuộn, tin mới (thêm bằng `add_incoming` trong test) chạy đúng

### Phase 4: Chat, ảnh và video

- [ ] Task 13: Ô nhập đính kèm: "+", dán, kéo thả, chặn loại và quá 10 tệp, ô xem trước có tiến trình/hủy/lỗi; gửi kèm tệp
- [ ] Task 14: Lưới tệp trong bong bóng, nút Tải về khi rê chuột, trình chiếu theo hội thoại, nút "Đưa vào tin nhắn"

### Checkpoint 4: chat có ảnh/video

- [ ] Gate xanh; Success Criteria 3–6 của `SPEC-chat.md` có test tương ứng

### Phase 5: Hợp đồng gửi/nhận, dữ liệu mẫu, hoàn tất

- [ ] Task 15: Hợp đồng `register_outgoing_handler`, `set_delivery`, `add_incoming`; dòng "Gửi lỗi"; lệnh demo và tệp mẫu
- [ ] Task 16: e2e (`e2e/test_chat.py`, gồm kho), README, trạng thái tài liệu; lên bench

### Checkpoint 5: xong

- [ ] Gate xanh, image test Linux xanh, e2e (mọi module) xanh hai lần trên bench
- [ ] Kiểm tay trên bench: video MP4 trên 1 GB, ảnh HEIC, MOV quay từ iPhone, dán ảnh chụp màn hình trong Chrome thật
- [ ] Bạn soát bench và đồng ý; push hai nhánh và mở hai PR khi bạn bảo

## Thứ tự và song song

Task theo thứ tự số. Sau Task 4, Phase 3 (chat chữ) không cần giao diện media, nên làm song song với Phase 2 được nếu bạn muốn
chia cho worker Orca. Mặc định một session làm lần lượt, vì hai phần cùng sửa `app.css`, `base.html` và đều cần migration nối
tiếp.

## Risks and Mitigations

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Trùng số migration với `feat/xpaths-auto-code` (`0007`) | Cao | Revision `0008`/`0009`; lúc gộp vào bench thì nối `0008` vào `0007` nếu `main` đã có; kiểm bằng `alembic heads` |
| Gộp vào `main` của bench xung đột ở `CAPABILITY-MAP.md` (nhánh runtime đã thêm D19, D20 cùng chỗ) | Trung bình | Theo quy tắc: dừng và hỏi bạn; cách giải là giữ cả hai phía |
| Chromium của Playwright không phát H.264 (MP4) | Trung bình | Test trình duyệt và e2e dùng video WebM; MP4 kiểm tay trên Chrome thật ở bench |
| Tệp rất lớn làm đầy volume hoặc RAM | Trung bình | Ghi luồng, không đệm; ENOSPC → 507 và xóa tệp tạm; kiểm tay tệp trên 1 GB, theo dõi RAM container |
| Trình duyệt treo khi tạo ảnh đại diện cho video lạ | Thấp | Hết 15 giây thì bỏ; tạo bù lần lượt từng tệp; lỗi giải mã mới ghi `unsupported` |
| Bench đang bận vì worker runtime của session khác | Trung bình | Khóa bench `~/.claude/bench-locks/support-creatives` theo quy tắc; chờ hoặc hỏi bạn |
| JS chỉ được kiểm ở cuối nếu không có test trình duyệt | Cao | Open Questions 1 |

## Open Questions

1. **Thêm mức test trình duyệt vào gate?** Phần lớn chat là JS (dán ảnh, tiến trình tải lên, ảnh đại diện, trình chiếu, cuộn).
   Quy tắc hiện tại ghi "No e2e during development", nên các phần đó chỉ được kiểm ở Task 16 trên bench.
   - Đề xuất: thêm `tests/browser/` như mục Architecture Decisions: uvicorn chạy trong tiến trình pytest ở `127.0.0.1` cổng
     ngẫu nhiên, database tạm, Playwright Chromium; không Docker, không mở cổng ra ngoài, không đụng bench. Đây là ngoại lệ cho
     riêng nhánh này.
   - Không duyệt thì bỏ Task 5; phần JS của Task 6–8 và 10–14 chỉ kiểm ở e2e Task 16.
2. **Hai PR, soát bench một lần** (khi xong cả media và chat) như mục Overview. Hay bạn muốn soát kho media trên bench trước,
   rồi mới làm chat? Kho trước thì cần một cách đưa tệp vào kho để soát (ví dụ lệnh demo chuyển sang làm ở Phase 2).
