"""Delivery of notifications outside the system (push service, email)."""

import logging
from typing import Protocol

logger = logging.getLogger("bedwise.notifications")


class NotificationSender(Protocol):
    """Interface of a delivery channel; the business logic does not depend on a certain service."""

    def send(self, user_id: int, message: str) -> None: ...


class LogNotificationSender:
    """Stub of the push service: records only the fact of delivery, without the text."""

    def send(self, user_id: int, message: str) -> None:
        logger.info("Notification for user %s (%s characters)", user_id, len(message))
