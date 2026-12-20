"""Backups of the database made with the standard PostgreSQL tools."""

import logging
import os
import re
import shutil
import subprocess
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import BackupError, BackupUnavailableError, NotFoundError
from app.core.maintenance import maintenance_lock
from app.core.migrations import alembic_config
from app.core.timeutils import utc_now
from app.models import User
from app.repositories import RefreshTokenRepository, UserRepository
from app.schemas.admin import BackupRead
from app.services.base import BaseService
from app.services.system_settings import SystemSettingsService

logger = logging.getLogger("bedwise.backups")

NAME_FORMAT = "bedwise-%Y%m%d-%H%M%S-%f.dump"
# Only names created by the server are accepted, so a request cannot reach other files.
NAME_PATTERN = re.compile(r"bedwise-\d{8}-\d{6}-\d{6}\.dump")
TOOL_TIMEOUT_S = 600
# Restoring fails instead of waiting forever for a table that is in use.
LOCK_TIMEOUT_MS = 15_000


class BackupService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.directory = get_settings().data_dir / "backups"

    @property
    def engine(self) -> Engine:
        return self.session.get_bind()

    # ------------------------------------------------------------ files
    def list_backups(self) -> list[BackupRead]:
        """Backup files, newest first."""
        if not self.directory.is_dir():
            return []
        names = sorted((item.name for item in self.directory.iterdir()), reverse=True)
        return [_backup_read(self.directory / name) for name in names if NAME_PATTERN.fullmatch(name)]

    def path_of(self, name: str) -> Path:
        path = self.directory / name
        if not NAME_PATTERN.fullmatch(name) or not path.is_file():
            raise NotFoundError("backup")
        return path

    def delete_backup(self, actor: User, name: str) -> None:
        self.path_of(name).unlink()
        self.audit(actor, "backup.delete", "backup", name)
        self.commit()

    # ------------------------------------------------------------ operations
    def create_backup(self, actor: User | None) -> BackupRead:
        with maintenance_lock(self.engine):
            backup = self._dump()
        self.audit(actor, "backup.create", "backup", backup.name, size_bytes=backup.size_bytes)
        self.commit()
        self._delete_old_backups()
        return backup

    def create_scheduled_backup(self, now: datetime) -> BackupRead | None:
        """Make a backup if the interval since the previous one has passed."""
        interval_h = SystemSettingsService(self.session).current().backup_interval_h
        if interval_h == 0 or not self.is_available():
            return None
        backups = self.list_backups()
        if backups and now - backups[0].created_at < timedelta(hours=interval_h):
            return None
        return self.create_backup(None)

    def restore_backup(self, actor: User, name: str) -> None:
        """Replace the database with the backup.

        The current state is saved to a new backup first, so a wrong choice can be undone.
        pg_restore works in one transaction: after a failure the data stay as they were.
        """
        path = self.path_of(name)
        actor_id, actor_email = actor.id, actor.email
        # An open transaction of this request would block dropping of the tables.
        self.session.rollback()
        with maintenance_lock(self.engine):
            safety_copy = self._dump()
            self._run_tool(
                "pg_restore", "--clean", "--if-exists", "--no-owner", "--single-transaction", str(path)
            )
            # The backup may be older than the current version of the database schema.
            configuration = alembic_config()
            with self.engine.begin() as connection:
                configuration.attributes["connection"] = connection
                command.upgrade(configuration, "head")
            # Pooled connections remember the structure of the dropped tables.
            self.engine.dispose()
            self._finish_restoring(actor_id, actor_email, name, safety_copy.name)

    def _finish_restoring(self, actor_id: int, actor_email: str, name: str, safety_copy: str) -> None:
        """End all sessions: the backup could bring back tokens that were revoked after it was made."""
        self.session.expire_all()
        RefreshTokenRepository(self.session).revoke_all(utc_now())
        # The administrator may be absent from an old backup.
        actor = UserRepository(self.session).find_one(id=actor_id, email=actor_email)
        self.audit(actor, "backup.restore", "backup", name, previous_state=safety_copy)
        self.commit()

    # ------------------------------------------------------------ PostgreSQL tools
    def is_available(self) -> bool:
        return self.engine.dialect.name == "postgresql" and shutil.which("pg_dump") is not None

    def _dump(self) -> BackupRead:
        self.directory.mkdir(parents=True, exist_ok=True)
        # The system clock may be coarse, so two backups in a row could get the same name.
        while (path := self.directory / utc_now().strftime(NAME_FORMAT)).exists():
            time.sleep(0.01)
        # An interrupted dump never looks like a finished backup: the file gets its name at the end.
        draft = path.with_suffix(".part")
        # The dump contains personal data, so other accounts of the computer must not read it.
        draft.touch(mode=0o600)
        try:
            self._run_tool("pg_dump", "--format=custom", "--no-owner", f"--file={draft}")
            draft.rename(path)
        finally:
            draft.unlink(missing_ok=True)
        return _backup_read(path)

    def _run_tool(self, tool: str, *arguments: str) -> None:
        """Run the program; the password goes through the environment, not through the command line."""
        if not self.is_available():
            raise BackupUnavailableError()
        url = self.engine.url
        environment = {
            **os.environ,
            "PGHOST": url.host or "localhost",
            "PGPORT": str(url.port or 5432),
            "PGUSER": url.username or "",
            "PGPASSWORD": url.password or "",
            "PGOPTIONS": f"-c lock_timeout={LOCK_TIMEOUT_MS}",
        }
        try:
            subprocess.run(
                [tool, f"--dbname={url.database}", *arguments],
                env=environment,
                check=True,
                capture_output=True,
                text=True,
                timeout=TOOL_TIMEOUT_S,
            )
        except subprocess.CalledProcessError as error:
            logger.error("%s failed: %s", tool, error.stderr.strip())
            raise BackupError() from error
        except (OSError, subprocess.TimeoutExpired) as error:
            logger.error("%s did not finish: %s", tool, type(error).__name__)
            raise BackupError() from error

    def _delete_old_backups(self) -> None:
        keep = SystemSettingsService(self.session).current().backup_keep_count
        for backup in self.list_backups()[keep:]:
            (self.directory / backup.name).unlink(missing_ok=True)


def _backup_read(path: Path) -> BackupRead:
    created_at = datetime.strptime(path.name, NAME_FORMAT).replace(tzinfo=UTC)
    return BackupRead(name=path.name, size_bytes=path.stat().st_size, created_at=created_at)
