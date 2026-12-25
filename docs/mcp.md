# Claude dùng support-creatives qua MCP

App là một MCP server ở `/mcp`. Claude Code trên máy bạn nối vào đó và làm việc thay bạn: tìm tệp trong kho, tải ảnh tham
chiếu lên, gửi prompt tạo video Muse, chờ video về rồi tải về máy, xem danh sách profile, proxy, Gmail. Spec:
[`SPEC-mcp.md`](../SPEC-mcp.md) (D33).

Claude làm việc **với đúng quyền của bạn**. Việc nó làm hiện trong `/chat` và `/media` của bạn, như khi bạn tự bấm.

## Nối Claude Code

1. Cần quyền `mcp.use`. Mặc định chỉ nhóm Quản trị viên có; admin cấp thêm cho nhóm khác ở trang Nhóm quyền.
2. Vào **Tài khoản của tôi** (`/account`), khối **Kết nối Claude (MCP)**, gõ nhãn (ví dụ "Laptop Vũ") rồi bấm **Tạo token**.
3. Token hiện **một lần**, kèm lệnh dán sẵn. Bấm **Sao chép**, dán vào terminal của máy có Claude Code:

   ```
   claude mcp add --transport http support-creatives http://localhost:8000/mcp --header "Authorization: Bearer scm_…"
   ```

4. Kiểm tra: `claude mcp list` báo `support-creatives: ✓ Connected`; trong Claude Code, `/mcp` liệt kê các tool.

- Địa chỉ trong lệnh lấy từ địa chỉ bạn đang mở app. Mở app bằng IP trong mạng nội bộ (ví dụ `http://192.168.1.20:8000`)
  thì lệnh cũng dùng IP đó.
- App đang chạy `http`, nên token đi không mã hóa trong mạng nội bộ, giống cookie đăng nhập hiện nay.
- Mỗi máy nên có một token riêng; tối đa 10 token mỗi người; token hết hạn sau 90 ngày (`SC_MCP_TOKEN_DAYS`).
- Bỏ nối: `claude mcp remove support-creatives`, rồi bấm **Thu hồi** ở `/account`.

### Claude Desktop

Claude Desktop chưa nối thẳng được tới một địa chỉ HTTP trong mạng nội bộ. Dùng cầu nối `mcp-remote` (máy cần Node.js),
trong `%APPDATA%\Claude\claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "support-creatives": {
      "command": "npx",
      "args": ["-y", "mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization: Bearer scm_…"]
    }
  }
}
```

Claude Desktop không có shell, nên không chạy được `curl` để tải tệp lên hay về; các tool khác vẫn dùng được.

## Token bị từ chối khi

- token sai, hết hạn hoặc đã thu hồi;
- tài khoản bị khóa, hoặc không còn quyền `mcp.use`;
- tài khoản đang phải đổi mật khẩu.

Admin đặt lại mật khẩu (kể cả lệnh `reset_password`) hoặc khóa tài khoản thì mọi token của người đó bị xóa. Tự đổi mật khẩu
của mình thì token còn.

## Các tool

Claude chỉ thấy tool mà bạn có quyền.

| Tool | Quyền | Làm gì |
|---|---|---|
| `whoami` | `mcp.use` | Bạn là ai, có quyền gì, gọi được tool nào |
| `search_media`, `list_media_types`, `get_media` | `media.view` | Tìm tệp trong kho (60 tệp một trang), các loại tệp, xem một tệp kèm ảnh đại diện |
| `create_upload_link` | `media.upload` | Link tải lên (10 phút, tối đa 10 tệp) và lệnh `curl` mẫu |
| `get_download_link` | `media.view` | Link tải về (15 phút) và lệnh `curl -o` mẫu |
| `list_conversations`, `create_conversation`, `get_messages` | `chat.use` | Hội thoại của chính bạn |
| `send_message` | `chat.use` (+ `media.upload` khi có tệp) | Như bấm Gửi trên `/chat` |
| `wait_for_messages` | `chat.use` | Chờ tin mới hoặc kết quả của tin đang gửi, tối đa 50 giây mỗi lần (Claude Code ngắt lời gọi tool sau khoảng 60 giây), rồi Claude gọi lại |
| `list_profiles` | `profiles.view` | Profile, proxy, email Gmail, trạng thái trình duyệt; không có fingerprint |
| `list_proxies` | `proxies.view` | Proxy; không có tên đăng nhập, mật khẩu |
| `list_gmail_accounts` | `gmail.view` | Email, trạng thái, profile, có 2FA không; không có bí mật nào |
| `get_xpath`, `list_xpaths` | `xpaths.view` | Kho XPath |
| `browser_status`, `open_browser`, `close_browser` | `browser.run` | Như nút Mở, Tắt trên `/profiles` |
| `list_muse_gmails`, `set_conversation_muse` | `muse.use` | Gmail dùng được cho Muse; chọn Gmail và khung cho hội thoại |
| `generate_video`, `retry_message` | `muse.use` + `chat.use` | Tạo video Muse 10 giây; gửi lại tin lỗi |

Không có tool xóa, tool sửa tài khoản hay quyền.

## Claude không bao giờ thấy

Mật khẩu Gmail, khóa và mã 2FA, mã dự phòng, email và số điện thoại khôi phục; tên đăng nhập và mật khẩu proxy; cookie;
fingerprint; tệp sniff; token. Điều này đúng kể cả khi bạn có quyền xem chúng trên web, vì mọi thứ tool trả về đều đi tới máy
chủ Anthropic. Email Gmail, tên profile, IP proxy, prompt và ảnh thì có đi, vì cần để làm việc.

## Tệp đi vào và đi ra thế nào

App chạy trong Docker nên không đọc được ổ đĩa máy bạn, và Claude không chép nổi một tệp ảnh vào lời gọi tool. Vì vậy:

- **Tải lên:** Claude gọi `create_upload_link`, rồi chạy `curl -sS -F "file=@<tệp>" "<link>"` cho từng tệp. App trả
  `{"media_id": …, "duplicate": …}`.
- **Tải về:** Claude gọi `get_download_link`, rồi chạy `curl -sS -o "<tên>" "<link>"`.

Link có chữ ký, gắn với bạn và có hạn. Token không bao giờ nằm trong lệnh `curl`.

## Kỹ thuật

- Streamable HTTP, không giữ trạng thái giữa các request, trả JSON (SDK `mcp` 2.4). `/mcp` chỉ nhận
  `Authorization: Bearer`, không nhận cookie đăng nhập. Request có header `Origin` (chỉ trình duyệt gửi) bị từ chối.
- Mỗi lần gọi tool, app ghi một dòng log `mcp tool=<tên> user=<id> ms=<thời gian> ok|error`, không ghi tham số.
- Code: `app/modules/mcp/`; mỗi nhóm tool một tệp trong `tools/`, gọi `service.py` của module tương ứng.
