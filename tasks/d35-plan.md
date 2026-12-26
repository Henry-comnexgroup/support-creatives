# Implementation Plan: sửa đổi D35 — dán nhiều proxy và nhiều Gmail một lần (support-creatives)

Spec: `SPEC-amend-d35.md` (đã duyệt 2026-12-25, cả năm câu theo đề xuất). Bản đồ: `CAPABILITY-MAP.md` (D35). Chi tiết từng task:
`tasks/d35-todo.md`. Trạng thái: **đã duyệt** ngày 2026-12-25 (người dùng: "Duyệt làm tất cả các task"; chờ D34 thì theo dõi nhánh D34 rồi làm tiếp,
không dừng). Spec đổi thì sửa plan trước khi làm.

Plan nằm ở file riêng (không dùng `tasks/plan.md`), như các nhánh trước.

## Overview

Worktree `import-munty-email`, nhánh `vu-diep/import-munty-email`, **xếp chồng lên nhánh D34** `vu-diep/xu-ly-gmail-voi-profile-proxy`
(câu hỏi 1 của spec). Lúc viết plan, nhánh D34 mới có commit tài liệu (`7fcd42c`); D34 Task 1 đang làm, chưa commit, ở worktree
`xu-ly-gmail-voi-profile-proxy` của session khác. Không migration, không thư viện mới.

Bốn phần, mỗi phần để lại hệ thống chạy được:

- **Phase 1** (Task 1–2): làm được ngay, không cần code D34. Dòng Gmail nhận dấu cách; `/proxies` nhập "Tự nhận" lưu kết quả dò
  loại thành "Hoạt động".
- **Phase 2** (Task 3–4): cần D34 Task 1 và Task 9 đã commit. Nhập proxy có kiểm tra để dùng chung; tự chọn proxy đếm theo Gmail.
- **Phase 3** (Task 5–8): cần D34 Task 11–12 đã commit. Panel nhập có ô trạng thái, ô Proxy, bảng email → proxy.
- **Phase 4** (Task 9–11): giao diện hai ô, tài liệu, e2e, soát trên bench.

## Architecture Decisions

### Xếp chồng lên D34, theo nhịp của D34

- Nhánh này rebase lên đầu nhánh D34 mỗi khi D34 có commit mới mà task kế cần (nhánh chưa push nên rebase được). Không sửa file của
  D34 khi D34 chưa commit chúng; không chạm worktree của D34.
- Task nào cần code D34 thì ghi rõ "Phụ thuộc D34 Task N". Tới task đó mà D34 chưa có commit tương ứng thì **dừng và báo**, không
  tự viết trước phần của D34.
- Trước Task 3, 4, 5, 6, đọc lại code D34 thật (`AccountExtension`, `after_import`, `load_candidates`, `find_existing`); tên trong
  plan này lấy từ `tasks/d34-plan.md` và có thể khác một chút.
- PR: sau PR của D34. Khi PR D34 đã mở thì PR D35 nhắm vào nhánh D34, D34 merge xong thì đổi sang `main` (như PR #2–#6). Push chỉ khi
  người dùng đồng ý.

### Đọc dòng Gmail (Task 1)

- `_split` dùng regex `\s*[|:;,]\s*|\s+` (đã thử: `a@x.org  p`, `a@x.org | p`, `a@x.org||p` → `|p`, `a@x.org ||x` → `|x`, tab, `:`
  có dấu cách). Hằng `SEPARATORS` được thay bằng regex (không chỗ nào khác dùng, đã grep).
- Câu lỗi "Mỗi dòng dạng email|mật khẩu." giữ nguyên; chữ hướng dẫn của panel sửa ở Task 5 (cùng file template với D34 Task 11).

### Nhập proxy có kiểm tra nằm ở `proxies.service` (Task 2–3)

- `_resolve_auto` chuyển từ `proxies/routes.py` sang `proxies/service.py` thành
  `async def import_and_check(state, parsed, *, check_known_schemes=False) -> ImportResult` (`state` là `app.state`, như
  `_resolve_auto` cũ; chốt ở Task 2). `profiles` gọi được mà không import `proxies.routes`.
- `check_known_schemes=False` (trang `/proxies`): như cũ, chỉ dò dòng "Tự nhận"; khác cũ ở chỗ `CheckResult` của loại dò ra được
  lưu bằng `apply_check_result` vào proxy vừa thêm. Dòng có ghi loại vẫn "Chưa kiểm tra".
- `check_known_schemes=True` (ô Proxy ở panel Gmail, Task 3):
  - mỗi dòng trước tiên tìm proxy có sẵn bằng `find_existing(db, host, port, username, scheme | None)` của D34 Task 9 (dòng "Tự
    nhận" thì `scheme=None`);
  - có sẵn → kiểm lại bằng loại đã lưu, đếm "trùng";
  - chưa có, "Tự nhận" → dò loại; không ra thì là dòng lỗi, không lưu;
  - chưa có, có ghi loại → lưu rồi kiểm.
  Mọi lần dò/kiểm chạy chung một `asyncio.Semaphore(settings.proxy_check_concurrency)`. Phần database chạy trong threadpool với
  `sessionmaker()`, như `proxies.routes.import_submit`.
- Không tạo kiểu kết quả thứ hai (chốt ở Task 2): `ImportResult` có sẵn thêm `ids` (mọi proxy ô dán nhắc tới, theo thứ tự dòng,
  không lặp), `new_ids`, `alive`, `dead`; template `/proxies` không đổi. `errors` vẫn là (số dòng, dòng, lý do) như trang `/proxies`;
  ô Proxy ở panel Gmail (Task 7) đổi cột dòng thành `host:port` hoặc rỗng trước khi hiện, để không lộ mật khẩu.

### Tự chọn proxy đếm theo Gmail (Task 4)

- Chỉ sửa chỗ D34 đếm "số profile dùng proxy" (`load_candidates` hoặc tên D34 dùng thật): đếm
  `ProfileGmailAccount` join `Profile` theo `Profile.proxy_id`. `pick_proxies` không đổi (vẫn nhận `users`), nên form thêm, "Gắn
  proxy", "Tạo profile", lượt nhập của D34 cùng đổi theo một chỗ.
- Test của D34 có ca nào dựa vào cách đếm cũ thì sửa ca đó cho đúng luật mới, ghi trong commit; không xóa test.

### Panel nhập: chỗ gắn mới của `gmail-accounts` (Task 5–6)

- Ô "Trạng thái của tài khoản mới" là của `gmail-accounts`: `import_accounts(db, cipher, text, status="active")`; giá trị lạ → 422
  ở panel (không âm thầm đổi).
- Thay đổi trong `AccountExtension` (D34), chốt ở Task 6 sau khi đọc code D34 thật, **không đổi chữ ký** `after_import` của D34:
  - thêm `prepare_import(ctx, values) -> Awaitable[Any | None]`, chạy **trước** khi lưu Gmail; trả `None` khi phần của nó trống;
    ném `ExtFormError` (422, chưa lưu gì) hoặc lỗi 403;
  - thêm `import_input_template` (ô của phần gắn, nhận `ext_values`, `ext_errors`);
  - thêm `import_result_template`, render với `info` là giá trị `prepare_import` trả về (`ImportResult.sections`);
  - `ExtContext.prepared`: route đưa giá trị `prepare_import` của phần gắn đó vào `ctx` khi gọi `after_import`; `after_import` được
    thêm vào chính đối tượng đó những gì phần kết quả cần (bảng email → proxy ở Task 8).
- Thứ tự trong route `POST /gmail/import` (thành `async def`):
  1. đọc trạng thái;
  2. `parse_many` ô Gmail (quá 5.000 dòng → 422);
  3. `prepare_import` của từng phần gắn mà người gọi có `manage_permission`;
  4. ô Gmail trống và mọi `prepare_import` trả `None` → 422 "Dán ít nhất một dòng proxy hoặc Gmail." (không có phần gắn thì giữ câu
     cũ);
  5. lưu Gmail (threadpool);
  6. `after_import` khi ô "Tạo profile" bật (như D34).

### Ô Proxy và bảng chia proxy ở `profiles` (Task 7–8)

- `prepare_import` của `profiles`:
  - ô `proxy_text` trống → `None`;
  - có chữ mà thiếu `proxies.manage` → 403;
  - `proxies.parsing.parse_many(text, AUTO)` (quá 5.000 dòng → `ExtFormError`);
  - `import_and_check(check_known_schemes=True)` → `ImportResult`.
  Proxy được lưu và kiểm ở bước này, trước khi có Gmail nào được lưu (thứ tự của spec).
- `after_import` gọi `create_for_gmails` của D34 (proxy đã nằm trong database với trạng thái mới), lấy thêm danh sách
  `(gmail_id, proxy_id | None)` theo thứ tự dòng. Task 8 cho `create_for_gmails` trả danh sách này nếu D34 chưa trả.
- Template `_gmail_import_result.html` (mới):
  - khối Proxy: thêm, trùng, lỗi, sống, chết;
  - khối Profile: ghi chú của D34;
  - bảng email → proxy: tối đa 100 dòng (giới hạn 100 profile mỗi lần nhập của D34), nhãn "mới" khi `proxy_id in new_ids`,
    "Chưa có proxy"; hiện cả khi ô Proxy trống.
  `Made` của D34 đã có email; nhãn proxy lấy bằng `get_proxies`, một truy vấn.
- Chốt ở Task 8: phần gắn khai báo tên ô của nó (`import_input_fields`), route từ chối "cả hai ô trống" **trước** khi gọi
  `prepare_import`; nhờ vậy `prepare_import` của `profiles` trả giá trị cả khi ô Proxy trống, để bảng vẫn hiện.
- Ô Proxy là một template riêng (`import_input_template`) để panel đặt nó cạnh ô Gmail (Task 9); ô "Tạo profile" của D34 vẫn ở
  `import_template`.

### Giao diện hai ô (Task 9)

- Lưới hai cột trong `_import_panel.html` (Proxy trái, Gmail phải). Chốt ở Task 9: lưới `auto-fit` cột tối thiểu 300 px nên tự xếp
  dọc khi hẹp (không cần mốc 720 px), panel rộng 880 px chỉ khi có đủ hai ô (`.panel:has(...)`). App tắt CSS chỉ báo mặc định của
  htmx, nên form có `hx-disabled-elt` cho nút "Nhập" và một dòng chữ "Đang nhập, proxy dán vào đang được kiểm tra…" hiện theo lớp
  `htmx-request`.

## Task List

### Phase 1: không cần code D34

- [x] Task 1: Dòng Gmail nhận dấu cách làm dấu ngăn
- [x] Task 2: `/proxies` nhập "Tự nhận" lưu kết quả dò loại; `import_and_check` ở `proxies.service`

### Checkpoint 1: sau Task 1–2

- [ ] Gate xanh; dòng `a@x.org  p#1` đọc đúng; nhập `host:port:user:pass` sống ở `/proxies` ra "Hoạt động" (test integration)

### Phase 2: cần D34 Task 1 và Task 9

- [x] Task 3: `import_and_check(check_known_schemes=True)`: kiểm dòng có loại, kiểm lại proxy đã có, trả id (phụ thuộc D34 Task 9)
- [x] Task 4: Tự chọn proxy đếm theo số Gmail (phụ thuộc D34 Task 1)

### Checkpoint 2: sau Task 3–4

- [x] Gate xanh; Success Criteria 3 của spec có test; test của D34 vẫn xanh với cách đếm mới

### Phase 3: panel nhập (cần D34 Task 11–12)

- [x] Task 5: Ô "Trạng thái của tài khoản mới" (mặc định Đang dùng) và chữ hướng dẫn dấu cách
- [x] Task 6: Chỗ gắn `prepare_import`, `after_import(prepared)`, `import_result_template`; route nhập thành async
- [x] Task 7: `profiles`: ô Proxy trong panel nhập, kết quả phần Proxy
- [x] Task 8: `profiles`: bảng email → proxy; luồng đủ của Success Criteria 2

### Checkpoint 3: sau Task 5–8

- [x] Gate xanh; Success Criteria 1–6 của spec có test integration tương ứng. Image Linux bỏ qua vì ổ D còn 2,4 GB (như D34)

### Phase 4: giao diện, tài liệu, bench

- [x] Task 9: Hai ô cạnh nhau, xếp dọc khi hẹp; nút "Nhập" đang chạy; test trình duyệt
- [x] Task 10: Tài liệu và e2e
- [ ] Task 11: Soát trên bench (e2e 44 passed / 1 skipped trên bench 2026-12-26; chờ người dùng soát bằng dữ liệu thật; việc người dùng soát dời sang Task 16 của Sửa đổi 1)

### Checkpoint cuối

- [ ] Success Criteria 1–7 của spec đạt; người dùng soát trên bench; chờ người dùng đồng ý rồi mới push và mở PR

## Thứ tự và việc làm song song

```
Task 1 ─────────────────────────────── Task 5 ── Task 6 ── Task 7 ── Task 8 ── Task 9 ── Task 10 ── Task 11
Task 2 ── Task 3 (D34 T9) ────────────────────────────────┘          │
          Task 4 (D34 T1) ───────────────────────────────────────────┘
                                       (Task 5, 6 cần D34 T11–T12)
```

Task 1 và Task 2 làm song song được (khác file). Mọi task còn lại làm tuần tự trong worktree này; không chia agent vì các task
chạm chung `gmail_extension.py` và `routes.py`.

## Risks and Mitigations

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| D34 (session khác) đổi hợp đồng so với `tasks/d34-plan.md` | Cao | Đọc code D34 thật trước Task 3–8; chỉ bắt đầu Phase 3 khi D34 Task 12 đã commit; dừng và báo nếu hợp đồng khác nhiều |
| Xung đột khi rebase ở `proxies/service.py` (D34 Task 1 thêm `alive_proxies`, Task 9 thêm `find_existing`) | Vừa | Hàm mới của D35 đặt ở đoạn riêng (`# ---------- import ----------`); rebase sau mỗi commit D34 liên quan |
| Đổi dấu ngăn đọc khác dòng cũ | Vừa | Task 1 giữ nguyên mọi ca test cũ của D16, thêm ca dấu cách; không có dòng email hợp lệ nào chứa dấu cách |
| Lượt nhập chờ lâu khi nhiều proxy chết | Vừa | Spec chấp nhận (khoảng 50 giây cho 100 proxy chết); kiểm song song theo `SC_PROXY_CHECK_CONCURRENCY`; nút "Nhập" hiện đang chạy; test dùng cổng đóng (lỗi ngay) |
| Lộ mật khẩu proxy ở dòng lỗi (trang `/proxies` hiện cả dòng khi sai định dạng) | Vừa | ô Proxy chỉ hiện `host:port` ở dòng lỗi (Task 7); test kiểm chuỗi mật khẩu không có trong phản hồi; trang `/proxies` giữ như cũ (ngoài phạm vi) |
| Đổi cách đếm làm test D34 đỏ | Thấp | Task 4 sửa các ca đó theo luật mới, ghi trong commit |
| Bench `main` chưa có D34 lúc soát D35 | Vừa | Merge nhánh D35 vào bench mang theo commit D34; lấy khóa bench và báo session D34 qua người dùng nếu D34 đang soát |

## Open Questions

**Đã chốt** ngày 2026-12-25: người dùng trả lời "Duyệt làm tất cả các task", nên chờ D34 thì **theo dõi nhánh D34 và làm tiếp**
mỗi khi D34 có commit cần, không dừng. Câu hỏi cũ giữ lại để tra:

1. Phase 1 (Task 1–2) bắt đầu ngay khi bạn duyệt plan. Sau đó, nếu D34 chưa commit Task 1 và Task 9, tôi dừng và báo. Đề xuất: **dừng và
   báo**, không tự theo dõi nhánh D34 rồi chạy tiếp. Cách khác: tôi theo dõi nhánh D34 và làm tiếp mỗi khi D34 có commit cần.

---

## Sửa đổi 1 (2026-12-26): bỏ ô Proxy khỏi panel nhập

Spec: mục "Sửa đổi 1" đầu `SPEC-amend-d35.md` (đã duyệt 2026-12-26, cả ba câu theo đề xuất). Chi tiết từng task: Task 12–16 trong
`tasks/d35-todo.md`. Trạng thái: **đã duyệt** ngày 2026-12-26 (người dùng: "duyệt", làm hết Task 12–16).

### Overview

Làm tiếp trên nhánh `vu-diep/import-munty-email` (worktree `import-munty-email`), chỉ thêm commit mới, không rebase hay amend: nhánh
đã merge vào `main` trên bench. Panel "Nhập danh sách" chỉ còn ô Gmail, ô trạng thái và ô "Tạo profile"; bảng "Proxy của từng Gmail"
giữ lại, proxy lấy từ kho. Không migration, không thư viện mới.

Việc soát bằng dữ liệu thật của Task 11 dời sang Task 16 (soát bản đã bỏ ô Proxy).

### Architecture Decisions

**Hợp đồng nhập của `AccountExtension` về một chỗ gắn sau khi lưu (Task 12).** Giai đoạn "đọc ô riêng trước khi lưu" của D35 chỉ có
để phục vụ ô Proxy, nên bỏ cả giai đoạn đó, không giữ một chỗ gắn mà người dùng duy nhất chỉ trả về hộp rỗng:

- bỏ `import_input_template`, `import_input_fields`, `prepare_import`, kiểu `PrepareImport`, `ExtContext.prepared`, câu
  `EMPTY_BOXES`, tham số `ext_inputs`/`ext_errors` của panel nhập;
- `after_import` trả về `ImportPart(notes: list[str], info: Any = None)` thay cho `list[str]`; `info` khác None thì bảng kết quả
  render `import_result_template` của extension đó với `info`. `ImportResult.sections` giữ nguyên;
- route `import_submit` về dạng gần D34: ô trống → 422 "Dán ít nhất một dòng email|mật khẩu."; kiểm trạng thái; lưu; gọi
  `after_import`. Trường `proxy_text` gửi lên không ai đọc nên bị bỏ qua (giả định 2 của sửa đổi);
- fake extension trong `tests/integration/gmail_accounts/test_extension.py` (D34) trả `ImportPart`. Đây là đổi chữ ký của D34, chấp
  nhận được vì D34 cũng chưa push và D35 xếp chồng lên nó.

```python
@dataclass(slots=True)
class ImportPart:
    """What an extension did with the new accounts: lines for the result panel, and `info` for
    its `import_result_template` (None shows no part)."""

    notes: list[str] = field(default_factory=list)
    info: Any = None
```

**`profiles` (Task 12).**
- `PastedProxies` đổi tên thành `ImportAssignments(made, proxy_labels)`, bỏ `proxies`, `errors`, `is_new`.
- `after_import` trả `ImportPart(lines, ImportAssignments(...))` khi có profile được tạo; tắt ô "Tạo profile" thì
  `ImportPart()`.
- Bỏ `prepare_import`, `_safe_error`, `BAD_HOST`, template `_gmail_import_proxies.html`, phần "Proxy" và nhãn "(mới)" của
  `_gmail_import_result.html`.

**`proxies` (Task 13).** Bỏ tham số `check_known_schemes`, hàm `_match_stored`, cờ `check_all` của `_check_lines`, trường
`ImportResult.new_ids` (chỉ ô Proxy dùng). `import_and_check(state, parsed)` chỉ còn phục vụ `/proxies`: dò loại dòng "Tự nhận" và lưu
kết quả (QĐ 8 giữ nguyên). Trong `tests/integration/proxies/test_import_check.py`:
- xóa hai test chỉ có nghĩa với cờ: kiểm cả proxy đã có, tìm proxy đã có bất kể loại;
- sửa ba test còn lại sang dòng "Tự nhận": cùng proxy hai lần, giới hạn số kiểm cùng lúc, dòng có ghi loại không bị kiểm.

**Giao diện (Task 14).**
- Bỏ CSS `.import-boxes` và luật `.panel:has(.import-boxes …)`, nên panel về độ rộng thường. Giữ `.import-busy`, chữ "Đang
  nhập…".
- Trong `tests/browser/test_gmail_import.py`: ba test bố cục hai ô thay bằng một test "một ô, panel độ rộng thường"; test nút chờ
  giữ, sửa chữ.

**Thứ tự.** Task 12 trước (đổi hợp đồng và bỏ ô cùng lúc, vì template ô Proxy được gắn qua chính chỗ gắn bị bỏ). Task 13 và 14 sau
Task 12, độc lập với nhau. Làm tuần tự trong một worktree, không chia agent: chỉ năm task nhỏ, Task 12 và 14 chạm chung
`_import_panel.html`.

**Gate.** Chạy ở worktree gate riêng (đã có ở chat-scratch, detached) để làm tiếp trong lúc chờ khoảng 8 phút. Commit chỉ được giữ
khi gate của nó xanh; gate đỏ thì sửa bằng commit mới.

### Task List

#### Phase 5: bỏ ô Proxy

- [x] Task 12: Panel nhập chỉ còn ô Gmail; `after_import` trả `ImportPart`; bảng "Proxy của từng Gmail" lấy từ kho
- [x] Task 13: `proxies.import_and_check` bỏ nhánh kiểm cả dòng có ghi loại

#### Checkpoint 5

- [x] Gate xanh; không còn `proxy_text`, `prepare_import`, `check_known_schemes` trong `app/`; ranh giới module giữ nguyên (gate `bea6aae` 1660 passed)

#### Phase 6: giao diện, tài liệu, bench

- [x] Task 14: Bỏ CSS của hai ô (test trình duyệt dời vào Task 12)
- [x] Task 15: Tài liệu và e2e chỉ dán Gmail
- [ ] Task 16: Soát trên bench, người dùng soát bằng dữ liệu thật (merge `49768b5` gộp với D38, e2e 46 passed / 1 skipped; chờ người dùng soát)

#### Checkpoint cuối của sửa đổi

- [ ] Success Criteria 1–7 của sửa đổi đạt; người dùng soát trên bench; chưa push, chưa PR khi người dùng chưa đồng ý

```
Task 12 ──┬── Task 13 ──┬── Task 15 ── Task 16
          └── Task 14 ──┘
```

### Risks and Mitigations

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Session D35 cũ quay lại làm trong cùng worktree | Vừa | Xem `git status` và `git log` trước mỗi commit; chỉ thêm commit, không rebase; thấy commit lạ thì dừng, hỏi |
| Đổi chữ ký `after_import` làm đỏ test D34 | Thấp | Task 12 sửa fake extension của D34 trong cùng commit; gate đầy đủ |
| Xóa nhầm test của phần còn giữ | Vừa | Chỉ xóa đúng các test nêu trong plan; các test còn lại sửa cho khớp, không bỏ |
| Trang mở từ trước còn gửi `proxy_text` | Thấp | Trường bị bỏ qua; test Success Criteria 4 khẳng định không proxy nào được thêm hay kiểm tra |
| Merge lại vào `main` của bench xung đột với nhánh khác đã vào sau (muse-history) | Thấp | Thử `git merge-tree` trước; xung đột thì dừng, hỏi |
| Ổ D còn khoảng 2,5 GB khi dựng lại image app | Vừa | Kiểm chỗ trống trước khi build; build dùng cache; không xóa image của session khác; build hỏng vì đầy ổ thì báo người dùng |

### Open Questions

Không có. Cả ba câu của spec đã chốt.
