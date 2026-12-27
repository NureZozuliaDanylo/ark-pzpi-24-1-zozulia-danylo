"""Administration: users, devices, system parameters, the journal, monitoring and automation."""

from collections.abc import Sequence
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response, status

from app.api.deps import (
    AdminUser,
    AutomationServiceDep,
    DeviceAdminServiceDep,
    JournalServiceDep,
    MonitoringServiceDep,
    SystemSettingsServiceDep,
    UserAdminServiceDep,
    require_admin,
)
from app.api.responses import csv_response
from app.models import AuditRecord, DeviceStatus, User, UserRole
from app.schemas import UserRead
from app.schemas.admin import (
    CycleResult,
    DeviceAdminRead,
    DeviceAdminUpdate,
    MonitoringRead,
    SettingRead,
    SettingsTransfer,
    SettingValue,
    UserAdminUpdate,
)
from app.schemas.irrigation import AuditRead

router = APIRouter(prefix="/admin", tags=["administration"], dependencies=[Depends(require_admin)])

Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0)]


# ------------------------------------------------------------------ users
@router.get("/users", response_model=list[UserRead])
def list_users(
    service: UserAdminServiceDep,
    text: Annotated[str | None, Query(max_length=100, description="Part of the name or email")] = None,
    role: UserRole | None = None,
    is_active: bool | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Sequence[User]:
    return service.list_users(text=text, role=role, is_active=is_active, limit=limit, offset=offset)


@router.get("/users/{user_id}", response_model=UserRead)
def read_user(user_id: int, service: UserAdminServiceDep) -> User:
    return service.get_user(user_id)


@router.patch("/users/{user_id}", response_model=UserRead)
def update_user(
    user_id: int, payload: UserAdminUpdate, admin: AdminUser, service: UserAdminServiceDep
) -> User:
    """Change the role, block or unblock the account; blocking ends all sessions of the user."""
    return service.update_user(admin, user_id, payload)


# ------------------------------------------------------------------ devices
@router.get("/devices", response_model=list[DeviceAdminRead])
def list_devices(
    service: DeviceAdminServiceDep,
    device_status: Annotated[DeviceStatus | None, Query(alias="status")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> list[DeviceAdminRead]:
    return service.list_devices(status=device_status, limit=limit, offset=offset)


@router.patch("/devices/{device_id}", response_model=DeviceAdminRead)
def set_device_status(
    device_id: int, payload: DeviceAdminUpdate, admin: AdminUser, service: DeviceAdminServiceDep
) -> DeviceAdminRead:
    """Block a device or allow it to work again."""
    return service.set_status(admin, device_id, payload.status)


# ------------------------------------------------------------------ system parameters
@router.get("/settings", response_model=list[SettingRead])
def list_settings(admin: AdminUser, service: SystemSettingsServiceDep) -> list[SettingRead]:
    """Parameters of the business logic with their defaults, ranges and descriptions."""
    return service.list_settings(admin.locale)


@router.get("/settings/export", response_model=SettingsTransfer)
def export_settings(service: SystemSettingsServiceDep) -> SettingsTransfer:
    return SettingsTransfer(values=service.current().model_dump())


@router.post("/settings/import", response_model=list[SettingRead])
def import_settings(
    payload: SettingsTransfer, admin: AdminUser, service: SystemSettingsServiceDep
) -> list[SettingRead]:
    """Apply parameters from a file; if one value is wrong, none of them is changed."""
    service.change(admin, payload.values)
    return service.list_settings(admin.locale)


@router.put("/settings/{key}", response_model=SettingRead)
def change_setting(
    key: str, payload: SettingValue, admin: AdminUser, service: SystemSettingsServiceDep
) -> SettingRead:
    """Change one parameter; the new value works immediately."""
    service.change(admin, {key: payload.value})
    return next(item for item in service.list_settings(admin.locale) if item.key == key)


@router.delete("/settings/{key}", status_code=status.HTTP_204_NO_CONTENT)
def reset_setting(key: str, admin: AdminUser, service: SystemSettingsServiceDep) -> Response:
    """Return the parameter to its default value."""
    service.reset(admin, key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ journal, monitoring, automation
@router.get("/audit", response_model=list[AuditRead])
def search_journal(
    service: JournalServiceDep,
    actor_id: int | None = None,
    action: Annotated[str | None, Query(max_length=50, description="Beginning of the action name")] = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Sequence[AuditRecord]:
    return service.search(
        actor_id=actor_id, action=action, date_from=date_from, date_to=date_to, limit=limit, offset=offset
    )


@router.get("/audit.csv", response_class=Response)
def export_journal(
    service: JournalServiceDep, date_from: datetime | None = None, date_to: datetime | None = None
) -> Response:
    return csv_response(service.export_csv(date_from, date_to), "audit.csv")


@router.get("/monitoring", response_model=MonitoringRead)
def read_monitoring(request: Request, service: MonitoringServiceDep) -> MonitoringRead:
    """State of the server, the database, devices and the last automation cycle."""
    return service.read(request.app.version)


@router.post("/automation/run", response_model=CycleResult)
def run_automation(admin: AdminUser, service: AutomationServiceDep) -> CycleResult:
    """Run an automation cycle now without waiting for the scheduler."""
    return service.run_on_request(admin)
