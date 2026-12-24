"""Alembic environment: URL from SC_DATABASE_URL unless the caller sets sqlalchemy.url."""

from logging.config import fileConfig

from alembic import context

import app.models  # noqa: F401 - registers every model on Base.metadata
from app.db import Base, make_engine

config = context.config
if config.config_file_name and config.attributes.get("configure_logging", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    from app.config import get_settings

    return get_settings().database_url


def _configure(**options: object) -> None:
    # Batch mode lets Alembic alter SQLite tables (copy-and-move).
    context.configure(
        target_metadata=target_metadata, render_as_batch=True, compare_type=True, **options
    )


def run_migrations_offline() -> None:
    _configure(url=_database_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = make_engine(_database_url())
    try:
        with engine.connect() as connection:
            _configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
