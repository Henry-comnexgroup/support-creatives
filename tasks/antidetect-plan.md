# Plan: antidetect-audit, giảm số Gmail mới bị Meta checkpoint

Spec: `SPEC-antidetect-audit.md` (đã duyệt 2026-12-26). Task: `tasks/antidetect-todo.md`. Worktree
`orca/workspaces/support-creatives/antidetect-browser`.

Trạng thái: **đã duyệt** ngày 2026-12-26 ("duyệt").

## Tổng quan

Năm nhóm, mỗi nhóm một PR, làm theo thứ tự người dùng duyệt:

| Nhóm | Việc | Nhánh | Cắt từ |
|---|---|---|---|
| F0 | Đo: `muse audit` (dấu checkpoint trong cookie), `fpcheck` (fingerprint trang thấy) | `vu-diep/antidetect-browser` | `origin/main` `3644fe1` (đã có commit spec) |
| S1 + F1 | Spike GPU máy, rồi khai đúng GPU để hết nhiễu canvas | `vu-diep/antidetect-canvas` | `vu-diep/antidetect-browser` |
| F2 | Tối đa 2 Gmail mỗi proxy, ưu tiên khác dải /24, log khi IP ra đổi | `vu-diep/antidetect-proxy-cap` | `origin/main` `e7336b8` (D34/D35 đã lên qua PR #11, #13) |
| F3 | Hàng đợi đăng nhập (cách nhau ≥ 60 giây), gõ phím, nhịp kiểm phiên | `vu-diep/antidetect-login-pace` | `vu-diep/antidetect-browser` |
| F4 | Chrome của tool-muse: `fpcheck`, múi giờ và ngôn ngữ theo proxy, bỏ dấu tự động | `vu-diep/antidetect-tool-muse` | `vu-diep/antidetect-browser` |

**Cập nhật 2026-12-26 15:30:** F0 đã lên `origin/main` qua PR #14 (phiên survey đồng bộ bench, mang theo lần merge F0 `19ef2c2`), nên F0 không cần PR riêng. Nhánh F1 đã gộp `origin/main` (`c1cd511`, gỡ xung đột với D37 ở `options.py` bằng cách giữ cả hai). F2 cắt từ `origin/main`, không còn phải chờ D34/D35.

F1, F3, F4 cắt từ F0: chúng dùng lại `fpcheck` (đo trước/sau) và hàm đọc dấu checkpoint. PR của chúng nhắm vào nhánh F0
cho tới khi F0 merge, rồi đổi đích sang `main`. F2 phải đứng trên D34/D35 chưa lên `origin/main`. Cả năm nhóm làm lần lượt
trong worktree này (đổi nhánh khi sạch), không mở stack riêng.

## Quyết định kỹ thuật

1. **Đo trước, sửa sau.** F0 lên bench trước để ghi mốc (`tasks/antidetect-baseline.md`). Mỗi nhóm sau đo lại bằng cùng
   công cụ. Mốc và kết quả che IP, không ghi email.
2. **`fpcheck` không chạm Meta.** Lệnh mở profile như `app.tools.muse` (runtime riêng, `actor=None` nên không chạy hook đăng
   nhập), mở một tab `about:blank`, chạy script đo, rồi tắt. Kết quả là JSON:
   - hash canvas đọc hai lần (SHA-256 của `toDataURL`);
   - vendor/renderer WebGL;
   - `userAgent`, `platform`, `hardwareConcurrency`, `webdriver`, màn hình, múi giờ, ngôn ngữ;
   - các LeakWarning Camoucat ghi trong lúc mở (bắt log của `app.modules.browser_runtime.launcher`).

   `--launches 2` mở hai lần để so canvas giữa hai lần mở. Script đo đặt ở `app/modules/browser_runtime/fpcheck.py` để test
   Linux dùng lại. Bản cho Chrome (F4) chép script sang `tool-muse`, vì đó là project riêng.
3. **Dấu checkpoint là một hàm thuần trong `muse_login/cookies.py`**: `flags(cookies)` trả có/không `hatch_sess`,
   `hatch_vml`, `__Host-hatch_checkpoint_resume`. D37 có thể cần cùng dấu đó. Ai merge sau thì dùng lại hàm của người merge
   trước, không định nghĩa hai lần.
4. **F1 dùng `webgl_config`, không sửa fingerprint đã lưu.** Hạt giống của font, media và các thứ khác tính từ dict
   fingerprint. Xóa GPU khỏi dict sẽ đổi luôn font. Truyền `webgl_config=<GPU máy>` thì Camoucat thay mỗi phần WebGL, và
   `plan_rendering` thấy GPU khai trùng GPU máy nên không bật nhiễu.
   - GPU máy dò bằng `camoucat.host_rendering.host_gpu` với đúng chế độ (headless hay có màn hình) và env của lần mở. Dò một
     lần cho mỗi chế độ (Camoucat tự nhớ).
   - Chỉ dùng khi GPU đó có trong `firefox_gpus("linux")`. Không có thì giữ như cũ và chờ quyết định sau S1.
   - Chỉ áp cho profile Linux. Profile Windows/macOS cũ vẫn bị nhiễu, và dòng của chúng có cảnh báo.
5. **F2: giới hạn đếm theo Gmail, áp ở hai chỗ.**
   - `autosetup.pick_proxies` bỏ qua proxy đã đủ `SC_MAX_GMAIL_PER_PROXY`. Thứ tự chọn tính thêm số Gmail của các proxy cùng
     /24.
   - `profiles.service._check` báo lỗi dưới ô proxy khi một lần lưu làm proxy vượt giới hạn: gán proxy mới, đổi proxy, hay
     thêm Gmail. Lần lưu không đổi proxy và không thêm Gmail thì không xét, nên proxy 1 (5 Gmail) vẫn sửa tên được.
   - Số giới hạn đi vào hàm như một tham số. Không đọc cấu hình toàn cục bên trong `service`.
6. **F3: tách hành động đăng nhập làm hai.**
   - `actions.check_session` mở muse.ai và trả trạng thái phiên.
   - Phiên chưa 200 thì service lấy lượt ở `LoginGate`, khi đó câu trạng thái là "Đang chờ lượt đăng nhập". Lấy được lượt
     mới gửi `actions.password_login`.
   - Gate nằm ở thread của service, không chặn vòng lặp trình duyệt. Một lượt mỗi lúc, hai lượt cách nhau ≥
     `SC_LOGIN_MIN_GAP_SECONDS` tính từ lúc bắt đầu. Đồng hồ thay được trong test.
   - Thời gian chờ lượt không tính vào `LOGIN_TIMEOUT` của hành động.
7. **F4: múi giờ và ngôn ngữ do app gửi.** App tra múi giờ và ngôn ngữ từ IP ra của proxy bằng chính GeoIP mà Camoucat dùng
   cho Firefox, rồi gửi kèm `PUT /accounts/{id}` (trường mới, không bắt buộc). Hai trình duyệt của cùng một Gmail vì thế cùng
   múi giờ. `tool-muse` bản cũ bỏ qua trường lạ. App bản cũ không gửi thì `tool-muse` dùng như hiện nay.
8. **Lên bench theo luật một bench.** Mỗi nhóm:
   - gate xanh trên nhánh, rồi lấy khóa `~/.claude/bench-locks/support-creatives` (lấy riêng, `mkdir` lỗi thì dừng);
   - `git switch main`, `git merge --no-ff <nhánh>`. Xung đột thì dừng và hỏi;
   - `docker compose up -d --build` ở `D:\support-creatives`, chờ healthy;
   - đo bằng `fpcheck` và `muse audit`, chạy e2e (`SC_E2E_ADMIN_PASSWORD` lấy từ env như ghi chú bench), rồi trả khóa.
9. **Không mở profile của #7–#14** (người dùng để nguyên). `fpcheck` trên bench chỉ chạy profile 1 (Linux, #1), profile 2
   (Windows, #6) và một profile thử tạo riêng không có Gmail (xóa khi xong nhóm cuối).

## Đồ thị phụ thuộc

```
T1 cookie flags + muse audit ──┐
T2 probe fpcheck ── T3 CLI ────┴── T4 bench mốc (F0) ── Checkpoint 0 ── PR F0
                                         │
        ┌────────────────────────────────┼─────────────────────────┐
        ▼                                ▼                         ▼
T5 spike S1 ── Checkpoint S1       T14 LoginGate ── T15 nhãn    T19 fpcheck Chrome
   │                                T16 gõ phím, nhịp           T20 app gửi tz/locale ── T21 tool-muse dùng
T6 webgl_config ── T7 cảnh báo      T17 bridge không đăng nhập   T22 cờ khởi chạy, kiểm phiên
   │                                    lại khi có checkpoint      │
T8 bench F1 ── Checkpoint 1         T18 bench F3 ── Checkpoint 3  T23 bench F4 ── Checkpoint 4

(độc lập với F0, cắt từ 59b3584)
T9 giới hạn tự gán ── T10 giới hạn form ── T11 trang Proxy ── T12 log IP đổi ── T13 bench F2 ── Checkpoint 2

Tất cả ── Checkpoint cuối: thử thực tế với đợt Gmail mới
```

Thứ tự làm đúng như người dùng duyệt: F0 → S1 → F1 → F2 → F3 → F4. Nhóm sau chỉ bắt đầu khi checkpoint của nhóm trước
qua.

## Rủi ro

| Rủi ro | Mức | Cách đỡ |
|---|---|---|
| GPU máy trong container (WSLg D3D12 hoặc phần mềm) không có trong danh sách của Camoucat, nên F1 không tắt được nhiễu bằng `webgl_config` | Cao | S1 trả lời trước khi viết code F1. Không có thì dừng và hỏi: `canvas_noise=False` hay gắn GPU thật |
| D37 sửa cùng tệp: `options.py` (chế độ hiện), `muse_login` (checkpoint), engine `tool-muse` | Trung bình | Merge vào local `main` theo luật, xung đột thì dừng hỏi. Dùng chung `cookies.flags` (quyết định 3) |
| muse-recovery và muse-history (chỉ có trên bench) cũng sửa `muse_login/service.py` và `muse_bridge/service.py` | Trung bình | Như trên. Đọc diff của chúng trên local `main` trước khi làm F3 |
| PR F2 kéo theo commit D34/D35/profile-linux, vì các nhánh đó chưa có PR | Trung bình | F2 lên bench bằng merge cục bộ như thường. Mở PR F2 chỉ sau khi người dùng quyết PR của D34/D35/profile-linux |
| Đổi GPU khai của profile Linux đang có Gmail tốt (#1): Meta thấy WebGL khác một lần | Thấp | Một lần, cùng IP và cookie. Vẫn báo người dùng ở Checkpoint 1 trước khi PR |
| Gõ phím chậm làm đăng nhập lâu hơn `LOGIN_TIMEOUT` | Thấp | Độ trễ 60–180 ms mỗi phím: khoảng 5 giây cho email cộng mật khẩu. Test có đo |
| `fpcheck` khởi động Firefox có thể mở lại tab cũ (muse.ai) | Thấp | Chỉ chạy trên các profile ở quyết định 9. Kiểm `current_page_info` lúc mở, ghi vào kết quả |

## Câu hỏi mở

1. Sau S1, nếu GPU máy không có trong danh sách: `canvas_noise=False` hay gắn GPU thật vào container trên server? Hỏi ở
   Checkpoint S1.
2. Khi nào mở PR cho D34/D35/profile-linux (PR F2 cần chúng đi trước)? Hỏi ở Checkpoint 2.
3. Đợt Gmail mới để thử thực tế: bao nhiêu và khi nào? Hỏi ở Checkpoint cuối. Đăng nhập thật chỉ chạy khi người dùng đồng ý.
