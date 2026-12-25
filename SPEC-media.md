# Spec: media — kho media (ảnh và video)

Module id: `media` (xem `CAPABILITY-MAP.md`, D24). Phụ thuộc: `identity`. Module dùng đầu tiên: `chat` (`SPEC-chat.md`).
Trạng thái: **đã duyệt** ngày 2026-12-25 (D24; số D21 đã thuộc sniffing): bản đồ module, Q1–Q6 theo đề xuất, giả định 4 và 6 theo câu trả lời của người
dùng, hai câu hỏi mở theo đề xuất.

Sửa đổi (`SPEC-amend-d26-d31.md`, đã duyệt 2026-12-25): **D26** bỏ dòng nhắc dưới tiêu đề, số liệu sang hàng lọc; **D29**
modal "Thêm ảnh, video" là thành phần dùng chung của media (`Media.openPicker`, `GET /media/picker`); **D30** loại do người
dùng gắn (bảng `media_types`, mỗi tệp tối đa một loại) và lọc theo loại, nguồn; **D31** tên tệp luôn hiện dưới ô, đổi được
(cột `name`, `original_name` giữ tên lúc tải lên, tải về theo `name`), quyền `media.manage`. Migration `0011`.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`. Spec này chỉ ghi phần riêng của `media`.

## Objective

Một kho chung giữ mọi ảnh và video app nhận được: người dùng chọn từ máy hoặc dán vào ô chat, sau này thêm module gửi/nhận
đưa tệp nhận được vào. Tệp **giữ nguyên bản gốc**: không nén, không đổi định dạng, không giới hạn dung lượng. Mỗi tệp có một
**ảnh đại diện** nhỏ để hiện nhanh trong chat và trong lưới kho; bản gốc chỉ được tải khi người dùng mở xem hoặc tải về.

**Người dùng (có quyền) cần:**

- tải ảnh/video lên (v1 qua ô chat);
- xem lưới kho, lọc ảnh hoặc video, tìm theo tên;
- mở xem lớn dạng trình chiếu và lướt sang các tệp khác;
- tải tệp gốc về máy.

**`chat` dùng media để:** tải tệp lên, hiện ô ảnh đại diện, mở trình chiếu, tải về.

**Module gửi/nhận (gắn sau) dùng media để:** lưu tệp nhận được, đọc tệp gốc để gửi đi.

**Ngoài phạm vi v1:**

- xóa tệp khỏi kho (Q5)
- tải lên thẳng ở trang kho (v1 chỉ tải lên qua chat)
- sửa ảnh/video: cắt, xoay, nén, đổi định dạng
- tệp không phải ảnh/video (PDF, MD, zip...) và SVG (giả định 3)
- tải nhiều tệp một lần dưới dạng zip (Q6)
- thư mục, thẻ, album
- tải lên tiếp tục sau khi đứt mạng
- cho biết tệp nằm trong hội thoại nào (hội thoại là riêng từng người, giả định 8)

### Giả định

1. **"DB kho media":**
   - thông tin từng tệp nằm ở bảng `media_items` trong database SQLite hiện có;
   - tệp gốc nằm trên volume, ở `<SC_DATA_DIR>/media/originals/<2 ký tự đầu của sha256>/<sha256>`;
   - ảnh đại diện nằm ở `<SC_DATA_DIR>/media/thumbs/<2 ký tự đầu>/<sha256>.<webp|jpg>`;
   - không lưu nhị phân trong SQLite: database phình to, sao lưu chậm, khóa ghi lâu.
2. **Không giới hạn dung lượng** (giả định 4 đã sửa). Ổ đầy thì báo "Ổ đĩa đầy, không lưu được <tên>" và không để lại tệp dở.
3. **Chỉ nhận ảnh và video**, nhận biết bằng nội dung (vài chục byte đầu tệp), không tin đuôi tên hay `Content-Type` trình
   duyệt gửi:
   - ảnh: JPEG, PNG, GIF, WebP, BMP, TIFF, HEIC/HEIF, AVIF
   - video: MP4/M4V, MOV, WebM, MKV, AVI, WMV, FLV, 3GP, MPEG (TS/PS)
   - SVG bị từ chối: SVG là văn bản XML chạy được script, mở thẳng tệp là lỗ hổng XSS
   - loại khác bị từ chối với lỗi "Chỉ nhận ảnh và video". Trình duyệt chặn trước, server chặn lại lần nữa.
4. **Trùng tệp:** mã SHA-256 của nội dung là khóa. Tải lên tệp đã có thì không ghi thêm, trả về tệp cũ; tên gốc giữ theo lần
   đầu.
5. **Cách tải lên:**
   - một request một tệp, body là nội dung tệp (không dùng multipart);
   - server băm SHA-256 trong lúc ghi ra tệp tạm trên cùng volume, xong thì đổi tên tệp tạm vào chỗ;
   - nhờ vậy tệp nhiều GB không bị chép hai lần, trình duyệt hiện được tiến trình, hủy giữa chừng thì tệp tạm bị xóa;
   - tệp tạm còn sót (app chết giữa chừng) bị dọn lúc app khởi động.
6. **Ảnh đại diện do trình duyệt tạo**, server không xử lý ảnh/video (không thêm ffmpeg hay Pillow, đã chốt ở câu 2):
   - ảnh: thu nhỏ để cạnh dài 640 px, lưu WebP (trình duyệt không xuất được WebP thì JPEG);
   - video: lấy khung hình ở giây thứ 1 (video ngắn hơn 2 giây thì lấy khung giữa), đồng thời đọc thời lượng, chiều rộng,
     chiều cao;
   - trình duyệt tạo ngay sau khi tải lên xong. Tệp vào kho bằng đường khác (module nhận, lệnh demo) thì trang đầu tiên hiện
     tệp đó tạo bù rồi gửi lên (người xem cần quyền `media.upload`);
   - trình duyệt không giải mã được (HEIC trên Chrome/Firefox, AVI, WMV, MOV mã HEVC...) thì ghi "không tạo được" để không
     thử lại mãi. Ô của tệp đó hiện biểu tượng ảnh/video kèm tên định dạng ("HEIC", "AVI") và vẫn tải về được;
   - chiều rộng, chiều cao, thời lượng do trình duyệt gửi chỉ dùng để hiển thị, không dùng để quyết định gì.
7. **Xem được trong trình duyệt:** ảnh JPEG, PNG, GIF, WebP, BMP, AVIF; video MP4, WebM, MOV (khi trình duyệt phát được). Video
   phát qua HTTP Range nên tua được. Định dạng khác chỉ tải về.
8. **Kho dùng chung** (Q2): ai có `media.view` thấy mọi tệp trong kho, kể cả tệp gửi trong hội thoại riêng của người khác.
   Trang kho ghi rõ điều này dưới tiêu đề (bỏ từ D26).
9. **Không xóa** (Q5). Khi làm xóa ở bản sau thì chỉ xóa được tệp chưa nằm trong tin nhắn nào (hàm đếm do `chat` đăng ký, như
   `proxies` và `gmail-accounts` đang làm).
10. **Tên gốc:**
    - giữ tên tệp người dùng chọn, tối đa 255 ký tự; bỏ phần đường dẫn và ký tự điều khiển;
    - ảnh dán không có tên thì đặt `anh-dan-YYYYmmdd-HHMMSS.<đuôi theo định dạng>`;
    - tải về dùng tên này.
11. **Nguồn** (`source`): `upload` (chọn từ máy hoặc kéo thả), `paste` (dán), `incoming` (module nhận đưa vào), `demo` (lệnh
    demo của chat).

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `media.view` | Xem trang kho, ảnh đại diện, mở xem và tải tệp gốc | `member` (và `admin`) |
| `media.upload` | Tải tệp lên kho, gửi ảnh đại diện | `member` (và `admin`) |
| `media.manage` | (D31) Đổi tên tệp, gắn loại cho tệp, thêm/sửa/xóa loại | `member` (và `admin`) |

## Dữ liệu (migration `00NN_media`)

Số migration chốt ở bước plan: `feat/xpaths-auto-code` đang giữ `0007`.

Bảng `media_items`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `sha256` | 64 ký tự hex, unique |
| `kind` | `image` / `video` |
| `format` | `jpeg`, `png`, `gif`, `webp`, `bmp`, `tiff`, `heic`, `avif`, `mp4`, `mov`, `webm`, `mkv`, `avi`, `wmv`, `flv`, `3gp`, `mpeg` |
| `mime` | Suy từ `format`, dùng khi trả tệp |
| `original_name` | Tối đa 255 ký tự |
| `name_key` | Tên không dấu, chữ thường (`app.text.search_key`), để tìm |
| `size_bytes` | |
| `width`, `height` | Trống tới khi có ảnh đại diện |
| `duration_ms` | Chỉ video; trống tới khi có ảnh đại diện |
| `thumb_status` | `pending` / `ready` / `unsupported` |
| `thumb_format` | `webp` / `jpeg`; trống khi chưa có |
| `source` | `upload` / `paste` / `incoming` / `demo` |
| `created_by_id` | Khóa ngoại tới `users`, `SET NULL` |
| `created_at` | Giờ UTC |

Chỉ mục: (`kind`, `created_at`), (`created_at`).

## HTTP

| Route | Việc |
|---|---|
| `POST /media/uploads` | Body là nội dung tệp. Header `X-Filename` (tên gốc, mã hóa URL), `X-Media-Source` (`upload`/`paste`), `X-CSRF-Token`. Trả JSON mô tả tệp (dạng `viewer_entry`, thêm `existed`). Không phải ảnh/video → 415, server ngừng đọc ngay khi đủ byte để biết. Ổ đầy → 507. Cần `media.upload`. |
| `PUT /media/{id}/thumb` | Body là ảnh đại diện (WebP hoặc JPEG, tối đa 1 MB, kiểm tra byte đầu). Header `X-Width`, `X-Height`, `X-Duration-Ms`. Chỉ nhận khi `thumb_status = pending`; đã có thì 409, trình duyệt bỏ qua. Cần `media.upload`. |
| `POST /media/{id}/thumb-unsupported` | Trình duyệt báo không giải mã được; đặt `unsupported`. Cần `media.upload`. |
| `GET /media/{id}/thumb` | Ảnh đại diện; cache lâu vì nội dung không bao giờ đổi. |
| `GET /media/{id}/file` | Tệp gốc để xem trong trang, hỗ trợ Range. Header `X-Content-Type-Options: nosniff` và `Content-Security-Policy: sandbox`. |
| `GET /media/{id}/download` | Tệp gốc, `Content-Disposition: attachment` với tên gốc (UTF-8, `filename*`). |
| `GET /media` | Trang kho. |
| `GET /media/entries` | Danh sách cho trình chiếu của trang kho, cùng bộ lọc với trang, theo thứ tự trang đang hiện. |

Mọi route `GET` ở trên cần `media.view`.

## Thành phần dùng chung: ô ảnh đại diện và trình chiếu

**Ô ảnh đại diện** (macro Jinja `media_thumb(entry)` trong `media/_macros.html`):

- hiện ảnh đại diện; video có biểu tượng phát ở giữa và thời lượng ở góc dưới phải ("0:10" như ảnh mẫu 2);
- rê chuột thì hiện nút **Tải về**;
- bấm vào thì mở trình chiếu;
- chưa có ảnh đại diện: ô xám kèm biểu tượng, trình duyệt tạo bù (giả định 6);
- `unsupported`: biểu tượng ảnh/video kèm tên định dạng.

Trang gọi tự quyết kích thước ô; macro chỉ lo nội dung.

**Trình chiếu** (khung toàn màn hình, mở bằng `Media.openViewer`):

- mở đúng tệp vừa bấm. Danh sách tệp do trang gọi quyết định: chat lấy mọi tệp của hội thoại theo thứ tự thời gian, kho lấy
  các tệp theo bộ lọc đang chọn;
- lướt bằng mũi tên trái/phải hoặc phím ←/→; đóng bằng Esc hoặc nút X; hiện số thứ tự "3 / 12";
- dải ảnh đại diện nhỏ ở đáy để nhảy nhanh, tự cuộn theo tệp đang xem;
- ảnh: hiện bản gốc vừa khung. Video: trình phát có điều khiển, tự phát khi mở, dừng khi chuyển sang tệp khác;
- thanh trên: tên gốc, dung lượng, kích thước hoặc thời lượng, thời điểm; nút **Tải về**;
- tệp không xem được: biểu tượng lớn, câu "Trình duyệt không xem trước được định dạng HEIC" và nút Tải về;
- không tải bản gốc của tệp chưa xem; chỉ tải trước bản gốc của tệp ảnh kề bên;
- đóng trình chiếu thì trả focus về ô đã bấm;
- trang gọi thêm được nút riêng vào thanh trên, cạnh nút Tải về (chat thêm "Đưa vào tin nhắn", xem `SPEC-chat.md`).

## Màn hình `/media`

Menu "Kho media" trong nhóm chính (`order=50`, sau "Chat"; icon `image` thêm mới), cần `media.view`.

- **Đầu trang:** tiêu đề; nút "Loại" (D30, cần `media.manage`). Số liệu "1.234 tệp · 12,3 GB" nằm ở hàng lọc (D26).
- **Lọc:** nhóm nút Tất cả / Ảnh / Video; (D30) ô chọn Loại và Nguồn; ô tìm theo tên (không dấu, không phân biệt hoa thường;
  từ D31 là tên hiện tại); mới nhất trước.
- **Lưới:** ô vuông khoảng 160 px, tự giãn theo bề rộng; 60 ô mỗi trang, phân trang như các bảng khác.
- **Mỗi ô:** `media_thumb`; rê chuột thấy tên gốc và dung lượng.
- **Bấm ô:** trình chiếu trên toàn bộ kết quả của bộ lọc (không chỉ trang đang xem).
- **Trống:** "Kho chưa có tệp nào. Ảnh và video gửi trong Chat sẽ nằm ở đây."

## Hợp đồng cho module khác

```python
from app.modules.media.service import (
    MediaItem,
    NotMediaError,
    get_items,
    open_original,
    store_file,
    viewer_entry,
)

item = store_file(
    db, settings, source_stream, original_name="a.jpg", source="incoming", created_by_id=None
)
# Trả MediaItem. Đã có cùng sha256 thì trả tệp cũ, không ghi thêm.
# Không phải ảnh/video → NotMediaError; không để lại tệp tạm.

items = get_items(db, [3, 7, 9])  # dict id → MediaItem; id không có thì không có trong dict
path, mime = open_original(settings, item)  # đường dẫn tệp gốc để module gửi đọc
entry = viewer_entry(item)
# dict dùng cho macro media_thumb và trình chiếu: id, kind, format, previewable, name, size_bytes,
# width, height, duration_ms, thumb_status, thumb_url, file_url, download_url, created_at
```

Phía trình duyệt (`static/js/media.js`):

```js
const job = Media.upload(file, { source: "paste", onProgress: (sent, total) => {} });
job.abort(); // hủy; server xóa tệp tạm
const entry = await job.done; // viewer_entry, sau khi đã tạo và gửi ảnh đại diện (hoặc biết là không tạo được)

Media.openViewer({ entries, startId, actions }); // entries: mảng viewer_entry hoặc URL trả mảng đó
// actions (không bắt buộc): [{ label, icon, onClick(entry) }], hiện cạnh nút Tải về
```

## Tech Stack bổ sung

Không thêm thư viện Python hay JS.

- Nhận biết định dạng bằng bảng chữ ký byte tự viết (`sniff.py`).
- Ảnh đại diện vẽ bằng `<canvas>` của trình duyệt.
- Trả tệp bằng `FileResponse` của Starlette 1.11 (đã hỗ trợ Range).
- Thêm vài icon Lucide (`image`, `film`, `download`, `paperclip`, `send`, `message-circle`...) vào `static/icons`, giống các
  icon đã có.

Không thêm biến môi trường; thư mục theo `SC_DATA_DIR` có sẵn.

## Commands

Theo `SPEC-core.md`, không thêm lệnh.

## Code Style

Theo `SPEC-core.md`. Riêng `media`:

- Bảng chữ ký là dữ liệu, không phải chuỗi `if`:

  ```python
  SIGNATURES: tuple[Signature, ...] = (
      Signature("jpeg", "image", offset=0, magic=b"\xff\xd8\xff"),
      Signature("png", "image", offset=0, magic=b"\x89PNG\r\n\x1a\n"),
      Signature("webm", "video", offset=0, magic=b"\x1a\x45\xdf\xa3", doctype=b"webm"),
  )
  ```

- MP4, MOV, 3GP, HEIC, AVIF cùng hộp `ftyp`; phân biệt bằng "major brand" và danh sách brand tương thích.
- JS thuần, không bước build, gắn sự kiện qua thuộc tính `data-*` như `app.js`; chữ hiện cho người dùng viết tiếng Việt.

## Project Structure

```
app/modules/media/
  __init__.py          → register(app): route, menu, quyền, dọn tệp tạm lúc khởi động
  permissions.py       → media.view, media.upload
  models.py            → MediaItem
  sniff.py             → nhận biết định dạng từ byte đầu
  storage.py           → đường dẫn trong <SC_DATA_DIR>/media, ghi tạm rồi đổi tên, dọn tệp tạm
  service.py           → store_file, lưu ảnh đại diện, tìm/lọc, thống kê, get_items, open_original, viewer_entry
  routes.py
  templates/media/     → trang kho, lưới, _macros.html (media_thumb), khung trình chiếu
app/web/static/js/media.js
app/web/static/css/app.css  → thêm phần media (ô, lưới, trình chiếu)
migrations/versions/00NN_media.py
tests/unit/media/, tests/integration/media/
tests/fixtures/media/  → ảnh và video mẫu nhỏ, mẫu đầu tệp từng định dạng, tệp giả (PDF, SVG, .txt đổi đuôi .jpg)
```

## Testing Strategy

- **Unit:**
  - `sniff`: mỗi định dạng ở giả định 3 nhận đúng từ đầu tệp mẫu; phân biệt MP4, MOV, 3GP, HEIC, AVIF theo brand `ftyp`;
    SVG, PDF, văn bản, zip, tệp rỗng, tệp quá ngắn đều bị từ chối
  - `storage`: đường dẫn luôn nằm trong `<SC_DATA_DIR>/media`; `sha256` không hợp lệ (`..`, `/`, sai độ dài) bị từ chối
  - tên gốc: bỏ đường dẫn và ký tự điều khiển, cắt 255 ký tự, giữ đuôi; tên ảnh dán đúng dạng
- **Integration:**
  - tải ảnh lên → 201, tệp nằm đúng chỗ, `sha256` khớp; tải lại → `existed: true`, không thêm dòng
  - PDF, SVG, `.txt` đổi đuôi `.jpg` → 415, không còn tệp tạm
  - client ngắt giữa chừng → không còn tệp tạm, không thêm dòng
  - ổ đầy (giả lập `OSError` ENOSPC) → 507, không để lại tệp
  - ảnh đại diện: lần đầu → `ready`; lần hai → 409; body không phải WebP/JPEG hoặc quá 1 MB → 422; `thumb-unsupported`
  - `GET file` có header Range → 206, đúng đoạn byte; `download` → `attachment` với `filename*` UTF-8
  - trang kho: lọc ảnh/video, tìm không dấu, phân trang, thống kê số tệp và dung lượng; `entries` cùng thứ tự với trang
  - dọn tệp tạm lúc khởi động
  - `store_file` từ code: trùng thì trả tệp cũ; không phải ảnh/video thì `NotMediaError`
  - quyền: không có `media.view` → 403 ở trang, thumb, file, download; chỉ có view → tải lên và gửi ảnh đại diện 403;
    thiếu CSRF → 403
- **e2e trên bench** (chung với chat, xem `SPEC-chat.md`): tệp gửi ở chat có trong `/media`; lọc Video; mở trình chiếu, lướt,
  tải về đúng tên gốc.
- **Phần JS** (tạo ảnh đại diện, tiến trình, trình chiếu) kiểm bằng e2e; repo chưa có bộ test JS riêng và v1 không thêm.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho media)

- **Luôn làm:**
  - nhận biết định dạng bằng nội dung tệp
  - kiểm tra mọi đường dẫn nằm trong `<SC_DATA_DIR>/media` trước khi đọc, ghi
  - ghi qua tệp tạm rồi đổi tên, để không bao giờ có tệp gốc dở dang
  - trả tệp gốc kèm `nosniff` và `Content-Security-Policy: sandbox`
- **Hỏi trước:**
  - thêm ffmpeg, Pillow hay bất kỳ xử lý ảnh/video nào trên server
  - cho phép xóa tệp
  - nhận thêm loại tệp (SVG, PDF...) hoặc đặt giới hạn dung lượng
- **Không bao giờ:**
  - sửa, nén hay đổi định dạng tệp gốc
  - lưu nhị phân vào SQLite
  - dựa vào tên tệp hay `Content-Type` của trình duyệt để quyết định loại tệp
  - ghi ra ngoài `<SC_DATA_DIR>/media`

## Success Criteria

1. Gửi qua chat một ảnh JPEG khoảng 30 MB và một video MP4 trên 1 GB (kiểm tay trên bench): cả hai vào kho, có tiến trình lúc
   tải, `sha256` khớp tệp gốc, có ảnh đại diện; video hiện thời lượng.
2. Gửi lại đúng ảnh đó: kho vẫn chỉ có 1 dòng.
3. Tệp PDF, SVG, `.txt` đổi đuôi `.jpg` đều bị từ chối "Chỉ nhận ảnh và video", không còn tệp tạm trên volume.
4. Ảnh HEIC và video AVI vào được kho, hiện ô biểu tượng kèm tên định dạng, tải về đúng tệp.
5. Trang `/media`: lọc, tìm, phân trang; trình chiếu lướt qua toàn bộ kết quả lọc; video phát và tua được; tải về đúng tên gốc,
   nội dung giống hệt tệp gốc.
6. Người không có `media.view` không thấy menu "Kho media" và bị 403 ở mọi route đọc; người chỉ có view không tải lên được.
7. Gate xanh, coverage ≥ 80%; e2e (các module trước + media + chat) xanh trên bench.

## Open Questions

Không còn. Hai câu đã chốt ngày 2026-12-25, đều theo đề xuất:

1. "Cả 2 nơi đều có chức năng tải xuống máy" là ô ảnh đại diện trong khung chat (nút Tải về khi rê chuột) và trình chiếu; trang
   kho cũng có cả hai.
2. Ảnh đại diện do trình duyệt tạo (giả định 6), không thêm ffmpeg ở v1. Video định dạng lạ (AVI, WMV, MOV mã HEVC) chỉ hiện
   biểu tượng kèm tên định dạng. Thêm ffmpeg sau này là việc phải hỏi trước.
