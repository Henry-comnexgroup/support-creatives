# Spec: muse-recovery — một hàm cho mỗi loại lỗi Muse, gom chuỗi hành động chữa lỗi

Module id: `muse-login` (mở rộng, không tạo module mới; xem `CAPABILITY-MAP.md`). Phụ thuộc như `SPEC-muse-login.md`.
Trạng thái: **đã duyệt** 2026-12-26. Plan: `tasks/muse-recovery-plan.md`, task: `tasks/muse-recovery-todo.md`.

## Objective

Hiện `reset_agent`, `logout`, `ensure_cookies` là các hàm rời; ai muốn chữa một lỗi Muse phải tự nối chúng. Người dùng muốn
**mỗi loại lỗi có một cái tên và một hàm riêng**, bên trong là chuỗi hành động chữa lỗi đó. Sau này có lỗi mới thì thêm một tên
và một chuỗi theo đúng khuôn này, không sửa chỗ khác.

Loại lỗi đầu tiên (người dùng chưa bắt được lỗi thật, nên tên do đề xuất, đổi được trước khi duyệt):

| Tên loại lỗi | Ý nghĩa | Chuỗi chữa |
|---|---|---|
| `muse_session_broken` | Phiên Muse của Gmail hỏng: đăng nhập lại thường không gỡ được | 1. reset agent → 2. đăng xuất → 3. xóa cookie trình duyệt → 4. đăng nhập lại |

**v1 chỉ có hàm.** Chưa gắn vào lỗi tự động nào (như `logout` và `reset_agent` ở D32); chạy tay qua CLI
`python -m app.tools.muse recover --kind muse_session_broken --email ...` để thử trên bench. Khi người dùng bắt được lỗi thật,
việc nối lỗi với tên là một dòng trong `muse-bridge` (ngoài phạm vi spec này).

### Giả định (sửa ngay nếu sai)

1. Một "loại lỗi" = một tên (chuỗi `snake_case` tiếng Anh) + một chuỗi bước có thứ tự. Không có điều kiện rẽ nhánh trong chuỗi.
2. Bước 1 và 2 cần Gmail đang đăng nhập Muse (như `reset_agent`, `logout` hiện nay). Nếu chưa đăng nhập thì chuỗi dừng ở
   bước 1 với `NotLoggedIn` — đúng câu trả lời người dùng "dừng và báo bước". Lỗi cần chữa khi **không** đăng nhập được sẽ là
   loại lỗi khác, chuỗi khác (không có bước reset/logout).
3. Reset agent xóa dữ liệu agent trên Muse, không hoàn tác (đã ghi trong `SPEC-muse-login.md`). Người dùng chốt 2026-12-26: khi hàm của `muse_session_broken` được gọi, reset chạy tự động, không hỏi thêm.
4. "Xóa cookie trình duyệt" = cả cookie trong browser context của profile **và** cookie Muse đã lưu trong DB (người dùng chọn "Cả hai").
   Xóa **mọi** cookie của context, kể cả cookie Google. Vì bước 4 đăng nhập lại bằng email + mật khẩu của Gmail nên không cần Google.
5. Chỉ một việc tại một thời điểm cho mỗi Gmail: cả chuỗi giữ một khóa Gmail (`_gmail_lock`) từ bước 1 đến 4, không nhả giữa các bước.
6. Cả chuỗi chạy trên một lần mở trình duyệt của profile (`_profile_open` một lần), không mở đóng bốn lần.

## Tech Stack

Python 3.13, FastAPI, SQLAlchemy, Playwright (Camoucat) qua `runtime.submit_on`, pytest, ruff. Không thêm thư viện.

## Commands

```
Test:   uv run pytest tests/unit/muse_login tests/integration/muse_login -q
Lint:   uv run ruff check . && uv run ruff format --check .
Chạy tay: docker compose exec app python -m app.tools.muse recover --kind muse_session_broken --email a@gmail.com
```

(Cổng kiểm của dự án theo `CLAUDE.md`; thêm lệnh cụ thể khi lập plan.)

## Project Structure

```
app/modules/muse_login/recovery.py   → MỚI: bảng loại lỗi → chuỗi bước; hàm chạy chuỗi; tên bước
app/modules/muse_login/actions.py    → thêm clear_browser_cookies(context) (không cần XPath)
app/modules/muse_login/service.py    → thêm recover(app, gmail_id, kind, on_stage); tách logout/reset/login thành
                                        bản "đã giữ khóa" để chuỗi gọi lại mà không khóa hai lần
app/modules/muse_login/errors.py     → thêm RecoveryFailed(step, reason)
app/tools/muse.py                    → thêm hành động `recover --kind`
tests/unit/muse_login/test_recovery.py, tests/integration/muse_login/test_recover.py
```

## Code Style

Khuôn để thêm loại lỗi mới: chỉ một dòng trong bảng, không viết hàm mới trừ khi cần bước mới.

```python
# recovery.py
STEPS = {  # tên bước → (nhãn hiện cho người dùng)
    "reset_agent": "reset agent",
    "logout": "đăng xuất",
    "clear_browser_cookies": "xóa cookie trình duyệt",
    "login": "đăng nhập lại",
}

RECOVERIES: dict[str, tuple[str, ...]] = {
    "muse_session_broken": ("reset_agent", "logout", "clear_browser_cookies", "login"),
    # "muse_other_error": ("logout", "login"),   ← lỗi sau này chỉ thêm dòng như vậy
}
```

```python
# service.py
def recover(app, gmail_id, kind, on_stage=None) -> None:
    """Chữa lỗi `kind` của Gmail. Errors: UnknownErrorKind, NotEligible, RecoveryFailed(step)."""
```

Thông báo tiếng Việt như phần còn lại của module; log chỉ ghi gmail id, profile id, tên loại lỗi, tên bước; không ghi
email, cookie, mật khẩu.

## Testing Strategy

- **Unit** (`tests/unit/muse_login/test_recovery.py`): mọi tên trong `RECOVERIES` chỉ dùng bước có trong `STEPS`; chuỗi
  `muse_session_broken` đúng thứ tự; `kind` lạ → `UnknownErrorKind`; bước lỗi → `RecoveryFailed` mang tên bước; các bước sau
  không chạy. `clear_browser_cookies` xóa hết cookie của context giả.
- **Integration** (`tests/integration/muse_login/test_recover.py`, trình duyệt giả như `test_logout.py`): chuỗi chạy đủ bốn bước
  trên một lần mở profile; Gmail kết thúc `live` với cookie mới; Gmail chưa đăng nhập → dừng ở `reset_agent`, DB không đổi
  ngoài `login_failed` kèm tên bước; hai `recover` cùng Gmail không chạy song song.
- **Bench/e2e**: chạy tay bằng CLI một lần trên Gmail thật còn lượt (sau khi người dùng duyệt); không e2e khi đang phát triển.

## Boundaries

- Always: bước chạy tuần tự, dừng ngay tại bước lỗi; ghi trạng thái `login_failed` với `state_message` = `"<tên bước>: <lý do>"`;
  giữ khóa Gmail suốt chuỗi; chạy cổng (pytest + ruff) trước khi commit.
- Ask first: thêm loại lỗi mới ngoài `muse_session_broken`; nối loại lỗi vào lỗi tự động của `muse-bridge`; tự thử lại cả chuỗi;
  đổi hành vi `logout`/`reset_agent`/`login` đang có.
- Never: tự gọi `recover` từ luồng tự động ở v1; ghi cookie/mật khẩu/email vào log; push `main`. (Gọi `recover` là đã chấp nhận reset agent; không hỏi thêm.)

## Success Criteria

1. `service.recover(app, gmail_id, "muse_session_broken")` thực hiện đúng: reset agent → đăng xuất → xóa cookie context + DB →
   đăng nhập lại, và trả về khi Gmail ở trạng thái `live` với cookie mới.
2. Bước nào lỗi: chuỗi dừng, bước sau không chạy, `RecoveryFailed.step` là tên bước, Gmail ghi `login_failed` kèm tên bước.
3. `kind` không có trong bảng → `UnknownErrorKind`, không mở trình duyệt.
4. Thêm loại lỗi mới chỉ cần một dòng trong `RECOVERIES` (một test dùng loại lỗi giả chứng minh điều này, không đổi `recover`).
5. CLI `recover` in từng bước và kết quả; không in cookie hay mật khẩu.
6. Gate xanh: pytest các thư mục `muse_login` + ruff; không test cũ nào đổi hành vi.

## Open Questions

1. Tên loại lỗi: giữ `muse_session_broken` (đã duyệt).
2. Khi bắt được lỗi thật: dấu hiệu nhận biết (trường nào trong job lỗi của tool-muse, hoặc câu chữ nào của Muse) để tôi nối vào
   `muse-bridge.classify`. Chưa cần cho v1.
3. Bước 4 lỗi thì Gmail ở `login_failed` (đã duyệt).

## Câu trả lời của người dùng (2026-12-26)

- Loại lỗi: chưa gặp lỗi thật; tôi đề xuất tên, sau này nối khi bắt được lỗi.
- Xóa cookie: cả trong trình duyệt và trong DB.
- Bước giữa chừng lỗi: dừng và báo bước, ghi Gmail `login_failed` kèm tên bước, không tự thử lại.
