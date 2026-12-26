# Spike S1 (antidetect-audit): GPU máy trong container, và cách tắt nhiễu canvas

Ngày 2026-12-26. Script nháp ở chat-scratch (`antidetect-s1/s1.py`), không vào repo. Chạy trong container bỏ đi từ image
`support-creatives:test-antidetect` (app và test ở nhánh `vu-diep/antidetect-browser`, Camoucat 0.5.12, Firefox 159 beta.48),
không mở cổng, không dùng bench. Chỉ đo ở `about:blank`, không vào trang nào.

## Kết quả

| | (a) chạy ngầm, không `DISPLAY` (như server) | (b) có cửa sổ qua WSLg (như bench) |
|---|---|---|
| `/dev/dri` trong container | không có | không có |
| GPU Firefox thật sự vẽ (`host_gpu`) | `Mesa/X.org`, `llvmpipe, or similar` | `Mesa/X.org`, `llvmpipe, or similar` |
| Có trong `firefox_gpus("linux")` không | **không** (danh sách 15 cặp chỉ có `Mesa` + `llvmpipe, or similar`, tên hãng khác) | **không** |
| Như hiện nay | nhiễu bật, canvas đọc 2 lần ra 2 kết quả khác nhau | như (a) |
| `canvas_noise=False` | hết cảnh báo, canvas giống nhau trong một lần mở và giữa hai lần mở | như (a) |

WSLg không đưa GPU vào container: Docker Desktop trên Windows không có `/dev/dri`. Vì vậy bench và server đều vẽ bằng phần
mềm (`llvmpipe`).

## Phát hiện phụ: cột GPU ở trang Profiles không phải GPU trang web thấy

Camoucat **không** dùng GPU ghi trong fingerprint đã lưu. `fpgen.yml` ghi rõ: "WebGL is drawn by camoucat/webgl.py".
Camoucat bốc một GPU theo hạt giống của identity, nên GPU đó giữ nguyên giữa các lần mở. Ví dụ ở lần thử này, fingerprint
ghi "Intel(R) HD Graphics 400, or similar", còn trang thấy "NVIDIA GeForce GTX 980, or similar". Cột GPU ở trang Profiles
(lấy từ fingerprint) vì vậy sai với cái site thấy. Ảnh hưởng nhỏ, ghi lại để sửa sau nếu cần.

Hệ quả: vì app không truyền GPU nào, nếu máy có GPU thật nằm trong danh sách của Camoucat (server có `/dev/dri`, Mesa
Intel/AMD), profile Linux sẽ **tự** khai đúng GPU máy và không bị nhiễu, không cần sửa code.

## Ba cách cho máy vẽ bằng phần mềm (bench và server hiện nay)

| Cách | Trang thấy | Còn lộ gì |
|---|---|---|
| **B. `canvas_noise=False`** cho profile Linux, giữ GPU Camoucat bốc | Canvas 2D thật và ổn định. Hash canvas 2D chủ yếu phụ thuộc font và cách vẽ chữ (thường vẽ bằng CPU), ít phụ thuộc GPU | Ảnh WebGL vẽ ra (đọc pixel) là của `llvmpipe`, trong khi thông số WebGL khai GPU khác. Chỉ site so hash ảnh WebGL với kho GPU mới thấy |
| C. Khai đúng `llvmpipe` (`webgl_config=("Mesa", "llvmpipe, or similar")`) và `canvas_noise=False` | Mọi thứ khớp máy thật | Máy "không có GPU" là dấu hiệu của máy ảo hay server, hay gặp ở bot |
| D. Gắn GPU thật vào container trên server (`/dev/dri`) | Khớp hoàn toàn, không cần sửa code | Cần server có GPU. Bench (Docker Desktop) không làm được |

**Đề xuất:** B ngay cho profile Linux (bench và server). Profile Windows/macOS cũ giữ nhiễu: tắt đi thì canvas lộ cách
vẽ chữ của Linux trong khi khai Windows. Sau này có server có GPU thì làm D, B tự hết tác dụng (Camoucat chỉ thêm nhiễu khi
cần).

Theo Checkpoint S1, chờ người dùng chọn trước khi viết T6.
