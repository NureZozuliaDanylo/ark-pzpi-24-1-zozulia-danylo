"""Mutual exclusion of maintenance operations: the automation cycle, backups and restoring."""

import threading
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, text

from app.core.errors import ConflictError

# Arbitrary number that identifies the lock of this application in PostgreSQL.
ADVISORY_LOCK_ID = 7_214_001

_process_lock = threading.Lock()


@contextmanager
def maintenance_lock(engine: Engine) -> Iterator[None]:
    """Hold the lock for the duration of the operation or raise ConflictError if it is taken.

    The PostgreSQL advisory lock is shared by all server processes. The connection works in the
    autocommit mode, so it keeps no open transaction that would block restoring of the database.
    """
    if not _process_lock.acquire(blocking=False):
        raise ConflictError("maintenance_running")
    try:
        if engine.dialect.name != "postgresql":
            yield
            return
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            parameters = {"id": ADVISORY_LOCK_ID}
            if not connection.scalar(text("SELECT pg_try_advisory_lock(:id)"), parameters):
                raise ConflictError("maintenance_running")
            try:
                yield
            finally:
                connection.execute(text("SELECT pg_advisory_unlock(:id)"), parameters)
    finally:
        _process_lock.release()
