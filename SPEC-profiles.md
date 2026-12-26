# Spec: profiles — profile trình duyệt

Module id: `profiles` (xem `CAPABILITY-MAP.md`, D5). Phụ thuộc: `proxies`, `gmail-accounts` (và `identity`).
Trạng thái: **đã duyệt** ngày 2026-12-25 (D18).

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`; bảng và panel giống `SPEC-proxies.md`,
`SPEC-gmail-accounts.md`. Spec này chỉ ghi phần riêng của `profiles`. Mở/tắt trình duyệt thuộc `SPEC-browser-runtime.md`.

## Objective

Mỗi profile giống một máy riêng để dùng trình duyệt:

- một **fingerprint cố định**: user agent, hệ điều hành, màn hình, số nhân CPU, GPU, font... sinh một lần lúc tạo profile,
  lần mở nào cũng y như vậy;
- một **thư mục dữ liệu riêng**: cookie, localStorage, lịch sử, phiên đăng nhập còn lại giữa các lần mở;
- **tối đa 1 proxy** (D5) và **nhiều Gmail**.

Module này quản lý thông tin profile. Việc mở/tắt trình duyệt do `browser-runtime` làm.

**Người dùng (có quyền) cần:**

- thêm, sửa, xóa, nhân bản profile;
- gán proxy và Gmail cho profile;
- xem tóm tắt fingerprint;
- tìm và lọc profile.

**`browser-runtime` dùng profiles để:**

- lấy fingerprint, thư mục dữ liệu và proxy khi mở trình duyệt;
- chặn xóa profile đang mở;
- hiện trạng thái và nút Mở/Tắt ngay trên bảng profile.

**Ngoài phạm vi v1:**

- nhập/xuất profile ra file, chuyển profile sang máy khác
- nhập cookie từ file
- sửa tay từng thông số fingerprint
- thẻ (tag) hay nhóm profile
- tạo hàng loạt nhiều profile một lần
- profile riêng của từng người dùng (v1 là kho dùng chung, như proxy và Gmail)

### Giả định

1. **Tên profile:**
   - bắt buộc, tối đa 100 ký tự;
   - không trùng; so sánh không phân biệt hoa thường và bỏ khoảng trắng hai đầu.
2. **Hệ điều hành của fingerprint:**
   - chọn lúc tạo: Windows (mặc định), macOS hoặc Linux;
   - muốn đổi hệ điều hành thì "Tạo lại fingerprint".
3. **Cách sinh fingerprint:**
   - gọi `generate_fingerprint` của Camoucat một lần, lúc tạo profile;
   - lưu trong database ở dạng JSON nén zlib (khoảng 25 KB một profile; bản chưa nén khoảng 400 KB);
   - mỗi lần mở, `browser-runtime` đưa đúng bản đã lưu cho Camoucat.

   Đã thử ngày 2026-12-25 (mở hai lần cùng một fingerprint đã lưu, trong image test):

   - giữ nguyên: user agent, nền tảng, số nhân, màn hình, GPU WebGL, font, cookie, localStorage;
   - khác nhau: ảnh canvas, xem câu hỏi 3 của `SPEC-browser-runtime.md`.

   Phiên bản Firefox trong user agent đi theo bản Camoucat đang cài. Khi nâng cấp Camoucat thì phiên bản này đổi, các thông
   số khác giữ nguyên.
4. **Màn hình giả tối đa 1920×1080.**
   - Lý do: khi mở trình duyệt có cửa sổ, Camoucat co màn hình giả về bằng màn hình thật.
   - Đã thử: một fingerprint 5120×1440 chạy ngầm vẫn là 5120×1440, nhưng mở có cửa sổ trên màn hình Full HD thì thành
     1920×1080, tức là thành một máy khác.
   - Giới hạn ở 1920×1080 thì hai chế độ cho cùng một kết quả trên màn hình từ Full HD trở lên.
5. **Múi giờ, ngôn ngữ, vị trí không nằm trong fingerprint.** Mỗi lần mở, `browser-runtime` lấy chúng theo IP ra của proxy,
   nên đổi proxy sang nước khác thì các giá trị này đổi theo.
6. **"Tạo lại fingerprint":**
   - nút trong panel sửa, qua hộp xác nhận nhắc rằng trang web sẽ thấy đây là một máy khác;
   - giữ nguyên thư mục dữ liệu (cookie, đăng nhập);
   - bị chặn khi trình duyệt của profile đang mở.
7. **Thư mục dữ liệu:**
   - nằm ở `<SC_DATA_DIR>/profiles/<data_key>`, trong đó `data_key` là mã ngẫu nhiên 32 ký tự hex sinh lúc tạo profile;
   - không đặt theo `id`, vì SQLite có thể dùng lại `id` của profile đã xóa;
   - tạo lúc thêm profile; xóa profile thì xóa luôn thư mục.
8. **Proxy:**
   - tối đa 1 (D5), chọn từ kho proxy; ô chọn hiện trạng thái và quốc gia của proxy;
   - một proxy dùng chung được cho nhiều profile (D15);
   - không chặn chọn proxy đang lỗi, chỉ hiện cảnh báo;
   - xóa proxy đang được profile dùng thì bị chặn (cơ chế có sẵn ở `proxies`, `profiles` đăng ký hàm đếm).
9. **Gmail:**
   - một profile có nhiều Gmail;
   - mỗi Gmail thuộc tối đa 1 profile (giả định trong bản đồ module, chốt ở đây);
   - ô chọn chỉ hiện Gmail chưa thuộc profile nào, cộng với Gmail của chính profile đang sửa;
   - xóa Gmail đang thuộc profile thì bị chặn (cơ chế có sẵn ở `gmail-accounts`).
10. **Nhân bản** tạo profile mới tên "<tên cũ> (bản sao)":
    - giữ hệ điều hành, proxy, ghi chú;
    - fingerprint mới, thư mục dữ liệu trống, không kèm Gmail.

    Lý do: hai profile cùng fingerprint hoặc cùng cookie thì trang web nối được với nhau, và mỗi Gmail chỉ thuộc 1 profile.
    Tên bản sao đã có thì thêm số: "(bản sao 2)".
11. **Xóa:**
    - qua hộp xác nhận nói rõ cookie và phiên đăng nhập trong thư mục dữ liệu mất luôn, không lấy lại được;
    - xóa được một dòng hoặc nhiều dòng đã chọn;
    - profile đang mở trình duyệt thì bị chặn (khi có `browser-runtime`).
12. **Quyền:** `profiles.view` và `profiles.manage`; nhóm `member` mặc định có cả hai, như proxy và Gmail. **Sửa bởi D27**
    (`SPEC-amend-d26-d31.md`): từ 2026-12-25 không cấp mặc định cho ai; trang chủ chỉ chuyển sang `/profiles` cho người có quyền.
13. **Ghi chú:** không bắt buộc, tối đa 500 ký tự.
14. **Trang chủ `/`:** hiện vẫn ghi "Chưa có module nào", không còn đúng. Người có `profiles.view` vào `/` thì được chuyển
    sang `/profiles`; người không có quyền đó vẫn thấy trang chủ, đổi nội dung thành "Chọn một mục ở menu bên trái".

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `profiles.view` | Xem danh sách profile, tóm tắt fingerprint | không ai (D27, trước đó `member`) (và `admin`) |
| `profiles.manage` | Thêm, sửa, xóa, nhân bản, gán proxy và Gmail, tạo lại fingerprint | không ai (D27, trước đó `member`) (và `admin`) |

## Dữ liệu (migration `0006_profiles`)

Bảng `profiles`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `name` | Tối đa 100 ký tự |
| `name_key` | Tên chữ thường, bỏ khoảng trắng hai đầu; unique |
| `notes` | Tối đa 500 ký tự, mặc định rỗng |
| `os` | `windows` / `macos` / `linux` |
| `fingerprint` | JSON nén zlib (BLOB), bắt buộc |
| `user_agent`, `screen_width`, `screen_height`, `cpu_cores`, `gpu_renderer` | Tóm tắt lấy từ fingerprint lúc sinh, để hiện và tìm mà không phải giải nén |
| `fingerprint_created_at` | Lúc sinh fingerprint (lúc tạo hoặc lần "Tạo lại" gần nhất) |
| `data_key` | 32 ký tự hex, unique; tên thư mục dữ liệu |
| `proxy_id` | Khóa ngoại tới `proxies`, `RESTRICT` (lớp chặn thứ hai, sau hàm đếm) |
| `last_opened_at` | `browser-runtime` ghi qua service của profiles; trống nếu chưa mở |
| `created_by_id` | Khóa ngoại tới `users`, `SET NULL` |
| `created_at`, `updated_at` | Giờ UTC |

Bảng `profile_gmail_accounts`:

| Cột | Ghi chú |
|---|---|
| `profile_id` | Khóa ngoại tới `profiles`, `CASCADE` |
| `gmail_account_id` | Khóa ngoại tới `gmail_accounts`, `RESTRICT`; **unique** (mỗi Gmail thuộc tối đa 1 profile) |

Khóa chính: (`profile_id`, `gmail_account_id`).

## Màn hình `/profiles`

Menu "Profile" đầu nhóm chính (`order=10`, icon `app-window` có sẵn), cần `profiles.view`.

- **Bảng (50 dòng mỗi trang):**
  - tên, kèm ghi chú (một dòng, cắt bớt) bên dưới
  - fingerprint: "Windows · 1920×1080 · 8 nhân"; rê chuột thấy đủ user agent và GPU
  - proxy: tên (hoặc `host:port`), quốc gia, pill trạng thái của proxy; chưa gán thì pill vàng "Chưa có proxy"
  - Gmail: email đầu tiên và "+2" nếu còn; rê chuột thấy đủ danh sách
  - mở gần nhất (hoặc "Chưa mở")
  - thao tác: Sửa, Nhân bản, Xóa (`profiles.manage`)
  - cột trạng thái trình duyệt và nút Mở/Tắt do `browser-runtime` gắn vào, xem mục "Hợp đồng"
- **Tìm và lọc:**
  - tìm theo tên, ghi chú, email Gmail đã gán, tên hoặc host của proxy (không dấu, không phân biệt hoa thường)
  - lọc theo hệ điều hành; theo proxy: "Có proxy", "Chưa có proxy", "Proxy lỗi"
- **Chọn nhiều dòng** để "Xóa đã chọn". Dòng không xóa được (đang mở trình duyệt) thì bỏ qua và báo số dòng bị bỏ qua.
- **Panel thêm:**
  - các ô: tên, hệ điều hành, proxy, Gmail, ghi chú
  - **ô chọn proxy:** gõ để tìm theo tên, host, IP ra, quốc gia; hiện tối đa 20 kết quả kèm trạng thái và quốc gia; có
    lựa chọn "Không dùng proxy"
  - **ô chọn Gmail:** gõ để tìm theo email; chọn nhiều; Gmail đã chọn hiện thành thẻ có nút bỏ chọn; chỉ tìm ra Gmail chưa
    thuộc profile nào
  - lỗi hiện ngay dưới từng ô; lỗi xác thực trả 422, giữ lại giá trị đã gõ
- **Panel sửa:**
  - giống panel thêm; hệ điều hành chỉ đọc
  - thêm khối "Fingerprint" chỉ đọc: user agent, nền tảng, màn hình, số nhân, GPU, ngày sinh fingerprint
  - nút "Tạo lại fingerprint" (mở hộp xác nhận, chọn lại được hệ điều hành)
  - profile đang mở trình duyệt: hiện dòng nhắc "Đổi proxy có hiệu lực ở lần mở sau"
- **Nhân bản:** qua hộp xác nhận nêu rõ những gì được chép và không được chép; xong thì mở panel sửa của bản sao.

### Profile tự tạo khi thêm Gmail (D34)

Chi tiết ở `SPEC-amend-d34.md`. `profiles` gắn vào trang `/gmail` qua `AccountExtension` của `gmail-accounts`
(`app/modules/profiles/gmail_extension.py`), logic ở `app/modules/profiles/autosetup.py` (không sửa `service.py`):

- **Profile tự tạo** đi qua `create_profile` như profile tạo tay: tên = email (trùng thì ` (2)`, ` (3)`…, tối đa 100 ký tự),
  Windows, fingerprint mới, thư mục mới, đúng một Gmail, ghi chú "Tạo tự động khi thêm Gmail".
- **Tự chọn proxy** (`pick_proxies`): chỉ proxy "Sống" (`ok`), bỏ proxy ở Việt Nam; proxy chưa profile nào dùng trước, rồi ít
  profile dùng nhất, rồi độ trễ thấp, rồi `id` nhỏ; nhiều Gmail một lượt thì chia đều. Việc trên một Gmail (form thêm, "Tạo
  profile" một dòng, "Gắn proxy") kiểm sống 3 proxy đầu cùng lúc (`pick_live`, chờ tối đa một `SC_PROXY_CHECK_TIMEOUT`) và ghi
  kết quả như nút "Kiểm tra". Không có proxy sống thì profile không proxy, kèm cảnh báo.
- **Route mới** (`profiles.manage`): `POST /profiles/from-gmail` (`ids`: tạo profile cho các Gmail chưa có), `POST
  /profiles/{id}/auto-proxy` (gắn proxy cho profile chưa có proxy).
- **Xóa Gmail** xóa luôn profile chỉ giữ Gmail đó (và thư mục dữ liệu); profile dùng chung hoặc đang mở thì từ chối.

## Hợp đồng cho module khác

```python
from app.modules.profiles.service import (
    LaunchSpec,
    RowExtension,
    get_profile,
    launch_spec,
    mark_opened,
    register_delete_guard,
    register_row_extension,
)

profile = get_profile(db, profile_id)  # None nếu không có
spec = launch_spec(db, cipher, settings, profile)
# LaunchSpec(profile_id, fingerprint: dict, os: str, data_dir: Path, proxy_id: int | None, proxy: dict | None)
# proxy ở dạng playwright_proxy của proxies; data_dir đã được tạo nếu chưa có

mark_opened(db, profile_id)  # ghi last_opened_at

# browser-runtime chặn xóa profile đang mở và chặn "Tạo lại fingerprint" khi đang mở:
unregister = register_delete_guard(lambda profile_id: "Đang mở trình duyệt" or None)

# browser-runtime gắn cột trạng thái và nút vào bảng profile:
register_row_extension(
    RowExtension(
        header="Trình duyệt",
        cell="runtime/_cell.html",
        actions="runtime/_actions.html",
        bulk="runtime/_bulk.html",
    )
)
```

Mỗi phần gắn thêm là một template Jinja do profiles `include`. Chưa có `browser-runtime` thì bảng không có cột đó.

- `cell`: nội dung một ô; profiles tự bọc trong `<td>` và đặt cột theo thứ tự đăng ký. Nhận biến `row` (`ProfileRow`:
  `profile`, `proxy`, `emails`).
- `actions`: các nút, được `include` trong ô thao tác của dòng, trước nút sửa/nhân bản/xóa. Nhận biến `row`.
- `bulk`: các nút trong thanh "Chọn nhiều dòng" (form `#profile-bulk`, chỉ hiện với `profiles.manage`). Không nhận `row`;
  nút lấy các dòng đã chọn qua ô tick `name="ids"` có `form="profile-bulk"` (đặt `hx-post` trên nút, không đặt trên form).

## Tech Stack bổ sung

Không thêm thư viện. Dùng `camoucat.fingerprints.generate_fingerprint` và `Screen` (gói `camoucat` đã có từ `core`).

- Mô hình fpgen nằm sẵn trong image, vì `camoucat fetch` đã tải nó.
- Trên máy dev, lần sinh đầu tải mô hình về cache (khoảng 8 giây); các lần sau dưới 1 giây.
- Test thường dùng hàm sinh giả; chỉ một test gọi hàm thật.

Không thêm biến môi trường; thư mục dữ liệu theo `SC_DATA_DIR` có sẵn.

## Project Structure

```
app/modules/profiles/
  __init__.py          → register(app): route, menu, quyền, đăng ký hàm đếm với proxies và gmail
  permissions.py       → profiles.view, profiles.manage
  models.py            → Profile, ProfileGmailAccount
  fingerprint.py       → sinh (gọi Camoucat, thay được trong test), nén/giải nén, rút tóm tắt
  storage.py           → đường dẫn thư mục dữ liệu, tạo và xóa an toàn (chỉ trong <SC_DATA_DIR>/profiles)
  service.py           → thêm/sửa/xóa, nhân bản, tạo lại fingerprint, gán proxy/Gmail, tìm và lọc,
                         launch_spec, mark_opened, register_delete_guard, register_row_extension
  routes.py
  templates/profiles/  → trang, bảng, dòng, panel thêm/sửa, ô chọn proxy, ô chọn Gmail, hộp nhân bản
migrations/versions/0006_profiles.py
tests/unit/profiles/, tests/integration/profiles/
e2e/test_profiles.py
```

Sửa nhỏ ở module khác (chỉ thêm, không đổi hành vi cũ):

- `gmail_accounts.service`: thêm `exclude_ids` vào bộ lọc, để ô chọn Gmail tìm qua service chứ không truy vấn thẳng bảng.
- `web/routes.py`: trang chủ chuyển sang `/profiles` theo giả định 14.

## Testing Strategy

- **Unit:**
  - `fingerprint`:
    - nén rồi giải nén cho lại đúng dict;
    - rút tóm tắt đúng từ một fingerprint mẫu (lưu trong `tests/fixtures`);
    - hàm sinh thật cho màn hình ≤ 1920×1080 và đúng hệ điều hành đã chọn (một test, chạy được trên Windows và Linux)
  - `storage`:
    - đường dẫn luôn nằm trong `<SC_DATA_DIR>/profiles`;
    - `data_key` lạ (`..`, `/`) bị từ chối;
    - xóa thư mục không có thì không lỗi
  - tên bản sao: "(bản sao)", "(bản sao 2)"
- **Integration:**
  - thêm, trùng tên (khác hoa thường), tên rỗng, ghi chú quá dài
  - gán proxy; gán nhiều Gmail; Gmail đã thuộc profile khác thì bị từ chối (cả khi gửi thẳng id lên)
  - xóa proxy hoặc Gmail đang được profile dùng thì bị chặn, kèm thông báo
  - sửa không đổi fingerprint; "Tạo lại" đổi fingerprint và tóm tắt, giữ thư mục
  - nhân bản: fingerprint khác, `data_key` khác, không có Gmail, cùng proxy
  - xóa profile thì xóa thư mục và các dòng gán Gmail; guard trả lý do thì không xóa gì
  - `launch_spec` trả đúng proxy (kèm mật khẩu đã giải mã) và tạo thư mục nếu thiếu
  - tìm không dấu theo tên, email Gmail, host proxy; lọc hệ điều hành, "Chưa có proxy", "Proxy lỗi"; phân trang
  - ô chọn proxy và ô chọn Gmail: tìm đúng, Gmail của profile khác không hiện ra
  - quyền: không có `profiles.view` thì không thấy menu và bị 403; chỉ có view thì không có nút ghi và các route ghi trả 403
  - trang chủ chuyển sang `/profiles` khi có quyền
- **e2e trên bench:**
  - thêm profile có proxy và 2 Gmail, thấy trong bảng
  - mở panel sửa thấy khối fingerprint; tạo lại fingerprint thấy user agent hoặc màn hình đổi
  - nhân bản; xóa; tự dọn dữ liệu e2e
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho profiles)

- **Luôn làm:**
  - lấy proxy và Gmail qua `service.py` của module đó, không truy vấn thẳng bảng
  - chỉ xóa thư mục nằm trong `<SC_DATA_DIR>/profiles`, kiểm tra đường dẫn trước khi xóa
  - fingerprint chỉ sinh lúc tạo profile hoặc khi người dùng bấm "Tạo lại", không bao giờ tự sinh lại
- **Hỏi trước:**
  - sửa tay thông số fingerprint
  - chép thư mục dữ liệu khi nhân bản
  - cho một Gmail thuộc nhiều profile
- **Không bao giờ:**
  - đưa mật khẩu proxy hay Gmail vào trang danh sách, vào log hay vào fingerprint
  - xóa thư mục ngoài `<SC_DATA_DIR>/profiles`

## Success Criteria

1. Tạo profile Windows: database có fingerprint nén; bảng hiện "Windows · R×C · N nhân" với màn hình ≤ 1920×1080; thư mục
   `<SC_DATA_DIR>/profiles/<data_key>` được tạo.
2. Tên trùng (khác hoa thường) bị từ chối kèm lỗi dưới ô tên.
3. Gán 1 proxy và 2 Gmail. Gmail đó không còn hiện trong ô chọn của profile khác, và gửi thẳng id lên cũng bị từ chối. Xóa
   proxy đó hoặc một trong hai Gmail ở trang của chúng thì bị chặn, kèm thông báo đang được 1 profile dùng.
4. Sửa tên hoặc ghi chú không đổi fingerprint. "Tạo lại fingerprint" đổi fingerprint và tóm tắt, thư mục dữ liệu còn nguyên.
5. Nhân bản cho profile "<tên> (bản sao)": cùng hệ điều hành và proxy, fingerprint và `data_key` khác, không có Gmail.
6. Xóa profile thì thư mục dữ liệu và các dòng gán Gmail mất theo; Gmail và proxy được giải phóng.
7. `launch_spec` trả fingerprint giống hệt bản đã lưu, thư mục dữ liệu và proxy ở dạng Playwright cần.
8. Người không có `profiles.view` không thấy menu "Profile" và bị 403 khi vào thẳng; người chỉ có view không thấy nút ghi.
9. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e (core + identity + proxies + gmail + xpaths + profiles) xanh trên bench.

## Open Questions

Không còn. Bốn câu đã chốt ngày 2026-12-25 (D18), đều theo đề xuất:

1. Kho dùng chung như proxy và Gmail: ai có `profiles.view` thấy mọi profile.
2. Nhân bản chép hệ điều hành, proxy, ghi chú; fingerprint mới, thư mục dữ liệu trống, không kèm Gmail.
3. v1 chưa có thẻ (tag) và chưa tạo hàng loạt nhiều profile một lần.
4. Màn hình giả tối đa 1920×1080, để chạy ngầm và có cửa sổ cho cùng một fingerprint.
