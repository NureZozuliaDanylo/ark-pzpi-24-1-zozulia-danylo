"""ORM models of the BedWise database.

Entity overview:
    RefreshToken >── User ──< GardenMember >── Garden ──< Bed >── CropProfile
                                 │        │
                                 ├──< Device ──< Sensor ──< Measurement
                                 │        └──< WateringCommand, WateringEvent
                                 └──< CareTask
    User ──< Notification;  AuditRecord and SystemSetting serve administration
"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.timeutils import utc_now
from app.models.base import (
    Base,
    BigIntId,
    CommandStatus,
    CreatedAtMixin,
    DeviceStatus,
    MemberRole,
    NotificationType,
    SensorType,
    SoilType,
    TaskStatus,
    TaskType,
    UnitSystem,
    UserRole,
    UTCDateTime,
    WateringAnomaly,
    WateringTrigger,
    WaterSource,
    enum_column,
)


class User(CreatedAtMixin, Base):
    """Registered user of the system."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(100))
    full_name: Mapped[str] = mapped_column(String(100))
    role: Mapped[UserRole] = mapped_column(enum_column(UserRole), default=UserRole.USER)
    locale: Mapped[str] = mapped_column(String(5), default="uk")
    unit_system: Mapped[UnitSystem] = mapped_column(enum_column(UnitSystem), default=UnitSystem.METRIC)
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Kyiv")
    is_active: Mapped[bool] = mapped_column(default=True)
    # Moment of the explicit consent to personal data processing (GDPR, Art. 7).
    consent_given_at: Mapped[datetime] = mapped_column(UTCDateTime)

    memberships: Mapped[list["GardenMember"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class RefreshToken(CreatedAtMixin, Base):
    """Long-lived token of one user session, exchanged for a new access token.

    Tokens are rotated: every refresh revokes the presented token and issues a
    new one. Only the SHA-256 hash is stored.
    """

    __tablename__ = "refresh_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    user: Mapped[User] = relationship(back_populates="refresh_tokens")


class Garden(CreatedAtMixin, Base):
    """Garden (plot) with its own water source and time zone."""

    __tablename__ = "gardens"
    __table_args__ = (
        CheckConstraint("tank_capacity_l >= 0", name="ck_gardens_tank_capacity"),
        CheckConstraint("daily_limit_l >= 0", name="ck_gardens_daily_limit"),
        CheckConstraint("reserve_l >= 0", name="ck_gardens_reserve"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    # City-level location only: data minimization for personal data protection.
    city: Mapped[str | None] = mapped_column(String(100))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Kyiv")
    water_source: Mapped[WaterSource] = mapped_column(enum_column(WaterSource), default=WaterSource.TANK)
    tank_capacity_l: Mapped[float] = mapped_column(Float, default=200.0)
    daily_limit_l: Mapped[float] = mapped_column(Float, default=50.0)
    reserve_l: Mapped[float] = mapped_column(Float, default=10.0)
    # Permission for the scheduler to water the beds without a person.
    auto_watering: Mapped[bool] = mapped_column(default=True, server_default=true())

    members: Mapped[list["GardenMember"]] = relationship(
        back_populates="garden", cascade="all, delete-orphan"
    )
    beds: Mapped[list["Bed"]] = relationship(back_populates="garden", cascade="all, delete-orphan")
    devices: Mapped[list["Device"]] = relationship(back_populates="garden", cascade="all, delete-orphan")
    tasks: Mapped[list["CareTask"]] = relationship(back_populates="garden", cascade="all, delete-orphan")


class GardenMember(Base):
    """Association between a user and a garden with the user's role in it (M:N)."""

    __tablename__ = "garden_members"

    garden_id: Mapped[int] = mapped_column(ForeignKey("gardens.id", ondelete="CASCADE"), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    role: Mapped[MemberRole] = mapped_column(enum_column(MemberRole))
    joined_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now)

    garden: Mapped[Garden] = relationship(back_populates="members")
    user: Mapped[User] = relationship(back_populates="memberships")


class CropProfile(Base):
    """Reference data: recommended moisture range and root depth of a crop."""

    __tablename__ = "crop_profiles"
    __table_args__ = (
        CheckConstraint("moisture_min >= 0 AND moisture_max <= 100", name="ck_crop_moisture_bounds"),
        CheckConstraint("moisture_min < moisture_max", name="ck_crop_moisture_order"),
        CheckConstraint("root_depth_m > 0", name="ck_crop_root_depth"),
        CheckConstraint("priority BETWEEN 1 AND 3", name="ck_crop_priority"),
        CheckConstraint("light_hours_min BETWEEN 0 AND 24", name="ck_crop_light_hours"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name_uk: Mapped[str] = mapped_column(String(100))
    name_en: Mapped[str] = mapped_column(String(100))
    moisture_min: Mapped[float] = mapped_column(Float)
    moisture_max: Mapped[float] = mapped_column(Float)
    root_depth_m: Mapped[float] = mapped_column(Float)
    priority: Mapped[int] = mapped_column(Integer, default=2)
    # Hours of bright light per day that the crop needs.
    light_hours_min: Mapped[float] = mapped_column(Float, default=6.0, server_default="6")


class Bed(CreatedAtMixin, Base):
    """Garden bed (watering zone)."""

    __tablename__ = "beds"
    __table_args__ = (
        UniqueConstraint("garden_id", "name", name="uq_beds_garden_name"),
        CheckConstraint("area_m2 > 0", name="ck_beds_area"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    garden_id: Mapped[int] = mapped_column(ForeignKey("gardens.id", ondelete="CASCADE"), index=True)
    crop_profile_id: Mapped[int | None] = mapped_column(ForeignKey("crop_profiles.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(100))
    area_m2: Mapped[float] = mapped_column(Float)
    soil_type: Mapped[SoilType] = mapped_column(enum_column(SoilType), default=SoilType.LOAM)
    # Optional overrides of the crop profile range set by the user.
    moisture_min: Mapped[float | None] = mapped_column(Float)
    moisture_max: Mapped[float | None] = mapped_column(Float)

    garden: Mapped[Garden] = relationship(back_populates="beds")
    crop_profile: Mapped[CropProfile | None] = relationship()


class Device(CreatedAtMixin, Base):
    """IoT controller (ESP32) installed in a garden."""

    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint("pump_flow_lpm > 0", name="ck_devices_pump_flow"),
        CheckConstraint("measure_interval_s >= 60", name="ck_devices_interval"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    garden_id: Mapped[int] = mapped_column(ForeignKey("gardens.id", ondelete="CASCADE"), index=True)
    serial: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    # SHA-256 hash of the device API key; the key itself is never stored.
    api_key_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    firmware_version: Mapped[str | None] = mapped_column(String(20))
    pump_flow_lpm: Mapped[float] = mapped_column(Float, default=1.5)
    measure_interval_s: Mapped[int] = mapped_column(Integer, default=900)
    status: Mapped[DeviceStatus] = mapped_column(enum_column(DeviceStatus), default=DeviceStatus.ACTIVE)
    last_seen_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    garden: Mapped[Garden] = relationship(back_populates="devices")
    sensors: Mapped[list["Sensor"]] = relationship(back_populates="device", cascade="all, delete-orphan")


class Sensor(Base):
    """Sensor connected to a device channel; may be bound to a bed."""

    __tablename__ = "sensors"
    __table_args__ = (UniqueConstraint("device_id", "channel", name="uq_sensors_device_channel"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    bed_id: Mapped[int | None] = mapped_column(ForeignKey("beds.id", ondelete="SET NULL"))
    type: Mapped[SensorType] = mapped_column(enum_column(SensorType))
    channel: Mapped[int] = mapped_column(Integer)
    # Two-point calibration: raw ADC values in dry air and in water.
    calib_dry: Mapped[float | None] = mapped_column(Float)
    calib_wet: Mapped[float | None] = mapped_column(Float)

    device: Mapped[Device] = relationship(back_populates="sensors")


class Measurement(Base):
    """Single sensor reading. The largest table, indexed by sensor and time."""

    __tablename__ = "measurements"
    __table_args__ = (Index("ix_measurements_sensor_time", "sensor_id", "measured_at"),)

    id: Mapped[int] = mapped_column(BigIntId, primary_key=True, autoincrement=True)
    sensor_id: Mapped[int] = mapped_column(ForeignKey("sensors.id", ondelete="CASCADE"))
    measured_at: Mapped[datetime] = mapped_column(UTCDateTime)
    raw_value: Mapped[float] = mapped_column(Float)
    # Normalized value: % of moisture, lux or liters depending on the sensor type.
    value: Mapped[float] = mapped_column(Float)


class WateringCommand(CreatedAtMixin, Base):
    """Watering order created by the server or a user and delivered to a device."""

    __tablename__ = "watering_commands"
    __table_args__ = (CheckConstraint("volume_l > 0", name="ck_commands_volume"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    bed_id: Mapped[int] = mapped_column(ForeignKey("beds.id", ondelete="CASCADE"), index=True)
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"), index=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    volume_l: Mapped[float] = mapped_column(Float)
    trigger: Mapped[WateringTrigger] = mapped_column(enum_column(WateringTrigger))
    status: Mapped[CommandStatus] = mapped_column(enum_column(CommandStatus), default=CommandStatus.PENDING)
    reject_reason: Mapped[str | None] = mapped_column(String(200))
    # Cycle-and-soak plan for the pump: several pulses with pauses.
    pulse_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    pulse_s: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    pause_s: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sent_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class WateringEvent(Base):
    """Fact of watering reported by a device."""

    __tablename__ = "watering_events"
    __table_args__ = (
        CheckConstraint("volume_l >= 0", name="ck_events_volume"),
        CheckConstraint("duration_s >= 0", name="ck_events_duration"),
        Index("ix_watering_events_bed_time", "bed_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    bed_id: Mapped[int] = mapped_column(ForeignKey("beds.id", ondelete="CASCADE"))
    device_id: Mapped[int] = mapped_column(ForeignKey("devices.id", ondelete="CASCADE"))
    command_id: Mapped[int | None] = mapped_column(ForeignKey("watering_commands.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = mapped_column(UTCDateTime)
    duration_s: Mapped[int] = mapped_column(Integer)
    volume_l: Mapped[float] = mapped_column(Float)
    trigger: Mapped[WateringTrigger] = mapped_column(enum_column(WateringTrigger))
    # Result of the automatic check: moisture must rise and the tank level must drop.
    checked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    anomaly: Mapped[WateringAnomaly | None] = mapped_column(enum_column(WateringAnomaly))


class CareTask(CreatedAtMixin, Base):
    """Care task for garden members (inspection, tank refill, sensor check)."""

    __tablename__ = "care_tasks"
    __table_args__ = (Index("ix_care_tasks_garden_status_due", "garden_id", "status", "due_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    garden_id: Mapped[int] = mapped_column(ForeignKey("gardens.id", ondelete="CASCADE"))
    bed_id: Mapped[int | None] = mapped_column(ForeignKey("beds.id", ondelete="SET NULL"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    type: Mapped[TaskType] = mapped_column(enum_column(TaskType))
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime] = mapped_column(UTCDateTime)
    status: Mapped[TaskStatus] = mapped_column(enum_column(TaskStatus), default=TaskStatus.OPEN)
    completed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    comment: Mapped[str | None] = mapped_column(Text)
    # Moment when the overdue task was reported to the garden owners.
    escalated_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    garden: Mapped[Garden] = relationship(back_populates="tasks")


class Notification(CreatedAtMixin, Base):
    """Message to a user. Only parameters are stored; the text is built in the user's language."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
        Index("ix_notifications_user_created", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    garden_id: Mapped[int | None] = mapped_column(ForeignKey("gardens.id", ondelete="CASCADE"))
    type: Mapped[NotificationType] = mapped_column(enum_column(NotificationType))
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # The same event is reported to the user only once.
    dedup_key: Mapped[str] = mapped_column(String(120))
    read_at: Mapped[datetime | None] = mapped_column(UTCDateTime)


class AuditRecord(CreatedAtMixin, Base):
    """Journal of important actions; actor_id is empty for actions of the system itself."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_created_at", "created_at"),
        Index("ix_audit_log_garden_created", "garden_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntId, primary_key=True, autoincrement=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    garden_id: Mapped[int | None] = mapped_column(ForeignKey("gardens.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(50))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class SystemSetting(Base):
    """Value of a system parameter changed by an administrator; defaults are kept in the code."""

    __tablename__ = "system_settings"

    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utc_now, onupdate=utc_now)
    updated_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
