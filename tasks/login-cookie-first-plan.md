# Plan: đăng nhập Muse thử cookie đã lưu trước

Spec: `SPEC-amend-login-cookie-first.md` (đã duyệt 2026-12-26). Todo: `tasks/login-cookie-first-todo.md`.

## Hướng làm

Một thay đổi dọc, ba lớp: trang giả trong test, `actions.login`, `service._login_plan`. Mọi đường đăng nhập
(`_refresh` của hook mở tay, `_log_in`/`ensure_cookies`, `_step_login` của recovery) đều qua `_login_plan` + `actions.login`,
nên sửa hai chỗ đó là đủ; không đụng `browser_runtime/service.py`.

## Thứ tự và phụ thuộc

1. **Trang giả biết `add_cookies`** (không phụ thuộc ai). `MuseContext.add_cookies(list)` thêm vào `site.cookies`; site có thể
   khai "cookie tên X thì `/api/session` trả 200" để mô phỏng cookie sống/hết hạn; có thể bắt nó raise `PlaywrightError`.
2. **`actions.login`** (cần 1): `LoginPlan.stored_cookies`, `_try_stored`, thứ tự 200 → nạp → điền.
3. **`service._login_plan`** (cần 2): đọc `read_cookies`, nuốt lỗi giải mã (coi như rỗng). Recovery không cần đổi: sau
   `_forget_cookies` thì `read_cookies` trả rỗng.
4. **Tích hợp** (cần 3): test qua `ensure_cookies`, `run_after_open`, recovery; log không lộ cookie.
5. **Ghi chú spec cũ + gate + bench** (cần 4).

Tuần tự hết: các bước chồng lên cùng file, không có gì song song đáng làm.

## Rủi ro

| Rủi ro | Giảm |
|---|---|
| `add_cookies` của Playwright từ chối cookie có `sameSite`/`expires` lạ | bắt `PlaywrightError`, rơi về đường điền (đã có trong spec) |
| Cookie lưu đã hết hạn nhưng Muse vẫn trả 200 ngắn rồi 401 | kiểm `/api/session` đúng một lần sau `goto`, như bước kiểm hiện có; bench soát tay |
| Nạp cookie cũ làm đường điền sau đó khác đi (cookie dở dang) | spec ghi rõ không xóa trước khi điền; bench soát; nếu lỗi thật thì xin quyết (Hỏi trước: xóa cookie trình duyệt) |
| Test cũ giả định `/api/session` 401 mà không có cookie lưu | `stored_cookies` mặc định rỗng → đường cũ nguyên |

## Điểm kiểm

- Sau task 2: `uv run pytest tests/unit/muse_login -q` xanh.
- Sau task 4: `uv run pytest tests/integration/muse_login tests/unit/muse_login -q` xanh.
- Cuối: gate đầy đủ trong worktree, rồi bench theo luật một bench (lock, merge `--no-ff` vào local `main`, restart nếu cần,
  soát tay).
