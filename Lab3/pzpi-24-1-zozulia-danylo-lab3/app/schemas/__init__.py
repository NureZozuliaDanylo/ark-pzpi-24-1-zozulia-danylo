"""Pydantic schemas: validation of request bodies and the shape of responses."""

from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.core.timeutils import is_valid_timezone, to_utc
from app.models import (
    CommandStatus,
    DeviceStatus,
    MemberRole,
    SensorType,
    SoilType,
    TaskStatus,
    TaskType,
    UnitSystem,
    UserRole,
    WateringAnomaly,
    WateringTrigger,
    WaterSource,
)

Name = Annotated[str, Field(min_length=1, max_length=100)]
Percent = Annotated[float, Field(ge=0, le=100)]
Liters = Annotated[float, Field(ge=0, le=100_000)]


def _check_timezone(value: str) -> str:
    """Accept only valid IANA time zone names."""
    if not is_valid_timezone(value):
        raise ValueError("unknown IANA time zone")
    return value


TimeZone = Annotated[str, Field(max_length=64), AfterValidator(_check_timezone)]

# Incoming timestamps are converted to UTC at the API boundary; a value without
# an offset is treated as UTC. Clients convert to local time for display.
UtcDateTime = Annotated[datetime, AfterValidator(to_utc)]


class ReadModel(BaseModel):
    """Base for response schemas built from ORM objects."""

    model_config = ConfigDict(from_attributes=True)


# ---------------------------------------------------------------- users / auth
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Name
    locale: str = Field(default="uk", pattern="^(uk|en)$")
    unit_system: UnitSystem = UnitSystem.METRIC
    timezone: TimeZone = "Europe/Kyiv"
    consent: bool = Field(description="Explicit consent to personal data processing")


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    """Pair of tokens issued on login and on every refresh."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Lifetime of the access token in seconds")


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=200)


class UserRead(ReadModel):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    locale: str
    unit_system: UnitSystem
    timezone: str
    is_active: bool
    consent_given_at: datetime
    created_at: datetime


class UserUpdate(BaseModel):
    full_name: Name | None = None
    locale: str | None = Field(default=None, pattern="^(uk|en)$")
    unit_system: UnitSystem | None = None
    timezone: TimeZone | None = None


# ---------------------------------------------------------------- crop profiles
class CropProfileBase(BaseModel):
    code: str = Field(min_length=1, max_length=40, pattern="^[a-z0-9_]+$")
    name_uk: Name
    name_en: Name
    moisture_min: Percent
    moisture_max: Percent
    root_depth_m: float = Field(gt=0, le=2)
    priority: int = Field(default=2, ge=1, le=3)
    light_hours_min: float = Field(default=6, ge=0, le=24, description="Hours of bright light per day")

    @model_validator(mode="after")
    def check_range(self) -> "CropProfileBase":
        if self.moisture_min >= self.moisture_max:
            raise ValueError("moisture_min must be less than moisture_max")
        return self


class CropProfileCreate(CropProfileBase):
    pass


class CropProfileRead(CropProfileBase, ReadModel):
    id: int


# ---------------------------------------------------------------- gardens
class GardenBase(BaseModel):
    name: Name
    city: str | None = Field(default=None, max_length=100)
    timezone: TimeZone = "Europe/Kyiv"
    water_source: WaterSource = WaterSource.TANK
    tank_capacity_l: Liters = 200.0
    daily_limit_l: Liters = 50.0
    reserve_l: Liters = 10.0
    auto_watering: bool = Field(default=True, description="Allow the scheduler to water the beds")


class GardenCreate(GardenBase):
    pass


class GardenUpdate(BaseModel):
    name: Name | None = None
    city: str | None = Field(default=None, max_length=100)
    timezone: TimeZone | None = None
    water_source: WaterSource | None = None
    tank_capacity_l: Liters | None = None
    daily_limit_l: Liters | None = None
    reserve_l: Liters | None = None
    auto_watering: bool | None = None


class GardenRead(GardenBase, ReadModel):
    id: int
    created_at: datetime


class MemberAdd(BaseModel):
    email: EmailStr
    role: MemberRole = MemberRole.CARETAKER


class MemberUpdate(BaseModel):
    role: MemberRole


class MemberRead(ReadModel):
    user_id: int
    full_name: str
    email: EmailStr
    role: MemberRole
    joined_at: datetime


# ---------------------------------------------------------------- beds
class BedBase(BaseModel):
    name: Name
    area_m2: float = Field(gt=0, le=1000)
    soil_type: SoilType = SoilType.LOAM
    crop_profile_id: int | None = None
    moisture_min: Percent | None = None
    moisture_max: Percent | None = None


class BedCreate(BedBase):
    pass


class BedUpdate(BaseModel):
    name: Name | None = None
    area_m2: float | None = Field(default=None, gt=0, le=1000)
    soil_type: SoilType | None = None
    crop_profile_id: int | None = None
    moisture_min: Percent | None = None
    moisture_max: Percent | None = None


class BedRead(BedBase, ReadModel):
    id: int
    garden_id: int
    created_at: datetime


# ---------------------------------------------------------------- devices / sensors
class DeviceCreate(BaseModel):
    serial: str = Field(min_length=4, max_length=40, pattern="^[A-Za-z0-9-]+$")
    name: Name
    pump_flow_lpm: float = Field(default=1.5, gt=0, le=60)
    measure_interval_s: int = Field(default=900, ge=60, le=86_400)


class DeviceUpdate(BaseModel):
    name: Name | None = None
    pump_flow_lpm: float | None = Field(default=None, gt=0, le=60)
    measure_interval_s: int | None = Field(default=None, ge=60, le=86_400)
    status: DeviceStatus | None = None


class DeviceRead(ReadModel):
    id: int
    garden_id: int
    serial: str
    name: str
    firmware_version: str | None
    pump_flow_lpm: float
    measure_interval_s: int
    status: DeviceStatus
    last_seen_at: datetime | None
    created_at: datetime


class DeviceWithKey(DeviceRead):
    """Returned only once, on creation or key rotation."""

    api_key: str


class SensorBase(BaseModel):
    type: SensorType
    channel: int = Field(ge=0, le=15)
    bed_id: int | None = None
    calib_dry: float | None = None
    calib_wet: float | None = None


class SensorCreate(SensorBase):
    pass


class SensorUpdate(BaseModel):
    bed_id: int | None = None
    calib_dry: float | None = None
    calib_wet: float | None = None


class SensorRead(SensorBase, ReadModel):
    id: int
    device_id: int


class MeasurementRead(ReadModel):
    id: int
    sensor_id: int
    measured_at: datetime
    raw_value: float
    value: float


# ---------------------------------------------------------------- watering
class WateringCommandCreate(BaseModel):
    volume_l: float = Field(gt=0)


class WateringCommandRead(ReadModel):
    id: int
    bed_id: int
    device_id: int
    volume_l: float
    trigger: WateringTrigger
    status: CommandStatus
    pulse_count: int
    pulse_s: int
    pause_s: int
    reject_reason: str | None
    created_at: datetime
    sent_at: datetime | None
    completed_at: datetime | None


class WateringEventRead(ReadModel):
    id: int
    bed_id: int
    device_id: int
    command_id: int | None
    started_at: datetime
    duration_s: int
    volume_l: float
    trigger: WateringTrigger
    checked_at: datetime | None
    anomaly: WateringAnomaly | None


# ---------------------------------------------------------------- care tasks
class TaskCreate(BaseModel):
    type: TaskType
    title: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    due_at: UtcDateTime
    bed_id: int | None = None
    assignee_id: int | None = None


class TaskUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    due_at: UtcDateTime | None = None
    assignee_id: int | None = None
    status: TaskStatus | None = None
    comment: str | None = Field(default=None, max_length=2000)


class TaskRead(ReadModel):
    id: int
    garden_id: int
    bed_id: int | None
    assignee_id: int | None
    created_by_id: int | None
    type: TaskType
    title: str
    description: str | None
    due_at: datetime
    status: TaskStatus
    completed_at: datetime | None
    escalated_at: datetime | None
    comment: str | None
    created_at: datetime


# ---------------------------------------------------------------- IoT protocol
class IotSensorConfig(BaseModel):
    sensor_id: int
    type: SensorType
    channel: int
    bed_id: int | None
    calib_dry: float | None
    calib_wet: float | None
    moisture_min: float | None = None
    moisture_max: float | None = None


class IotConfig(BaseModel):
    """Settings the device downloads on start-up and keeps for autonomous mode."""

    device_id: int
    measure_interval_s: int
    pump_flow_lpm: float
    daily_limit_l: float
    reserve_l: float
    server_time: datetime
    sensors: list[IotSensorConfig]


class IotReading(BaseModel):
    channel: int = Field(ge=0, le=15)
    measured_at: UtcDateTime
    raw_value: float


class IotMeasurementsBatch(BaseModel):
    firmware_version: str | None = Field(default=None, max_length=20)
    readings: list[IotReading] = Field(min_length=1)


class IotBatchResult(BaseModel):
    accepted: int
    skipped: int


class IotCommandAck(BaseModel):
    success: bool
    volume_l: float = Field(default=0, ge=0)
    duration_s: int = Field(default=0, ge=0)
    started_at: UtcDateTime | None = None
    reject_reason: str | None = Field(default=None, max_length=200)


class IotWateringReport(BaseModel):
    """Watering performed by the device itself in autonomous mode."""

    bed_id: int
    started_at: UtcDateTime
    duration_s: int = Field(ge=0)
    volume_l: float = Field(ge=0)
