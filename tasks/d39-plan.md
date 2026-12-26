# Plan D39: Muse từ chối bằng tiếng Việt được báo ngay; ô chọn Gmail không kẹt sau đăng nhập

Spec: `SPEC-amend-d39.md` (đã duyệt 2026-12-26). Task: `tasks/d39-todo.md`. Nhánh `vu-diep/d39-muse-refusal`, cắt từ origin/main
`ae12d32`.

## Tổng quan

Bốn sửa đổi nhỏ, ở hai module:

- **tool-muse:**
  - L9: nhận ra câu chặn an toàn tiếng Việt;
  - L12: hết lời nhắc thì báo lỗi luôn.
- **muse-bridge:**
  - L10: ô chọn Gmail không kẹt "chưa có cookie" sau khi đăng nhập xong;
  - câu báo chặn an toàn có gợi ý nội dung.

L11 chỉ ghi nhận. L13 và các đề xuất cho đăng nhập bằng cookie thuộc D38 pha B. Không migration, không cấu hình mới, không đổi hợp
đồng HTTP giữa app và tool-muse.

## Quyết định kiến trúc

- **L9:**
  - chữ trả lời của Muse (`replyLast` / `reply`) được chuẩn hóa NFC một lần ngay khi đọc trong `_visit`, và trong `reply_kind`
    (hàm này được gọi cả từ test);
  - mẫu tiếng Việt nằm trong `SAFETY_RE`, cụ thể:
    - "bị chặn (bởi|ở) (bước )?(kiểm tra|bộ lọc) an toàn";
    - "(kiểm tra|bộ lọc) an toàn của công cụ";
    - "bộ lọc an toàn (đã )?chặn";
  - không thêm "an toàn" đứng một mình;
  - thứ tự trong `reply_kind` giữ nguyên (an toàn đứng trước hỏi lại), nên chỉ cần thêm mẫu.
- **L12:**
  - trong `_visit`, nhánh "hết lời nhắc, không phải lỗi máy chủ" ném `RuntimeError` có `kind = "stalled"`;
  - runner `_on_error`: `stalled` → `_fail(j, msg, "other")` ngay, không `_requeue`;
  - `errorKind` gửi app vẫn là `"other"`, nên bridge không phải đổi gì;
  - các nhánh khác (`toolfail`, `recheck`, `requeue`, lỗi khác) giữ nguyên.
- **L10:**
  - `_picker` đọc `settings_of` (để biết Gmail đã chọn), rồi chụp `running = login_running(selected)` **trước** khi đọc trạng thái
    Gmail (`picked`, `options`);
  - `choice()` nhận thêm `running: bool | None`: `None` thì hỏi `login_running` như cũ;
  - `polling = running or login_running(selected)`;
  - Gmail khác trong ô chọn vẫn hỏi `login_running` như cũ: chỉ Gmail đang chọn mới có polling.
- **Câu SAFETY:** đổi hằng `errors.SAFETY` sang câu đã duyệt. `classify` không đổi.

## Thứ tự và phụ thuộc

```
T1 (L9, engine) ──► T2 (L12, engine + runner)   ← cùng tệp engine/muse.py: làm lần lượt
T3 (L10, bridge)                                 ← độc lập
T4 (câu SAFETY, bridge)                          ← độc lập
T1–T4 ──► T5 (tài liệu) ──► T6 (bench)
```

Làm theo thứ tự T1 → T2 → T3 → T4 trong một phiên, không chia song song. Mỗi task nhỏ, và T3, T4 chạm khác tệp.

## Kiểm tra giữa chừng

- **Sau T2:** gate tool-muse xanh.
- **Sau T4:** gate app xanh.
- **Sau T5:** gate đầy đủ cả hai xanh, rồi mới lên bench (T6).

Gate (không nối bằng `| tail`):

```
uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov
uv run --directory tools/tool-muse pytest -q ; uv run --directory tools/tool-muse ruff check . ; uv run --directory tools/tool-muse ruff format --check .
```

Không cần image test Linux: không task nào chạm trình duyệt thật hay `tests/linux`.

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Muse trả tiếng Việt dạng NFD, mẫu không khớp | Cao | Chuẩn hóa NFC trước khi so; test với chuỗi NFD |
| Mẫu tiếng Việt bắt nhầm câu không phải từ chối | Trung bình | Mẫu luôn có ngữ cảnh "bị chặn", "của công cụ" hoặc "chặn"; test câu có "an toàn" theo nghĩa khác vẫn ra `""` |
| Xung đột khi merge vào bench main: D37 cũng sửa runner `_on_error` (thêm `checkpoint`) và engine `_open` | Trung bình | D39 chỉ thêm một nhánh `stalled` trong `_on_error` và sửa regex, `_visit`. Gặp xung đột thì dừng và hỏi (luật một bench) |
| Lần gửi Muse thật ở T6 trừ lượt video của #15 hoặc #17 | Trung bình | Hỏi người dùng trước. Không có lần gửi thật thì đo tiêu chí 2 bằng test |
| Ổ D gần đầy (khoảng 2,5 GB) khi build lại image bench | Trung bình | Kiểm `(Get-PSDrive D).Free` trước khi build; dưới 2 GB thì dọn build cache của mình và báo người dùng |

## Câu hỏi mở

Không còn. Spec đã trả lời đủ 8 câu.
