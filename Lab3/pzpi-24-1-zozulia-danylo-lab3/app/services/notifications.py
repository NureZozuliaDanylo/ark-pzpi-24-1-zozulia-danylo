"""Notifications of users about events in their gardens."""

from collections.abc import Collection
from datetime import date, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.core.i18n import LOCALES, Units, format_date, format_datetime, format_number
from app.core.notification_texts import ANOMALY_TEXTS, NOTIFICATION_TEXTS
from app.core.timeutils import utc_now
from app.integrations.notifier import LogNotificationSender, NotificationSender
from app.models import Garden, MemberRole, Notification, NotificationType, User, WateringAnomaly
from app.repositories import NotificationRepository
from app.schemas.irrigation import NotificationRead
from app.services.base import BaseService

STAFF = (MemberRole.OWNER, MemberRole.CARETAKER)

VOLUME_FIELDS = {"level", "reserve", "volume"}
TIME_FIELDS = {"started", "since", "due"}


class NotificationService(BaseService):
    def __init__(self, session: Session, sender: NotificationSender | None = None) -> None:
        super().__init__(session)
        self.notifications = NotificationRepository(session)
        self.sender = sender or LogNotificationSender()
        self._outbox: list[tuple[User, Notification]] = []

    # ------------------------------------------------------------ API operations
    def list_notifications(
        self, user: User, *, unread_only: bool, limit: int, offset: int
    ) -> list[NotificationRead]:
        items = self.notifications.list_for_user(user.id, unread_only=unread_only, limit=limit, offset=offset)
        return [notification_read(item, user) for item in items]

    def mark_read(self, user: User, notification_id: int) -> NotificationRead:
        notification = self.notifications.find(notification_id)
        if notification is None or notification.user_id != user.id:
            # The same answer for a foreign notification does not reveal that it exists.
            raise NotFoundError("notification")
        if notification.read_at is None:
            notification.read_at = utc_now()
        self.commit()
        return notification_read(notification, user)

    # ------------------------------------------------------------ used by the automation
    def notify_members(
        self,
        garden: Garden,
        notification_type: NotificationType,
        dedup_key: str,
        data: dict[str, Any],
        roles: Collection[MemberRole] = STAFF,
    ) -> int:
        """Notify garden members with the given roles; returns the number of new notifications."""
        users = [member.user for member in garden.members if member.role in roles and member.user.is_active]
        return sum(self.notify(user, garden, notification_type, dedup_key, data) for user in users)

    def notify(
        self,
        user: User,
        garden: Garden,
        notification_type: NotificationType,
        dedup_key: str,
        data: dict[str, Any],
    ) -> bool:
        """Create a notification unless the user has already received it."""
        if self.notifications.is_sent(user.id, dedup_key):
            return False
        notification = Notification(
            user_id=user.id, garden_id=garden.id, type=notification_type, data=data, dedup_key=dedup_key
        )
        self.notifications.add(notification)
        self._outbox.append((user, notification))
        return True

    def deliver(self) -> None:
        """Send created notifications outside; called after the commit of the transaction."""
        for user, notification in self._outbox:
            self.sender.send(user.id, render_message(notification, user))
        self._outbox.clear()

    def discard(self) -> None:
        """Forget notifications of a rolled back transaction."""
        self._outbox.clear()


def render_message(notification: Notification, user: User) -> str:
    """Build the text in the language, time zone and units of the user."""
    locale = user.locale if user.locale in LOCALES else "uk"
    values = {name: _render_value(name, value, locale, user) for name, value in notification.data.items()}
    return NOTIFICATION_TEXTS[notification.type][locale].format(**values)


def _render_value(name: str, value: Any, locale: str, user: User) -> str:
    if name in VOLUME_FIELDS:
        return Units(user.unit_system).format_volume(value, locale)
    if name in TIME_FIELDS:
        return format_datetime(datetime.fromisoformat(value), locale, user.timezone)
    if name == "day":
        return format_date(date.fromisoformat(value), locale)
    if name == "anomaly":
        return ANOMALY_TEXTS[WateringAnomaly(value)][locale]
    return format_number(value, locale) if isinstance(value, float) else str(value)


def notification_read(notification: Notification, user: User) -> NotificationRead:
    return NotificationRead(
        id=notification.id,
        type=notification.type,
        garden_id=notification.garden_id,
        message=render_message(notification, user),
        created_at=notification.created_at,
        read_at=notification.read_at,
    )
