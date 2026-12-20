"""Schemas of the business logic: watering plans, forecasts, light, statistics, notifications."""

from datetime import date, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.models import NotificationType, SoilType, TaskType, WaterSource
from app.schemas import (
    GardenRead,
    Liters,
    Name,
    Percent,
    ReadModel,
    TaskRead,
    TimeZone,
    UserRead,
    UtcDateTime,
)


class BedDecision(StrEnum):
    """Decision of the planner about one bed."""

    WATER = "water"
    IN_RANGE = "in_range"
    NO_WATER = "no_water"
    COMMAND_OPEN = "command_open"
    SUSPENDED = "suspended"  # the last watering failed, a person has to inspect the bed
    NO_TARGET = "no_target"
    NO_DEVICE = "no_device"
    NO_DATA = "no_data"
    STALE_DATA = "stale_data"


class BedPlanRead(ReadModel):
    bed_id: int
    bed_name: str
    decision: BedDecision
    moisture: float | None = Field(description="Filtered current moisture, %")
    moisture_min: float | None
    moisture_max: float | None
    need_l: float = Field(description="Water needed to reach the upper limit")
    allocated_l: float = Field(description="Water allocated from the daily budget")
    pump_s: int
    pulse_count: int
    pulse_s: int
    pause_s: int
    dry_at: datetime | None = Field(description="Predicted time of reaching the lower limit")


class GardenPlanRead(ReadModel):
    garden_id: int
    calculated_at: datetime
    tank_level_l: float | None
    used_today_l: float
    available_l: float
    beds: list[BedPlanRead]


class ForecastRead(ReadModel):
    bed_id: int
    moisture: float | None
    moisture_min: float | None
    rate_per_hour: float | None = Field(description="Loss of moisture, % per hour")
    light_factor: float = Field(description="Correction of the rate by the light of the last day")
    r_squared: float | None = Field(description="Quality of the linear approximation, 0..1")
    hours_to_limit: float | None
    dry_at: datetime | None


class DailyLightRead(ReadModel):
    day: date
    sum_lux_h: float
    bright_hours: float
    covered_hours: float


class BedLightRead(BaseModel):
    bed_id: int
    required_hours: float | None
    days: list[DailyLightRead]


StatisticsPeriod = Literal["day", "week", "month", "season"]


class StatisticsRow(BaseModel):
    """Aggregates of one bed for one period; the period starts at local midnight."""

    period_start: date
    bed_id: int
    bed_name: str
    watering_count: int
    volume: float
    volume_per_area: float
    moisture_avg: float | None
    moisture_min: float | None
    moisture_max: float | None


class StatisticsRead(BaseModel):
    garden_id: int
    group_by: StatisticsPeriod
    date_from: date
    date_to: date
    volume_unit: str
    area_unit: str
    total_volume: float
    rows: list[StatisticsRow]


class NotificationRead(BaseModel):
    id: int
    type: NotificationType
    garden_id: int | None
    message: str
    created_at: datetime
    read_at: datetime | None


class AuditRead(ReadModel):
    id: int
    created_at: datetime
    actor_id: int | None = Field(description="Empty for actions of the system")
    garden_id: int | None
    action: str
    entity_type: str
    entity_id: str | None
    details: dict[str, Any]


class LocaleRead(ReadModel):
    code: str
    name: str
    text_direction: str
    date_format: str
    datetime_format: str
    first_weekday: int


# ---------------------------------------------------------------- export and import of a garden
class GardenSettings(ReadModel):
    name: Name
    city: str | None = Field(default=None, max_length=100)
    timezone: TimeZone
    water_source: WaterSource
    tank_capacity_l: Liters
    daily_limit_l: Liters
    reserve_l: Liters
    auto_watering: bool = True


class BedTransfer(ReadModel):
    name: Name
    area_m2: float = Field(gt=0, le=1000)
    soil_type: SoilType
    crop_code: str | None = None
    moisture_min: Percent | None = None
    moisture_max: Percent | None = None


class TaskTransfer(ReadModel):
    type: TaskType
    title: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    due_at: UtcDateTime
    bed: str | None = None


class GardenTransfer(BaseModel):
    """Garden settings, beds and open tasks; devices are not included because their keys are secret."""

    format: Literal["bedwise-garden"] = "bedwise-garden"
    version: Literal[1] = 1
    garden: GardenSettings
    beds: list[BedTransfer] = Field(default_factory=list, max_length=100)
    tasks: list[TaskTransfer] = Field(default_factory=list, max_length=1000)


# ---------------------------------------------------------------- personal data
class PersonalDataExport(BaseModel):
    """All personal data of the user (GDPR right of access / portability)."""

    user: UserRead
    gardens: list[GardenRead]
    tasks_assigned: list[TaskRead]
    notifications: list[NotificationRead]
    actions: list[AuditRead] = Field(description="Journal records about actions of the user")
