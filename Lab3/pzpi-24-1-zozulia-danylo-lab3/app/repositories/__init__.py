"""Data access layer: one repository class per model, with entity-specific queries."""

from app.repositories.base import Repository, integrity_error_to_app_error
from app.repositories.devices import DeviceRepository, MeasurementRepository, SensorRepository
from app.repositories.gardens import (
    BedRepository,
    CropProfileRepository,
    GardenMemberRepository,
    GardenRepository,
)
from app.repositories.system import AuditRepository, NotificationRepository, SystemSettingRepository
from app.repositories.users import RefreshTokenRepository, UserRepository
from app.repositories.watering import CareTaskRepository, WateringCommandRepository, WateringEventRepository

__all__ = [
    "AuditRepository",
    "BedRepository",
    "CareTaskRepository",
    "CropProfileRepository",
    "DeviceRepository",
    "GardenMemberRepository",
    "GardenRepository",
    "MeasurementRepository",
    "NotificationRepository",
    "RefreshTokenRepository",
    "Repository",
    "SensorRepository",
    "SystemSettingRepository",
    "UserRepository",
    "WateringCommandRepository",
    "WateringEventRepository",
    "integrity_error_to_app_error",
]
