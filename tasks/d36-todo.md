# Todo: D36 — chat tạo ảnh bằng Muse, dùng lại ảnh để tạo video

Plan: `tasks/d36-plan.md`. Spec: `SPEC-amend-d36.md`. Nhánh `vu-diep/muse-image`, cắt từ `vu-diep/mcp` (`92ff160`).

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`. Task chạm `tools/tool-muse`
chạy thêm `uv run --directory tools/tool-muse pytest -q ; uv run --directory tools/tool-muse ruff check . ; uv run --directory
tools/tool-muse ruff format --check .`

Trước mỗi commit: soát diff, không để email, IP, cookie hay token của bench lọt vào (repo public).

## Phần 0: Spike

- [x] **T1: Spike S5 trên bench** (S): kết quả ở `tasks/d36-spike.md`
  - Acceptance:
    - trả lời được ba câu, chạy trên nick `gmail-6` của tool-muse bench (đã hết lượt video):
      - (a) gửi `IMAGE_TEMPLATE` chỉ có chữ thì Muse có trả thẻ ảnh không;
      - (b) nếu không, Muse trả câu gì; câu đó có phải câu giới hạn không, và nằm trong `QUOTA_STRONG_RE` hiện có không;
      - (c) gửi `IMAGE_TEMPLATE` + `REFS_NOTE` kèm `D:\anh-test\test1.png` thì ảnh ra có giữ người, áo trong ảnh không;
    - mỗi lần ghi lại: thời gian tới khi có kết quả, định dạng và kích thước ảnh, câu trả lời của Muse (đã cắt bí mật);
    - kết quả ghi vào `tasks/d36-spike.md`; giả định 3 và 5 của spec được sửa theo đó.
  - Cách làm:
    - lấy khóa `~/.claude/bench-locks/support-creatives`;
    - xem `docker compose logs tool-muse` không có lô đang chạy trên `gmail-6`;
    - script nháp đặt ở chat-scratch (không vào repo), `docker compose cp` vào `/tmp` của container `tool-muse`, rồi chạy
      `docker compose exec tool-muse xvfb-run -a python /tmp/s5.py`;
    - script dùng engine Muse và cookie, proxy của nick có sẵn trong `/data`: `_open` → `_fresh_thread` → (`_attach`) → `_send`,
      sau đó hỏi `_state` tối đa 5 phút, và lưu thẻ ảnh bằng `_blob_to_file`;
    - xong thì xóa tệp nháp trong container và trả khóa.
  - Verify:
    - `tasks/d36-spike.md` có kết quả (a), (b), (c);
    - ảnh tạo ra (nếu có) cho người dùng xem bằng đường dẫn ngoài repo;
    - không có email hay IP trong tệp.
  - Files: `tasks/d36-spike.md`, `SPEC-amend-d36.md`
  - Dependencies: không

### Checkpoint 0

- [ ] Muse từ chối hẳn việc tạo ảnh, hoặc S5 khác hẳn spec: dừng, báo người dùng. Ngoài trường hợp đó thì làm tiếp.

## Phần 1: tool-muse

- [x] **T2: API việc ảnh** (S)
  - Acceptance:
    - `POST /jobs` nhận `kind` (`video` mặc định, hoặc `image`). Loại khác thì 400 "Loại chỉ nhận video, image". Việc `image` bỏ
      qua `duration`. `ratio` và ảnh kèm kiểm như video;
    - `GET /jobs?ids=` trả `kind`; `result` của việc ảnh có `file`, `path`, `width`, `height`, `contentType`;
    - `GET /jobs/{id}/file` gửi tệp kết quả với `Content-Type` đúng (`video/mp4`, `image/webp`, `image/png`, `image/jpeg`).
      `GET /jobs/{id}/video` vẫn chạy như cũ cho việc video;
    - `ack` xóa tệp kết quả của cả hai loại;
    - `start_batch` chuyển `kind` của việc vào task của engine (bỏ `"kind": "video"` cố định);
    - (theo S5) lượt ảnh tách khỏi lượt video:
      - hết lượt video (`cool.kind == "quota"`) không chặn việc ảnh, cả ở `POST /jobs` (409) lẫn ở vòng xếp lượt;
      - hết phiên (`logout`) vẫn chặn cả hai loại;
      - việc ảnh hết lượt thì ghi `acc["imageCool"]` (cùng dạng `cool`), chỉ chặn việc ảnh;
      - `GET /accounts/{id}` trả thêm `imageLimit`.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_server.py tests/test_runner.py -q`; gate tool-muse xanh
  - Files: `tools/tool-muse/tool_muse/runner.py`, `tools/tool-muse/tool_muse/server.py`, `tools/tool-muse/tests/test_server.py`,
    `tools/tool-muse/tests/test_runner.py`
  - Dependencies: không

- [x] **T3: Engine tạo ảnh** (M): kiểm thật trên bench 26/12 (gmail-6, code chép vào /tmp của container): chữ → webp 1152×2048 sau ~30 s; kèm `test1.png` → `refusal` "bộ lọc an toàn", không tạo lại
  - Acceptance:
    - (theo S5) lấy ảnh đầy đủ: bấm `Open generated image …` của thẻ, lấy `<img>` lớn nhất trong `[role="dialog"]`, đọc blob,
      rồi Escape. Không lấy được thì dùng ảnh của thẻ và ghi log;
    - (theo S5) câu chặn an toàn ("blocked the request on its safety check", "safety check/filter") là `refusal`, và được xét
      trước `TOOLFAIL_RE` trong `reply_kind`. Runner báo "Muse từ chối: bộ lọc an toàn chặn yêu cầu này." và không tạo lại;
    - `IMAGE_TEMPLATE` lấy từ bản gốc: "Generate 1 image, aspect ratio {ratio}{orient}. … Image brief: {prompt}". Có ảnh kèm thì
      thêm `REFS_NOTE` (nếu S5 (c) cho thấy Muse dùng được ảnh kèm). `_compose` chọn mẫu theo `task["kind"]`. `_brief_marker` tìm
      cả "Image brief:";
    - với việc ảnh:
      - `_start` lấy baseline từ `images` và tạo `_Job(..., want="image", expect=90 (+60 khi có ảnh kèm), NUDGE_IMAGE_TEXT …)`;
      - vòng thăm và `_cards_of` chọn thẻ ảnh khi `job.want == "image"`;
      - `_finish` đọc blob (`_blob_to_file`), đặt đuôi theo `Content-Type`, trả `contentType`, `width`, `height`;
    - câu giới hạn ảnh S5 tìm được (nếu có) thêm vào `QUOTA_STRONG_RE`, kèm test ở `test_quota.py`;
    - việc video chạy y như trước; test cũ không phải sửa.
  - Verify: `uv run --directory tools/tool-muse pytest tests/test_engine_pure.py tests/test_quota.py -q`; gate tool-muse xanh;
    `docker compose exec tool-muse xvfb-run -a python -m tool_muse selfcheck` vẫn chạy (kiểm ở T12)
  - Files: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_engine_pure.py`,
    `tools/tool-muse/tests/test_quota.py`
  - Dependencies: T1, T2

### Checkpoint 1

- [x] Gate tool-muse và gate repo xanh (`bc9c4b8`: 1790 passed, coverage 97,56%; tool-muse 107 passed)

## Phần 2: bridge, chat, MCP

- [x] **T4: Migration `0015_muse_image` và model** (S)
  - Acceptance:
    - `0015` (`down_revision = "0014"`):
      - thêm `muse_conversations.kind` và `muse_jobs.kind`, `String(5)`, `server_default 'video'`, `CHECK kind IN ('video',
        'image')`;
      - đổi tên `muse_jobs.video_media_id` thành `result_media_id`;
      - `downgrade` làm ngược lại;
    - `MuseKind` (StrEnum) ở `models.py`; mọi chỗ dùng `video_media_id` đổi sang `result_media_id`;
    - `uv run alembic heads` ra một head; `test_migrations` lên/xuống sạch; hội thoại và việc cũ đọc ra `video`.
  - Verify: `uv run pytest tests/integration/test_migrations.py tests/integration/muse_bridge/test_models.py -q`; gate xanh
  - Files: `migrations/versions/0015_muse_image.py`, `app/modules/muse_bridge/models.py`, `app/modules/muse_bridge/service.py`,
    `tests/integration/muse_bridge/test_models.py`
  - Dependencies: không

- [x] **T5: Ô Loại trên bộ chọn** (S)
  - Acceptance:
    - bộ chọn có ô "Loại" (Video / Ảnh) cạnh ô Khung, giá trị lấy từ `muse_conversations.kind`, hội thoại mới mặc định Video;
    - `POST /muse/conversations/{id}` nhận `kind`. Loại sai thì 422 "Loại chỉ nhận Video hoặc Ảnh";
      `save_settings(..., kind=None)` giữ loại đang lưu;
    - đổi ô Loại lưu ngay như ô Khung; tải lại trang vẫn thấy loại đã chọn;
    - e2e (`e2e/test_muse.py`, không gửi thật): đổi sang Ảnh, tải lại, vẫn là Ảnh.
  - Verify: `uv run pytest tests/integration/muse_bridge/test_picker.py -q`; gate xanh (e2e chạy ở T12)
  - Files: `app/modules/muse_bridge/routes.py`, `app/modules/muse_bridge/service.py`,
    `app/modules/muse_bridge/templates/muse_bridge/_picker.html`, `tests/integration/muse_bridge/test_picker.py`,
    `e2e/test_muse.py`
  - Dependencies: T4

- [x] **T6: Gửi việc ảnh và nhận ảnh về** (M)
  - Acceptance:
    - `send` lưu `muse_jobs.kind` = loại của hội thoại lúc gửi. `client.submit(kind=…)` gửi `kind`, và chỉ gửi `duration` cho
      video;
    - `payload.check(…, kind)`: với ảnh, luật ảnh kèm theo kết quả S5 (0–9 ảnh, hoặc không nhận ảnh nào). Câu "Muse cần chữ mô tả
      video" đổi theo loại;
    - xong:
      - `client.download_file(job_id)` đọc `/jobs/{id}/file` cùng `Content-Type`;
      - `result_name(...)` ra `muse-<hội thoại>-<tin>.<webp|png|jpg|mp4>`;
      - `store_file(source="incoming")`;
      - `add_incoming(body="Ảnh Muse · 9:16 · <email>", external_id="<mã việc>-image")`;
      - `result_media_id`, tin gửi `sent`, `ack`;
    - (theo S5) mốc hết lượt video của Gmail (`muse-login`) chỉ chặn tin Video trước khi gửi; tin Ảnh vẫn đi tool-muse. Việc ảnh
      hết lượt thì tin `failed` với câu "lượt ảnh" và mốc tool-muse báo, **không** gọi `set_blocked`;
    - từ chối (gồm câu chặn an toàn) hiện câu của tool-muse như D32;
    - app khởi động lại giữa chừng: `track` tải đúng loại theo `muse_jobs.kind`;
    - "Gửi lại" dùng loại đang chọn của hội thoại;
    - `errors`: việc ảnh hết lượt thì câu nói "lượt ảnh" (nếu S5 thấy Muse báo giới hạn ảnh riêng), không thì giữ câu D32.
  - Verify: `uv run pytest tests/unit/muse_bridge tests/integration/muse_bridge -q` (tool-muse giả trả việc ảnh); gate xanh
  - Files: `app/modules/muse_bridge/client.py`, `app/modules/muse_bridge/service.py`, `app/modules/muse_bridge/payload.py`,
    `app/modules/muse_bridge/errors.py`, `tests/integration/muse_bridge/test_send.py` (+ `test_track.py`, `test_retry.py`, các
    test unit đi cùng)
  - Dependencies: T2 (hợp đồng API), T4, T5

- [x] **T7: Ghi chú tin Video không kèm ảnh** (XS)
  - Acceptance:
    - tin Muse loại Video không có tệp nào: từ "Đã gửi tool-muse" trở đi, mọi ghi chú dưới tin có thêm đuôi " · Không kèm ảnh tham
      chiếu: Muse tạo video chỉ từ chữ";
    - tin có ảnh và tin loại Ảnh không có đuôi này;
    - câu nằm trong `errors.py`.
  - Verify: `uv run pytest tests/integration/muse_bridge/test_send.py -q -k note`; gate xanh
  - Files: `app/modules/muse_bridge/service.py`, `app/modules/muse_bridge/errors.py`, `tests/integration/muse_bridge/test_send.py`
  - Dependencies: T6

- [x] **T8: L3 nhãn ngắn; L4 câu hết lượt khi không còn Gmail nào** (S)
  - Khác plan: câu L4 là "Không còn Gmail nào còn lượt: thêm Gmail mới, hoặc đợi tới lúc đó rồi bấm Gửi lại." và **không có link**
    `/gmail`. Câu lỗi dưới tin là chữ thường; Thành viên (D27) không vào được trang Gmail, nên câu không nhắc tới trang đó.
  - Acceptance:
    - L3: chữ trong ô chọn là "<email> · sẵn sàng", "<email> · hết lượt tới 02/01", "<email> · đang đăng nhập…". Câu đầy đủ nằm ở
      `title` của `option` và ở dòng cảnh báo như cũ;
    - bộ chọn khi Loại = Ảnh và Gmail đang nghỉ video: dòng cảnh báo ghi "<email> hết lượt video tới <mốc>; tạo ảnh vẫn được", không
      ghi "gửi sẽ báo lỗi ngay";
    - L4: khi báo hết lượt (tuần hoặc theo thời gian, cả 409 và chặn trước khi gửi), nếu ngoài Gmail của việc không còn Gmail nào
      dùng được thì phần cuối là "Không còn Gmail nào còn lượt: thêm Gmail ở trang Gmail, hoặc đợi tới <mốc>". Còn Gmail khác thì giữ
      câu D32;
    - link `/gmail` chỉ hiện với người có quyền xem trang Gmail.
  - Verify: `uv run pytest tests/unit/muse_bridge/test_errors.py tests/integration/muse_bridge -q`; gate xanh; ở T12 xem ô chọn
    rộng 1440 px không cắt chữ
  - Files: `app/modules/muse_bridge/service.py`, `app/modules/muse_bridge/errors.py`,
    `app/modules/muse_bridge/templates/muse_bridge/_picker.html`, `tests/unit/muse_bridge/test_errors.py`,
    `tests/integration/muse_bridge/test_send.py`
  - Dependencies: T6

- [x] **T9: Nút "Dùng làm ảnh tham chiếu"** (S): thêm test trình duyệt `tests/browser/test_chat_reuse.py`
  - Acceptance:
    - rê chuột lên ô ảnh trong một tin (gửi hay nhận) thì hiện nút "Dùng làm ảnh tham chiếu", cạnh nút Tải về. Ô video không có
      nút; người không có `media.upload` không thấy nút;
    - bấm nút thì ảnh nằm trong ô nhập ở trạng thái `done` (gọi `Chat.addEntry`, như "Đưa vào tin nhắn"). Không có request tải lên
      mới. Bấm hai lần không gắn trùng;
    - e2e (`e2e/test_chat.py`): gửi một tin có ảnh, bấm nút trên ảnh đó, thấy `.cf[data-state="done"]`, không có
      `POST /media/upload`.
  - Verify: `uv run pytest tests/integration/chat -q`; gate xanh (e2e chạy ở T12)
  - Files: `app/modules/chat/templates/chat/_message.html` (hoặc `media/_macros.html` nếu thêm tham số cho `media_thumb`),
    `app/web/static/js/chat.js`, `app/web/static/css/app.css`, `e2e/test_chat.py`
  - Dependencies: không

- [x] **T10: MCP theo loại** (S)
  - Acceptance:
    - `set_conversation_muse(conversation_id, gmail_id, ratio="9:16", kind=None)`: `kind` là `"video"`/`"image"`, bỏ trống thì
      giữ loại đang lưu. Kết quả và `list`/`get` cài đặt Muse trả `kind`;
    - `generate_video` luôn gửi loại Video, kể cả khi `conversation_id` trỏ tới hội thoại đang để Ảnh: lưu `kind="video"` trước khi
      gửi;
    - `instructions.py` nhắc `kind`.
  - Verify: `uv run pytest tests/integration/mcp/test_muse_tools.py tests/unit/mcp -q`; gate xanh
  - Files: `app/modules/mcp/tools/muse.py`, `app/modules/mcp/shapes.py`, `app/modules/mcp/instructions.py`,
    `tests/integration/mcp/test_muse_tools.py`
  - Dependencies: T5, T6

### Checkpoint 2

- [x] (`0fe3f26`: 1824 passed, coverage 97,54%; tool-muse 107 passed; `alembic heads` = `0015`) Gate xanh, coverage ≥ 80%; `uv run alembic heads` ra một head; diff không có bí mật hay email, IP của bench

## Phần 3: tài liệu và bench

- [x] **T11: Tài liệu** (S)
  - Acceptance:
    - `SPEC-muse-bridge.md`: ô Loại, `kind`, `result_media_id`, ghi chú không kèm ảnh, L3, L4;
    - `SPEC-tool-muse.md`: tạo ảnh đã thêm lại theo D36, cùng `kind` và `/jobs/{id}/file`;
    - `SPEC-chat.md`: nút dùng lại ảnh; `SPEC-mcp.md`: `kind`. Mỗi chỗ ghi "(D36)";
    - `CAPABILITY-MAP.md`:
      - một mục D36 riêng sau mục D33;
      - một dòng `SPEC-amend-d36.md` ở cuối bảng tài liệu;
      - không chèn vào bảng quyết định, để tránh đụng D34/D35 trên bench;
    - README: đoạn chat Muse nhắc loại Ảnh;
    - spec D36 ghi trạng thái code xong.
  - Verify: `uv run pytest tests/integration/test_no_descriptions.py -q`; gate xanh; đọc lại các đoạn đã sửa
  - Files: `SPEC-muse-bridge.md`, `SPEC-tool-muse.md`, `SPEC-chat.md`, `SPEC-mcp.md`, `CAPABILITY-MAP.md`, `README.md`,
    `SPEC-amend-d36.md`
  - Dependencies: T2–T10

- [x] **T12: Bench** (M): 2026-12-26, kết quả ở cuối tệp
  - Acceptance:
    - lấy khóa bench. Đo `(Get-PSDrive D).Free`: dưới 3 GB thì dọn build cache của mình trước, vẫn thiếu thì hỏi người dùng;
    - ở `D:\support-creatives`: `git switch main`, `git merge --no-ff vu-diep/muse-image`. Đụng thì dừng, hỏi người dùng;
    - `docker compose up -d --build` (app và tool-muse); cả hai healthy; migration lên `0015`; selfcheck tool-muse chạy;
    - e2e xanh, với `SC_E2E_ADMIN_PASSWORD` lấy từ env như ghi chú bench;
    - làm lại ba bước của người dùng ở hội thoại 9:
      - bước 1 với Loại = Ảnh;
      - bước 2 bằng "Dùng làm ảnh tham chiếu" với Loại = Video;
      - bước 3 với `test1.png`;
      - ghi kết quả từng bước. Gmail nào cũng hết lượt thì ghi rõ câu báo, và ghi tiêu chí nào chưa kiểm được;
    - log app và tool-muse không có cookie, token hay data URL;
    - trả khóa; báo người dùng cần xem gì trên http://localhost:8000.
  - Verify: e2e pass; ảnh chụp ba bước (ngoài repo); `tasks/d36-todo.md` ghi kết quả
  - Files: `tasks/d36-todo.md`
  - Dependencies: T11

## Kết quả T12 trên bench (2026-12-26)

- Khóa bench; merge `vu-diep/muse-image` vào `main` local thành `9c9b7de`, không xung đột. Ổ D còn 2,4 GB trước và sau build.
  `docker compose up -d --build`: app và tool-muse healthy; DB ở `0015` (`muse_jobs` có `kind`, `result_media_id`); selfcheck
  tool-muse OK.
- e2e: 46 passed, 1 skipped (gửi Muse thật, cần `SC_E2E_MUSE_GMAIL`). Bench vẫn cần ghi đè `SC_E2E_ADMIN_PASSWORD` bằng
  `SC_ADMIN_PASSWORD`.
- Ba bước của người dùng ở hội thoại 9 (Gmail #6, khung 9:16):
  1. **Loại = Ảnh**, "Tạo giúp tôi ảnh tham chiếu một phụ nữ có tuổi mặc áo lót". Bộ chọn ghi "… hết lượt video tuần tới 02/01
     05:35; tạo ảnh vẫn được". Khoảng 55 giây sau có tin nhận "Ảnh Muse · 9:16 · <Gmail #6>"; kho có `muse-9-11.webp`, 1152×2048,
     nguồn "nhận về".
  2. **"Dùng làm ảnh tham chiếu"** trên ảnh đó: ô nhập có 1 tệp, không tải lên lại. **Loại = Video** rồi gửi câu bước 2: tin kèm
     đúng ảnh đó, báo ngay "… đã hết lượt video tuần này, dùng lại từ 02/01 05:35. Không còn Gmail nào còn lượt: thêm Gmail
     mới, hoặc đợi tới lúc đó rồi bấm Gửi lại." (cả hai Gmail đều hết lượt video).
  3. Tải `D:\anh-test\test1.png` qua modal rồi gửi câu bước 2 (Video): tin kèm ảnh, báo cùng câu.
- Ô chọn Gmail ở 1440 px hiện đủ "<email> · hết lượt tới 02/01" (L3).
- Log app và tool-muse không có cookie, token hay data URL.

Success Criteria:

| # | Tiêu chí | Kết quả |
|---|---|---|
| 1 | Ô Loại, hội thoại cũ là Video, lưu sau khi tải lại | Đạt (e2e `test_the_kind_is_kept_per_conversation`) |
| 2 | Ảnh về đúng khung, có trong `/media` | Đạt (bước 1) |
| 3 | "Dùng làm ảnh tham chiếu", không tải lên lại | Đạt (bước 2, e2e, test trình duyệt) |
| 4 | Video 10 giây từ ảnh đó | **Chưa kiểm**: không Gmail nào còn lượt video (E1) |
| 5 | Video từ `test1.png` | **Chưa kiểm**: như trên |
| 6 | Ghi chú tin Video không kèm ảnh | Đạt ở test tích hợp. Trên bench chưa thấy, vì tin bị chặn hết lượt trước khi gửi |
| 7 | Câu hết lượt đúng loại, đúng giờ; nói khi không còn Gmail nào | Đạt (bước 2, 3) |
| 8 | Ô chọn không cắt chữ ở 1440 px | Đạt |
| 9 | Gate, e2e, log sạch | Đạt |

**Còn mở:** tiêu chí 4 và 5 cần Gmail còn lượt video. Rủi ro: công cụ video của Muse có thể chặn ảnh kèm có người mặc đồ lót như
công cụ ảnh đã chặn (spike S5). Nếu vậy, dưới tin sẽ hiện câu "Muse từ chối: bộ lọc an toàn…".
