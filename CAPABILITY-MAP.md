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

| D26 | Bỏ mô tả dưới tiêu đề (2026-12-25, D25 đã thuộc sửa đổi sniffing ở nhánh khác): bỏ câu giải thích cố định dưới tiêu đề trang, trang đăng nhập, khung trống, đầu khối, trang lỗi; giữ dữ liệu ở dòng phụ, chữ hướng dẫn dưới ô nhập, hộp xác nhận; macro `page_header` bỏ `sub`, `empty_row` bỏ `hint`; số liệu kho media chuyển sang hàng lọc. Chi tiết `SPEC-amend-d26-d31.md`. | core, identity, proxies, gmail-accounts, xpaths, profiles, media, chat |
| D27 | Nhóm Thành viên (`member`) chỉ có `chat.use`, `media.view`, `media.upload` (2026-12-25): bỏ `default_roles=("member",)` của quyền Proxy, Gmail, Profile, Trình duyệt (sửa D15, D16, D18, D19); migration dữ liệu `0010` đặt quyền của `member` thành đúng ba quyền đó trên database đang chạy (cộng `media.manage` mới của D31); admin vẫn sửa được nhóm; không tự tạo nhóm thay thế. | identity, proxies, gmail-accounts, profiles, browser-runtime |
| D28 | Xóa hội thoại (2026-12-25, sửa phần "Ngoài phạm vi" của D22): chủ hội thoại xóa hẳn hội thoại và mọi tin, có hộp xác nhận, nút ở đầu khung và ở dòng của cột hội thoại; tệp vẫn trong kho; không xóa từng tin, không thùng rác. | chat |
| D29 | Một modal chung để thêm ảnh/video vào tin (2026-12-25): nút "+" mở modal, trên là khu dán/tải/kéo thả từ máy, dưới là kho media để chọn lại tệp đã có (không tải lên lại); tệp từ máy tải lên kho ngay, hiện ở đầu lưới, chọn sẵn; dán vào ô chữ và kéo thả vào khung chat vẫn đính kèm thẳng. | media, chat |
| D30 | Phân loại kho media (2026-12-25): lọc theo nguồn tự động (cột `source`: Tải lên, Dán, Nhận về, Mẫu) và theo loại do người dùng gắn (bảng `media_types` dùng chung, mỗi tệp tối đa một loại); quản lý loại ở panel trang kho; gắn loại trong trình chiếu và lúc tải lên trong modal (D29); quyền mới `media.manage` (Thành viên có); migration `0011`. | media |
| D31 | Tên tệp luôn hiện dưới ô của kho; đổi tên tệp trong trình chiếu (giữ đuôi, giữ `original_name` để tra, tải về dùng tên mới; cột mới `media_items.name`). | media |
| D34 | Thêm Gmail là xong (2026-12-25; D32 là Muse, D33 là bản nháp MCP): thêm Gmail (từng cái hoặc nhập danh sách) thì tự tạo một profile riêng (tên = email, Windows, đúng 1 Gmail) và gắn proxy: chọn trong kho, dán proxy mới, hoặc tự chọn proxy "Sống" ít profile dùng nhất (bỏ VN, dùng chung khi hết proxy riêng; việc trên một Gmail kiểm sống 3 proxy đầu cùng lúc); không có proxy sống thì profile không proxy kèm cảnh báo; bảng Gmail có cột Profile, "Tạo profile", "Gắn proxy", "Tạo profile đã chọn", lọc Profile; xóa Gmail xóa luôn profile chỉ giữ Gmail đó; ô phụ của form thêm thu gọn vào "Thông tin khác"; `gmail-accounts` mở chỗ gắn `AccountExtension`, `profiles` gắn vào; không migration. Đã duyệt 2026-12-25; code xong Task 1–14 (nhánh `vu-diep/xu-ly-gmail-voi-profile-proxy`), chờ soát trên bench; giới hạn 100 profile mỗi lần nhập (người dùng chọn 2026-12-26); chi tiết `SPEC-amend-d34.md`, plan `tasks/d34-plan.md`. | gmail-accounts, profiles, proxies |
| D35 | Dán nhiều proxy và nhiều Gmail một lần (2026-12-25, xây trên D34): panel "Nhập danh sách" ở `/gmail` có hai ô Proxy và Gmail; proxy trong ô dán được kiểm tra ngay lúc nhập (dò loại hoặc kiểm, lưu kết quả; proxy đã có thì kiểm lại); Gmail mới mặc định "Đang dùng" (ô chọn, form thêm một Gmail giữ "Chưa dùng"); dòng Gmail nhận dấu cách làm dấu ngăn (sửa D16); tự chọn proxy đếm theo số Gmail đang dùng proxy thay vì số profile (sửa giả định 4 của D34, áp mọi chỗ tự chọn); bảng kết quả có email → proxy; `/proxies` nhập "Tự nhận" lưu luôn kết quả dò loại thành "Hoạt động"; không migration. Đã duyệt 2026-12-25. **Sửa đổi 1** (2026-12-26, sau khi người dùng xem trên bench): bỏ ô Proxy, panel chỉ còn ô Gmail, proxy lấy từ kho (nhập ở `/proxies`); chi tiết `SPEC-amend-d35.md`, plan `tasks/d35-plan.md` (nhánh `vu-diep/import-munty-email`, xếp chồng lên nhánh D34). | gmail-accounts, profiles, proxies |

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
| `SPEC-sniffing.md` | Đã duyệt 2026-12-25 (D21); plan `tasks/sniffing-plan.md`; code xong T1–T7, đang T8 (nhánh `feat/sniffing`, xếp chồng lên `feat/browser-runtime`) |
| `SPEC-media.md` | Đã duyệt 2026-12-25 (D24); code xong (Task 1–8, nhánh `feat/media`), chờ soát trên bench cùng chat; plan `tasks/media-chat-plan.md` |
| `SPEC-chat.md` | Đã duyệt 2026-12-25 (D22); code xong (Task 9–16, nhánh `feat/chat` xếp chồng lên `feat/media`), chờ soát trên bench |
| `SPEC-amend-d26-d31.md` | Sửa đổi D26–D31 (bỏ mô tả dưới tiêu đề, quyền Thành viên, xóa hội thoại, modal thêm ảnh/video, phân loại và đổi tên tệp trong kho): đã duyệt 2026-12-25; code xong (Task 1–14), chờ soát trên bench; plan `tasks/d26-d31-plan.md` (nhánh `vu-diep/remove-description-fix-user`, migration `0010`, `0011`) |
