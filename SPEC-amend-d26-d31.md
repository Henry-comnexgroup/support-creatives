# Spec: sửa đổi D26–D31 — bỏ mô tả dưới tiêu đề, quyền Thành viên, xóa hội thoại, modal thêm ảnh/video, phân loại và đổi tên tệp trong kho

Trạng thái:

- **D26–D29 đã duyệt** ngày 2026-12-25: câu 6 theo câu trả lời của người dùng (một modal chung), các câu 1–5, 7, 8 theo đề xuất.
- **D30–D31 đã duyệt** ngày 2026-12-25 (bổ sung theo yêu cầu thứ 5 của người dùng cùng ngày), câu 9–13 theo đề xuất. D30–D31 thêm quyền `media.manage` cho Thành
  viên và thêm phần lọc, gắn loại vào modal của D29; các chỗ đó có ghi "(D30)", "(D31)".
- **Code xong** Task 1–14 (gate xanh), chờ soát trên bench (Task 15).

Plan: `tasks/d26-d31-plan.md`. Nhánh `vu-diep/remove-description-fix-user`, cắt từ `origin/main` (`e3e7c46`).

Năm yêu cầu của người dùng ngày 2026-12-25:

1. Trong hệ thống, chỗ nào có chữ dạng "tiêu đề, mô tả ở bên dưới" thì bỏ mô tả đi.
2. Sửa lại quyền của tài khoản người dùng: chỉ có Chat và Kho media.
3. Chat cho phép xóa chat.
4. Cho phép chọn lại media đã có trong kho.
5. (bổ sung) Kho media sẽ lưu rất nhiều loại ảnh và video: phân loại ra để sau này dùng lại cho dễ. Có một loại do người dùng
   tự gắn, để dùng lại tệp đó nhiều hơn: thêm chức năng gắn loại cho người dùng. Đồng thời cho người dùng xem và đổi tên tệp.

Đây là sửa đổi của các module đã có, không thêm module. Mỗi quyết định làm và kiểm được riêng:

| # | Quyết định | Module chạm tới |
|---|---|---|
| D26 | Bỏ mô tả nằm dưới tiêu đề | `core` (macro chung), `identity`, `proxies`, `gmail-accounts`, `xpaths`, `profiles`, `media`, `chat` |
| D27 | Nhóm Thành viên (`member`) chỉ còn quyền Chat và Kho media | `identity` (migration dữ liệu), `proxies`, `gmail-accounts`, `profiles`, `browser-runtime` |
| D28 | Xóa hội thoại | `chat` |
| D29 | Một modal chung để thêm ảnh/video vào tin: tải lên ở trên, chọn từ kho media ở dưới | `media` (modal dùng chung), `chat` |
| D30 | Phân loại kho media: lọc theo nguồn (tự động) và theo loại do người dùng gắn | `media` (trang kho, trình chiếu, modal) |
| D31 | Tên tệp luôn hiện dưới ô, đổi được tên tệp | `media` |

Số D25 đã thuộc sửa đổi sniffing (ghi WebSocket, worktree `plankton`), nên spec này bắt đầu từ D26. Các quyết định đã duyệt được
ghi vào `CAPABILITY-MAP.md`, và spec của từng module có dòng "(D2x)" trỏ về đây.

Quy ước chung theo `SPEC-core.md`; quyền theo `SPEC-identity.md`; chat theo `SPEC-chat.md`; kho theo `SPEC-media.md`. Spec này
chỉ ghi phần thay đổi.

## Giả định

1. "Tài khoản users" ở yêu cầu 2 là **nhóm Thành viên** (`member`): nhóm mặc định của mọi tài khoản mới không phải quản trị.
   Nhóm Quản trị viên (`admin`) vẫn luôn có mọi quyền, không đổi.
2. "Xóa chat" ở yêu cầu 3 là **xóa cả một hội thoại** (mọi tin trong đó). Xóa từng tin nhắn không làm ở đợt này.
3. "Chọn lại media từ kho" ở yêu cầu 4 là: ở ô nhập tin, ngoài chọn tệp từ máy, người dùng **chọn được ảnh/video đã nằm trong
   kho media** (kho dùng chung, D24) để gửi kèm, không phải tải lên lại. Cả hai cách nằm trong **một modal chung** mở từ nút
   "+" (đã chốt theo câu trả lời câu 6, xem D29).
4. "Mô tả" ở yêu cầu 1 là **câu giải thích cố định** do app viết sẵn dưới một tiêu đề. **Dữ liệu** hiện ở dòng phụ (email dưới
   tên người, địa chỉ dưới tên proxy, mô tả do người dùng gõ cho XPath hay nhóm quyền...) và **chữ hướng dẫn dưới ô nhập
   trong form** không phải mô tả, vẫn giữ. Danh sách đầy đủ ở D26.

5. (D30) "Phân nguồn loại" ở yêu cầu 5 có hai phần: **nguồn** là cách tệp vào kho, app biết sẵn (cột `source`: tải lên, dán,
   nhận về, mẫu); **loại** là nhóm do người dùng tự đặt tên và tự gắn cho tệp (ví dụ "Mẫu áo", "Logo"), dùng chung cho cả kho.
   Mỗi tệp có tối đa một loại.
6. (D31) "Hiển thị và đổi tên file": tên tệp luôn hiện dưới mỗi ô của kho (hiện nay chỉ hiện khi rê chuột), và người có quyền đổi
   được tên tệp. Tên mới dùng cho cả kho (mọi người thấy) và cho tải về.

Cả sáu giả định đã được xác nhận khi duyệt.

## D26 — Bỏ mô tả dưới tiêu đề

### Objective

Giao diện gọn hơn: tiêu đề đứng một mình, không có dòng chữ xám giải thích bên dưới.

### Bỏ

| Nhóm | Chỗ | Chữ bị bỏ |
|---|---|---|
| A1 Đầu trang | `/roles` Nhóm quyền | "Mỗi người có thể thuộc nhiều nhóm; quyền của họ là tổng quyền của các nhóm." |
| | `/profiles` Profile | "Mỗi profile là một máy riêng: fingerprint cố định, thư mục dữ liệu riêng, tối đa một proxy." |
| | `/xpaths` XPath | "Code gọi theo mã định danh; đổi giá trị ở đây có hiệu lực ngay, không cần sửa code." |
| | `/_ui` Bộ giao diện (chỉ có khi chưa chạy thật) | "Mọi thành phần dùng chung. Trang này chỉ có khi chưa chạy thật (SC_ENV khác prod)." |
| | `/media` Kho media | dòng nhắc "Kho dùng chung: ai có quyền xem kho đều thấy các tệp này." |
| A2 Đăng nhập | `/login` | "Dùng email và mật khẩu mà quản trị viên đã cấp cho bạn." |
| A3 Khung trống | bảng Tài khoản | "Thử bỏ bớt điều kiện lọc hoặc từ khóa." |
| | bảng Proxy | "Thêm proxy hoặc dán danh sách của nhà cung cấp." |
| | bảng Gmail | "Thêm tài khoản hoặc dán danh sách email\|mật khẩu của người bán." |
| | bảng Profile | "Thêm một profile để có một máy riêng với fingerprint cố định." |
| | bảng XPath | "Thêm XPath để code gọi theo mã định danh." |
| | bảng mẫu ở `/_ui` | "Bấm “Thêm mới” để tạo bản ghi đầu tiên." |
| | Chat chưa có hội thoại | "Tạo một hội thoại để bắt đầu nhắn tin, gửi ảnh và video." |
| | Kho media trống | "Ảnh và video gửi trong Chat sẽ nằm ở đây." (bổ sung lúc lên plan) |
| | Kho media lọc không ra | "Thử bỏ bớt điều kiện lọc hoặc tìm tên khác." (bổ sung lúc lên plan) |
| | Trang chủ `/` | câu sau "Những mục bạn được phép dùng hiện ở đó." (giữ câu đậm "Chọn một mục ở menu bên trái.") |
| A4 Câu mở đầu khối | panel Lịch sử XPath | "Mỗi lần đổi giá trị được giữ lại, mới nhất ở trên (tối đa 50 lần gần nhất)." |
| | khối Fingerprint trong panel profile | "Fingerprint được sinh một lần và giữ nguyên ở mọi lần mở." |
| A5 Trang lỗi | 403, 404, 500 | câu xám dưới tiêu đề (giữ "Lỗi 403", tiêu đề và nút "Về trang chủ") |

**Dòng số liệu của Kho media** ("1.234 tệp · 12,3 GB") là số liệu chứ không phải mô tả: chuyển sang bên phải hàng lọc, cùng
hàng với nhóm nút Tất cả / Ảnh / Video và ô tìm. Nhờ vậy không trang nào còn dòng phụ dưới tiêu đề.

**Chặn tái xuất hiện:** macro `page_header` bỏ tham số `sub`, macro `empty_row` bỏ tham số `hint`; CSS `.pg-h .sub` và
`.media-note` bị xóa. Template nào còn truyền tham số cũ sẽ lỗi ngay khi render, test bắt được.

### Giữ

| Nhóm | Ví dụ | Lý do |
|---|---|---|
| K1 Dữ liệu ở dòng phụ | email dưới tên người dùng; địa chỉ dưới tên proxy; ghi chú dưới tên profile, Gmail; mô tả của XPath dưới mã; mô tả của nhóm quyền dưới tên nhóm; đoạn tin cuối dưới tên hội thoại; tên nhóm quyền dưới tên ở chân sidebar; giờ, người mở dưới trạng thái trình duyệt | là dữ liệu của bản ghi, bỏ đi thì mất thông tin |
| K2 Hướng dẫn và lỗi của ô nhập | "Tối đa một proxy. Một proxy dùng chung được cho nhiều profile."; định dạng dán danh sách proxy/Gmail; câu báo lỗi dưới ô | cần để nhập đúng |
| K3 Hộp xác nhận, thông báo nhanh, ghi chú cảnh báo (`note`) | "Xóa hội thoại …?", toast, ghi chú vàng/đỏ | là nội dung chính, không phải mô tả |

## D27 — Nhóm Thành viên chỉ có Chat và Kho media

### Objective

Tài khoản thuộc nhóm Thành viên chỉ thấy và dùng được **Chat** và **Kho media**. Proxy, Gmail, Profile, Trình duyệt thành việc
của quản trị viên, hoặc của nhóm quyền admin tạo riêng.

### Quyền của nhóm Thành viên

| Quyền | Trước | Sau |
|---|---|---|
| `chat.use` | có | **có** |
| `media.view`, `media.upload` | có | **có** |
| `media.manage` (D31, quyền mới) | chưa có | **có** |
| `proxies.view`, `proxies.manage` | có (D15) | không |
| `gmail.view`, `gmail.manage`, `gmail.reveal` | có (D16) | không |
| `profiles.view`, `profiles.manage` | có (D18) | không |
| `browser.run` | có (D19) | không |
| `xpaths.*`, `sniffing.*`, `users.*`, `roles.manage` | không | không |

- **Database mới:** 8 quyền trên bỏ `default_roles=("member",)` trong `permissions.py` của từng module, nên lần khởi động đầu
  không cấp cho Thành viên.
- **Database đang chạy** (bench, máy đang dùng): migration dữ liệu `0010_member_chat_media` đặt quyền của nhóm `member` thành
  **đúng** `chat.use`, `media.view`, `media.upload`, `media.manage`: gỡ mọi quyền khác (kể cả quyền admin đã tick thêm tay),
  thêm quyền nào trong các quyền này còn thiếu (khóa chưa có trong bảng `permissions` thì bỏ qua: `media.manage` mới, lúc
  khởi động được cấp cho Thành viên nhờ `default_roles`). Migration chỉ sửa dữ liệu, không đổi bảng. `downgrade` trả lại 8 quyền cũ cho `member`.
  Cần migration vì `default_roles` chỉ có tác dụng lần đầu quyền xuất hiện (`SPEC-identity.md`).
- **Sau migration, admin vẫn sửa được** quyền của nhóm Thành viên ở trang Nhóm quyền như trước (D4); khởi động lại không tự gỡ.
- **Nhóm khác** (do admin tạo) và nhóm `admin` không bị đụng tới.
- **Không đổi theo quyền:** Trang chủ `/`, Tài khoản của tôi, Đổi mật khẩu, Đăng xuất: ai đăng nhập cũng dùng được.
- **Hệ quả:** người đang thuộc nhóm Thành viên mất quyền Proxy, Gmail, Profile, Trình duyệt ngay khi bản này chạy. Ai còn cần
  thì admin tạo một nhóm có các quyền đó (ví dụ "Vận hành") và thêm người vào; spec này không tự tạo nhóm đó.

Thành viên mở thẳng `/proxies`, `/gmail`, `/profiles` hay route trình duyệt thì bị 403 như mọi trường hợp thiếu quyền; menu
chỉ còn "Chat" và "Kho media".

## D28 — Xóa hội thoại

### Objective

Người dùng xóa được hội thoại của chính mình, ví dụ hội thoại thử, hội thoại đã xong việc.

### Hành vi

- **Chỗ bấm:**
  - đầu khung chat: nút thùng rác cạnh nút bút đổi tên, nhãn "Xóa hội thoại";
  - cột hội thoại: rê chuột lên một dòng thì hiện nút thùng rác ở bên phải dòng đó (xóa được mà không phải mở hội thoại).
- **Xác nhận** bằng hộp xác nhận có sẵn của app: "Xóa hội thoại “<tên>”? Mọi tin nhắn trong hội thoại sẽ mất hẳn, không khôi
  phục được. Ảnh, video vẫn còn trong Kho media." Nút "Xóa" (đỏ) và "Hủy".
- **Xóa hẳn:** xóa hội thoại, mọi tin nhắn và liên kết tin–tệp (khóa ngoại `CASCADE` đã có từ migration `0009`). Không có thùng
  rác, không khôi phục.
- **Tệp ảnh/video vẫn nằm trong kho** (kho không xóa tệp, D24); `media_items` và tệp trên volume không đổi.
- **Sau khi xóa:**
  - xóa hội thoại đang mở: chuyển sang hội thoại có tin mới nhất còn lại; không còn hội thoại nào thì hiện khung "Chưa có hội
    thoại nào" với nút "Bắt đầu hội thoại";
  - xóa hội thoại khác từ cột hội thoại: ở nguyên chỗ, cột hội thoại cập nhật;
  - thông báo nhanh "Đã xóa hội thoại “<tên>”".
- **Tên được giải phóng:** đặt hoặc tạo lại hội thoại cùng tên được ngay. Tên hệ thống "Hội thoại N" vẫn theo quy tắc cũ (số kế
  tiếp chưa dùng, giả định 3 của `SPEC-chat.md`); số của hội thoại đã xóa có thể được dùng lại.
- **Tab khác đang mở hội thoại vừa bị xóa:** lần hỏi tin mới kế tiếp nhận 404 thì ngừng hỏi và hiện dòng "Hội thoại này đã bị
  xóa." kèm liên kết về `/chat`; bấm Gửi cũng nhận 404 và hiện cùng câu, chữ đã gõ vẫn còn trong ô nhập.
- **Chỉ chủ hội thoại** xóa được; hội thoại của người khác hoặc không có → 404, như các route chat khác. Dùng quyền `chat.use`
  có sẵn, không thêm quyền.

### HTTP và hợp đồng

| Route | Việc |
|---|---|
| `POST /chat/{id}/delete` | Xóa hội thoại của chính mình. Cần `chat.use` và CSRF. Form thường (hộp xác nhận `data-confirm` có sẵn), trả 303 kèm thông báo nhanh: về `/chat` khi xóa hội thoại đang mở; về hội thoại đang mở (trường `current`) khi xóa từ cột hội thoại một hội thoại khác. |

Thêm vào `app/modules/chat/service.py`:

```python
delete_conversation(db, user_id, conversation_id) -> str  # trả tên đã xóa; không phải của mình → ChatNotFoundError
```

Cho module gửi/nhận gắn sau (mục "Hợp đồng" của `SPEC-chat.md`, bổ sung):

- bảng liên kết hội thoại với kênh bên ngoài phải trỏ tới `chat_conversations` bằng khóa ngoại `ON DELETE CASCADE`;
- handler gửi có thể gặp tin đã bị xóa giữa chừng: `set_delivery` khi đó báo `ChatNotFoundError`, handler bắt lỗi đó và bỏ qua.
  `deliver` đã tự bỏ qua tin không còn.

## D29 — Một modal chung để thêm ảnh/video: tải lên ở trên, kho media ở dưới

### Objective

Người dùng gửi lại một ảnh/video đã có trong kho (của hội thoại khác, hoặc do người khác tải lên) mà không phải tìm lại tệp trên
máy và tải lên lại. Hiện tại chỉ "Đưa vào tin nhắn" được tệp nằm trong chính hội thoại đang mở.

Theo câu trả lời của người dùng ngày 2026-12-25 (câu 6): **một nút chung**. Bấm nút thì mở modal, **phía trên là chỗ dán, tải
ảnh, kéo ảnh từ máy vào; phía dưới là kho media**.

### Nút

- Nút "+" có sẵn ở bên trái ô nhập, đổi nhãn thành "Thêm ảnh, video". Bấm thì **mở modal**, không mở thẳng hộp chọn tệp của máy
  như hiện nay. Không thêm nút thứ hai.
- Nút chỉ hiện với người có `media.upload` (như hiện nay).

### Modal "Thêm ảnh, video"

Khung giữa màn hình, rộng tối đa khoảng 960 px, cao tối đa 85% màn hình. Đóng bằng Esc, nút X hoặc "Hủy". Bố cục từ trên xuống:

1. **Đầu modal:** tiêu đề "Thêm ảnh, video", nút X.
2. **Khu tải lên** (phía trên, viền nét đứt):
   - chữ "Kéo thả ảnh, video vào đây hoặc dán (Ctrl+V)" và nút **"Chọn từ máy"** (mở hộp chọn tệp `accept="image/*,video/*"`,
     chọn nhiều);
   - kéo tệp vào bất kỳ đâu trong modal thì khu này sáng viền "Thả ảnh hoặc video vào đây";
   - dán (Ctrl+V) khi modal đang mở thì nhận ảnh/video trong clipboard;
   - tệp không phải ảnh/video: báo "Chỉ nhận ảnh và video: <tên>" ngay trong khu tải lên, bỏ qua tệp đó;
   - (D30) ô chọn "Gắn loại cho tệp tải lên", cần `media.manage`.
3. **Kho media** (phía dưới, cuộn riêng):
   - lọc Tất cả / Ảnh / Video, (D30) ô chọn Loại và Nguồn, ô tìm theo tên tệp (không dấu, không phân biệt hoa thường), giống
     trang `/media`;
   - lưới ô ảnh đại diện như trang `/media` (macro `media_thumb`, video có thời lượng), mới nhất trước; mỗi lần tải 60 ô, cuộn
     tới cuối thì tải thêm;
   - (D31) tên tệp luôn hiện dưới ô; rê chuột thấy đủ tên và dung lượng; (D30) tệp có loại hiện chip tên loại;
   - kho trống: "Kho chưa có tệp nào."; lọc không ra gì: "Không có tệp nào khớp.";
   - hiện **mọi tệp trong kho** của mọi người (kho dùng chung, D24).
4. **Chân modal:** "Đã chọn N", nút "Hủy" và nút chính **"Đưa vào tin nhắn"** (khóa khi chưa chọn gì).

### Chọn tệp

- **Bấm một ô trong kho** để chọn, bấm lại để bỏ chọn. Ô đã chọn có viền màu nhấn và số thứ tự chọn (1, 2, 3…).
- **Tệp đưa vào từ khu tải lên** (dán, kéo thả, "Chọn từ máy"):
  - được tải lên kho ngay (như ô nhập hiện nay: một request một tệp, tạo ảnh đại diện trong trình duyệt);
  - hiện thành ô ở **đầu lưới kho**, đã được chọn sẵn, có ảnh xem trước lấy từ máy và thanh tiến trình;
  - tệp đã có trong kho (trùng nội dung, `existed: true`): không thêm ô mới, chọn luôn ô sẵn có của tệp đó;
  - lỗi khi tải (mất mạng, ổ đầy...): ô viền đỏ kèm lý do, bị bỏ chọn và không chọn lại được;
  - bỏ chọn một tệp đang tải thì **hủy tải**; bỏ chọn sau khi tải xong thì tệp vẫn nằm trong kho (kho không xóa, D24).
- **Tệp đã có trong ô nhập** hiện mờ với nhãn "Đã có trong tin", không chọn được.
- **Tối đa 10 tệp mỗi tin:** số chọn được là `10 − số tệp đang có trong ô nhập`. Chọn thêm, hoặc thả vào nhiều tệp hơn số chỗ
  còn lại, thì nhận đủ số chỗ, báo "Mỗi tin tối đa 10 tệp" và không nhận phần thừa.

### Đưa vào tin nhắn, hủy

- **"Đưa vào tin nhắn":** đóng modal; mọi tệp đã chọn vào ô nhập theo thứ tự chọn, focus về ô chữ.
  - tệp từ kho và tệp đã tải xong: vào ô nhập như tệp đã xong, không tải lên lại (cùng cách với "Đưa vào tin nhắn" của trình
    chiếu);
  - tệp **còn đang tải**: chuyển sang ô nhập và tải tiếp ở đó với thanh tiến trình; nút Gửi bị khóa "Đang tải N tệp…" như
    hiện nay.
- **"Hủy", Esc, X:** đóng modal, ô nhập giữ nguyên; tệp đang tải dở bị hủy; tệp đã tải xong vẫn nằm trong kho.

### Giữ nguyên ngoài modal

Dán (Ctrl+V) vào ô chữ và kéo thả tệp vào khung chat **vẫn đính kèm thẳng** như hiện nay (giả định 5 của `SPEC-chat.md`), không
qua modal. Xem câu hỏi 7.

### Quyền

- Mở modal, tải lên: `media.upload` (như nút "+" hiện nay).
- Phần kho media trong modal cần thêm `media.view`. Thiếu `media.view` thì modal chỉ có khu tải lên. (Thành viên có cả hai, D27.)

### HTTP và hợp đồng

| Route | Việc |
|---|---|
| `GET /media/picker?kind=&type=&source=&q=&page=` | Một trang 60 ô cho phần kho của modal, dạng HTML, mỗi ô mang `viewer_entry` của tệp; header `X-Has-More: 1/0`. Cùng bộ lọc và thứ tự với trang `/media`. Cần `media.view`. |

Tải lên vẫn qua `POST /media/uploads` có sẵn (D30 thêm header `X-Media-Type` để gắn loại). Gửi tin không đổi: `POST /chat/{id}/messages` đã nhận mọi `media_ids` có trong kho
(đã có test "gửi kèm tệp đã có trong một tin cũ"), vẫn cần `media.upload` khi có tệp.

Phía trình duyệt, `media.js` thêm modal như một thành phần dùng chung của `media` (như trình chiếu):

```js
Media.openPicker({
  max,          // số tệp còn chọn được
  exclude,      // mảng id đã có trong ô nhập
  canBrowse,    // có media.view: hiện phần kho
  canManage,    // (D30) có media.manage: hiện ô "Gắn loại cho tệp tải lên"
  onPick(picks) {},  // theo thứ tự chọn; mỗi pick là { entry } (đã xong) hoặc { file, job } (đang tải, job của Media.upload)
});
```

`chat.js` mở modal từ nút "+"; pick đã xong đưa vào bằng `addEntry` có sẵn; pick đang tải đưa vào ô nhập kèm `job` để ô nhập
hiện tiến trình tiếp.

## D30 — Phân loại kho media: nguồn và loại do người dùng gắn

### Objective

Kho sẽ có rất nhiều ảnh và video. Người dùng cần tách chúng thành nhóm để tìm lại và dùng lại nhanh, ở cả trang Kho media lẫn
trong modal thêm ảnh/video của chat (D29). Có hai cách phân loại:

- **Nguồn:** app tự biết tệp vào kho bằng đường nào, không ai phải làm gì;
- **Loại:** người dùng tự đặt tên nhóm và tự gắn cho tệp, để đánh dấu các tệp sẽ dùng lại nhiều.

### Nguồn (tự động)

Lấy từ cột `source` đã có (giả định 11 của `SPEC-media.md`):

| Hiện là | Giá trị | Tệp vào kho bằng |
|---|---|---|
| Tải lên | `upload` | chọn từ máy, kéo thả |
| Dán | `paste` | dán (Ctrl+V) |
| Nhận về | `incoming` | module gửi/nhận (gắn sau) |
| Mẫu | `demo` | lệnh demo của chat |

Không đổi được nguồn của một tệp. Tệp trùng nội dung giữ nguồn của lần đầu (như tên, D24).

### Loại (người dùng gắn)

- **Danh sách loại dùng chung** cho cả kho (như kho dùng chung, D24), ví dụ "Mẫu áo", "Logo", "Video quảng cáo".
- **Mỗi tệp tối đa một loại.** Tệp chưa gắn là "Chưa phân loại".
- **Tên loại:** 1–50 ký tự sau khi bỏ khoảng trắng hai đầu; không trùng tên loại khác (không phân biệt hoa thường, "Logo" trùng
  " logo "); trùng thì báo "Đã có loại tên này", không lưu.
- **Quản lý danh sách** ở trang `/media`: nút "Loại" ở đầu trang mở panel bên phải (như các panel khác của app):
  - mỗi dòng: tên loại, số tệp đang mang loại đó, nút đổi tên (sửa tại chỗ, Enter lưu, Esc hủy), nút xóa;
  - ô "Thêm loại" ở đầu panel;
  - xóa loại thì hỏi xác nhận "Xóa loại “<tên>”? <N> tệp sẽ thành Chưa phân loại, tệp không bị xóa." Xóa xong các tệp đó thành
    Chưa phân loại.
- **Gắn loại cho một tệp** trong trình chiếu (ở trang `/media` và ở chat, vì hai nơi dùng chung trình chiếu): thanh trên có ô
  chọn "Loại" (Chưa phân loại, các loại theo tên A→Z, dòng cuối "+ Loại mới…"). Đổi là lưu ngay, thông báo nhanh "Đã gắn loại
  “<tên>”" (hoặc "Đã bỏ loại"). "+ Loại mới…" hỏi tên trong một ô nhỏ, tạo loại rồi gắn luôn.
- **Gắn loại lúc tải lên** trong modal thêm ảnh/video (D29): khu tải lên có ô chọn "Gắn loại cho tệp tải lên" (mặc định "Chưa
  phân loại", có "+ Loại mới…"). Tệp tải lên trong modal được gắn loại đang chọn **lúc bắt đầu tải** tệp đó. Tệp trùng nội dung
  đã có trong kho: chỉ gắn khi tệp đó chưa có loại; đã có loại thì giữ nguyên.
- **Trên ô** (trang `/media` và modal): tệp có loại hiện một chip nhỏ tên loại ở góc trên bên trái.

### Lọc

- Trang `/media` và phần kho của modal có thêm hai ô chọn cạnh nhóm nút Tất cả / Ảnh / Video và ô tìm:
  - **Loại:** Tất cả loại / Chưa phân loại / từng loại (A→Z);
  - **Nguồn:** Tất cả nguồn / Tải lên / Dán / Nhận về / Mẫu.
- Các bộ lọc kết hợp với nhau (thỏa tất cả). Địa chỉ trang: `/media?kind=&type=&source=&q=&page=`, trong đó `type` là `none`
  (Chưa phân loại) hoặc mã loại. Trình chiếu của trang kho lướt theo bộ lọc đang chọn, như cũ.
- Modal mở lại trong cùng trang chat thì giữ bộ lọc lần trước; tải lại trang thì về mặc định.

### Ngoài phạm vi

- nhiều loại (nhãn) cho một tệp, loại lồng nhau (thư mục)
- loại riêng từng người
- gắn loại hàng loạt (chọn nhiều tệp rồi gắn một loại)
- sắp xếp khác "mới nhất trước"

## D31 — Hiện và đổi tên tệp

### Hiện tên

- Lưới `/media` và phần kho của modal: **tên tệp luôn hiện dưới mỗi ô** (một dòng, dài thì cắt "…"); rê chuột thấy đủ tên và dung
  lượng. Hiện nay tên chỉ hiện khi rê chuột.
- Trình chiếu hiện tên ở thanh trên như cũ. Khung chat giữ nguyên, chỉ có ảnh đại diện (D22).

### Đổi tên

- **Ở đâu:** trình chiếu (trang `/media` và chat). Bấm tên hoặc nút bút cạnh tên ở thanh trên → ô sửa tại chỗ; Enter lưu, Esc hủy
  (như đổi tên hội thoại).
- **Đuôi tệp giữ nguyên:** ô chỉ sửa phần tên, đuôi (".jpg", ".mp4") hiện cố định sau ô. Tên không có đuôi thì dùng đuôi theo
  định dạng của tệp.
- **Kiểm tra:** 1–200 ký tự sau khi bỏ khoảng trắng hai đầu; bỏ ký tự điều khiển, `/` và `\`. Rỗng thì báo "Tên tệp không được
  trống" ngay dưới ô, giữ chữ đã gõ, không lưu. Hai tệp được phép trùng tên.
- **Sau khi lưu:** tên mới hiện ở trình chiếu và ô trong lưới, tìm theo tên mới được (không dấu, không phân biệt hoa thường),
  **tải về dùng tên mới**; thông báo nhanh "Đã đổi tên tệp". Tên áp dụng cho cả kho, mọi người thấy tên mới.
- **Tên lúc tải lên vẫn được giữ** (cột `original_name` không đổi) và hiện trong dòng thông tin của trình chiếu, dạng "Tên lúc tải
  lên: IMG_1234.jpg", chỉ khi khác tên hiện tại. Tìm kiếm chỉ theo tên hiện tại.
- Tệp trùng nội dung tải lên lại không đổi tên hiện tại (như D24).

## D30, D31 — Quyền, dữ liệu, HTTP

### Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `media.manage` (mới) | Đổi tên tệp, gắn loại cho tệp, thêm/sửa/xóa loại | `member` (và `admin`) |

- Xem loại, lọc theo loại và nguồn: `media.view`.
- Thiếu `media.manage`: trình chiếu hiện tên và loại dạng chữ, không có nút bút, không có ô chọn loại; trang kho không có nút
  "Loại"; modal không có ô "Gắn loại cho tệp tải lên".

### Dữ liệu (migration `0011_media_types`)

Bảng mới `media_types`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `name` | 1–50 ký tự, đã bỏ khoảng trắng hai đầu |
| `name_key` | `name` chữ thường, unique (chặn trùng khi hai request chạy cùng lúc) |
| `created_by_id` | Khóa ngoại tới `users`, `SET NULL` |
| `created_at`, `updated_at` | Giờ UTC |

Bảng `media_items` thêm:

| Cột | Ghi chú |
|---|---|
| `name` | Tên hiện tại (D31), tối đa 255 ký tự. Migration chép từ `original_name`; tệp mới lấy bằng `original_name` lúc tạo |
| `type_id` | Khóa ngoại tới `media_types`, `SET NULL` (xóa loại thì tệp thành Chưa phân loại); trống = Chưa phân loại |

- `name_key` (đã có) từ nay tính theo `name`; migration không phải tính lại vì `name` = `original_name` lúc chép.
- Chỉ mục thêm: (`type_id`, `created_at`), (`source`, `created_at`).

### HTTP

| Route | Việc |
|---|---|
| `GET /media`, `GET /media/entries`, `GET /media/picker` | Thêm tham số lọc `type` (`""`, `none`, mã loại) và `source` (`""`, `upload`, `paste`, `incoming`, `demo`). |
| `GET /media/types` | JSON `[{id, name, count}]` theo tên A→Z, cho ô chọn ở trình chiếu và modal. Cần `media.view`. |
| `GET /media/types/panel` | Panel quản lý loại (HTMX). Cần `media.manage`. |
| `POST /media/types` | Tạo loại (`name`). Trùng hoặc sai độ dài → 422 kèm câu báo. Trả loại vừa tạo (JSON khi gọi từ JS, panel khi gọi từ panel). Cần `media.manage`. |
| `POST /media/types/{id}` | Đổi tên loại, kiểm như tạo. Cần `media.manage`. |
| `POST /media/types/{id}/delete` | Xóa loại; tệp mang loại đó thành Chưa phân loại. Cần `media.manage`. |
| `POST /media/{id}/name` | Đổi tên tệp (`name` là phần tên, không đuôi). Trả JSON `viewer_entry`; sai → 422 kèm `error`. Cần `media.manage`. |
| `POST /media/{id}/type` | Gắn loại (`type_id`, rỗng = Chưa phân loại). Trả JSON `viewer_entry`; loại không có → 422. Cần `media.manage`. |
| `POST /media/uploads` | Thêm header không bắt buộc `X-Media-Type` (mã loại): gắn cho tệp mới, hoặc tệp đã có mà chưa có loại. Có header này mà không có `media.manage` → bỏ qua header (vẫn tải lên). |

Mọi route `POST` cần CSRF như các route khác.

### Hợp đồng

`viewer_entry` thêm: `name` (tên hiện tại, thay cho `original_name` trước đây), `base_name`, `extension`, `original_name`,
`type_id`, `type_name`, `source`, `source_label`. `store_file(...)` không đổi (tệp từ module nhận chưa có loại).

## Tech Stack

Không thêm thư viện Python hay JS, không thêm icon (dùng `plus`, `image`, `trash-2`, `x`, `pencil`, `list-filter` có sẵn).

## Commands

Theo `SPEC-core.md`:

```
uv run ruff check . ; uv run ruff format --check .        # lint
uv run pytest --cov                                       # gate: unit + integration + browser (cần Chromium), coverage ≥ 80%
uv run pytest -m browser                                  # chỉ test trình duyệt (app chạy trong tiến trình pytest, không cổng công khai)
docker build --target test -t support-creatives:test . ; docker run --rm --shm-size=1g support-creatives:test   # bộ test trên Linux
uv run alembic upgrade head                               # chạy migration 0010 trên database dev
SC_BASE_URL=http://localhost:8000 uv run pytest e2e       # e2e trên bench, chỉ khi mọi task xong
```

## Project Structure (file sẽ chạm tới)

```
app/web/templates/_macros.html                      → page_header bỏ sub, empty_row bỏ hint (D26)
app/web/templates/{home,ui_kit}.html, errors/*.html → D26
app/web/static/css/app.css                          → bỏ .pg-h .sub, .media-note; thêm nút xóa hội thoại, modal thêm ảnh/video (D26, D28, D29)
app/modules/identity/templates/identity/{login,roles,_users_table}.html            → D26
app/modules/{proxies,gmail_accounts,profiles,xpaths}/templates/**                    → D26
app/modules/{proxies,gmail_accounts,profiles,browser_runtime}/permissions.py         → bỏ default_roles (D27)
migrations/versions/0010_member_chat_media.py                                        → D27 (số chốt ở plan)
app/modules/chat/{routes,service}.py, templates/chat/{chat,_header,_sidebar,_composer}.html → D26, D28, D29
app/modules/media/{routes,service}.py, templates/media/{media,_picker,_picker_page}.html    → D26, D29
app/modules/media/{models,permissions,types}.py                                      → D30, D31 (MediaType, media.manage, tên loại)
app/modules/media/templates/media/{_macros,_grid,_viewer,_types_panel}.html          → D30, D31
migrations/versions/0011_media_types.py                                               → D30, D31
app/web/static/js/{chat,media}.js                   → D28, D29 (modal, chuyển tệp đang tải sang ô nhập), D30–D31 (trình chiếu: tên, loại)
tests/integration/{identity,chat,media,...}/, tests/browser/, e2e/test_chat.py, e2e/test_identity.py
CAPABILITY-MAP.md, SPEC-{identity,chat,media,proxies,gmail-accounts,profiles,browser-runtime}.md, README.md → ghi D26–D31
```

## Code Style

Theo `SPEC-core.md`. Xóa hội thoại đi qua hàm kiểm tra chủ sở hữu như mọi hàm của chat:

```python
def delete_conversation(db: Session, user_id: int, conversation_id: int) -> str:
    """Delete the caller's conversation with its messages; the files stay in the media store (D24)."""
    conversation = owned_conversation(db, user_id, conversation_id)
    title = conversation.title
    db.delete(conversation)  # chat_messages and chat_message_media go by ON DELETE CASCADE
    db.commit()
    return title
```

Migration dữ liệu dùng SQL trên bảng, không import model của app (model có thể đổi sau này):

```python
KEEP = ("chat.use", "media.view", "media.upload", "media.manage")
```

## Testing Strategy

Viết test hỏng trước (TDD). Test cũ dựa vào việc Thành viên có quyền Proxy/Gmail/Profile/Trình duyệt được chuyển sang một nhóm
quyền tạo trong test có đúng các quyền đó; không xóa test nào.

- **D26:**
  - integration: mỗi trang `/roles`, `/profiles`, `/xpaths`, `/media`, `/login`, `/`, `/_ui`, các bảng trống, chat chưa có hội
    thoại, trang 403/404/500 không còn các câu ở bảng "Bỏ"; đầu trang không có `p.sub`; `/media` vẫn có dòng số liệu ở hàng lọc;
  - integration: dữ liệu nhóm K1 vẫn hiện (email dưới tên người dùng, mô tả XPath dưới mã, mô tả nhóm quyền);
  - test cũ đang kiểm các câu bị bỏ được sửa theo.
- **D27:**
  - migration: database ở `0009` có `member` với 11 quyền cũ cộng `xpaths.view` tick tay → `upgrade` → `member` chỉ còn
    `chat.use`, `media.view`, `media.upload`; nhóm tự tạo và `admin` không đổi; `downgrade` trả lại 8 quyền cũ;
  - database mới (migration + đồng bộ quyền lúc khởi động): `member` có đúng 4 quyền `chat.use`, `media.view`, `media.upload`,
    `media.manage`; database đang chạy sau `upgrade` rồi khởi động: cũng đúng 4 quyền;
  - admin tick lại `proxies.view` cho `member`, khởi động lại → vẫn còn;
  - HTTP với tài khoản Thành viên: `/chat`, `/media` → 200; `/proxies`, `/gmail`, `/profiles`, route mở trình duyệt → 403; menu
    chỉ có "Chat" và "Kho media"; `/account` vẫn vào được.
- **D28:**
  - integration: xóa hội thoại của mình → hội thoại, tin, liên kết tin–tệp biến mất, `media_items` và tệp trên volume còn nguyên;
    hội thoại của người khác hoặc không có → 404; không có `chat.use` → 403; thiếu CSRF → 403; sau khi xóa tạo được hội thoại
    cùng tên; hỏi tin mới và gửi vào hội thoại đã xóa → 404; xóa hội thoại đang mở → chuyển tới hội thoại mới nhất còn lại hoặc
    `/chat`; `set_delivery` với tin đã xóa → `ChatNotFoundError`;
  - browser: bấm thùng rác ở đầu khung → hộp xác nhận → "Hủy" thì không xóa, "Xóa" thì mất khỏi cột và sang hội thoại khác; xóa
    từ cột hội thoại khi rê chuột.
- **D29:**
  - integration: `GET /media/picker` lọc ảnh/video, tìm không dấu, trang 60 ô và `X-Has-More`, cùng thứ tự với `/media`; không
    có `media.view` → 403;
  - browser, nút và bố cục: không có `media.upload` thì không có nút "+"; bấm "+" mở modal (không mở hộp chọn tệp của máy), khu
    tải lên ở trên, kho ở dưới; có `media.upload` mà không có `media.view` thì modal chỉ có khu tải lên;
  - browser, chọn từ kho: lọc Video, chọn 2 tệp → "Đưa vào tin nhắn" → ô nhập có 2 tệp ở trạng thái xong, **không có request
    tải lên nào**; gửi → tin có đúng 2 tệp theo thứ tự chọn; cuộn tới cuối tải thêm trang sau;
  - browser, tải lên trong modal: "Chọn từ máy" 1 ảnh, dán 1 ảnh, kéo thả 1 video → 3 ô ở đầu lưới, đã chọn, có tiến trình; tệp
    PDF bị báo "Chỉ nhận ảnh và video: <tên>"; tải lại một tệp đã có trong kho → chọn ô sẵn có, không thêm ô;
  - browser, trộn hai cách: chọn 1 tệp kho rồi thả 1 tệp từ máy → "Đưa vào tin nhắn" → ô nhập có 2 tệp đúng thứ tự chọn; tệp
    còn đang tải tiếp tục tải ở ô nhập, nút Gửi khóa tới khi xong;
  - browser, giới hạn và hủy: ô nhập đã có 9 tệp → chỉ chọn thêm được 1, báo "Mỗi tin tối đa 10 tệp"; tệp đã có trong ô nhập
    hiện "Đã có trong tin"; bỏ chọn tệp đang tải → tải bị hủy; "Hủy" khi còn tệp đang tải → tải bị hủy, ô nhập không đổi;
  - browser, giữ nguyên: dán vào ô chữ và kéo thả vào khung chat vẫn đính kèm thẳng, không mở modal.
- **D30:**
  - migration `0011`: lên trên database có tệp → `name` = `original_name`, `type_id` trống; xuống rồi lên lại chạy sạch;
    `test_models_match_migrations` xanh;
  - unit: chuẩn hóa tên loại (bỏ khoảng trắng hai đầu, rỗng, quá 50 ký tự), khóa so trùng không phân biệt hoa thường;
  - integration: tạo, đổi tên, xóa loại; trùng tên (khác hoa thường, thừa khoảng trắng) → 422 "Đã có loại tên này"; unique ở
    database chặn trùng khi hai request chạy cùng lúc; xóa loại → tệp thành Chưa phân loại, tệp còn nguyên;
  - integration: gắn và bỏ loại một tệp; loại không có → 422; lọc `type=<id>`, `type=none`, `source=paste`, kết hợp với `kind`
    và `q` ở `/media`, `/media/entries`, `/media/picker` cho cùng thứ tự; `GET /media/types` có số tệp từng loại;
  - integration: `POST /media/uploads` có `X-Media-Type` → tệp mới mang loại đó; tệp đã có mà chưa có loại → được gắn; tệp đã có
    loại → giữ nguyên; người không có `media.manage` gửi header → tải lên được, không gắn loại;
  - quyền: không có `media.manage` → 403 ở mọi route sửa; trang kho không có nút "Loại"; Thành viên có `media.manage`;
  - browser: panel "Loại" thêm, đổi tên, xóa (hộp xác nhận); trình chiếu ở `/media` và ở chat gắn loại bằng ô chọn, "+ Loại
    mới…" tạo và gắn luôn; modal: lọc Loại, ô "Gắn loại cho tệp tải lên" gắn cho tệp vừa thả; ô có chip tên loại.
- **D31:**
  - unit: tách phần tên và đuôi; làm sạch tên mới (khoảng trắng, ký tự điều khiển, `/`, `\`, 200 ký tự); tên không có đuôi
    nhận đuôi theo định dạng;
  - integration: đổi tên → `name`, `name_key` mới, `original_name` giữ nguyên; tìm theo tên mới không dấu; `download` trả
    `filename*` theo tên mới kèm đuôi cũ; tên rỗng → 422 "Tên tệp không được trống"; tải lên lại tệp trùng không đổi tên;
  - browser: tên hiện dưới ô ở `/media` và modal; đổi tên trong trình chiếu (Enter lưu, Esc hủy, rỗng báo dưới ô); dòng thông tin
    có "Tên lúc tải lên: …" khi khác tên hiện tại.
- **e2e trên bench** (sau khi mọi task xong, theo quy tắc một bench): đăng nhập bằng một tài khoản Thành viên thấy đúng hai mục
  menu; các trang không còn mô tả; tạo hội thoại `e2e-<mã>`, gửi tin kèm tệp chọn từ kho, rồi xóa hội thoại đó (từ nay e2e dọn
  hội thoại của mình, sửa ghi chú "hội thoại e2e ở lại trên bench" của `SPEC-chat.md`); tạo loại `e2e-<mã>`, gắn cho một tệp,
  lọc theo loại, đổi tên tệp rồi đổi lại tên cũ, xóa loại (kho dùng chung trên bench nên e2e trả tên và loại về như trước).
- **Coverage:** giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - kiểm quyền ở server cho mọi route mới; ẩn nút chỉ để giao diện gọn
  - mọi thao tác hội thoại đi qua `owned_conversation`
  - lấy tệp qua `media.service`, không truy vấn thẳng `media_items` từ chat
  - chạy gate trước mỗi commit
- **Hỏi trước:**
  - xóa tệp khỏi kho media, hay xóa tệp khi xóa hội thoại
  - thùng rác / khôi phục hội thoại, xóa từng tin nhắn
  - tự tạo nhóm quyền mới cho người mất quyền
  - khóa cứng quyền của nhóm Thành viên (admin không sửa được nữa)
  - bỏ thêm chữ thuộc nhóm "Giữ" (K1–K3)
  - đổi cấu trúc bảng ngoài `0011` (migration `0010` chỉ sửa dữ liệu)
  - nhiều loại cho một tệp, loại riêng từng người, gắn loại hàng loạt
  - đổi tên tệp gốc trên volume (đổi tên chỉ đổi cột `name`)
- **Không bao giờ:**
  - để một người xóa hay thấy hội thoại của người khác
  - đổi `original_name` khi đổi tên tệp
  - để ký tự đường dẫn hay ký tự điều khiển lọt vào tên tải về
  - đổi quyền của nhóm `admin` hay của nhóm admin tự tạo
  - push `main`; nhánh này lên PR riêng theo quy tắc của repo

## Success Criteria

1. Các trang ở bảng "Bỏ" của D26 không còn câu mô tả nào dưới tiêu đề; `/media` vẫn thấy "N tệp · X GB" ở hàng lọc; email dưới
   tên người dùng, mô tả XPath, mô tả nhóm quyền vẫn hiện.
2. Trên database đang chạy, sau khi chạy bản mới: nhóm Thành viên có đúng `chat.use`, `media.view`, `media.upload`,
   `media.manage`. Tài khoản
   Thành viên chỉ thấy "Chat" và "Kho media" ở menu, mở `/proxies` bị 403. Admin vẫn thấy mọi mục. Admin tick lại một quyền
   cho Thành viên thì quyền đó còn sau khi khởi động lại.
3. Trên database mới, tài khoản Thành viên đầu tiên cũng chỉ có Chat và Kho media.
4. Xóa một hội thoại có 3 tin kèm ảnh: hỏi xác nhận; xong thì hội thoại mất khỏi cột, trang sang hội thoại mới nhất còn lại,
   ảnh vẫn ở `/media`. Người khác gọi xóa hội thoại đó → 404. Tạo lại hội thoại cùng tên được.
5. Bấm "+" ở ô nhập: mở modal, trên là khu dán/tải/kéo thả, dưới là kho media. Chọn 2 tệp trong kho và thả 1 ảnh từ máy →
   "Đưa vào tin nhắn" → ô nhập có 3 tệp đúng thứ tự chọn, 2 tệp kho không tải lên lại, ảnh từ máy nằm trong kho → gửi → tin có
   đúng 3 tệp. Ô nhập đã có 8 tệp thì chỉ chọn thêm được 2.
6. (D30) Tạo loại "Mẫu áo" ở panel "Loại" của trang kho; gắn cho 2 tệp trong trình chiếu; lọc Loại "Mẫu áo" ở `/media` và trong
   modal chat chỉ thấy 2 tệp đó, mỗi ô có chip "Mẫu áo". Trong modal chọn "Gắn loại cho tệp tải lên: Mẫu áo" rồi thả 1 ảnh mới
   → ảnh đó mang loại "Mẫu áo". Lọc Nguồn "Dán" chỉ thấy ảnh dán. Xóa loại "Mẫu áo" → 3 tệp thành Chưa phân loại, vẫn còn trong kho.
7. (D31) Tên tệp luôn hiện dưới ô ở `/media` và modal. Đổi tên "IMG_1234" thành "Áo beige mặt trước": lưới, trình chiếu đổi
   theo; tìm "ao beige" ra tệp đó; tải về có tên "Áo beige mặt trước.jpg" và nội dung giống tệp gốc; trình chiếu ghi "Tên lúc
   tải lên: IMG_1234.jpg".
8. Gate xanh, coverage ≥ 80%; bộ test trên image Linux xanh; e2e xanh trên bench.

## Open Questions

Câu 1–8 (D26–D29) đã chốt ngày 2026-12-25 khi người dùng duyệt: câu 6 theo câu trả lời của người dùng, các câu còn lại theo đề
xuất. Câu 9–13 (D30–D31) đã chốt cùng ngày, theo đề xuất. Nội dung các câu giữ lại bên dưới để tra.

1. **Phạm vi D26.** Bỏ nhóm A1–A5, giữ nhóm K1–K3 như hai bảng ở D26 có đúng ý không? Ba chỗ dễ hiểu khác nhau:
   - mô tả do người dùng gõ cho XPath (hiện dưới mã) và cho nhóm quyền (hiện dưới tên nhóm): đề xuất **giữ**, vì là dữ liệu (mã
     XPath còn được sinh từ mô tả);
   - chữ hướng dẫn dưới ô nhập trong form: đề xuất **giữ**;
   - dòng số liệu "N tệp · X GB" của kho: đề xuất **chuyển sang hàng lọc**, không bỏ hẳn.
2. **"Tài khoản users" là nhóm Thành viên** (`member`)? Và sau migration nhóm này có **đúng** ba quyền Chat/Kho media (gỡ cả quyền
   admin đã tick thêm tay), admin vẫn sửa lại được ở trang Nhóm quyền? Đề xuất: **có** cho cả hai.
3. **Người đang dùng Proxy/Gmail/Profile/Trình duyệt bằng nhóm Thành viên** sẽ mất quyền ngay. Có cần tạo sẵn một nhóm (ví dụ
   "Vận hành") mang các quyền cũ không? Đề xuất: **không tự tạo**, admin tạo khi cần.
4. **"Xóa chat" là xóa cả hội thoại**, hay cần cả xóa từng tin nhắn? Đề xuất: **chỉ xóa cả hội thoại** ở đợt này.
5. **Xóa hẳn hay có thùng rác** để khôi phục? Đề xuất: **xóa hẳn**, có hộp xác nhận; ảnh/video vẫn còn trong kho.
6. ~~Chỗ đặt "Chọn từ kho media"~~ — **đã chốt** ngày 2026-12-25 theo câu trả lời của người dùng: một nút chung ("+"), bấm thì mở
   modal, trên là chỗ dán, tải ảnh, kéo ảnh từ máy vào, dưới là kho media (D29).
7. **Dán vào ô chữ và kéo thả vào khung chat** (không mở modal) có giữ không? Đề xuất: **giữ**, để dán ảnh chụp màn hình vẫn
   nhanh như hiện nay; modal là đường thêm tệp đầy đủ.
8. **Tệp từ máy thả vào modal** hiện ở đầu lưới kho, đã chọn sẵn, tải lên kho ngay (D29, "Chọn tệp"). Có đúng ý không, hay muốn
   tệp từ máy vào thẳng ô nhập và đóng modal luôn? Đề xuất: **hiện ở đầu lưới, chọn sẵn**, để chọn thêm tệp từ kho trong cùng một
   lần mở modal.
9. **"Loại do người dùng gắn"** là danh sách loại tự đặt tên, dùng chung cho cả kho, **mỗi tệp tối đa một loại** (D30)? Hay một
   tệp mang được nhiều nhãn? Hay chỉ cần một dấu "Hay dùng" (đánh sao) cho tệp hay dùng lại? Đề xuất: **danh sách loại, mỗi tệp
   một loại**: dễ lọc, dễ hiểu; muốn đánh dấu "Hay dùng" thì tạo một loại tên đó.
10. **"Phân nguồn"** là bộ lọc Nguồn tự động theo cách tệp vào kho (Tải lên, Dán, Nhận về, Mẫu) như D30 viết? Đề xuất: **có**;
    dữ liệu đã có sẵn, không ai phải gắn tay.
11. **Quyền:** thêm quyền `media.manage` (đổi tên tệp, gắn loại, quản lý danh sách loại), Thành viên mặc định có; tên và loại đổi
    cho cả kho, mọi người thấy. Đề xuất: **có**.
12. **Đổi tên:** chỉ đổi phần tên, giữ đuôi tệp; giữ tên lúc tải lên để tra; đổi ở trình chiếu (trang kho và chat). Đề xuất:
    **có** cả ba.
13. **Gắn loại hàng loạt** (chọn nhiều tệp ở trang kho rồi gắn một loại) có cần ngay không? Đề xuất: **để sau**; tệp mới đã gắn
    được loại ngay lúc tải lên trong modal, tệp cũ trong kho hiện còn ít.
