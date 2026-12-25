# Plan: sniffing

Spec: `SPEC-sniffing.md` (đã duyệt 2026-12-25; mặc định câu 1, 2, 3, 4, 6; câu 5 không che, câu 7 xóa tay).
Danh sách task: `tasks/sniffing-todo.md`. Nhánh `feat/sniffing` (worktree `D:\support-creatives-sniffing`), xếp chồng lên
`feat/browser-runtime`.

## Overview

Thêm module `sniffing`: trên dòng profile đang chạy, bấm "Bắt đầu Sniff" / "Dừng Sniff" để ghi mọi request/response của
`BrowserContext` ra một file `.jsonl`; panel liệt kê, tải, xóa file. Không bảng mới, không thư viện mới.

## Dependency graph

```
T1 spike Camoucat ─┐
                   ├─> T3 SniffSession ─> T4 hook + service ─> T5 nút/ô trạng thái ─> T6 panel file ─> T8 e2e + tài liệu
T2 entry + store ──┘                          │                                          │
                                              └──────────────> T7 test Linux (Camoucat thật)
```

T1 và T2 độc lập, làm song song được. T7 cần T4 (không cần UI) nên có thể chạy song song với T5/T6.

## Quyết định kiến trúc

- **Hook (Câu 1):** D20 chưa được duyệt và nằm ở worktree khác (`D:\support-creatives-runtime-d20`, không ghi vào). (đã đổi sau khi D20 vào `main`: dùng `submit_on`, không thêm gì vào runtime). Bản đầu T4 thêm một hàm
  tối thiểu vào `BrowserRuntime`: `attach(profile_id, hook)` chạy `hook(context)` trên vòng lặp runtime, nhận lại `detach`, gọi
  `detach` khi trình duyệt đóng. Khi D20 vào thì đổi sang hook của D20 (chỉ sửa `service.py` của sniffing). **Rủi ro xung đột:** cả
  hai cùng sửa `runtime.py`; T4 giữ thay đổi nhỏ và cô lập để dễ rebase.
- **Lấy context:** `ContextHandle.context` có sẵn; hook chỉ dùng khi `Handle` có thuộc tính `context` (launcher giả trong test
  cung cấp context giả).
- **Ghi file:** một task ghi tuần tự đọc `asyncio.Queue` (giới hạn `SC_SNIFF_QUEUE_MAX`), listener chỉ `put_nowait`.
- **Thứ tự dựng:** phần thuần (T2) trước, rồi session (T3), rồi mới nối vào runtime (T4), nên mọi test đến T4 không cần trình
  duyệt thật. Trình duyệt thật chỉ ở T1 (spike) và T7.
- **Đường dẫn:** mọi file qua `store.py`; không nơi nào khác ghép đường dẫn.

## Rủi ro

| Rủi ro | Mức | Cách giảm |
|---|---|---|
| Firefox không báo request của service worker/worker qua context | Vừa | T1 spike đầu tiên; thiếu thì ghi vào "Ngoài phạm vi" của spec |
| `response.body()` lỗi với redirect, response bị hủy, trang đóng | Vừa | Bọc `try/except`, ghi `body_encoding: "unavailable"`; test ở T2/T7 |
| Xung đột `runtime.py` với D20 | Vừa | T4 nhỏ, cô lập; rebase khi D20 vào |
| Listener rò khi trình duyệt chết giữa chừng | Cao nếu sai | `detach` gắn vào `on_closed`; test "tắt khi đang ghi" ở T4 và T7 |
| Hàng đợi đầy làm treo trang | Thấp | `put_nowait` + đếm `dropped`; test ở T3 |

## Checkpoint

- Sau T3: hàm thuần và session xanh, chưa đụng runtime.
- Sau T6: gate xanh trên host, dùng được trên giao diện với launcher giả.
- Sau T8: gate, Linux, e2e xanh; chờ bạn soát trên bench trước khi mở PR.
