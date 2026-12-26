# Spec: sửa đổi D34 — thêm Gmail là xong: profile và proxy tự tạo, tự gắn

Trạng thái: **đã duyệt** ngày 2026-12-25, cả bảy câu hỏi theo đề xuất. Lúc lên plan chốt thêm bốn chi tiết, có ghi "(plan)":
ô Proxy thành bốn lựa chọn, dòng proxy không ghi loại thì dò loại, kiểm sống áp cho mọi việc trên một Gmail, chọn proxy trong kho
cần cùng quyền như form profile. Plan: `tasks/d34-plan.md`, `tasks/d34-todo.md`.

Nhánh `vu-diep/xu-ly-gmail-voi-profile-proxy`, cắt từ `origin/main` (`26039a6`). Số D34 vì D32 là Muse (nhánh
`vu-diep/select-gmail-per-chat`) và D33 là bản nháp MCP (nhánh `vu-diep/mcp`). Nếu bản MCP không dùng D33 thì vẫn giữ D34, không dồn số.

Yêu cầu của người dùng ngày 2026-12-25:

> Giờ tôi mới thêm 1 Gmail và muốn dùng nó cho chat thì lại phải tạo profile rồi gắn Gmail và proxy vào đó. Khá phức tạp, muốn
> làm gọn lại. Kiểu như chỉ cần nhập Gmail thôi: nếu có proxy thì dùng, không có thì tự gắn proxy đang hoạt động; profile thì tự
> tạo tương ứng với Gmail đó.

Đây là sửa đổi của module có sẵn (`gmail-accounts`, `profiles`, đọc thêm `proxies`), không thêm module và không thêm bảng.

## Hiện trạng (đã đối chiếu code)

Muốn một Gmail mới dùng được trong chat (bộ chọn "Gmail Muse" ở đầu khung chat, D32, `muse_login.eligible_accounts`), Gmail đó
phải đủ bốn điều kiện: trạng thái "Chưa dùng" hoặc "Đang dùng"; thuộc một profile; profile đó chỉ có Gmail này; profile có proxy.
Hiện nay người dùng phải làm tay qua ba trang:

1. `/gmail` → "Thêm tài khoản": email, mật khẩu và các ô phụ.
2. `/proxies`: chắc chắn có proxy sống (bấm "Kiểm tra").
3. `/profiles` → "Thêm profile": gõ tên, chọn hệ điều hành, chọn proxy, chọn Gmail vừa thêm.

Lúc xóa cũng ngược lại: Gmail đang thuộc profile thì bị từ chối ("Gỡ khỏi profile trước khi xóa"), phải sang `/profiles` xóa
profile trước.

## Objective

Thêm một Gmail ở `/gmail` là Gmail đó **dùng được ngay** trong chat, không phải sang trang Profile hay Proxy:

- hệ thống tự tạo một profile riêng cho Gmail đó;
- người dùng đưa proxy thì profile dùng proxy đó; không đưa thì hệ thống tự gắn một proxy đang sống;
- Gmail đã có mà chưa có profile (như Gmail người dùng vừa thêm hôm nay) được sửa bằng một nút "Tạo profile";
- xóa Gmail thì xóa luôn profile riêng của nó (câu hỏi 4).

Trang Profile và Proxy vẫn giữ nguyên để chỉnh tay (đổi proxy, tạo lại fingerprint, profile nhiều Gmail theo D5).

Người dùng: quản trị viên, hoặc nhóm quyền có `gmail.manage` và `profiles.manage` (nhóm Thành viên không có các quyền này, D27).

## Giả định

1. **"Dùng cho chat"** là Gmail hiện trong bộ chọn "Gmail Muse" của chat (muse-bridge, D32). Spec này làm cho Gmail mới tự đủ bốn
   điều kiện ở trên, **không đổi luật** của `muse-login`. Code Muse chưa có trên `origin/main`; nhánh này không chạm tới nó và
   chỉ kiểm bộ chọn khi soát trên bench (bench `main` đã có Muse).
2. **Profile tự tạo** giống hệt profile tạo tay, chỉ khác là hệ thống điền sẵn:
   - tên = email (ví dụ `a@gmail.com`); trùng tên profile đã có thì thêm ` (2)`, ` (3)`…; dài quá 100 ký tự thì cắt;
   - hệ điều hành **Windows** (mặc định của form profile hiện nay); fingerprint mới, thư mục dữ liệu mới;
   - đúng một Gmail là Gmail vừa thêm;
   - ghi chú "Tạo tự động khi thêm Gmail".
   Sửa được ở `/profiles` như mọi profile. Không có cột hay cờ mới đánh dấu "tự tạo": chỗ nào cần biết thì dùng điều kiện
   "profile chỉ có đúng Gmail này".
3. **"Proxy đang hoạt động"** là proxy có trạng thái "Sống" (`ok`) ở lần kiểm gần nhất. Proxy "Lỗi" hay "Chưa kiểm tra" không
   bao giờ được tự gắn.
4. **Thứ tự tự chọn proxy:** proxy chưa profile nào dùng trước, rồi proxy ít profile dùng nhất, rồi độ trễ thấp hơn, rồi `id`
   nhỏ hơn. **Sửa bởi D35** (`SPEC-amend-d35.md`, 2026-12-26): đếm số **Gmail** trong các profile dùng proxy thay vì số profile
   (profile không giữ Gmail nào không làm proxy "bận"), áp cho mọi chỗ tự chọn. Nhập nhiều Gmail một lần thì tính cả các proxy vừa gắn trong lượt đó, để chia đều. Hết proxy chưa ai dùng thì dùng
   chung (D15 cho phép, câu hỏi 2). Bỏ qua proxy ở Việt Nam (câu hỏi 5).
   **Thêm bởi D40** (`SPEC-amend-d40.md`, N7, 2026-12-26): khi đặt `SC_PROXY_EXIT_COUNTRIES` (vd. `US`), chỉ tự gắn proxy có
   nước ra trong danh sách; proxy chưa biết nước cũng bị bỏ qua. Để trống thì như trên. Proxy ngoài danh sách vẫn chọn tay được;
   ô chọn proxy của form profile ghi "ngoài nước cho phép". Lý do: khảo sát 2026-12-26, 3 Gmail bị dồn lên proxy duy nhất ra UA
   giữa các proxy ra US, và cả 3 đều hỏng.
5. **Không có proxy nào đủ điều kiện:** vẫn thêm Gmail và tạo profile **không proxy**, rồi báo rõ: "Chưa có proxy sống nên profile
   “a@gmail.com” chưa có proxy. Kiểm tra lại proxy ở trang Proxy rồi bấm Gắn proxy." Gmail đó chưa hiện trong chat cho tới khi
   có proxy. Không bao giờ âm thầm dùng IP máy cho chat (luật của muse-login vẫn chặn).
6. **Ranh giới module:** `gmail-accounts` không import `profiles` (ranh giới ở `CAPABILITY-MAP.md`). `gmail-accounts` mở chỗ gắn
   (giống `register_usage_counter`), `profiles` gắn phần "Profile và proxy" vào form, vào lượt nhập, vào bảng và vào việc xóa.
   Phần tự chọn proxy nằm trong `profiles` (module đã phụ thuộc `gmail-accounts` và `proxies`).
7. **Không mở trình duyệt, không đăng nhập** khi thêm Gmail (D7 vẫn đúng). Muse đăng nhập khi người dùng chọn Gmail trong chat,
   như D32.
8. **Không có migration.** Không bảng, không cột mới.

## Thay đổi trên giao diện

### 1. Form "Thêm tài khoản Gmail" (`/gmail/new`)

Thứ tự mới, chỉ cho form **thêm** (form sửa giữ nguyên):

| Phần | Ô | Ghi chú |
|---|---|---|
| Chính | Email, Mật khẩu | như hiện nay |
| Profile và proxy (cần `profiles.manage`) | ☑ "Tạo profile riêng cho Gmail này" | mặc định bật; tắt thì các ô dưới khóa lại và Gmail chỉ được lưu như hiện nay |
| | Proxy, bốn lựa chọn (plan): (•) "Tự chọn proxy đang sống" (mặc định) · ( ) "Chọn trong kho" · ( ) "Dán proxy mới" · ( ) "Không gắn proxy" | chọn một lựa chọn thì hiện ô của nó |
| | "Chọn trong kho": bộ chọn proxy của form profile (`data-picker="proxy"`, tìm qua `/profiles/_proxy-options`) | cùng quyền như form profile (`profiles.manage`), mỗi dòng có tên, nước, trạng thái |
| | "Dán proxy mới": một dòng | cần `proxies.manage` (không có thì không có lựa chọn này, gửi lên thì 403); nhận 4 định dạng của trang Proxy (D15) (câu hỏi 1) |
| Thông tin khác (thu gọn, câu hỏi 7) | Email khôi phục, SĐT khôi phục, Khóa 2FA, Mã dự phòng, Trạng thái, Ghi chú | mở ra mới thấy; có lỗi ở ô nào trong này thì tự mở |

Proxy dán vào:

- đã có trong kho (cùng host, cổng, tên đăng nhập; dòng có ghi loại thì cùng loại) thì dùng proxy đó, không thêm bản trùng;
- chưa có, dòng **không ghi loại** (plan): dò loại như trang Proxy (`detect_scheme`); dò không ra thì báo lý do dưới ô, không lưu
  gì cả (không biết loại thì không lưu được proxy);
- chưa có, dòng **có ghi loại** (`socks5://…`): thêm vào kho, kiểm tra ngay như nút "Kiểm tra" (tối đa `SC_PROXY_CHECK_TIMEOUT`
  giây); lỗi thì **vẫn gắn** (người dùng đã chọn rõ proxy này) và báo "Proxy … đang lỗi: <lý do>";
- dòng sai định dạng thì báo dưới ô bằng đúng câu của trang Proxy, không lưu gì cả.

Proxy được kiểm tra và dò loại **trước** khi lưu Gmail, nên lỗi ở ô proxy thì không có Gmail nào được lưu.

Bấm "Thêm tài khoản", thành công thì thông báo một dòng, ví dụ "Đã thêm a@gmail.com · profile “a@gmail.com” · proxy US
203.0.113.5", kèm câu cảnh báo của giả định 5 nếu có.

Tự chọn proxy (câu hỏi 6) cho **việc trên một Gmail** (form thêm, "Tạo profile" ở một dòng, "Gắn proxy"; plan): 3 proxy đứng đầu
theo giả định 4 được kiểm tra **cùng lúc** (chờ tối đa một lần `SC_PROXY_CHECK_TIMEOUT`, mặc định 10 giây); proxy đứng đầu mà sống
thì được gắn; proxy lỗi được ghi "Lỗi" như nút "Kiểm tra"; cả 3 đều lỗi thì làm như giả định 5. Nút đang chờ thì hiện đang chạy.
Việc trên nhiều Gmail (nhập danh sách, "Tạo profile đã chọn") dùng trạng thái đã lưu, không kiểm lại.

### 2. Nhập danh sách (`/gmail/import`)

Thêm ô ☑ "Tạo profile và tự gắn proxy cho mỗi tài khoản mới" (mặc định bật, cần `profiles.manage`). Định dạng dòng giữ nguyên
`email|mật khẩu` (mật khẩu được chứa dấu ngăn nên không thêm cột proxy, câu hỏi 3). Proxy tự chọn theo giả định 4, dùng trạng thái
đã lưu, **không** kiểm tra lại từng proxy (có thể là hàng trăm dòng).

Bảng kết quả thêm: "Tạo N profile; M profile chưa có proxy (hết proxy sống)". Email trùng bị bỏ qua như hiện nay và không tạo
profile.

**Giới hạn 100 profile mỗi lần nhập** (người dùng chọn ngày 2026-12-26, sau khi đo ở Task 12: Camoucat mất khoảng 180 ms mỗi
fingerprint, 200 dòng khoảng 36 giây): chỉ 100 Gmail mới đầu tiên được tự tạo profile, khoảng 20 giây. Gmail còn lại vẫn được
thêm, bảng kết quả ghi "Còn N Gmail chưa có profile (mỗi lần nhập tự tạo tối đa 100 profile): lọc Profile “Chưa có” rồi bấm
Tạo profile đã chọn."

### 3. Bảng Gmail (`/gmail`)

- Cột mới **"Profile"** (cần `profiles.view`): tên profile, dưới là proxy (tên hoặc `host:cổng`, nước). Gmail chưa có profile thì
  có nút "Tạo profile". Profile chưa có proxy thì có nút "Gắn proxy" (tự chọn theo giả định 4). Profile có nhiều Gmail thì ghi
  thêm "(chung N Gmail)".
- Thanh chọn nhiều thêm nút **"Tạo profile đã chọn"**: tạo profile + tự gắn proxy cho các Gmail đã chọn chưa có profile; Gmail đã
  có profile được bỏ qua và đếm trong thông báo.
- Lọc mới "Profile": Có / Chưa có.

"Tạo profile", "Gắn proxy", "Tạo profile đã chọn" cần `profiles.manage`.

### 4. Xóa Gmail (câu hỏi 4)

| Gmail | Xóa (từng dòng hoặc đã chọn) |
|---|---|
| không thuộc profile nào | xóa như hiện nay |
| thuộc profile **chỉ có Gmail này** | hộp xác nhận ghi "Xóa a@gmail.com và profile “a@gmail.com” (cả thư mục dữ liệu, cookie)?"; đồng ý thì xóa profile rồi xóa Gmail. Profile đang mở thì từ chối, báo lý do của browser-runtime. Cần thêm `profiles.manage`, thiếu thì từ chối như hiện nay |
| thuộc profile **có Gmail khác** | từ chối như hiện nay ("Gỡ khỏi profile trước khi xóa") |

## Hợp đồng giữa hai module

`gmail-accounts` chỉ biết có "phần gắn thêm", không biết đó là profile:

```python
# app/modules/gmail_accounts/service.py
@dataclass(frozen=True, slots=True)
class AccountExtension:
    """What another module adds to adding, importing, listing and deleting accounts."""

    # who sees the column and the filter ("profiles.view")
    view_permission: str
    # who gets the form part, the import option and the delete plan ("profiles.manage")
    manage_permission: str
    header: str  # the column's title
    cell_template: str  # one cell per row (gets `a` and `info`)
    bulk_template: str  # buttons added to the bulk bar
    form_template: str  # inside the add panel (gets `ext_values`, `ext_errors`)
    import_template: str  # one option in the import panel
    # one query per page, not per row
    rows: Callable[[Session, list[int]], dict[int, RowInfo]]
    # the "Profile: Có / Chưa có" filter
    held_ids: Callable[[Session], frozenset[int]]
    # checks the form part before the account is saved; raises ExtFormError(errors)
    prepare: Callable[[ExtContext, FormData], Awaitable[Any]]
    # -> notes for the toast
    after_create: Callable[[ExtContext, GmailAccount, Any], Awaitable[list[str]]]
    after_import: Callable[[ExtContext, list[int], FormData], list[str]]
    # allow, refuse(reason) or also(label, run)
    before_delete: Callable[[ExtContext, GmailAccount], DeletePlan]


def register_extension(extension: AccountExtension) -> Callable[[], None]: ...
```

`profiles` đăng ký nó ở `profiles.register()` (cạnh `register_usage_counters`). Phần tự chọn proxy là hàm thuần để test riêng:

```python
# app/modules/profiles/autosetup.py
def pick_proxies(candidates: Iterable[Candidate], count: int) -> list[int | None]:
    """A proxy for each of `count` new profiles, spread so the least used fills up first."""
```

Tên hàm, chữ ký cụ thể chốt ở plan; spec chỉ chốt hướng phụ thuộc (`profiles` → `gmail-accounts`, không ngược lại).

## Tech Stack

Không thêm thư viện, không thêm icon (dùng `user-plus`, `globe`, `trash-2`, `chevron-down` có sẵn trong `app/web/static/icons`).

## Commands

Theo `SPEC-core.md`:

```
uv run ruff check . ; uv run ruff format --check .        # lint
uv run pytest --cov                                       # gate: unit + integration + browser (cần Chromium), coverage ≥ 80%
uv run pytest -m browser                                  # chỉ test trình duyệt (app chạy trong tiến trình pytest, không cổng công khai)
docker build --target test -t support-creatives:test . ; docker run --rm --shm-size=1g support-creatives:test   # bộ test trên Linux
SC_BASE_URL=http://localhost:8000 uv run pytest e2e/test_gmail.py   # e2e trên bench, chỉ khi mọi task xong
```

## Project Structure (file sẽ chạm tới)

```
app/modules/gmail_accounts/service.py           → AccountExtension, register_extension, gọi phần gắn khi thêm/nhập/xóa
app/modules/gmail_accounts/routes.py            → đọc ô của phần gắn, gộp thông báo, lọc Profile, xóa theo DeletePlan
app/modules/gmail_accounts/templates/gmail/{_panel,_import_panel,_import_result,_table,_row,gmail}.html
                                                → chỗ gắn, mục "Thông tin khác" thu gọn, cột, nút "Tạo profile đã chọn"
app/modules/profiles/autosetup.py (mới)         → pick_proxies, tên profile theo email, tạo profile cho một/nhiều Gmail, kiểm sống
app/modules/profiles/gmail_extension.py (mới)   → AccountExtension của profiles: cột, form, nhập, xóa
app/modules/profiles/__init__.py                → đăng ký phần gắn (không sửa profiles/service.py để tránh xung đột với nhánh Muse)
app/modules/profiles/routes.py                  → POST /profiles/from-gmail (một hoặc nhiều id), POST /profiles/{id}/auto-proxy
app/modules/profiles/templates/profiles/{_gmail_setup,_gmail_import_option,_gmail_cell}.html (mới)
app/modules/proxies/service.py                  → alive_proxies (trạng thái ok, kèm số profile dùng), find_or_add từ một dòng
app/web/static/js/app.js (nếu cần)              → khóa/mở các ô khi tắt ô "Tạo profile"
tests/unit/profiles/test_autosetup.py, tests/integration/gmail_accounts/test_setup.py,
tests/integration/profiles/test_from_gmail.py, tests/browser/test_gmail_setup.py, e2e/test_gmail.py
CAPABILITY-MAP.md, SPEC-gmail-accounts.md, SPEC-profiles.md, README.md   → ghi D34
```

## Code Style

Theo `SPEC-core.md`: chữ hiện cho người dùng bằng tiếng Việt, code và docstring bằng tiếng Anh, lỗi form đi qua
`ProfileFormError`/`GmailFormError`, hành động bị từ chối đi qua `*ActionError`. Tạo profile tự động gọi lại `create_profile`, không
viết đường thứ hai:

```python
def create_for_gmail(ctx: ExtContext, account: GmailAccount, proxy: Proxy | None) -> Profile:
    """A profile of its own for this account, as if made by hand on /profiles."""
    form = ProfileForm(
        name=free_name(ctx.db, account.email),
        os="windows",
        proxy_id=proxy.id if proxy is not None else None,
        gmail_ids=[account.id],
        notes=AUTO_NOTE,
    )
    return create_profile(ctx.db, ctx.settings, ctx.actor, form)
```

Không ghi email, mật khẩu proxy hay URL proxy ra log (như muse-login); log chỉ có mã Gmail, mã profile, mã proxy.

## Testing Strategy

Viết test hỏng trước (TDD). Không xóa test cũ; test của form Gmail cũ chạy với tài khoản không có `profiles.manage` hoặc với ô
"Tạo profile" tắt.

- **unit** (`autosetup`):
  - `pick_proxies`: chỉ lấy `ok`; bỏ `error`, `unchecked`, proxy ở VN; chưa ai dùng trước, rồi ít người dùng, độ trễ, `id`; 5 Gmail
    với 2 proxy sống chưa ai dùng → chia 3/2; kho rỗng → toàn `None`;
  - tên profile: bằng email; trùng → ` (2)`, ` (3)`; email dài → cắt còn 100 ký tự kể cả đuôi.
- **integration, form thêm:**
  - bật ô, tự chọn → Gmail + profile tên = email, Windows, đúng 1 Gmail, proxy là proxy ít người dùng nhất, thư mục dữ liệu có;
  - chọn một proxy trong kho → profile dùng proxy đó dù proxy "Lỗi";
  - dán proxy mới → kho có thêm proxy đó, profile dùng nó; dán proxy đã có → không thêm bản trùng; dán sai định dạng → 422, không
    có Gmail, không có profile;
  - "Không gắn proxy" → profile không proxy, không cảnh báo;
  - không có proxy sống → profile không proxy, thông báo có câu cảnh báo;
  - tự chọn với proxy kiểm tra lỗi (checker giả) → proxy đó thành "Lỗi", proxy kế được gắn; 3 proxy lỗi → không proxy, có cảnh báo;
  - tắt ô → chỉ có Gmail, như hiện nay;
  - người không có `profiles.manage` → form không có phần "Profile và proxy"; gửi kèm các ô đó vẫn chỉ tạo Gmail;
    không có `proxies.manage` → không có lựa chọn "Dán proxy mới", gửi lên thì 403;
  - dán dòng không ghi loại mà dò không ra loại (proxy thử nghiệm tắt) → 422, lý do dưới ô, không có Gmail, không có proxy;
  - tạo profile lỗi (fingerprint giả ném lỗi) → Gmail vẫn được lưu, thông báo "chưa tạo được profile", bảng có nút "Tạo profile".
- **integration, nhập danh sách:** 4 dòng mới + 1 dòng trùng, 2 proxy sống → 4 profile chia 2/2, dòng trùng không tạo profile;
  tắt ô → không tạo profile.
- **integration, bảng và nút:** cột Profile hiện tên profile và proxy; "Tạo profile" cho Gmail chưa có; "Tạo profile đã chọn" với 3
  Gmail trong đó 1 đã có profile → tạo 2, báo bỏ qua 1; "Gắn proxy" cho profile chưa có proxy; lọc Profile Có/Chưa có; thiếu
  `profiles.manage` → 403 ở các route mới; thiếu CSRF → 403.
- **integration, xóa:** Gmail có profile riêng → profile, thư mục dữ liệu và Gmail cùng mất; profile đang mở (guard giả) → từ chối,
  không mất gì; profile có 2 Gmail → từ chối như cũ; xóa nhiều kết hợp ba trường hợp → đếm đúng; thiếu `profiles.manage` → từ chối.
- **ranh giới:** test import-linter hoặc test đọc mã nguồn: `app/modules/gmail_accounts` không import `app.modules.profiles`.
- **browser:** tắt ô "Tạo profile" khóa các ô proxy; mục "Thông tin khác" thu gọn, có lỗi trong đó thì tự mở; bộ chọn proxy chọn
  được và tìm được.
- **e2e trên bench** (sau khi mọi task xong, theo quy tắc một bench): thêm Gmail `e2e-<mã>@example.com` với "Tự chọn proxy" → bảng
  Gmail hiện profile và proxy; trang Profile có profile cùng tên; **chat có Muse trên bench:** Gmail đó có trong bộ chọn Gmail Muse
  với trạng thái "chưa có cookie" (e2e **không chọn** nó, vì chọn là bắt đầu đăng nhập muse.ai bằng email giả); xóa Gmail → profile
  cũng mất. Mật khẩu admin theo ghi chú `SC_E2E_ADMIN_PASSWORD` của bench.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - kiểm quyền ở server cho mọi route và mọi ô mới (`gmail.manage` + `profiles.manage`; `profiles.view` để thấy cột Profile;
    `proxies.manage` để dán proxy mới); ẩn nút chỉ để giao diện gọn
  - tạo profile qua `create_profile`, thêm proxy qua hàm của `proxies.service`, không chép lại luật kiểm tra
  - giữ `gmail-accounts` không import `profiles`
  - chạy gate trước mỗi commit
- **Hỏi trước:**
  - thêm bảng hay cột (ví dụ cờ "profile tự tạo")
  - đổi luật đủ điều kiện của `muse-login` hay bộ chọn Gmail trong chat
  - tự đổi proxy cho profile đã có khi proxy chết
  - thêm cột proxy vào dòng nhập `email|mật khẩu`
  - đổi D5 (profile nhiều Gmail vẫn tạo tay được)
- **Không bao giờ:**
  - tự gắn proxy "Lỗi" hay "Chưa kiểm tra"
  - tự mở trình duyệt hay đăng nhập khi thêm Gmail (D7)
  - xóa một profile còn giữ Gmail khác
  - ghi email, mật khẩu proxy, URL proxy ra log
  - push `main`; nhánh này lên PR riêng từ nhánh của nó vào `origin/main`

## Success Criteria

1. Ở `/gmail`, chỉ gõ email + mật khẩu rồi "Thêm tài khoản" (để nguyên mặc định) → có profile tên `a@gmail.com` giữ đúng Gmail
   đó, gắn proxy "Sống" đang ít profile dùng nhất; không phải mở `/profiles` hay `/proxies`.
2. Dán `host:port:user:pass` vào "Hoặc dán proxy mới" → profile dùng đúng proxy đó và kho proxy có thêm đúng một dòng (dán lại
   proxy đã có thì không thêm dòng).
3. Kho không có proxy sống → Gmail và profile vẫn được tạo, thông báo nói rõ là chưa có proxy và cách sửa; sau khi có proxy sống,
   bấm "Gắn proxy" ở dòng Gmail là xong.
4. Gmail người dùng đã thêm trước đây mà chưa có profile: bấm "Tạo profile" ở dòng của nó (hoặc chọn nhiều rồi "Tạo profile đã
   chọn") → có profile + proxy.
5. Dán 20 dòng `email|mật khẩu` với ô tự tạo bật, kho có 5 proxy sống chưa ai dùng → 20 profile, mỗi proxy gắn cho 4 profile.
6. Xóa Gmail có profile riêng → hỏi xác nhận có tên profile → cả hai mất; Gmail thuộc profile chung vẫn bị từ chối như cũ.
7. Trên bench (đã có Muse): Gmail vừa thêm theo mục 1 hiện ngay trong bộ chọn "Gmail Muse" của chat. Người dùng soát bằng Gmail
   thật mà không cần vào trang Profile.
8. Gate xanh, coverage ≥ 80%; bộ test trên image Linux xanh; e2e xanh trên bench.

## Open Questions

**Đã chốt** ngày 2026-12-25: người dùng duyệt spec, cả bảy câu theo đề xuất. Nội dung giữ lại bên dưới để tra.

1. **"Nếu có proxy thì dùng"** nghĩa là gì? Đề xuất: lúc thêm Gmail, bạn **chọn một proxy trong kho hoặc dán một proxy mới**; dán
   proxy mới thì hệ thống thêm nó vào kho rồi gắn. Hay chỉ cần một trong hai cách?
2. **Hết proxy chưa ai dùng** thì làm gì? Đề xuất: **dùng chung** proxy sống đang ít profile dùng nhất (D15 cho phép dùng chung).
   Cách khác: để profile không proxy và báo, để mỗi Gmail luôn có IP riêng.
3. **Nhập danh sách** `email|mật khẩu` có tự tạo profile và tự gắn proxy cho từng dòng không? Đề xuất: **có**, chia đều proxy
   sống; **không** thêm cột proxy vào dòng, vì mật khẩu được phép chứa các dấu ngăn.
4. **Xóa Gmail** có profile riêng thì **xóa luôn profile** (thư mục dữ liệu và cookie Muse của nó) sau một hộp xác nhận ghi tên
   profile? Đề xuất: **có**. Nếu không, xóa Gmail vẫn phải sang trang Profile trước như hiện nay.
5. **Bỏ qua proxy ở Việt Nam** khi tự chọn (Muse chặn IP Việt Nam)? Đề xuất: **có**. Proxy VN vẫn chọn tay hoặc dán tay được.
6. **Kiểm tra proxy ngay khi tự chọn** cho một Gmail (thêm tối đa vài giây mỗi lần thêm; lỗi thì thử proxy kế, tối đa 3)?
   Đề xuất: **có** cho thêm từng Gmail, **không** cho nhập danh sách (dùng trạng thái đã lưu). Cách khác: không kiểm, trình
   duyệt vẫn kiểm proxy trước khi mở (D19).
7. **Thu gọn các ô phụ** của form thêm (email/SĐT khôi phục, 2FA, mã dự phòng, trạng thái, ghi chú) vào mục "Thông tin khác"
   để form chỉ còn Email, Mật khẩu, Proxy? Đề xuất: **có**; form sửa giữ nguyên.

## Để sau (không làm ở đợt này)

- Tự đổi proxy cho profile khi proxy đang gắn chết (hiện chỉ có nút "Gắn proxy" cho profile chưa có proxy).
- Thêm Gmail ngay từ bộ chọn Gmail Muse trong chat (cần code Muse có trên `origin/main` trước).
