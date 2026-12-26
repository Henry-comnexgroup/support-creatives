# Spec: sửa đổi D38 — nhập Gmail kèm mã và cookie Muse, đăng nhập Muse bằng cookie trước

Trạng thái: **đã duyệt** ngày 2026-12-26, cả 6 câu hỏi mở theo đề xuất ("duyệt làm tất cả các task"). Plan: `tasks/d38-plan.md`, `tasks/d38-todo.md`. Lần 2 thêm phần người dùng sửa: bảng danh sách bỏ cột "Email khôi
phục" và "2FA", thêm cột "Cookie" có nút sao chép. Nhánh `vu-diep/import-và-sử-dụng-cookie-mặc-định-của-gmail`, cắt từ
`origin/main` `ae12d32`.

Số D38 vì D36 là ảnh Muse, D37 là checkpoint Muse (nhánh `vu-diep/muse-checkpoint`). Module chạm tới: `gmail-accounts`
(`SPEC-gmail-accounts.md`) và `muse-login` (`SPEC-muse-login.md`). Spec này chỉ ghi phần thay đổi.

Yêu cầu của người dùng ngày 2026-12-26:

> Thực hiện sửa lại chức năng import gmail. Giờ đây khi import gmail sẽ có các thứ sau: gmail, mật khẩu, mã k xác định, cookie.

Người dùng trả lời 4 câu hỏi cùng ngày:

1. Cookie là **cookie phiên Muse/Meta** (facebook.com) bên bán đưa kèm. Nạp vào trình duyệt của profile là vào được muse.ai, không
   phải gõ mật khẩu.
2. Đăng nhập: **cookie trước, mật khẩu sau.** Trước khi đăng nhập Muse, nạp cookie đã nhập vào trình duyệt profile. Phiên sống thì
   xong, không gõ gì. Phiên chết thì gõ email và mật khẩu như hiện nay.
3. Dòng có dạng `email|mật khẩu|mã|cookie`, ngăn bằng `|`. Cookie là phần còn lại của dòng. Dòng cũ `email mật khẩu` (2 cột) vẫn
   đọc như trước.
4. Cột 3 ("mã không xác định"): **lưu nguyên văn, mã hóa như mật khẩu, chưa dùng.** Người có quyền xem bí mật xem được. Khi biết
   mã này là gì thì dùng sau.

Người dùng sửa spec cùng ngày, sau khi đọc bản nháp đầu:

> Bỏ Email khôi phục, 2FA. Thêm vào 1 cột là cookie và hiện 1 vài ký tự và có nút copy là được.

Nghĩa là ở bảng danh sách Gmail: bỏ hai cột "Email khôi phục" và "2FA", thêm cột "Cookie" hiện vài ký tự đầu kèm nút sao chép
(mục 4).

## Hiện trạng (đối chiếu code `origin/main` `ae12d32`)

| Phần | Hiện nay | Vấn đề với dòng 4 cột |
|---|---|---|
| Đọc dòng (`gmail_accounts/parsing.py`) | email, dấu ngăn đầu tiên, rồi mật khẩu là **phần còn lại của dòng** | Dòng `a@x.org\|p\|mã\|cookie` vào kho với mật khẩu `p\|mã\|cookie`, không báo lỗi |
| Bảng `gmail_accounts` | email, mật khẩu, email/số khôi phục, khóa 2FA, mã dự phòng, trạng thái, ghi chú | Không có chỗ cho mã lạ hay cookie |
| Email đã có trong kho | Bỏ qua cả dòng, đếm "Trùng" | Không thêm được cookie cho Gmail đã nhập trước đây |
| Đăng nhập Muse (`muse_login/actions.login`) | Vào muse.ai, hỏi `/api/session`: 200 thì xuất cookie; khác thì gõ email, "Tiếp tục", "Dùng mật khẩu", mật khẩu, chờ 200 | Luôn gõ mật khẩu ở lần đầu. Nghiên cứu ngày 2026-12-26 (`SPEC-antidetect-audit.md`) cho thấy chính lần đăng nhập đầu này làm Meta bắt checkpoint |

## Objective

Người dùng dán danh sách Gmail mua về, mỗi dòng `email|mật khẩu|mã|cookie`, và nhận được:

- Gmail mới vào kho như hôm nay (trạng thái mặc định "Đang dùng", profile riêng và proxy theo D34), kèm **mã** và **cookie** lưu mã
  hóa;
- lần đăng nhập Muse đầu tiên trên profile của Gmail đó **dùng cookie đi kèm**: cookie còn sống thì không gõ mật khẩu; cookie chết
  thì đăng nhập bằng mật khẩu như hôm nay;
- trên màn hình Gmail biết được cookie đi kèm đã được thử chưa, dùng được hay không.

Người dùng: người có quyền `gmail.manage` (nhập, sửa). Xem mã cần `gmail.reveal` như mật khẩu.

### 1. Đọc dòng nhập

- Dòng có **từ 3 dấu `|` trở lên** là dòng 4 cột: `email|mật khẩu|mã|cookie`. Cắt ở 3 dấu `|` đầu tiên; cookie là phần còn lại
  (có thể chứa `|`). Khoảng trắng hai đầu mỗi cột được bỏ.
- Dòng có ít hơn 3 dấu `|` đọc **đúng như hôm nay** (email, dấu ngăn đầu tiên, mật khẩu là phần còn lại). Mật khẩu có chứa `|` vẫn
  đúng ở dòng 2 cột.
- Ở dòng 4 cột, mật khẩu không được chứa `|` (giới hạn được ghi trong chữ hướng dẫn của panel).
- **Dòng 3 cột `email|mật khẩu|cookie`** (người dùng duyệt sau T12, 2026-12-26: file thật `import_email.txt` có 8 dòng dạng
  này, không có mã, và D38 bản đầu báo lỗi cả 8 dòng): dòng có **đúng 2 dấu `|`**, cột 1 là email hợp lệ, cột 3 đọc được thành
  cookie **từ 2 cookie trở lên hoặc JSON** thì đọc là email, mật khẩu, cookie (mã trống). Thiếu một điều kiện thì đọc như dòng
  2 cột hôm nay, nên `a@x.org|p|w` vẫn là mật khẩu `p|w`. Mật khẩu kiểu `p|x=1; y=2` ở dòng 2 cột sẽ bị đọc thành 3 cột; người
  dùng chấp nhận.
- Mã và cookie được để trống: `a@x.org|p||` là Gmail không có mã, không có cookie.
- Kiểm tra từng cột: email và mật khẩu như hôm nay; mã tối đa 500 ký tự; cookie tối đa 20.000 ký tự, đọc ra được từ 1 tới 200
  cookie (mục 2). Một cột sai thì **cả dòng là dòng lỗi**, không lưu gì của dòng đó. Dòng lỗi chỉ hiện email như hôm nay, không
  bao giờ hiện mật khẩu, mã hay cookie.

### 2. Đọc cookie

Cookie được **lưu nguyên văn như lúc dán** (bỏ khoảng trắng hai đầu), mã hóa bằng `SC_ENCRYPTION_KEY`. Nhờ vậy nút sao chép ở
bảng danh sách (mục 4) trả lại đúng chữ đã dán. Cookie được đọc thử ngay lúc nhập để báo lỗi sớm. Lúc đăng nhập Muse, cookie được
đọc lại thành danh sách cookie của Playwright (`name`, `value`, `domain`, `path`, `expires`, `httpOnly`, `secure`, `sameSite`).
Nhận hai dạng (chờ dòng mẫu, câu hỏi mở 1):

- **JSON**: một mảng cookie có `name`, `value`, `domain`. Đọc được cả dạng của Playwright và của tiện ích Cookie-Editor hay
  EditThisCookie (`expirationDate`, `hostOnly`; `sameSite` là `no_restriction`, `lax`, `strict` hoặc `unspecified`).
- **Chuỗi** `tên=giá trị; tên2=giá trị2`: chuỗi là header Cookie của **một** trang và không ghi miền. Chuỗi có bất kỳ cookie
  `hatch_*` nào là cookie của muse.ai: **mọi** cookie trong chuỗi thuộc `.muse.ai` (người dùng duyệt sau T12, 2026-12-26; file
  thật có `hatch_sess`, `hatch_native_auth_*`, `datr`, `dpr`, `ps_l`, `ps_n`, `wd`). Chuỗi không có `hatch_*` thì thuộc
  `.facebook.com`. Cookie `__Host-*` thuộc đúng host `muse.ai`, đường dẫn `/`, có `secure`. Mọi cookie có `secure`,
  `sameSite=None` và hết hạn sau 1 năm, để không mất khi tắt trình duyệt.

### 3. Lưu trữ

Bảng `gmail_accounts` thêm 4 cột (migration `0016_gmail_cookie`):

| Cột | Ghi chú |
|---|---|
| `extra_code_encrypted` | Mã cột 3, mã hóa; trống là không có |
| `cookies_encrypted` | Cookie nguyên văn như lúc dán, mã hóa; trống là không có |
| `cookie_state` | `""` (không có cookie), `untried` (chưa thử), `used` (đã đăng nhập Muse được), `dead` (đã thử, không vào được) |
| `cookie_tried_at` | Lúc thử, giờ UTC; trống khi chưa thử |

Có cookie mới (lúc nhập hay ở panel Sửa) thì `cookie_state` về `untried` và `cookie_tried_at` để trống.

**Email đã có trong kho** (câu hỏi mở 2, đề xuất): dòng có mã hoặc cookie thì **cập nhật mã và cookie** của Gmail đó. Cột trống thì
giữ giá trị đang lưu. Cột giống hệt giá trị đang lưu cũng được giữ nguyên, kể cả tình trạng cookie: dán lại cùng một danh sách
không cho cookie đã thử được thử thêm lần nữa, và dòng đó đếm là "Trùng" (thêm khi làm, 2026-12-26). Mật khẩu, trạng thái và profile không đổi. Dòng như vậy được đếm vào "Cập nhật mã/cookie". Dòng không có mã
hay cookie thì vẫn là "Trùng, bỏ qua" như hôm nay. Email lặp lại trong cùng một lần dán thì dòng đầu tiên được dùng, như hôm nay.

### 4. Màn hình Gmail

- **Panel "Nhập danh sách"**: placeholder và chữ hướng dẫn có thêm dạng `email|mật khẩu|mã|cookie` và giới hạn mật khẩu ở mục 1.
  Phần còn lại không đổi.
- **Kết quả nhập**: thêm dòng "Cập nhật mã/cookie" (số Gmail đã có được cập nhật) và số Gmail mới có cookie, ví dụ "Thêm mới 12
  (9 có cookie)".
- **Panel Sửa và panel Thêm**, cạnh khóa 2FA (ở panel Thêm, hai ô này nằm trong nhóm gập "Thông tin khác" như hôm nay):
  - "Mã kèm theo": ô mật khẩu, không bao giờ điền sẵn, để trống là giữ mã đang lưu, có ô "Bỏ mã đang lưu" (cùng kiểu khóa 2FA).
  - "Cookie Muse": ô văn bản, không bao giờ điền sẵn, để trống là giữ cookie đang lưu, có ô "Bỏ cookie đang lưu". Chữ dưới ô cho
    biết số cookie và tình trạng, ví dụ "Đã lưu 12 cookie · Chưa thử", "Đã lưu 12 cookie · Đã đăng nhập Muse được lúc 26/12
    14:30" hay "Đã lưu 12 cookie · Không vào được Muse lúc 26/12 14:30".
- **Panel "Đăng nhập"** (quyền `gmail.reveal`): thêm dòng "Mã kèm theo" có nút sao chép, nếu Gmail có mã. Cookie không thêm vào
  panel này; sao chép cookie ở bảng danh sách.
- **Bảng danh sách Gmail** (người dùng sửa spec ngày 2026-12-26):
  - **bỏ hai cột "Email khôi phục" và "2FA".** Chỉ bỏ cột ở bảng. Dữ liệu, ô nhập ở panel Thêm/Sửa, các dòng ở panel Đăng nhập, bộ
    lọc "2FA" và ô tìm kiếm (vẫn tìm theo email khôi phục) giữ nguyên;
  - **thêm cột "Cookie"** ở chỗ hai cột vừa bỏ, ngay sau "Trạng thái":
    - người có quyền `gmail.reveal` thấy **16 ký tự đầu** của cookie rồi dấu "…" (chữ đơn cách), cạnh đó là **nút sao chép**.
      Nút chép **nguyên văn cookie đã dán**, rồi báo "Đã sao chép." như các nút sao chép hiện có;
    - người không có `gmail.reveal` (chỉ `gmail.view`) thấy "Có" nếu Gmail có cookie. Họ không thấy ký tự nào và không có nút
      sao chép, giống cách mật khẩu cần quyền xem bí mật;
    - Gmail không có cookie: "—".
  - Nút sao chép dùng cơ chế `data-copy` đang có: cookie đầy đủ nằm trong một phần tử ẩn của dòng, và chỉ được đưa vào HTML cho
    người có `gmail.reveal`. Không lấy cookie bằng một request riêng lúc bấm, vì app hay được mở qua http theo IP: lúc đó trình
    duyệt chỉ cho chép trong đúng cú bấm, không cho chép sau một request.

### 5. Đăng nhập Muse: cookie trước, mật khẩu sau

Áp dụng cho mọi chỗ đang gọi action đăng nhập: `ensure_cookies` (gửi tin, `start_login` của bộ chọn Gmail, lệnh
`app.tools.muse login`), `run_after_open` (người dùng bấm Mở profile) và bước `login` của chuỗi chữa lỗi (`SPEC-muse-recovery.md`).

1. Lúc đọc database (trước khi chạm trình duyệt), `muse-login` lấy **cookie đi kèm** của Gmail nếu `cookie_state` là `untried`,
   đọc thành danh sách cookie Playwright (mục 2), và chỉ giữ cookie của `muse.ai`, `meta.com`, `facebook.com` (cùng luật `cookies.keep`). Không còn cookie nào sau khi lọc thì
   coi như đã thử và không vào được (`dead`), không nạp gì.
2. Trong action đăng nhập (đề xuất 6, làm sau phiên "login-cookie-first"): vào muse.ai và hỏi `/api/session`; 200 thì xong như
   hôm nay. Khác 200 thì thử cookie Muse đã lưu (`SPEC-amend-login-cookie-first.md`). Vẫn chưa vào được thì mới
   `context.add_cookies(cookie đi kèm)`.
3. Vào lại muse.ai, hỏi `/api/session`.
   - **200**: không gõ gì. Xuất cookie như hôm nay (phải có `hatch_sess`). Cookie đi kèm ghi `used`.
   - **Khác 200**: gỡ đúng những cookie vừa nạp (theo tên, miền, đường dẫn; câu hỏi mở 4), vào lại muse.ai, rồi đăng nhập bằng mật
     khẩu đúng như hôm nay. Cookie đi kèm ghi `dead`, **kể cả khi đăng nhập bằng mật khẩu sau đó cũng lỗi**.
   - **Không hỏi được** `/api/session` (lỗi như hôm nay): tình trạng cookie đi kèm giữ nguyên, lần sau thử lại.
4. Cookie đi kèm **chỉ được thử một lần** (câu hỏi mở 3, đề xuất). Đã `used` hay `dead` thì các lần đăng nhập sau (sau khi đăng
   xuất, cookie hết hạn, chuỗi chữa lỗi) đi thẳng đường mật khẩu như hôm nay. Muốn thử lại thì dán cookie mới ở panel Sửa hoặc
   nhập lại dòng.
5. Không đổi phần còn lại của `muse-login`: điều kiện dùng được cho Muse, khóa theo Gmail, mở và đóng profile, trạng thái Muse
   (`none`, `live`, `expired`, `login_failed`) và chữ của từng trạng thái.
6. Chữ báo bước (`on_stage`) khi có cookie đi kèm: "Đang đăng nhập Muse bằng a@gmail.com (thử cookie đi kèm)".
7. Log chỉ ghi mã Gmail, mã profile và kết quả (`imported cookie used` hoặc `imported cookie dead`). Không ghi email, mật khẩu, mã
   hay cookie.

### Ngoài phạm vi

- Dùng mã cột 3 vào việc gì (2FA, khôi phục…).
- Hiện cookie đầy đủ trên giao diện, hay tải cookie về thành tệp (bảng chỉ hiện 16 ký tự đầu và có nút sao chép, mục 4).
- Bỏ hay đổi bộ lọc "2FA" và ô tìm kiếm của trang Gmail.
- Đưa cookie đi kèm thẳng cho tool-muse hay Chrome. Cookie luôn đi qua trình duyệt của profile, rồi xuất ra như hôm nay.
- Kiểm cookie sống hay chết ngay lúc nhập (lúc nhập không mở trình duyệt, không gọi mạng).
- Cookie Google (Gmail).
- Bấm "Tiếp tục với Facebook" hay các bước khác ngoài đường mật khẩu hiện có (xem Rủi ro).
- Nút "thử lại cookie" hay thử cookie hàng loạt.
- Xử lý checkpoint (D37 phát hiện; spec antidetect phòng tránh).

## Hợp đồng giữa hai module

`gmail-accounts` không biết gì về Muse. Nó chỉ cung cấp cookie và nhận lại kết quả thử:

```python
from app.modules.gmail_accounts.service import record_cookie_try, untried_cookies

# list[dict] đọc từ chữ đã dán; [] khi không có cookie hoặc đã thử
seed = untried_cookies(cipher, account)
# worked: bool → cookie_state "used" / "dead", cookie_tried_at = bây giờ
record_cookie_try(db, gmail_id, worked)
```

`muse_login.actions.LoginPlan` có thêm `seed: tuple[Cookie, ...]` (`repr=False`) và `seed_report: SeedReport`. Action ghi
`seed_report.outcome` là `"used"`, `"dead"`, hoặc để `None` (không có cookie đi kèm, trình duyệt đã đăng nhập, cookie đã lưu vào
được, hoặc không hỏi được phiên). `actions.login` vẫn trả danh sách cookie như cũ. Service đọc `seed_report` trong `finally` của
`_login_on`, nên cookie chết vẫn được ghi khi đăng nhập bằng mật khẩu sau đó lỗi. (Bản nháp định trả `LoginResult` và gắn
`seed_outcome` vào `LoginFailed`; khi làm đổi sang `SeedReport` để không đổi kiểu trả về mà code và test của phiên kia đang dùng.)

## Commands

Theo `SPEC-core.md`:

```
uv run ruff check . ; uv run ruff format --check .        # lint
uv run pytest --cov                                       # gate: unit + integration + browser, coverage ≥ 80%
uv run pytest tests/unit/gmail_accounts tests/integration/gmail_accounts tests/unit/muse_login tests/integration/muse_login -q
uv run alembic upgrade head ; uv run alembic downgrade -1 ; uv run alembic upgrade head   # migration lên, xuống, lên
docker build --target test -t support-creatives:test-d38 . ; docker run --rm --shm-size=1g --network none support-creatives:test-d38
SC_BASE_URL=http://localhost:8000 uv run pytest e2e/test_gmail.py   # e2e trên bench, chỉ khi mọi task xong (quy tắc một bench)
```

Image test Linux (Camoucat thật) chỉ build khi ổ D còn đủ chỗ (xem ghi chú ổ D đầy ngày 2026-12-25).

## Project Structure (file sẽ chạm tới)

```
app/modules/gmail_accounts/
  parsing.py               → luật dòng 4 cột; ParsedAccount thêm code, cookies
  cookie_text.py           → MỚI, logic thuần: chữ dán vào → danh sách cookie Playwright (JSON hoặc chuỗi tên=giá trị)
  models.py                → 4 cột mới, has_extra_code, has_cookie, cookie_state_label
  service.py               → import (thêm mới + cập nhật), GmailForm (mã, cookie, bỏ mã, bỏ cookie), reveal (mã, cookie),
                             untried_cookies, record_cookie_try; ImportResult thêm updated, added_with_cookie
  routes.py                → trường mới của form, số liệu kết quả nhập; bảng danh sách giải mã cookie của các dòng trên trang
                             chỉ khi người xem có gmail.reveal
  templates/gmail/_panel.html, _login.html, _import_panel.html, _import_result.html
  templates/gmail/_table.html, _row.html → bỏ cột "Email khôi phục" và "2FA", thêm cột "Cookie" có nút sao chép
app/modules/muse_login/
  actions.py               → LoginPlan.seed + seed_report (SeedReport), nạp và gỡ cookie đi kèm
  service.py               → _login_plan đọc cookie đi kèm; ghi kết quả thử ở ensure_cookies, run_after_open, bước login chữa lỗi
migrations/versions/0016_gmail_cookie.py
tests/unit/gmail_accounts/test_parsing.py, test_cookie_text.py (mới)
tests/integration/gmail_accounts/test_import.py, test_edit.py, test_reveal.py, test_models.py, test_list.py
tests/browser/                → nút sao chép ở cột Cookie chép đúng nguyên văn
tests/unit/muse_login/test_actions_login.py
tests/integration/muse_login/test_ensure_cookies.py, test_after_open.py, test_recover.py
tests/support/muse_browser.py → FakeContext của trang muse.ai giả nhận add_cookies và clear_cookies có bộ lọc
tests/linux/test_muse_login.py → add_cookies rồi clear_cookies(name=, domain=, path=) trên Camoucat thật
e2e/test_gmail.py           → dán một dòng 4 cột giả, xem kết quả, cột Cookie và tình trạng cookie ở panel Sửa
SPEC-gmail-accounts.md, SPEC-muse-login.md, CAPABILITY-MAP.md (thêm D38), README.md
```

## Code Style

Theo `SPEC-core.md` và `docs/browser-modules.md`: đọc database trước, trong action chỉ có `await`, lỗi nói bằng tiếng Việt, không
lộ bí mật. Đọc dòng giữ nguyên hàm cũ cho dòng 2 cột:

```python
def parse_line(line: str) -> ParsedAccount:
    if line.count("|") >= 3:  # D38: email|mật khẩu|mã|cookie, cookie là phần còn lại
        email, password, code, cookie = (part.strip() for part in line.split("|", 3))
        return _four_columns(email.lower(), password, code, cookie)  # AccountLineError
    email, password = _split(line)  # dòng 2 cột: đúng như hôm nay
    ...
```

Action đăng nhập chỉ thêm một bước, sau cookie đã lưu (code thật trong `muse_login/actions.py`):

```python
async def login(plan: LoginPlan, context: Any) -> list[cookie_rules.Cookie]:
    page = context.pages[-1] if context.pages else await context.new_page()
    await page.goto(plan.base_url)
    logged_in = await session_status(page, plan.timing, LoginFailed) == 200
    if not logged_in:
        logged_in = await _try_stored(page, plan, context) or await _try_seed(page, plan, context)
    if not logged_in:
        await _fill(page, plan)
        await _wait_logged_in(page, plan)
    ...  # xuất cookie như cũ
```

## Testing Strategy

- **Unit**:
  - `parsing`: dòng 4 cột đủ cột; mã và cookie trống; cookie chứa `|`; 2 dấu `|` vẫn đọc kiểu cũ (mật khẩu `p|x`); mọi test 2 cột
    hiện có giữ nguyên và vẫn xanh; mã quá 500 ký tự; cookie quá 20.000 ký tự; cookie không đọc được; nhãn dòng lỗi chỉ là email.
  - `cookie_text`: JSON dạng Playwright; JSON dạng Cookie-Editor (đổi `sameSite`, `expirationDate`, `hostOnly`); chuỗi
    `tên=giá trị` gán miền (`hatch_*`, `__Host-*`, còn lại `.facebook.com`); giá trị có dấu `=`; chuỗi rỗng, JSON hỏng, quá 200
    cookie.
  - `actions.login` với trang muse.ai giả: có cookie đi kèm và phiên 200 thì không gõ gì, kết quả `used`; phiên 401 thì gỡ đúng
    cookie đã nạp, gõ mật khẩu theo thứ tự cũ, kết quả `dead`; 401 rồi mật khẩu lỗi thì `LoginFailed` và `seed_report` vẫn `dead`;
    không có cookie đi kèm thì không gọi `add_cookies`, hành vi như hôm nay.
- **Integration**:
  - nhập: Gmail mới có mã và cookie (cột trong database khác chữ gốc, giải mã ra đúng); Gmail đã có thì được cập nhật, mật khẩu
    giữ nguyên, đếm "Cập nhật"; Gmail đã có nhưng dòng không có mã hay cookie thì "Trùng"; D34 vẫn tạo profile và proxy cho Gmail
    mới; dòng có cookie hỏng không lưu gì.
  - panel Sửa: dán cookie mới thì tình trạng về "Chưa thử"; "Bỏ cookie" thì hết cookie; để trống thì giữ nguyên; HTML của panel
    không bao giờ chứa giá trị cookie hay mã.
  - bảng danh sách: không còn tiêu đề "Email khôi phục" và "2FA"; có cột "Cookie". Người có `gmail.reveal` thấy 16 ký tự đầu,
    nút sao chép và phần tử ẩn chứa cookie nguyên văn. Người chỉ có `gmail.view` thấy "Có" và HTML không chứa ký tự nào của
    cookie. Gmail không có cookie thì "—". Bộ lọc "2FA" vẫn lọc đúng.
  - panel Đăng nhập: hiện mã với quyền `gmail.reveal`; không có quyền thì 403 như hôm nay.
  - `ensure_cookies`, `run_after_open`, chuỗi chữa lỗi: cookie đi kèm được dùng khi `untried`; ghi `used` hoặc `dead`; đã thử thì
    lần sau không nạp; không còn cookie nào của 3 miền thì ghi `dead` và không nạp.
  - log (`caplog`) không có email, mật khẩu, mã hay giá trị cookie.
- **Browser** (Playwright trên máy dev, như `tests/browser/test_gmail_import.py`): bấm nút sao chép ở cột Cookie, thấy báo "Đã sao
  chép." và clipboard chứa đúng cookie nguyên văn.
- **Migration**: lên và xuống trên SQLite như các migration trước.
- **Linux** (container tạm, Camoucat thật): `add_cookies` với cookie `.facebook.com` và `__Host-` của server tạm, rồi
  `clear_cookies(name=, domain=, path=)` chỉ gỡ đúng các cookie đó.
- **e2e trên bench**: dán dòng `e2e-…@example.org|…|MÃ|c_user=1; xs=2`, thấy "Thêm mới 1 (1 có cookie)", panel Sửa hiện "Đã lưu 2
  cookie · Chưa thử". e2e không bao giờ đăng nhập Muse thật.
- **Trên bench, bằng tay** (câu hỏi mở 5): một dòng thật do người dùng chọn, bấm Mở profile, xem Muse có vào được mà không gõ mật
  khẩu không.
- **Coverage**: giữ ngưỡng 80%.

## Boundaries

- **Luôn làm:**
  - mã hóa mã và cookie trước khi lưu
  - không ghi mật khẩu, mã hay cookie ra log hay thông báo lỗi
  - chỉ đưa cookie (16 ký tự đầu và bản đầy đủ cho nút sao chép) vào HTML cho người có `gmail.reveal`
  - đọc database và cookie đi kèm trước khi chạm trình duyệt
  - giữ đúng cách đọc dòng 2 cột hiện nay
  - chạy gate trước mỗi commit
- **Hỏi trước:**
  - mỗi lần đăng nhập Meta thật trên bench (soát bằng tay)
  - hiện cookie đầy đủ trên màn hình, hay tải cookie về thành tệp
  - dùng mã cột 3 vào việc gì
  - thêm bước bấm mới vào đường đăng nhập (ví dụ "Tiếp tục với Facebook")
- **Không bao giờ:**
  - nạp cookie hay đăng nhập qua profile không có proxy (IP máy)
  - mở profile của Gmail #7–#14 (người dùng để nguyên, xem spec antidetect)
  - push `main` hay mở PR khi người dùng chưa bảo

## Success Criteria

1. Dán `a@x.org|p#1|CODE9|c_user=1; xs=2`: có Gmail `a@x.org`, mật khẩu `p#1`, mã `CODE9`, 2 cookie `.facebook.com`, tình trạng
   "Chưa thử"; mã và cookie trong database là chuỗi mã hóa; profile và proxy được tạo như D34.
2. Mọi dòng 2 cột đọc đúng như hôm nay; các test đọc dòng hiện có không phải sửa.
3. Dòng có cookie hỏng là dòng lỗi, chỉ hiện email, không lưu gì của dòng đó.
4. Gmail đã có + dòng có cookie: cookie và mã được cập nhật, mật khẩu không đổi, kết quả đếm "Cập nhật mã/cookie 1".
5. Đăng nhập Muse với cookie đi kèm chưa thử, phiên 200 sau khi nạp: không ô nào được gõ; Muse `live`; cookie đi kèm `used`.
6. Phiên khác 200 sau khi nạp: cookie vừa nạp được gỡ, đăng nhập bằng mật khẩu như hôm nay; cookie đi kèm `dead`, kể cả khi mật
   khẩu cũng sai.
7. Cookie đi kèm đã `used` hoặc `dead`: các lần đăng nhập sau không nạp lại.
8. Panel Sửa: dán cookie mới thì về "Chưa thử"; "Bỏ cookie đang lưu" thì không còn cookie.
9. Mã hiện ở panel Đăng nhập cho người có `gmail.reveal`. Giá trị cookie không xuất hiện ở log hay thông báo lỗi nào.
10. Bảng danh sách Gmail không còn cột "Email khôi phục" và "2FA". Cột "Cookie" hiện 16 ký tự đầu và nút sao chép cho người có
    `gmail.reveal`; bấm nút thì clipboard có đúng cookie đã dán. Người chỉ có `gmail.view` thấy "Có", không thấy ký tự nào.
11. Gate xanh, coverage ≥ 80%; e2e trên bench xanh.
12. Trên bench, với dòng thật người dùng chọn: Muse vào được mà không gõ mật khẩu, hoặc rơi về mật khẩu và panel Sửa ghi "Không vào
    được Muse".

## Rủi ro

- **Cookie tạo ở nơi khác.** Cookie của bên bán được tạo trên IP và trình duyệt khác. Nạp vào profile (fingerprint và proxy khác),
  Meta vẫn có thể bắt checkpoint. Spec này không chặn được việc đó; D37 phát hiện checkpoint.
- **Cookie chỉ có facebook.com** (`c_user`, `xs`, `datr`) có thể chưa đủ để muse.ai trả 200. Có thể muse.ai cần bấm thêm "Tiếp tục
  với Facebook". Khi đó v1 rơi về mật khẩu và ghi `dead`. Nếu lần soát trên bench cho thấy vậy, bước bấm này làm ở một sửa đổi sau
  (cần mã XPath mới).
- **Xung đột nhánh** khi merge vào bench main:
  - D37 (`vu-diep/muse-checkpoint`) sửa `actions.login` và test của nó;
  - antidetect (`vu-diep/antidetect-browser`) sửa `muse_login/cookies.py` và `service.py`;
  - D35 Sửa đổi 1 (`vu-diep/import-munty-email`, chưa lên origin) sửa panel nhập, `routes.py` và `import_accounts`.

  Gặp xung đột thì dừng và hỏi (quy tắc một bench).
- **Trùng việc trong cùng worktree.** Lúc 11:21 ngày 2026-12-26, một phiên khác viết `SPEC-amend-login-cookie-first.md` (chờ
  duyệt) và đang sửa `muse_login/actions.py`, `service.py` cùng test trong **chính worktree này**, chưa commit. Spec đó cũng sửa
  `actions.login`: thử lại cookie Muse đã lưu (`muse_accounts.cookies`) trước khi gõ mật khẩu. Mục 5 ở đây sửa đúng hàm đó, nhưng
  với cookie đi kèm lúc nhập. Câu hỏi mở 6.

## Open Questions

1. **Dòng mẫu.** Bạn gửi giúp một dòng thật, thay mọi giá trị bằng `xxx` nhưng giữ tên cookie và dấu ngăn, ví dụ
   `a@gmail.com|xxx|xxx|c_user=xxx; xs=xxx; datr=xxx`. Mẫu này chốt cách đọc cookie (chuỗi `tên=giá trị`, JSON hay base64) và miền
   cho cookie không ghi miền. **Đề xuất** nếu chưa có mẫu: nhận cả JSON và chuỗi như mục 2.
2. **Gmail đã có trong kho** mà dòng có mã hoặc cookie. **Đề xuất:** cập nhật mã và cookie; mật khẩu, trạng thái và profile giữ
   nguyên. Cách khác: bỏ qua cả dòng như hôm nay.
3. **Cookie đi kèm thử mấy lần.** **Đề xuất:** một lần, ở lần đầu tiên cần đăng nhập Muse; sửa cookie thì được thử lại. Cách khác:
   thử ở mọi lần cần đăng nhập. Cách này ít có ích: cookie phiên đã hết hạn hay đã đăng xuất thì thường chết hẳn.
4. **Cookie không vào được.** **Đề xuất:** gỡ đúng các cookie vừa nạp rồi mới gõ mật khẩu, để trang đăng nhập giống hệt hôm nay.
   Cookie Facebook chết có thể làm muse.ai hiện một bước khác, và các mã XPath đăng nhập sẽ không khớp.
5. **Soát thật trên bench.** Cần một dòng thật (cookie còn sống) và một profile có proxy; đây là một lần đăng nhập Meta thật.
   **Đề xuất:** tới bước bench, bạn chọn Gmail và mình hỏi trước khi chạy.
6. **Hai spec cùng sửa `actions.login`** (xem Rủi ro). **Đề xuất:** phiên "login-cookie-first" làm xong và commit phần của nó
   trước. D38 xây lên trên: cookie đi kèm được thử ngay sau cookie Muse đã lưu, cùng một bước, rồi mới tới mật khẩu. Thứ tự sẽ là
   phiên đang có → cookie đã lưu → cookie đi kèm (nếu chưa thử) → mật khẩu. Trong lúc chờ, D38 làm phần nhập và màn hình Gmail
   (mục 1–4), không chạm `muse_login`.
