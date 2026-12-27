"""Tests of planning and of the automation cycle on a prepared state of the garden."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    CareTask,
    CommandStatus,
    MemberRole,
    Notification,
    NotificationType,
    SensorType,
    TaskStatus,
    TaskType,
    UnitSystem,
    WateringAnomaly,
    WateringCommand,
    WateringTrigger,
    WaterSource,
)
from app.schemas.admin import CycleResult
from app.schemas.irrigation import BedDecision
from app.services.automation import AutomationService
from app.services.irrigation import IrrigationService
from app.services.notifications import render_message
from tests.builders import GardenBuilder

NOW = datetime(2026, 6, 15, 9, 0, tzinfo=UTC)


@pytest.fixture
def session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    with session_factory() as new_session:
        yield new_session


@pytest.fixture
def builder(session: Session) -> GardenBuilder:
    return GardenBuilder(session, NOW)


def run_cycle(session: Session, now: datetime = NOW) -> CycleResult:
    return AutomationService(session, now).run_cycle()


def notifications(session: Session, kind: NotificationType) -> list[Notification]:
    return list(session.scalars(select(Notification).where(Notification.type == kind)))


def tasks(session: Session, kind: TaskType) -> list[CareTask]:
    return list(session.scalars(select(CareTask).where(CareTask.type == kind)))


# ------------------------------------------------------------------ plan
def test_plan_waters_only_dry_beds(session: Session, builder: GardenBuilder) -> None:
    dry, wet = builder.add_bed("Dry", area_m2=0.1), builder.add_bed("Wet")
    no_crop, silent = builder.add_bed("No crop", crop=None), builder.add_bed("Silent")
    old = builder.add_bed("Old data")
    for bed, value in ((dry, 55), (wet, 70), (no_crop, 10)):
        builder.moisture(bed, [value] * 6)
    builder.moisture(old, [50] * 6, last=NOW - timedelta(hours=5))
    plan = IrrigationService(session).build_plan(builder.garden, NOW)
    decisions = {item.state.bed.id: item.decision for item in plan.beds}
    assert decisions == {
        dry.id: BedDecision.WATER,
        wet.id: BedDecision.IN_RANGE,
        no_crop.id: BedDecision.NO_TARGET,
        silent.id: BedDecision.NO_DATA,
        old.id: BedDecision.STALE_DATA,
    }
    # Tomato: (80 % - 55 %) * 0.3 m * 0.1 m2 * 1000 = 7.5 L
    assert plan.beds[0].allocated_l == pytest.approx(7.5)
    assert plan.beds[0].pulses.count == 15  # loam takes 0.5 L at once on 0.1 m2


def test_tank_is_shared_by_priority(session: Session, builder: GardenBuilder) -> None:
    tomato, herbs = builder.add_bed("Tomato", crop="tomato"), builder.add_bed("Herbs", crop="herbs")
    builder.moisture(tomato, [60] * 6)  # deficit 20 %, priority 3
    builder.moisture(herbs, [45] * 6)  # deficit 20 %, priority 1
    builder.readings(builder.add_sensor(SensorType.WATER_LEVEL), [30, 30, 30])
    plan = IrrigationService(session).build_plan(builder.garden, NOW)
    assert plan.available_l == 20  # 30 L in the tank without the reserve of 10 L
    assert [item.allocated_l for item in plan.beds] == [15, 5]


def test_sensor_outlier_does_not_start_watering(session: Session, builder: GardenBuilder) -> None:
    bed = builder.add_bed("Bed")
    builder.moisture(bed, [70, 70, 70, 5, 70, 70])
    assert IrrigationService(session).build_plan(builder.garden, NOW).beds[0].decision == BedDecision.IN_RANGE


# ------------------------------------------------------------------ cycle: watering
def test_cycle_creates_commands_once(session: Session, builder: GardenBuilder) -> None:
    builder.moisture(builder.add_bed("Bed"), [55] * 6)
    result = run_cycle(session)
    assert (result.gardens, result.failed_gardens, result.commands_created) == (1, 0, 1)
    command = session.scalars(select(WateringCommand)).one()
    assert command.trigger == WateringTrigger.AUTO and command.created_by_id is None
    assert command.volume_l == 50  # 75 L are needed, one watering is limited by 50 L
    assert command.pulse_count * command.pulse_s == pytest.approx(50 / 1.5 * 60, rel=0.01)
    assert run_cycle(session).commands_created == 0  # the previous command is still open


def test_disabled_automation_asks_people(session: Session, builder: GardenBuilder) -> None:
    builder.garden.auto_watering = False
    caretaker = builder.add_member("care@example.com", MemberRole.CARETAKER, locale="en")
    bed = builder.add_bed("Bed")
    builder.moisture(bed, [55] * 6)
    result = run_cycle(session)
    assert (result.commands_created, result.tasks_created) == (0, 1)
    task = tasks(session, TaskType.INSPECT_BED)[0]
    assert (task.assignee_id, task.bed_id, task.title) == (caretaker.id, bed.id, "Inspect the bed 'Bed'")
    assert len(notifications(session, NotificationType.DRY_SOIL)) == 2  # the owner and the caretaker
    assert run_cycle(session, NOW + timedelta(minutes=5)).tasks_created == 0


def test_forecast_creates_task_in_advance(session: Session, builder: GardenBuilder) -> None:
    builder.garden.auto_watering = False
    bed = builder.add_bed("Bed")
    builder.moisture(bed, [75 - hour for hour in range(11)])  # 1 % per hour, the lower limit is 60 %
    run_cycle(session)
    task = tasks(session, TaskType.INSPECT_BED)[0]
    assert task.due_at - NOW == pytest.approx(timedelta(hours=5), abs=timedelta(minutes=1))


def test_old_command_expires(session: Session, builder: GardenBuilder) -> None:
    builder.moisture(builder.add_bed("Bed"), [55] * 6)
    run_cycle(session)
    command = session.scalars(select(WateringCommand)).one()
    command.created_at = NOW - timedelta(hours=7)
    session.commit()
    assert run_cycle(session).commands_expired == 1
    assert (command.status, command.reject_reason) == (CommandStatus.REJECTED, "expired")


# ------------------------------------------------------------------ cycle: check of the result
@pytest.mark.parametrize(
    ("moisture_after", "level_after", "expected"),
    [
        (70, 80, None),
        (55, 80, WateringAnomaly.LEAK),
        (55, 100, WateringAnomaly.CLOGGED_LINE),
        (70, 100, WateringAnomaly.SENSOR_FAULT),
    ],
)
def test_watering_result_is_checked(
    session: Session,
    builder: GardenBuilder,
    moisture_after: float,
    level_after: float,
    expected: WateringAnomaly | None,
) -> None:
    bed, level = builder.add_bed("Bed", crop="lettuce"), builder.add_sensor(SensorType.WATER_LEVEL)
    started_at = NOW - timedelta(hours=2)
    event = builder.watering(bed, volume_l=20, started_at=started_at)
    quarter = timedelta(minutes=15)
    for values, last in (
        (([55] * 3, [100] * 3), started_at - quarter),
        (([moisture_after] * 5, [level_after] * 5), NOW),
    ):
        builder.moisture(bed, values[0], last, quarter)
        builder.readings(level, values[1], last, quarter)
    result = run_cycle(session)
    assert result.waterings_checked == 1
    assert event.anomaly == expected and event.checked_at == NOW
    assert len(notifications(session, NotificationType.WATERING_ANOMALY)) == (0 if expected is None else 1)


def test_leak_suspends_watering_until_inspection(session: Session, builder: GardenBuilder) -> None:
    bed = builder.add_bed("Bed")
    builder.watering(bed, volume_l=20, started_at=NOW - timedelta(hours=4))
    builder.moisture(bed, [55] * 9)
    builder.readings(builder.add_sensor(SensorType.WATER_LEVEL), [120] * 5 + [100] * 4)
    result = run_cycle(session)
    assert (result.anomalies_found, result.commands_created) == (1, 0)
    plan = IrrigationService(session).build_plan(builder.garden, NOW)
    assert plan.beds[0].decision == BedDecision.SUSPENDED
    tasks(session, TaskType.INSPECT_BED)[0].status = TaskStatus.DONE
    session.commit()
    assert run_cycle(session).commands_created == 1


# ------------------------------------------------------------------ cycle: people and devices
def test_low_tank_notification_is_localized(session: Session, builder: GardenBuilder) -> None:
    guest = builder.add_member(
        "care@example.com", MemberRole.CARETAKER, locale="en", unit_system=UnitSystem.IMPERIAL
    )
    builder.readings(builder.add_sensor(SensorType.WATER_LEVEL), [7.5, 7.5, 7.5])
    run_cycle(session)
    texts = {
        item.user_id: render_message(item, session.get(type(guest), item.user_id))
        for item in notifications(session, NotificationType.LOW_TANK)
    }
    assert texts[builder.owner.id] == ("Город «Dacha»: у баку залишилося 7,5 л, резерв 10 л. Поповніть бак.")
    assert "1.98 gal left in the tank" in texts[guest.id]
    assert tasks(session, TaskType.REFILL_TANK)[0].assignee_id == guest.id


def test_overdue_task_is_escalated_to_owner(session: Session, builder: GardenBuilder) -> None:
    caretaker = builder.add_member("care@example.com", MemberRole.CARETAKER)
    task = CareTask(
        garden_id=builder.garden.id,
        assignee_id=caretaker.id,
        type=TaskType.OTHER,
        title="Weeding",
        due_at=NOW + timedelta(hours=1),
    )
    session.add(task)
    session.commit()
    run_cycle(session)
    assert [item.user_id for item in notifications(session, NotificationType.TASK_REMINDER)] == [caretaker.id]
    later = NOW + timedelta(hours=14)
    builder.device.last_seen_at = later
    assert run_cycle(session, later).tasks_escalated == 1
    overdue = notifications(session, NotificationType.TASK_OVERDUE)
    assert {item.user_id for item in overdue} == {caretaker.id, builder.owner.id}
    assert run_cycle(session, later).tasks_escalated == 0
    task.status = TaskStatus.DONE
    session.commit()
    assert run_cycle(session, later + timedelta(hours=2)).notifications_sent == 2  # only the offline device


def test_offline_device_and_silent_sensor(session: Session, builder: GardenBuilder) -> None:
    builder.moisture(builder.add_bed("Bed"), [70] * 6, last=NOW - timedelta(hours=4))
    builder.device.last_seen_at = NOW - timedelta(hours=4)
    session.commit()
    run_cycle(session)
    assert len(notifications(session, NotificationType.DEVICE_OFFLINE)) == 1
    assert len(notifications(session, NotificationType.STALE_DATA)) == 1
    assert len(tasks(session, TaskType.CHECK_SENSOR)) == 1


def test_lack_of_light_is_reported(session: Session, builder: GardenBuilder) -> None:
    builder.moisture(builder.add_bed("Bed"), [70] * 6)
    light = builder.add_sensor(SensorType.LIGHT)
    builder.readings(light, [12_000 if hour % 24 in (10, 11, 12) else 500 for hour in range(40)], NOW)
    run_cycle(session)
    assert notifications(session, NotificationType.LOW_LIGHT)[0].data["required"] == 8


def test_failure_in_one_garden_does_not_stop_others(
    session: Session, builder: GardenBuilder, monkeypatch: pytest.MonkeyPatch
) -> None:
    builder.garden.water_source = WaterSource.TAP
    builder.moisture(builder.add_bed("Bed"), [55] * 6)
    broken_id = builder.garden.id
    original = AutomationService._process_garden
    session.add(type(builder.garden)(name="Second"))
    session.commit()

    def process(self: AutomationService, garden) -> None:
        original(self, garden)
        if garden.id == broken_id:
            raise RuntimeError("test failure")

    monkeypatch.setattr(AutomationService, "_process_garden", process)
    result = run_cycle(session)
    assert (result.gardens, result.failed_gardens, result.commands_created) == (2, 1, 0)
    assert session.scalars(select(WateringCommand)).all() == []
