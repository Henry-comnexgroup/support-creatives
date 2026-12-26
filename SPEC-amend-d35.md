# Spec: sửa đổi D35 — dán nhiều proxy và nhiều Gmail một lần, tự chia proxy cho Gmail

Trạng thái: **đã duyệt** ngày 2026-12-25, cả năm câu hỏi theo đề xuất. Nhánh `vu-diep/import-munty-email`, xếp chồng lên nhánh D34
`vu-diep/xu-ly-gmail-voi-profile-proxy` (câu hỏi 1). Plan: `tasks/d35-plan.md`, `tasks/d35-todo.md`.

## Sửa đổi 1 (2026-12-26): bỏ ô Proxy khỏi panel nhập

Trạng thái: **đã duyệt** ngày 2026-12-26, cả ba câu hỏi theo đề xuất. Plan: mục "Sửa đổi 1" trong `tasks/d35-plan.md`,
Task 12–16 trong `tasks/d35-todo.md`.

Người dùng ngày 2026-12-26, sau khi xem D35 trên bench:

> trong trang /gmail với chức năng nhập danh sách bỏ Danh sách proxy ở đây chỉ nhập nguyên gmail thôi

### Objective

Panel "Nhập danh sách" ở `/gmail` chỉ còn **ô dán Gmail**. Proxy chỉ nhập ở trang `/proxies` ("Nhập hàng loạt"). Gmail mới vẫn tự
có profile riêng và proxy sống lấy từ kho proxy có sẵn, theo luật chia của D35 (proxy chưa có Gmail trước, rồi proxy ít Gmail nhất).

Quyết định 4, 5 và phần "Proxy" của bảng kết quả bên dưới **không còn áp dụng**. Phần còn lại của D35 giữ nguyên.

### Giữ và bỏ

| Phần của D35 | Sau sửa đổi |
|---|---|
| Ô "Danh sách proxy" trong panel nhập, kiểm tra proxy dán vào, 403 khi thiếu `proxies.manage` (QĐ 4, 5) | **Bỏ** |
| Panel rộng với hai ô cạnh nhau | **Bỏ**: panel về độ rộng thường như D34 |
| Phần "Proxy" của bảng kết quả (thêm mới, trùng, sống/lỗi, dòng lỗi proxy) và nhãn "(mới)" | **Bỏ** |
| Câu "Dán ít nhất một dòng proxy hoặc Gmail." | **Bỏ**: ô trống báo lại "Dán ít nhất một dòng email\|mật khẩu." như D16 |
| Dấu cách làm dấu ngăn email/mật khẩu (QĐ 7) | Giữ |
| Ô chọn "Trạng thái của tài khoản mới", mặc định "Đang dùng" (QĐ 6) | Giữ (câu hỏi 3) |
| ☑ "Tạo profile và tự gắn proxy cho mỗi tài khoản mới" (D34) | Giữ (câu hỏi 3) |
| Luật chia proxy đếm theo Gmail, cho mọi chỗ tự chọn (QĐ 3) | Giữ |
| Bảng "Proxy của từng Gmail" (email → proxy, hoặc "Chưa có proxy") | Giữ (câu hỏi 2), lấy proxy từ kho |
| `/proxies` → "Nhập hàng loạt": dòng "Tự nhận" dò ra loại thì lưu "Hoạt động" ngay (QĐ 8) | Giữ: đây là đường nhập proxy duy nhất cho lượt nhập Gmail |
| Chữ "Đang nhập…" trên nút khi chờ | Giữ (tạo tới 100 profile mất khoảng 20 giây), bỏ vế "proxy dán vào đang được kiểm tra" |

### Giả định (sửa giúp nếu sai)

1. **Code chỉ phục vụ ô Proxy thì xóa, không để lại code chết:**
   - ở `gmail-accounts`: chỗ gắn `import_input_template`, `import_input_fields` và câu `EMPTY_BOXES`;
   - ở `profiles`: đọc ô Proxy, `_safe_error`, phần proxy của `PastedProxies`, template `_gmail_import_proxies.html`;
   - ở `proxies`: nhánh `check_known_schemes=True` của `import_and_check` (kiểm cả dòng có ghi loại, kiểm lại proxy đã có);
   - CSS hai ô.

   Bảng "Proxy của từng Gmail" vẫn cần đường truyền dữ liệu từ `after_import` tới bảng kết quả; hình dạng cụ thể chốt ở plan.
2. **Request cũ còn gửi `proxy_text`** (trang mở từ trước khi cập nhật) thì trường đó bị bỏ qua: không lưu, không kiểm proxy nào,
   Gmail vẫn nhập bình thường.
3. **Test của phần bị bỏ thì xóa cùng phần đó**, test của phần giữ lại thì sửa cho khớp:
   - xóa: test ô Proxy trong `tests/integration/profiles/test_gmail_import_proxies.py`, test chỗ gắn ô riêng trong
     `tests/integration/gmail_accounts/test_import_extension.py`, test `check_known_schemes` trong
     `tests/integration/proxies/test_import_check.py`, hai test bố cục hai ô trong `tests/browser/test_gmail_import.py`;
   - thay: e2e `test_pasting_proxies_beside_gmails_hands_out_only_live_ones` bằng e2e chỉ dán Gmail.
4. **Không migration**, không bảng, cột, thư viện hay biến môi trường mới.
5. Docs cập nhật theo: phần đầu spec này, `SPEC-gmail-accounts.md`, `SPEC-proxies.md`, `README.md`, dòng D35 trong
   `CAPABILITY-MAP.md`, `tasks/d35-*`.

### Commands, cấu trúc, code style

Như D35 ở dưới: gate `uv run ruff check . && uv run ruff format --check . && uv run pytest --cov` (coverage ≥ 80%), e2e
`SC_BASE_URL=http://localhost:8000 uv run pytest e2e/test_gmail.py` chỉ trên bench khi mọi việc xong.

File chạm tới:
- `app/modules/gmail_accounts/{routes,service}.py`
- `gmail/_import_panel.html`
- `app/modules/profiles/gmail_extension.py`, `profiles/_gmail_import_result.html`; xóa `profiles/_gmail_import_proxies.html`
- `app/modules/proxies/service.py`
- `app/web/static/css/app.css`
- các test và docs nêu ở trên

### Boundaries

- **Luôn làm:** chạy gate trước mỗi commit; giữ ranh giới `gmail-accounts` không import `profiles`, `proxies`; không đưa mật khẩu
  vào trang, log hay thông báo.
- **Hỏi trước:** đổi luật chia proxy; đổi trang `/proxies`; bỏ ô chọn trạng thái hoặc ô "Tạo profile".
- **Không bao giờ:** push `main`; viết lại lịch sử nhánh D34 hay D35; tự gắn proxy "Lỗi" hay "Chưa kiểm tra".

### Success Criteria

1. Ở `/gmail` → "Nhập danh sách", với mọi nhóm quyền: không có ô "Danh sách proxy", panel có độ rộng thường, chỉ một ô dán Gmail.
2. Kho có proxy A ("Hoạt động", đã gắn 1 Gmail), B ("Hoạt động", chưa Gmail nào) và C ("Lỗi"). Dán 3 dòng
   `e2e-x@example.org  p#1` (hai dấu cách), để mặc định. Kết quả:
   - 3 Gmail "Đang dùng", mỗi Gmail một profile;
   - Gmail 1 nhận B (chưa có Gmail nào); khi đó A và B đều có 1 Gmail, nên Gmail 2 và 3 mỗi Gmail nhận một trong hai (xét độ
     trễ, rồi `id`);
   - C không nhận Gmail nào;
   - bảng "Proxy của từng Gmail" ghi đúng từng email → proxy.
3. Ô trống → 422 "Dán ít nhất một dòng email|mật khẩu.", không lưu gì.
4. Gửi kèm `proxy_text` có dòng proxy → không có proxy nào được thêm hay kiểm tra, Gmail vẫn được nhập.
5. `/proxies` → "Nhập hàng loạt" chạy như D35 (dòng "Tự nhận" sống → "Hoạt động" ngay).
6. Không trang hay log nào chứa mật khẩu Gmail vừa dán.
7. Gate xanh, coverage ≥ 80%; e2e xanh trên bench; Gmail nhập theo mục 2 hiện trong bộ chọn Gmail Muse.

### Open Questions

**Đã chốt** ngày 2026-12-26: người dùng trả lời "duyệt", cả ba câu theo đề xuất (sửa trên nhánh D35, giữ bảng "Proxy của
từng Gmail", giữ ô trạng thái và ô "Tạo profile"). Nội dung giữ lại để tra.

1. **Sửa trên nhánh nào?**
   - Đề xuất: **commit tiếp trên nhánh D35 `vu-diep/import-munty-email`** (worktree `import-munty-email`). D35 chưa push, nên PR
     D35 sẽ không bao giờ có ô Proxy. Sửa xong thì merge lại vào `main` trên bench.
   - Cách khác: nhánh mới xếp trên D35, PR riêng sau PR D35. Người review sẽ thấy ô Proxy được thêm rồi bị bỏ ở hai PR.
2. **Bảng "Proxy của từng Gmail"** trong kết quả nhập:
   - Đề xuất: **giữ**, để biết ngay Gmail nào nhận proxy nào.
   - Cách khác: bỏ, chỉ còn dòng tóm tắt của D34 ("Tạo N profile; M profile chưa có proxy").
3. **"Chỉ nhập nguyên Gmail"** có gồm bỏ cả ô chọn trạng thái và ô "Tạo profile" không?
   - Đề xuất: **giữ cả hai**, panel còn: ô Gmail, ô chọn trạng thái (mặc định "Đang dùng"), ☑ "Tạo profile…" (mặc định bật).
   - Cách khác: chỉ còn ô Gmail; trạng thái luôn "Đang dùng", luôn tạo profile.

Số D35 vì D32 là Muse, D33 là MCP, D34 là "thêm Gmail là xong" (`SPEC-amend-d34.md`, nhánh
`vu-diep/xu-ly-gmail-voi-profile-proxy`). D35 **xây trên D34** (câu hỏi 1): D34 đã có profile riêng cho mỗi Gmail, bộ chọn proxy
tự động và chỗ gắn vào lượt nhập Gmail. D35 chỉ thêm phần còn thiếu so với yêu cầu dưới đây.

Yêu cầu của người dùng ngày 2026-12-25 (dữ liệu mẫu trong spec đã thay bằng dữ liệu giả):

> Làm cho tôi chức năng nhập nhiều proxy và nhiều email. Proxy thường có dạng `203.0.113.10:20303:user1:pass1`, Gmail dạng
> `ten.mot@example.org  aB#cD#ef12`. Tôi sẽ dán dữ liệu vào, mỗi proxy hoặc Gmail là một dòng; việc của bạn là tách ra rồi nhập
> vào database. Khi nhập nhiều Gmail, proxy thì trạng thái của Gmail mặc định là Đang dùng. Khi nhập nhiều Gmail thì tự chia proxy
> cho các Gmail đó. Ưu tiên các proxy có trạng thái đang dùng mà chưa có Gmail nào gắn. Khi hết thì tái sử dụng proxy đã gắn cho
> Gmail khác.

## Hiện trạng (đã đối chiếu code `origin/main` `26039a6` và nhánh D34 `7fcd42c`)

| Việc người dùng muốn | Đã có ở đâu | Còn thiếu |
|---|---|---|
| Dán nhiều proxy, mỗi dòng một proxy, dạng `host:port:user:pass` | `/proxies` → "Nhập hàng loạt" (D15, 4 định dạng, loại "Tự nhận" thử socks5/http/https) | Phải sang trang khác; proxy dò ra loại (tức là đã chạy được) vẫn lưu là "Chưa kiểm tra" nên **không được tự gắn** (D34 chỉ gắn proxy "Hoạt động") |
| Dán nhiều Gmail dạng `email  mật khẩu` | `/gmail` → "Nhập danh sách" (D16) | Dấu ngăn chỉ nhận `\|` `:` `;` `,` tab; **dấu cách không được nhận**, nên dòng mẫu của bạn báo "Email không hợp lệ" |
| Gmail nhập vào có trạng thái Đang dùng | — | Lượt nhập luôn đặt "Chưa dùng" (`new`) |
| Tự chia proxy cho Gmail mới | D34 (đang code, Task 1 ở worktree `xu-ly-gmail-voi-profile-proxy`): mỗi Gmail mới có profile riêng, proxy tự chọn theo thứ tự "chưa profile nào dùng → ít profile dùng nhất → độ trễ → id", bỏ proxy VN | Đếm theo **profile**, còn bạn nói "chưa có **Gmail** nào gắn"; proxy vừa dán cùng lượt chưa kiểm tra nên không vào danh sách được chọn |

Trong hệ thống, Gmail không gắn thẳng với proxy: Gmail thuộc một profile, profile có một proxy (D5). "Gmail gắn proxy" trong spec này
nghĩa là **profile riêng của Gmail đó (D34) dùng proxy đó**. Không thêm cột `proxy_id` vào `gmail_accounts`.

## Objective

Ở `/gmail` → "Nhập danh sách", người dùng dán một lần **cả danh sách proxy và danh sách Gmail**, bấm "Nhập", và nhận được:

- proxy mới vào kho, đã kiểm tra, proxy sống có trạng thái "Hoạt động";
- Gmail mới vào kho với trạng thái **Đang dùng** (đổi được trước khi nhập);
- mỗi Gmail mới có profile riêng gắn một proxy sống, chia theo luật: proxy chưa có Gmail nào trước, hết thì dùng chung proxy đang ít
  Gmail nhất;
- một bảng kết quả cho biết Gmail nào nhận proxy nào.

Người dùng: quản trị viên, hoặc nhóm quyền có `gmail.manage` + `profiles.manage` + `proxies.manage`.

**Sửa đổi 1 (2026-12-26):** panel không còn ô dán proxy, nên ý "dán cả danh sách proxy" và gạch đầu dòng đầu tiên bỏ; proxy lấy từ
kho, nhập ở `/proxies` (nhóm quyền cần `gmail.manage` + `profiles.manage`). Mọi chỗ bên dưới ghi "Bỏ bởi Sửa đổi 1" là phần không
còn áp dụng.

**Ngoài phạm vi:** một ô dán trộn lẫn proxy và Gmail (câu hỏi 3); tự đổi proxy cho Gmail đã có; gắn proxy theo nước; nhập file.

## Quyết định và giả định

1. **Xây trên D34** (câu hỏi 1). Dùng lại `profiles/autosetup.py` (`pick_proxies`, `create_for_gmails`) và chỗ gắn
   `AccountExtension` của D34; không viết đường tạo profile thứ hai.
2. **Proxy "đang dùng" = proxy "Hoạt động"** (`status = ok` ở lần kiểm gần nhất) (câu hỏi 2). Proxy "Lỗi", "Chưa kiểm tra" không
   bao giờ được tự gắn. Proxy ở Việt Nam bị bỏ qua khi tự chọn (giữ D34, vì Muse chặn IP Việt Nam).
3. **"Số Gmail đang dùng proxy"** = số Gmail nằm trong các profile đang dùng proxy đó. Thứ tự tự chọn: ít Gmail nhất trước (0 là
   "chưa có Gmail nào gắn"), rồi độ trễ thấp hơn, rồi `id` nhỏ hơn; trong một lượt, Gmail vừa gắn được cộng ngay để chia đều.
   Đây là sửa nhỏ giả định 4 của D34 (đếm Gmail thay vì đếm profile), áp cho **mọi** chỗ tự chọn của D34 để chỉ có một luật.
   Hai cách đếm chỉ khác nhau ở profile tạo tay có 0 hoặc nhiều Gmail.
4. **Bỏ bởi Sửa đổi 1** (2026-12-26, xem đầu file). **Hai ô dán trong cùng panel** (câu hỏi 3): ô "Proxy" và ô "Gmail", mỗi ô mỗi dòng một mục. Một trong hai ô được để trống. Tách
   ô vì dòng proxy `user:pass@host:port` có `@`, tên đăng nhập proxy có thể là một email, nên đoán loại dòng sẽ có lúc sai.
5. **Bỏ bởi Sửa đổi 1** (2026-12-26, xem đầu file). **Proxy dán vào được kiểm tra ngay trong lượt nhập** (câu hỏi 4), trước khi chia cho Gmail, kết quả lưu như nút "Kiểm tra":
   - dòng không ghi loại, proxy chưa có trong kho: dò loại như trang Proxy (thử socks5, http, https cùng lúc); dò ra thì lưu với
     trạng thái "Hoạt động" kèm IP ra, nước, độ trễ; không dò ra thì **không lưu** (không biết loại) và báo ở dòng lỗi, như trang
     Proxy hiện nay;
   - dòng có ghi loại (`socks5://…`), proxy chưa có: lưu rồi kiểm tra; chết thì vẫn lưu với trạng thái "Lỗi";
   - proxy đã có trong kho (cùng host, cổng, tên đăng nhập; dòng có ghi loại thì cùng loại): không thêm bản trùng, kiểm tra lại
     bằng loại đã lưu, lưu kết quả mới, đếm là "trùng";
   - proxy trong kho mà không có trong ô dán: giữ trạng thái đã lưu, không kiểm lại (như D34).
   Kiểm tra chạy song song tối đa `SC_PROXY_CHECK_CONCURRENCY` proxy, mỗi proxy tối đa `SC_PROXY_CHECK_TIMEOUT` giây; người dùng chờ
   trong lúc đó (nút "Nhập" hiện đang chạy). Ví dụ: 100 proxy chết, mặc định 20 cùng lúc và 10 giây → khoảng 50 giây.
6. **Trạng thái Gmail mới** (câu hỏi 5): panel có ô chọn "Trạng thái của tài khoản mới", mặc định **Đang dùng**, chọn được cả bốn
   trạng thái. Chỉ áp cho lượt nhập; form "Thêm tài khoản" một Gmail giữ mặc định "Chưa dùng". Muse nhận cả "Chưa dùng" lẫn "Đang
   dùng" (D32), nên Gmail nhập vào vẫn hiện trong bộ chọn Gmail Muse.
7. **Dấu cách làm dấu ngăn email/mật khẩu** (sửa D16): email kết thúc ở dấu ngăn đầu tiên. Dấu ngăn là một trong `|` `:` `;` `,`
   (khoảng trắng quanh nó bỏ đi), hoặc một hay nhiều dấu cách/tab. Phần còn lại của dòng (bỏ khoảng trắng hai đầu) là mật khẩu,
   nên mật khẩu chứa dấu cách hay các ký tự trên vẫn đúng. Email không chứa dấu cách nên không dòng hợp lệ nào cũ bị đọc khác đi.
   Áp cho mọi chỗ đọc dòng Gmail (lượt nhập, cả khi không có ô Proxy).
8. **Trang `/proxies` → "Nhập hàng loạt"** cũng lưu kết quả dò loại: dòng "Tự nhận" dò ra loại thì lưu "Hoạt động" kèm IP, nước, độ
   trễ (trước đây kết quả này bị bỏ, proxy lưu là "Chưa kiểm tra"). Dòng có ghi loại ở trang đó vẫn không kiểm, như cũ (để không
   chậm thêm). Nhờ vậy proxy nhập ở trang Proxy dùng được ngay cho việc tự gắn.
9. **Email trùng** vẫn bỏ qua, không ghi đè, không tạo profile, không đổi proxy (D16, D34). Gmail đã có mà chưa có proxy thì dùng
   "Gắn proxy" / "Tạo profile đã chọn" của D34.
10. **Không có proxy sống nào**: Gmail vẫn được thêm, profile tạo không proxy, kết quả báo như giả định 5 của D34.
11. **Không có migration**, không thêm bảng, cột hay thư viện.

## Thay đổi trên giao diện

### Panel "Nhập danh sách" ở `/gmail`

**Sửa đổi 1 (2026-12-26):** bỏ dòng "Proxy" của bảng dưới, panel rộng và câu "Dán ít nhất một dòng proxy hoặc Gmail."; panel có
độ rộng thường, ô Gmail trống → "Dán ít nhất một dòng email|mật khẩu." (D16); bước (1)–(2) của thứ tự xử lý chỉ còn đọc ô Gmail.

Panel rộng hơn, hai ô dán cạnh nhau (màn hình hẹp thì xếp dọc):

| Phần | Ô | Quyền | Ghi chú |
|---|---|---|---|
| Proxy (của `profiles`, qua chỗ gắn D34) | Ô dán "Proxy" | `profiles.manage` + `proxies.manage` | 4 định dạng của trang Proxy (D15), dòng không ghi loại thì tự nhận loại; tối đa 5.000 dòng. Không đủ quyền thì không có ô; gửi lên mà ô có chữ thì 403 |
| Gmail (của `gmail-accounts`) | Ô dán "Gmail" | `gmail.manage` | `email` + dấu ngăn + `mật khẩu` (giả định 7); tối đa 5.000 dòng |
| | "Trạng thái của tài khoản mới" | `gmail.manage` | mặc định "Đang dùng" |
| Profile và proxy (D34) | ☑ "Tạo profile và tự gắn proxy cho mỗi tài khoản mới" | `profiles.manage` | mặc định bật; tắt thì vẫn nhập proxy và Gmail nhưng không tạo profile |

Cả hai ô trống → 422 "Dán ít nhất một dòng proxy hoặc Gmail." Một ô quá 5.000 dòng → 422, không lưu gì. Dòng lỗi trong một ô không
chặn các dòng khác.

Thứ tự xử lý khi bấm "Nhập": (1) đọc cả hai ô; (2) thêm và kiểm tra proxy (giả định 5); (3) thêm Gmail; (4) tạo profile và chia
proxy cho các Gmail mới theo thứ tự dòng (giả định 3), proxy sống vừa dán ở bước 2 đã nằm trong danh sách được chọn.

### Bảng kết quả

- **Bỏ bởi Sửa đổi 1** (2026-12-26, xem đầu file). **Proxy:** thêm mới, trùng (đã kiểm lại), dòng lỗi; trong số proxy vừa kiểm: sống N, lỗi M.
- **Gmail:** thêm mới (kèm trạng thái đã đặt), trùng (bỏ qua), dòng lỗi.
- **Profile:** tạo N; M profile chưa có proxy (hết proxy sống), kèm câu hướng dẫn của D34.
- **Bảng chia proxy:** email → proxy (tên hoặc `host:cổng`, nước), Gmail
  không có proxy ghi "Chưa có proxy". Chỉ có các Gmail được tạo profile: D34 giới hạn 100 profile mỗi lần nhập (người dùng chọn
  2026-12-26), nên bảng tối đa 100 dòng; Gmail còn lại có câu hướng dẫn của D34 (thay cho mức cắt 200 dòng của bản nháp).
- Dòng lỗi chỉ hiện số dòng kèm email (ô Gmail) hoặc `host:cổng` (ô Proxy) khi đọc được; **không bao giờ** hiện mật khẩu Gmail hay
  mật khẩu proxy.

## Hợp đồng giữa các module

Ranh giới giữ như D34: `gmail-accounts` không import `profiles` hay `proxies`; việc chia proxy thuộc `profiles` (module đã phụ
thuộc `gmail-accounts` và `proxies`).

Hợp đồng sau Sửa đổi 1 (bản đầu có thêm chỗ gắn `import_input_template`, `prepare_import`, `ExtContext.prepared` chạy trước khi
lưu Gmail và cờ `check_known_schemes`; cả hai bỏ cùng ô Proxy):

```python
# app/modules/gmail_accounts/service.py (D34): after_import trả thêm phần kết quả của nó
@dataclass(slots=True)
class ImportPart:
    notes: list[str] = field(default_factory=list)  # dòng cho bảng kết quả
    info: Any = None  # khác None thì render import_result_template với `info`


AfterImport = Callable[[ExtContext, list[int], FormValues], ImportPart]


# trạng thái do panel chọn
def import_accounts(db, cipher, text, status="active") -> ImportResult: ...


# app/modules/proxies/service.py: luật nhập của /proxies, không nằm trong routes
async def import_and_check(state, parsed: ParseResult) -> ImportResult:
    """Add the pasted proxies; an "auto" line gets the first type that works and keeps that check."""


# app/modules/profiles/autosetup.py (D34): đếm Gmail thay vì profile;
# users = số Gmail trong các profile dùng proxy đó
def load_candidates(db: Session) -> list[Candidate]: ...
```

## Tech Stack

Không thêm thư viện, không thêm biến môi trường, không thêm icon.

## Commands

Theo `SPEC-core.md` và `tasks/d34-todo.md`:

```
uv run ruff check . ; uv run ruff format --check .        # lint
uv run pytest --cov                                       # gate: unit + integration + browser, coverage ≥ 80%
uv run pytest tests/unit/gmail_accounts tests/unit/profiles tests/integration/gmail_accounts tests/integration/profiles tests/integration/proxies -q
docker build --target test -t support-creatives:test-d35 . ; docker run --rm --shm-size=1g --network none support-creatives:test-d35
SC_BASE_URL=http://localhost:8000 uv run pytest e2e/test_gmail.py   # e2e trên bench, chỉ khi mọi task xong (quy tắc một bench)
```

## Project Structure (file sẽ chạm tới)

```
app/modules/gmail_accounts/parsing.py         → dấu cách làm dấu ngăn
app/modules/gmail_accounts/service.py         → import_accounts(status=...), prepare_import, ExtContext.prepared
app/modules/gmail_accounts/routes.py          → đọc trạng thái, gọi prepare_import (route nhập thành async)
app/modules/gmail_accounts/templates/gmail/{_import_panel,_import_result}.html
app/modules/proxies/service.py                → import_and_check (chuyển _resolve_auto từ routes sang, lưu kết quả kiểm)
app/modules/proxies/routes.py                 → /proxies/import dùng import_and_check(check_known_schemes=False)
app/modules/profiles/autosetup.py             → đếm Gmail; danh sách chia proxy cho bảng kết quả
app/modules/profiles/gmail_extension.py       → ô Proxy, prepare_import, after_import
app/modules/profiles/templates/profiles/_gmail_import_option.html
tests/unit/gmail_accounts/test_parsing.py, tests/unit/profiles/test_autosetup.py,
tests/integration/proxies/test_import.py, tests/integration/profiles/test_gmail_import.py,
tests/integration/gmail_accounts/test_import.py, tests/browser/test_gmail_import.py, e2e/test_gmail.py
CAPABILITY-MAP.md, SPEC-gmail-accounts.md, SPEC-proxies.md, SPEC-amend-d34.md, README.md   → ghi D35
```

## Code Style

Theo `SPEC-core.md`: chữ hiện cho người dùng bằng tiếng Việt, code và docstring bằng tiếng Anh, ruff dòng 100 ký tự. Ví dụ phần đọc
dòng Gmail sau khi sửa:

```python
_SEPARATOR = re.compile(r"\s*[|:;,]\s*|\s+")


def _split(line: str) -> tuple[str, str]:
    """(email part, password part), cut at the first separator after the email.

    A separator is one of | : ; , with any spaces around it, or a run of spaces or tabs, so
    `a@x.org  p#1`, `a@x.org | p#1` and `a@x.org:p#1` all read the same; the password keeps
    whatever follows, separators and inner spaces included.
    """
    text = line.strip()
    match = _SEPARATOR.search(text)
    if match is None:
        return text.lower(), ""
    return text[: match.start()].lower(), text[match.end() :].strip()
```

Không ghi email, mật khẩu, URL proxy ra log; log chỉ có mã Gmail, mã proxy, mã profile và số đếm.

## Testing Strategy

Viết test hỏng trước (TDD). Không xóa test cũ. Không gọi mạng thật: kiểm tra proxy dùng checker giả hoặc proxy HTTP tạm trên
127.0.0.1 như `SPEC-proxies.md`.

- **unit, đọc dòng Gmail:** hai dấu cách, một dấu cách, tab, `|` có dấu cách hai bên, mật khẩu có `#`, có dấu cách ở giữa, có `|`;
  mọi ca cũ của D16 vẫn ra đúng kết quả cũ; dòng chỉ có email → "Thiếu mật khẩu".
- **unit, chọn proxy:** đếm theo Gmail: proxy của profile tạo tay không có Gmail tính là 0; profile có 3 Gmail tính 3; chưa có Gmail
  trước, rồi ít Gmail, độ trễ, `id`; bỏ "Lỗi", "Chưa kiểm tra", VN.
- **integration, proxies:** `/proxies/import` với dòng "Tự nhận" dò ra loại → lưu "Hoạt động" kèm IP, nước, độ trễ; dòng có ghi loại
  → vẫn "Chưa kiểm tra". (Bản đầu có thêm `import_and_check(check_known_schemes=True)`: bỏ bởi Sửa đổi 1.)
- **integration, panel nhập** (các ý về ô Proxy bỏ bởi Sửa đổi 1; test của sửa đổi theo Success Criteria của nó ở đầu file):
  - Success Criteria 1 và 2 (dưới đây) bằng checker giả;
  - chỉ ô Proxy → chỉ thêm proxy; chỉ ô Gmail → như D34 kèm trạng thái đã chọn; cả hai trống → 422; một ô quá 5.000 dòng → 422,
    không có gì được lưu;
  - trạng thái chọn "Cần xác minh" → mọi Gmail mới mang trạng thái đó;
  - không có `proxies.manage` → không có ô Proxy; gửi ô Proxy có chữ → 403, không có gì được lưu; không có `profiles.manage` →
    không có ô Proxy, không tạo profile, Gmail vẫn nhập được với trạng thái đã chọn;
  - tắt ô "Tạo profile" → proxy và Gmail vào kho, không profile;
  - bảng kết quả không chứa mật khẩu Gmail, mật khẩu proxy (kiểm bằng chuỗi mật khẩu trong test).
- **browser:** hai ô cạnh nhau trên màn hình rộng, xếp dọc trên màn hình hẹp; nút "Nhập" hiện đang chạy khi chờ kiểm tra. (Sửa
  đổi 1: một ô, panel độ rộng thường; nút chờ trong lúc tạo profile.)
- **e2e trên bench** (sau khi mọi task xong; Sửa đổi 1 thay bằng e2e chỉ dán Gmail): dán `http://127.0.0.1:1` vào ô Proxy và 2 Gmail `e2e-<mã>@example.com  p#1` (hai dấu
  cách) vào ô Gmail → proxy đó "Lỗi" và không được gắn; 2 Gmail "Đang dùng", có profile; nếu bench có proxy sống thì profile dùng nó,
  không thì báo "chưa có proxy"; Gmail mới có trong bộ chọn Gmail Muse của chat (không chọn nó). Tự dọn dữ liệu.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - kiểm quyền ở server cho ô mới và chỗ gắn mới; ẩn ô chỉ để giao diện gọn
  - thêm proxy và kiểm tra qua `proxies.service`, tạo profile qua `create_for_gmails` của D34, không chép luật
  - giữ `gmail-accounts` không import `profiles`, `proxies`
  - mã hóa mật khẩu khi lưu; không đưa mật khẩu vào bảng kết quả, log, thông báo lỗi
  - chạy gate trước mỗi commit
- **Hỏi trước:**
  - thêm bảng hay cột (ví dụ `gmail_accounts.proxy_id`)
  - đổi luật đủ điều kiện của Muse
  - tự đổi proxy của Gmail đã có
  - kiểm lại các proxy trong kho mà người dùng không dán
  - đổi mặc định "Chưa dùng" của form thêm một Gmail
- **Không bao giờ:**
  - tự gắn proxy "Lỗi" hay "Chưa kiểm tra"
  - ghi đè Gmail hay proxy đã có từ ô dán
  - đưa dữ liệu mẫu thật của người dùng (email, mật khẩu, proxy) vào code, test, spec hay commit
  - push `main`

## Success Criteria

1. Dán `ten.mot@example.org  aB#cD#ef12` (hai dấu cách) → thêm Gmail `ten.mot@example.org`, mật khẩu lưu đúng `aB#cD#ef12`; mọi dòng
   mẫu của D16 vẫn ra kết quả cũ.
2. (Thay bởi Success Criteria 2 của Sửa đổi 1.) Kho có sẵn proxy A ("Hoạt động", đã gắn 1 Gmail) và B ("Lỗi"). Dán vào ô Proxy C, D (sống, dạng `host:port:user:pass`) và E (chết,
   `http://…`), vào ô Gmail 5 dòng, để mặc định → kho thêm C, D "Hoạt động" và E "Lỗi"; 5 Gmail "Đang dùng", mỗi Gmail một profile;
   Gmail 1 và 2 nhận C và D (chưa có Gmail nào), Gmail 3–5 mỗi proxy A, C, D thêm một; B và E không nhận Gmail nào. Bảng kết quả ghi
   đúng từng email → proxy.
3. **Bỏ bởi Sửa đổi 1** (2026-12-26, xem đầu file). Dán lại một proxy đã có → không thêm dòng mới, trạng thái của nó được kiểm lại và cập nhật.
4. Ở `/proxies`, nhập `host:port:user:pass` với loại "Tự nhận", proxy sống → trạng thái "Hoạt động" ngay sau khi nhập, không phải bấm
   "Kiểm tra".
5. **Bỏ bởi Sửa đổi 1** (2026-12-26, xem đầu file). Người không có `proxies.manage` vẫn nhập được Gmail, không thấy ô Proxy, gửi ô Proxy thì 403.
6. Không trang hay log nào chứa mật khẩu Gmail hay mật khẩu proxy vừa dán.
7. Gate xanh, coverage ≥ 80%; bộ test trên image Linux xanh; e2e xanh trên bench; trên bench, Gmail nhập theo mục 2 hiện trong bộ
   chọn Gmail Muse.

## Open Questions

**Đã chốt** ngày 2026-12-25: người dùng trả lời "Duyệt", cả năm câu theo đề xuất. Nội dung giữ lại bên dưới để tra.

1. **Quan hệ với D34.** D34 (đã duyệt, đang code Task 1 ở worktree khác) đã có phần "nhập Gmail tự tạo profile và gắn proxy sống".
   Đề xuất: **xếp chồng nhánh này lên `vu-diep/xu-ly-gmail-voi-profile-proxy`** và bắt đầu code sau khi D34 xong Task 12 (chỗ gắn
   của lượt nhập); PR D35 vào sau PR D34. Đây là ngoại lệ của quy tắc "cắt từ `origin/main`", cần bạn đồng ý. Cách khác: (a) gộp D35
   vào plan D34 (một nhánh, một PR, nhưng D34 đang có session khác làm); (b) làm độc lập từ `origin/main` bằng cột
   `gmail_accounts.proxy_id` (không khuyên: hai cách gắn proxy cho Gmail, Muse không thấy proxy này).
2. **Proxy "đang dùng"** là proxy "Hoạt động" (kiểm tra gần nhất thành công)? Đề xuất: **đúng vậy**, proxy hiện không có trạng thái
   "đang dùng" nào khác. Cách khác: thêm trạng thái bật/tắt do người dùng đặt cho proxy (cần thêm cột).
3. **Hai ô dán** (Proxy, Gmail) trong cùng panel? Đề xuất: **có**. Cách khác: một ô dán chung, hệ thống tự phân loại từng dòng (dòng
   proxy có tên đăng nhập là email sẽ bị đọc nhầm thành Gmail).
4. **Kiểm tra proxy vừa dán** ngay trong lượt nhập để proxy sống được chia luôn? Đề xuất: **có**, chỉ proxy có trong ô dán; nhiều proxy
   chết thì chờ lâu hơn (khoảng 50 giây cho 100 proxy chết). Cách khác: không kiểm, proxy vừa dán được gắn luôn dù chưa biết sống chết.
5. **Trạng thái Gmail mới:** ô chọn mặc định "Đang dùng" trong panel nhập, form thêm một Gmail giữ "Chưa dùng"? Đề xuất: **có**. Cách
   khác: lượt nhập luôn đặt "Đang dùng", không có ô chọn; hoặc đổi cả form thêm một Gmail sang "Đang dùng".
