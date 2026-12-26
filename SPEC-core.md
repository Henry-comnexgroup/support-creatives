# Spec: core — khung dự án support-creatives

Module id: `core` (xem `CAPABILITY-MAP.md`). Trạng thái: **đã duyệt** ngày 2026-12-24.

## Objective

Dựng nền móng chung, để từ module `identity` trở đi chỉ cần thêm tính năng:

- Một app FastAPI chạy được trên máy dev (Windows, để chạy test) và trong Docker (Linux, cho bench và chạy thật).
- Database SQLite + migration Alembic. Dữ liệu nằm trên Docker volume, không mất khi khởi động lại container.
- Khung giao diện theo bản demo ShopCare v5: sidebar, tiêu đề trang, bảng, nút, pill trạng thái, form, hộp thoại, trang lỗi.
- Docker image có sẵn trình duyệt Camoucat, kèm một bài test chứng minh trình duyệt mở được trong container.
- Một lệnh duy nhất chạy toàn bộ phần kiểm tra (lint + test).

Người dùng của module này là lập trình viên. Người dùng cuối chỉ thấy khung trống và trang `/healthz`.

**Ngoài phạm vi `core`:** đăng nhập, phân quyền, mọi màn hình nghiệp vụ (các module sau).

### Giả định

1. Một instance duy nhất, một nhóm nhỏ dùng nội bộ. SQLite đủ dùng; đổi sang Postgres là việc phải hỏi trước.
2. Giao diện cho máy tính, dùng tốt từ độ rộng 1024px trở lên. Chưa làm giao diện điện thoại.
3. Giao diện tiếng Việt; tên biến, hàm, bảng bằng tiếng Anh. Chưa cần đa ngôn ngữ.
4. Khi chạy thật, HTTPS do reverse proxy bên ngoài lo. App chỉ nghe HTTP ở cổng 8000.

## Tech Stack

| Thành phần | Lựa chọn | Phiên bản |
|---|---|---|
| Ngôn ngữ | Python | 3.12 (image `python:3.12-slim-bookworm`) |
| Quản lý thư viện | uv, khóa phiên bản bằng `uv.lock` | uv 0.13.x |
| Web | FastAPI + Uvicorn | 0.168.x / 0.58.x |
| Giao diện | Jinja2 render từ server + HTMX (tự host) + CSS thuần | Jinja2 3.1.x, HTMX 2.0.11 |
| Form | python-multipart | 0.0.37 |
| ORM / migration | SQLAlchemy 2 (sync) + Alembic | 2.1.x / 1.20.x |
| Database | SQLite, chế độ WAL, file nằm trên volume `/data` | — |
| Cấu hình | pydantic-settings, biến môi trường tiền tố `SC_` | 2.16.x |
| Mã hóa dữ liệu bí mật | cryptography (Fernet) | 51.x |
| Trình duyệt | `camoucat[geoip]` (kéo theo camoucore 0.8.3 và Playwright < 1.63) | `==0.5.12` |
| Test | pytest, pytest-cov, httpx2 (bản kế nhiệm httpx, Starlette 1.11 dùng cho TestClient) | 9.2.x / 7.1.x / 2.18.x |
| Lint + format | ruff | 0.17.x |
| Font | Be Vietnam Pro (giấy phép OFL), tự host file woff2 | — |
| Icon | Lucide (giấy phép ISC), nhúng SVG inline | — |

Lý do chọn:

- **SQLAlchemy sync:** chỉ có CRUD nhỏ trên một instance. FastAPI tự chạy route sync trong threadpool, nên dùng sync đơn giản hơn async mà không mất gì.
- **Jinja2 + HTMX:** chỉ một dự án Python, một container, không cần bước build Node. Bản demo vốn là HTML + CSS thuần, nên chuyển sang template rất trực tiếp.
- **Font:** Figtree (font của bản demo) không có dấu tiếng Việt, nên đổi sang Be Vietnam Pro. Giữ nguyên toàn bộ màu, khoảng cách và bố cục của demo.

## Commands

**Trên máy dev (Windows, Git Bash hoặc PowerShell)**, chạy ở thư mục dự án hoặc worktree:

```
uv sync                                                  # cài thư viện, kể cả nhóm dev
uv run ruff check . ; uv run ruff format --check .       # lint
uv run pytest                                            # unit + integration (tự bỏ qua test cần Linux)
uv run pytest --cov                                      # kèm coverage, ngưỡng 80% (cấu hình trong pyproject)
uv run alembic revision --autogenerate -m "mo ta"        # tạo migration mới
uv run python -m app.tools.genkeys                       # in SC_SECRET_KEY và SC_ENCRYPTION_KEY để dán vào .env
```

**Gate** (phải xanh trước mỗi commit): `ruff check` + `ruff format --check` + `pytest --cov`.

**Test cần Linux** (container tạm, không mở cổng, chạy được cả trong worktree):

```
docker build --target test -t support-creatives:test .
docker run --rm --shm-size=1g support-creatives:test     # chạy toàn bộ pytest, kể cả test đánh dấu linux
```

**Bench** (chỉ ở `D:\support-creatives`, nhánh `main` local, http://localhost:8000):

```
docker compose up -d --build
docker compose logs -f app
curl http://localhost:8000/healthz
docker compose down                                      # giữ dữ liệu; "down -v" xóa volume (phải hỏi trước)
```

**Git và PR** (repo `Henry-comnexgroup/support-creatives`):

```
git fetch origin
git worktree add --no-track -b feat/<module> D:/support-creatives-<module> origin/main   # mỗi module một worktree
git push -u origin feat/<module>                        # push nhánh ticket, không bao giờ push main
GH_TOKEN=$(gh auth token --user Henry-comnexgroup) gh pr create --repo Henry-comnexgroup/support-creatives --base main
```

- Repo này có helper credential cục bộ dùng token của tài khoản `Henry-comnexgroup`, vì tài khoản gh mặc định của
  máy (`vu-diep`) không có quyền ghi. Lệnh `gh` cần `GH_TOKEN` như trên vì lý do tương tự.
- `main` local ở bench không có upstream; cập nhật bằng `git fetch` + `git merge origin/main`.

## Project Structure

```
D:\support-creatives\
├─ CAPABILITY-MAP.md, SPEC-<module>.md   → bản đồ module và spec từng module
├─ tasks/plan.md, tasks/todo.md          → kế hoạch và danh sách task của module đang làm
├─ pyproject.toml, uv.lock, .python-version
├─ Dockerfile                            → các stage: base, deps, runtime, test
├─ compose.yaml                          → 1 service "app", cổng 8000, volume "sc-data"
├─ docker/entrypoint.sh                  → chạy "alembic upgrade head" rồi khởi động uvicorn
├─ .env.example                          → mẫu biến môi trường (file .env thật không commit)
├─ alembic.ini, migrations/              → migration Alembic
├─ app/
│  ├─ main.py                            → create_app(): middleware, router, static, trang lỗi
│  ├─ config.py                          → Settings đọc biến SC_*
│  ├─ db.py                              → engine, SessionLocal, Base, dependency get_db()
│  ├─ crypto.py                          → encrypt()/decrypt() bằng Fernet (dùng cho Gmail, proxy)
│  ├─ health.py                          → GET /healthz
│  ├─ nav.py                             → danh mục menu sidebar; module nào cũng tự đăng ký mục của mình
│  ├─ tools/genkeys.py                   → sinh khóa cho .env
│  ├─ web/
│  │  ├─ templates/                      → base.html, _sidebar.html, _macros.html, errors/, ui_kit.html
│  │  └─ static/                         → css/app.css, js/htmx.min.js, js/app.js, fonts/, icons/
│  └─ modules/                           → mỗi module một package: models.py, schemas.py, service.py,
│                                          routes.py, templates/ (thêm dần từ identity)
├─ tests/
│  ├─ conftest.py                        → app + database SQLite tạm cho từng test
│  ├─ unit/                              → logic thuần, không cần DB
│  ├─ integration/                       → gọi HTTP qua TestClient + DB thật đã chạy migration
│  └─ linux/                             → đánh dấu @pytest.mark.linux, chỉ chạy trong container
└─ e2e/                                  → Playwright Python, chạy với bench khi ticket đã xong
```

Quy ước tên: module id viết kebab-case trong tài liệu, package Python viết snake_case
(`gmail-accounts` → `app/modules/gmail_accounts`).

## Khung giao diện (theo bản demo)

Lấy từ bản demo `shopcare-demo-v5-redesign.html`:

- **Màu và bo góc:** dùng nguyên bộ token của demo: `--fg #0F172A`, `--t2 #334155`, `--mu #475569`, `--fa #64748B`,
  `--ln #E2E8F0`, `--ln2 #EEF2F6`, `--hv #F4F6F9`, `--bg #F8FAFC`, `--ac #2563EB`, `--ac2 #1D4ED8`, `--acs #EFF4FF`,
  xanh lá, đỏ, vàng cảnh báo (`--gr`, `--rd`, `--am` và các biến thể), `--r-sm 6px`, `--r 8px`, bóng `--pop`.
- **Bố cục:** sidebar 220px nền `--bg` có viền phải, vùng chính nền trắng. Trang có lề 24/32px, tiêu đề h1 20px đậm 600,
  hàng nút điều khiển cao 32px.
- **Sidebar:** logo (chữ "SC" trong ô vuông bo góc màu `--ac`) + "Support Creatives" ở trên. Nhóm menu chính:
  Profile, Proxy, Gmail. Nhóm "Quản trị": Tài khoản, Nhóm quyền, XPath. Dưới cùng: avatar chữ cái đầu, tên, vai trò; bấm vào mở popover "Đăng xuất". Ở `core` menu lấy từ
  `app/nav.py`; mục nào chưa có module thì chưa hiện.
- **Thành phần dùng chung** (macro Jinja trong `_macros.html`):
  - nút (mặc định, primary, ghost, nguy hiểm) và nút icon
  - pill trạng thái xanh / vàng / đỏ / xám
  - bảng `.tbl`: tiêu đề cột 12px màu nhạt, dòng phân cách mảnh, ô trạng thái trống
  - tiêu đề trang, ô tìm kiếm, select, công tắc (switch)
  - ô nhập form kèm lỗi
  - panel trượt bên phải cho form thêm/sửa
  - hộp xác nhận khi xóa
  - thông báo nhanh (toast) sau khi lưu
- **Hành vi:** số dùng `tabular-nums`, viền focus khi dùng bàn phím, chỉ chuyển màu (không chuyển động mạnh),
  tôn trọng `prefers-reduced-motion`.
- **Trang `/_ui`** (chỉ khi `SC_ENV=dev`): hiện mọi thành phần trên một trang để soát giao diện.
- **Trang chủ tạm** ở `core`: dòng "Chưa có module nào", để kiểm tra được khung giao diện.
- **Trang lỗi 404/500** dùng chung khung giao diện, nội dung tiếng Việt.
- **Không tải gì từ CDN:** font, HTMX và icon đều nằm trong `app/web/static`.

## Cấu hình (biến môi trường)

| Biến | Mặc định | Ý nghĩa |
|---|---|---|
| `SC_ENV` | `dev` | `dev` / `test` / `prod` |
| `SC_SECRET_KEY` | không có | Ký cookie phiên. Bắt buộc. |
| `SC_ENCRYPTION_KEY` | không có | Khóa Fernet mã hóa mật khẩu Gmail, mật khẩu proxy, mã 2FA. Bắt buộc. |
| `SC_DATABASE_URL` | `sqlite:////data/app.db` (container), `sqlite:///./var/app.db` (máy dev) | Chuỗi kết nối DB |
| `SC_DATA_DIR` | `/data` (container), `./var` (máy dev) | Thư mục dữ liệu; profile trình duyệt nằm ở `<SC_DATA_DIR>/profiles` |
| `SC_LOG_LEVEL` | `INFO` | Mức log |

- Thiếu `SC_SECRET_KEY` hoặc `SC_ENCRYPTION_KEY`, hoặc còn để giá trị mẫu của `.env.example`: app dừng ngay khi khởi động
  và báo rõ biến nào sai. Môi trường `test` tự sinh khóa tạm.
- Các module sau tự thêm biến của mình vào spec của chúng.

## Docker

- **Dockerfile nhiều stage:**
  - `base`: `python:3.12-slim-bookworm`, cài thư viện Linux mà Firefox cần (danh sách chốt bằng cách chạy bài test mở
    trình duyệt), lấy `uv` từ image `ghcr.io/astral-sh/uv`, tạo user không phải root `app` (uid 1000).
  - `deps`: `uv sync --frozen --no-dev`, rồi chạy `camoucat fetch` **bằng user `app`**. Trình duyệt nằm sẵn trong image,
    không tải lúc chạy.
  - `runtime`: chép mã nguồn và chạy `docker/entrypoint.sh` (migrate rồi chạy uvicorn ở `0.0.0.0:8000`).
  - `test`: `deps` + nhóm thư viện dev + `tests/`. Lệnh mặc định là `pytest`.
- **`compose.yaml`:** đúng một service `app`.
  - build target `runtime`, cổng `8000:8000`, `env_file: .env`
  - volume `sc-data:/data`, `shm_size: 1gb` (Firefox cần `/dev/shm`)
  - `init: true` để dọn tiến trình trình duyệt con, `restart: unless-stopped`
  - healthcheck gọi `/healthz` bằng Python có sẵn trong image (image slim không có curl)
- **Chế độ có cửa sổ lúc dev** (quyết định D2) sẽ do `browser-runtime` thêm, **chỉ bằng biến môi trường** trong chính
  `compose.yaml`. Không dùng file compose thứ hai (hook một-bench sẽ chặn).
- **`.dockerignore`** loại `.env`, `.git`, `var/`, `e2e/`, cache.

## Health

`GET /healthz`, không cần đăng nhập:

- Bình thường: `200 {"status": "ok", "db": "ok", "version": "<phiên bản trong pyproject>"}`.
- Không truy vấn được DB: `503` với `"db": "error"`.

Compose healthcheck và bước "chờ bench sẵn sàng" đều dựa vào endpoint này.

## Code Style

Mẫu dưới đây minh họa cách tách lớp cho các module sau (route mỏng, logic nằm trong service):

```python
# app/modules/proxies/service.py
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.proxies.models import Proxy
from app.modules.proxies.schemas import ProxyCreate


class ProxyAlreadyExistsError(Exception):
    """host:port:username đã có trong danh sách."""


def create_proxy(db: Session, data: ProxyCreate) -> Proxy:
    duplicate = db.scalar(
        select(Proxy.id).where(
            Proxy.host == data.host,
            Proxy.port == data.port,
            Proxy.username == data.username,
        )
    )
    if duplicate:
        raise ProxyAlreadyExistsError(f"{data.host}:{data.port}")
    proxy = Proxy(**data.model_dump(exclude={"password"}))
    proxy.set_password(data.password)  # mã hóa bằng app.crypto trước khi lưu
    db.add(proxy)
    db.commit()
    return proxy


# app/modules/proxies/routes.py
@router.post("/proxies", response_class=HTMLResponse)
def create(request: Request, form: Annotated[ProxyCreate, Form()], db: DbSession) -> Response:
    try:
        create_proxy(db, form)
    except ProxyAlreadyExistsError:
        return render(
            request,
            "proxies/_form.html",
            form=form,
            error="Proxy này đã có trong danh sách.",
            status_code=409,
        )
    return redirect_with_toast(request, "/proxies", "Đã thêm proxy.")
```

Quy ước:

- Route chỉ làm ba việc: đọc input, gọi service, render. Truy vấn và logic nằm trong `service.py`.
- Hàm service nhận `db: Session` làm tham số đầu, báo lỗi bằng exception nghiệp vụ, không trả HTTP response.
- Có type hint cho mọi hàm. Input được kiểm tra ở biên bằng schema Pydantic.
- Đặt tên: `snake_case` cho hàm và module, `PascalCase` cho class. Định danh tiếng Anh, chữ trên giao diện tiếng Việt.
- Mỗi module có thư mục template riêng; thành phần dùng chung lấy từ `_macros.html`. HTMX dùng cho cập nhật một phần
  trang (lọc bảng, panel, trạng thái). JavaScript chỉ là vài đoạn vanilla nhỏ.
- CSS: một file `app.css` theo token của demo, dùng lại tên class của demo (`.side`, `.pg`, `.tbl`, `.btn`, `.pill`...).
  Không dùng framework CSS.
- ruff lo format và lint, độ dài dòng 100.
- Không log và không `repr` dữ liệu bí mật: model có trường bí mật phải che giá trị khi in ra.

## Testing Strategy

- **Framework:** pytest. Viết test hỏng trước rồi mới viết code (TDD).
- **Các tầng test:**
  - `tests/unit/`: logic thuần (kiểm tra cấu hình, mã hóa, hàm phụ), không chạm DB.
  - `tests/integration/`: gọi HTTP qua `TestClient` trên DB SQLite tạm. DB được dựng bằng **chính migration Alembic**
    (không dùng `create_all`), để phát hiện migration lệch model.
  - `tests/linux/`: đánh dấu `@pytest.mark.linux`, cần Linux và Camoucat. Tự bỏ qua trên Windows, chạy trong image `test`.
  - `e2e/`: Playwright Python chạy với bench http://localhost:8000, chỉ khi ticket đã xong (không nằm trong gate).
- **Coverage:** `--cov=app --cov-fail-under=80` khi chạy trên máy dev.
- **Test riêng của `core`:**
  - Cấu hình: thiếu khóa, hoặc khóa còn giá trị mẫu, thì app không khởi động được và báo đúng tên biến.
  - `crypto`: mã hóa rồi giải mã ra đúng giá trị; giải mã bằng sai khóa thì báo lỗi.
  - `/healthz`: trả 200 khi DB tốt, 503 khi DB hỏng.
  - Khung giao diện: trang chủ render đúng chữ tiếng Việt có dấu, không có `src`/`href` trỏ ra host ngoài.
  - 404 dùng chung khung giao diện. `/_ui` có ở `dev`, trả 404 ở `prod`.
  - Migration: `alembic upgrade head` rồi `downgrade base` chạy sạch trên DB trống.
  - Linux: mở Camoucat headless với `telemetry=False`, nạp trang `data:` có `<title>ok</title>`, đọc được tiêu đề
    `ok`, đóng trình duyệt sạch.

## Boundaries

- **Luôn làm:**
  - Chạy gate trước mỗi commit, phải xanh.
  - Có migration cho mỗi thay đổi model, và đọc lại file autogenerate trước khi commit.
  - Mã hóa dữ liệu bí mật khi lưu (`app/crypto.py`), che chúng trong log.
  - Tự host mọi asset.
  - Luôn gọi Camoucat với `telemetry=False`.
  - Theo rule một bench: làm ticket trong worktree tách từ `origin/main`; bench ở `D:\support-creatives`, nhánh `main`
    local, cổng 8000.
- **Hỏi trước:**
  - Thêm thư viện ngoài danh sách Tech Stack.
  - Đổi database hoặc đổi phiên bản Camoucat.
  - Thêm service compose, thêm cổng, thêm file compose.
  - Migration xóa hoặc đổi tên cột/bảng đang có dữ liệu.
  - Xóa volume `sc-data` hoặc thư mục profile.
- **Không bao giờ:**
  - Commit `.env`, khóa, hay dữ liệu Gmail/proxy thật.
  - Log hay in mật khẩu, mã 2FA, thông tin đăng nhập proxy, cookie phiên.
  - Push `main` local, hoặc push lên remote khi chưa được yêu cầu.
  - Nạp asset từ CDN.
  - Bật telemetry của Camoucat.

## Success Criteria

1. Trên máy dev: `uv sync`, `uv run ruff check .`, `uv run ruff format --check .` và `uv run pytest` đều xanh,
   coverage ≥ 80%.
2. `docker build --target test` rồi `docker run --rm --shm-size=1g support-creatives:test` xanh, **kể cả** bài test mở
   Camoucat headless trong container.
3. Ở `D:\support-creatives`: `docker compose up -d --build` xong thì trong 60 giây `curl http://localhost:8000/healthz`
   trả `200` với `"status": "ok"`, và `docker compose ps` báo `healthy`.
4. Mở http://localhost:8000/ thấy khung giao diện đúng token của demo: sidebar 220px, màu nhấn `#2563EB`, font
   Be Vietnam Pro hiển thị đúng dấu tiếng Việt. Tab Network của trình duyệt không có request nào ra ngoài localhost.
5. http://localhost:8000/_ui hiện đủ các thành phần dùng chung đã liệt kê ở mục "Khung giao diện".
6. Dữ liệu còn nguyên sau `docker compose down` rồi `up` lại (file DB nằm trong volume `sc-data`).
7. Container chạy bằng user `app` (không phải root); trình duyệt có sẵn trong image; `.env` không nằm trong image.
8. Thiếu `SC_SECRET_KEY` hoặc `SC_ENCRYPTION_KEY` (hoặc còn giá trị mẫu) thì container dừng với thông báo nêu đúng
   tên biến.

## Open Questions

Không còn. Đã chốt ngày 2026-12-24: repo GitHub `Henry-comnexgroup/support-creatives` (D9), logo chữ "SC" (D10).
