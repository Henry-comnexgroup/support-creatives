# Todo: browser-runtime D23 (support-creatives)

Plan: `tasks/runtime-d23-plan.md`. Lệnh chung như `tasks/runtime-d20-todo.md` (gate, `var/commit.sh`, test Linux).

### Task 18: `socks5_auth_script` và gắn vào launcher

**Acceptance criteria:**

- [x] `socks5` có tên/mật khẩu → script bắt đầu bằng `camoufoxProxyAuth:` với đúng host, cổng, tên, mật khẩu; `socks5` không
  mật khẩu, `http`, `https`, không proxy → `None`.
- [x] `CamoucatLauncher.launch` gọi `add_init_script` với script đó trước khi trả `ContextHandle`; lỗi ở bước này → đóng
  context, `LaunchError` không chứa mật khẩu.

**Verification:** `uv run pytest tests/unit/browser_runtime/test_launcher_auth.py`, gate xanh.

**Files:** `app/modules/browser_runtime/launcher.py`, `tests/unit/browser_runtime/test_launcher_auth.py`

### Task 19: Test Linux và README

**Acceptance criteria:**

- [x] Qua proxy SOCKS5 giả bắt buộc mật khẩu (trang 127.0.0.2, `allow_hijacking_localhost`): trang tải được; proxy giả nhận
  CONNECT theo tên miền.
- [x] Đối chứng: không gắn script thì cùng proxy đó báo lỗi.
- [x] Proxy HTTP có mật khẩu: trang tải được, proxy giả ghi nhận request.
- [x] README mục "Trình duyệt": proxy SOCKS5 có mật khẩu dùng được.

**Verification:** image test Linux xanh, gate xanh.

**Files:** `tests/linux/test_browser_runtime.py`, `tests/support/proxies.py` (ghi lại CONNECT của proxy SOCKS5 giả), `README.md`

### Task 20: Bench

**Acceptance criteria:**

- [ ] Merge `--no-ff` vào `main` của bench, dựng lại; profile "test" vào https://api.ipify.org thấy IP của proxy.
- [ ] e2e đủ các module xanh (test chập chờn đã biết chạy lại riêng).
- [ ] Bạn đồng ý sau khi soát bench.
