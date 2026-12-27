"""Check that the database schema matches the version required by the code."""

from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Connection

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


class SchemaVersionError(RuntimeError):
    """The database schema is missing or differs from the version required by the code."""


def alembic_config() -> Config:
    return Config(str(ALEMBIC_INI))


def ensure_schema_is_current(connection: Connection) -> None:
    """Stop the start-up with a clear message instead of failing on the first query."""
    required = ScriptDirectory.from_config(alembic_config()).get_current_head()
    current = MigrationContext.configure(connection).get_current_revision()
    if current != required:
        raise SchemaVersionError(
            f"Database schema version is {current}, required version is {required}. Run: alembic upgrade head"
        )
