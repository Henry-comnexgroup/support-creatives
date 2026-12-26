# Plan D40: sửa lỗi khảo sát `import_email.txt` (N1, N2, N3, N6, N7, N8, N9) rồi test lại

Spec: `SPEC-amend-d40.md`. Task: `tasks/d40-todo.md`. Nguồn: "Kết quả khảo sát" trong `SPEC-survey-import-email.md`
(worktree `import-email-và-test-lại`).

## Tổng quan

Có bốn mảng độc lập:

- tool-muse: N1, N2, N3, N8;
- muse-login: N6;
- e2e: N9;
- gán proxy: N7.

Ba mảng đầu nằm trên nhánh `vu-diep/d40-survey-fixes` (từ origin/main `72535c5`). N7 nằm trên nhánh `vu-diep/d40-proxy-country`,
cắt từ F2 (`vu-diep/antidetect-proxy-cap`), vì F2 đã viết lại `pick_proxies`. Sau đó merge cả hai vào bench, gỡ xung đột với
antidetect F1–F4 (đã có trên bench `adc29e1`, chưa có trên origin), rồi **test lại đúng các lỗi đó** trên bench.

## Quyết định thiết kế

1. **N1, mẫu câu mới vào `SAFETY_RE`** (`tools/tool-muse/tool_muse/engine/muse.py:190`):
   - tiếng Anh: `tool (rejected|refused|blocked)`, `rejected the (same )?scene`;
   - tiếng Việt: `công cụ (video )?(vẫn |đã )?(từ chối|chặn)`.

   tool-muse khi đó ném `Refused("Muse từ chối: bộ lọc an toàn…")`, và muse-bridge (`errors.py:127`) hiện câu `SAFETY` của D39,
   không phải sửa muse-bridge. Câu "video vẫn không tạo được từ ảnh" vào `REFUSAL_RE`: là lời báo hỏng, không chắc do bộ lọc.
   Mọi mẫu có test bằng câu thật, và có test đối chứng cho các câu tiến độ.
2. **N2:** thêm hàm `_matched_sentence(text, match)`, lấy câu chứa chỗ khớp (cắt ở `.!?…` hoặc xuống dòng), tối đa 300 ký tự.
   Dùng hàm này cho cả hai lời `Refused` (`muse.py:1411–1413`) và cho câu "không ra video sau 3 lần nhắc". Runner ghi một dòng
   log cho mọi việc thất bại: id, account, thread `conv`, loại lỗi, câu trả lời đầy đủ đã qua `redact()`. Không đổi DB.
3. **N3:** engine ném `WaitedTooLong(RuntimeError)` thay cho `RuntimeError("Quá … phút …")`. Runner (`runner.py:~733`):
   - việc đã có `conv` thì dò lại thread đó một lần ("recheck", như loại `recheck` đang có); lần sau vẫn quá giờ thì
     `_fail(..., "other")`;
   - việc chưa có `conv` (chưa gửi được) thì giữ cách thử lại cũ.
4. **N8:** trong `progress()` của `run_batch` (`runner.py:~614`), tiến độ chỉ tăng trong một lượt chạy: `max(cũ, mới)`;
   `_requeue` vẫn đặt về 0. Dòng trạng thái khi chờ sau lời nhắc ghi "Chờ Muse nhận việc · nhắc lại n/3".
5. **N6:** hàm `_tab_text(page)` trả về `"facebook.com/login/device-based/regular/login/ · «Log in to Facebook»"`:
   - host + đường dẫn, bỏ query và fragment, vì có thể chứa token;
   - tiêu đề cắt 60 ký tự;
   - lỗi thì trả chuỗi rỗng.

   Gắn vào `LoginFailed` ở chỗ hết giờ của `_wait_logged_in` và ở `visible()` khi gọi trong các bước điền form. Không chụp ảnh.
6. **N9:** fixture e2e cấp session, chạy lúc bắt đầu và lúc kết thúc, xóa đúng các dòng do e2e tạo:
   - proxy có tên khớp `^Hỏng [0-9a-f]{8} \d$` hoặc host khớp `^e2e-[0-9a-f]{8}`;
   - Gmail khớp `^e2e-[0-9a-f]{8}`.

   Các test vẫn dọn như cũ nhưng trong `try/finally`.
7. **N7:** setting `SC_PROXY_EXIT_COUNTRIES` (danh sách mã nước ngăn bằng dấu phẩy, để trống là như cũ):
   - `_usable` của F2 loại proxy có `country_code` ngoài danh sách, và cả proxy chưa biết nước khi danh sách không trống;
   - hết chỗ thì profile "Chưa có proxy", kèm ghi chú như F2;
   - gán tay ở form vẫn được, kèm cảnh báo.

   Bench đặt `US` trong `.env`. Danh sách trống giữ nguyên cách gán của F2.

## Thứ tự và phụ thuộc

```
T1 N1 mẫu câu ─┬─ T2 N2 trích câu + log ─┐
               └─ T3 N3 quá giờ ──────────┼─ T4 N8 tiến độ ─ CP-A (gate tool-muse)
T5 N6 muse-login ─────────────────────────┤
T6 N9 e2e ────────────────────────────────┼─ T7 tài liệu ─ CP-B (gate đầy đủ)
T8 N7 (nhánh từ F2, độc lập) ─────────────┘
                                         T9 bench merge + e2e ─ T10 test lại trên bench ─ T11 báo cáo
```

T1 làm trước vì là lỗi nặng nhất và rủi ro "bắt nhầm" cao nhất. T5, T6, T8 không phụ thuộc T1–T4.

## Kiểm tra

- Gate app (trong worktree, đường dẫn ASCII): `uv run ruff check .`, `uv run ruff format --check .`, `uv run pytest --cov`.
- Gate tool-muse: `uv run --directory tools/tool-muse pytest -q`, `uv run --directory tools/tool-muse ruff check .`,
  `uv run --directory tools/tool-muse ruff format --check .`.
- Bench: lấy khóa; kiểm ổ D (> 2 GB); merge `--no-ff` cả hai nhánh vào `main` local; build lại `app` và `tool-muse`; chạy
  `uv run pytest e2e` với mật khẩu admin lấy từ `.env`.

## Test lại trên bench (T10)

Chỉ đúng những lần gửi và đăng nhập sau, mỗi lần một lượt. Nếu bạn không đồng ý ở câu hỏi mở 3 thì bỏ.

| Lỗi | Cách test | Đạt khi | Tốn |
|---|---|---|---|
| N1, N2, N8 | #23, chat 44: dùng lại ảnh KB1 → Loại Video → câu bước 2, gửi một lần | Báo lỗi trong 5 phút với câu `SAFETY`; tiến độ không tụt; log tool-muse có câu đầy đủ và thread | 1 lượt video của #23 |
| N1 (ảnh tải lên) | #24, chat 50: `test1.png` → Video → câu bước 2, gửi một lần | Như trên | 1 lượt video của #24 |
| N3 | Không ép được 20 phút trên bench; dựa vào test runner, và trong lúc test N1 xem `jobs.json` không có "thử lại (n/4)" | Không có việc nào quay về `queued` | – |
| N6 | #22: chọn lại Gmail ở chat 43 (đăng nhập lại một lần, F3 xếp lượt) | Nếu vẫn hết giờ thì câu lỗi có tab và tiêu đề; nếu vào được thì ghi lại (F1–F4 có tác dụng) | 1 lần đăng nhập Meta; có thể Meta gửi thêm mã |
| N7 | Nhập một Gmail giả `d40-probe-<tag>@example.com`, không đăng nhập, có tự tạo profile | Không vào proxy #8 (UA); hết chỗ thì "Chưa có proxy"; sau đó xóa Gmail giả và profile của nó | – |
| N9 | Tạo tay một proxy "Hỏng deadbeef 1" (127.0.0.1:1), rồi chạy `uv run pytest e2e/test_proxies.py` | Dòng đó bị xóa; e2e xanh | – |

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Mẫu N1 bắt nhầm câu tiến độ có chữ "từ chối"/"rejected" | Cao | Test đối chứng bằng các câu tiến độ thật trong báo cáo và log; mẫu cần "tool/công cụ" đi kèm |
| Xung đột với F1–F4 khi merge vào bench (`actions.py` dòng sát `raise LoginFailed`, `runner.py`, `muse.py`) | Vừa | Các khối F1–F4 nằm ở chỗ khác (đã xem diff); gỡ tay ở T9, chạy lại gate trên cây đã merge trong worktree tạm |
| N7 phụ thuộc F2 chưa lên origin | Vừa | Nhánh riêng; PR sau PR F2; nếu F2 đổi thì rebase nhánh N7 |
| Test lại N1 tốn lượt video của #23, #24 | Thấp | Mỗi Gmail một lần; Muse vẫn sẽ chặn nên có thể không tính lượt |
| Đăng nhập lại #22 làm Meta gửi thêm mã hoặc giữ tài khoản | Vừa | Chỉ một lần, qua F3; không tự vượt; có thể bỏ (câu hỏi mở 3) |
| Ổ D còn khoảng 2,5 GB, build lại 2 image | Vừa | Kiểm trước khi build; prune build cache của mình nếu thiếu |

## Câu hỏi mở

1. **Nhánh N7:** (A) cắt từ `vu-diep/antidetect-proxy-cap` (F2), PR sau PR của F2. **Đề xuất A.** (B) Giao N7 cho phiên
   antidetect làm tiếp trong F2.
2. **Luật nước ra (N7):** (A) setting `SC_PROXY_EXIT_COUNTRIES`, bench đặt `US`. **Đề xuất A.** (B) Tự ưu tiên nước có nhiều
   proxy nhất. (C) Chỉ cảnh báo trong kết quả nhập, vẫn gán.
3. **Test lại có tốn:** gửi lại 1 video trên #23 và 1 video trên #24, đăng nhập lại #22 một lần. **Đề xuất: đồng ý cả ba.**
   Có thể bỏ #22 nếu bạn không muốn đụng Meta thêm.
4. **N6 có chụp ảnh tab không?** **Đề xuất: không**, chỉ ghi host + đường dẫn + tiêu đề (ảnh có thể lộ email).
5. **PR:** sau khi test lại xong thì hỏi bạn trước khi push và mở PR (D40 trước; N7 sau F2). **Đề xuất: hỏi lúc đó.**
