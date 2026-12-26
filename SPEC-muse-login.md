# Spec: muse-login — đăng nhập, đăng xuất, reset agent muse.ai của từng Gmail

Module id: `muse-login` (xem `CAPABILITY-MAP.md`, D32). Phụ thuộc: `gmail-accounts`, `profiles`, `proxies`,
`browser-runtime`, `xpaths`.
Trạng thái: **đã duyệt** 2026-12-25. Cập nhật cùng ngày theo yêu cầu của người dùng (làm cùng "Select gmail per chat"):
gắn `_start_login` vào việc mở profile để đăng nhập và lấy cookie, thêm dịch vụ đăng xuất và dịch vụ reset agent. Người dùng
trả lời 4 câu hỏi mở cùng ngày (xem cuối spec). Plan: `tasks/muse-login-plan.md`.

Chuỗi chữa từng loại lỗi (reset → đăng xuất → xóa cookie → đăng nhập lại, mỗi loại lỗi một tên): xem `SPEC-muse-recovery.md`.

Quy ước chung theo `SPEC-core.md`; cách viết module dùng trình duyệt theo `docs/browser-modules.md`. Spec này chỉ ghi phần riêng
của `muse-login`.

## Objective

Bước 2 và 3 trong lưu đồ của người dùng. Mỗi Gmail dùng cho Muse phải có một cookie muse.ai còn sống. Cookie lấy bằng cách đăng
nhập trên chính profile Camoucat của Gmail đó (đi qua proxy của profile), rồi xuất ra và lưu mã hóa. Module gửi (`muse-bridge`)
chỉ cần gọi một hàm là có cookie. Cookie hết hạn và mốc hết lượt cũng ghi ở module này, để mọi nơi thấy cùng một trạng thái.

Ba việc trên trình duyệt của profile, mọi phần tử theo mã XPath trong kho:

| Việc | Khi nào chạy | Kết quả |
|---|---|---|
| Đăng nhập và lấy cookie | `ensure_cookies` (bridge gọi khi gửi); `start_login` (bridge gọi khi chọn Gmail cho hội thoại); tự chạy sau khi người dùng mở profile bằng tay (`_start_login`) | cookie lưu mã hóa, trạng thái `live` |
| Đăng xuất | hàm `logout`; Gmail đang đăng nhập. v1 chưa nơi nào gọi; sau này luồng tự động gọi khi bắt được trạng thái lỗi | Muse đăng xuất, cookie đã lưu bị xóa, trạng thái `none` |
| Reset agent | hàm `reset_agent`; Gmail đang đăng nhập. Như đăng xuất: luồng tự động gọi sau | agent Muse được đặt lại (Muse xóa dữ liệu của agent, không hoàn tác được); cookie giữ nguyên |

Module tiếp quản code người dùng đã viết:

- `app/modules/login/service.py`: các bước điền email, bấm "Dùng mật khẩu", điền mật khẩu, theo mã XPath;
- `_start_login` trong `app/modules/browser_runtime/service.py` (đang bị comment).

**Ngoài phạm vi:**

- 2FA, checkpoint, mã OTP gửi qua email khi đăng nhập (lỗi khác, để sau);
- trang riêng xem trạng thái Muse; xem hoặc tải cookie trên giao diện;
- xóa dữ liệu trình duyệt của profile;
- nút bấm cho đăng xuất và reset (người dùng chốt 2026-12-25: chỉ có hàm);
- gắn đăng xuất và reset vào luồng tự động: lỗi nào gọi việc nào do người dùng chỉ định sau, cùng phần xử lý lỗi của
  `muse-bridge`.

### Giả định

1. **Gmail dùng được cho Muse** khi đủ bốn điều kiện (áp dụng cho cả ba việc):
   - trạng thái "Chưa dùng" (`new`) hoặc "Đang dùng" (`active`), theo câu trả lời của người dùng ngày 2026-12-25. "Cần xác
     minh" và "Bị khóa" thì không. `active_gmails_of_profile` hiện có (chỉ lấy `active`) đổi theo luật này. Muse không tự đổi
     trạng thái của Gmail;
   - thuộc một profile;
   - profile đó chỉ có Gmail này (một trình duyệt chỉ giữ một phiên Meta);
   - profile có proxy (dùng chung với profile khác được, D15).

   Thiếu điều kiện nào thì báo đúng điều kiện đó, ví dụ "Profile P3 có 2 Gmail; Muse cần mỗi profile 1 Gmail" hoặc "Profile P3
   chưa có proxy: Muse chặn IP Việt Nam".
2. **Đăng nhập** chạy trên trình duyệt của profile (cookie đã lưu của Gmail được thử trước khi điền mật khẩu, xem
   `SPEC-amend-login-cookie-first.md`; sau đó, một lần duy nhất, cookie dán kèm lúc nhập Gmail, xem `SPEC-amend-d38.md`
   mục 5):
   - mở profile nếu chưa chạy (`open_profile` với `actor=None`, rồi `wait_running`);
   - vào `https://muse.ai/`, hỏi `GET /api/session?vm_state=live` (cách TOOL-MUSE kiểm phiên) bằng `fetch` chạy **trong tab**
     (`page.evaluate`), để request đi qua proxy của trình duyệt và mang cookie của nó. Không dùng `context.request`: request đó do
     Playwright gửi từ phía nó, có thể không qua proxy của profile và lộ IP máy (D8, D19). 200 là đã đăng nhập, bỏ qua bước điền;
   - 401 thì nạp cookie đã lưu của Gmail (nếu có) và hỏi lại; vẫn 401 thì chạy các bước của code hiện có, cho **đúng Gmail được yêu cầu** (bỏ `random.choice`);
   - sau khi điền, chờ tối đa 60 giây cho `/api/session` trả 200. Thấy thông báo lỗi (mã `login.error_login`) thì dừng và báo
     chữ của thông báo. Hết 60 giây mà vẫn 401 thì báo "Đăng nhập Muse chưa xong sau 60 giây".
   - (D40) Câu hết giờ đó, và câu "Không thấy <mã> sau N giây" của các bước điền, kèm chỗ tab đang dừng:
     "… (tab ở <host><đường dẫn> · «<tiêu đề>»)". Chỉ host và đường dẫn: query và fragment có thể chứa token. Tiêu đề cắt ở
     60 ký tự. Không đọc được tab thì không kèm gì. Không chụp ảnh, vì ảnh trang đăng nhập có thể lộ email.
   - (D41) `/api/session` trả 200 với `"unavailable"` kéo dài `timing.held` mà tab không bị chuyển sang `auth.meta.com` là
     **Meta giữ tài khoản**: `Checkpoint("unavailable")`, Gmail sang "Cần xác minh". Áp dụng ở trình duyệt có sẵn phiên, ở lần
     thử cookie đã lưu hoặc cookie dán vào (không chạy tiếp các bước mật khẩu) và sau khi điền mật khẩu. Trước D41 đây là lỗi
     thường "thử lại sau", và Gmail vẫn "Đang dùng".
3. **Xuất cookie:**
   - lấy `context.cookies()`, chỉ giữ cookie của `muse.ai`, `meta.com`, `facebook.com` (cùng luật với `parse_cookies` của
     TOOL-MUSE);
   - phải có cookie `hatch_sess`, không có thì coi là đăng nhập lỗi;
   - lưu dạng JSON, mã hóa bằng `SC_ENCRYPTION_KEY` như mật khẩu Gmail.
4. **Profile do module mở thì đóng lại khi xong việc** (cả ba việc, kể cả khi lỗi), để không có hai trình duyệt cùng dùng một
   phiên. Profile người dùng đang mở thì để nguyên.
5. **Mỗi Gmail một việc một lúc.** Đăng nhập, đăng xuất và reset dùng chung một khóa theo Gmail. Lời gọi đăng nhập thứ hai chờ
   lần đầu xong rồi dùng kết quả của lần đó; đăng xuất và reset chờ tới lượt rồi chạy.
6. **`_start_login` (mục 1 của yêu cầu):**
   - `open_profile` gọi `_start_login` khi lệnh mở được nhận **và** có người mở (`actor` có giá trị: nút Mở, "Mở đã chọn").
     Module tự mở profile (`actor=None`: đăng nhập, đăng xuất, reset) thì không gọi. Nếu gọi, việc đăng xuất sẽ kéo theo một lần
     đăng nhập tự động, và lần đó đăng nhập lại ngay sau khi đăng xuất xong;
   - `_start_login` giữ tên, chỗ (`browser_runtime/service.py`) và luồng riêng như code hiện có, nhưng không import `muse_login`
     nữa: `muse_login` đăng ký hàm của nó qua `browser.register_after_open(hook)`, cùng kiểu `register_close_note` đã có. Nhờ vậy
     `browser-runtime` không phụ thuộc ngược vào module làm sau nó;
   - hook của `muse_login` (`run_after_open`): tìm Gmail Muse của profile. Không đủ điều kiện ở giả định 1 thì ghi log rồi thôi,
     như code hiện nay. Đủ điều kiện thì chờ "Đang chạy", hỏi `/api/session` trên chính trình duyệt đó: 200 thì xuất và lưu cookie
     mới (kể cả khi đang `live`, để cookie luôn mới nhất); 401 thì đăng nhập như giả định 2 rồi lưu;
   - không bao giờ raise; lỗi không làm hỏng việc mở, profile vẫn "Đang chạy". Log chỉ có mã profile và lý do, không có email,
     mật khẩu hay cookie.
7. **Điều kiện "đã đăng nhập" của đăng xuất và reset:**
   - kiểm trên trình duyệt, ngay trước khi bấm: `/api/session` trả 200 là đã đăng nhập. Không dựa vào trạng thái trong database,
     vì người dùng có thể đã đăng nhập hay đăng xuất bằng tay trên trình duyệt;
   - khác 200 thì báo `NotLoggedIn("a@gmail.com chưa đăng nhập Muse trên profile P1")` và không bấm gì. Nếu database đang ghi
     `live` thì chuyển sang `expired`, vì cookie đã lưu không dùng được nữa;
   - module không tự đăng nhập để rồi đăng xuất hay reset.
8. **Đăng xuất (mục 2 của yêu cầu):**
   1. mở một tab mới và vào `https://muse.ai/`. Dùng tab mới để không làm hỏng tab người dùng đang dùng; tab được đóng khi xong,
      kể cả khi lỗi;
   2. kiểm điều kiện ở giả định 7;
   3. bấm `settings.settings` (nút ≡ ở dock, chỉ mở một menu nhỏ), rồi chờ `settings.menu_settings` (mục "Settings" của menu)
      hiện và bấm, để mở hộp Settings. Bước thứ hai thêm ngày 2026-12-25 sau khi soát trên bench, người dùng duyệt;
   4. chờ `logout.logout` hiện rồi bấm;
   5. kiểm: chờ tối đa 15 giây cho `/api/session` thôi trả 200. Vẫn 200 thì báo `ActionFailed("Đã bấm Log out nhưng Muse vẫn
      đăng nhập sau 15 giây")`;
   6. xong: xóa cookie đã lưu, `cookies_at` để trống, trạng thái `none`. Lần lấy cookie sau sẽ đăng nhập lại (bước 3 của lưu
      đồ); mở profile bằng tay cũng đăng nhập lại (giả định 6).
9. **Reset agent (mục 3 của yêu cầu):**
   1. tab mới và kiểm điều kiện, như bước 1–2 của đăng xuất;
   2. mở hộp Settings như bước 3 của đăng xuất (`settings.settings` rồi `settings.menu_settings`);
   3. chờ `settings.data_controls` hiện rồi bấm;
   4. chờ `settings.reset_muse` hiện (lấy phần tử khớp đầu tiên), đọc dòng đầu của chữ bên trong (phần tử có thể kèm dòng mô tả)
      và bỏ khoảng trắng hai đầu. Cắt chữ "Reset"
      ở đầu rồi bỏ khoảng trắng, ra tên agent: "Reset Muse" → "Muse". Chữ không bắt đầu bằng "Reset", hoặc cắt xong không còn gì,
      thì báo `ActionFailed('Không đọc được tên agent từ "…"')` và không bấm;
   5. bấm `settings.reset_muse`;
   6. chờ `settings.input_agent_name` hiện, điền tên agent vừa cắt;
   7. chờ `settings.button_reset` hết bị khóa (tối đa 10 giây) rồi bấm. Lấy phần tử khớp **cuối cùng**, vì hộp xác nhận mở sau;
      lúc soát trên bench, giá trị của mã này được thu hẹp về hộp xác nhận (câu 3, duyệt 2026-12-25). Vẫn khóa
      thì báo `ActionFailed('Nút Reset vẫn bị khóa sau 10 giây; tên agent "Muse" có thể không khớp')`;
   8. kiểm: chờ tối đa 15 giây cho `settings.input_agent_name` biến mất (hộp xác nhận đã đóng). Chưa đóng thì báo
      `ActionFailed("Đã bấm Reset nhưng hộp xác nhận chưa đóng sau 15 giây")`;
   9. xong: trả tên agent. Không đổi cookie hay trạng thái trong database.
10. **Chờ phần tử:** mỗi bước chờ tối đa 10 giây (code hiện có dùng 5 giây; bảng Settings có hiệu ứng mở). Không thấy thì lỗi nêu
    **mã** XPath, không nêu giá trị, ví dụ "Không thấy settings.data_controls sau 10 giây", để admin sửa giá trị trong kho mà
    không phải sửa code. Mã chưa có trong kho thì báo `XPathNotFound` với đủ danh sách mã thiếu, trước khi mở trình duyệt. Bảy
    mã trên bench (soát ngày 2026-12-25; `settings.menu_settings` tạo lúc soát):

    | Mã | Giá trị trên bench |
    |---|---|
    | `settings.settings` | `//button[@aria-label="Settings"]` (nút ≡ ở dock, `data-testid="hatch-dock-more"`) |
    | `settings.menu_settings` | `//*[@role="menuitem"][@data-pel-click="settings_nav_click"]` |
    | `logout.logout` | `//button//*[text() = "Log out"]` |
    | `settings.data_controls` | `//button//*[text() = "Data controls"]` |
    | `settings.reset_muse` | `//*[starts-with(text(), "Reset")]` |
    | `settings.input_agent_name` | `//input[@placeholder="Agent name"]` |
    | `settings.button_reset` | `//button[.//*[starts-with(normalize-space(text()), "Reset")]]` |
11. **Trạng thái Muse của một Gmail:**

    | Mã | Hiện | Khi nào |
    |---|---|---|
    | `none` | Chưa có cookie | mặc định; sau khi đăng xuất |
    | `live` | Cookie sống (xuất lúc 25/12 14:30) | đăng nhập và xuất cookie xong |
    | `expired` | Cookie hết hạn | `muse-bridge` báo Muse đã đăng xuất; đăng xuất hoặc reset thấy trình duyệt chưa đăng nhập |
    | `login_failed` | Đăng nhập lỗi: <lý do> | bước 2 hoặc 3 lỗi |

    **Hết lượt** là mốc riêng, độc lập với trạng thái cookie: `blocked_until`, loại (`week` = hết lượt tuần, `time` = hết lượt
    theo thời gian) và câu Muse báo. Quá mốc thì tự hết, không cần ai gỡ. Reset agent không gỡ mốc hết lượt.

    Lấy cookie khi trạng thái là `none`, `expired` hoặc `login_failed` thì đăng nhập lại (bước 3 của lưu đồ). v1 chưa có thời
    gian chờ hay giới hạn số lần đăng nhập lại.
12. Không đổi màn hình Gmail, profile, proxy (bước 1 của lưu đồ). Trạng thái Muse hiện ở bộ chọn Gmail trong chat
    (`muse-bridge`).
13. Mật khẩu muse.ai là mật khẩu Gmail đã lưu, như code hiện có.
14. **Đăng nhập chạy nền** (câu 4, duyệt 2026-12-25): `start_login(app, gmail_id)` chạy `ensure_cookies` ở luồng riêng rồi trả
    ngay. Bridge gọi hàm này khi người dùng chọn cho hội thoại một Gmail chưa có cookie sống, để lần gửi đầu nhanh hơn và lỗi
    đăng nhập hiện sớm ở bộ chọn. Gmail đó đang có một lần đăng nhập thì không chạy thêm. `login_running(gmail_id)` cho bộ chọn
    biết để hiện "Đang đăng nhập…". Lỗi ghi vào trạng thái (`login_failed`), không raise ra ngoài.

## Sửa đổi D37 (2026-12-26): Meta giữ tài khoản ở bước xác minh

Chi tiết ở `SPEC-amend-d37.md`.

- **Đăng nhập chỉ tính là xong** khi `/api/session` trả 200, nội dung JSON có `status` khác `"unavailable"`, và tab không nằm ở
  `auth.meta.com`. Meta trả 200 cả khi đang giữ tài khoản.
- **Nhận ra bị giữ** (`actions.held_reason`):
  - tab ở `auth.meta.com/checkpoints/…` ("Confirm you're human") → `Checkpoint("checkpoint")` ngay;
  - tab ở trang khác của `auth.meta.com` (mã gửi về email, chọn tài khoản) quá `Timing.held` (20 giây) sau mật khẩu →
    `Checkpoint("code")`;
  - trình duyệt đã ở `auth.meta.com` ngay khi mở muse.ai → `Checkpoint`, không điền lại form (điền lại chỉ làm Meta gửi thêm
    mã).
- **`Checkpoint` là lớp con của `LoginFailed`**: chỗ nào bắt `LoginFailed` vẫn chạy như cũ.
- **`mark_checkpoint(db, gmail_id, lý do)`**:
  - đổi Gmail sang "Cần xác minh" (`verify`) qua `gmail_accounts.service.flag_verify`, chỉ khi Gmail đang "Chưa dùng" hoặc "Đang
    dùng";
  - đặt trạng thái Muse là `login_failed` kèm lý do;
  - log mã Gmail, không log email.

  `ensure_cookies`, hook sau khi mở và `muse-bridge` đều gọi hàm này.
- **Mở trình duyệt của Gmail "Cần xác minh"**: hook sau khi mở chỉ đưa tab tới `https://muse.ai/`, không điền gì, để người dùng
  thấy ngay bước xác minh. Xử lý xong thì người dùng đổi Gmail về "Đang dùng"; lần chọn kế tiếp đăng nhập lại và lấy cookie mới.

## Hợp đồng cho module khác

```python
from app.modules.muse_login.service import (
    ActionFailed,
    LoginFailed,
    MuseAccount,
    NotEligible,
    NotLoggedIn,
    eligible_accounts,
    ensure_cookies,
    login_running,
    logout,
    mark_expired,
    muse_account,
    reset_agent,
    set_blocked,
    start_login,
)

accounts = eligible_accounts(db, cipher)        # mọi Gmail đủ điều kiện kèm trạng thái, xếp theo email
account = muse_account(db, cipher, gmail_id)    # NotEligible(lý do) khi thiếu điều kiện
# cipher (app.state.cipher) để dựng proxy_url.
# MuseAccount(gmail_id, email, profile_id, profile_name, proxy_url, state, state_label, cookies_at,
#             blocked_until, block_kind, block_message)
# proxy_url: "socks5://user:pass@host:port" (proxies.service.proxy_url), chỉ để gửi cho TOOL-MUSE, không ghi log.

cookies = ensure_cookies(app, gmail_id, on_stage=None)
# Chặn luồng gọi: chỉ gọi từ luồng nền. Cookie "live" → trả ngay. Còn lại → đăng nhập, xuất, lưu, trả.
# list[dict] đúng dạng context.cookies() của Playwright. on_stage(text) nhận "Đang đăng nhập Muse bằng a@gmail.com".
# Lỗi: NotEligible, LoginFailed(lý do), LaunchError của browser-runtime. Không kiểm mốc hết lượt (người gọi tự kiểm).

started = start_login(app, gmail_id)   # -> bool: False khi Gmail đó đang đăng nhập. Không chặn, không raise.
busy = login_running(gmail_id)         # -> bool

logout(app, gmail_id, on_stage=None) -> None
# Chặn luồng gọi. on_stage nhận "Đang đăng xuất Muse của a@gmail.com".
# Lỗi: NotEligible, NotLoggedIn, ActionFailed(lý do), LaunchError.

agent = reset_agent(app, gmail_id, on_stage=None)   # -> str, tên agent đã reset, ví dụ "Muse"
# Chặn luồng gọi. on_stage nhận "Đang reset agent Muse của a@gmail.com".
# Lỗi: NotEligible, NotLoggedIn, ActionFailed(lý do), LaunchError.

mark_expired(db, gmail_id, reason)                # trạng thái → "expired"
set_blocked(db, gmail_id, until, kind, message)   # kind: "week" | "time"; until là giờ UTC
```

`logout` và `reset_agent` không cần quyền và không có hộp xác nhận: người dùng chốt ngày 2026-12-25 rằng hai việc này thuộc quy
trình tự động. Người gọi không gọi khi Gmail đang có việc tạo video chưa xong (bridge biết điều này, `muse-login` không biết).

## Dữ liệu (migration `0012_muse_login`)

Bảng `muse_accounts`:

| Cột | Ghi chú |
|---|---|
| `gmail_account_id` | Khóa chính, khóa ngoại tới `gmail_accounts`, `CASCADE` (xóa Gmail thì xóa theo) |
| `cookies` | JSON đã mã hóa; trống khi chưa có hoặc sau khi đăng xuất |
| `cookies_at` | Lúc xuất cookie, giờ UTC |
| `state` | `none` / `live` / `expired` / `login_failed` |
| `state_message` | Lý do của `expired` hoặc `login_failed`, tối đa 500 ký tự |
| `blocked_until` | Giờ UTC; trống là không bị chặn |
| `block_kind` | `week` / `time` |
| `block_message` | Câu Muse báo, tối đa 600 ký tự |
| `updated_at` | Giờ UTC |

Gmail chưa có dòng nào được coi là `none`. Đăng xuất và reset không thêm cột.

## Quyền

Không có quyền riêng vì module không có màn hình. Đăng xuất và reset không cần quyền (người dùng chốt 2026-12-25: thuộc quy
trình tự động). Bộ chọn Gmail của `muse-bridge` vẫn kiểm `muse.use` như spec của nó.

## Tech Stack bổ sung

Không thêm thư viện. Playwright async của Camoucat (đã có) cho `page.evaluate` (fetch trong tab), `context.cookies()`, `locator.wait_for`,
`inner_text`, `is_enabled`.

## Commands

Theo `SPEC-core.md`. Thêm một lệnh dev để soát trên bench, vì đăng xuất và reset không có nút (cùng kiểu `app.tools.chat_demo`):

```
docker compose exec app python -m app.tools.muse login  --email a@gmail.com   # ensure_cookies, in trạng thái
docker compose exec app python -m app.tools.muse logout --email a@gmail.com
docker compose exec app python -m app.tools.muse reset  --email a@gmail.com   # in tên agent đã reset
```

Lệnh chạy trong tiến trình riêng với runtime riêng: profile của Gmail phải đang tắt trên trang profile (cùng thư mục dữ liệu thì
Camoucat không mở được và lệnh báo lỗi mở). Lệnh in từng bước (`on_stage`) và lỗi, không in cookie hay mật khẩu.

## Project Structure

```
app/modules/muse_login/            → git mv từ app/modules/login/ (giữ lịch sử code người dùng)
  __init__.py                      → register(app): nạp model, đăng ký run_after_open qua browser.register_after_open
  models.py                        → MuseAccountRow (bảng muse_accounts)
  eligibility.py                   → luật của giả định 1 (logic thuần)
  cookies.py                       → lọc miền, kiểm hatch_sess, mã hóa/giải mã (logic thuần)
  actions.py                       → các action Playwright: đăng nhập (các bước hiện có), đăng xuất, reset; kiểm /api/session;
                                     agent_name_from (logic thuần)
  service.py                       → ensure_cookies, start_login, login_running, logout, reset_agent, eligible_accounts,
                                     muse_account, mark_expired, set_blocked, run_after_open; khóa theo Gmail; mở/đóng profile
app/modules/__init__.py            → thêm muse_login vào MODULES, sau browser_runtime
app/modules/browser_runtime/service.py → register_after_open; open_profile gọi _start_login khi có actor; _start_login chạy
                                     các hook đã đăng ký trong luồng riêng
app/tools/muse.py                  → lệnh dev login / logout / reset (mục Commands)
migrations/versions/0012_muse_login.py
tests/support/muse_browser.py      → trang muse.ai giả cắm qua FakeLauncher(context_factory=...): /api/session theo kịch bản,
                                     cookies(), chữ, ẩn/hiện và khóa của phần tử theo selector; không sửa FakeContext dùng chung
tests/unit/muse_login/, tests/integration/muse_login/
```

Các mã XPath dùng lại, đã có trong kho: `input.input`, `login.button_continue`, `login.use_password`, `input.password`,
`login.password_confirm`, `login.error_login`, và sáu mã ở giả định 10.

## Code Style

Theo bốn quy tắc của `docs/browser-modules.md`: đọc database và XPath trước, rồi mới chờ trình duyệt, trong `action` chỉ có
`await`. Ba việc chung một khuôn ở `service.py`:

```python
def reset_agent(app: FastAPI, gmail_id: int, on_stage: StageFn | None = None) -> str:
    with _gmail_lock(gmail_id):  # chung khóa với đăng nhập và đăng xuất
        with app.state.sessionmaker() as db:
            account = muse_account(db, app.state.cipher, gmail_id)  # NotEligible
            xpaths = get_xpaths(db, RESET_CODES)  # XPathNotFound liệt kê đủ mã thiếu
        _stage(on_stage, f"Đang reset agent Muse của {account.email}")
        with _profile_open(app, account.profile_id):  # mở nếu chưa chạy, tự mở thì tự đóng
            action = partial(actions.reset, xpaths, account, MUSE_URL)
            runtime = browser.runtime_of(app)
            return runtime.submit_on(account.profile_id, action, timeout=90).result()
```

Còn `actions.py` chỉ có `await`, và mỗi bước đọc giống quy trình người dùng viết:

```python
async def reset(xpaths: dict[str, str], account: MuseAccount, base_url: str, context: Any) -> str:
    page = await context.new_page()
    try:
        await page.goto(base_url)
        await require_session(page, account)  # fetch /api/session trong tab; NotLoggedIn
        await open_settings(page, xpaths)  # settings.settings, then settings.menu_settings
        await (await visible(page, xpaths, "settings.data_controls")).click()
        row = await visible(page, xpaths, "settings.reset_muse")
        name = agent_name_from(await row.inner_text())  # "Reset Muse" → "Muse"; ActionFailed
        await row.click()
        await (await visible(page, xpaths, "settings.input_agent_name")).fill(name)
        await click_when_enabled(page, xpaths, "settings.button_reset", pick="last")
        await gone(page, xpaths, "settings.input_agent_name", timeout=15)
        return name
    finally:
        await page.close()
```

## Testing Strategy

- **Unit:**
  - `eligibility`: "Chưa dùng" và "Đang dùng" được; "Cần xác minh" và "Bị khóa" không; không thuộc profile; profile có 2
    Gmail; profile chưa có proxy; hai profile dùng chung một proxy vẫn đủ điều kiện
  - `cookies`: chỉ giữ ba miền; thiếu `hatch_sess` thì lỗi; mã hóa rồi giải mã ra đúng danh sách; dạng xuất có đủ các trường
    `parse_cookies` của TOOL-MUSE đọc (`name`, `value`, `domain`, `path`, `expires`, `httpOnly`, `secure`, `sameSite`)
  - `agent_name_from`: "Reset Muse" → "Muse"; "  Reset  Jelly Bean " → "Jelly Bean"; "Reset" → lỗi; "Delete Muse" → lỗi;
    "reset Muse" (chữ thường) → lỗi
  - nhãn trạng thái; mốc hết lượt đã qua thì không còn bị chặn
- **Integration**, với `FakeLauncher` cắm trang muse.ai giả (`tests/support/muse_browser.py`: `cookies()`, `evaluate` trả mã
  `/api/session` theo kịch bản, chữ và trạng thái khóa của phần tử):
  - đăng nhập:
    - `/api/session` trả 200 ngay: không điền gì, cookie được lưu, trạng thái `live`, cột `cookies` trong database khác chữ gốc
    - 401 rồi 200: điền đúng email và mật khẩu của Gmail được yêu cầu, theo đúng thứ tự mã XPath
    - thấy `login.error_login`: `LoginFailed` mang chữ của thông báo, trạng thái `login_failed`
    - cookie không có `hatch_sess`: `LoginFailed`
    - hai lời gọi cùng lúc cho một Gmail: chỉ một lần đăng nhập
    - `live` → trả ngay, không mở trình duyệt; `mark_expired` → lần sau đăng nhập lại
    - `start_login` trả ngay; `login_running` đúng khi đang chạy; gọi lần hai khi đang chạy trả False; lỗi thành `login_failed`
  - `_start_login`:
    - mở profile bằng nút Mở (có `actor`): cookie được làm mới; đăng nhập lỗi thì profile vẫn "Đang chạy"
    - module tự mở (`actor=None`): hook không chạy
    - profile không đủ điều kiện: hook ghi log, không mở tab nào
  - đăng xuất:
    - đã đăng nhập: bấm đúng thứ tự `settings.settings` → `settings.menu_settings` → `logout.logout`; cookie trong database bị xóa, trạng thái `none`; tab
      của module được đóng
    - `/api/session` không trả 200: `NotLoggedIn`, không bấm gì; database đang `live` thì thành `expired`
    - không thấy `logout.logout`: `ActionFailed` nêu mã, không nêu giá trị XPath
    - bấm xong mà `/api/session` vẫn 200 sau 15 giây: `ActionFailed`, cookie vẫn còn
  - reset:
    - đã đăng nhập, chữ "Reset Muse": bấm `settings.settings` → `settings.menu_settings` → `settings.data_controls` → `settings.reset_muse`, điền "Muse" vào
      `settings.input_agent_name`, bấm phần tử cuối của `settings.button_reset`; trả "Muse"; cookie và trạng thái không đổi
    - chữ không bắt đầu bằng "Reset": `ActionFailed`, không bấm `settings.reset_muse`
    - nút Reset bị khóa quá 10 giây: `ActionFailed`, không bấm
    - nút hết khóa sau 2 lần kiểm: vẫn bấm được
  - chung:
    - đăng xuất trong khi đang đăng nhập cùng Gmail: đăng xuất chờ đăng nhập xong rồi mới chạy
    - profile do module mở thì được đóng, kể cả khi lỗi; profile đang chạy từ trước thì vẫn chạy
    - thiếu mã XPath: `XPathNotFound` liệt kê đủ mã, trình duyệt không được mở
    - không có cookie hay mật khẩu nào trong log (`caplog`)
- **Linux** (container tạm, Camoucat thật, server tạm trên `127.0.0.1` như `tests/linux/test_browser_runtime.py`): một trang
  giả có ≡ → menu Settings → Log out và ≡ → menu Settings → Data controls → "Reset Muse" → hộp xác nhận (ô tên, nút Reset khóa tới khi tên khớp),
  cùng `/api/session` trả 200 hoặc 401. Kiểm các action với ngữ nghĩa thật của Playwright: `wait_for`, `is_enabled`, phần tử
  cuối khi nhiều phần tử khớp, `inner_text`, `fetch` trong tab. Địa chỉ muse.ai là tham số của action (mặc định
  `https://muse.ai`) để test trỏ được về server tạm.
- **Trên bench, bằng tay:** một Gmail thật do người dùng chọn, profile có proxy Mỹ:
  - bấm Mở profile: sau "Đang chạy", trình duyệt tự đăng nhập và `muse_accounts` có cookie với `hatch_sess` (cũng là spike S2 của
    `muse-bridge`);
  - tắt profile, `app.tools.muse reset`: hộp xác nhận đóng, agent trên muse.ai được đặt lại, Gmail vẫn đăng nhập; soát luôn giá
    trị `settings.button_reset` và thu hẹp về hộp xác nhận (câu 3);
  - `app.tools.muse logout`: mở lại muse.ai thấy trang đăng nhập.
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho muse-login)

- **Luôn làm:**
  - mã hóa cookie trước khi lưu
  - không ghi cookie, mật khẩu hay chuỗi proxy ra log hoặc thông báo lỗi
  - đọc XPath và database trước khi gọi trình duyệt
  - mỗi Gmail một việc một lúc
  - kiểm `/api/session` trên trình duyệt ngay trước khi bấm đăng xuất hay reset
- **Hỏi trước:**
  - hiện, sao chép hoặc tải cookie trên giao diện
  - tự xử lý 2FA, OTP, checkpoint
  - nới luật "mỗi profile 1 Gmail" (D18 cho phép nhiều Gmail một profile; Muse cần một)
  - đăng xuất hay reset nhiều Gmail một lần
  - gắn đăng xuất hay reset vào một lỗi cụ thể của luồng tự động (người dùng chỉ định lỗi nào gọi việc nào)
- **Không bao giờ:**
  - đăng nhập, đăng xuất hay reset qua profile không có proxy (IP máy)
  - xóa dữ liệu trình duyệt của profile

## Success Criteria

1. Gmail A (profile P1 chỉ có A, proxy Mỹ) chưa từng đăng nhập: `ensure_cookies` mở P1, đăng nhập, xuất cookie, đóng P1. Bảng
   `muse_accounts` có cookie đã mã hóa, trong đó có `hatch_sess`; trạng thái `live`.
2. Gọi lần nữa: trả ngay, không mở trình duyệt.
3. Sau `mark_expired`: lần gọi kế đăng nhập lại và cập nhật `cookies_at`.
4. Mật khẩu sai: `LoginFailed` mang chữ lỗi của trang; trạng thái `login_failed` với đúng lý do đó.
5. Profile có 2 Gmail, hoặc profile chưa có proxy: `NotEligible` với đúng lý do, cho cả ba việc.
6. Bấm Mở P1 trên trang profile: sau khi "Đang chạy", cookie được làm mới; việc mở không bao giờ hỏng vì đăng nhập. Module tự mở
   P1 thì không có lần đăng nhập tự động nào chen vào.
7. A đang đăng nhập: `logout` bấm ≡, mục Settings của menu, rồi Log out; muse.ai về trang đăng nhập; cookie trong database bị xóa, trạng thái
   `none`. A chưa đăng nhập: `NotLoggedIn`, không bấm gì.
8. A đang đăng nhập, agent tên "Muse": `reset_agent` bấm ≡ → Settings → Data controls → "Reset Muse", điền "Muse", chờ nút Reset hết
   khóa rồi bấm, hộp xác nhận đóng; trả "Muse"; A vẫn đăng nhập, cookie không đổi.
9. Một mã XPath sai (không thấy phần tử): lỗi nêu đúng mã đó; P1 được đóng nếu module đã mở nó.
10. Gate xanh, coverage ≥ 80%.

## Open Questions

Không còn. Đã chốt ngày 2026-12-25:

1. Đăng xuất và reset: chỉ làm hàm; sau này gắn vào luồng tự động khi bắt được trạng thái lỗi. Không có nút.
2. Không cần quyền, vì hai việc này thuộc quy trình tự động.
3. `settings.button_reset`: code lấy phần tử khớp cuối cùng; giá trị trên bench được thu hẹp về hộp xác nhận lúc soát.
4. Chọn Gmail chưa có cookie sống cho hội thoại thì đăng nhập ngay, chạy nền (`start_login`, giả định 14). Lúc gửi vẫn gọi
   `ensure_cookies`, và hàm này trả ngay khi cookie đã sống.

- Đăng nhập bằng mật khẩu: người dùng đã chạy thử, `_start_login` đăng nhập được muse.ai theo đường "Dùng mật khẩu". Ghi chú
  "chỉ có OTP" trong `muse.py` của TOOL-MUSE (đo ngày 20/10) đã cũ. Bước S4 của spike coi như đạt; vẫn kiểm `hatch_sess` khi
  chạy spike S2.
- Gmail "Chưa dùng" và "Đang dùng" đều chọn được (giả định 1).
