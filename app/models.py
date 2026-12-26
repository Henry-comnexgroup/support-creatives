"""Import every module's models here so Base.metadata, and Alembic autogenerate, see all tables."""

from app.modules.identity import models as identity_models  # noqa: F401
