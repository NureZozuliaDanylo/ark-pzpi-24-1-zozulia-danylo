"""Administration of users, devices and the journal; monitoring of the system."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from alembic.runtime.migration import MigrationContext
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.csv_tools import write_csv
from app.core.errors import ConflictError
from app.core.timeutils import to_utc, utc_now
from app.models import (
    AuditRecord,
    CareTask,
    Device,
    DeviceStatus,
    Measurement,
    MemberRole,
    TaskStatus,
    User,
    UserRole,
    WateringCommand,
)
from app.repositories import (
    AuditRepository,
    CareTaskRepository,
    DeviceRepository,
    GardenRepository,
    MeasurementRepository,
    RefreshTokenRepository,
    UserRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.repositories.watering import OPEN_STATUSES
from app.runtime import runtime
from app.schemas.admin import DeviceAdminRead, MonitoringRead, UserAdminUpdate
from app.services.base import BaseService
from app.services.system_settings import SystemSettingsService

MAX_EXPORTED_RECORDS = 10_000
BYTES_IN_MB = 1024 * 1024


class UserAdminService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.users = UserRepository(session)
        self.refresh_tokens = RefreshTokenRepository(session)

    def list_users(
        self, *, text: str | None, role: UserRole | None, is_active: bool | None, limit: int, offset: int
    ) -> Sequence[User]:
        return self.users.search(text=text, role=role, is_active=is_active, limit=limit, offset=offset)

    def get_user(self, user_id: int) -> User:
        return self.users.get(user_id)

    def update_user(self, actor: User, user_id: int, payload: UserAdminUpdate) -> User:
        """Change the role or block the account; at least one active administrator must remain."""
        admins = self.users.lock_admins()
        user = self.users.get(user_id)
        changes = {
            name: value
            for name, value in payload.model_dump(exclude_none=True).items()
            if value != getattr(user, name)
        }
        if not changes:
            return user
        if user.id == actor.id:
            raise ConflictError("own_account")
        loses_admin_rights = changes.get("role") == UserRole.USER or changes.get("is_active") is False
        if loses_admin_rights and [admin.id for admin in admins] == [user.id]:
            raise ConflictError("last_admin")
        self.users.update(user, changes)
        if changes.get("is_active") is False:
            self.refresh_tokens.revoke_all_for_user(user.id, utc_now())
        self.audit(actor, "user.update", "user", user.id, **changes)
        self.commit()
        return user


class DeviceAdminService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.devices = DeviceRepository(session)

    def list_devices(self, *, status: DeviceStatus | None, limit: int, offset: int) -> list[DeviceAdminRead]:
        filters = {"status": status} if status is not None else {}
        return [self._read(device) for device in self.devices.list(limit=limit, offset=offset, **filters)]

    def set_status(self, actor: User, device_id: int, status: DeviceStatus) -> DeviceAdminRead:
        """A blocked device cannot use its key, for example after a theft."""
        device = self.devices.get(device_id)
        self.devices.update(device, {"status": status})
        self.audit(
            actor, "device.status", "device", device.id, garden_id=device.garden_id, status=status.value
        )
        self.commit()
        return self._read(device)

    def _read(self, device: Device) -> DeviceAdminRead:
        limit = timedelta(minutes=SystemSettingsService(self.session).current().device_offline_min)
        online = device.last_seen_at is not None and utc_now() - device.last_seen_at <= limit
        fields = {name: getattr(device, name) for name in DeviceAdminRead.model_fields if name != "online"}
        return DeviceAdminRead(**fields, online=online)


class JournalService(BaseService):
    """Access to the journal of actions."""

    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.records = AuditRepository(session)

    def garden_journal(
        self, user: User, garden_id: int, *, action: str | None, limit: int, offset: int
    ) -> Sequence[AuditRecord]:
        self.access.garden(garden_id, user, MemberRole.CARETAKER)
        return self.records.search(garden_id=garden_id, action=action, limit=limit, offset=offset)

    def search(
        self,
        *,
        actor_id: int | None,
        action: str | None,
        date_from: datetime | None,
        date_to: datetime | None,
        limit: int,
        offset: int,
    ) -> Sequence[AuditRecord]:
        return self.records.search(
            actor_id=actor_id,
            action=action,
            date_from=to_utc(date_from) if date_from else None,
            date_to=to_utc(date_to) if date_to else None,
            limit=limit,
            offset=offset,
        )

    def export_csv(self, date_from: datetime | None, date_to: datetime | None) -> str:
        records = self.search(
            actor_id=None,
            action=None,
            date_from=date_from,
            date_to=date_to,
            limit=MAX_EXPORTED_RECORDS,
            offset=0,
        )
        header = ["id", "created_at_utc", "actor_id", "garden_id", "action", "entity_type", "entity_id"]
        rows = (
            [
                record.id,
                record.created_at.isoformat(),
                record.actor_id,
                record.garden_id,
                record.action,
                record.entity_type,
                record.entity_id,
            ]
            for record in records
        )
        return write_csv(header, rows)


class MonitoringService(BaseService):
    """Summary of the system state for administrators."""

    def read(self, app_version: str) -> MonitoringRead:
        now = utc_now()
        day_ago = now - timedelta(days=1)
        parameters = SystemSettingsService(self.session).current()
        online_since = now - timedelta(minutes=parameters.device_offline_min)
        users, devices = UserRepository(self.session), DeviceRepository(self.session)
        active_devices = devices.count(Device.status == DeviceStatus.ACTIVE)
        online_devices = devices.count(
            Device.status == DeviceStatus.ACTIVE, Device.last_seen_at >= online_since
        )
        return MonitoringRead(
            app_version=app_version,
            started_at=runtime.started_at,
            uptime_s=int((now - runtime.started_at).total_seconds()),
            database_version=self._database_version(),
            database_size_mb=self._database_size_mb(),
            schema_version=MigrationContext.configure(self.session.connection()).get_current_revision(),
            users_total=users.count(),
            users_blocked=users.count(User.is_active.is_(False)),
            gardens_total=GardenRepository(self.session).count(),
            devices_online=online_devices,
            devices_offline=active_devices - online_devices,
            devices_blocked=devices.count(Device.status == DeviceStatus.BLOCKED),
            measurements_24h=MeasurementRepository(self.session).count(Measurement.measured_at >= day_ago),
            watering_volume_24h_l=round(WateringEventRepository(self.session).total_volume(day_ago), 2),
            commands_open=WateringCommandRepository(self.session).count(
                WateringCommand.status.in_(OPEN_STATUSES)
            ),
            tasks_overdue=CareTaskRepository(self.session).count(
                CareTask.status == TaskStatus.OPEN, CareTask.due_at < now
            ),
            last_cycle=runtime.last_cycle,
        )

    @property
    def _is_postgresql(self) -> bool:
        return self.session.get_bind().dialect.name == "postgresql"

    def _database_version(self) -> str:
        if self._is_postgresql:
            return f"PostgreSQL {self.session.scalar(text('SHOW server_version'))}"
        return f"SQLite {self.session.scalar(text('SELECT sqlite_version()'))}"

    def _database_size_mb(self) -> float | None:
        if not self._is_postgresql:
            return None
        size = self.session.scalar(text("SELECT pg_database_size(current_database())"))
        return round(size / BYTES_IN_MB, 1)
