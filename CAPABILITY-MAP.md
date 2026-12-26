# Capability Map: support-creatives

Công cụ nội bộ quản lý profile trình duyệt chống phát hiện (Camoucat, tên mới của Camoufox),
kèm proxy, tài khoản Gmail và kho XPath dùng chung. Có giao diện web, chạy trong Docker trên Linux.

Repo: https://github.com/Henry-comnexgroup/support-creatives

Trạng thái: đã duyệt ngày 2026-12-24 (qua câu trả lời của người dùng cho bản đề xuất).
Thêm module `xpaths` ngày 2026-12-24 theo yêu cầu của người dùng.
Thêm module `media` và `chat` ngày 2026-12-25 theo yêu cầu của người dùng (màn hình chat có ảnh/video, kho media); người dùng duyệt bản đề xuất cùng ngày.

| Module id | Trách nhiệm | Phụ thuộc |
|---|---|---|
| `core` | Khung dự án: FastAPI, cấu hình, database + migration, khung giao diện theo bản demo, Docker image + compose, bộ test, chứng minh Camoucat mở được trong container | — |
| `identity` | Đăng nhập/đăng xuất, phiên, quản lý tài khoản người dùng web, nhóm quyền (role) và quyền (permission) tách độc lập, danh mục quyền cho các module khác khai báo | core |
| `proxies` | Quản lý proxy http/https/socks5: thêm/sửa/xóa, nhập hàng loạt, kiểm tra sống/chết, IP ra và quốc gia | identity |
| `gmail-accounts` | Lưu thông tin tài khoản Gmail (v1 chỉ lưu trữ): thêm/sửa/xóa, nhập hàng loạt, mã hóa dữ liệu bí mật | identity |
| `xpaths` | Kho XPath chỉ admin quản lý: mỗi XPath có một mã định danh cố định và một giá trị; code chỉ dùng mã định danh, admin đổi giá trị mà không phải sửa code | identity |
| `profiles` | Profile Camoucat: fingerprint cố định qua các lần mở, thư mục dữ liệu riêng, gán 1 proxy và nhiều Gmail; thêm/sửa/xóa, nhân bản | proxies, gmail-accounts |
| `browser-runtime` | Mở/tắt trình duyệt theo profile trên Linux: chạy ngầm khi chạy thật, có cửa sổ khi dev; tự dùng proxy của profile; thiếu tài nguyên thì báo lỗi | profiles |
| `media` | Kho media: nhận ảnh/video (chọn từ máy, dán, kéo thả), giữ nguyên tệp gốc trên volume, thông tin trong bảng `media_items`, trùng nội dung chỉ giữ một bản; ảnh đại diện, trình chiếu, tải về; trang `/media` | identity |
| `chat` | Màn hình chat: hội thoại riêng từng người, tin gửi/nhận dạng bong bóng, chữ kèm tối đa 10 ảnh/video từ kho media, lưu tin nhắn; v1 "Gửi" chỉ lưu tin, có hợp đồng để module gửi/nhận gắn sau | media |
| `sniffing` | Ghi request/response của trình duyệt profile ra file `.jsonl` để phân tích (công cụ cho máy dev, chỉ admin) | browser-runtime |

Thứ tự làm: `core` → `identity` → `proxies`, `gmail-accounts`, `xpaths` (song song được) → `profiles` → `browser-runtime` → `sniffing`

Nhánh riêng: `identity` → `media` → `chat` (không phụ thuộc `profiles` hay `browser-runtime`).

## Quyết định đã chốt (2026-12-24)

| # | Quyết định | Module |
|---|---|---|
| D1 | Dùng gói `camoucat` (Camoufox đổi tên ngày 13/12/2026; gói `camoufox` giờ chỉ là bí danh). Ghim đúng một phiên bản. Luôn chạy với `telemetry=False`. | core, browser-runtime |
| D2 | Không dùng noVNC. Chạy thật: trình duyệt chạy ngầm (headless). Lúc dev: có cửa sổ để quan sát, bật bằng biến môi trường. | browser-runtime |
| D3 | Tên dự án `support-creatives`, thư mục `D:\support-creatives`. | core |
| D4 | Hiện có 2 nhóm quyền `admin` và `member`. Nhóm quyền và quyền là hai thực thể độc lập để admin tạo thêm nhóm và gán quyền. | identity |
| D5 | Một profile có tối đa 1 proxy và nhiều Gmail. | profiles |
| D6 | Không giới hạn số trình duyệt mở cùng lúc. Máy thiếu tài nguyên thì từ chối mở và báo lỗi rõ ràng. | browser-runtime |
| D7 | Gmail v1 chỉ lưu thông tin, không tự động đăng nhập hay tạo tài khoản. | gmail-accounts |
| D8 | Profile có gắn proxy thì luôn mở trình duyệt qua proxy đó. | browser-runtime |
| D9 | Repo GitHub `Henry-comnexgroup/support-creatives`. Riêng repo này push bằng tài khoản `Henry-comnexgroup` (helper credential cục bộ lấy token từ `gh`), không đổi tài khoản gh mặc định của máy. | core |
| D10 | Logo tạm: chữ "SC" trong ô vuông bo góc màu nhấn `--ac`. | core |
| D11 | Thêm quản lý XPath: mỗi XPath có mã định danh và giá trị; code dùng mã định danh; chỉ admin quản lý. | xpaths |
| D12 | Đăng nhập bằng email + mật khẩu; phiên có hiệu lực 7 ngày kể từ lúc đăng nhập, không hết hạn vì không hoạt động. | identity |
| D13 | Khi tạo tài khoản hoặc đặt lại mật khẩu, hệ thống sinh mật khẩu tạm, hiện một lần; người dùng phải đổi ở lần đăng nhập đầu. | identity |
| D14 | Nhật ký hoạt động và 2FA khi đăng nhập app để sau, không nằm trong identity v1. | identity |
| D15 | Proxy: nhập hàng loạt bằng dán văn bản (4 định dạng dòng); IP ra lấy qua api.ipify.org, quốc gia tra offline bằng GeoIP của Camoucat; member mặc định có quyền xem và quản lý proxy; một proxy dùng chung được cho nhiều profile. | proxies |
| D16 | Gmail: nhận mọi địa chỉ email (cả Google Workspace); dán danh sách dạng `email\|mật khẩu` (dấu ngăn tự nhận), email trùng thì bỏ qua; member mặc định có quyền xem, quản lý và xem bí mật (mật khẩu, mã 2FA); bốn trạng thái Chưa dùng, Đang dùng, Cần xác minh, Bị khóa. | gmail-accounts |
| D17 | XPath: chỉ admin dùng được (hai quyền `xpaths.view`/`xpaths.manage` không cấp mặc định); mã định danh chữ thường, phân cấp bằng dấu chấm, không đổi sau khi tạo; nhóm là đoạn đầu của mã; giá trị là XPath 1.0, kiểm tra bằng `lxml` khi lưu; lịch sử đổi giá trị giữ mãi và có "Dùng lại"; v1 chưa nhập/xuất danh sách, code chưa khai báo trước các mã cần (cân nhắc ở browser-runtime). Sửa 2026-12-25: mã định danh tự sinh từ nhóm + mô tả (bỏ dấu, nối `_`, trùng thì thêm `_2`…), không gõ tay; mã đã cấp không bao giờ cấp lại kể cả sau khi xóa (bảng `xpath_codes`, migration `0007`). | xpaths |
| D18 | Profile: kho dùng chung (ai có `profiles.view` thấy mọi profile); `member` mặc định có `profiles.view`/`profiles.manage`; fingerprint sinh một lần lúc tạo, lưu nén trong database, chỉ sinh lại khi bấm "Tạo lại fingerprint"; thư mục dữ liệu riêng theo `data_key` ngẫu nhiên; màn hình giả tối đa 1920×1080; mỗi Gmail thuộc tối đa 1 profile; nhân bản chép hệ điều hành, proxy, ghi chú (fingerprint mới, thư mục trống, không Gmail); v1 chưa có thẻ và chưa tạo hàng loạt. | profiles |
| D19 | Trình duyệt: mặc định chạy ngầm, có "Xem màn hình"; `SC_BROWSER_HEADED=1` thì có cửa sổ qua WSLg trên máy chạy Docker. Profile có proxy: kiểm tra proxy ngay trước khi mở, lỗi thì không mở và không bao giờ chuyển sang IP máy. Profile chưa gán proxy: mở bằng IP của máy (tra IP máy trước để đặt `geoip`), ô trạng thái ghi "IP máy". Giữ canvas ngẫu nhiên mặc định của Camoucat. Từ chối mở khi đĩa < 1024 MB, `/dev/shm` < 256 MB; không có ngưỡng RAM, thiếu RAM thì báo lỗi (trình duyệt chạy ngầm dừng đột ngột hiện lý do); tối đa 3 lần mở cùng lúc; image có `libavcodec59` (H.264). Có "Mở đã chọn"/"Tắt đã chọn". | browser-runtime |
| D20 | Trình duyệt mặc định có cửa sổ (`SC_BROWSER_HEADED=1`, WSLg ghi sẵn trong `.env.example`); thiếu màn hình thì từ chối mở và báo cách sửa, không tự chạy ngầm; máy chủ không màn hình đặt `0`. Nút Mở/Tắt chỉ có icon, rê chuột mới hiện chữ. Chỗ gắn cho module sau: `runtime.submit_on(profile_id, action)` chạy việc trên `BrowserContext` của profile đang mở (mỗi profile một việc một lúc), `wait_running`, context giả cho test, `docs/browser-modules.md` có module mẫu; không tạo module khung rỗng, không có nút "Mở ngầm". | browser-runtime |
| D21 | Sniffing: ghi bằng sự kiện Playwright của context (không proxy MITM), file JSON Lines, chỉ `admin` (file chứa cookie/token), không che dữ liệu, không tự dọn file (xóa tay, có "Xóa tất cả"). Service worker/worker không thấy được trên Firefox. | sniffing |
| D24 | Kho media (2026-12-25; số D21 đã thuộc sniffing nên đổi sang D24): kho dùng chung (ai có `media.view` thấy mọi tệp); tệp giữ nguyên bản gốc, không giới hạn dung lượng; chỉ nhận ảnh và video, nhận biết theo nội dung tệp; trùng nội dung (SHA-256) chỉ giữ một bản; v1 không xóa; trang `/media` dạng lưới: lọc ảnh/video, tìm theo tên, trình chiếu, tải về; không zip. D19, D20 ở `feat/browser-runtime`, D21 ở `feat/sniffing`, D23 ở runtime (SOCKS5). | media |
| D22 | Chat (2026-12-25): nhiều hội thoại, riêng từng người; mỗi hội thoại có tên không trùng trong danh sách của người đó, hệ thống đặt "Hội thoại N" lúc tạo, người dùng đổi được; mỗi tin tối đa 10 ảnh/video; khung chat chỉ hiện ảnh đại diện, bấm vào mở trình chiếu các tệp của hội thoại (để xem lại các bản trước rồi nhắn yêu cầu sửa), trình chiếu có nút "Đưa vào tin nhắn"; tải về ở ô ảnh đại diện và trong trình chiếu; v1 "Gửi" chỉ lưu tin, tin nhận để soát giao diện đến từ lệnh demo; để sau: thẻ tệp tài liệu, nút gợi ý trả lời, thả cảm xúc, micro. | chat |
| D23 | Proxy SOCKS5 có mật khẩu: Firefox qua Playwright không tự gửi mật khẩu SOCKS5; launcher gắn init script `camoufoxProxyAuth:` (cơ chế có sẵn của Camoucat/Juggler, không tới trang) cho persistent context. Không cầu nối, không thêm cổng hay thư viện. | browser-runtime |
| D25 | Sniffing ghi nội dung WebSocket (2026-12-25): thêm dòng `ws_frame` (chiều, nội dung; frame chữ nguyên văn, frame nhị phân base64, cắt ở `SC_SNIFF_MAX_BODY_KB`), `ws_close`, `ws_error`, file `version: 2`, `end.ws_frames`; chỉ nghe sự kiện, không chen vào kết nối; WebSocket mở trước "Bắt đầu" không ghi được, nút gợi ý tải lại trang (F5); không thêm biến môi trường hay công tắc. | sniffing |

| D26 | Bỏ mô tả dưới tiêu đề (2026-12-25, D25 đã thuộc sửa đổi sniffing ở nhánh khác): bỏ câu giải thích cố định dưới tiêu đề trang, trang đăng nhập, khung trống, đầu khối, trang lỗi; giữ dữ liệu ở dòng phụ, chữ hướng dẫn dưới ô nhập, hộp xác nhận; macro `page_header` bỏ `sub`, `empty_row` bỏ `hint`; số liệu kho media chuyển sang hàng lọc. Chi tiết `SPEC-amend-d26-d31.md`. | core, identity, proxies, gmail-accounts, xpaths, profiles, media, chat |
| D27 | Nhóm Thành viên (`member`) chỉ có `chat.use`, `media.view`, `media.upload` (2026-12-25): bỏ `default_roles=("member",)` của quyền Proxy, Gmail, Profile, Trình duyệt (sửa D15, D16, D18, D19); migration dữ liệu `0010` đặt quyền của `member` thành đúng ba quyền đó trên database đang chạy (cộng `media.manage` mới của D31); admin vẫn sửa được nhóm; không tự tạo nhóm thay thế. | identity, proxies, gmail-accounts, profiles, browser-runtime |
| D28 | Xóa hội thoại (2026-12-25, sửa phần "Ngoài phạm vi" của D22): chủ hội thoại xóa hẳn hội thoại và mọi tin, có hộp xác nhận, nút ở đầu khung và ở dòng của cột hội thoại; tệp vẫn trong kho; không xóa từng tin, không thùng rác. | chat |
| D29 | Một modal chung để thêm ảnh/video vào tin (2026-12-25): nút "+" mở modal, trên là khu dán/tải/kéo thả từ máy, dưới là kho media để chọn lại tệp đã có (không tải lên lại); tệp từ máy tải lên kho ngay, hiện ở đầu lưới, chọn sẵn; dán vào ô chữ và kéo thả vào khung chat vẫn đính kèm thẳng. | media, chat |
| D30 | Phân loại kho media (2026-12-25): lọc theo nguồn tự động (cột `source`: Tải lên, Dán, Nhận về, Mẫu) và theo loại do người dùng gắn (bảng `media_types` dùng chung, mỗi tệp tối đa một loại); quản lý loại ở panel trang kho; gắn loại trong trình chiếu và lúc tải lên trong modal (D29); quyền mới `media.manage` (Thành viên có); migration `0011`. | media |
| D31 | Tên tệp luôn hiện dưới ô của kho; đổi tên tệp trong trình chiếu (giữ đuôi, giữ `original_name` để tra, tải về dùng tên mới; cột mới `media_items.name`). | media |
| D34 | Thêm Gmail là xong (2026-12-25; D32 là Muse, D33 là bản nháp MCP): thêm Gmail (từng cái hoặc nhập danh sách) thì tự tạo một profile riêng (tên = email, Windows, đúng 1 Gmail) và gắn proxy: chọn trong kho, dán proxy mới, hoặc tự chọn proxy "Sống" ít profile dùng nhất (bỏ VN, dùng chung khi hết proxy riêng; việc trên một Gmail kiểm sống 3 proxy đầu cùng lúc); không có proxy sống thì profile không proxy kèm cảnh báo; bảng Gmail có cột Profile, "Tạo profile", "Gắn proxy", "Tạo profile đã chọn", lọc Profile; xóa Gmail xóa luôn profile chỉ giữ Gmail đó; ô phụ của form thêm thu gọn vào "Thông tin khác"; `gmail-accounts` mở chỗ gắn `AccountExtension`, `profiles` gắn vào; không migration. Đã duyệt 2026-12-25; code xong Task 1–14 (nhánh `vu-diep/xu-ly-gmail-voi-profile-proxy`), chờ soát trên bench; giới hạn 100 profile mỗi lần nhập (người dùng chọn 2026-12-26); chi tiết `SPEC-amend-d34.md`, plan `tasks/d34-plan.md`. | gmail-accounts, profiles, proxies |
| D35 | Dán nhiều proxy và nhiều Gmail một lần (2026-12-25, xây trên D34): panel "Nhập danh sách" ở `/gmail` có hai ô Proxy và Gmail; proxy trong ô dán được kiểm tra ngay lúc nhập (dò loại hoặc kiểm, lưu kết quả; proxy đã có thì kiểm lại); Gmail mới mặc định "Đang dùng" (ô chọn, form thêm một Gmail giữ "Chưa dùng"); dòng Gmail nhận dấu cách làm dấu ngăn (sửa D16); tự chọn proxy đếm theo số Gmail đang dùng proxy thay vì số profile (sửa giả định 4 của D34, áp mọi chỗ tự chọn); bảng kết quả có email → proxy; `/proxies` nhập "Tự nhận" lưu luôn kết quả dò loại thành "Hoạt động"; không migration. Đã duyệt 2026-12-25. **Sửa đổi 1** (2026-12-26, sau khi người dùng xem trên bench): bỏ ô Proxy, panel chỉ còn ô Gmail, proxy lấy từ kho (nhập ở `/proxies`); chi tiết `SPEC-amend-d35.md`, plan `tasks/d35-plan.md` (nhánh `vu-diep/import-munty-email`, xếp chồng lên nhánh D34). | gmail-accounts, profiles, proxies |
| D38 | Nhập Gmail kèm mã và cookie Muse (2026-12-26): dòng `email\|mật khẩu\|mã\|cookie` (hoặc `email\|mật khẩu\|cookie` khi cột cuối là cookie); mã (chưa rõ loại) và cookie lưu mã hóa, Gmail đã có thì cập nhật mã/cookie; lần đăng nhập Muse thử cookie dán kèm **một lần**, sau cookie đã lưu và trước mật khẩu (chết thì gỡ đúng cookie đó rồi gõ mật khẩu); bảng Gmail bỏ cột "Email khôi phục", "2FA", thêm cột "Cookie" (16 ký tự đầu + nút sao chép, cần `gmail.reveal`). Migration `0016`. Xem `SPEC-amend-d38.md`. | gmail-accounts, muse-login |

## Giả định chờ xác nhận ở spec của module tương ứng

- **identity:** danh mục quyền do code khai báo (mỗi tính năng mới đem theo quyền của nó). Admin tạo nhóm quyền mới và tick quyền cho nhóm, nhưng không tự đặt ra quyền mà code không kiểm tra. Một người dùng có thể thuộc nhiều nhóm.
- **profiles:** đã chốt ở D18 và `SPEC-profiles.md` (mỗi Gmail thuộc tối đa 1 profile; proxy dùng chung nhiều profile ở D15).
- **xpaths:** đã chốt ở D17 và `SPEC-xpaths.md`.
- **browser-runtime:** đã chốt ở D19 và `SPEC-browser-runtime.md` (proxy lỗi thì không mở, không chuyển sang kết nối thẳng; profile chưa gán proxy thì mở bằng IP máy). Sửa đổi D20 (mặc định có cửa sổ, `submit_on` cho module sau).
- **media, chat:** đã chốt ở D24, D22 và `SPEC-media.md`, `SPEC-chat.md`.

## Để sau (chưa thuộc module nào trong thứ tự làm)

- **Nhật ký hoạt động** (`/audit`): ghi ai làm gì, lúc nào, từ IP nào (đăng nhập, sửa tài khoản, xem mật khẩu Gmail...). Khi làm sẽ thành một module riêng, phụ thuộc `identity`.
- **2FA khi đăng nhập app** (ví dụ mã TOTP): lớp bảo vệ thêm vì app lưu mật khẩu Gmail.
- **Gửi/nhận tin cho `chat`:** người dùng tự gắn sau, qua hợp đồng trong `SPEC-chat.md` (`register_outgoing_handler`, `add_incoming`, `set_delivery`). Liên kết hội thoại với kênh bên ngoài là bảng riêng của module đó.

## Ranh giới giữa các module

- Liên kết profile ↔ Gmail nằm trong `profiles` (bảng nối, ràng buộc mỗi Gmail thuộc tối đa 1 profile), để `gmail-accounts` không phụ thuộc ngược vào `profiles`.
- Mỗi module tự khai báo quyền và mục menu của mình vào danh mục do `identity` (quyền) và `core` (menu) cung cấp.
- Một module chỉ đọc dữ liệu của module khác qua `service.py` của module đó, không truy vấn thẳng bảng của nhau.

## Tạo video Muse từ chat qua tool-muse (D32, đã duyệt 2026-12-25)

Thay hai bản đề xuất trước trong ngày (5 module). Người dùng chốt lưu đồ ngày 2026-12-25:

1. Tài khoản, proxy, profile, Gmail quản lý như hiện tại.
2. Mỗi Gmail có 1 proxy (qua profile của nó); thiếu proxy thì dùng chung.
3. Gmail chưa có cookie sống thì gọi `_start_login` để đăng nhập, xuất cookie và lưu lại.
4. Ở màn hình chat: gửi chữ và ảnh tham chiếu sang TOOL-MUSE kèm cookie vừa lấy. Cookie hết hạn, hết lượt tuần, hết lượt theo
   thời gian thì báo lỗi để người dùng chuyển sang Gmail khác. Các lỗi khác để sau.

Câu trả lời của người dùng cùng ngày cho các câu hỏi mở:

- sửa TOOL-MUSE và bỏ những gì không cần, để tích hợp cho phù hợp nhất;
- `_start_login` đã đăng nhập được muse.ai bằng mật khẩu;
- Gmail "Chưa dùng" cũng chọn được;
- video 10 giây như quy trình;
- giai đoạn này chỉ chạy trên bench (Windows); máy chủ Linux để sau. **Đổi cùng ngày:** người dùng muốn deploy lên server
  thì `tool-muse` lên cùng, và chọn thử cả Windows lẫn Linux. Thử xong thì chạy `tool-muse` thành service Linux trong
  `compose.yaml`.

### Kết quả nghiên cứu TOOL-MUSE (đọc code trong `MUSE-VIDEO-JELLY (2)/TOOL-MUSE`, chưa chạy)

- Bộ chạy `mcp/runner.py` có API HTTP: thêm/sửa nick kèm cookie và dòng proxy, gửi việc (prompt, ảnh dạng data URL,
  `account_id`), xem việc, tải video, xem trạng thái nick (DIE, mốc hết lượt và loại).
- Cookie: `parse_cookies` của TOOL-MUSE đọc thẳng danh sách cookie Playwright xuất ra (`context.cookies()`), nên xuất từ Camoucat
  rồi gửi sang được, không cần đổi định dạng. **Chưa biết** phiên còn sống khi chuyển từ Firefox (Camoucat) sang Chrome: kiểm ở
  spike.
- Proxy dùng chung: TOOL-MUSE cho phép, chỉ cảnh báo "chung IP".
- Bản gốc tự đưa việc sang nick khác khi hết lượt hoặc hết phiên, trái bước 4. Bản gốc cũng chỉ nhận Host `127.0.0.1`/`localhost`
  và gồm nhiều phần hệ thống không dùng: engine Dola (3.484 dòng), MCP, dashboard, tạo ảnh, ghép video, kéo video từ Library.
  Vì vậy đưa vào repo **một bản rút gọn** (`tool-muse`), bỏ hẳn việc chuyển nick và thêm token.
- TOOL-MUSE chỉ nhận ảnh tham chiếu (JPG/PNG/WEBP, tối đa 9), không nhận video; prompt không được trống; tự bọc prompt bằng mẫu
  "Generate a video… AUTONOMY…".
- Không cần đưa AI vào hệ thống: TOOL-MUSE không gọi mô hình AI nào; Muse là AI tạo video; phần đọc câu trả lời của Muse là regex
  nằm sẵn trong engine.

### Kết quả thử (2026-12-25, TOOL-MUSE gốc, cookie của profile #1 trên bench)

- Cookie xuất từ Camoucat dùng được trong Chrome của TOOL-MUSE trên Windows, và trong container Linux (Google Chrome và
  Chromium, chạy trên Xvfb): `check_account` trả `ready`.
- Một việc thật gửi tới Muse được, nhưng Gmail #1 đã hết lượt tuần. Chưa ra video, nên cổng "một video thật trên Linux" còn chờ
  một Gmail có lượt.
- Phát hiện cần sửa:
  - câu hết lượt bị nhận nhầm thành lỗi máy chủ (mất khoảng 25 phút mới báo);
  - lỗi Playwright in cả header Cookie;
  - `context.request` của Camoucat không đi qua được SOCKS5 có mật khẩu;
  - `xvfb-run` cần `init` trong container.

### Module

| Module id | Trách nhiệm | Phụ thuộc |
|---|---|---|
| `muse-login` | Tiếp quản `app/modules/login` và `_start_login`: đăng nhập muse.ai bằng Gmail của profile, kiểm phiên bằng `/api/session`, xuất cookie, lưu mã hóa; đăng xuất và reset agent Muse khi người dùng yêu cầu (Gmail đang đăng nhập); trạng thái Muse của từng Gmail (chưa có cookie, sống, hết hạn, đăng nhập lỗi) và mốc hết lượt | gmail-accounts, profiles, proxies, browser-runtime, xpaths |
| `tool-muse` | Bản rút gọn của TOOL-MUSE trong `tools/tool-muse/`, chạy thành service Linux thứ hai trong `compose.yaml` (Chrome + Xvfb, không mở cổng ra máy): nhận nick (cookie, proxy) và việc qua HTTP có token, tạo video trên muse.ai bằng Chrome, trả video hoặc lỗi đã phân loại; việc không bao giờ chạy trên nick khác | — (chương trình riêng) |
| `muse-bridge` | Chọn Gmail cho hội thoại; gắn vào chat; gửi chữ và ảnh tham chiếu sang `tool-muse` kèm cookie và proxy của Gmail; theo dõi việc; video về thành tin nhận; báo ba lỗi của bước 4 | muse-login, chat, media, tool-muse (HTTP) |

Thứ tự làm: `muse-login`, `tool-muse` (song song) → `muse-bridge` → trên bench, một tin chat ra video thật (cần Gmail còn lượt).

Để sau: `muse-scenes`, `muse-jobs`, `muse-results` (của bản đề xuất trước); các lỗi khác (từ chối nội dung, lỗi máy chủ Muse
quá số vòng, quá giờ, 2FA/OTP khi đăng nhập).

### D32 (số D26–D31 đã dùng trên `origin/main`; cả ba spec `muse-login`, `tool-muse`, `muse-bridge` đã duyệt 2026-12-25)

Tạo video Muse từ chat qua `tool-muse`.

- **Đăng nhập:** hệ thống đăng nhập muse.ai trên profile Camoucat của Gmail (qua proxy của profile), xuất cookie và lưu mã hóa.
  Đăng nhập muse.ai tự động là ngoại lệ của D7; D7 vẫn đúng cho Gmail nói chung. Người dùng mở profile bằng tay thì hệ thống
  cũng đăng nhập (nếu cần) và làm mới cookie (`_start_login`).
- **Đăng xuất, reset agent:** hai hàm, chỉ chạy khi Gmail đang đăng nhập, theo các bước người dùng đưa ngày 2026-12-25
  (`SPEC-muse-login.md`, giả định 8 và 9). Không quyền, không nút: sau này luồng tự động gọi khi bắt được trạng thái lỗi.
- **Gmail dùng cho Muse:** trạng thái "Chưa dùng" hoặc "Đang dùng"; thuộc một profile chỉ có Gmail đó; profile có proxy (dùng
  chung proxy được, D15).
- **Gửi:** tin chat (chữ và tối đa 9 ảnh) sang `tool-muse` qua HTTP có token, kèm cookie và proxy đó. Video 10 giây, khung mặc
  định 9:16. Video về thành tin nhận.
- **Lỗi:** cookie hết hạn, hết lượt tuần, hết lượt theo thời gian thì báo dưới tin gửi; người dùng tự chọn Gmail khác. Hệ thống
  không tự chuyển Gmail.
- **`tool-muse`:** bản rút gọn của TOOL-MUSE, giữ trong repo (`tools/tool-muse/`), chạy thành service thứ hai trong `compose.yaml`
  (image riêng có Google Chrome và Xvfb, volume `tool-muse-data`, không mở cổng ra máy). App gọi `http://tool-muse:8766`, hai bên
  dùng chung `SC_TOOL_MUSE_TOKEN`. Deploy app là `tool-muse` lên cùng.
- **Quyền:** `muse.use` (chọn Gmail, gửi sang Muse) cấp mặc định cho `member` và `admin`. Nhóm `member` có thêm quyền thứ tư,
  ngoài ba quyền của D27.

## Cho Claude dùng app qua MCP (D33, đã duyệt 2026-12-25)

Người dùng muốn "đấu" Claude vào hệ thống. TOOL-MUSE gốc có một MCP cho Claude tạo video, nhưng phần đó bị bỏ khi rút gọn thành
`tool-muse`. Module này làm lại MCP bên trong app.

| Module id | Trách nhiệm | Phụ thuộc |
|---|---|---|
| `mcp` | MCP server ở `/mcp` của app cho Claude Code: token cá nhân, quyền `mcp.use`, tool gọi `service.py` của các module (kho media, chat; tra cứu profile, proxy, Gmail, XPath, trình duyệt; Muse), link ngắn hạn để tải tệp lên và về | identity, media, chat, profiles, proxies, gmail-accounts, xpaths, browser-runtime, muse-login, muse-bridge |

Nhánh `vu-diep/mcp` xếp chồng lên `vu-diep/select-gmail-per-chat` (migration `0014_mcp`), nên PR vào sau PR của muse.

### D33

- **Hướng:** app là MCP server, Claude Code trên máy người dùng là client. App không gọi Claude.
- **Đường nối:** Streamable HTTP ở `/mcp` của chính app (cổng 8000), không giữ trạng thái giữa các request. Không thêm service hay
  cổng. Claude Desktop qua `mcp-remote` chỉ có hướng dẫn.
- **Xác thực:** token cá nhân `scm_…`, người dùng tự tạo ở `/account`, hạn 90 ngày, database chỉ giữ SHA-256. `/mcp` chỉ nhận
  token, không nhận cookie phiên; token không mở được trang khác. Request có `Origin` bị từ chối.
- **Quyền:** `mcp.use`, mặc định chỉ `admin`. Claude làm việc với đúng quyền của người tạo token; tool nào thiếu quyền thì không
  hiện. Khóa tài khoản hay đặt lại mật khẩu thì xóa token.
- **Bí mật:** không đưa qua MCP, dù người dùng có quyền xem: mật khẩu, 2FA, mã dự phòng, thông tin khôi phục của Gmail; tên đăng
  nhập và mật khẩu proxy; cookie; fingerprint; tệp sniff; token. Email Gmail, tên profile, IP proxy, prompt và ảnh thì có đi.
- **Tệp:** tải lên và tải về qua link có ký, hạn ngắn; Claude Code chạy `curl`.
- **Không có** tool xóa, tool sửa quyền hay tài khoản, OAuth, connector của claude.ai hay Claude API.

## Chat tạo ảnh Muse, dùng lại ảnh để tạo video (D36, đã duyệt 2026-12-26)

Từ lần test hội thoại 9 trên bench ngày 2026-12-26: mọi tin gửi Muse đều thành việc tạo video, nên chat không tạo được ảnh tham
chiếu. Spec `SPEC-amend-d36.md`, plan `tasks/d36-plan.md`, spike `tasks/d36-spike.md`. Sửa `tool-muse`, `muse-bridge`, `chat`,
`mcp`, không thêm module. Nhánh `vu-diep/muse-image` xếp chồng lên `vu-diep/mcp` (migration `0015_muse_image`), nên PR vào
sau PR của muse và PR của MCP.

### D36

- **Loại:** bộ chọn trong chat có ô Loại (Video / Ảnh), lưu theo hội thoại; việc lưu loại của lúc gửi.
- **tool-muse:** thêm lại phần tạo ảnh của bản gốc (`kind: "image"`, `GET /jobs/{id}/file`). Engine lấy ảnh đầy đủ 1152×2048 từ
  hộp xem ảnh của Muse.
- **Lượt:** lượt ảnh tách khỏi lượt video. Hết lượt video không chặn ảnh; hết lượt ảnh không ghi vào Gmail.
- **Bộ lọc an toàn của Muse** (chặn ảnh kèm có người mặc đồ lót) là từ chối, không tự tạo lại.
- **Dùng lại ảnh:** nút "Dùng làm ảnh tham chiếu" trên ảnh của tin, gắn tệp có sẵn vào ô nhập.
- **Ghi chú:** tin Video không kèm ảnh được ghi chú là tạo chỉ từ chữ.
- **Bộ chọn và câu lỗi:** chữ trong ô chọn Gmail rút gọn; câu hết lượt nói rõ khi không còn Gmail nào.
- **MCP:** `generate_video` luôn ra video; `set_conversation_muse` nhận `kind`.

## Gmail bị Meta chặn xác minh; xem và thao tác trình duyệt qua web (D37, đã duyệt 2026-12-26)

Từ lần test hai Gmail mới (nhập bằng D35) ngày 2026-12-26: Meta giữ cả hai ở `auth.meta.com` ("Confirm you're human"), app vẫn
báo "sẵn sàng", và tool-muse thử lại vô ích khoảng 5 phút. Spec `SPEC-amend-d37.md`, plan `tasks/d37-plan.md`, spike
`tasks/d37-spike.md`. Sửa `muse-login`, `muse-bridge`, `tool-muse`, `gmail-accounts`, `browser-runtime`, `identity` (hàm kiểm
WebSocket), không thêm module, không migration. Nhánh `vu-diep/muse-checkpoint` cắt từ `origin/main`.

### D37

- **Nhận ra:** đăng nhập đọc `status` trong `/api/session` và địa chỉ tab; tool-muse nhận ra tab ở `auth.meta.com`.
- **Tự chuyển:** Gmail bị giữ sang "Cần xác minh"; tin báo ngay, không thử lại; Gmail rời ô chọn.
- **Xử lý tay:** mở trình duyệt của profile (chỉ mở muse.ai, không điền), làm bước xác minh, đổi Gmail về "Đang dùng".
- **`SC_BROWSER_DISPLAY`:** `window` (local), `stream` (máy chủ Linux: Xvfb + x11vnc + noVNC qua WebSocket của app), `headless`.
- **Không bao giờ** tự vượt captcha hay tự đọc mã trong hộp thư.

## Muse từ chối bằng tiếng Việt, ô chọn Gmail sau đăng nhập (D39, đã duyệt 2026-12-26)

Từ lần test mọi Gmail đã nhập trên bench ngày 2026-12-26 (kịch bản ảnh áo lót → video review). Spec `SPEC-amend-d39.md`, plan
`tasks/d39-plan.md`. Sửa `tool-muse` và `muse-bridge`, không thêm module, không migration. Nhánh `vu-diep/d39-muse-refusal`.

### D39

- **tool-muse:** câu chặn an toàn tiếng Việt của Muse là từ chối ngay ở lần đọc đầu (chuẩn hóa NFC trước khi so); hết lời nhắc
  thì báo lỗi luôn, không chạy lại cả lượt.
- **Bộ chọn Gmail:** hỏi "đang đăng nhập?" trước khi đọc trạng thái, nên không kẹt ở "chưa có cookie" sau khi đăng nhập xong.
- **Câu lỗi:** câu chặn an toàn nói Muse hay chặn gì và nên gửi gì thay.
- **Không thuộc D39:** L13 (đăng nhập chờ trang tải, câu lỗi thô) giao cho D38 pha B; Meta giữ tài khoản thuộc D37 và antidetect.

## Sửa lỗi của đợt khảo sát `import_email.txt` (D40, đã duyệt 2026-12-26)

Từ lần nhập 8 Gmail và chạy kịch bản ảnh áo lót → video trên bench ngày 2026-12-26. Spec `SPEC-amend-d40.md`, plan
`tasks/d40-plan.md`. Sửa `tool-muse`, `muse-login`, e2e; N7 (nước ra của proxy) sửa `profiles` trên nhánh riêng
`vu-diep/d40-proxy-country`, xếp chồng lên antidetect F2. Không thêm module, không migration.

### D40

- **tool-muse:** công cụ video từ chối ("tool rejected…", "công cụ vẫn từ chối…") là từ chối ngay ở lần đọc đầu; lỗi trích đúng
  câu từ chối; log có câu đầy đủ và thread; quá giờ chờ chỉ dò lại thread một lần, không gửi lại; tiến độ không tụt.
- **muse-login:** lỗi hết giờ và lỗi không thấy bước điền ghi tab đang dừng ở đâu (host, đường dẫn, tiêu đề).
- **e2e:** mỗi lần chạy dọn các dòng e2e mà lần chạy bị dừng trước đó để lại.
- **Không thuộc D40:** Meta không làm video người mặc đồ lót (chính sách); nhập mã email bằng tay cho Gmail bị giữ.

## Video thay thế của Muse, lấy lại video bỏ lỡ, phiên "unavailable" (D41, đã duyệt 2026-12-26)

Từ lần test lại D40 trên bench. Spec `SPEC-amend-d41.md`, task `tasks/d41-todo.md`. Sửa `tool-muse`, `muse-bridge`,
`muse-login`. Không thêm module, không migration. Nhánh `vu-diep/d41-fallback-video`.

### D41

- **tool-muse:** mở thẻ video chưa nạp trước khi xếp loại (giao diện Muse chỉ dựng video khi thẻ được bấm); nhận video thay
  thế kèm ghi chú; dò lại thread muộn một lần trước khi báo hết lời nhắc; việc `recheck` lấy video có sẵn trong thread.
- **muse-bridge:** dòng "Muse: <ghi chú>" dưới video thay thế; lệnh `recover-video`.
- **muse-login:** phiên "unavailable" kéo dài là Meta giữ: "Cần xác minh".

## Tài liệu

| File | Trạng thái |
|---|---|
| `SPEC-core.md` | Đã duyệt 2026-12-24; code xong, PR #1 (`feat/core` → `main`) |
| `SPEC-identity.md` | Đã duyệt 2026-12-24; code xong, PR #2 (`feat/identity` → `feat/core`, chuyển sang `main` khi PR #1 merge) |
| `SPEC-proxies.md` | Đã duyệt 2026-12-24; code xong, PR #3 (`feat/proxies` → `feat/identity`) |
| `SPEC-gmail-accounts.md` | Đã duyệt 2026-12-24; code xong, PR #4 (`feat/gmail-accounts` → `feat/proxies`, xếp chồng để migration nối tiếp `0003`) |
| `SPEC-xpaths.md` | Đã duyệt 2026-12-25; code xong, PR #5 (`feat/xpaths` → `feat/gmail-accounts`, xếp chồng để migration nối tiếp `0004`) |
| `SPEC-profiles.md` | Đã duyệt 2026-12-25; code xong, đã soát trên bench, PR #6 mở (nhánh `feat/profiles`, xếp chồng lên `feat/xpaths`, migration `0006`) |
| `SPEC-browser-runtime.md` | Đã duyệt 2026-12-25 (D19); đang làm theo `tasks/runtime-plan.md`, chia cho nhiều agent theo `tasks/runtime-parallel.md` (nhánh `feat/browser-runtime`, xếp chồng lên `feat/profiles`). Sửa đổi D20 đã duyệt 2026-12-25; làm theo `tasks/runtime-d20-plan.md` ở nhánh `feat/browser-runtime-d20` (worktree `D:\support-creatives-runtime-d20`), ghép vào `feat/browser-runtime` qua session điều phối |
| `SPEC-sniffing.md` | Đã duyệt 2026-12-25 (D21); plan `tasks/sniffing-plan.md`; code xong T1–T7, đang T8 (nhánh `feat/sniffing`, xếp chồng lên `feat/browser-runtime`). Sửa đổi D25 (nội dung WebSocket) đã duyệt 2026-12-25; plan `tasks/sniffing-d25-plan.md`; code xong Task 9–13 (nhánh `vu-diep/analyze-sniffed-jsonl-api`), chờ soát trên bench |
| `SPEC-media.md` | Đã duyệt 2026-12-25 (D24); code xong (Task 1–8, nhánh `feat/media`), chờ soát trên bench cùng chat; plan `tasks/media-chat-plan.md` |
| `SPEC-chat.md` | Đã duyệt 2026-12-25 (D22); code xong (Task 9–16, nhánh `feat/chat` xếp chồng lên `feat/media`), chờ soát trên bench |
| `SPEC-amend-d26-d31.md` | Sửa đổi D26–D31 (bỏ mô tả dưới tiêu đề, quyền Thành viên, xóa hội thoại, modal thêm ảnh/video, phân loại và đổi tên tệp trong kho): đã duyệt 2026-12-25; code xong (Task 1–14), chờ soát trên bench; plan `tasks/d26-d31-plan.md` (nhánh `vu-diep/remove-description-fix-user`, migration `0010`, `0011`) |
| `SPEC-muse-login.md` | Đã duyệt 2026-12-25 (D32); code xong T0–T10, đã soát trên bench 2026-12-25 (thêm bước `settings.menu_settings`); plan `tasks/muse-login-plan.md` |
| `SPEC-tool-muse.md` | Đã duyệt 2026-12-25 (D32, bản 2: service Linux trong `compose.yaml` theo kết quả thử); code xong M1–M6 (nhánh `vu-diep/tool-muse`), đã soát trên bench 2026-12-25 trừ cổng S3 (video thật, cần Gmail còn lượt); plan `tasks/muse-video-plan.md` |
| `SPEC-muse-bridge.md` | Đã duyệt 2026-12-25 (D32; chọn Gmail chưa có cookie sống thì đăng nhập ngay); code xong B1–B9 (nhánh `vu-diep/select-gmail-per-chat`, migration `0013`), đã soát trên bench 2026-12-25 (hết lượt tuần hiện dưới tin) trừ cổng S3; plan `tasks/muse-video-plan.md` |
| `SPEC-mcp.md` | Đã duyệt 2026-12-25 (D33); code xong T1–T12 (nhánh `vu-diep/mcp`, xếp chồng lên `vu-diep/select-gmail-per-chat`, migration `0014`), chờ soát trên bench; plan `tasks/mcp-plan.md`; hướng dẫn `docs/mcp.md` |
| `SPEC-amend-d36.md` | Đã duyệt 2026-12-26 (D36: chat tạo ảnh Muse, dùng lại ảnh để tạo video); code xong T1–T11 (nhánh `vu-diep/muse-image`, xếp chồng lên `vu-diep/mcp`, migration `0015`), chờ soát trên bench; plan `tasks/d36-plan.md` |
| `SPEC-amend-d37.md` | Đã duyệt 2026-12-26 (D37: Meta chặn xác minh → Gmail "Cần xác minh"; chế độ `stream` xem và thao tác trình duyệt qua web); code xong T1–T12 (nhánh `vu-diep/muse-checkpoint`, cắt từ `origin/main`), đã soát trên bench 2026-12-26, tiêu chí 6 chờ người dùng; plan `tasks/d37-plan.md` |
| `SPEC-amend-d39.md` | Đã duyệt 2026-12-26 (D39: Muse từ chối bằng tiếng Việt được báo ngay, hết lời nhắc không chạy lại, ô chọn Gmail không kẹt sau đăng nhập, câu chặn an toàn có gợi ý); nhánh `vu-diep/d39-muse-refusal`; plan `tasks/d39-plan.md` |
| `SPEC-amend-d41.md` | Đã duyệt 2026-12-26 (D41: mở thẻ video của Muse, video thay thế có ghi chú, dò lại muộn, lấy lại video bỏ lỡ, phiên "unavailable" là Meta giữ); nhánh `vu-diep/d41-fallback-video`; task `tasks/d41-todo.md` |
| `SPEC-amend-d40.md` | Đã duyệt 2026-12-26 (D40: sửa lỗi của đợt khảo sát `import_email.txt`: lời từ chối của công cụ video, câu lỗi và log, quá giờ chờ không gửi lại, tiến độ, lỗi đăng nhập ghi chỗ tab, e2e tự dọn, nước ra của proxy); nhánh `vu-diep/d40-survey-fixes` (N7: `vu-diep/d40-proxy-country`); plan `tasks/d40-plan.md` |
