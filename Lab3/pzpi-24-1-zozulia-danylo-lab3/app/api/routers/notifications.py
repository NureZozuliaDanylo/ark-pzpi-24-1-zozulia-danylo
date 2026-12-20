"""Notifications of the current user and regional settings."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, NotificationServiceDep
from app.core.i18n import LOCALES, LocaleInfo
from app.schemas.irrigation import LocaleRead, NotificationRead

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=list[NotificationRead])
def list_notifications(
    user: CurrentUser,
    service: NotificationServiceDep,
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[NotificationRead]:
    """Messages in the language, time zone and units of the user, newest first."""
    return service.list_notifications(user, unread_only=unread_only, limit=limit, offset=offset)


@router.post("/notifications/{notification_id}/read", response_model=NotificationRead)
def mark_notification_read(
    notification_id: int, user: CurrentUser, service: NotificationServiceDep
) -> NotificationRead:
    return service.mark_read(user, notification_id)


@router.get("/locales", response_model=list[LocaleRead])
def list_locales() -> list[LocaleInfo]:
    """Date formats, the first day of the week and the text direction of supported languages."""
    return list(LOCALES.values())
