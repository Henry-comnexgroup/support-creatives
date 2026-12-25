# Implementation Plan: browser-runtime D21 (support-creatives)

Spec: `SPEC-browser-runtime.md` → "Sửa đổi D21" (đã duyệt 2026-12-25). Task: `tasks/runtime-d21-todo.md`. Nhánh
`feat/browser-runtime-d21` (worktree `D:\support-creatives-runtime-d20`), xếp chồng lên D20 `31fb34e`. Bạn duyệt spec và ba
bước (launcher + unit, test Linux + README, bench) trong cùng câu trả lời.

## Overview

Firefox qua Playwright không tự gửi mật khẩu SOCKS5. Launcher gắn init script `camoufoxProxyAuth:` của Camoucat cho
persistent context ngay sau khi mở, nên proxy SOCKS5 có mật khẩu dùng được.

## Architecture Decisions

- Hàm thuần `socks5_auth_script(proxy) -> str | None` trong `launcher.py`, dựa trên `socks5_auth` và
  `proxy_auth_init_script` của `camoucore.camoucat.ip`, để test unit không cần trình duyệt.
- Gọi `context.add_init_script` ngay sau `AsyncNewBrowser`; lỗi ở bước này coi như mở thất bại (đóng context, `LaunchError`
  không kèm mật khẩu).
- Test Linux bật `network.proxy.allow_hijacking_localhost` để trang trên 127.0.0.2 buộc phải đi qua proxy; có test đối chứng.

## Task List

- [ ] Task 18: `socks5_auth_script` + gắn vào `CamoucatLauncher.launch` + unit
- [ ] Task 19: Test Linux (SOCKS5 có mật khẩu, đối chứng, HTTP có mật khẩu) + README
- [ ] Task 20: Bench: merge, dựng lại, thử proxy của profile "test", e2e, bạn soát

## Risks and Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Hàm nội bộ của Camoucat đổi ở bản sau | Med | Camoucat đã ghim bản (D1); test Linux đỏ nếu đổi |
| Trang mở lại từ phiên trước tải trước khi script được gắn | Low | Script gắn ngay sau khi mở; trang lỗi thì tải lại là được. Ghi vào README nếu gặp |
| Proxy HTTP có mật khẩu cũng hỏng (test cũ không đi qua proxy) | Med | Task 19 kiểm; hỏng thì báo bạn trước khi sửa |
