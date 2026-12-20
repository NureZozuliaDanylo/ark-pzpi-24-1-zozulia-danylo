"""Declarative base, shared column types and enumerations of the domain."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import BigInteger, DateTime, Enum, Integer, MetaData, TypeDecorator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from app.core.timeutils import to_utc, utc_now

# Constraints get predictable names, so migrations can change or drop them later.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ix": "ix_%(table_name)s_%(column_0_name)s",
}


class Base(DeclarativeBase):
    """Base class of all ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class UTCDateTime(TypeDecorator[datetime]):
    """Timezone-aware datetime that is always stored and returned in UTC.

    PostgreSQL keeps the offset in TIMESTAMPTZ, while SQLite (used in tests)
    returns naive values, so the value is normalized in both directions.
    """

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect) -> datetime | None:
        return to_utc(value) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect) -> datetime | None:
        return to_utc(value) if value is not None else None


# BIGINT primary key in PostgreSQL; SQLite autoincrements only INTEGER keys.
BigIntId = BigInteger().with_variant(Integer, "sqlite")


def enum_column(enum_cls: type[StrEnum]) -> Enum:
    """Store an enumeration as VARCHAR with a CHECK constraint (portable across DBMS)."""
    return Enum(
        enum_cls,
        native_enum=False,
        create_constraint=True,
        length=20,
        values_callable=lambda members: [member.value for member in members],
        validate_strings=True,
    )


class CreatedAtMixin:
    """Adds the creation timestamp column."""

    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, nullable=False)


class UserRole(StrEnum):
    ADMIN = "admin"
    USER = "user"


class MemberRole(StrEnum):
    """Role of a user inside one garden; the order defines the access level."""

    VIEWER = "viewer"
    CARETAKER = "caretaker"
    OWNER = "owner"


class UnitSystem(StrEnum):
    METRIC = "metric"
    IMPERIAL = "imperial"


class WaterSource(StrEnum):
    TANK = "tank"
    TAP = "tap"


class SoilType(StrEnum):
    SAND = "sand"
    LOAM = "loam"
    CLAY = "clay"


class DeviceStatus(StrEnum):
    ACTIVE = "active"
    BLOCKED = "blocked"


class SensorType(StrEnum):
    SOIL_MOISTURE = "soil_moisture"
    LIGHT = "light"
    WATER_LEVEL = "water_level"


class WateringTrigger(StrEnum):
    AUTO = "auto"
    MANUAL = "manual"
    LOCAL = "local"  # decided by the device itself in autonomous mode


class CommandStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    DONE = "done"
    REJECTED = "rejected"


class WateringAnomaly(StrEnum):
    """Problem found by the check of the watering result."""

    LEAK = "leak"
    CLOGGED_LINE = "clogged_line"
    SENSOR_FAULT = "sensor_fault"


class NotificationType(StrEnum):
    DRY_SOIL = "dry_soil"
    LOW_TANK = "low_tank"
    LOW_LIGHT = "low_light"
    STALE_DATA = "stale_data"
    DEVICE_OFFLINE = "device_offline"
    WATERING_ANOMALY = "watering_anomaly"
    TASK_REMINDER = "task_reminder"
    TASK_OVERDUE = "task_overdue"


class TaskType(StrEnum):
    INSPECT_BED = "inspect_bed"
    REFILL_TANK = "refill_tank"
    CHECK_SENSOR = "check_sensor"
    OTHER = "other"


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"
    CANCELLED = "cancelled"
