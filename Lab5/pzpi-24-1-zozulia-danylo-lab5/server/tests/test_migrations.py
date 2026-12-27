"""Tests of database migrations and of the schema version check."""

from collections.abc import Iterator

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, create_engine, inspect

from app.core.migrations import SchemaVersionError, alembic_config, ensure_schema_is_current
from app.models import Base


@pytest.fixture
def connection() -> Iterator[Connection]:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    with engine.connect() as new_connection:
        yield new_connection
    engine.dispose()


@pytest.fixture
def config(connection: Connection) -> Config:
    migration_config = alembic_config()
    migration_config.attributes["connection"] = connection
    return migration_config


def test_migrations_build_the_schema_of_the_models(connection: Connection, config: Config) -> None:
    command.upgrade(config, "head")
    differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert differences == []
    ensure_schema_is_current(connection)


def test_migrations_can_be_rolled_back(connection: Connection, config: Config) -> None:
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    assert set(inspect(connection).get_table_names()) <= {"alembic_version"}


def test_empty_database_is_rejected_at_startup(connection: Connection) -> None:
    with pytest.raises(SchemaVersionError, match="alembic upgrade head"):
        ensure_schema_is_current(connection)
