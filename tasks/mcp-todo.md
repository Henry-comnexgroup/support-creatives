# Todo: mcp

Plan: `tasks/mcp-plan.md`. Spec: `SPEC-mcp.md` (D33). Nhánh `vu-diep/mcp`, xếp chồng lên `vu-diep/select-gmail-per-chat`.

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`

Ghi chú 2026-12-26: T1–T5 qua gate đầy đủ trước khi commit. T6–T11 qua một gate đầy đủ trên trạng thái cuối (1786 test, coverage 97,5%), rồi mới tách thành sáu commit; mỗi commit chạy lại ruff và `tests/unit/mcp` + `tests/integration/mcp` ở đúng trạng thái của nó.

## Phần 1: Nền

- [x] **T1: Chỗ gắn cho module khác: lifespan contexts, đường Bearer, đường công khai** (S) — 7aafb95
  - Acceptance:
    - `app.state.lifespan_contexts` (danh sách hàm trả về async context manager) được vào bằng `AsyncExitStack` bao quanh `yield`
      trong `_lifespan`, theo đúng thứ tự, và thoát khi app tắt;
    - `register_bearer_path(app, path, verifier)`: với đường đó, `AuthMiddleware` bỏ qua cookie, đọc `Authorization: Bearer`, gọi
      `verifier(app, token)` trong threadpool. Kết quả:
      - `None` thì 401 JSON kèm `WWW-Authenticate: Bearer`;
      - người dùng thiếu quyền mà đường đó đòi, hoặc đang phải đổi mật khẩu, thì 403 JSON;
      - đúng thì đặt `state.user`, `state.permissions`, `state.session = None`, và không kiểm CSRF;
    - cookie phiên đúng mà không có Bearer vẫn bị 401 ở đường Bearer;
    - `register_public_prefix(app, prefix)` thêm tiền tố không cần đăng nhập.
  - Verify: `uv run pytest tests/integration/test_lifespan_hooks.py tests/integration/identity/test_bearer_paths.py -q`
    (route giả gắn trong test); gate xanh
  - Files: `app/main.py`, `app/modules/identity/middleware.py`, `tests/integration/test_lifespan_hooks.py`,
    `tests/integration/identity/test_bearer_paths.py`
  - Dependencies: không

- [x] **T2: Bảng `mcp_tokens`, dịch vụ token, quyền `mcp.use`** (M) — c6ae158
  - Acceptance:
    - migration `0014_mcp` (`down_revision = "0013"`) tạo `mcp_tokens` đúng spec; lên rồi xuống sạch; `uv run alembic heads` ra một
      head;
    - `tokens.py`:
      - `create(db, user, label, days)` trả token `scm_…` đúng một lần và lưu SHA-256 + `prefix`. Nhãn rỗng, dài quá 60 ký tự, hay
        trùng nhãn khác của người đó thì báo lỗi; quá 10 token thì báo lỗi;
      - `verify(db, token)` trả `(user, permissions)` hoặc `None` (sai, hết hạn, tài khoản bị khóa) và ghi `last_used_at` tối đa một
        lần mỗi phút;
      - `revoke(db, user_id, token_id)` (chỉ token của chính người đó), `revoke_all(db, user_id)`, `list_for(db, user_id)`;
    - quyền `mcp.use` (nhóm "Claude (MCP)"), mặc định `admin`; `SC_MCP_TOKEN_DAYS` (mặc định 90, 1–365, sai thì app báo tên biến);
    - module `mcp` có trong `MODULES` (sau `muse_bridge`); `register` khai báo quyền và đăng ký `/mcp` là đường Bearer, dùng `verify`
      và đòi `mcp.use`.
  - Verify: `uv run pytest tests/unit/mcp/test_tokens.py tests/integration/mcp/test_tokens.py tests/integration/test_migrations.py -q`
  - Files: `migrations/versions/0014_mcp.py`, `app/modules/mcp/{__init__,permissions,models,tokens}.py`, `app/modules/__init__.py`,
    `app/config.py`, `tests/unit/mcp/test_tokens.py`, `tests/integration/mcp/test_tokens.py`
  - Dependencies: T1

- [x] **T3: SDK `mcp` ở `/mcp`, registry tool, `whoami`** (M, rủi ro cao nhất, làm sớm) — b303977
  - Acceptance:
    - thêm `mcp>=2.4,<2.5` (không extra) vào `pyproject.toml` và `uv.lock`; image Docker build được;
    - mỗi app dựng một `MCPServer` (tên `support-creatives`, phiên bản app), với `stateless_http=True`, `json_response=True`, và
      `TransportSecuritySettings(validate_host=False, allowed_origins=[])`. Route `/mcp` được chép vào `app.router` (không mount);
      `session_manager.run` nằm trong `lifespan_contexts`;
    - `POST /mcp` trả thẳng, không 307; request có `Origin` bị từ chối; host `localhost` lẫn `192.168.x.x` đều được;
    - `registry.py`: `@mcp_tool(permission, read_only=…, open_world=…)`; lớp bọc lấy người dùng từ `request.state`, kiểm quyền, mở DB
      session, truyền `ToolEnv`, đổi lỗi nghiệp vụ thành lỗi tool, ghi dòng log không có tham số;
    - `ServerMiddleware` lọc `tools/list` theo quyền; gọi thẳng tool bị ẩn thì ra lỗi "Bạn không có quyền dùng tool này.";
    - `whoami` trả tên, email, nhóm, quyền, phiên bản, danh sách tool gọi được;
    - `tests/support/mcp_client.py`: helper đồng bộ (`anyio.run`) dùng `mcp.Client` + `streamable_http_client` trên
      `httpx2.ASGITransport`, có chạy lifespan của app.
  - Verify: `uv run pytest tests/integration/mcp/test_transport.py tests/unit/mcp/test_registry.py -q`, gồm: 401 không token, 401
    token sai, 403 thiếu `mcp.use`, 403 khi có `Origin`; `whoami` đúng người; `tools/list` của admin và của người chỉ có `mcp.use`
    khác nhau
  - Files: `pyproject.toml`, `uv.lock`, `app/modules/mcp/{__init__,server,registry}.py`, `tests/support/mcp_client.py`,
    `tests/integration/mcp/test_transport.py`, `tests/unit/mcp/test_registry.py`
  - Dependencies: T1, T2

- [x] **T4: Khối "Kết nối Claude (MCP)" ở `/account`; xóa token khi reset mật khẩu hay khóa tài khoản** (M) — 7c06010
  - Acceptance:
    - `identity` có `account_sections` (template, hàm dựng context, quyền cần); `account.html` render các khối người dùng được thấy;
    - khối của `mcp` (cần `mcp.use`) có:
      - bảng: nhãn, `scm_ab12…`, tạo lúc, dùng lần cuối ("chưa dùng"), hết hạn, nút Thu hồi có hộp xác nhận;
      - form tạo token. Tạo xong hiện token một lần, kèm lệnh `claude mcp add --transport http support-creatives <địa chỉ>/mcp
        --header "Authorization: Bearer …"` và nút sao chép (dùng được qua `http://` bằng IP như ở Gmail);
    - `POST /account/mcp-tokens` và `POST /account/mcp-tokens/{id}/delete` cần CSRF và `mcp.use`; xóa token của người khác thì 404;
    - `sessions.register_revoke_all_hook`: reset mật khẩu (admin và lệnh `reset_password`) và khóa tài khoản xóa mọi token của người
      đó; người dùng tự đổi mật khẩu thì token còn.
  - Verify: `uv run pytest tests/integration/mcp/test_account_tokens.py tests/integration/identity -q`
  - Files: `app/modules/mcp/routes.py`, `app/modules/mcp/templates/mcp/_account_tokens.html`,
    `app/modules/identity/{routes_account,sessions}.py`, `app/modules/identity/templates/identity/account.html`,
    `tests/integration/mcp/test_account_tokens.py`
  - Dependencies: T2, T3

### Checkpoint 1: Nền

- [x] Gate xanh; `alembic heads` ra một head
- [x] Qua client SDK: tạo token, gọi `whoami`, thu hồi, gọi lại bị 401
- [x] Câu hỏi mở 1 của plan (thử Claude Code thật sớm trên bench) theo câu trả lời của người dùng — không có trả lời, lấy mặc định: không thử sớm

## Phần 2: Đợt 1 — kho media, chat

- [x] **T5: Vé tải lên, tải về và `shapes.py` (logic thuần)** (S) — b6843c5
  - Acceptance:
    - `tickets.issue_upload(user_id)` (10 phút) và `tickets.issue_download(user_id, media_id)` (15 phút); `tickets.read(raw, kind)`
      từ chối vé hết hạn, sai chữ ký, sửa một ký tự, sai loại;
    - bộ đếm số tệp của vé tải lên (tối đa 10) an toàn khi nhiều luồng cùng gọi;
    - `shapes.py` có `media`, `media_type`, `conversation`, `message`: chỉ chép trường cho phép; giờ ISO 8601 `+07:00`.
  - Verify: `uv run pytest tests/unit/mcp/test_tickets.py tests/unit/mcp/test_shapes.py -q`
  - Files: `app/modules/mcp/{tickets,shapes}.py`, `tests/unit/mcp/{test_tickets,test_shapes}.py`
  - Dependencies: không (làm song song với T2–T4 được)

- [x] **T6: Tool kho media và hai đường tải lên, tải về bằng vé** (M) — 6724f7e
  - Acceptance:
    - `search_media`, `list_media_types`, `get_media`, `create_upload_link`, `get_download_link` đúng bảng ở spec (quyền,
      `read_only`, phân trang 50, `has_more`);
    - `get_media` gửi ảnh đại diện dạng image content khi có; ảnh chưa có ảnh đại diện mà tệp gốc ≤ 1 MB thì gửi tệp gốc; video chưa
      có ảnh đại diện thì không có hình;
    - `POST /mcp/upload/{vé}` (multipart, trường `file`) lưu bằng `store_upload(source="upload")` và trả JSON `{media_id, name,
      kind, duplicate}`. Tệp thứ 11, vé hết hạn, hay người dùng đã mất `media.upload` thì 403 với câu tiếng Việt;
    - `GET /mcp/download/{vé}` trả tệp gốc với tên hiện tại; vé sai hay hết hạn thì 403;
    - link trả về là địa chỉ tuyệt đối theo `Host` của request `/mcp`, kèm lệnh `curl` mẫu.
  - Verify: `uv run pytest tests/integration/mcp/test_media_tools.py tests/integration/mcp/test_links.py -q`
  - Files: `app/modules/mcp/tools/media.py`, `app/modules/mcp/routes.py`, `app/modules/mcp/__init__.py`,
    `tests/integration/mcp/test_media_tools.py`, `tests/integration/mcp/test_links.py`
  - Dependencies: T3, T5

- [x] **T7: Tool chat** (M) — 0573977
  - Acceptance:
    - `list_conversations`, `create_conversation`, `get_messages` chỉ thấy hội thoại của chính người dùng; id của người khác ra "Không
      tìm thấy hội thoại";
    - `send_message` cần thêm `media.upload` khi có tệp; gọi `send_message` rồi `deliver` trong thread nền như route chat (handler giả
      trong test nhận được tin); tin hiện trên `/chat` của người đó;
    - `wait_for_messages` là tool `async`, đọc DB mỗi 2 giây, trả ngay khi có tin mới sau `after_id` hoặc khi một tin gửi đổi trạng
      thái hay ghi chú. Hết giờ thì trả danh sách rỗng kèm trạng thái các tin đang gửi. `timeout_sec` tối đa 300; test đặt giờ nhỏ.
  - Verify: `uv run pytest tests/integration/mcp/test_chat_tools.py -q`
  - Files: `app/modules/mcp/tools/chat.py`, `app/modules/mcp/shapes.py`, `app/modules/mcp/__init__.py`,
    `tests/integration/mcp/test_chat_tools.py`
  - Dependencies: T3, T5

### Checkpoint 2: Đợt 1

- [x] Gate xanh
- [x] Qua client SDK: tải ảnh bằng vé, tạo hội thoại, gửi tin kèm ảnh, `wait_for_messages` thấy tin nhận do test thêm, lấy link tải về
- [x] Người chỉ có `chat.use` + `media.*` + `mcp.use` chỉ thấy tool media, chat và `whoami`

## Phần 3: Đợt 2 — tra cứu, trình duyệt

- [x] **T8: Tool tra cứu và test chống lộ bí mật** (M) — 9f04065
  - Acceptance:
    - `list_profiles`, `list_proxies`, `list_gmail_accounts`, `get_xpath`, `list_xpaths` đúng bảng ở spec, dùng các bộ lọc có sẵn
      (`ProfileFilter`, `ProxyFilter`, `GmailFilter`, `XPathFilter`);
    - `test_no_secrets.py` tạo Gmail và proxy có chuỗi đánh dấu ở mật khẩu, khóa 2FA, mã dự phòng, email và số điện thoại khôi phục,
      tên đăng nhập proxy; gọi **mọi** tool có `read_only` mà registry biết (tự liệt kê, nên tool mới thêm sau cũng bị quét); không kết
      quả nào chứa chuỗi đánh dấu, kể cả dạng đã mã hóa;
    - token không có trong log (`caplog`) suốt các test của `tests/integration/mcp`.
  - Verify: `uv run pytest tests/integration/mcp/test_inventory_tools.py tests/integration/mcp/test_no_secrets.py -q`
  - Files: `app/modules/mcp/tools/inventory.py`, `app/modules/mcp/shapes.py`, `app/modules/mcp/__init__.py`,
    `tests/integration/mcp/test_inventory_tools.py`, `tests/integration/mcp/test_no_secrets.py`
  - Dependencies: T7

- [x] **T9: Tool trình duyệt** (S) — 6debfe4
  - Acceptance:
    - `browser_status`, `open_browser`, `close_browser` (quyền `browser.run`) gọi `browser_runtime.service` như nút Mở/Tắt, gồm cả
      kiểm tra proxy, tài nguyên và profile bị chặn; lỗi ra đúng câu của runtime;
    - test dùng launcher giả có sẵn (`tests/support/browser.py`).
  - Verify: `uv run pytest tests/integration/mcp/test_browser_tools.py -q`
  - Files: `app/modules/mcp/tools/browser.py`, `app/modules/mcp/__init__.py`, `tests/integration/mcp/test_browser_tools.py`
  - Dependencies: T7

### Checkpoint 3: Đợt 2

- [x] Gate xanh; test chống lộ bí mật xanh
- [x] Người thiếu `profiles.view`, `proxies.view`, `gmail.view`, `xpaths.view`, `browser.run` không thấy tool tương ứng

## Phần 4: Đợt 3 — Muse

- [x] **T10: Tool Muse** (M) — 13cab69
  - Acceptance:
    - `list_muse_gmails` dùng `muse_bridge.service.choices`, trả `gmail_id`, email, nhãn trạng thái, có đang hết lượt không. Không có
      cookie hay mật khẩu;
    - `set_conversation_muse` gọi `save_settings`. Khung sai, hay Gmail không dùng được, ra nguyên câu của `SettingsError`; chưa cấu
      hình `tool-muse` thì ra "Chưa cấu hình tool-muse";
    - `generate_video` không có `conversation_id` thì tạo hội thoại "Claude · <30 ký tự đầu của prompt>", rồi lưu Gmail và khung, gửi
      tin, và trả `conversation_id`, `message_id`;
    - `retry_message` gọi `chat.service.retry_message` rồi `retry_delivery`, như nút "Gửi lại";
    - test với `FakeToolMuse` (`tests/support/tool_muse_fake.py`): gửi tới khi video về thành tin nhận; hết lượt tuần ra đúng câu dưới
      tin; đổi Gmail rồi `retry_message` thì chạy lại.
  - Verify: `uv run pytest tests/integration/mcp/test_muse_tools.py -q`
  - Files: `app/modules/mcp/tools/muse.py`, `app/modules/mcp/shapes.py`, `app/modules/mcp/__init__.py`,
    `tests/integration/mcp/test_muse_tools.py`
  - Dependencies: T7

- [x] **T11: Lời dẫn cho Claude (`instructions`)** (S) — efa202c
  - Acceptance:
    - đoạn `instructions` (khoảng 1.500 ký tự, tiếng Việt) tả sáu bước của spec; client SDK nhận được nó lúc `initialize`;
    - test kiểm mọi tên tool nhắc tới trong lời dẫn đều có trong registry, để đổi tên tool không làm lời dẫn sai.
  - Verify: `uv run pytest tests/unit/mcp/test_instructions.py -q`
  - Files: `app/modules/mcp/instructions.py`, `app/modules/mcp/server.py`, `tests/unit/mcp/test_instructions.py`
  - Dependencies: T10

### Checkpoint 4: Đủ tool

- [x] Gate xanh, coverage ≥ 80%
- [x] `tools/list` của admin có đủ 23 tool của spec

## Phần 5: Hoàn thiện

- [x] **T12: Tài liệu** (S) — commit tài liệu
  - Acceptance:
    - `docs/mcp.md`: cách tạo token; lệnh nối Claude Code (localhost và IP trong mạng nội bộ); đoạn `claude_desktop_config.json` dùng
      `mcp-remote`; bảng tool; Claude không thấy gì; cách thu hồi;
    - README có mục "Claude (MCP)" ngắn, trỏ tới `docs/mcp.md`; `.env.example` có `SC_MCP_TOKEN_DAYS=90`;
    - `SPEC-mcp.md` khớp với code (sửa chỗ nào lệch lúc làm); dòng `SPEC-mcp.md` ở `CAPABILITY-MAP.md` ghi trạng thái.
  - Verify: `uv run pytest tests/integration/test_no_descriptions.py -q` (nếu đụng template); đọc lại tài liệu
  - Files: `docs/mcp.md`, `README.md`, `.env.example`, `SPEC-mcp.md`, `CAPABILITY-MAP.md`
  - Dependencies: T4, T9, T11

- [x] **T13: E2e `e2e/test_mcp.py`** (S) — commit e2e, chạy ở T14
  - Acceptance:
    - Playwright đăng nhập admin, tạo token ở `/account`, đọc token một lần;
    - client SDK gọi `http://localhost:8000/mcp`: `whoami`; tạo hội thoại; tải một ảnh mẫu bằng vé (`httpx2`); `send_message` kèm ảnh;
    - Playwright mở `/chat` và thấy tin đó cùng ảnh; thu hồi token ở `/account`, lời gọi tiếp theo bị 401;
    - test dọn dẹp: xóa hội thoại và token đã tạo.
  - Verify: chạy ở T14 trên bench (`uv run pytest e2e/test_mcp.py`)
  - Files: `e2e/test_mcp.py`
  - Dependencies: T12

- [x] **T14: Soát trên bench (rule một bench)** (M) — 2026-12-26, xem kết quả dưới
  - Acceptance:
    - `git merge vu-diep/select-gmail-per-chat` vào `vu-diep/mcp` nếu nhánh muse có commit mới, rồi gate xanh;
    - lấy khóa `~/.claude/bench-locks/support-creatives`; trong `D:\support-creatives`: `git switch main`,
      `git merge --no-ff vu-diep/mcp` (xung đột thì dừng, hỏi);
    - kiểm dung lượng trống ổ D, rồi `docker compose up -d --build` (có thư viện mới, phải build lại); app và `tool-muse` healthy;
      migration `0014` chạy;
    - `uv run pytest e2e/test_mcp.py` xanh (mật khẩu admin của bench truyền qua `SC_E2E_ADMIN_PASSWORD` như các e2e khác), các e2e cũ vẫn xanh;
    - Claude Code thật trên máy Windows: `claude mcp add …` bằng token tạo trên bench; `claude mcp list` báo connected; hỏi "tôi là
      ai", "liệt kê hội thoại", "tải ảnh <đường dẫn> lên kho rồi gửi vào hội thoại mới". Đo xem `wait_for_messages` 120 giây có bị
      Claude Code ngắt không;
    - luồng video: `generate_video` với Gmail đang có trên bench. Hết lượt thì thấy đúng câu; video thật chỉ khi có Gmail còn lượt,
      như cổng S3 của muse;
    - trả khóa bench; báo người dùng nên xem gì ở http://localhost:8000.
  - Verify: các mục trên
  - Files: không (chỉ sửa nếu soát ra lỗi, sửa trên nhánh ticket rồi ghép lại)
  - Dependencies: T13

### Checkpoint 5: Xong

- [x] Success Criteria 1–8 của `SPEC-mcp.md` đạt (mục 7: đường hết lượt qua MCP đạt; video thật còn chờ Gmail còn lượt, như cổng S3 của muse)
- [ ] Không push, không PR khi người dùng chưa yêu cầu; PR của MCP vào sau PR của muse

### Kết quả T14 (2026-12-26)

- Bench `main` ghép `vu-diep/mcp` (sau khi ghép 4 commit mới của nhánh muse và D34 đã có trên bench); một head `0014`;
  build lại image (thư viện mới), ổ D không đổi (2,43 GB trống).
- E2e toàn bộ: 43 đạt, 1 bỏ qua (gửi Muse thật, phải bật tay). Sau lần khởi động lại cuối: `test_mcp`, `test_identity`,
  `test_chat` 9 đạt.
- Claude Code thật (2.1.349): `claude mcp list` báo support-creatives ✔ Connected; hỏi bằng lời thì Claude gọi `whoami`,
  `list_conversations` và trả đúng tên, email, 23 tool.
- `generate_video` bằng Gmail #1 (đang hết lượt tuần tới 01/01): tin `failed` với đúng câu hết lượt, không tốn lượt.
- **Đo được:** Claude Code ngắt một lời gọi tool sau khoảng 60 giây ("The operation timed out."). `wait_for_messages` đổi
  sang chờ mặc định 45, tối đa 50 giây (commit `0dbf3ed`); thử lại bằng Claude Code: không lỗi, `timed_out: true`.
- Gate bắt được một lỗi chập chờn thật của `wait_for_messages` (một tin vừa ở `pending` vừa ở `updated`), đã sửa trong
  cùng commit; test đó chạy 15/15 lần đạt.
- Giữa chừng Docker Desktop dừng hẳn (không rõ lý do, khoảng 1:28); đã khởi động lại theo rule và dựng lại bench.
- Dữ liệu thử (token, ba hội thoại) đã dọn; cấu hình MCP thử trong Claude Code đã gỡ.
