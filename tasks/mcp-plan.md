# Plan: mcp — cho Claude dùng support-creatives qua MCP

Spec: `SPEC-mcp.md`, đã duyệt ngày 2026-12-25 (D33). Danh sách task: `tasks/mcp-todo.md`.
Nhánh `vu-diep/mcp` (worktree `orca/workspaces/support-creatives/mcp`), xếp chồng lên `vu-diep/select-gmail-per-chat` (tới
`5a10947`), theo câu 2 đã chốt của spec.

## Overview

Làm theo thứ tự phụ thuộc, phần rủi ro nhất làm sớm:

1. **Nền (T1–T4):** chỗ gắn ở `identity` và `main.py`, bảng token, gắn SDK `mcp` vào `/mcp` kèm tool đầu tiên `whoami`, khối token
   ở `/account`. Xong phần này, Claude Code nối vào được và gọi được `whoami`.
2. **Đợt 1 (T5–T7):** vé tải lên, tải về; tool kho media; tool chat.
3. **Đợt 2 (T8–T9):** tool tra cứu (profile, proxy, Gmail, XPath) kèm test chống lộ bí mật; tool trình duyệt.
4. **Đợt 3 (T10–T11):** tool Muse; lời dẫn cho Claude.
5. **Hoàn thiện (T12–T14):** tài liệu, e2e, soát trên bench theo rule một bench.

## Kết quả đọc SDK (`mcp` 2.4.1, cài thử ở thư mục tạm ngày 2026-12-25)

- Lớp server là `mcp.server.MCPServer` (2.x không còn tên `FastMCP`). Tool khai báo bằng `@server.tool(name, title, description,
  annotations=ToolAnnotations(read_only_hint=…, open_world_hint=…))`.
- **Tool viết đồng bộ chạy trong thread** (`anyio.to_thread.run_sync`), nên gọi SQLAlchemy đồng bộ được. Tool `async` chạy trên
  event loop.
- Tham số có kiểu `Context` được SDK tự truyền vào và không hiện trong schema. Từ `ctx.request_context.request` đọc được request
  HTTP; `ctx.headers` đọc được header.
- `streamable_http_app(streamable_http_path=…, stateless_http=…, json_response=…, transport_security=…)` trả một app Starlette.
  `session_manager.run()` phải chạy trong lifespan của app chủ, vì lifespan của app con được gắn vào không bao giờ chạy.
- `TransportSecuritySettings` mặc định chỉ trả lời `localhost`; host khác bị `421`. Ta tắt kiểm `Host` (`validate_host=False`) và để
  `allowed_origins=[]`, nên request có `Origin` bị từ chối.
- `ServerMiddleware` (`ctx.method`, `ctx.request`, `call_next`) là chỗ SDK dành cho việc ẩn tool với người gọi. Ta lọc kết quả
  `tools/list` ở đây.
- Client: `mcp.Client`; `streamable_http_client(url, http_client=httpx2.AsyncClient(…))` nhận một `httpx2.AsyncClient` tự dựng, nên
  test gọi app qua `httpx2.ASGITransport` được.
- Thư viện kéo theo khớp đúng các bản đang khóa trong `uv.lock`: `starlette` 1.11.2, `httpx2` 2.18.2, `pydantic` 2.14.4,
  `anyio` 4.16.0.

## Dependency graph

```
T1 chỗ gắn (lifespan_contexts, đường Bearer) ─┐
T2 bảng token + dịch vụ token ────────────────┴─> T3 SDK ở /mcp + registry + whoami ─> T4 khối token ở /account
                                                                                               │
T5 vé + shapes (logic thuần) ─────────────────────────────────────────────────────────────────┤
                                                       T3 + T5 ─> T6 tool media ─> T7 tool chat ┤
                                                                       T7 ─> T8 tra cứu + chống lộ ─> T9 trình duyệt
                                                                       T7 ─> T10 tool Muse ─> T11 lời dẫn
                                                          T4 + T9 + T11 ─> T12 tài liệu ─> T13 e2e ─> T14 bench
```

- T5 là logic thuần, làm song song với T2–T4 được.
- T8, T9, T10 thêm tệp tool riêng, chỉ đụng nhau ở `shapes.py`. Một session làm lần lượt; nếu chia agent thì chốt `shapes.py` trước.
- Migration `0014_mcp` chỉ có ở T2.

## Quyết định kiến trúc

- **Một module `mcp`, tool đặt tập trung trong `app/modules/mcp/tools/`**, mỗi nhóm một tệp, gọi `service.py` của module tương
  ứng. Các module khác không phải sửa, nên ít đụng với việc đang làm song song (muse ở `porgy`, D34 ở worktree khác). Thêm `mcp`
  vào cuối `MODULES` trong `app/modules/__init__.py`, sau `muse_bridge`.
- **Gắn SDK bằng route, không bằng mount.** Mount ở `/` (cách tài liệu SDK chỉ) sẽ nuốt mọi đường dẫn chưa có route, nên trang 404
  của app không còn. Mount ở `/mcp` thì `/mcp` có thể bị chuyển hướng 307 sang `/mcp/`. Vì vậy dựng `streamable_http_app(
  streamable_http_path="/mcp", …)` rồi chép các route của nó vào `app.router`. T3 kiểm `/mcp` trả thẳng, không chuyển hướng.
- **Không giữ trạng thái (`stateless_http=True`), trả JSON (`json_response=True`).** Mỗi POST tự đủ, không có session id, không
  có luồng SSE treo; dễ test qua `ASGITransport`. Đổi lại không có thông báo tiến độ, nhưng tool chờ của ta đã tự hỏi lại.
- **Lifespan:** `main.py` có thêm `app.state.lifespan_contexts`, một danh sách hàm trả về async context manager, được vào bằng
  `AsyncExitStack` bao quanh `yield`. `mcp` thêm `server.session_manager.run` vào danh sách. Mỗi app dựng một `MCPServer` mới trong
  `register(app)`, vì `session_manager.run()` chỉ chạy được một lần mỗi instance và test dựng nhiều app.
- **Xác thực ở `AuthMiddleware`, không ở SDK.** Route `/mcp` nằm trong app nên đi qua `AuthMiddleware`.
  - `identity` có thêm `register_bearer_path(app, path, verifier)`. Với đường đó, middleware bỏ qua cookie, đọc
    `Authorization: Bearer`, gọi `verifier` trong threadpool, rồi đặt `state.user` và `state.permissions` như với phiên. Lỗi trả JSON
    401 (kèm `WWW-Authenticate: Bearer`) hoặc 403. Không kiểm CSRF, vì không có cookie.
  - `register_public_prefix(app, prefix)` cho `/mcp/upload/` và `/mcp/download/`, hai đường tự xác thực bằng vé.
  - Không dùng `token_verifier`/`AuthSettings` của SDK: phần đó đòi metadata OAuth (`resource_server_url`…) mà ta không có.
- **Registry tool riêng của app.** `@mcp_tool(permission, read_only=…, open_world=…)` ghi tool vào danh sách. Lúc dựng server,
  mỗi tool được bọc lại:
  - lấy người dùng và quyền từ `ctx.request_context.request.state`;
  - kiểm quyền;
  - mở một DB session và truyền vào tool một `ToolEnv(app, db, user, permissions, base_url)`;
  - đổi lỗi nghiệp vụ (`MessageError`, `ChatNotFoundError`, `SettingsError`, `ValueError` của form…) thành lỗi tool với nguyên câu
    tiếng Việt; lỗi lạ thành "Lỗi máy chủ, xem log của app";
  - ghi một dòng log `mcp tool=<tên> user=<id> ms=<n> ok|error`, không ghi tham số.

  Schema của tool lấy từ chữ ký của hàm gốc, bỏ tham số `env` và thêm `ctx: Context`. T3 chốt cách làm này với SDK thật; nếu SDK
  không nhận chữ ký dựng lại, thì mỗi tool tự nhận `ctx` và gọi `env_of(ctx, PERMISSION)`.
- **Lọc `tools/list`** bằng một `ServerMiddleware`: khi `ctx.method == "tools/list"`, bỏ những tool mà người gọi thiếu quyền. Gọi
  thẳng tên một tool bị ẩn vẫn bị chặn ở lớp bọc.
- **`shapes.py` chỉ chép các trường cho phép** (danh sách trắng) từ model sang dict. Không có hàm nào trả nguyên model, nên trường
  bí mật không thể lọt. Test chống lộ ở T8 kiểm điều này.
- **Vé** (`tickets.py`) là chuỗi `base64url(json{k: "up"|"down", u: user_id, m: media_id?, e: hết hạn, n: nonce}) + "." + HMAC-SHA256`,
  khóa dẫn xuất từ `SC_SECRET_KEY` với nhãn riêng của `mcp`. Vé tải lên đếm số tệp đã nhận trong bộ nhớ của tiến trình theo `n`
  (tối đa 10); app khởi động lại thì bộ đếm mất, nhưng vé vẫn hết hạn sau 10 phút. Link tuyệt đối dựng từ `Host` của request
  `/mcp`, tức đúng địa chỉ Claude đang dùng.
- **`wait_for_messages` là tool `async`:** cứ 2 giây đọc DB một lần trong `anyio.to_thread`, nên không giữ một thread suốt 300 giây.
- **Gửi tin:** tool `send_message` gọi `chat.service.send_message`, rồi `chat.service.deliver(sessionmaker, id)` trong một thread
  nền, như route chat. Hội thoại đã chọn Gmail Muse thì handler của `muse-bridge` tự nhận tin.
- **Thu hồi token khi reset mật khẩu hay khóa tài khoản:** `identity.sessions` có thêm `register_revoke_all_hook(fn)`, chạy ngay
  sau `revoke_all`. `mcp` đăng ký một hàm xóa mọi token của người dùng đó. Lệnh `reset_password` cũng đi qua `revoke_all`, nên được
  luôn.
- **Khối token ở `/account`:** `identity` có thêm danh sách `account_sections` (template + hàm dựng context + quyền cần), và
  `account.html` render các khối đó. `mcp` đăng ký khối của nó, nên `identity` không phải import `mcp`.

## Rủi ro

| Rủi ro | Ảnh hưởng | Cách giảm |
|---|---|---|
| `ctx.request_context.request` không mang `state` do middleware đặt, hoặc chữ ký tool dựng lại không qua được SDK | Cao | Làm ở T3, ngay sau nền. Dự phòng: đọc `ctx.headers`, rồi kiểm lại token trong lớp bọc |
| Claude Code thật không nối được ở chế độ stateless + JSON | Trung bình | Test bằng client của SDK. Câu hỏi mở 1: thử sớm trên bench. Dự phòng: `json_response=False` (SSE) |
| Claude Code ngắt tool chạy lâu trước 120 giây | Trung bình | Đã đo ở T14 (2026-12-26): Claude Code ngắt sau khoảng 60 giây. `wait_for_messages` chờ mặc định 45, tối đa 50 giây |
| Nhánh muse có thêm migration, hoặc D34 (worktree `xu-ly-gmail-voi-profile-proxy`) cũng thêm `0012`/`0014` | Trung bình | Trước mỗi commit có migration, chạy `uv run alembic heads` (phải ra một head). Lúc ghép lên bench, ai vào sau thì đổi `down_revision` |
| Nhánh `vu-diep/select-gmail-per-chat` còn được sửa ở `porgy` | Trung bình | Trước T14, `git merge vu-diep/select-gmail-per-chat` vào `vu-diep/mcp`, rồi chạy lại gate |
| Lộ bí mật qua một dict viết vội | Cao (dữ liệu tới Anthropic) | `shapes.py` theo danh sách trắng; test chống lộ quét mọi tool đọc |
| Ổ D đầy khi build image trên bench (đã xảy ra ngày 2026-12-25) | Trung bình | Kiểm dung lượng trống của D trước `docker compose up --build` ở T14 |

## Lệnh

- Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`
- Chạy riêng phần mcp: `uv run pytest tests/unit/mcp tests/integration/mcp -q`
- Migration: `uv run alembic heads` (một head: `0014`)
- Bench (chỉ ở T14, trong `D:\support-creatives`): theo `SPEC-core.md` và rule một bench

## Câu hỏi mở cho plan

1. **Thử Claude Code thật sau Checkpoint 1?** Rule một bench chỉ ghép lên bench khi ticket xong. Nếu bạn đồng ý ngoại lệ, sau T4
   mình ghép tạm `vu-diep/mcp` vào `main` của bench để thử `claude mcp add` + `whoami`. Mục đích là bắt rủi ro "Claude Code không nối
   được" trước khi viết 20 tool. Mặc định: **không**, đợi tới T14.
