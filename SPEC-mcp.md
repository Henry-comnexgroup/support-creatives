# Spec: mcp — cho Claude dùng support-creatives qua MCP

Module id: `mcp` (đề xuất, quyết định nháp **D33**). Phụ thuộc: `identity`, `media`, `chat` (đợt 1); `profiles`, `proxies`,
`gmail-accounts`, `xpaths`, `browser-runtime` (đợt 2); `muse-bridge`, `muse-login` (đợt 3).
Trạng thái: **đã duyệt** ngày 2026-12-25. Người dùng duyệt nguyên bản, nên mỗi câu hỏi mở lấy đúng đề xuất của spec (xem
"Câu hỏi đã chốt" ở cuối).

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, phiên theo `SPEC-identity.md`; kho tệp theo `SPEC-media.md`; chat theo
`SPEC-chat.md`; Muse theo `SPEC-muse-bridge.md` (ở nhánh muse). Spec này chỉ ghi phần riêng của `mcp`.

## Objective

Người dùng muốn "đấu" Claude vào hệ thống: **Claude Code** chạy trên máy người dùng nối vào app qua **MCP** (Model Context
Protocol) và làm việc thay người dùng. Ví dụ: tải ảnh tham chiếu từ một thư mục trên máy lên kho, mở hội thoại, chọn Gmail còn
lượt, gửi prompt tạo video Muse, chờ video về rồi tải về máy; hoặc xem nhanh danh sách profile, proxy, Gmail.

TOOL-MUSE gốc có một MCP như vậy ("seedance-studio", `generate_video`, `wait_for_jobs`…), nhưng nó bị bỏ khi rút gọn thành
`tool-muse`. Module này làm lại phần đó **bên trong app**: dùng tài khoản, quyền, kho media, chat, Gmail và cookie của hệ thống.
Vì vậy việc Claude làm hiện trong `/chat` và `/media` của chính người đó, như khi họ tự bấm.

**Câu chuyện người dùng:**

- Tôi có quyền, nên tạo một token ở trang Tài khoản và dán một lệnh vào terminal. Từ đó Claude Code thấy được app.
- Tôi nói với Claude: "lấy 3 ảnh trong `D:\anh\canh1` làm tham chiếu, tạo video 9:16 với prompt …, dùng Gmail nào còn lượt".
  Claude tải ảnh lên kho, mở hội thoại, chọn Gmail, gửi, chờ, gặp hết lượt thì đổi Gmail và gửi lại, rồi tải video về thư mục
  tôi chỉ.
- Mở `/chat`, tôi thấy hội thoại đó như chính tôi gửi.
- Admin khóa tài khoản của tôi, hoặc bỏ quyền MCP của nhóm tôi: token của tôi ngừng chạy ngay.

**Ngoài phạm vi:**

- App tự gọi Claude API, tức Claude trả lời ngay trong chat của app hay viết prompt hộ. Nếu cần thì làm spec khác.
- claude.ai connector, MCP connector của Claude API, Managed Agents. Các đường này gọi từ máy chủ Anthropic, nên cần URL HTTPS
  công khai và OAuth, trong khi app đang chạy nội bộ.
- OAuth 2.1 cho MCP. Chỉ có token cá nhân (Bearer).
- Tool xóa (profile, proxy, Gmail, hội thoại, tệp, loại tệp); tool sửa tài khoản, nhóm quyền, XPath; sniffing.
- Đọc bí mật qua MCP (giả định 5).
- MCP resources và prompts. Chỉ có tools.
- Nhật ký hoạt động (`/audit`, để sau như cũ). Ở đây chỉ có dòng log.

### Giả định (sửa ngay nếu sai)

1. "Làm MCP để đấu Claude vào" nghĩa là **app là MCP server**, còn Claude (Claude Code trên máy người dùng) là client gọi tool của
   app. App không gọi Claude.
2. **Transport:** Streamable HTTP ở đường `/mcp` của chính app (cổng 8000), chạy không giữ trạng thái giữa các request. Không thêm
   service, không thêm cổng, đúng rule một bench.
   - Claude Code nối thẳng bằng `claude mcp add --transport http`.
   - Claude Desktop nối qua `npx mcp-remote` (cần Node). Có hướng dẫn, nhưng không thuộc cổng xong.
3. **Xác thực bằng token MCP cá nhân.** Người dùng tự tạo ở `/account`; token hiện một lần, database chỉ giữ SHA-256 như phiên
   đăng nhập. Claude làm việc **với đúng quyền của người tạo token**, tính lại ở mỗi request.
4. **Quyền mới `mcp.use`, mặc định chỉ `admin`**, theo tinh thần D27. Admin cấp thêm cho nhóm khác ở trang Nhóm quyền. Mất quyền
   thì token ngừng chạy.
5. **Không đưa bí mật qua MCP**, kể cả khi người dùng có `gmail.reveal` hay `proxies.manage`, vì mọi thứ tool trả về đều đi tới
   máy chủ Anthropic. Những thứ sau **có** đi, vì cần để làm việc: email Gmail và trạng thái, tên profile, tên và IP ra của proxy,
   prompt, ảnh và video.
6. Tool chỉ gọi `service.py` của module tương ứng, đúng ranh giới module ở `CAPABILITY-MAP.md`, không truy vấn thẳng bảng của
   module khác.
7. **Tệp đi vào và đi ra bằng link ngắn hạn**, Claude Code chạy `curl`. Lý do: app trong Docker không đọc được ổ đĩa của máy người
   dùng, và Claude không chép nổi một tệp ảnh thành chuỗi base64 trong lời gọi tool.
8. **Nhánh gốc:** xếp chồng lên nhánh muse (`vu-diep/select-gmail-per-chat`), để có `muse-bridge` cho đợt 3 và để migration nối
   tiếp `0013` thành `0014_mcp` (xem Open Questions, câu 2).
9. Tên tool và tên tham số là tiếng Anh dạng snake_case, như thói quen của các MCP server. Mô tả tool và câu lỗi là tiếng Việt như
   app.

## Cách nối (hướng dẫn cho người dùng, ghi vào `docs/mcp.md` và README)

1. Vào `/account`, khối **"Kết nối Claude (MCP)"**, gõ nhãn (ví dụ "Laptop Vũ"), bấm Tạo.
2. Token hiện một lần, kèm lệnh dán sẵn token và nút sao chép:

   ```
   claude mcp add --transport http support-creatives http://localhost:8000/mcp --header "Authorization: Bearer scm_…"
   ```

3. Trong Claude Code gõ `/mcp`: thấy `support-creatives` ở trạng thái connected.

- Địa chỉ trong lệnh lấy từ địa chỉ trình duyệt đang mở app, nên máy khác trong mạng nội bộ nhận được IP của máy chủ. App đang chạy
  `http`, nên token đi không mã hóa trong mạng nội bộ, giống cookie phiên hiện nay.
- Claude Desktop: đoạn `claude_desktop_config.json` dùng `npx mcp-remote <url> --header "Authorization: Bearer …"`.

## Token

Bảng `mcp_tokens` (migration `0014_mcp`):

| Cột | Ghi chú |
|---|---|
| `id` | |
| `user_id` | Khóa ngoại tới `users`, `CASCADE` |
| `label` | Tối đa 60 ký tự, không trùng trong các token của cùng một người (không phân biệt hoa thường) |
| `label_key` | Nhãn viết thường, để kiểm trùng (thêm lúc làm) |
| `token_hash` | SHA-256 của token, duy nhất |
| `prefix` | 8 ký tự đầu (`scm_ab12`) để người dùng nhận ra token |
| `created_at`, `last_used_at`, `expires_at` | Giờ UTC; `last_used_at` ghi tối đa một lần mỗi phút như phiên |

- Token có dạng `scm_` + 32 byte ngẫu nhiên (`secrets.token_urlsafe`).
- Hạn mặc định 90 ngày (`SC_MCP_TOKEN_DAYS`, 1–365). Mỗi người tối đa 10 token.
- **Thu hồi** là xóa dòng, có hộp xác nhận.
- **Token bị từ chối khi:** thiếu hoặc sai; hết hạn; đã thu hồi; tài khoản bị khóa; người dùng không còn `mcp.use`; người dùng
  đang phải đổi mật khẩu.
- **Admin đặt lại mật khẩu**, hoặc lệnh `reset_password`, **hoặc khóa tài khoản** thì xóa mọi token của người đó, như với phiên.
  Người dùng tự đổi mật khẩu của mình thì giữ token.
- **Khối ở `/account`** (cần `mcp.use`): bảng gồm nhãn, `scm_ab12…`, tạo lúc, dùng lần cuối ("chưa dùng"), hết hạn, nút Thu hồi;
  bên dưới là form tạo token. Trang không bao giờ hiện lại token đã tạo.

## Lớp HTTP `/mcp`

- `/mcp` **chỉ nhận** `Authorization: Bearer scm_…` và **không nhận cookie phiên**. Nhờ vậy một trang web lạ không lái được MCP
  bằng phiên đang đăng nhập của người dùng, và không cần CSRF. Ngược lại, token MCP không mở được trang nào khác của app.
- Thiếu hoặc sai token: 401 JSON, kèm `WWW-Authenticate: Bearer`. Token đúng nhưng không có `mcp.use`: 403. Đang phải đổi mật khẩu:
  403 "Bạn phải đổi mật khẩu trước khi tiếp tục."
- Request có header `Origin` thì bị từ chối, để chống DNS rebinding như spec MCP yêu cầu. Chỉ trình duyệt gửi `Origin`; Claude
  Code và `mcp-remote` không gửi. Việc này dùng lớp kiểm `Origin` có sẵn của SDK (danh sách origin cho phép để trống) và tắt kiểm
  `Host`, để app trả lời được qua `localhost` lẫn IP trong mạng nội bộ.
- `/mcp/upload/{vé}` và `/mcp/download/{vé}` xác thực bằng **chính vé**: ký bằng `SC_SECRET_KEY`, gắn với người dùng, có hạn.
  Không cần token, để token không nằm trong lệnh `curl` và lịch sử shell.
  - Vé tải lên: hạn 10 phút, nhận tối đa 10 tệp, mỗi request một tệp `multipart/form-data` (trường `file`). Lưu bằng
    `media.service.store_upload(source="upload", created_by_id=<người dùng>)`, nên tệp trùng nội dung trả về tệp có sẵn. Người dùng
    phải còn `media.upload` lúc tải.
  - Vé tải về: hạn 15 phút, dùng lại được trong hạn (để `curl` thử lại), trả tệp gốc với tên hiện tại của tệp (D31).
  - Vé hết hạn, sai chữ ký, hay người dùng đã mất quyền: 403 với câu tiếng Việt.

## Tool

**Quy tắc chung:**

- `tools/list` chỉ trả tool mà người dùng có quyền; lúc gọi, tool kiểm quyền lại.
- Mỗi lần gọi chạy trong một database session riêng.
- Lỗi nghiệp vụ của service (ví dụ `MessageError`, `ChatNotFoundError`) thành kết quả lỗi (`isError`) với nguyên câu tiếng Việt của
  service. Lỗi lạ thành "Lỗi máy chủ, xem log của app"; exception được ghi vào log.
- Kết quả là JSON có cấu trúc, kèm một dòng tóm tắt bằng chữ.
- Danh sách phân trang theo trang của module: 50 dòng, riêng kho media 60 tệp như lưới `/media`; có `page` và `has_more`.
- Giờ dạng ISO 8601 theo giờ Việt Nam (`+07:00`).
- Gắn annotation MCP: `readOnlyHint` cho tool chỉ đọc; `openWorldHint` cho tool gửi việc ra Muse (tốn lượt thật).

### Đợt 1: nền, kho media, chat

| Tool | Quyền | Làm gì |
|---|---|---|
| `whoami()` | `mcp.use` | Tên, email, nhóm, quyền, phiên bản app, các tool gọi được |
| `search_media(query?, kind?, source?, type_id?, page?)` | `media.view` | Như lưới `/media`: id, tên, ảnh hay video, kích thước, thời lượng, nguồn, loại tệp, ngày |
| `list_media_types()` | `media.view` | Các loại tệp (D30) và số tệp mỗi loại |
| `get_media(media_id)` | `media.view` | Thông tin tệp, kèm ảnh đại diện dạng image content nếu đã có. Ảnh chưa có ảnh đại diện mà tệp gốc ≤ 1 MB thì gửi tệp gốc. Video chưa có ảnh đại diện thì không có hình |
| `create_upload_link(type_id?)` | `media.upload` | Link tải lên (vé 10 phút, tối đa 10 tệp) và lệnh mẫu `curl -sS -F "file=@<đường dẫn>" <link>`. Mỗi lần tải, app trả `media_id` |
| `get_download_link(media_id)` | `media.view` | Link tải về (vé 15 phút) và lệnh mẫu `curl -sS -o "<tên tệp>" <link>` |
| `list_conversations(page?)` | `chat.use` | Hội thoại của chính người dùng: id, tên, tin cuối, giờ |
| `create_conversation(title?)` | `chat.use` | Như nút tạo hội thoại; không có tên thì hệ thống đặt "Hội thoại N" |
| `get_messages(conversation_id, after_id?, limit?)` | `chat.use` | Tin của hội thoại: chiều, chữ, `media_ids`, trạng thái (`saved` / `sending` / `sent` / `failed`), lỗi, ghi chú gửi |
| `send_message(conversation_id, text, media_ids?)` | `chat.use`, thêm `media.upload` khi có tệp | Như bấm Gửi trên `/chat`: gọi `chat.service.send_message` rồi `deliver` như route chat. Hội thoại đã chọn Gmail Muse thì tin đi Muse |
| `wait_for_messages(conversation_id, after_id, timeout_sec=45)` | `chat.use` | Chờ tới khi có tin mới sau `after_id`, hoặc một tin đang gửi có kết quả (`sent`, `failed`). Ghi chú tiến độ không làm tool trả sớm (tránh Claude gọi lại mỗi 5 giây); nó nằm trong `pending`. Tin `after_id` đã xong từ trước thì trả ngay. `timeout_sec` tối đa 50, vì Claude Code ngắt lời gọi tool sau khoảng 60 giây (đo trên bench). Hết giờ thì trả danh sách rỗng kèm `pending`, để Claude gọi lại |

### Đợt 2: tra cứu, trình duyệt

| Tool | Quyền | Làm gì |
|---|---|---|
| `list_profiles(query?, page?)` | `profiles.view` | Tên, hệ điều hành, proxy (tên, trạng thái), email các Gmail, trạng thái trình duyệt, ghi chú. Không có fingerprint |
| `list_proxies(query?, status?, country?, page?)` | `proxies.view` | Tên, loại, host, cổng, trạng thái, IP ra, quốc gia, độ trễ, số profile dùng. Không có tên đăng nhập, không có mật khẩu |
| `list_gmail_accounts(query?, status?, page?)` | `gmail.view` | Email, trạng thái, profile, có 2FA hay không. Không có mật khẩu, khóa 2FA, mã dự phòng, email hay số điện thoại khôi phục |
| `get_xpath(code)`, `list_xpaths(group?, query?, page?)` | `xpaths.view` | Mã, nhóm, mô tả, giá trị, lúc sửa |
| `browser_status(profile_ids?)` | `browser.run` | Trình duyệt của profile đang mở, đang mở dở hay tắt, kèm lỗi lần mở cuối |
| `open_browser(profile_id)`, `close_browser(profile_id)` | `browser.run` | Như nút Mở, Tắt trên `/profiles` (cùng kiểm tra proxy, tài nguyên) |

### Đợt 3: Muse (cần `muse-bridge`)

| Tool | Quyền | Làm gì |
|---|---|---|
| `list_muse_gmails()` | `muse.use` | `eligible_accounts` với nhãn trạng thái như bộ chọn ở đầu khung chat: "sẵn sàng", "chưa có cookie", "đang đăng nhập…", "hết lượt tuần tới 01/01 08:00"… |
| `set_conversation_muse(conversation_id, gmail_id, ratio="9:16", kind=None)` | `muse.use` | Như bộ chọn ở đầu khung chat. Gmail chưa có cookie sống thì bắt đầu đăng nhập nền (`start_login`). (D36) `kind` là `"video"` hoặc `"image"`, bỏ trống thì giữ loại đang lưu; kết quả có `kind`. `generate_video` luôn lưu `kind="video"` trước khi gửi |
| `generate_video(prompt, gmail_id, image_media_ids?, ratio="9:16", conversation_id?)` | `muse.use`, `chat.use` | Gói tiện: không truyền hội thoại thì tạo hội thoại "Claude · <30 ký tự đầu của prompt>"; chọn Gmail và khung; gửi tin. Trả `conversation_id`, `message_id` để chờ bằng `wait_for_messages` |
| `retry_message(message_id)` | `muse.use` | Như nút "Gửi lại" dưới tin lỗi: gửi lại bằng Gmail và khung đang chọn của hội thoại |

Video về là một tin nhận có `media_ids`; Claude lấy link bằng `get_download_link`. Lỗi cookie hết hạn và hết lượt là đúng câu dưới
tin của `muse-bridge`.

### Lời dẫn cho Claude (`instructions` của server)

Server gửi kèm một đoạn ngắn (khoảng 1.500 ký tự) tả luồng chuẩn, để Claude biết cách dùng mà người dùng không phải giải thích:

1. ảnh trên máy: `create_upload_link`, rồi `curl` từng ảnh, giữ lại các `media_id`;
2. `list_muse_gmails`, chọn Gmail "sẵn sàng";
3. `generate_video`;
4. gọi `wait_for_messages` lặp lại tới khi có tin nhận chứa video, hoặc tin gửi `failed`;
5. lỗi hết lượt hay cookie hết hạn: chọn Gmail khác bằng `set_conversation_muse`, rồi `retry_message`;
6. `get_download_link`, rồi `curl -o` vào thư mục người dùng chỉ.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `mcp.use` | Tạo token và cho Claude dùng app qua MCP, trong phạm vi quyền của chính mình | `admin` |

Không cần migration dữ liệu: bước đồng bộ quyền lúc khởi động thêm khóa mới.

## Cấu hình

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_MCP_TOKEN_DAYS` | `90` | Hạn của token mới tạo (1–365 ngày) |

Hạn vé tải lên (10 phút, 10 tệp) và vé tải về (15 phút) là hằng số trong code. Thêm một dòng vào `.env.example`.

## Tech Stack bổ sung (cần bạn duyệt vì là thư viện mới)

- `mcp>=2.4,<2.5`: SDK Python chính thức của Model Context Protocol (bản mới nhất 2.4.1, Python ≥ 3.11). Nó dùng `httpx2`,
  `starlette`, `pydantic` giống app, và kéo thêm `sse-starlette`, `jsonschema`, `pyjwt`, `opentelemetry-api`.
  - Dùng `MCPServer` của SDK, gắn vào FastAPI ở `/mcp` theo hướng dẫn ASGI của SDK. Test gọi server bằng client của chính SDK, không
    mở cổng.
  - Không cài extra `[cli]`. Không dùng phần OAuth của SDK.
  - Lúc lập plan phải đọc lại tài liệu SDK để chốt API thật (tên hàm gắn ASGI, chế độ stateless, cách đọc header trong tool), không
    đoán.

## Commands

Theo `SPEC-core.md`. Thêm:

```
claude mcp add --transport http support-creatives http://localhost:8000/mcp --header "Authorization: Bearer <token>"
claude mcp list                                   # support-creatives: connected
claude mcp remove support-creatives
```

## Project Structure

Tool đặt tập trung trong module `mcp` và gọi `service.py` của các module khác. Các module kia không phải sửa (trừ hai chỗ gắn ở
`identity`), nên ít đụng với việc đang làm song song.

```
app/modules/mcp/
  __init__.py          → register(app): gắn /mcp, quyền, khối token ở /account, nạp các nhóm tool
  permissions.py       → mcp.use
  models.py            → McpToken
  tokens.py            → tạo, kiểm, thu hồi token (SHA-256 như sessions.py)
  tickets.py           → vé tải lên, tải về: ký bằng SC_SECRET_KEY, hạn, gắn người dùng (logic thuần)
  auth.py              → lớp ASGI cho /mcp: Bearer, Origin, 401/403
  server.py            → MCPServer, lời dẫn, lọc tools/list theo quyền, chạy tool trong DB session, đổi lỗi service thành lỗi tool
  registry.py          → khai báo tool kèm quyền cần (decorator)
  shapes.py            → rút gọn dữ liệu trả về; chỉ chép trường cho phép, nên trường bí mật không thể lọt (logic thuần)
  tools/
    media.py, chat.py                            → đợt 1
    inventory.py, browser.py                     → đợt 2
    muse.py                                      → đợt 3
  routes.py            → POST /account/mcp-tokens, POST /account/mcp-tokens/{id}/delete, /mcp/upload/{vé}, /mcp/download/{vé}
  templates/mcp/_account_tokens.html
app/modules/identity/middleware.py      → /mcp và /mcp/* đi qua lớp của mcp: không đọc cookie, không CSRF
app/modules/identity/routes_account.py  → chỗ gắn khối token; reset mật khẩu và khóa tài khoản xóa token (qua hook)
migrations/versions/0014_mcp.py
docs/mcp.md
tests/unit/mcp/, tests/integration/mcp/, e2e/test_mcp.py
```

## Code Style

Theo `SPEC-core.md`. Mỗi tool là một hàm ngắn: kiểm đầu vào bằng type hint, gọi service, trả về qua `shapes.py`. Đoạn dưới chỉ để
minh họa; tên thật của decorator và context chốt ở plan sau khi đọc tài liệu SDK.

```python
@tools.tool(permission=CHAT_USE)
def send_message(
    ctx: ToolContext, conversation_id: int, text: str, media_ids: list[int] | None = None
) -> dict:
    """Gửi một tin vào hội thoại của bạn, như bấm Gửi trên /chat.

    Hội thoại đã chọn Gmail Muse thì tin đi Muse; chờ kết quả bằng wait_for_messages.
    """
    if media_ids:
        ctx.require(MEDIA_UPLOAD)
    message = chat.send_message(ctx.db, ctx.user.id, conversation_id, text, media_ids)
    ctx.after(chat.deliver, ctx.sessionmaker, message.id)
    return shapes.message(message)
```

## Testing Strategy

Theo `SPEC-core.md` (pytest, TDD, gate xanh trước mỗi commit, coverage ≥ 80%).

- **Unit:** dạng token, hash, hết hạn; vé (ký, hết hạn, sai người dùng, sửa một ký tự là hỏng); lọc tool theo quyền; đổi lỗi service
  thành lỗi tool; `shapes.py` chỉ chép các trường cho phép.
- **Integration:** gọi `/mcp` qua HTTP bằng client của SDK `mcp` trên app test (ASGI, không mở cổng):
  - 401 khi thiếu token, sai token, token hết hạn, đã thu hồi, tài khoản bị khóa; 403 khi không có `mcp.use`, khi đang phải đổi
    mật khẩu, khi `Origin` lạ; cookie phiên đúng mà không có token vẫn 401;
  - `tools/list` khác nhau giữa admin, một người chỉ có `chat.use` + `media.*`, và một người có token nhưng đã mất quyền;
  - mỗi tool có ít nhất một ca đúng và một ca lỗi (không có quyền, id của người khác, đầu vào sai);
  - tải lên và tải về bằng vé, kể cả vé hết hạn và vé quá 10 tệp;
  - `send_message` gọi handler gửi (handler giả); `wait_for_messages` trả ngay khi luồng khác `add_incoming`, và trả rỗng khi hết
    giờ (test đặt giờ chờ nhỏ);
  - tool Muse với `tool-muse` giả bằng `httpx` MockTransport, như test của `muse-bridge`;
  - reset mật khẩu, khóa tài khoản thì token bị xóa.
- **Test chống lộ bí mật:** tạo Gmail và proxy có mật khẩu, khóa 2FA, mã dự phòng, email và số điện thoại khôi phục, tên đăng nhập
  proxy là các chuỗi đánh dấu; gọi mọi tool đọc; không kết quả nào chứa chuỗi đánh dấu. Token không xuất hiện trong log (`caplog`).
- **Migration:** `0014_mcp` lên rồi xuống sạch.
- **E2e (bench, sau khi xong ticket):** Playwright tạo token ở `/account`; client SDK gọi `http://localhost:8000/mcp`: `whoami`,
  tạo hội thoại, tải một ảnh bằng vé, `send_message`, rồi thấy tin đó trên `/chat`; thu hồi token thì lời gọi tiếp theo bị 401.
- **Nghiệm thu tay:** Claude Code thật trên máy Windows: `claude mcp add …`, hỏi "liệt kê hội thoại của tôi", rồi "tạo video từ các
  ảnh trong thư mục …". Bước tạo video có cùng điều kiện với cổng B10 của muse-bridge: cần một Gmail còn lượt.

## Boundaries (thêm cho mcp)

- **Luôn làm:**
  - tool gọi qua `service.py`; kiểm quyền ở cả `tools/list` lẫn lúc gọi;
  - dữ liệu trả về đi qua `shapes.py`;
  - test chống lộ bí mật phải xanh.
- **Hỏi trước:**
  - thêm tool ngoài danh sách trên, nhất là tool ghi hay xóa;
  - mở `/mcp` ra Internet (cần HTTPS, có thể cần OAuth);
  - đổi nhánh gốc;
  - thêm thư viện ngoài `mcp`.
- **Không bao giờ:**
  - trả qua MCP: mật khẩu Gmail, khóa 2FA, mã 2FA, mã dự phòng, email hay số điện thoại khôi phục, tên đăng nhập hay mật khẩu
    proxy, cookie, fingerprint, tệp sniff, token MCP, token phiên;
  - ghi token vào log;
  - cho cookie phiên dùng được ở `/mcp`, hay token MCP dùng được ở trang khác;
  - tool xóa ở bản này.

## Success Criteria

1. Người có `mcp.use` tạo được token ở `/account`; token chỉ hiện một lần; lệnh `claude mcp add` hiện kèm. Người không có
   `mcp.use` không thấy khối này.
2. Trên bench, Claude Code thật nối được (`claude mcp list` báo connected) và gọi `whoami` ra đúng người.
3. Claude làm được trọn luồng đợt 1 chỉ bằng lời của người dùng: tải một ảnh trên máy lên kho, tạo hội thoại, gửi tin kèm ảnh, đọc
   tin. Người dùng thấy hội thoại và tin đó trên `/chat`, thấy ảnh trên `/media`.
4. `tools/list` chỉ có tool mà người dùng có quyền. Người chỉ có `chat.use` + `media.*` (cộng `mcp.use`) không thấy tool profile,
   proxy, Gmail, trình duyệt.
5. Cookie phiên một mình không gọi được `/mcp`. Token sai, hết hạn, đã thu hồi, tài khoản bị khóa, hay đã mất `mcp.use` đều bị từ
   chối. Khóa tài khoản hay reset mật khẩu thì xóa token.
6. Test chống lộ bí mật xanh: không tool nào trả bí mật ở giả định 5.
7. Đợt 3: Claude gửi được một việc video qua `generate_video`, thấy được lỗi hết lượt như dưới tin chat; khi có Gmail còn lượt thì
   lấy được link tải video.
8. Gate xanh (ruff, pytest, coverage ≥ 80%), e2e `e2e/test_mcp.py` xanh trên bench, README và `docs/mcp.md` có hướng dẫn nối.

## Khác với bản duyệt (ghi lúc làm, 2026-12-26)

- `mcp_tokens.label_key` để kiểm trùng nhãn không phân biệt hoa thường.
- `wait_for_messages`: ghi chú tiến độ không làm tool trả sớm; tin đang chờ đã xong từ trước thì trả ngay; chờ mặc định 45
  giây, tối đa 50 (bản duyệt: 120 và 300). Trên bench, Claude Code báo "The operation timed out." khi một tool chạy quá
  khoảng 60 giây.
- Kho media phân trang 60 như lưới `/media`; các danh sách khác 50.
- `retry_message` cần thêm `chat.use`, như `generate_video`.
- `list_gmail_accounts` có thêm `status_label`; `get_xpath` có thêm `updated_at`.
- Câu lỗi của tool tới Claude có tiền tố của SDK: "Error executing tool <tên>: <câu tiếng Việt>".
- Vé tải lên nhận `?type_id=` trên link; loại chỉ được gắn khi người dùng có `media.manage`, như ở `/media`.
- Thêm một hàm đọc nhỏ vào module khác: `xpaths.service.find_by_code`. Tên profile giữ từng Gmail lấy từ
  `profiles.service.gmail_profiles` có sẵn.
- `list_muse_gmails` trả thêm `unusable` (Gmail đang thuộc profile nhưng thiếu điều kiện, kèm lý do), theo bộ chọn của
  muse-bridge sau khi nhánh muse thêm phần này.
- `identity` có ba chỗ gắn mới cho module khác: `register_bearer_path`, `register_public_prefix`
  (`middleware.py`), `register_account_section` (`routes_account.py`); `sessions.register_revoke_all_hook`; `main.py` có
  `app.state.lifespan_contexts`.
- Hướng dẫn cho người dùng: `docs/mcp.md`.

## Câu hỏi đã chốt (2026-12-25)

Người dùng trả lời "duyệt", nên lấy đề xuất của từng câu dưới đây:

1. Đúng hướng: app là MCP server, Claude Code là client.
2. Xếp chồng `vu-diep/mcp` lên `vu-diep/select-gmail-per-chat`, migration `0014_mcp`; PR của MCP vào sau PR của muse. Đây là
   ngoại lệ với rule "cắt từ `origin/main`", được duyệt cùng spec.
3. `mcp.use` mặc định chỉ cho `admin`.
4. Làm cả ba đợt trong ticket này. Email Gmail, tên profile, IP proxy được đi tới Claude; bí mật thì không.
5. Chỉ cần Claude Code. Claude Desktop qua `mcp-remote` có hướng dẫn, nhưng không thuộc cổng xong.
6. Token hết hạn sau 90 ngày.

Plan: `tasks/mcp-plan.md`, `tasks/mcp-todo.md`.

## Open Questions (bản chờ duyệt, giữ để tra)

1. **Đúng hướng chưa?** Mình hiểu là app làm MCP server để Claude Code dùng app (giả định 1). Nếu bạn muốn ngược lại, tức Claude
   trả lời ngay trong chat của app, thì đó là một spec khác.
2. **Nhánh gốc.** Rule chung bảo cắt nhánh ticket từ `origin/main`. Nhưng `origin/main` chưa có muse (muse mới ở bench, chưa có PR),
   và `alembic upgrade head` chỉ chạy khi có đúng một head. Nếu MCP cắt từ `origin/main` với migration `0012`, bench sẽ có hai head
   và app không khởi động được. Ba cách:
   - **(a) Khuyên dùng:** xếp chồng `vu-diep/mcp` lên `vu-diep/select-gmail-per-chat` (migration `0014_mcp`). PR của MCP vào sau PR
     của muse. Cách này cần bạn đồng ý ngoại lệ với rule.
   - (b) Đưa muse lên `origin/main` trước, rồi cắt MCP từ `origin/main`.
   - (c) Cắt từ `origin/main`, bỏ đợt 3, và đổi số migration lúc ghép. Cách này rủi ro trên bench.
3. **`mcp.use` mặc định** chỉ cho `admin`, hay cho cả `member`? Nếu cho `member` thì Claude của thành viên chỉ dùng được chat, kho
   media và Muse, vì D27 không cho họ quyền nào khác.
4. **Phạm vi:** làm cả ba đợt trong ticket này, hay chỉ đợt 1 + 3 (luồng video) và để đợt 2 sau? Bạn có ổn với việc email Gmail,
   tên profile và IP proxy đi tới Claude không (giả định 5)?
5. **Claude Desktop** có cần chạy được không (qua `mcp-remote`, máy cần Node), hay chỉ cần Claude Code?
6. **Hạn token** 90 ngày có hợp không?
