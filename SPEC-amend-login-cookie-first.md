# Spec (sửa đổi): đăng nhập Muse thử cookie đã lưu của Gmail trước

Module id: `muse-login` (sửa `SPEC-muse-login.md`, giả định 2 và 6). Phụ thuộc không đổi.
Trạng thái: **chờ duyệt** 2026-12-26. Yêu cầu của người dùng: sửa `_start_login` trong
`app/modules/browser_runtime/service.py` để ưu tiên cookie đã lưu trong Gmail: nạp vào trình duyệt, mở trang, thấy đã đăng nhập
thì dừng; chưa thì chạy logic hiện tại.

## Objective

Khi người dùng mở profile bằng tay, hook sau-khi-mở (`muse_login.run_after_open`, do `_start_login` chạy) hiện làm: mở
`muse.ai`, hỏi `/api/session`; 401 thì điền email + mật khẩu. Cookie đã lưu của Gmail (`muse_accounts.cookies`, mã hóa) không
được dùng để vào lại. Sau khi sửa: trước khi điền mật khẩu, nạp cookie đã lưu vào trình duyệt và kiểm lại. Còn sống thì xong
(không điền gì, ít bước hơn, ít bị Muse nghi ngờ hơn); hết hạn thì rơi về đường điền mật khẩu như cũ.

## Giả định (sửa nếu sai)

1. **Chỗ sửa thật là `actions.login`** (`muse_login/actions.py`), không phải thân `_start_login`. `_start_login` chỉ chạy các hook
   đã đăng ký và đã được thiết kế không biết gì về Muse (SPEC-muse-login giả định 6). Giữ nguyên `browser_runtime/service.py`.
   Vì `actions.login` dùng chung, `ensure_cookies` và bước `login` của recovery cũng được lợi. **Chấp nhận như vậy, hay chỉ
   áp dụng cho `_start_login`?** (câu hỏi 1)
2. **Thứ tự mới của `actions.login`:**
   1. mở `muse.ai`, hỏi `/api/session`. 200 → xuất cookie (như hiện nay). *Trình duyệt đang đăng nhập thì không nạp cookie cũ đè
      lên phiên mới hơn.*
   2. không 200 và Gmail có cookie đã lưu → `context.add_cookies(stored)`, mở lại `muse.ai`, hỏi `/api/session` (chờ tối đa
      `timing.step` giây). 200 → xuất cookie từ trình duyệt và lưu (làm mới `cookies_at`, trạng thái `live`).
   3. vẫn không 200 (hoặc không có cookie, hoặc `add_cookies` lỗi) → các bước điền hiện có, không đổi.
3. **Cookie lưu hỏng không làm hỏng việc đăng nhập:** giải mã lỗi, danh sách rỗng, hay Playwright từ chối cookie đều coi như "không
   có cookie dùng được" và đi tiếp bước 2.3. Không raise, không ghi cookie ra log.
4. **Chỉ nạp cookie của ba miền** (`muse.ai`, `meta.com`, `facebook.com`), qua `cookie_rules.keep`, dù database đã chỉ chứa ba
   miền đó (phòng dữ liệu cũ).
5. Trạng thái database:
   - nạp cookie thành công → như đăng nhập thành công (`live`);
   - nạp xong mà vẫn 401 rồi điền mật khẩu thành công → `live` với cookie mới;
   - cả hai đều hỏng → `login_failed` như hiện nay. Cookie cũ giữ nguyên trong database (không xóa) cho tới khi có cookie mới.
6. **Dữ liệu thêm vào kế hoạch:** `LoginPlan` có thêm `stored_cookies: list[Cookie]` (mặc định rỗng, `repr=False`). Service đọc
   và giải mã trước khi chạm trình duyệt, theo quy tắc `docs/browser-modules.md` (database trước, action chỉ có `await`).
   Không đổi bảng, không migration.
7. Khóa theo Gmail, `OPEN_TIMEOUT`, `LOGIN_TIMEOUT` giữ nguyên. Hook vẫn không bao giờ raise.

**Ngoài phạm vi:** tự phát hiện cookie sắp hết hạn theo `expires`; xóa cookie trình duyệt trước khi điền mật khẩu; đổi
đăng xuất/reset; đổi giao diện.

## Commands

```
Test:   uv run pytest tests/unit/muse_login tests/integration/muse_login -q
Gate:   uv run ruff check . && uv run ruff format --check . && uv run pytest --cov
```
(Gate theo README: ruff check, ruff format --check, pytest --cov. Không có pyright. Theo luật một bench: không e2e khi đang làm.)

## Project Structure (chỉ file bị đụng)

```
app/modules/muse_login/actions.py   → login(): thứ tự 2.1 → 2.2 → 2.3; LoginPlan.stored_cookies
app/modules/muse_login/service.py   → _login_plan nạp cookie đã giải mã (dùng cho _refresh, ensure_cookies, _step_login)
tests/support/muse_browser.py       → trang giả biết add_cookies: cookie nào thì /api/session trả 200
tests/unit/muse_login/, tests/integration/muse_login/
SPEC-muse-login.md                  → ghi chú trỏ tới spec này ở giả định 2 và 6
```

## Code Style

Như `actions.py` hiện có: chỉ `await`, lỗi nêu mã XPath, không ghi log, không chữ nào chứa cookie.

```python
async def _try_stored(page: Any, plan: LoginPlan, context: Any) -> bool:
    """Load the Gmail's saved cookies and see whether muse.ai takes them as a login."""
    usable = cookie_rules.keep(plan.stored_cookies)
    if not usable:
        return False
    try:
        await context.add_cookies(usable)
        await page.goto(plan.base_url)
    except PlaywrightError:
        return False
    return await session_status(page, plan.timing, LoginFailed) == 200
```

## Testing Strategy

- **Unit** (logic thuần): `LoginPlan` không lộ cookie trong `repr`; lọc ba miền trước khi nạp.
- **Integration** (`FakeLauncher` + trang muse.ai giả, thêm `add_cookies`):
  - trình duyệt đã đăng nhập: không nạp cookie, không điền, cookie xuất ra;
  - chưa đăng nhập, cookie lưu còn sống: `add_cookies` gọi đúng một lần với cookie đã lọc, không bước điền nào, `live`;
  - cookie lưu hết hạn (vẫn 401): rơi về đúng thứ tự điền email → tiếp tục → mật khẩu → xác nhận, `live` với cookie mới;
  - không có cookie lưu: hành vi như cũ (test cũ không đổi);
  - `add_cookies` raise `PlaywrightError`: rơi về điền;
  - cookie lưu giải mã lỗi: rơi về điền, không raise;
  - cả hai đường hỏng: `login_failed` với lý do của đường điền;
  - `_start_login` mở bằng tay: cookie sống thì không có bước điền; `actor=None` vẫn không chạy hook;
  - `caplog`: không có cookie, mật khẩu trong log.
- **Bench, bằng tay** (theo luật một bench, sau khi gate xanh): Gmail thật đã có cookie `live`, xóa dữ liệu trình duyệt của profile
  (hoặc profile mới nhân bản), bấm Mở: thấy muse.ai đã đăng nhập mà không điền mật khẩu.
- Coverage giữ 80%.

## Boundaries

- **Luôn làm:** database và giải mã cookie trước khi chạm trình duyệt; kiểm `/api/session` trong tab (qua proxy); fallback về
  đường điền khi cookie lưu không dùng được.
- **Hỏi trước:** thêm cột hay migration; xóa cookie của trình duyệt; đổi chữ ký `register_after_open` / `_start_login`.
- **Không bao giờ:** ghi cookie ra log hay thông báo lỗi; nạp cookie qua profile không có proxy; để lỗi nạp cookie làm hỏng việc
  mở profile; nạp cookie đè lên phiên đang đăng nhập.

## Success Criteria

1. Gmail có cookie `live`, trình duyệt của profile chưa đăng nhập: bấm Mở → sau "Đang chạy", muse.ai đăng nhập, `login.*` XPath
   không bị chạm, `cookies_at` mới.
2. Cookie lưu hết hạn: vẫn đăng nhập được bằng mật khẩu như cũ, `cookies` trong database được thay bằng cookie mới.
3. Gmail chưa có cookie: hành vi y như trước, mọi test hiện có xanh không sửa.
4. Trình duyệt đã đăng nhập sẵn: cookie lưu không bị nạp.
5. Việc mở profile không bao giờ hỏng vì bước này; log không có cookie.
6. Gate xanh, coverage ≥ 80%.

## Đã chốt (2026-12-26)

1. Mọi đường đăng nhập dùng cookie lưu trước (mở bằng tay, `ensure_cookies`, recovery).
2. Kiểm phiên hiện có trước khi nạp cookie lưu: duyệt.
3. "Delete browsing data" bằng tay của người dùng chỉ xóa cookie **trong trình duyệt**; bản cookie mã hóa trong `muse_accounts` không
   bị chạm. Lần mở sau: trình duyệt chưa đăng nhập → nạp bản đã lưu → vào được mà không điền mật khẩu. Đây là trường hợp chính
   của spec này. Bước `clear_browser_cookies` của recovery thì xóa cả hai nơi (database cũng bị `_forget_cookies`) vì cookie
   đó bị coi là hỏng, nên bước `login` sau đó đi thẳng đường mật khẩu. Giữ nguyên.

## Open Questions (cũ, đã trả lời ở trên)

1. Áp dụng cho mọi đường đăng nhập (mở bằng tay, `ensure_cookies` khi gửi Muse, recovery) hay **chỉ** đường mở bằng tay
   (`_start_login`)? Đề xuất: mọi đường, vì cùng một hàm `actions.login`.
2. Kiểm phiên hiện có **trước** khi nạp cookie lưu (giả định 2.1, tránh đè phiên mới), hay nạp cookie lưu ngay không kiểm?
   Đề xuất: kiểm trước.
3. `recovery` có bước `clear_browser_cookies` rồi `login`: ở bước `login` đó cookie đã bị xóa khỏi database (`_forget_cookies`),
   nên sẽ không nạp được gì và đi thẳng đường điền. Đúng ý (cookie xấu bị bỏ có chủ ý)?
