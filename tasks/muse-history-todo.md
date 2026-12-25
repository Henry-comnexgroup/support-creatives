# Todo: muse-history

Plan: `tasks/muse-history-plan.md`. Spec: `SPEC-muse-history.md`. Nhánh `vu-diep/muse-history` (xếp chồng trên
`vu-diep/select-gmail-per-chat`), worktree riêng.

Gate (trước mỗi commit): `uv run ruff check . ; uv run ruff format --check . ; uv run pytest --cov`

- [x] **H1: `history.py` thuần, dựng prompt và ảnh** (S)
  - Acceptance:
    - `Turn(body, images, outcome)` với `outcome` là `video` hoặc `no_video`; `Built(prompt, images, messages, dropped_images)`;
    - `build(history, current)` ghép lời dẫn → tin cũ theo thời gian → tin hiện tại, như ví dụ ở spec mục Hành vi 2;
    - ảnh đánh số liên tục, `images` đúng thứ tự số; tổng ≤ 9, ảnh tin hiện tại luôn giữ, ảnh cũ mới nhất trước;
    - ảnh bị bớt ghi "(reference image omitted)"; prompt vượt 6000 ký tự bỏ tin cũ nhất trước, lời dẫn nói "earlier messages
      omitted"; không có tin cũ thì trả đúng prompt và ảnh của tin hiện tại, `messages = 0`.
  - Verify: `uv run pytest tests/unit/muse_bridge/test_history.py -q`
  - Files: `app/modules/muse_bridge/history.py`, `tests/unit/muse_bridge/test_history.py`
  - Dependencies: không

- [x] **H2: Lấy tin cũ của hội thoại** (S)
  - Acceptance:
    - `service.history_of(db, message) -> list[Turn]`: tin `out` cùng hội thoại, `id` nhỏ hơn tin đang gửi, tối đa 20 gần nhất;
    - lấy `sent` (outcome `video`) và `failed` có việc cuối `error_kind = "other"` (outcome `no_video`); bỏ `failed` vì
      `logout`/`quota_*`, `saved`, `sending`;
    - ảnh tin cũ lấy theo `position`; ảnh đã bị xóa khỏi kho thì bỏ khỏi danh sách.
  - Verify: `uv run pytest tests/integration/muse_bridge/test_history_query.py -q`
  - Files: `app/modules/muse_bridge/service.py`, `tests/integration/muse_bridge/test_history_query.py`
  - Dependencies: không (có thể song song H1)

- [x] **H3: Nối vào `send()` và ghi chú dưới tin** (M)
  - Acceptance:
    - sau `payload.check`, gọi `history.build`; `client.submit` nhận prompt và ảnh đã dựng;
    - ghi chú "Đã kèm lịch sử N tin, M ảnh (bớt K ảnh cũ)" qua `Stage` khi có lịch sử; không ghi khi không có;
    - tin kế tiếp sau khi đổi Gmail A→B và tin sau nữa đều kèm lịch sử; "Gửi lại" chỉ mang các tin trước tin đó;
    - hội thoại chưa có tin cũ: `POST /jobs` y hệt hiện nay (test cũ `test_send.py` vẫn xanh không sửa).
  - Verify: `uv run pytest tests/integration/muse_bridge -q`
  - Files: `app/modules/muse_bridge/service.py`, `tests/integration/muse_bridge/test_history_send.py`
  - Dependencies: H1, H2
  - **Checkpoint:** gate đầy đủ xanh, dừng lại cho duyệt.

- [ ] **H4: Docs, đo giới hạn, soát trên bench** (S)
  - Acceptance:
    - `SPEC-muse-bridge.md` mục 3 và 9 có dòng trỏ tới `SPEC-muse-history.md`; `docs/` nếu có nói về gửi tin thì cập nhật;
    - theo luật một bench: khóa bench, merge `--no-ff` vào `main` cục bộ, khởi động lại rails/app nếu cần, chạy e2e
      `e2e/test_muse.py`, đổi Gmail ở bộ chọn và thấy ghi chú dưới tin; nhả khóa;
    - đo trên bench prompt dài nhất Muse nhận; chỉnh `MAX_TURNS`, `MAX_PROMPT_CHARS` nếu cần;
    - video thật chỉ thử khi có Gmail còn lượt.
  - Verify: e2e xanh; báo người dùng cái cần xem trên bench
  - Files: `SPEC-muse-bridge.md`, `app/modules/muse_bridge/history.py` (hằng số nếu đổi)
  - Dependencies: H3
