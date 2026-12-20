"""Repositories of notifications, the audit log and system settings."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import select

from app.core.timeutils import utc_now
from app.models import AuditRecord, Notification, SystemSetting
from app.repositories.base import Repository


class NotificationRepository(Repository[Notification]):
    model = Notification
    entity_name = "notification"

    def list_for_user(
        self, user_id: int, *, unread_only: bool, limit: int, offset: int
    ) -> Sequence[Notification]:
        """Notifications of the user, newest first."""
        statement = select(Notification).where(Notification.user_id == user_id)
        if unread_only:
            statement = statement.where(Notification.read_at.is_(None))
        return self.list(
            statement,
            order_by=(Notification.created_at.desc(), Notification.id.desc()),
            limit=limit,
            offset=offset,
        )

    def list_all(self, user_id: int) -> Sequence[Notification]:
        """All notifications of the user (used by the personal data export)."""
        statement = select(Notification).where(Notification.user_id == user_id)
        return self.session.scalars(statement.order_by(Notification.id)).all()

    def is_sent(self, user_id: int, dedup_key: str) -> bool:
        return self.find_one(user_id=user_id, dedup_key=dedup_key) is not None


class AuditRepository(Repository[AuditRecord]):
    model = AuditRecord
    entity_name = "audit_record"

    def search(
        self,
        *,
        garden_id: int | None = None,
        actor_id: int | None = None,
        action: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        limit: int,
        offset: int,
    ) -> Sequence[AuditRecord]:
        """Records that match all given filters, newest first; action is a prefix, e.g. 'user.'."""
        statement = select(AuditRecord)
        if garden_id is not None:
            statement = statement.where(AuditRecord.garden_id == garden_id)
        if actor_id is not None:
            statement = statement.where(AuditRecord.actor_id == actor_id)
        if action:
            statement = statement.where(AuditRecord.action.startswith(action, autoescape=True))
        if date_from is not None:
            statement = statement.where(AuditRecord.created_at >= date_from)
        if date_to is not None:
            statement = statement.where(AuditRecord.created_at <= date_to)
        return self.list(statement, order_by=(AuditRecord.id.desc(),), limit=limit, offset=offset)

    def list_all(self, actor_id: int) -> Sequence[AuditRecord]:
        """All actions of the user (used by the personal data export)."""
        statement = select(AuditRecord).where(AuditRecord.actor_id == actor_id)
        return self.session.scalars(statement.order_by(AuditRecord.id)).all()


class SystemSettingRepository(Repository[SystemSetting]):
    model = SystemSetting
    entity_name = "system_setting"

    def list_all(self) -> Sequence[SystemSetting]:
        return self.session.scalars(select(SystemSetting).order_by(SystemSetting.key)).all()

    def save(self, key: str, value: Any, user_id: int) -> None:
        """Insert the value or replace the existing one."""
        setting = SystemSetting(key=key, value=value, updated_by_id=user_id, updated_at=utc_now())
        self.session.merge(setting)
        self.flush()
