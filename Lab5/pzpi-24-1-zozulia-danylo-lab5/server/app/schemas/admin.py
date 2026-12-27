"""Schemas of the administration functions."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models import DeviceStatus, UserRole
from app.schemas import ReadModel


class UserAdminUpdate(BaseModel):
    role: UserRole | None = None
    is_active: bool | None = Field(default=None, description="false blocks the account")


class DeviceAdminRead(ReadModel):
    id: int
    garden_id: int
    serial: str
    name: str
    firmware_version: str | None
    status: DeviceStatus
    last_seen_at: datetime | None
    online: bool


class DeviceAdminUpdate(BaseModel):
    status: DeviceStatus


class SettingRead(BaseModel):
    key: str
    value: float | int
    default: float | int
    minimum: float | int
    maximum: float | int
    description: str
    updated_at: datetime | None = Field(description="Empty while the default value is used")


class SettingValue(BaseModel):
    value: float | int


class SettingsTransfer(BaseModel):
    """Export file with the values of all system parameters."""

    values: dict[str, Any]


class ImportResult(BaseModel):
    created: int
    updated: int


class CycleResult(BaseModel):
    """Summary of one automation cycle."""

    started_at: datetime
    gardens: int = 0
    commands_created: int = 0
    commands_expired: int = 0
    waterings_checked: int = 0
    anomalies_found: int = 0
    tasks_created: int = 0
    tasks_escalated: int = 0
    notifications_sent: int = 0
    failed_gardens: int = 0


class MonitoringRead(BaseModel):
    app_version: str
    started_at: datetime
    uptime_s: int
    database_version: str
    database_size_mb: float | None
    schema_version: str | None
    users_total: int
    users_blocked: int
    gardens_total: int
    devices_online: int
    devices_offline: int
    devices_blocked: int
    measurements_24h: int
    watering_volume_24h_l: float
    commands_open: int
    tasks_overdue: int
    last_cycle: CycleResult | None


class BackupRead(BaseModel):
    name: str
    size_bytes: int
    created_at: datetime


class CertificateRead(BaseModel):
    subject: str
    issuer: str
    domains: list[str]
    serial_number: str
    valid_from: datetime
    valid_to: datetime
    days_left: int
    self_signed: bool
    fingerprint_sha256: str


class CertificateUpload(BaseModel):
    certificate_pem: str = Field(max_length=50_000, description="Certificate chain, the server one first")
    private_key_pem: str = Field(max_length=20_000, description="Private key without a password")


class SelfSignedRequest(BaseModel):
    domain: str = Field(min_length=1, max_length=253, pattern=r"^[A-Za-z0-9.-]+$", examples=["localhost"])
    valid_days: int = Field(default=365, ge=1, le=825)
