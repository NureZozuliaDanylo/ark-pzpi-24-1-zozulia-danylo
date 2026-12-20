"""Background scheduler: runs automation cycles and makes backups at configured intervals."""

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator

from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ConflictError
from app.core.timeutils import utc_now
from app.services.automation import run_automation_cycle
from app.services.backups import BackupService
from app.services.system_settings import SystemParameters, SystemSettingsService

logger = logging.getLogger("bedwise.scheduler")


def run_tick(session_factory: sessionmaker[Session]) -> int:
    """Do all the work that is due now; returns the pause before the next tick in seconds."""
    interval = SystemParameters().scheduler_interval_s
    # A failure of one part must not stop the other one or the scheduler itself.
    try:
        with session_factory() as session:
            interval = SystemSettingsService(session).current().scheduler_interval_s
            run_automation_cycle(session)
    except ConflictError:
        logger.info("Automation cycle is skipped: a maintenance operation is running")
    except Exception:
        logger.exception("Automation cycle failed")
    try:
        with session_factory() as session:
            BackupService(session).create_scheduled_backup(utc_now())
    except ConflictError:
        logger.info("Scheduled backup is postponed: a maintenance operation is running")
    except Exception:
        logger.exception("Scheduled backup failed")
    return interval


async def _run_forever(session_factory: sessionmaker[Session]) -> None:
    while True:
        # Database work is blocking, so it runs in a thread and does not delay HTTP requests.
        interval = await asyncio.to_thread(run_tick, session_factory)
        await asyncio.sleep(interval)


@contextlib.asynccontextmanager
async def scheduler(session_factory: sessionmaker[Session]) -> AsyncIterator[None]:
    """Keep the scheduler running while the server works."""
    task = asyncio.create_task(_run_forever(session_factory))
    try:
        yield
    finally:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
