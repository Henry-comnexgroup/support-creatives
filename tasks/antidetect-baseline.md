# Mốc đo antidetect-audit (bench)

Ghi kết quả `muse audit` và `fpcheck` trên bench, trước và sau mỗi nhóm. Không ghi email, IP hay cookie.

## Trước khi sửa: F0 lên bench (2026-12-26 14:31–14:40)

Bench `D:\support-creatives`, local `main` `19ef2c2` (merge F0 vào `61589b8`). Merge xung đột với muse-recovery ở
`app/tools/muse.py` và hai tệp test, gỡ bằng cách giữ cả hai bên như người dùng đồng ý. 186 test liên quan xanh trước khi
commit merge. `docker compose up -d --build`: app healthy. e2e: 46 passed, 2 skipped, 1 failed
(`test_xpaths.py::test_a_wrong_xpath_is_refused…`). Test lỗi đó chạy lại riêng 2 lần đều xanh, nên là test chập chờn, không
liên quan F0.

### `muse audit`

| Gmail | Trạng thái app | `hatch_vml` | checkpoint |
|---|---|---|---|
| #1 | Cookie sống | có | không |
| #6 | Cookie sống | có | không |
| #7 | Đăng nhập lỗi (D37: Meta giữ ở auth.meta.com) | không | **có** |
| #8 | Đăng nhập lỗi (D37: "Confirm you're human") | không | **có** |
| #9 | Cookie sống | không | **có** |
| #10 | Cookie sống | không | **có** |
| #11 | Cookie sống | không | không |
| #12 | Cookie sống | không | **có** |
| #13 | Cookie sống | không | **có** |
| #14 | Cookie sống | không | **có** |
| #15 | Cookie sống | có | không |
| #16 | Cookie sống | không | **có** |
| #17 | Cookie sống | có | không |
| #18 | Cookie sống | không | không |

**8/14 có dấu checkpoint.** #11 và #18 không có dấu checkpoint nhưng cũng thiếu `hatch_vml`, nên chưa rõ là tốt hay không.
Chỉ 4 Gmail đủ cả hai dấu tốt: #1, #6, #15, #17.

### `fpcheck --launches 2` (ở `about:blank`, cửa sổ WSLg)

| Profile | Hệ điều hành | Canvas trong một lần mở | Canvas giữa hai lần mở | Nhiễu Camoucat | GPU trang thấy | Múi giờ | Ngôn ngữ |
|---|---|---|---|---|---|---|---|
| 1 (#1) | Linux | **khác nhau** | khác nhau | **có** | Radeon R9 200 Series | America/Chicago | en-US, en |
| 2 (#6) | Windows | **khác nhau** | khác nhau | **có** | ANGLE GTX 980 (D3D11) | America/Chicago | en-US, en |
| 15 (thử, không Gmail) | Linux | **khác nhau** | khác nhau | **có** | Radeon HD 3200 | America/Chicago | en-US, en |

Cả ba: `webdriver` false, lúc mở chỉ có tab `about:blank`. Profile thử 15 ("fpcheck-linux", proxy 3) được tạo cho việc đo, xóa
ở checkpoint cuối.

## Phát hiện khi làm F1: Firefox 159 tự gắn khóa canvas theo phiên và trang web

Trên một trang thật, canvas của Firefox 159 **thường** khác nhau giữa hai phiên, dù đã tắt nhiễu Camoucat. Nguyên nhân là lớp
bảo vệ mặc định của Firefox (`privacy.baselineFingerprintingProtection`): Firefox thật của mọi người dùng cũng bật nó. Tắt
lớp này đi thì canvas giống hệt giữa các lần mở. Ở `about:blank` (không có trang) thì không có khóa đó.

Đây là hành vi của Firefox thật nên giữ nguyên. `fpcheck` đo ở `about:blank` để thấy nhiễu của Camoucat. Trên trang thật,
tiêu chí là canvas đứng yên trong một lần mở. Nhiễu Camoucat thì đổi ở mỗi lần đọc.

## Sau F1, F2, F3 lên bench (2026-12-26 16:18–16:31)

Bench local `main` `4435cc7` (merge F1 `vu-diep/antidetect-canvas`, F2 `vu-diep/antidetect-proxy-cap`, F3
`vu-diep/antidetect-login-pace` vào `72535c5`, cả ba sạch). Trước khi build: 1464 test liên quan xanh ngay trên bench.
`docker compose up -d --build`: app healthy. e2e: **47 passed, 2 skipped**.

### `fpcheck --launches 2` (ở `about:blank`, cửa sổ WSLg), so với mốc

| Profile | Hệ điều hành | Canvas trong một lần mở | Canvas giữa hai lần mở | Nhiễu Camoucat | Ngôn ngữ |
|---|---|---|---|---|---|
| 1 (#1) | Linux | **giống nhau** (trước: khác) | **giống nhau** (trước: khác) | **không** (trước: có) | en-US, en |
| 2 (#6) | Windows | khác nhau | khác nhau | có (cố ý giữ, dòng có nhãn "Canvas nhiễu") | en-US, en |
| 15 (thử) | Linux | **giống nhau** | **giống nhau** | **không** | en-US, en |

### Luật proxy (F2), đọc trên bench

`SC_MAX_GMAIL_PER_PROXY=2`.
- Proxy 1 có 5 Gmail và proxy 8 có 3 Gmail: được đánh dấu "Vượt giới hạn" và giữ nguyên.
- Proxy 1 và 4 cùng dải /24, được đánh dấu "Trùng dải".
- **Mọi proxy đều đã có từ 2 Gmail trở lên**, nên tự gán không còn chỗ. Gmail thêm mới sẽ chưa có proxy (kèm câu báo) cho tới khi
  thêm proxy.

### Nhịp đăng nhập (F3)

`SC_LOGIN_MIN_GAP_SECONDS=60`. Không đăng nhập thật trên bench vì người dùng chưa đồng ý. Nhịp thật sẽ xem ở lần thử thực tế.

## Sau F4 lên bench (2026-12-26 16:35–16:42)

Bench local `main` `adc29e1` (merge F4 `vu-diep/antidetect-tool-muse`, sạch). 177 test liên quan và 160 test tool-muse xanh
trên bench. `docker compose up -d --build`: app và tool-muse healthy. e2e: **47 passed, 2 skipped**. selfcheck tool-muse OK.

Múi giờ và ngôn ngữ được gửi cho `gmail-1`, `gmail-6` bằng đúng bước `PUT /accounts` của app (cookie và proxy cũ, không gọi Meta).
Kết quả `tool_muse fpcheck` (ở `about:blank`):

| Nick | Múi giờ | Ngôn ngữ | `webdriver` | HeadlessChrome | Canvas | WebGL |
|---|---|---|---|---|---|---|
| gmail-1 | America/Chicago (trùng Firefox của profile) | en-US, en | false | không | đứng yên | **SwiftShader** |
| gmail-6 | America/Chicago | en-US, en | false | không | đứng yên | **SwiftShader** |

**Phát hiện mới:** Chrome của tool-muse vẽ WebGL bằng SwiftShader (bộ vẽ phần mềm của Google, vì container không có GPU), và
trang đọc được đúng chữ "SwiftShader". Đây là dấu hiệu máy ảo hay bot rất quen thuộc, không sửa được bằng cờ khởi chạy. Ba
hướng xử lý, cần người dùng chọn:
- (a) cho việc Muse chạy ngay trên Camoucat của profile (F4 bản đầy đủ, một trình duyệt cho một phiên);
- (b) gắn GPU thật vào container tool-muse trên server;
- (c) để nguyên. #1 và #6 vẫn sống nhiều ngày với cách này.
