# Plan D38: nhập Gmail kèm mã và cookie Muse, đăng nhập Muse bằng cookie trước

Spec: `SPEC-amend-d38.md`. Người dùng duyệt ngày 2026-12-26 cả 6 đề xuất và nói "duyệt làm tất cả các task". Danh sách task:
`tasks/d38-todo.md`.

## Hai pha (đề xuất 6 của spec)

- **Pha A**: chỉ module `gmail-accounts` (mục 1–4 của spec, cùng hợp đồng `untried_cookies` / `record_cookie_try`). Không chạm
  `muse_login`.
- **Pha B**: `muse_login` (mục 5). Pha này chỉ bắt đầu khi phiên "login-cookie-first" đã commit phần của nó
  (`SPEC-amend-login-cookie-first.md`: thử cookie Muse đã lưu trước mật khẩu). D38 xây lên trên. Thứ tự đăng nhập sẽ là: phiên
  đang có → cookie đã lưu → cookie đi kèm (nếu chưa thử) → mật khẩu. Lúc tới Pha B mà phiên kia chưa commit thì hỏi người dùng.

## Thứ tự phụ thuộc

```
T1 cột + model ──┬─> T3 đọc dòng 4 cột ──> T4 nhập (thêm mới, cập nhật) ──┐
T2 đọc cookie ───┘                                                        ├─> CP-A (gate)
T1 ──> T5 panel Thêm/Sửa + panel Đăng nhập ────────────────────────────────┤
T1 ──> T6 bảng danh sách: bỏ 2 cột, cột Cookie + nút sao chép ──────────────┤
T1 + T2 ──> T7 hợp đồng untried_cookies / record_cookie_try ────────────────┘
CP-A ──> [phiên login-cookie-first đã commit] ──> T8 action ──> T9 service ──> T10 Linux test ──> T11 tài liệu + e2e ──> CP-B ──> T12 bench
```

T2 không phụ thuộc gì. T5, T6, T7 chỉ cần T1 (T7 cần thêm T2). Làm tuần tự trong một phiên, theo số task.

## Quyết định kỹ thuật

- **Cột mới** (migration `0016_gmail_cookie`, `ALTER TABLE ADD COLUMN` thuần của SQLite như `0015`, không dựng lại bảng):
  `extra_code_encrypted TEXT ''`, `cookies_encrypted TEXT ''`, `cookie_state VARCHAR(8) ''` có CHECK, `cookie_tried_at DATETIME`
  được để trống. Test `test_models_match_migrations` bắt lệch giữa model và migration.
- **Cookie lưu nguyên văn** (mã hóa). `cookie_text.parse(text) -> list[Cookie]` là logic thuần, dùng lúc nhập (để báo lỗi) và
  lúc đăng nhập. Mỗi cookie ra đúng dạng Playwright `add_cookies` nhận: có `domain` và `path`, hoặc với `__Host-` thì
  `url="https://muse.ai/"`.
- **Dòng 4 cột**: `parse_line` rẽ nhánh khi `line.count("|") >= 3`. Nhánh 2 cột giữ nguyên code hiện có, nên test cũ không đổi.
  `ParsedAccount` thêm `code=""` và `cookie=""` có mặc định, để code đang gọi `ParsedAccount(email, password)` vẫn chạy.
- **Cập nhật Gmail đã có**: `import_accounts` nạp các Gmail trùng email trong một câu `select`. Dòng có mã hoặc cookie thì ghi đè
  những cột dòng đó có (cookie mới thì `cookie_state="untried"`, `cookie_tried_at=None`) và đếm `updated`. Nếu không thì đếm
  `duplicates` như hôm nay. `added_ids` không đổi, nên D34 (`after_import`) chỉ nhận Gmail mới.
- **Bảng danh sách**: `gmail_page` (route) giải mã cookie của các dòng trên trang, **chỉ khi** người xem có `gmail.reveal`, rồi
  đưa vào context là `cookies: dict[int, str]`. `_row.html` hiện 16 ký tự đầu, một `<span hidden id="gmail-cookie-{id}">` chứa
  bản đầy đủ, và nút `data-copy="#gmail-cookie-{id}"` (JS sao chép đã có, không thêm JS). Người không có quyền: `has_cookie` →
  "Có".
- **Hợp đồng** `untried_cookies(cipher, account)` trả `[]` khi không có cookie, khi đã thử, hoặc khi đọc không ra (dữ liệu cũ
  hỏng, không raise). `record_cookie_try(db, gmail_id, worked)` ghi `used`/`dead` và giờ thử; Gmail không còn thì thôi.
- **Pha B**: `LoginPlan.seed` đi cạnh `stored_cookies` của phiên kia. Bước cookie đi kèm chạy sau `_try_stored`. Hai đường
  thất bại thì gỡ đúng cookie vừa nạp bằng `context.clear_cookies(name=, domain=, path=)` (Playwright 1.62 có bộ lọc), rồi
  `goto` lại và điền mật khẩu. Kết quả thử đi ra theo `LoginResult.seed_outcome`, và theo `LoginFailed.seed_outcome` khi lỗi.
- **Gate chạy ở worktree riêng** (tách rời, ở `chat-scratch/…/d38/gate`, đường dẫn ASCII), tại SHA của commit. Lý do: worktree
  ticket đang chứa thay đổi chưa commit của phiên kia, và đường dẫn có dấu tiếng Việt làm hỏng 2 test fingerprint. Trong worktree
  ticket chỉ chạy test theo module.
- **Commit chỉ theo pathspec** (`git commit <các file của task>`), không bao giờ `git add -A`, để không cuốn file của phiên kia.

## Rủi ro và cách giảm

| Rủi ro | Cách giảm |
|---|---|
| Phiên kia commit file của D38 cùng lúc, hoặc chạy `ruff format .` đổi file của D38 | Commit sau mỗi task; trước mỗi commit xem `git status` và `git diff` file của mình |
| Xung đột với D35 Sửa đổi 1 ở `routes.py`, `service.py`, panel nhập khi merge vào bench | Giữ sửa ở `import_submit` thật nhỏ (chỉ câu toast); gặp xung đột thì dừng hỏi |
| Ổ D còn 2,5 GB: không build được image test Linux | Như D34/D35: viết test Linux (T10), không chạy được thì ghi rõ trong báo cáo |
| Cookie bên bán chỉ có `.facebook.com`, muse.ai vẫn 401 | Rơi về mật khẩu, ghi `dead`; soát thật ở T12, hỏi trước |

## Điểm kiểm tra

- **CP-A** sau T7: gate đầy đủ xanh ở worktree gate; e2e chưa chạy.
- **CP-B** sau T11: gate đầy đủ xanh; xem lại spec đã khớp code chưa.
- **T12**: bench theo quy tắc một bench (lock, merge `--no-ff` vào local `main`, restart, e2e, nhả lock). Một lần đăng nhập Meta
  thật chỉ chạy khi người dùng đồng ý (câu hỏi mở 5).
