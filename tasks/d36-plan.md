# Plan: D36 — chat tạo ảnh bằng Muse, dùng lại ảnh đó để tạo video

Spec: `SPEC-amend-d36.md` (đã duyệt 2026-12-26). Task: `tasks/d36-todo.md`. Nhánh `vu-diep/muse-image`, cắt từ `vu-diep/mcp`
(`92ff160`), worktree `orca/workspaces/support-creatives/muse-image`.

Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt"). T1 xong (`tasks/d36-spike.md`).

## Tổng quan

Thêm loại việc "ảnh" chạy suốt từ bộ chọn tới tool-muse rồi quay về chat:

1. **Bộ chọn:** ô Loại (Video / Ảnh), lưu ở `muse_conversations.kind`.
2. **Lúc gửi:** `muse_jobs.kind` chép loại của hội thoại tại thời điểm gửi.
3. **tool-muse:** `POST /jobs {kind}` → engine gửi `IMAGE_TEMPLATE`, chờ thẻ ảnh, đọc blob ra tệp → `GET /jobs/{id}/file`.
4. **Bridge:** cất tệp vào kho, rồi thêm tin nhận có ảnh.

Kèm theo là các việc nhỏ hơn:

- nút "Dùng làm ảnh tham chiếu" trên ô ảnh của tin;
- ghi chú khi tin Video không kèm ảnh;
- sửa L3 (chữ bị cắt) và L4 (câu hết lượt);
- MCP giữ đúng nghĩa: `generate_video` luôn ra video.

## Quyết định kỹ thuật

1. **Bridge tải kết quả theo loại lưu trong việc**, không theo loại hiện tại của hội thoại. Người dùng có thể đổi Loại khi việc còn
   đang chạy, và app có thể khởi động lại giữa chừng. Còn "Gửi lại" dùng loại **đang chọn**, như Gmail và Khung (D32 giả định 9).
2. **tool-muse có một đường engine cho cả hai loại.** Code đã có sẵn chỗ để cắm:
   - `_Job` có tham số `want`;
   - `STATE_JS` đã đọc thẻ ảnh (`images`);
   - `_blob_to_file` đã có.

   Phần thêm vào:
   - ghép câu bằng `IMAGE_TEMPLATE`;
   - chọn thẻ ảnh thay thẻ video ở `_start`, vòng thăm và `_cards_of`;
   - `_finish` cho ảnh (đọc blob, đuôi tệp theo `Content-Type`);
   - thời gian chờ ước lượng cho ảnh (`60 + 30` giây như bản gốc).
3. **`GET /jobs/{id}/file` trả đúng `Content-Type`.** `/video` vẫn giữ cho việc video, để app bản cũ và tool-muse bản mới (hay ngược
   lại) không gãy trong lúc build lại bench.
4. **Ghi chú "không kèm ảnh tham chiếu" không cần cột mới.** Ghi chú này là phần đuôi gắn vào mọi ghi chú tiến độ của tin Video
   không có ảnh, và số ảnh tính từ tệp của chính tin đó.
5. **L4 tính lúc báo lỗi, ở `service`.** Gmail khác dùng được là Gmail có trong `options()`: không mờ, không đang nghỉ, không phải
   Gmail của việc này. `errors.py` vẫn giữ mọi câu chữ.
6. **Nút dùng lại ảnh chạy hoàn toàn ở trình duyệt.** Nút gọi `Chat.addEntry(entry)`, đúng hàm mà "Đưa vào tin nhắn" của trình
   chiếu đang dùng. Dữ liệu `entry` lấy từ ô ảnh (`data-entry`, như chế độ chọn của kho). Không có route mới và không tải lên lại.
7. **Migration `0015_muse_image`** (`down_revision = "0014"`):
   - thêm `kind` vào hai bảng, có `server_default 'video'` và `CHECK`;
   - đổi tên `muse_jobs.video_media_id` thành `result_media_id` bằng `ALTER TABLE … RENAME COLUMN` của SQLite. Cách này giữ khóa
     ngoại, không phải dựng lại bảng như `0011`.

   `downgrade` làm ngược lại. `test_migrations` đã kiểm lên/xuống và một head.
8. **Spike S5 làm trước mọi code** và chạy bằng script nháp ngoài repo:
   - chép vào container `tool-muse` của bench bằng `docker compose cp`;
   - chạy bằng `docker compose exec tool-muse xvfb-run -a python …`;
   - dùng chính engine và dữ liệu nick `gmail-6` đã có trong tool-muse.

   Script không đụng DB của app và không đi qua bridge.

## Đồ thị phụ thuộc

```
T1 spike S5 ──┬─────────────► T3 engine ảnh (câu giới hạn ảnh, ảnh kèm)
              │                  ▲
              │   T2 API kind ───┘
              └─────────────► T6 gửi + nhận ảnh (luật ảnh kèm, câu "hết lượt ảnh")
T4 migration + model ─► T5 ô Loại ─► T6 ─┬─► T7 ghi chú không kèm ảnh
                                         ├─► T8 L3 + L4
                                         └─► T10 MCP
T9 nút "Dùng làm ảnh tham chiếu" (chỉ chat, độc lập)
T2…T10 ─► T11 tài liệu ─► T12 bench
```

T2–T3 (tool-muse), T4–T5 (bridge) và T9 (chat) không đụng nhau, chạy song song được. Plan vẫn làm tuần tự trong một phiên, vì mỗi
task phải qua gate (khoảng 10 phút) trước khi commit.

## Danh sách task

### Phần 0: Spike

- [x] T1: Spike S5 trên bench: Muse có tạo ảnh trên Gmail #6 (đã hết lượt video) không, câu giới hạn ảnh, ảnh kèm khi tạo ảnh (S)

### Checkpoint 0: sau T1

- [ ] Ghi kết quả vào `tasks/d36-spike.md`, rồi sửa giả định 3 và 5 của spec theo kết quả
- [ ] Muse từ chối hẳn việc tạo ảnh, hoặc kết quả khác hẳn spec: dừng, hỏi người dùng

### Phần 1: tool-muse làm được việc ảnh

- [x] T2: API: `kind` ở `POST /jobs`, `GET /jobs` trả `kind`, `GET /jobs/{id}/file`, `ack` xóa ảnh (S)
- [x] T3: Engine: ghép `IMAGE_TEMPLATE`, chờ thẻ ảnh, đọc blob ra tệp, nhận câu giới hạn ảnh (M)

### Checkpoint 1: sau T2–T3

- [x] `uv run --directory tools/tool-muse pytest` và ruff của tool-muse xanh; gate của repo xanh

### Phần 2: bridge, chat, MCP

- [x] T4: Migration `0015_muse_image` và model (`kind`, `result_media_id`) (S)
- [x] T5: Ô Loại trên bộ chọn, lưu theo hội thoại (S)
- [x] T6: Gửi việc ảnh và nhận ảnh về thành tin bên trái; Gửi lại theo loại đang chọn (M)
- [x] T7: Ghi chú "Không kèm ảnh tham chiếu" cho tin Video không có ảnh (XS)
- [x] T8: L3 nhãn ngắn trong ô chọn; L4 câu hết lượt khi không còn Gmail nào (S)
- [x] T9: Nút "Dùng làm ảnh tham chiếu" trên ô ảnh của tin (S)
- [x] T10: MCP: `set_conversation_muse(kind)`, `generate_video` luôn là Video (S)

### Checkpoint 2: sau T4–T10

- [ ] Gate xanh, coverage ≥ 80%; `uv run alembic heads` ra một head
- [ ] Không có email, IP hay cookie của bench trong diff (repo public)

### Phần 3: tài liệu và bench

- [ ] T11: Tài liệu: spec các module, `CAPABILITY-MAP.md`, README (S)
- [ ] T12: Bench: khóa, merge vào `main` local, build lại, e2e, làm lại ba bước của người dùng (M)

### Checkpoint 3: xong

- [ ] Success Criteria 1, 3, 6, 7, 8, 9 đạt trên bench
- [ ] Tiêu chí 2, 4, 5 đạt nếu có Gmail còn lượt. Không có thì ghi rõ là chưa kiểm, và không coi D36 là xong
- [ ] Người dùng xem trên bench; push và PR chỉ làm khi người dùng bảo

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Lượt ảnh dùng chung với lượt video, nên Gmail #6 cũng không tạo được ảnh | Cao (chặn kiểm thật) | S5 biết ngay từ đầu. Code vẫn làm với tool-muse giả; tiêu chí 2, 4, 5 chờ Gmail mới (E1) |
| Muse trả lời bằng ảnh kèm câu hỏi ("Want me to…?"), hoặc đòi duyệt công cụ | Trung bình | Dùng lại `NUDGE_IMAGE_TEXT` của bản gốc và đường nhắc, duyệt sẵn có của video. S5 ghi lại câu Muse trả |
| Thẻ ảnh không có nút Download, blob hết hạn khi tab đóng | Trung bình | Đọc blob ngay trong tab đang mở thread, như bản gốc. Không đọc được thì thăm lại, giống "Đang nạp video" |
| SQLite `RENAME COLUMN` đụng chỉ mục hay khóa ngoại | Thấp | SQLite ≥ 3.25 tự sửa tham chiếu. `test_migrations` lên/xuống trên DB có dữ liệu mẫu |
| Ổ D còn khoảng 2,4 GB: build lại app và tool-muse ở T12 có thể làm đầy ổ | Cao | Đo `(Get-PSDrive D).Free` trước khi build. Dưới 3 GB thì dọn build cache của mình trước, vẫn thiếu thì hỏi người dùng |
| Merge vào bench `main` đụng `CAPABILITY-MAP.md`, vì D34/D35 đã thêm dòng vào bảng quyết định trên bench | Trung bình | D36 ghi thành mục riêng sau mục D33, và thêm dòng ở cuối bảng tài liệu, không chèn vào bảng quyết định. Vẫn đụng thì dừng, hỏi người dùng (luật một bench) |
| Spike gửi tin thật trên Gmail #6 khi runner của tool-muse đang chạy lô trên cùng nick | Thấp | Trước khi chạy, xem log tool-muse không có lô đang chạy trên `gmail-6`, và giữ khóa bench suốt spike |

## Câu hỏi mở

- E1: chờ người dùng thêm Gmail còn lượt (câu 7 của spec). Không chặn code, chỉ chặn tiêu chí 2, 4, 5.
