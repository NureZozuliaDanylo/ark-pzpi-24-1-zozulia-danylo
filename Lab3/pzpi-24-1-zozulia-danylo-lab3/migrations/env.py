"""Alembic environment: connects migrations with the application settings and models."""

from logging.config import fileConfig
from typing import Any, Literal

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from app.core.config import get_settings
from app.models import Base
from app.models.base import UTCDateTime

config = context.config


def render_item(type_: str, obj: Any, _autogen_context: Any) -> str | Literal[False]:
    """Write the plain SQL type instead of the project type, so migrations do not depend on app code."""
    if type_ == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime(timezone=True)"
    return False


def run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_item=render_item,
        # ALTER TABLE in batch mode also works in SQLite, which is used in tests.
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    """Print the SQL script without connecting to the database (alembic upgrade head --sql)."""
    context.configure(
        url=get_settings().database_url,
        target_metadata=Base.metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    """Apply migrations through the given connection (tests) or through a new one."""
    connection = config.attributes.get("connection")
    if connection is not None:
        run_migrations(connection)
        return
    if config.config_file_name is not None:
        fileConfig(config.config_file_name, disable_existing_loggers=False)
    engine = create_engine(get_settings().database_url, poolclass=pool.NullPool)
    with engine.connect() as new_connection:
        run_migrations(new_connection)


if context.is_offline_mode():
    run_offline()
else:
    run_online()
