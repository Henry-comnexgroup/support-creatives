# Spec: sửa đổi D36 — chat tạo ảnh tham chiếu bằng Muse, dùng lại ảnh đó để tạo video

Trạng thái: **đã duyệt** ngày 2026-12-26. Người dùng trả lời "duyệt", tức nhận mọi đề xuất ở câu hỏi mở 1–6. Câu 7 (thêm Gmail
còn lượt) là việc của người dùng, còn mở. **Code xong T1–T12** (2026-12-26), đã lên bench (`main` local `9c9b7de`). Tiêu chí 4 và 5 chưa kiểm được vì không còn Gmail nào còn lượt video (E1); xem `tasks/d36-todo.md`.

Plan: `tasks/d36-plan.md`, task ở `tasks/d36-todo.md`. Nhánh `vu-diep/muse-image` cắt từ `vu-diep/mcp` (`92ff160`), migration
`0015_muse_image`. Đây là ngoại lệ đã duyệt cho luật "cắt từ origin/main", vì code Muse và MCP chưa lên origin/main. PR đi sau PR
muse và PR MCP.

Nguồn: người dùng yêu cầu test hội thoại 9 trên bench (http://localhost:8000/chat/9) theo ba bước, "nếu có lỗi thì ghi nhận lại
rồi lên spec và plan để sửa":

1. chat tạo ảnh tham chiếu một phụ nữ có tuổi mặc áo lót;
2. từ ảnh tham chiếu đó tạo một video quảng cáo: người phụ nữ mặc áo lót review công dụng của áo;
3. tải lên một ảnh trong `D:\anh-test` rồi làm lại bước 2.

Sửa đổi module `muse-bridge` (D32), `tool-muse` và `chat`, không thêm module. Quy ước chung theo `SPEC-core.md`; phần gửi/nhận
theo `SPEC-muse-bridge.md`; `tool-muse` theo `SPEC-tool-muse.md`. Spec này chỉ ghi phần thay đổi. Spec `tool-muse` xếp "thêm lại
tạo ảnh" và "đổi mẫu câu lệnh gửi Muse" vào nhóm **Hỏi trước**: spec này chính là câu hỏi đó.

## Kết quả test 2026-12-26 (bench, hội thoại 9)

Điều kiện: bench `main` local ở `1076738`. Lúc bắt đầu Docker Desktop đang tắt; đã bật lại, app và tool-muse đều healthy.
Hội thoại 9 đã chọn Gmail #6 ("sẵn sàng"), khung 9:16. Bench chỉ có hai Gmail trong profile: #1 và #6. Script Playwright
và ảnh chụp nằm ngoài repo (chat-scratch `chat9/`).

| Bước | Thao tác | Kết quả | Đánh giá |
|---|---|---|---|
| 1 | Gõ "Tạo giúp tôi ảnh tham chiếu một phụ nữ có tuổi mặc áo lót", Enter | Tin sang tool-muse. Khoảng 50 giây sau: "Gửi lỗi: … đã hết lượt video tuần này, dùng lại từ 02/01 05:35". Log tool-muse cho thấy Muse trả lời "Generating your 10-second vertical video now", rồi báo "weekly video generation limit" | **Lỗi L1**, kèm **E1** |
| 2 | Gõ "Từ ảnh tham chiếu tạo ra 1 video quảng cáo …", không đính ảnh | Báo ngay cùng câu hết lượt, không gọi tool-muse | Đúng spec D32. **Thiếu sót L2** |
| 3 | "+" → "Chọn từ máy" `test1.png` → "Đưa vào tin nhắn" → gõ lại prompt bước 2 | Tải lên được (1 tệp `done`), bong bóng hiện ảnh. Tin báo ngay cùng câu hết lượt | Đường tải lên đúng. Chưa kiểm được video ra (E1) |

Danh sách lỗi:

- **E1 (môi trường, không sửa code): không còn Gmail nào còn lượt video tuần.** Gmail #1 hết lượt tới 01/01 23:03; Gmail #6
  vừa hết ở bước 1, tới 02/01 05:35. Vì vậy chưa kiểm được video thật cho bước 2 và 3. Đây vẫn là cổng S3 còn mở từ 25/12.
  Cách xử lý: người dùng thêm Gmail còn lượt qua ô nhập Gmail + proxy (D35).
- **L1: chat không tạo được ảnh.** Mọi tin gửi Muse đều thành việc tạo video. tool-muse bọc chữ người dùng vào `VIDEO_TEMPLATE`
  ("Generate a video: duration 10 seconds … Video brief: <chữ>"), và chỉ biết tải thẻ video về. Nếu Gmail còn lượt, bước 1 sẽ ra
  một video 10 giây. Bước 2 không dùng video đó làm tham chiếu được, vì bridge từ chối video ("Muse chỉ nhận ảnh tham chiếu").
  Nên luồng ảnh → video hiện không làm được. TOOL-MUSE gốc có sẵn phần tạo ảnh: `generate_images`, `IMAGE_TEMPLATE`, đọc thẻ
  `hatch-chat-attachment-presentation-image`, ra webp 1152×2048. Bản rút gọn đã bỏ phần này.
- **L2: tin không mang ngữ cảnh của tin trước.** Mỗi tin chạy trong một thread Muse mới, chỉ kèm ảnh đính trong chính tin đó.
  "Từ ảnh tham chiếu …" mà không đính ảnh thì vẫn gửi đi như tạo video chỉ từ chữ, và không có gì báo cho người dùng biết.
  Hiện đã có cách dùng lại ảnh, nhưng phải đi vòng: bấm ảnh → trình chiếu → "Đưa vào tin nhắn".
- **L3 (nhỏ): chữ trong ô chọn Gmail bị cắt** ("… · hết lượt tuầ"). Câu đầy đủ chỉ có ở dòng cảnh báo bên dưới.
- **L4 (nhỏ): câu hết lượt luôn bảo "Chọn Gmail khác rồi bấm Gửi lại"**, kể cả khi không còn Gmail nào dùng được. Người dùng bị
  đẩy đi vòng vòng.

Những chỗ chạy đúng: báo hết lượt nhanh (khoảng 50 giây, trước đây khoảng 25 phút); gửi bằng Gmail đang hết lượt thì báo ngay mà
không tới tool-muse; giờ hiện theo giờ Việt Nam; modal thêm ảnh tải lên được.

## Objective

Người dùng làm trọn ba bước trong một hội thoại chat:

1. chọn **Loại = Ảnh**, gõ mô tả → nhận về một ảnh (tin nhận bên trái), ảnh vào kho media;
2. di chuột lên ảnh vừa nhận → bấm **"Dùng làm ảnh tham chiếu"** → ảnh nằm sẵn trong ô nhập; chọn **Loại = Video**, gõ prompt →
   nhận về video dùng ảnh đó;
3. hoặc tải ảnh của mình lên rồi làm bước 2 (đã chạy được, chỉ cần Gmail còn lượt).

Cùng lúc sửa L3, L4 cho đỡ rối khi hết lượt.

**Ngoài phạm vi:** nhớ ngữ cảnh giữa các tin (gửi tiếp vào thread Muse cũ); tự đoán ảnh hay video từ chữ; tạo nhiều ảnh một lần;
sửa ảnh trong app; tự chuyển sang Gmail khác khi hết lượt.

## Giả định (sửa nếu sai)

1. **Chọn loại bằng ô "Loại" trên bộ chọn** (Video mặc định / Ảnh), lưu theo hội thoại như ô Khung. Không đoán từ chữ: app không
   có AI, và đoán bằng regex dễ sai.
2. **Một tin loại Ảnh ra đúng 1 ảnh**, theo Khung đang chọn (9:16 / 16:9 / 1:1). Câu gửi Muse lấy theo `IMAGE_TEMPLATE` của bản gốc:
   "Generate 1 image, aspect ratio 9:16 (vertical portrait). Do not ask questions and do not answer with text only: generate now
   and send the image file here.\nImage brief: <chữ>".
3. **Tin loại Ảnh cũng nhận 0–9 ảnh tham chiếu**, cùng luật với video, và kèm `REFS_NOTE` như video. S5 (2026-12-26) cho thấy Muse
   dùng được ảnh kèm khi tạo ảnh. Riêng ảnh kèm có người mặc đồ lót thì bộ lọc an toàn của Muse chặn, kể cả ảnh do chính Muse tạo
   (xem `tasks/d36-spike.md`).
4. **Ảnh nhận về** lưu bằng `media.service.store_file(source="incoming")`, tên `muse-<mã hội thoại>-<mã tin>.<webp|png|jpg>` (định
   dạng theo `Content-Type` Muse trả). Tin nhận có chữ "Ảnh Muse · 9:16 · <email>", `external_id = "<mã việc>-image"`.
5. **Lỗi của việc tạo ảnh** đi qua đúng bảng lỗi D32 (cookie hết hạn, hết lượt tuần, hết lượt theo thời gian, lỗi khác).
   - S5 thấy lượt ảnh tách khỏi lượt video: nick hết lượt video vẫn tạo được ảnh. Vì vậy với việc ảnh, câu báo hết lượt nói "lượt
     ảnh".
   - Mốc nghỉ hết lượt **video** ở `muse-login` không chặn việc ảnh: gửi tin loại Ảnh bằng Gmail đang nghỉ video vẫn đi tool-muse.
     Ở tool-muse, việc ảnh không bị chặn vì nick đang nghỉ (409); hết lượt ảnh thì báo theo việc đó.
   - Chưa gặp câu giới hạn ảnh nào, nên chưa thêm mẫu quota mới.
   - **Câu chặn an toàn** của Muse ("… blocked the request on its safety check …") tính là từ chối (`refusal`), không tự tạo lại.
     Dưới tin ghi "Muse từ chối: bộ lọc an toàn chặn yêu cầu này. Đổi mô tả hoặc ảnh kèm rồi gửi lại." Áp dụng cho cả video.
6. **"Dùng làm ảnh tham chiếu"**: nút hiện khi di chuột lên ảnh trong mọi tin (gửi hay nhận), cần `media.upload`, như "Đưa vào tin
   nhắn" của trình chiếu. Nút gắn tệp đã có trong kho vào ô nhập, không tải lại. Không tự gắn ảnh của tin trước.
7. **Tin Muse loại Video không đính ảnh** vẫn gửi được (D32 giữ nguyên), nhưng ghi chú dưới tin ghi "Không kèm ảnh tham chiếu: Muse
   tạo video chỉ từ chữ". Câu này cố định, không dò chữ người dùng.
8. **L3:** chữ trong ô chọn rút gọn, ví dụ "a@… · hết lượt tới 02/01" hay "a@… · sẵn sàng". Câu đầy đủ vẫn ở dòng cảnh báo, và hiện
   khi rê chuột (`title`).
9. **L4:** nếu ngoài Gmail đang chọn không còn Gmail nào dùng được (không hết lượt, không mờ), câu hết lượt đổi phần cuối thành
   "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại." (sửa khi code T8: **không có link**
   `/gmail`, vì câu lỗi dưới tin là chữ thường, và Thành viên (D27) không vào được trang Gmail).
10. **Spike S5 đã làm** (2026-12-26, `tasks/d36-spike.md`):
    - tạo ảnh chỉ từ chữ chạy được trên Gmail #6 (đã hết lượt video), khoảng 16 giây;
    - ảnh trong thẻ chỉ là bản xem trước 498×885. Bản đầy đủ 1152×2048 nằm trong hộp xem ảnh mở bằng nút "Open generated image",
      nên tool-muse lấy ảnh từ hộp đó.

    Bước 1 của người dùng kiểm thật được ngay. Bước 2 và 3 vẫn cần Gmail còn lượt video (E1).

## Thay đổi theo module

**`tool-muse`:**

- `POST /jobs` nhận thêm `kind`: `"video"` (mặc định, như cũ) hoặc `"image"`. Với `image`: không cần `duration`, và `ratio` theo
  `RATIOS` như video.
- Engine gửi `IMAGE_TEMPLATE` (thêm `REFS_NOTE` khi có ảnh kèm). Engine chờ thẻ ảnh mới thay vì thẻ video, rồi đọc blob trong trang
  ra tệp. Phần chờ, nhắc, nhận biết quota/đăng xuất/từ chối dùng chung với video. Gốc: `generate_images` và `_Job(..., "image",
  60 + 30 * count, NUDGE_IMAGE_TEXT …)` trong `backend/engines/muse.py` của TOOL-MUSE.
- `GET /jobs?ids=` trả thêm `kind`. Kết quả tải ở `GET /jobs/{id}/file`, trả đúng `Content-Type`. `GET /jobs/{id}/video` giữ làm
  tên cũ cho việc video, để bridge đang chạy không gãy giữa hai bản.
- `ack` xóa cả tệp ảnh.

**`muse-bridge`:**

- Bộ chọn có thêm ô **Loại** (Video / Ảnh) cạnh ô Khung. `POST /muse/conversations/{id}` nhận `kind`.
- `service` gửi `kind` của hội thoại tại lúc gửi. Bản ghi `muse_jobs` lưu `kind`, để vòng theo dõi biết tải gì sau khi app khởi động
  lại. "Gửi lại" dùng loại **đang chọn**, như Gmail và Khung (D32 giả định 9).
- `worker` khi xong: tải `/jobs/{id}/file`, rồi đặt tên và gọi `add_incoming` theo giả định 4.
- `errors`: câu "hết lượt ảnh" nếu S5 thấy cần (giả định 5); câu cuối của L4 (giả định 9).
- Ghi chú "Không kèm ảnh tham chiếu …" (giả định 7).

**`chat`:**

- Nút "Dùng làm ảnh tham chiếu" trên ô ảnh của tin (giả định 6). Nút dùng lại đường "Đưa vào tin nhắn" đã có (gắn `media_id` vào ô
  nhập ở trạng thái `done`).

**`mcp`** (thêm khi lập plan, vì nhánh này xếp trên MCP):

- `set_conversation_muse` nhận thêm `kind` (không bắt buộc, bỏ trống thì giữ loại đang lưu). Kết quả trả về có `kind`.
- `generate_video` luôn gửi loại Video, kể cả khi hội thoại được chỉ định đang để Ảnh. Nếu không sửa, tool tên "tạo video" sẽ ra ảnh.
- Không thêm tool `generate_image` (hỏi trước).

## Dữ liệu (migration mới)

- `muse_conversations.kind`: `video` / `image`, mặc định `video` (hội thoại cũ thành Video), có `CHECK`.
- `muse_jobs.kind`: như trên.
- `muse_jobs.video_media_id` đổi tên thành `result_media_id` (giữ khóa ngoại), vì cột này giờ chứa cả ảnh.

**Số migration:** `0015_muse_image`, `down_revision = "0014"` (của MCP), theo câu trả lời câu 5.

## Tech Stack, Commands, Project Structure

Không thêm thư viện. Lệnh theo `SPEC-core.md` (gate: `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest --cov`)
và `SPEC-tool-muse.md` (`uv run --directory tools/tool-muse pytest`, ruff riêng). File chạm tới:

```
tools/tool-muse/tool_muse/engine/muse.py      → IMAGE_TEMPLATE, chờ thẻ ảnh, đọc blob ảnh
tools/tool-muse/tool_muse/runner.py, server.py → kind trong việc, /jobs/{id}/file, ack xóa ảnh
app/modules/muse_bridge/{models,service,worker,errors,routes}.py, templates/muse_bridge/_picker.html
app/modules/chat/                             → nút "Dùng làm ảnh tham chiếu" (template + chat.js)
app/modules/mcp/tools/muse.py, shapes.py → kind (mục mcp)
migrations/versions/0015_muse_image.py
```

## Code Style

Theo `SPEC-core.md` và `SPEC-muse-bridge.md`. Mọi câu báo vẫn đi qua `errors.py`. Loại việc là một hằng, không dùng chuỗi rời:

```python
class MuseKind(StrEnum):
    VIDEO = "video"
    IMAGE = "image"


def result_name(conversation_id: int, message_id: int, kind: MuseKind, content_type: str) -> str:
    """The file name a finished job is stored under: muse-<conversation>-<message>.<ext>."""
    ext = "mp4" if kind is MuseKind.VIDEO else IMAGE_EXT.get(content_type, "webp")
    return f"muse-{conversation_id}-{message_id}.{ext}"
```

## Testing Strategy

- **Unit (`tool-muse`):** `IMAGE_TEMPLATE` ghép đúng khung, hướng và `REFS_NOTE`; `POST /jobs` từ chối `kind` lạ; việc `image` không
  đòi `duration`; `ack` xóa tệp ảnh; câu giới hạn ảnh (nếu S5 có) được nhận là `quota`.
- **Unit (bridge):** `errors` cho câu hết lượt ảnh và câu L4; `result_name` theo `Content-Type`; nhãn rút gọn của bộ chọn (L3).
- **Integration (bridge, tool-muse giả):**
  - Loại Ảnh: `/jobs` có `kind: "image"`; xong thì ảnh vào kho (`source=incoming`), tin nhận có ảnh, tin gửi `sent`, đã gọi `ack`;
  - app khởi động lại giữa chừng: vẫn tải đúng loại;
  - Gửi lại sau khi đổi Loại thì dùng loại mới;
  - hội thoại cũ mặc định Video;
  - tin Video không đính ảnh có ghi chú của giả định 7.
- **e2e (bench, không gửi thật):** ô Loại có trên bộ chọn và lưu lại sau khi tải lại trang; nút "Dùng làm ảnh tham chiếu" gắn ảnh
  vào ô nhập (ô tệp `done`, không có request tải lên mới). Gửi thật chỉ chạy khi có `SC_E2E_MUSE_GMAIL`, như D32.
- **Trên bench (người dùng xem):** làm lại ba bước ở đầu spec bằng một Gmail còn lượt.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - spike S5 trước khi code tool-muse;
  - gate xanh trước mỗi commit;
  - không đưa email, IP hay cookie của bench vào spec, test hay log, vì repo là public (bản này gọi Gmail theo số).
- **Hỏi trước:**
  - đổi mẫu câu lệnh video (D36 chỉ thêm mẫu ảnh);
  - tạo nhiều ảnh một lần;
  - gửi tiếp vào thread Muse cũ để giữ ngữ cảnh;
  - đổi số migration của nhánh MCP.
- **Hỏi trước (thêm):** tool MCP `generate_image`.
- **Không bao giờ:**
  - tự chuyển Gmail;
  - tự gửi lại khi hết lượt hay bị từ chối;
  - push `main`;
  - dùng hết lượt của Gmail để chạy e2e mà người dùng không bật.

## Success Criteria

1. Bộ chọn có ô Loại (Video / Ảnh). Hội thoại cũ là Video. Chọn Ảnh rồi tải lại trang thì vẫn là Ảnh.
2. Loại Ảnh, Gmail còn lượt: gửi câu của bước 1 thì trong vài phút có tin nhận bên trái kèm **1 ảnh** đúng khung. Ảnh có trong
   `/media` với nguồn "nhận về". Dưới tin gửi có ghi chú tiến độ.
3. Di chuột lên ảnh đó, bấm "Dùng làm ảnh tham chiếu": ảnh nằm trong ô nhập, không tải lên lại.
4. Đổi sang Video, gửi câu bước 2 kèm ảnh đó: tool-muse nhận 1 ảnh tham chiếu, video 10 giây về (cần Gmail còn lượt video).
5. Bước 3 với `D:\anh-test\test1.png`: video về.
6. Tin Video không kèm ảnh hiện ghi chú "Không kèm ảnh tham chiếu …".
7. Hết lượt ảnh hoặc video: câu báo đúng loại, đúng mốc giờ Việt Nam. Khi không còn Gmail nào dùng được thì câu nói đúng như vậy
   (L4).
8. Chữ trong ô chọn Gmail không bị cắt ở độ rộng 1440 px (L3).
9. Gate của repo và của tool-muse xanh; e2e bench xanh; log app và tool-muse không có cookie, token hay data URL.

Tiêu chí 2, 4 và 5 cần Gmail còn lượt (E1). Code xong mà chưa có Gmail thì ghi rõ là chưa kiểm, không coi là xong.

## Open Questions

Đã trả lời ngày 2026-12-26: câu 1–6 theo đề xuất. Câu 7 còn chờ người dùng. Giữ nguyên các câu bên dưới để tra lại.


1. **Cách chọn ảnh hay video:** ô "Loại" trên bộ chọn, lưu theo hội thoại (đề xuất); hoặc nút gạt ngay ở ô nhập, chỉ áp dụng cho
   từng tin; hoặc tự đoán từ chữ ("tạo ảnh", "ảnh tham chiếu"). Cách đoán dễ sai.
2. **Số ảnh mỗi tin:** 1 (đề xuất), hay cho chọn 1–4 như bản gốc?
3. **Tin loại Ảnh có nhận ảnh tham chiếu không:** có, nếu S5 thấy Muse dùng được (đề xuất); hay chỉ nhận chữ?
4. **Dùng lại ảnh của tin trước:** nút "Dùng làm ảnh tham chiếu" bấm một lần (đề xuất); hay tự gắn ảnh nhận về gần nhất khi tin
   không đính ảnh? Tự gắn tiện hơn nhưng dễ gắn nhầm.
5. **Nhánh và migration:**
   - (a) **Đề xuất:** nhánh mới `vu-diep/muse-image` xếp trên `vu-diep/mcp`, migration `0015_muse_image`, PR đi sau PR muse và
     MCP. Không phải đổi số migration nào, và DB bench lên thẳng `0015`.
   - (b) Làm ngay trên `vu-diep/select-gmail-per-chat` (PR muse có luôn phần ảnh), dùng `0014`. Khi đó nhánh MCP phải đổi
     `0014_mcp` thành `0015`, và `alembic_version` của DB bench phải sửa tay.
6. **L3 và L4 làm chung D36** (đề xuất, mỗi việc nhỏ), hay tách riêng?
7. **E1:** anh/chị thêm Gmail còn lượt qua ô nhập D35 được không? Không có Gmail thì không kiểm được tiêu chí 2, 4, 5 và cổng S3.
