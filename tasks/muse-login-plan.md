# Plan: muse-login

Spec: `SPEC-muse-login.md` (đã duyệt 2026-12-25, D32; 4 câu hỏi mở đã trả lời cùng ngày).
Danh sách task: `tasks/muse-login-todo.md`. Nhánh `vu-diep/select-gmail-per-chat` (worktree `porgy`, ticket "Select gmail per
chat"), đưa lên `origin/main` mới nhất ở T0.

## Overview

Module `muse-login` gồm ba việc trên trình duyệt Camoucat của profile:

- đăng nhập muse.ai và lưu cookie đã mã hóa: `ensure_cookies`, `start_login` chạy nền, và tự chạy sau khi người dùng bấm Mở profile
  (`_start_login`);
- đăng xuất: `logout`;
- reset agent: `reset_agent`.

Đăng xuất và reset chỉ là hàm, chưa nơi nào gọi; sau này luồng tự động gọi khi bắt được trạng thái lỗi. Module có một bảng mới
(`muse_accounts`, migration `0012`), không có màn hình, không có quyền, không thêm thư viện. Có thêm một lệnh dev
`python -m app.tools.muse` để soát trên bench.

## Dependency graph

```
T0 nhánh + spec
 │
 ├─> T1 khung module + bảng ──┐
 └─> T2 logic thuần ──> T3 trang giả + action đăng nhập ──┴─> T4 ensure_cookies ─> T5 _start_login + start_login
                                                                                     │
                                                    ┌────────────────────────────────┘
                                                    ├─> T6 đăng xuất ─> T7 reset ─┬─> T8 lệnh dev + README
                                                    │                            └─> T9 test Linux (Camoucat thật)
                                                    └──────────────────────────────────────> T10 soát trên bench
```

T1 và T2 không phụ thuộc nhau. T6 và T7 cùng sửa `actions.py` và `service.py`, nên làm lần lượt. T8 và T9 độc lập với nhau.

## Quyết định kiến trúc

- **Nhánh (T0):** nhánh hiện tại không có commit riêng; `origin/main` đã đi trước 18 commit và đã dùng D26–D31, migration
  `0010`–`0011`. Vì vậy quyết định Muse là **D32**, migration là **`0012_muse_login`**. Commit spec trước rồi rebase lên
  `origin/main` (theo luật một bench: nhánh ticket cắt từ `origin/main`, không từ `main` local).
- **Thư mục module:** `git mv app/modules/login app/modules/muse_login` để giữ lịch sử code của người dùng. Các bước đăng nhập
  của người dùng (mã XPath, thứ tự, chờ) giữ nguyên; chỉ bỏ `random.choice` và nhận đúng Gmail được yêu cầu.
- **Không phụ thuộc ngược:** `browser_runtime` thêm `register_after_open(hook)` cùng kiểu `register_close_note`. `_start_login`
  giữ tên và luồng riêng, chạy các hook đã đăng ký, và chỉ chạy khi `actor` có giá trị (người bấm Mở). `muse_login.register`
  đăng ký `run_after_open`.
- **Kiểm phiên bằng `fetch` trong tab** (`page.evaluate`), không bằng `context.request`, để request đi qua proxy của profile
  (D8, D19). Lỗi "execution context destroyed" khi trang đang chuyển thì thử lại tới hết hạn.
- **`actions.py` chỉ có `await`.** Mọi action nhận `base_url` (mặc định `https://muse.ai`) để test Linux trỏ về server tạm.
  `service.py` lo khóa, database, XPath, mở/đóng profile. Lỗi không thấy phần tử nêu **mã** XPath, không nêu giá trị.
- **Khóa theo Gmail:** một `threading.Lock` cho mỗi `gmail_id`, giữ trong một dict có khóa riêng. Lời gọi đăng nhập thứ hai chờ
  khóa, thấy `live` thì trả cookie, đúng "dùng kết quả của lần đầu".
- **`_profile_open`** (context manager): mở với `actor=None` nếu chưa chạy, `wait_running(90)`. Nếu tự mở thì tự đóng, và chờ đóng
  xong (tối đa 30 giây), để việc kế tiếp trên cùng profile không gặp trạng thái "Đang tắt".
- **Test:** trang muse.ai giả nằm riêng ở `tests/support/muse_browser.py`, cắm qua `FakeLauncher(context_factory=...)` có sẵn.
  `FakeContext` dùng chung không đổi, nên test của module khác không bị ảnh hưởng. Ngữ nghĩa thật của Playwright (`wait_for`,
  `is_enabled`, nhiều phần tử khớp, `inner_text`, `fetch`) kiểm ở T9 bằng Camoucat thật.
- **Lệnh dev** `app/tools/muse.py` dựng app bằng `create_app()` rồi dùng runtime riêng của tiến trình đó. Profile phải đang tắt
  trên trang profile. Lệnh in từng bước, không in cookie hay mật khẩu.
- Không thêm biến môi trường. Các thời gian chờ (10 giây mỗi phần tử, 15 giây kiểm sau khi bấm, 60 giây chờ đăng nhập) là hằng
  trong `actions.py`.

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| `/api/session` của muse.ai không như TOOL-MUSE ghi (đường, mã trả về) | Cao | Gom vào một hàm `session_status`; T10 soát thật; sai thì sửa hàm đó và spec |
| `fetch` trong tab hỏng khi trang đang chuyển sau lúc bấm đăng nhập | Vừa | Thử lại tới hết hạn; kịch bản "context destroyed" có test ở T3 |
| `settings.button_reset` khớp cả nút "Reset Muse" phía sau hộp xác nhận | Cao | Lấy phần tử cuối; T9 kiểm với hai nút khớp; T10 thu hẹp giá trị trên bench |
| Đóng rồi mở lại ngay cùng profile gặp "Đang tắt" | Vừa | `_profile_open` chờ đóng xong; test ở T4 |
| `_start_login` chen vào lần module tự mở rồi đăng nhập lại sau khi đăng xuất | Cao nếu sai | Chỉ chạy khi có `actor`; test ở T5 và T6 |
| Lệnh dev chạy khi profile đang mở trên server | Thấp | Camoucat không mở được thư mục đang dùng → lỗi mở rõ ràng; README ghi rõ |
| Soát trên bench là việc thật: reset xóa agent, đăng xuất làm mất phiên của một Gmail thật | Vừa | Hỏi bạn chọn Gmail trước T10 |
| Rebase ở T0 xung đột `CAPABILITY-MAP.md` | Thấp | Sửa tay, giữ cả D26–D31 của `origin/main` và mục D32 |

## Checkpoint

- **Sau T5:** gate xanh (`ruff check`, `ruff format --check`, `pytest --cov` ≥ 80%); phần đăng nhập đạt success criteria 1–6 với
  launcher giả.
- **Sau T9:** gate và test Linux xanh; mọi success criteria 1–10 có test.
- **Sau T10:** đã soát trên bench với Gmail thật; báo bạn xem gì trên bench. PR từ nhánh ticket sang `origin/main` khi bạn bảo.
