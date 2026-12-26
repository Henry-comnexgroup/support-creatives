# Implementation Plan: sửa đổi D34 — thêm Gmail là xong (support-creatives)

Spec: `SPEC-amend-d34.md` (đã duyệt 2026-12-25, cả bảy câu theo đề xuất). Bản đồ: `CAPABILITY-MAP.md` (D34). Chi tiết từng task:
`tasks/d34-todo.md`. Trạng thái: **đã duyệt** ngày 2026-12-25 (người dùng: "duyệt chạy tất cả các task"). Spec đổi thì sửa plan trước khi làm.

Plan nằm ở file riêng (không dùng `tasks/plan.md`), như các nhánh trước, để không đụng file của nhánh khác khi gộp vào `main` của
bench.

## Overview

Worktree `xu-ly-gmail-voi-profile-proxy`, nhánh `vu-diep/xu-ly-gmail-voi-profile-proxy` cắt từ `origin/main` (`26039a6`). Không
migration, không thư viện mới. Bốn phần, mỗi phần để lại hệ thống chạy được:

- **Phase 1** (Task 1–5): Gmail đã có (như Gmail người dùng vừa thêm) có profile + proxy bằng một nút ở bảng Gmail. Phần này giải
  quyết ngay việc người dùng đang vướng.
- **Phase 2** (Task 6–10): form "Thêm tài khoản" tự tạo profile và gắn proxy (tự chọn có kiểm sống, chọn trong kho, dán mới, không
  gắn); các ô phụ thu gọn.
- **Phase 3** (Task 11–14): nhập danh sách tự tạo profile; xóa Gmail xóa luôn profile riêng.
- **Phase 4** (Task 15–16): tài liệu, e2e, soát trên bench (bench `main` có Muse: kiểm Gmail mới hiện trong bộ chọn chat).

Một PR từ nhánh này vào `origin/main` khi xong (push chỉ khi người dùng đồng ý).

## Architecture Decisions

### Chỗ gắn ở `gmail-accounts`, phần việc ở `profiles`

- `gmail-accounts` có `AccountExtension` và `register_extension()` (như `register_usage_counter`), **không import** `profiles`.
  Mỗi phần của hợp đồng được thêm ở task cần nó (Task 2 cột + thanh chọn nhiều, Task 5 lọc, Task 7 form, Task 11 nhập, Task 13 xóa)
  và được test bằng một phần gắn giả trong `tests/integration/gmail_accounts/`, không cần `profiles`.
- Route của `gmail-accounts` chỉ gọi phần gắn khi người gọi có quyền của nó (`request.state.permissions`): `view_permission` cho
  cột và lọc, `manage_permission` cho form, nhập, xóa kèm. Template dùng `can(...)` để ẩn; server vẫn kiểm.
- `profiles` dựng `AccountExtension` ở `app/modules/profiles/gmail_extension.py` và đăng ký trong `profiles.register()`. Hook gỡ
  đăng ký đặt vào `app.state.shutdown_hooks` như `browser_runtime` (test tạo nhiều app).
- Test ranh giới: đọc mã nguồn `app/modules/gmail_accounts/**/*.py`, không có `app.modules.profiles` (Task 2).

### Logic tự tạo ở `profiles/autosetup.py`, không sửa `profiles/service.py`

- Bench `main` (nhánh Muse) đã sửa dòng import và thêm `gmail_profiles()` ở `profiles/service.py`. Code mới nằm ở file mới để
  merge vào bench không xung đột. `autosetup.py` gọi `create_profile`, `proxy_users`, `taken_gmail_ids` có sẵn.
- `pick_proxies(candidates, count)` là hàm thuần: lọc VN, sắp (số profile dùng, độ trễ, `id`), chia đều trong lượt bằng cách cộng
  số lần đã gắn trong lượt vào "số profile dùng" rồi sắp lại sau mỗi lần chọn (heap).
- Ứng viên: `proxies.service.alive_proxies(db)` (trạng thái `ok`) + một truy vấn đếm `Profile.proxy_id` theo nhóm trong
  `autosetup`. Lọc VN nằm ở `autosetup` (luật của D34), không ở `proxies`.
- `free_name(db, email)`: email cắt còn 100 ký tự; trùng `name_key` thì thử ` (2)`, ` (3)`… (cắt phần trước hậu tố cho vừa 100),
  giống `_copy_name`.
- Tạo nhiều profile: mỗi Gmail một `create_profile` (mỗi cái một commit). Một Gmail lỗi (Gmail đã có profile do người khác vừa gắn,
  fingerprint lỗi) thì ghi vào kết quả rồi đi tiếp. Fingerprint lấy từ `app.state.fingerprint_generator` như route profile (test
  dùng `FakeGenerator`).

### Kiểm sống cho việc trên một Gmail

- `async def pick_live(state, candidates)` ở `autosetup`: lấy 3 ứng viên đầu, `checker.check` cùng lúc (`asyncio.gather`),
  `apply_check_result` cho cả 3 (trong threadpool), trả proxy đứng đầu mà sống, không có thì `None`. Chờ tối đa một
  `SC_PROXY_CHECK_TIMEOUT`.
- Route có kiểm sống là `async def`, phần database chạy bằng `run_in_threadpool` với `state.sessionmaker()`, giống
  `proxies.routes.create`. Nút có `hx-disabled-elt="this"` và chỉ báo đang chạy có sẵn.
- Test dùng máy chủ thử có sẵn ở `tests/support/proxies.py` (ip echo, http proxy) và fixture `checking`; proxy "chết" là cổng đã
  đóng.

### Form thêm Gmail

- `POST /gmail` thành `async def`. Thứ tự: đọc form → `validate_new()` của Gmail (mới, `_clean` không lưu) → `ext.prepare()` (dò
  loại / kiểm proxy dán, có thể ném `ExtFormError`) → gộp lỗi, có lỗi thì trả panel 422, **chưa lưu gì** → `create_account` →
  `ext.after_create()` → toast gộp các ghi chú. Tạo profile lỗi thì Gmail vẫn còn, toast cảnh báo, bảng có nút "Tạo profile".
- Phần "Profile và proxy": ô `auto_profile` (mặc định bật), radio `proxy_mode` = `auto` | `pick` | `paste` | `none`, ô ẩn
  `proxy_id` (bộ chọn proxy có sẵn của form profile, `/profiles/_proxy-options`), ô `proxy_line`. `paste` cần `proxies.manage`
  (không có mà gửi lên → 403). Tắt `auto_profile` thì `app.js` khóa các ô (thuộc tính `disabled`, nên không gửi lên).
- Proxy dán: `proxies.parsing.parse_line(line, AUTO)`; tìm proxy có sẵn theo (host, cổng, tên đăng nhập[, loại]) bằng hàm mới
  `proxies.service.find_existing()`; không có và loại `auto` → `detect_scheme`; có loại → lưu bằng `create_proxy` rồi `check` +
  `apply_check_result`.
- "Thông tin khác": `<details>` gói các ô phụ, có `open` khi một ô trong đó có lỗi. Form sửa không đổi.

### Nhập danh sách và xóa

- `import_accounts` trả thêm `added_ids` (theo thứ tự dòng). Route gọi `ext.after_import(ctx, added_ids, form)` khi ô của phần gắn
  bật; `profiles` tạo profile cho từng id bằng `pick_proxies` (trạng thái đã lưu). Kết quả thêm dòng "Tạo N profile; M chưa có
  proxy" qua danh sách ghi chú.
- Xóa: `ext.before_delete(ctx, account)` → `DeletePlan`: `allow` (không thuộc profile), `refuse(reason)` (profile chung, thiếu
  quyền, profile đang mở) hoặc `also(label, run)` (xóa profile riêng trước rồi xóa Gmail). `delete_account`/`delete_many` của Gmail
  vẫn từ chối khi `usage_count` > 0, nên `run` phải chạy trước. Câu xác nhận ở dòng lấy từ `RowInfo.delete_confirm` (Task 3 đã có
  `rows()`); thanh chọn nhiều có câu chung.
- Profile riêng = profile chỉ giữ đúng Gmail này (không cờ, không cột). `profiles.delete_profile` đã kiểm guard (đang mở) và xóa
  thư mục.

## Task List

### Phase 1: Gmail đã có → profile + proxy bằng một nút

- [x] Task 1: `autosetup`: chọn proxy, tên profile, tạo profile cho nhiều Gmail
- [x] Task 2: `gmail-accounts`: chỗ gắn cột và thanh chọn nhiều; test ranh giới
- [x] Task 3: `profiles`: cột Profile, "Tạo profile", "Tạo profile đã chọn"
- [x] Task 4: `profiles`: "Gắn proxy" cho profile chưa có proxy
- [x] Task 5: Lọc "Profile: Có / Chưa có" ở bảng Gmail

### Checkpoint 1: sau Task 1–5

- [x] Gate xanh; ở `/gmail`, Gmail chưa có profile bấm "Tạo profile" là có profile + proxy sống (test integration)

### Phase 2: thêm Gmail là xong

- [x] Task 6: Kiểm sống 3 proxy đầu cho việc trên một Gmail
- [x] Task 7: `gmail-accounts`: chỗ gắn của form thêm (`prepare`, `after_create`), route thêm thành async
- [x] Task 8: `profiles`: phần "Profile và proxy" (Tự chọn, Chọn trong kho, Không gắn)
- [x] Task 9: Lựa chọn "Dán proxy mới"
- [x] Task 10: Thu gọn ô phụ vào "Thông tin khác"

### Checkpoint 2: sau Task 6–10

- [x] Gate xanh; chỉ gõ email + mật khẩu → Gmail + profile + proxy sống; bốn lựa chọn proxy chạy đúng; test trình duyệt của form xanh

### Phase 3: nhập danh sách và xóa

- [x] Task 11: `gmail-accounts`: chỗ gắn của nhập danh sách (`added_ids`, ô tùy chọn, ghi chú kết quả)
- [x] Task 12: `profiles`: tự tạo profile khi nhập; đo thời gian 200 dòng
- [x] Task 13: `gmail-accounts`: chỗ gắn của xóa (`DeletePlan`), từng dòng và nhiều dòng
- [x] Task 14: `profiles`: xóa Gmail kèm profile riêng

### Checkpoint 3: sau Task 11–14

- [x] Gate xanh; bộ test trên image Linux: bỏ qua theo người dùng (ổ D đầy 98%, 2026-12-26); Success Criteria 1–6 của spec có test integration tương ứng

### Phase 4: tài liệu, e2e, bench

- [x] Task 15: Tài liệu và e2e
- [ ] Task 16: Soát trên bench

### Checkpoint cuối

- [ ] Success Criteria 1–8 của spec đạt; người dùng soát trên bench bằng Gmail thật; chờ người dùng đồng ý rồi mới push và mở PR

## Thứ tự và việc làm song song

```
Task 1 ──┬── Task 3 ── Task 4 ── Task 6 ──┐
Task 2 ──┘      │                          ├── Task 8 ── Task 9
                └── Task 5    Task 7 ──────┘
Task 10 (độc lập, sau Task 7 vì cùng sửa _panel.html)
Task 11 ── Task 12      Task 13 ── Task 14      (cần Task 3)
Task 15 ── Task 16
```

Task 1 và Task 2 làm song song được (khác module, hợp đồng đã chốt ở spec). Còn lại làm nối tiếp trong một worktree, mỗi task một
commit. Không cần chia agent: tổng khoảng 14 task S–M.

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Sinh fingerprint Camoucat chậm khi nhập nhiều dòng (lần đầu nạp model mất vài giây; mỗi lần sinh chưa đo) | Med | Task 12 đo 200 dòng bằng Camoucat thật (test `linux` hoặc đo tay trong container). Quá 30 giây thì giới hạn số profile tự tạo mỗi lượt nhập (đề xuất 200) và báo "Gmail còn lại: bấm Tạo profile đã chọn"; hỏi người dùng trước khi chốt con số |
| Merge vào bench `main` xung đột (nhánh Muse sửa `profiles/service.py`, `CAPABILITY-MAP.md`, `README.md`) | Med | Không sửa `profiles/service.py`; dòng D34 trong bản đồ đặt sau D31 (bench không sửa chỗ đó), không thêm dòng vào bảng "Tài liệu"; README viết ở mục Gmail/Profile mà bench không sửa (Task 15 kiểm bằng `git diff origin/main main -- README.md`). Vẫn xung đột thì dừng và hỏi người dùng (quy tắc một bench) |
| Form thêm chờ tới 10 giây vì kiểm sống | Low | Kiểm 3 proxy cùng lúc (tối đa một lần chờ); nút bị khóa và có chỉ báo đang chạy; nhập danh sách không kiểm |
| Hai người thêm Gmail cùng lúc chọn cùng một proxy | Low | Chấp nhận: D15 cho dùng chung; lượt sau tự cân lại vì đếm số profile dùng |
| Kho proxy toàn "Chưa kiểm tra" (vừa nhập) nên không có proxy sống | Med | Câu cảnh báo chỉ cách sửa ("Kiểm tra tất cả" ở trang Proxy rồi bấm "Gắn proxy"); nút "Gắn proxy" ở bảng Gmail |
| e2e trên bench chọn Gmail giả trong bộ chọn Muse thì app đăng nhập muse.ai thật | High | e2e chỉ kiểm Gmail có trong danh sách của bộ chọn, không chọn; ghi rõ trong test |
| Xóa kèm profile làm mất thư mục dữ liệu và cookie Muse | Med | Hộp xác nhận ghi tên profile; profile đang mở thì từ chối; chỉ xóa profile giữ đúng Gmail đó; e2e chỉ xóa Gmail `e2e-…` của nó |
| Đổi `POST /gmail` sang async làm hỏng test cũ | Low | `TestClient` chạy route async như thường; test cũ chạy lại ở Task 7, không sửa kỳ vọng |

## Số đo (Task 12, 2026-12-26)

Sinh fingerprint Camoucat thật trên máy dev Windows (`fingerprint.generate("windows")` + `pack`): lần đầu 1,69 giây (nạp
model), sau đó **181,6 ms mỗi profile**. Nhập 200 dòng có tự tạo profile mất khoảng 36 giây cho fingerprint, cộng ghi database
và tạo thư mục: **quá ngưỡng 30 giây**. 5.000 dòng (giới hạn của ô dán) sẽ mất khoảng 15 phút trong một request. Task 12 chưa
đặt giới hạn; chờ người dùng chọn cách xử lý (xem Open Questions).

## Open Questions

1. ~~Nhập nhiều dòng chậm~~ — **đã chốt** ngày 2026-12-26: người dùng chọn (a), giới hạn 100 profile tự tạo mỗi lần nhập;
   Gmail còn lại dùng "Tạo profile đã chọn" (`gmail_extension.IMPORT_PROFILE_LIMIT`).
2. ~~Bộ test trên image Linux ở Checkpoint 3~~ — **đã chốt** ngày 2026-12-26: ổ D chỉ còn khoảng 2,5 GB (98%), người dùng chọn
   bỏ bước build image `test` ở Checkpoint 3, dựa vào gate trên Windows; test chỉ chạy trên Linux đợi khi D có chỗ. Image của
   app vẫn được build khi dựng lại bench ở Task 16.
