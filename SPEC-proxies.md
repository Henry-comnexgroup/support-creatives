# Spec: proxies — quản lý proxy

Module id: `proxies` (xem `CAPABILITY-MAP.md`). Phụ thuộc: `identity`. Trạng thái: **đã duyệt** ngày 2026-12-24.

Quy ước chung theo `SPEC-core.md`; quyền, đăng nhập, CSRF theo `SPEC-identity.md`. Spec này chỉ ghi phần riêng của `proxies`.

## Objective

Có một kho proxy để gán cho profile trình duyệt, và biết proxy nào còn dùng được trước khi mở trình duyệt.

**Người dùng (có quyền) cần:**

- thêm, sửa, xóa proxy; dán cả danh sách proxy của nhà cung cấp để nhập một lần;
- kiểm tra proxy: còn sống không, IP ra là gì, ở nước nào, chậm hay nhanh; kiểm tra một proxy hoặc cả loạt;
- tìm và lọc theo trạng thái, loại, quốc gia.

**Các module sau dùng proxies:**

- `profiles` gán 1 proxy cho 1 profile (D5) và cho biết proxy nào đang được dùng (để chặn xóa).
- `browser-runtime` lấy thông tin proxy ở dạng Playwright cần để mở trình duyệt qua proxy đó (D8).

**Ngoài phạm vi v1:**

- proxy xoay/sticky session theo API của nhà cung cấp
- mua/gia hạn proxy
- tự động kiểm tra theo lịch
- proxy SOCKS4

### Giả định

1. Loại proxy hỗ trợ: `http`, `https`, `socks5` (những loại Camoucat/Playwright mở được; socks5 có tên đăng nhập và mật khẩu).
2. Một proxy có thể dùng chung cho nhiều profile (giả định ghi trong bản đồ module, chốt ở đây).
3. Không cho hai proxy trùng nhau: cùng loại + host + cổng + tên đăng nhập.
4. Quốc gia tra **offline** bằng database GeoIP có sẵn trong image Camoucat (đã thử: `GeoIP2-City`, ra mã ISO như `VN`, `US`).
   Không gửi IP đi đâu để tra.
5. IP ra lấy bằng một request qua proxy tới dịch vụ trả IP công khai, mặc định `https://api.ipify.org?format=json`,
   đổi được bằng `SC_PROXY_CHECK_URL`. Request này không mang dữ liệu nào của app.
6. Nhóm `member` mặc định có cả hai quyền của module này. **Sửa bởi D27** (`SPEC-amend-d26-d31.md`): từ 2026-12-25 không cấp mặc định cho ai, Thành viên chỉ còn Chat và Kho media.

## Quyền

| Mã | Ý nghĩa | Mặc định |
|---|---|---|
| `proxies.view` | Xem danh sách proxy | không ai (D27, trước đó `member`) (và `admin`) |
| `proxies.manage` | Thêm, sửa, xóa, nhập hàng loạt, kiểm tra, xem mật khẩu proxy | không ai (D27, trước đó `member`) (và `admin`) |

## Dữ liệu (migration `0003_proxies`)

Bảng `proxies`:

| Cột | Ghi chú |
|---|---|
| `id` | |
| `name` | Tên gợi nhớ, không bắt buộc; trống thì hiện `host:port` |
| `scheme` | `http` / `https` / `socks5` |
| `host`, `port` | `port` 1–65535 |
| `username` | Có thể trống |
| `password_encrypted` | Mã hóa bằng `app/crypto.py` (Fernet); trống nếu không có |
| `notes` | Ghi chú, tối đa 500 ký tự |
| `status` | `unchecked` / `ok` / `error` |
| `exit_ip`, `country_code`, `latency_ms` | Kết quả lần kiểm tra gần nhất |
| `last_error` | Lý do lỗi gần nhất (tiếng Việt, ngắn) |
| `last_checked_at`, `created_at`, `updated_at` | Giờ UTC |

Ràng buộc unique: (`scheme`, `host`, `port`, `username`).

## Màn hình `/proxies`

Menu "Proxy" ở nhóm chính, cần quyền `proxies.view`.

- **Bảng (50 dòng mỗi trang):**
  - proxy: tên, kèm `scheme://host:port`
  - tên đăng nhập (hoặc "—")
  - trạng thái: pill "Hoạt động" (xanh), "Lỗi" (đỏ, rê chuột xem lý do), "Chưa kiểm tra" (xám)
  - IP ra + quốc gia, độ trễ (ms), kiểm tra lúc
  - thao tác: Kiểm tra, Sửa, Xóa
- **Tìm và lọc:**
  - tìm theo tên, host, IP ra (không dấu, không phân biệt hoa thường)
  - lọc theo trạng thái, loại, quốc gia
- **Chọn nhiều dòng** (checkbox) để "Kiểm tra đã chọn" hoặc "Xóa đã chọn". Có thêm nút "Kiểm tra tất cả" (theo bộ lọc hiện tại).
- **Panel thêm/sửa:**
  - các ô: tên, loại, host, cổng, tên đăng nhập, mật khẩu, ghi chú
  - khi sửa, ô mật khẩu để trống nghĩa là giữ nguyên
  - nút "Hiện mật khẩu" lấy mật khẩu qua HTMX, chỉ cho người có `proxies.manage`
- **Panel nhập hàng loạt:**
  - một ô dán văn bản, mỗi dòng một proxy, kèm chọn loại mặc định cho dòng không ghi loại
  - các định dạng nhận được:
    - `host:port`
    - `host:port:user:pass`
    - `user:pass@host:port`
    - `scheme://[user:pass@]host:port`
  - kết quả trả về: số dòng thêm mới, số dòng trùng (bỏ qua), các dòng lỗi kèm số dòng và lý do
  - (D35, `SPEC-amend-d35.md`) dòng "Tự nhận" dò ra loại thì proxy được lưu luôn với kết quả của lần dò đó: "Hoạt động", IP ra,
    nước, độ trễ (trước đây lưu "Chưa kiểm tra"); dòng có ghi loại vẫn không kiểm. Luật nhập nằm ở
    `proxies.service.import_and_check`, dùng chung với ô "Danh sách proxy" ở panel nhập Gmail; ở đó (`check_known_schemes=True`)
    mọi dòng đều được kiểm, kể cả proxy đã có trong kho (kiểm lại bằng loại đã lưu)
  - tối đa 5.000 dòng mỗi lần
- **Xóa:** qua hộp xác nhận. Proxy đang được profile dùng thì bị chặn (khi module `profiles` đã có), kèm thông báo số profile đang dùng.

## Kiểm tra proxy

- **Một lần kiểm tra** = một request `GET` tới `SC_PROXY_CHECK_URL` qua proxy đó, timeout `SC_PROXY_CHECK_TIMEOUT` (mặc định 10 giây).
  - Thành công: lưu IP ra, quốc gia (tra offline), độ trễ, trạng thái `ok`.
  - Thất bại: trạng thái `error`, lý do tiếng Việt:
    - "Hết thời gian chờ"
    - "Sai tên đăng nhập hoặc mật khẩu proxy (407)"
    - "Không kết nối được tới proxy"
    - "Proxy trả lỗi HTTP 5xx"
    - "Không đọc được IP trả về"
- **Kiểm tra một dòng:** chạy ngay trong request (tối đa khoảng 10 giây), rồi thay dòng đó trong bảng.
- **Kiểm tra nhiều dòng:** chạy nền trong tiến trình app, tối đa `SC_PROXY_CHECK_CONCURRENCY` (mặc định 20) proxy cùng lúc.
  - Màn hình hiện thanh tiến độ "Đã kiểm tra 37/120", HTMX hỏi lại mỗi 2 giây; bảng tự làm mới khi xong.
  - Mỗi lúc chỉ có một lượt kiểm tra hàng loạt; bấm thêm thì báo đang có lượt chạy.
  - App khởi động lại giữa chừng thì lượt đó dừng; proxy chưa kịp kiểm tra giữ kết quả cũ.

## Hợp đồng cho module khác

```python
from app.modules.proxies.service import get_proxy, playwright_proxy, register_usage_counter

proxy = get_proxy(db, proxy_id)  # None nếu không có
playwright_proxy(proxy, cipher)  # {"server": "socks5://h:p", "username": ..., "password": ...}
register_usage_counter(lambda db, proxy_id: n)  # profiles đăng ký: số profile đang dùng proxy
```

## Tech Stack bổ sung (cần bạn duyệt vì là thư viện mới)

| Thư viện | Dùng cho | Ghi chú |
|---|---|---|
| `httpx2[socks]` | Gửi request kiểm tra qua proxy http/https/socks5 | Đang có ở nhóm dev (TestClient); chuyển sang thư viện chạy thật và thêm extra `socks` (kéo theo `socksio`) |
| `maxminddb` | Đọc database GeoIP offline | Đã có sẵn trong lock vì Camoucat dùng; khai báo thẳng để không phụ thuộc gián tiếp |

**Biến môi trường mới:**

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_PROXY_CHECK_URL` | `https://api.ipify.org?format=json` | Dịch vụ trả IP công khai, gọi qua proxy |
| `SC_PROXY_CHECK_TIMEOUT` | `10` | Giây chờ tối đa cho mỗi lần kiểm tra |
| `SC_PROXY_CHECK_CONCURRENCY` | `20` | Số proxy kiểm tra cùng lúc khi chạy hàng loạt |
| `SC_GEOIP_DB` | tự tìm trong cache của Camoucat | Đường dẫn file `.mmdb`; không có thì cột quốc gia để trống |

## Project Structure

```
app/modules/proxies/
  __init__.py          → register(app): route, menu, quyền
  permissions.py       → proxies.view, proxies.manage
  models.py            → Proxy
  parsing.py           → đọc một dòng proxy theo 4 định dạng
  service.py           → CRUD, nhập hàng loạt, playwright_proxy, register_usage_counter
  checker.py           → kiểm tra một proxy (httpx2), tra quốc gia (maxminddb), lượt kiểm tra hàng loạt
  routes.py
  templates/proxies/   → trang, bảng, panel thêm/sửa, panel nhập, thanh tiến độ
migrations/versions/0003_proxies.py
tests/unit/proxies/, tests/integration/proxies/
e2e/test_proxies.py
```

## Testing Strategy

- **Unit:**
  - đọc dòng proxy: 4 định dạng, IPv4/tên miền, cổng sai, thiếu phần, dòng trống, khoảng trắng
  - đổi lỗi kỹ thuật thành câu tiếng Việt; `playwright_proxy`
- **Integration:**
  - thêm/sửa/xóa, trùng lặp, mật khẩu được mã hóa trong database và không hiện ở trang danh sách
  - "Hiện mật khẩu" cần `proxies.manage`
  - nhập hàng loạt với dòng hợp lệ, trùng, lỗi
  - quyền xem/sửa; lọc và tìm
- **Kiểm tra proxy:**
  - test dùng một client HTTP giả (`MockTransport`), không gọi mạng thật;
  - có thêm một test chạy thật: dựng một proxy HTTP tạm ngay trong test (thư viện chuẩn Python, cổng ngẫu nhiên trên
    127.0.0.1), trỏ `SC_PROXY_CHECK_URL` vào một server tạm, chạy được cả trên Windows lẫn trong container `--network none`.
- **Lượt kiểm tra hàng loạt:** giới hạn số proxy chạy cùng lúc, tiến độ, chặn lượt thứ hai.
- **e2e trên bench:** thêm proxy, nhập hàng loạt, kiểm tra một proxy hỏng (`127.0.0.1:1`) ra "Lỗi". Nếu bạn có proxy thật để
  thử thì thêm kịch bản "Hoạt động" (xem câu hỏi bên dưới).
- **Coverage:** giữ ngưỡng 80%.

## Boundaries (thêm cho proxies)

- **Luôn làm:** mã hóa mật khẩu proxy khi lưu; không đưa mật khẩu vào log, vào trang danh sách hay vào thông báo lỗi.
- **Hỏi trước:** đổi dịch vụ kiểm tra IP mặc định; kiểm tra tự động theo lịch.
- **Không bao giờ:** gửi danh sách proxy hay thông tin đăng nhập proxy ra bất kỳ dịch vụ nào ngoài chính proxy đó khi kiểm tra.

## Success Criteria

1. Thêm proxy `socks5` có tên đăng nhập và mật khẩu: database chỉ lưu mật khẩu đã mã hóa; trang danh sách không chứa mật
   khẩu; "Hiện mật khẩu" trả đúng mật khẩu cho người có `proxies.manage`, 403 với người chỉ có `proxies.view`.
2. Dán 6 dòng gồm đủ 4 định dạng, 1 dòng trùng và 1 dòng sai: thêm 4, báo 1 trùng, báo 1 lỗi kèm số dòng.
3. Kiểm tra qua proxy HTTP tạm trong test: trạng thái `ok`, có IP ra và độ trễ. Proxy không tồn tại: trạng thái `error`,
   lý do "Không kết nối được tới proxy". Proxy đòi mật khẩu mà gửi sai: "Sai tên đăng nhập hoặc mật khẩu proxy (407)".
4. Kiểm tra hàng loạt 50 proxy: không quá `SC_PROXY_CHECK_CONCURRENCY` proxy chạy cùng lúc; tiến độ hiện đúng; bấm lần hai khi
   đang chạy thì bị từ chối.
5. Lọc "Lỗi" chỉ ra proxy lỗi; tìm theo IP ra tìm được.
6. Người không có `proxies.view` không thấy menu "Proxy" và bị 403 khi vào thẳng.
7. `playwright_proxy` trả đúng dạng Playwright cần cho cả 3 loại proxy.
8. Gate xanh, coverage ≥ 80%; test Linux xanh; e2e (core + identity + proxies) xanh trên bench.

## Open Questions

Không còn. Duyệt ngày 2026-12-24 không kèm câu trả lời, nên chốt theo phương án mặc định đã nêu (D15 trong bản đồ module):

1. Nhập hàng loạt chỉ bằng dán văn bản, chưa có tải file.
2. Bốn định dạng dòng ở trên là đủ.
3. Lấy IP ra qua `https://api.ipify.org?format=json`.
4. Chưa có proxy thật: e2e kiểm tra trường hợp lỗi; trường hợp thành công kiểm tra bằng proxy tạm trong test integration.
5. Nhóm `member` mặc định có cả `proxies.view` và `proxies.manage` (đến D27; từ D27 không còn).
