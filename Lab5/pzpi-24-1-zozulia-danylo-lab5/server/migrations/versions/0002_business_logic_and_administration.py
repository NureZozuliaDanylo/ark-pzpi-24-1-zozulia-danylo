"""Business logic and administration: notifications, journal, system parameters, pulse watering.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-20 02:51:53.966299
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Hours of bright light for the crops that were loaded by the previous version; others need 6 hours.
LIGHT_HOURS = {"tomato": 8, "pepper": 8, "cucumber": 7, "strawberry": 7, "herbs": 5, "lettuce": 4}


def upgrade() -> None:
    op.create_table(
        "audit_log",
        sa.Column(
            "id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), autoincrement=True, nullable=False
        ),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("garden_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column("entity_type", sa.String(length=40), nullable=False),
        sa.Column("entity_id", sa.String(length=60), nullable=True),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_audit_log_actor_id"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_audit_log_garden_id"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_log")),
    )
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.create_index("ix_audit_log_created_at", ["created_at"], unique=False)
        batch_op.create_index("ix_audit_log_garden_created", ["garden_id", "created_at"], unique=False)

    op.create_table(
        "notifications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("garden_id", sa.Integer(), nullable=True),
        sa.Column(
            "type",
            sa.Enum(
                "dry_soil",
                "low_tank",
                "low_light",
                "stale_data",
                "device_offline",
                "watering_anomaly",
                "task_reminder",
                "task_overdue",
                name="notificationtype",
                native_enum=False,
                create_constraint=True,
                length=20,
            ),
            nullable=False,
        ),
        sa.Column("data", sa.JSON(), nullable=False),
        sa.Column("dedup_key", sa.String(length=120), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["garden_id"], ["gardens.id"], name=op.f("fk_notifications_garden_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_notifications_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
        sa.UniqueConstraint("user_id", "dedup_key", name="uq_notifications_user_dedup"),
    )
    with op.batch_alter_table("notifications", schema=None) as batch_op:
        batch_op.create_index("ix_notifications_user_created", ["user_id", "created_at"], unique=False)

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(length=60), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["updated_by_id"],
            ["users.id"],
            name=op.f("fk_system_settings_updated_by_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_system_settings")),
    )
    with op.batch_alter_table("care_tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("escalated_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("crop_profiles", schema=None) as batch_op:
        batch_op.add_column(sa.Column("light_hours_min", sa.Float(), server_default="6", nullable=False))
        batch_op.create_check_constraint("ck_crop_light_hours", "light_hours_min BETWEEN 0 AND 24")
    crop_profiles = sa.table("crop_profiles", sa.column("code"), sa.column("light_hours_min"))
    for code, hours in LIGHT_HOURS.items():
        op.execute(crop_profiles.update().where(crop_profiles.c.code == code).values(light_hours_min=hours))

    with op.batch_alter_table("gardens", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("auto_watering", sa.Boolean(), server_default=sa.text("true"), nullable=False)
        )

    with op.batch_alter_table("watering_commands", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pulse_count", sa.Integer(), server_default="1", nullable=False))
        batch_op.add_column(sa.Column("pulse_s", sa.Integer(), server_default="0", nullable=False))
        batch_op.add_column(sa.Column("pause_s", sa.Integer(), server_default="0", nullable=False))

    with op.batch_alter_table("watering_events", schema=None) as batch_op:
        batch_op.add_column(sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column(
                "anomaly",
                sa.Enum(
                    "leak",
                    "clogged_line",
                    "sensor_fault",
                    name="wateringanomaly",
                    native_enum=False,
                    create_constraint=True,
                    length=20,
                ),
                nullable=True,
            )
        )
    # Waterings of the past are not checked: their readings may be incomplete.
    op.execute("UPDATE watering_events SET checked_at = started_at")


def downgrade() -> None:
    with op.batch_alter_table("watering_events", schema=None) as batch_op:
        batch_op.drop_constraint("wateringanomaly", type_="check")
        batch_op.drop_column("anomaly")
        batch_op.drop_column("checked_at")

    with op.batch_alter_table("watering_commands", schema=None) as batch_op:
        batch_op.drop_column("pause_s")
        batch_op.drop_column("pulse_s")
        batch_op.drop_column("pulse_count")

    with op.batch_alter_table("gardens", schema=None) as batch_op:
        batch_op.drop_column("auto_watering")

    with op.batch_alter_table("crop_profiles", schema=None) as batch_op:
        batch_op.drop_constraint("ck_crop_light_hours", type_="check")
        batch_op.drop_column("light_hours_min")

    with op.batch_alter_table("care_tasks", schema=None) as batch_op:
        batch_op.drop_column("escalated_at")

    op.drop_table("system_settings")
    with op.batch_alter_table("notifications", schema=None) as batch_op:
        batch_op.drop_index("ix_notifications_user_created")

    op.drop_table("notifications")
    with op.batch_alter_table("audit_log", schema=None) as batch_op:
        batch_op.drop_index("ix_audit_log_garden_created")
        batch_op.drop_index("ix_audit_log_created_at")

    op.drop_table("audit_log")
