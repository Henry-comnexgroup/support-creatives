#!/bin/sh
# Validate settings, apply migrations, then serve on :8000.
# With arguments, run them instead (maintenance commands such as `id -u` or `alembic current`).
set -eu

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

python -m app.config
alembic upgrade head
exec uvicorn --factory app.main:create_app --host 0.0.0.0 --port 8000
