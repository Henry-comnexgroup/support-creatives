# Viết một module dùng trình duyệt

Hướng dẫn cho các module làm sau `browser-runtime` (D20, `SPEC-browser-runtime.md` → "Hợp đồng cho module khác").

`browser-runtime` chỉ mở, tắt trình duyệt của profile và cho module khác chạy việc trên trình duyệt đang mở. Nó **không** tự
thao tác trên trang web nào. Việc trên một trang cụ thể (vào trang nào, bấm gì, đọc gì) là của một module riêng, có spec riêng
và được duyệt riêng.

## Khuôn thư mục

Theo các module hiện có (`proxies`, `xpaths`...):

```
app/modules/<id>/
  __init__.py      → register(app): route, template, menu (nếu có)
  permissions.py   → quyền của module, khai báo vào registry của identity
  service.py       → việc chính: mở profile, chạy action qua submit_on
  routes.py        → route (nếu có giao diện), kiểm tra quyền của module
tests/unit/<id>/, tests/integration/<id>/
```

Thêm module vào `MODULES` trong `app/modules/__init__.py`, **sau** `browser_runtime`.

## Bốn quy tắc

1. **Mở rồi chờ.** `browser.open_profile(app, profile_id, actor)` mở theo đúng các bước kiểm tra (đĩa, proxy hoặc IP máy, màn
   hình). Profile đang chạy thì lệnh này không làm gì. Sau đó `runtime.wait_running(profile_id)` chờ "Đang chạy": mở lỗi thì
   raise `LaunchError` với đúng lý do ở ô trạng thái.
2. **Chạy việc qua `submit_on`.** `runtime.submit_on(profile_id, action, timeout)` chạy `action(context)` trên luồng trình duyệt
   và trả `concurrent.futures.Future`.
   - Mỗi profile chạy một action một lúc; action sau chờ đến lượt, thời gian chờ tính vào `timeout`.
   - Quá `timeout`: `TimeoutError`, trình duyệt vẫn mở.
   - Bấm "Tắt", đóng cửa sổ, trình duyệt chạy ngầm bị dừng, hay app tắt: `ProfileClosed`.
   - Profile không chạy: `ProfileNotRunning` ngay khi gọi.
3. **Không chặn luồng trình duyệt.** Trong `action` chỉ `await` (Playwright async). Đọc database, đọc XPath, gọi HTTP đồng bộ
   thì làm **trước** khi gọi `submit_on`, rồi truyền giá trị vào action. Không gọi `wait_running` hay `.result()` bên trong
   action.
4. **Không chặn request.** `.result()` chờ cho tới khi action xong. Gọi từ route đồng bộ (`def`, FastAPI chạy trong threadpool)
   với `timeout` ngắn, hoặc từ một luồng nền của module rồi báo kết quả sau.

Không có quyền riêng cho `submit_on`: module tự khai báo và tự kiểm tra quyền của nó.

## Chạy việc sau khi người dùng mở profile

`browser.register_after_open(hook)`: `hook(app, profile_id)` chạy trong một luồng riêng ngay sau khi **người** bấm Mở hoặc "Mở
đã chọn" (lệnh mở có `actor`). Module tự mở profile (`actor=None`) thì không có hook nào chạy. Hook tự chờ `wait_running` nếu cần,
không được raise (lỗi chỉ ghi log, việc mở không bao giờ hỏng vì hook). Hook nhận `app`, nên đăng ký một lần mỗi tiến trình là
đủ cho mọi app. Ví dụ: `muse-login` đăng nhập muse.ai cho Gmail của profile và lưu cookie (`SPEC-muse-login.md`, giả định 6).

## XPath

Lấy giá trị theo mã bằng `get_xpath(db, mã)` (xem README → XPath), rồi dùng `page.locator("xpath=" + giá trị)`. Mã thiếu thì
`XPathNotFound`, nên đọc mọi mã cần dùng trước khi mở trình duyệt để báo lỗi sớm (`get_xpaths` báo đủ danh sách mã thiếu).

## Module mẫu

Một service đầy đủ: mở profile (nếu chưa chạy), vào một trang, bấm một phần tử theo mã XPath nếu có, rồi trả tiêu đề trang.
`tests/integration/browser_runtime/test_docs_sample.py` chạy đúng đoạn code này với launcher giả, nên sửa đoạn mẫu mà làm hỏng
nó thì gate đỏ.

```python
# sample-module: app/modules/<id>/service.py
from typing import Any

from fastapi import FastAPI

from app.modules.browser_runtime import service as browser
from app.modules.xpaths.service import get_xpath


def read_title(
    app: FastAPI,
    profile_id: int,
    url: str,
    *,
    click_code: str | None = None,
    actor: str | None = None,
) -> str:
    """Mở profile nếu chưa chạy, vào `url`, bấm phần tử của mã XPath (nếu có), trả tiêu đề trang."""
    xpath = None
    if click_code is not None:
        with app.state.sessionmaker() as db:
            xpath = get_xpath(db, click_code)  # đọc trước, ngoài luồng trình duyệt

    runtime = browser.runtime_of(app)
    browser.open_profile(app, profile_id, actor)  # đang chạy thì không làm gì
    runtime.wait_running(profile_id, timeout=90)

    async def action(context: Any) -> str:
        page = context.pages[-1] if context.pages else await context.new_page()
        await page.goto(url)
        if xpath is not None:
            await page.locator("xpath=" + xpath).click()
        return await page.title()

    return runtime.submit_on(profile_id, action, timeout=60).result()
```

## Test

- **Unit và integration:** dùng `FakeLauncher` trong `tests/support/browser.py`. Mỗi trình duyệt giả có một `FakeContext`:
  - `pages`, `new_page()`;
  - `FakePage.goto(url)` ghi lại url vào `visited`; `title()` lấy từ `FakeLauncher(titles={url: tiêu đề})`;
  - `locator(selector).click()` / `.fill(value)` ghi vào `page.actions`.

  Không có DOM giả: kiểm tra module đã vào đúng trang và bấm đúng selector, không kiểm tra trang phản hồi ra sao.
- Gắn launcher giả vào app như fixture `runtime_app` trong `tests/integration/browser_runtime/conftest.py`
  (`app.state.browser_launcher_factory = lambda: launcher`).
- **Linux:** test với Camoucat thật chạy trong image test (`tests/linux/`), không có mạng ngoài: dựng server tạm trên
  `127.0.0.1` như `tests/linux/test_browser_runtime.py`.
