"""Shared FastAPI dependencies: database session, services and authentication."""

from typing import Annotated, Any

from fastapi import Depends, Header
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import ForbiddenError, UnauthorizedError
from app.models import Device, User, UserRole
from app.services.administration import (
    DeviceAdminService,
    JournalService,
    MonitoringService,
    UserAdminService,
)
from app.services.auth import AuthService
from app.services.automation import AutomationService
from app.services.backups import BackupService
from app.services.base import BaseService
from app.services.beds import BedService, CropProfileService
from app.services.certificates import CertificateService
from app.services.devices import DeviceService
from app.services.gardens import GardenService
from app.services.iot import IotService
from app.services.irrigation import IrrigationService
from app.services.notifications import NotificationService
from app.services.statistics import StatisticsService
from app.services.system_settings import SystemSettingsService
from app.services.tasks import TaskService
from app.services.transfer import TransferService
from app.services.users import UserService
from app.services.watering import WateringService

DbSession = Annotated[Session, Depends(get_db)]


def service_dependency[ServiceT: BaseService](service_cls: type[ServiceT]) -> Any:
    """Build a dependency that creates the service with the session of the current request."""

    def provide(db: DbSession) -> ServiceT:
        return service_cls(db)

    provide.__name__ = f"get_{service_cls.__name__}"
    return Depends(provide)


AuthServiceDep = Annotated[AuthService, service_dependency(AuthService)]
UserServiceDep = Annotated[UserService, service_dependency(UserService)]
GardenServiceDep = Annotated[GardenService, service_dependency(GardenService)]
BedServiceDep = Annotated[BedService, service_dependency(BedService)]
CropProfileServiceDep = Annotated[CropProfileService, service_dependency(CropProfileService)]
DeviceServiceDep = Annotated[DeviceService, service_dependency(DeviceService)]
WateringServiceDep = Annotated[WateringService, service_dependency(WateringService)]
TaskServiceDep = Annotated[TaskService, service_dependency(TaskService)]
IotServiceDep = Annotated[IotService, service_dependency(IotService)]
DeviceAdminServiceDep = Annotated[DeviceAdminService, service_dependency(DeviceAdminService)]
JournalServiceDep = Annotated[JournalService, service_dependency(JournalService)]
MonitoringServiceDep = Annotated[MonitoringService, service_dependency(MonitoringService)]
UserAdminServiceDep = Annotated[UserAdminService, service_dependency(UserAdminService)]
AutomationServiceDep = Annotated[AutomationService, service_dependency(AutomationService)]
BackupServiceDep = Annotated[BackupService, service_dependency(BackupService)]
CertificateServiceDep = Annotated[CertificateService, service_dependency(CertificateService)]
IrrigationServiceDep = Annotated[IrrigationService, service_dependency(IrrigationService)]
NotificationServiceDep = Annotated[NotificationService, service_dependency(NotificationService)]
StatisticsServiceDep = Annotated[StatisticsService, service_dependency(StatisticsService)]
SystemSettingsServiceDep = Annotated[SystemSettingsService, service_dependency(SystemSettingsService)]
TransferServiceDep = Annotated[TransferService, service_dependency(TransferService)]

_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    auth: AuthServiceDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """Authenticate the user by the JWT access token from the Authorization header."""
    if credentials is None:
        raise UnauthorizedError()
    return auth.user_from_access_token(credentials.credentials)


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(user: CurrentUser) -> User:
    """Allow the request only for system administrators."""
    if user.role != UserRole.ADMIN:
        raise ForbiddenError()
    return user


AdminUser = Annotated[User, Depends(require_admin)]


def get_current_device(auth: AuthServiceDep, x_device_key: Annotated[str | None, Header()] = None) -> Device:
    """Authenticate an IoT device by the X-Device-Key header."""
    return auth.device_from_key(x_device_key)


CurrentDevice = Annotated[Device, Depends(get_current_device)]
