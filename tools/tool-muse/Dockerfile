# syntax=docker/dockerfile:1
# tool-muse (SPEC-tool-muse.md): bộ chạy TOOL-MUSE rút gọn. Google Chrome thật, cửa sổ trên màn hình ảo Xvfb.
# Chạy thành service "tool-muse" của compose.yaml; chỉ app gọi qua http://tool-muse:8766, không mở cổng ra máy.
FROM python:3.12-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    PATH=/app/.venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    HOME=/home/app \
    TOOL_MUSE_DATA_DIR=/data \
    TOOL_MUSE_HOST=0.0.0.0 \
    TOOL_MUSE_PORT=8766

# xvfb + xauth: màn hình ảo; libatomic1: node của Playwright cần (thử ngày 2026-12-25); curl + gnupg: cài Google Chrome.
RUN apt-get update \
    && apt-get install -y --no-install-recommends xvfb xauth libatomic1 fonts-liberation curl gnupg ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# Google Chrome bản ổn định cho Linux, kèm thư viện hệ thống nó cần (bản đã thử: Chrome 159).
RUN playwright install --with-deps chrome && rm -rf /var/lib/apt/lists/*

# Chrome cần thư mục nhà ghi được (crashpad). Bước cài Chrome ở trên chạy bằng root với HOME=/home/app nên tạo thư mục
# đó trước: trả quyền lại cho app (thử ngày 2026-12-25: thiếu bước này thì Chrome thoát với "crashpad --database is required").
RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --no-create-home --home-dir /home/app app \
    && mkdir -p /home/app /data \
    && chown -R app:app /home/app /data
COPY --chown=app:app tool_muse ./tool_muse
USER app
VOLUME /data
EXPOSE 8766

# compose phải đặt init: true. Không có tiến trình init thì xvfb-run treo khi là tiến trình số 1 (thử ngày 2026-12-25).
CMD ["xvfb-run", "-a", "-s", "-screen 0 1366x900x24", "python", "-m", "tool_muse", "serve"]
