# D40 todo: sửa lỗi khảo sát `import_email.txt`, rồi test lại

Plan: `tasks/d40-plan.md`. Spec: `SPEC-amend-d40.md`. Trạng thái: **đã duyệt** 2026-12-26 ("Duyệt").

Gate app:

```bash
uv run ruff check . && uv run ruff format --check . && uv run pytest --cov
```

Gate tool-muse:

```bash
uv run --directory tools/tool-muse pytest -q && uv run --directory tools/tool-muse ruff check . && uv run --directory tools/tool-muse ruff format --check .
```

## Phần 1: tool-muse (nhánh `vu-diep/d40-survey-fixes`)

- [x] **T1: N1, nhận ra lời từ chối của công cụ video** (S)
  - Chấp nhận:
    - `reply_kind()` trả `"refusal"` và `SAFETY_RE` khớp với "I retried the animated version again, and the tool rejected the
      same scene again." và với "Mình đã thử lại và công cụ vẫn từ chối cảnh chuyển động này, nên đây vẫn là bản nháp…";
    - câu "Lần tạo lại này video vẫn không tạo được từ ảnh tham chiếu, nên chưa có file video để gửi bạn." khớp `REFUSAL_RE`;
    - đối chứng: "Video quảng cáo 10 giây, dọc 9:16 đang được tạo từ ảnh tham chiếu của bạn…", "Recreating video", "Creating
      review video" và "chất liệu an toàn cho da" thì không khớp.
  - Kiểm tra: test mới ở `tools/tool-muse/tests/test_quota.py`, nơi D39 viết test `reply_kind`; viết test trước, thấy đỏ rồi
    mới sửa. Gate tool-muse xanh.
  - File: `tools/tool-muse/tool_muse/engine/muse.py`, `tools/tool-muse/tests/test_quota.py`.

- [x] **T2: N2, trích đúng câu đã khớp, ghi câu đầy đủ vào log** (S–M)
  - Chấp nhận:
    - `Refused` và "không ra video sau 3 lần nhắc" mang câu chứa chỗ khớp (tối đa 300 ký tự), không còn 160 ký tự đầu;
    - runner ghi một dòng log cho mỗi việc thất bại: id, account, `conv`, loại lỗi, câu trả lời đầy đủ đã qua `redact()`.
  - Kiểm tra: test `_matched_sentence` với câu dài có chỗ khớp ở cuối; test runner bằng `fakes.py` xem dòng log có `conv`.
  - File: `engine/muse.py`, `runner.py`, `tests/test_quota.py`, `tests/fakes.py`.
  - Phụ thuộc: T1.

- [x] **T3: N3, quá giờ chờ không chạy lại cả việc** (M)
  - Chấp nhận:
    - engine ném `WaitedTooLong`;
    - việc đã có `conv` thì dò lại thread đó một lần, lần sau vẫn quá giờ thì thất bại, `attempts` không tăng, không thấy
      "thử lại (n/4)";
    - việc chưa có `conv` vẫn thử lại như cũ.
  - Kiểm tra: test runner với engine giả ném `WaitedTooLong` có và không có `conv`.
  - File: `engine/muse.py`, `runner.py`, `tests/fakes.py`, `tests/test_runner.py`.
  - Phụ thuộc: T1 (cùng tệp).

- [x] **T4: N8, tiến độ không tụt trong một lượt chạy** (S)
  - Chấp nhận:
    - `progress()` nhận 44 rồi 10 thì `job["progress"]` vẫn 44, còn `_requeue` vẫn đặt về 0;
    - dòng trạng thái chờ sau lời nhắc ghi "nhắc lại n/3".
  - Kiểm tra: test runner. Gate tool-muse xanh.
  - File: `runner.py`, `engine/muse.py` (chữ trạng thái), `tests/test_runner.py`.

### Checkpoint A (sau T1–T4)

- [x] Gate tool-muse xanh (163 passed, ruff sạch); một commit mỗi task: T1 `0c5ad6e`, T2 `2da589d`, T3 `ee24d33`, T4 `c865831`.

## Phần 2: muse-login và e2e (cùng nhánh)

- [x] **T5: N6, lỗi đăng nhập hết giờ cho biết tab đang ở đâu** (S)
  - Chấp nhận:
    - hết `timing.login` thì `LoginFailed` có dạng "Đăng nhập Muse chưa xong sau 60 giây (tab ở <host><path> · «<tiêu đề>»)";
    - `visible()` khi gọi từ các bước điền form cũng kèm phần này;
    - không có query hay fragment; lỗi khi đọc tab thì vẫn báo câu cũ.
  - Kiểm tra: test trong `tests/unit/muse_login/test_actions_login.py`, dùng page giả có URL chứa `?next=…&token=…`.
  - File: `app/modules/muse_login/actions.py`, `tests/unit/muse_login/test_actions_login.py`.

- [x] **T6: N9, e2e dọn dữ liệu của chính nó** (S)
  - Chấp nhận:
    - fixture cấp session xóa, lúc bắt đầu và lúc kết thúc, proxy có tên khớp `^Hỏng [0-9a-f]{8} \d$` hoặc host khớp
      `^e2e-[0-9a-f]{8}`, và Gmail khớp `^e2e-[0-9a-f]{8}`;
    - không đụng dòng nào khác; các test dọn trong `try/finally`.
  - Kiểm tra: chạy `uv run pytest e2e/test_proxies.py` trên bench (ở T9) sau khi tạo tay một proxy "Hỏng deadbeef 1".
  - Commit: T5 `e8d3bb0`, T6 `d7a8451` (mẫu chỉ khớp dòng e2e: đã thử với email thật và IP proxy thật).
  - File: `e2e/conftest.py`, `e2e/test_proxies.py`, có thể thêm `e2e/test_gmail.py`.

- [x] **T7: tài liệu** (XS)
  - Chấp nhận: `SPEC-tool-muse.md` (mẫu từ chối mới, quá giờ, log), `SPEC-muse-login.md` (câu lỗi có tab) và
    `CAPABILITY-MAP.md` (dòng D40) đã cập nhật.
  - File: 3 tệp trên và `SPEC-amend-d40.md`.

- [x] **T7b: N10, hai test chập chờn trên Windows** (S). Người dùng yêu cầu thêm 2026-12-26 ("Sửa lỗi chập chờn").
  - `test_my_conversations_newest_activity_first`: lỗi cả trên origin/main (4 lần chạy, lỗi 2). Đồng hồ Windows nhích khoảng
    15,6 ms một lần nên tin nhắn và hội thoại thứ hai trùng mốc thời gian. Test cho tin nhắn mốc chắc chắn muộn hơn; chạy lặp
    10/10 qua.
  - `test_running_count_follows_the_runtime`: một lần trong gate đầy đủ, `storage.data_dir` từ chối thư mục nằm trong vùng dữ
    liệu. Không tái hiện được khi chạy riêng (6/6) hay chạy song song (800 lần). Nghi là `resolve()` của Windows viết cùng thư
    mục theo cách khác (tiền tố `\\?\`). Khi cách viết lệch thì so danh tính thư mục (`samefile`); liên kết trỏ ra ngoài vẫn
    bị chặn.
  - File: `tests/integration/chat/test_conversations.py`, `app/modules/profiles/storage.py`, `tests/unit/profiles/test_storage.py`.

### Checkpoint B (sau T5–T7)

- [x] Gate app và gate tool-muse đầy đủ xanh trên nhánh `vu-diep/d40-survey-fixes` (`9386a2e`): app 2284 passed, 31 skipped, coverage 97,37%; tool-muse 163 passed; ruff sạch.

## Phần 3: N7 (nhánh `vu-diep/d40-proxy-country`, cắt từ `vu-diep/antidetect-proxy-cap`)

- [x] **T8: N7, chỉ tự gán proxy của các nước ra được phép** (M). Commit `132c075` trên `vu-diep/d40-proxy-country` (worktree `d40-proxy-country`); test profiles và config 280 passed.
  - Chấp nhận:
    - với `SC_PROXY_EXIT_COUNTRIES=US`, proxy UA và proxy chưa rõ nước không bao giờ được tự chọn; hết chỗ thì profile "Chưa
      có proxy" kèm ghi chú;
    - để trống thì `pick_proxies` cho đúng kết quả như F2 (test của F2 vẫn xanh);
    - form gán tay vẫn cho chọn, kèm cảnh báo.
  - Kiểm tra: test trong `tests/unit/profiles/test_autosetup.py` (tệp test của F2). Gate app xanh.
  - File: `app/config.py`, `app/modules/profiles/autosetup.py`, `tests/unit/profiles/test_autosetup.py`, `.env.example`,
    `SPEC-profiles.md`.

## Phần 4: bench và test lại

- [ ] **T9: merge vào bench, e2e** (M)
  - Chấp nhận:
    - lấy khóa bằng một lệnh riêng;
    - `git merge --no-ff` hai nhánh vào `main` local, gỡ xung đột với F1–F4, rồi chạy lại gate trên cây đã merge (worktree tạm);
    - thêm `SC_PROXY_EXIT_COUNTRIES=US` vào `.env` của bench;
    - kiểm ổ D, build lại `app` và `tool-muse`, e2e toàn bộ xanh.
  - Kiểm tra: `uv run pytest e2e`.

- [ ] **T10: test lại trên bench** (M). Chỉ đúng các lần gửi và đăng nhập trong bảng "Test lại trên bench" của plan.
  - N1, N2, N8 (#23 chat 44, #24 chat 50):
    - lỗi hiện trong 5 phút với câu `SAFETY`, không có lời nhắc nào;
    - tiến độ không tụt;
    - log tool-muse có câu đầy đủ và `conv`.
  - N3: trong suốt T10, `jobs.json` không có việc nào quay về `queued` với "thử lại".
  - N6 (#22 chat 43): câu lỗi có tab và tiêu đề, hoặc vào được (ghi lại).
  - N7: Gmail giả không vào #8 (UA); xóa nó và profile của nó sau đó.
  - N9: dòng "Hỏng deadbeef 1" bị dọn; e2e proxies xanh.
  - Nhả khóa bằng một lệnh riêng.

- [ ] **T11: báo cáo** (XS)
  - Chấp nhận: ghi kết quả T10 vào `SPEC-amend-d40.md` (mục "Kết quả test lại"), kèm lỗi mới nếu có; hỏi người dùng trước khi
    push và mở PR.

### Checkpoint C (xong)

- [ ] Mọi tiêu chí trong `SPEC-amend-d40.md` đều đạt, hoặc phần không đạt đã ghi rõ vì sao.
