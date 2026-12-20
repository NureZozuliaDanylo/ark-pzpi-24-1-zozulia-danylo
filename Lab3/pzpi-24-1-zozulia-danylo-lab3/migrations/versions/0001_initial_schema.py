"""Initial schema: 12 tables of the database designed in the previous version of the server.

Revision ID: 0001
Revises: -
Create Date: 2026-12-20 02:23:58.477734
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "crop_profiles",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name_uk", sa.String(length=100), nullable=False),
        sa.Column("name_en", sa.String(length=100), nullable=False),
        sa.Column("moisture_min", sa.Float(), nullable=False),
        sa.Column("moisture_max", sa.Float(), nullable=False),
        sa.Column("root_depth_m", sa.Float(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.CheckConstraint("moisture_min < moisture_max", name="ck_crop_moisture_order"),
        sa.CheckConstraint("moisture_min >= 0 AND moisture_max <= 100", name="ck_crop_moisture_bounds"),
        sa.CheckConstraint("priority BETWEEN 1 AND 3", name="ck_crop_priority"),
        sa.CheckConstraint("root_depth_m > 0", name="ck_crop_root_depth"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crop_profiles")),
        sa.UniqueConstraint("code", name=op.f("uq_crop_profiles_code")),
    )
    op.create_table(
        "gardens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column(
            "water_source",
            sa.Enum("tank", "tap", name="watersource", native_enum=False, create_constraint=True, length=20),
            nullable=False,
        ),
        sa.Column("tank_capacity_l", sa.Float(), nullable=False),
        sa.Column("daily_limit_l", sa.Float(), nullable=False),
        sa.Column("reserve_l", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("daily_limit_l >= 0", name="ck_gardens_daily_limit"),
        sa.CheckConstraint("reserve_l >= 0", name="ck_gardens_reserve"),
        sa.CheckConstraint("tank_capacity_l >= 0", name="ck_gardens_tank_capacity"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gardens")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=100), nullable=False),
        sa.Column(
            "role",
            sa.Enum("admin", "user", name="userrole", native_enum=False, create_constraint=True, length=20),
            nullable=False,
        ),
        sa.Column("locale", sa.String(length=5), nullable=False),
        sa.Column(
            "unit_system",
            sa.Enum(
                "metric", "imperial", name="unitsystem", native_enum=False, create_constraint=True, length=20
            ),
            nullable=False,
        ),
        sa.Column("timezone", sa.String(length=64), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("consent_given_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_users_email"), ["email"], unique=True)

    op.create_table(
        "beds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("garden_id", sa.Integer(), nullable=False),
        sa.Column("crop_profile_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("area_m2", sa.Float(), nullable=False),
        sa.Column(
            "soil_type",
            sa.Enum(
                "sand", "loam", "clay", name="soiltype", native_enum=False, create_constraint=True, length=20
            ),
            nullable=False,
        ),
        sa.Column("moisture_min", sa.Float(), nullable=True),
        sa.Column("moisture_max", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("area_m2 > 0", name="ck_beds_area"),
        sa.ForeignKeyConstraint(
            ["crop_profile_id"],
            ["crop_profiles.id"],
            name=op.f("fk_beds_crop_profile_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_beds_garden_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_beds")),
        sa.UniqueConstraint("garden_id", "name", name="uq_beds_garden_name"),
    )
    with op.batch_alter_table("beds", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_beds_garden_id"), ["garden_id"], unique=False)

    op.create_table(
        "devices",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("garden_id", sa.Integer(), nullable=False),
        sa.Column("serial", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("api_key_hash", sa.String(length=64), nullable=False),
        sa.Column("firmware_version", sa.String(length=20), nullable=True),
        sa.Column("pump_flow_lpm", sa.Float(), nullable=False),
        sa.Column("measure_interval_s", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "active", "blocked", name="devicestatus", native_enum=False, create_constraint=True, length=20
            ),
            nullable=False,
        ),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("measure_interval_s >= 60", name="ck_devices_interval"),
        sa.CheckConstraint("pump_flow_lpm > 0", name="ck_devices_pump_flow"),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_devices_garden_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_devices")),
        sa.UniqueConstraint("serial", name=op.f("uq_devices_serial")),
    )
    with op.batch_alter_table("devices", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_devices_api_key_hash"), ["api_key_hash"], unique=True)
        batch_op.create_index(batch_op.f("ix_devices_garden_id"), ["garden_id"], unique=False)

    op.create_table(
        "garden_members",
        sa.Column("garden_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "viewer",
                "caretaker",
                "owner",
                name="memberrole",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_garden_members_garden_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_garden_members_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("garden_id", "user_id", name=op.f("pk_garden_members")),
    )
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_refresh_tokens_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_refresh_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_tokens_token_hash")),
    )
    with op.batch_alter_table("refresh_tokens", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_refresh_tokens_user_id"), ["user_id"], unique=False)

    op.create_table(
        "care_tasks",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("garden_id", sa.Integer(), nullable=False),
        sa.Column("bed_id", sa.Integer(), nullable=True),
        sa.Column("assignee_id", sa.Integer(), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "inspect_bed",
                "refill_tank",
                "check_sensor",
                "other",
                name="tasktype",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "open",
                "done",
                "cancelled",
                name="taskstatus",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["assignee_id"], ["users.id"], name=op.f("fk_care_tasks_assignee_id"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["bed_id"], ["beds.id"], name=op.f("fk_care_tasks_bed_id"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"], ["users.id"], name=op.f("fk_care_tasks_created_by_id"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_care_tasks_garden_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_care_tasks")),
    )
    with op.batch_alter_table("care_tasks", schema=None) as batch_op:
        batch_op.create_index(
            "ix_care_tasks_garden_status_due", ["garden_id", "status", "due_at"], unique=False
        )

    op.create_table(
        "sensors",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.Integer(), nullable=False),
        sa.Column("bed_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "soil_moisture",
                "light",
                "water_level",
                name="sensortype",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("channel", sa.Integer(), nullable=False),
        sa.Column("calib_dry", sa.Float(), nullable=True),
        sa.Column("calib_wet", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["bed_id"], ["beds.id"], name=op.f("fk_sensors_bed_id"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_sensors_device_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sensors")),
        sa.UniqueConstraint("device_id", "channel", name="uq_sensors_device_channel"),
    )
    with op.batch_alter_table("sensors", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_sensors_device_id"), ["device_id"], unique=False)

    op.create_table(
        "watering_commands",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bed_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.Integer(), nullable=False),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("volume_l", sa.Float(), nullable=False),
        sa.Column(
            "trigger",
            sa.Enum(
                "auto",
                "manual",
                "local",
                name="wateringtrigger",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.Enum(
                "pending",
                "sent",
                "done",
                "rejected",
                name="commandstatus",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("volume_l > 0", name="ck_commands_volume"),
        sa.ForeignKeyConstraint(
            ["bed_id"], ["beds.id"], name=op.f("fk_watering_commands_bed_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_watering_commands_created_by_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_watering_commands_device_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_watering_commands")),
    )
    with op.batch_alter_table("watering_commands", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_watering_commands_bed_id"), ["bed_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_watering_commands_device_id"), ["device_id"], unique=False)

    op.create_table(
        "measurements",
        sa.Column(
            "id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False
        ),
        sa.Column("sensor_id", sa.Integer(), nullable=False),
        sa.Column("measured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_value", sa.Float(), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(
            ["sensor_id"], ["sensors.id"], name=op.f("fk_measurements_sensor_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_measurements")),
    )
    with op.batch_alter_table("measurements", schema=None) as batch_op:
        batch_op.create_index("ix_measurements_sensor_time", ["sensor_id", "measured_at"], unique=False)

    op.create_table(
        "watering_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("bed_id", sa.Integer(), nullable=False),
        sa.Column("device_id", sa.Integer(), nullable=False),
        sa.Column("command_id", sa.Integer(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_s", sa.Integer(), nullable=False),
        sa.Column("volume_l", sa.Float(), nullable=False),
        sa.Column(
            "trigger",
            sa.Enum(
                "auto",
                "manual",
                "local",
                name="wateringtrigger",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.CheckConstraint("duration_s >= 0", name="ck_events_duration"),
        sa.CheckConstraint("volume_l >= 0", name="ck_events_volume"),
        sa.ForeignKeyConstraint(
            ["bed_id"], ["beds.id"], name=op.f("fk_watering_events_bed_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["command_id"],
            ["watering_commands.id"],
            name=op.f("fk_watering_events_command_id"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["device_id"], ["devices.id"], name=op.f("fk_watering_events_device_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_watering_events")),
    )
    with op.batch_alter_table("watering_events", schema=None) as batch_op:
        batch_op.create_index("ix_watering_events_bed_time", ["bed_id", "started_at"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("watering_events", schema=None) as batch_op:
        batch_op.drop_index("ix_watering_events_bed_time")

    op.drop_table("watering_events")
    with op.batch_alter_table("measurements", schema=None) as batch_op:
        batch_op.drop_index("ix_measurements_sensor_time")

    op.drop_table("measurements")
    with op.batch_alter_table("watering_commands", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_watering_commands_device_id"))
        batch_op.drop_index(batch_op.f("ix_watering_commands_bed_id"))

    op.drop_table("watering_commands")
    with op.batch_alter_table("sensors", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_sensors_device_id"))

    op.drop_table("sensors")
    with op.batch_alter_table("care_tasks", schema=None) as batch_op:
        batch_op.drop_index("ix_care_tasks_garden_status_due")

    op.drop_table("care_tasks")
    with op.batch_alter_table("refresh_tokens", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_refresh_tokens_user_id"))

    op.drop_table("refresh_tokens")
    op.drop_table("garden_members")
    with op.batch_alter_table("devices", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_devices_garden_id"))
        batch_op.drop_index(batch_op.f("ix_devices_api_key_hash"))

    op.drop_table("devices")
    with op.batch_alter_table("beds", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_beds_garden_id"))

    op.drop_table("beds")
    with op.batch_alter_table("users", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_users_email"))

    op.drop_table("users")
    op.drop_table("gardens")
    op.drop_table("crop_profiles")
