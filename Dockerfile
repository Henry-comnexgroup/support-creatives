# syntax=docker/dockerfile:1

# ---------- base: OS libraries Firefox needs, non-root user, uv ----------
FROM python:3.12-slim-bookworm AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    HOME=/home/app \
    PATH=/app/.venv/bin:$PATH

# Runtime libraries for the Camoucat (Firefox) build, plus Mesa for software WebGL.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libasound2 libatk1.0-0 libcairo-gobject2 libcairo2 libdbus-1-3 libdbus-glib-1-2 \
        libfontconfig1 libfreetype6 libgdk-pixbuf-2.0-0 libglib2.0-0 libgtk-3-0 libharfbuzz0b \
        libpango-1.0-0 libpangocairo-1.0-0 libx11-6 libx11-xcb1 libxcb-shm0 libxcb1 libavcodec59 \
        libxcomposite1 libxcursor1 libxdamage1 libxext6 libxfixes3 libxi6 libxrandr2 \
        libxrender1 libxtst6 libpci3 libegl1 libgl1 libgl1-mesa-dri fonts-liberation \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1000 app \
    && useradd --uid 1000 --gid app --create-home --home-dir /home/app app \
    && mkdir -p /app /data \
    && chown app:app /app /data

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/

WORKDIR /app

# ---------- deps: Python packages and the browser baked into the image ----------
FROM base AS deps

USER app
COPY --chown=app:app pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
# Downloads the paired browser build and fpgen's model into ~/.cache/camoucat as user app.
RUN camoucat fetch

# ---------- stream: a virtual screen per browser for SC_BROWSER_DISPLAY=stream (D37) ----------
# Xvfb draws the browser, x11vnc serves it on 127.0.0.1 to the app's own WebSocket. A small layer of
# its own on top of deps (about 20 MB), so adding it does not rebuild the browser and packages below.
FROM deps AS stream

USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends xvfb x11vnc \
    && rm -rf /var/lib/apt/lists/*
USER app

# ---------- test: dev tools + tests, runs the whole suite ----------
FROM stream AS test

RUN uv sync --frozen --no-install-project
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app
COPY --chown=app:app tests ./tests
CMD ["pytest"]

# ---------- runtime: the app served by uvicorn ----------
FROM stream AS runtime

ENV SC_ENV=prod \
    SC_DATABASE_URL=sqlite:////data/app.db \
    SC_DATA_DIR=/data

COPY --chown=app:app alembic.ini ./
COPY --chown=app:app migrations ./migrations
COPY --chown=app:app app ./app
COPY --chmod=755 docker/entrypoint.sh /usr/local/bin/entrypoint.sh

EXPOSE 8000
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
