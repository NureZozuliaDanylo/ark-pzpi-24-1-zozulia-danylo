"""Automation cycle: the work that the system does without a person.

For every garden the cycle
    1. closes commands that devices did not complete in time;
    2. checks the result of finished waterings;
    3. plans watering and creates commands within the water budget;
    4. creates care tasks and notifications;
    5. reminds about tasks and escalates overdue ones.
"""

import logging
from datetime import date, datetime, timedelta
from statistics import median
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.maintenance import maintenance_lock
from app.core.notification_texts import TASK_TITLES
from app.core.timeutils import utc_now
from app.logic.anomalies import classify_watering
from app.logic.dosing import expected_moisture_gain
from app.logic.safety import EXPIRED
from app.models import (
    Bed,
    CareTask,
    CommandStatus,
    DeviceStatus,
    Garden,
    MemberRole,
    NotificationType,
    Sensor,
    TaskType,
    User,
    WateringAnomaly,
    WateringEvent,
)
from app.repositories import (
    BedRepository,
    CareTaskRepository,
    GardenRepository,
    MeasurementRepository,
    SensorRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.runtime import runtime
from app.schemas.admin import CycleResult
from app.schemas.irrigation import BedDecision
from app.services.base import BaseService
from app.services.garden_state import GardenStateReader, root_depth_m
from app.services.irrigation import BedPlan, GardenPlan, IrrigationService, drying_moment
from app.services.notifications import NotificationService
from app.services.system_settings import SystemSettingsService

logger = logging.getLogger("bedwise.automation")

# Readings used to compare the state before and after watering.
COMPARISON_PERIOD = timedelta(hours=3)
COMPARISON_READINGS = 3
# Without data the result of watering is not judged after this time.
CHECK_DEADLINE = timedelta(hours=24)
# The same automatic task is not created again soon after it was closed.
TASK_REPEAT_PERIOD = timedelta(hours=12)
TASK_DUE_PERIOD = timedelta(hours=6)
# A day with large gaps in the data says nothing about the light.
MIN_LIGHT_COVERAGE_H = 20


class AutomationService(BaseService):
    def __init__(self, session: Session, now: datetime | None = None) -> None:
        super().__init__(session)
        self.now = now or utc_now()
        self.parameters = SystemSettingsService(session).current()
        self.gardens = GardenRepository(session)
        self.beds = BedRepository(session)
        self.sensors = SensorRepository(session)
        self.measurements = MeasurementRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)
        self.tasks = CareTaskRepository(session)
        self.irrigation = IrrigationService(session)
        self.notifications = NotificationService(session)
        self.result = CycleResult(started_at=self.now)

    def run_cycle(self) -> CycleResult:
        """Process all gardens; a failure in one garden does not stop the others."""
        for garden_id in [garden.id for garden in self.gardens.list_all()]:
            before = self.result.model_copy()
            try:
                self._process_garden(self.gardens.get(garden_id))
                self.commit()
                self.notifications.deliver()
            except Exception:
                logger.exception("Automation cycle failed for garden %s", garden_id)
                self.session.rollback()
                self.notifications.discard()
                self.result = before
                self.result.failed_gardens += 1
            self.result.gardens += 1
        return self.result

    def run_on_request(self, admin: User) -> CycleResult:
        """Run the cycle at the request of an administrator."""
        self.audit(admin, "automation.run", "system")
        self.commit()
        return run_automation_cycle(self.session)

    def _process_garden(self, garden: Garden) -> None:
        self.gardens.lock(garden.id)
        self._expire_commands(garden)
        self._check_waterings(garden)
        self._plan_watering(garden)
        self._check_devices(garden)
        self._check_light(garden)
        self._follow_up_tasks(garden)

    # ------------------------------------------------------------ commands and their results
    def _expire_commands(self, garden: Garden) -> None:
        """An old command is dangerous: by the time of delivery the bed may be wet already."""
        deadline = self.now - timedelta(hours=self.parameters.command_ttl_h)
        for command in self.commands.list_open_for_garden(garden.id):
            if command.created_at < deadline:
                command.status = CommandStatus.REJECTED
                command.reject_reason = EXPIRED
                command.completed_at = self.now
                self.audit(None, "watering.expire", "watering_command", command.id, garden_id=garden.id)
                self.result.commands_expired += 1
        self.session.flush()

    def _check_waterings(self, garden: Garden) -> None:
        """Compare moisture and the tank level before and after every new watering."""
        delay = timedelta(minutes=self.parameters.watering_check_delay_min)
        for event in self.events.list_unchecked(garden.id, self.now - delay):
            end = event.started_at + timedelta(seconds=event.duration_s)
            if self.now < end + delay:
                continue
            bed = self.beds.get(event.bed_id)
            gain = self._change(self.sensors.find_soil_sensor_of_bed(bed.id), event, end + delay / 2)
            if gain is None and self.now - end < CHECK_DEADLINE:
                continue  # readings may arrive later from the buffer of the device
            level_change = self._change(self.sensors.find_level_sensor(garden.id), event, end)
            event.checked_at = self.now
            event.anomaly = classify_watering(
                volume_l=event.volume_l,
                expected_gain=expected_moisture_gain(event.volume_l, root_depth_m(bed), bed.area_m2),
                actual_gain=gain,
                tank_drop_l=-level_change if level_change is not None else None,
            )
            self.result.waterings_checked += 1
            if event.anomaly is not None:
                self._report_anomaly(garden, bed, event, event.anomaly)

    def _change(self, sensor: Sensor | None, event: WateringEvent, after: datetime) -> float | None:
        """Difference between the medians of readings after and before watering."""
        if sensor is None:
            return None
        before = self.measurements.series(sensor.id, event.started_at - COMPARISON_PERIOD, event.started_at)
        later = self.measurements.series(sensor.id, after, after + COMPARISON_PERIOD)
        if not before or not later:
            return None
        level_before = median(value for _, value in before[-COMPARISON_READINGS:])
        level_after = median(value for _, value in later[:COMPARISON_READINGS])
        return level_after - level_before

    def _report_anomaly(
        self, garden: Garden, bed: Bed, event: WateringEvent, anomaly: WateringAnomaly
    ) -> None:
        self.result.anomalies_found += 1
        self.audit(
            None, "watering.anomaly", "watering_event", event.id, garden_id=garden.id, anomaly=anomaly.value
        )
        self._notify(
            garden,
            NotificationType.WATERING_ANOMALY,
            f"anomaly:{event.id}",
            bed=bed.name,
            volume=event.volume_l,
            started=event.started_at.isoformat(),
            anomaly=anomaly.value,
        )
        if anomaly == WateringAnomaly.SENSOR_FAULT:
            self._ensure_task(garden, TaskType.CHECK_SENSOR, garden.name)
        else:
            self._ensure_task(garden, TaskType.INSPECT_BED, bed.name, bed)

    # ------------------------------------------------------------ planning
    def _plan_watering(self, garden: Garden) -> None:
        if garden.auto_watering:
            commands, plan = self.irrigation.create_commands(garden, None, self.now)
            self.result.commands_created += len(commands)
        else:
            plan = self.irrigation.build_plan(garden, self.now)
        self._check_tank(plan)
        for item in plan.beds:
            self._check_bed(garden, item)

    def _check_tank(self, plan: GardenPlan) -> None:
        garden, level = plan.garden, plan.tank_level_l
        if level is None or level > garden.reserve_l:
            return
        self._notify(
            garden,
            NotificationType.LOW_TANK,
            f"low_tank:{garden.id}:{self._local_day(garden)}",
            garden=garden.name,
            level=round(level, 1),
            reserve=garden.reserve_l,
        )
        self._ensure_task(garden, TaskType.REFILL_TANK, garden.name)

    def _check_bed(self, garden: Garden, item: BedPlan) -> None:
        """Involve people when the system cannot water the bed itself."""
        bed = item.state.bed
        if item.decision == BedDecision.STALE_DATA or self._is_sensor_silent(item):
            self._notify(
                garden,
                NotificationType.STALE_DATA,
                f"stale:{bed.id}:{self._local_day(garden)}",
                bed=bed.name,
            )
            self._ensure_task(garden, TaskType.CHECK_SENSOR, bed.name, bed)
        elif item.decision == BedDecision.NO_WATER or (
            item.decision == BedDecision.WATER and not garden.auto_watering
        ):
            self._notify(
                garden,
                NotificationType.DRY_SOIL,
                f"dry:{bed.id}:{self._local_day(garden)}",
                bed=bed.name,
                moisture=round(item.state.moisture, 1),
                limit=item.state.lower_limit,
            )
            self._ensure_task(garden, TaskType.INSPECT_BED, bed.name, bed)
        elif item.decision == BedDecision.IN_RANGE and not garden.auto_watering:
            self._plan_inspection(garden, item)

    def _plan_inspection(self, garden: Garden, item: BedPlan) -> None:
        """Without automatic watering a person has to come before the bed dries out."""
        dry_at = drying_moment(item.state, self.now)
        horizon = timedelta(hours=self.parameters.forecast_horizon_h)
        if dry_at is not None and dry_at - self.now <= horizon:
            bed = item.state.bed
            self._ensure_task(garden, TaskType.INSPECT_BED, bed.name, bed, due_at=dry_at)

    def _is_sensor_silent(self, item: BedPlan) -> bool:
        """The device works, but the bed has no data although it was not watered just now."""
        if item.decision != BedDecision.NO_DATA or item.state.sensor.device.last_seen_at is None:
            return False
        event = self.events.find_last_for_bed(item.state.bed.id)
        limit = timedelta(hours=self.parameters.measurement_max_age_h)
        return event is None or self.now - event.started_at > limit

    # ------------------------------------------------------------ devices and light
    def _check_devices(self, garden: Garden) -> None:
        limit = timedelta(minutes=self.parameters.device_offline_min)
        for device in garden.devices:
            if device.status != DeviceStatus.ACTIVE or device.last_seen_at is None:
                continue
            if self.now - device.last_seen_at > limit:
                since = device.last_seen_at.isoformat()
                self._notify(
                    garden,
                    NotificationType.DEVICE_OFFLINE,
                    f"offline:{device.id}:{since}",
                    device=device.name,
                    since=since,
                )

    def _check_light(self, garden: Garden) -> None:
        """Warn about beds that received less light yesterday than their crop needs."""
        reader = GardenStateReader(self.session, self.parameters, self.now)
        yesterday = self._local_day(garden) - timedelta(days=1)
        for bed in self.beds.list_for_garden(garden.id):
            if bed.crop_profile is None:
                continue
            light = next((item for item in reader.daily_light(bed, days=2) if item.day == yesterday), None)
            if light is None or light.covered_hours < MIN_LIGHT_COVERAGE_H:
                continue
            if light.bright_hours < bed.crop_profile.light_hours_min:
                self._notify(
                    garden,
                    NotificationType.LOW_LIGHT,
                    f"light:{bed.id}:{yesterday}",
                    bed=bed.name,
                    day=yesterday.isoformat(),
                    hours=round(light.bright_hours, 1),
                    required=bed.crop_profile.light_hours_min,
                )

    # ------------------------------------------------------------ tasks
    def _ensure_task(
        self,
        garden: Garden,
        task_type: TaskType,
        name: str,
        bed: Bed | None = None,
        due_at: datetime | None = None,
    ) -> None:
        """Create a task unless the same one is open or was closed recently."""
        bed_id = bed.id if bed else None
        if self.tasks.has_recent(garden.id, task_type, bed_id, self.now - TASK_REPEAT_PERIOD):
            return
        assignee = self._choose_assignee(garden)
        locale = assignee.locale if assignee else "uk"
        task = CareTask(
            garden_id=garden.id,
            bed_id=bed_id,
            assignee_id=assignee.id if assignee else None,
            type=task_type,
            title=TASK_TITLES[task_type][locale].format(name=name),
            due_at=due_at or self.now + TASK_DUE_PERIOD,
        )
        self.tasks.add(task)
        self.audit(None, "task.create", "care_task", task.id, garden_id=garden.id, type=task_type.value)
        self.result.tasks_created += 1

    def _choose_assignee(self, garden: Garden) -> User | None:
        """The caretaker with the fewest open tasks; without caretakers the task goes to an owner."""
        members = [member for member in garden.members if member.user.is_active]
        candidates = [item for item in members if item.role == MemberRole.CARETAKER] or [
            item for item in members if item.role == MemberRole.OWNER
        ]
        if not candidates:
            return None
        assigned = [task.assignee_id for task in self.tasks.list_open(garden.id)]
        return min(candidates, key=lambda item: (assigned.count(item.user_id), item.user_id)).user

    def _follow_up_tasks(self, garden: Garden) -> None:
        """Remind the assignee before the due time and tell the owners about an overdue task."""
        escalation = timedelta(hours=self.parameters.task_escalation_h)
        users = {member.user_id: member.user for member in garden.members}
        for task in self.tasks.list_open(garden.id):
            assignee = users.get(task.assignee_id)
            if assignee is not None:
                self._remind(garden, task, assignee)
            if task.escalated_at is None and self.now - task.due_at > escalation:
                task.escalated_at = self.now
                self.result.tasks_escalated += 1
                self.audit(None, "task.escalate", "care_task", task.id, garden_id=garden.id)
                self.result.notifications_sent += self.notifications.notify_members(
                    garden,
                    NotificationType.TASK_OVERDUE,
                    f"escalation:{task.id}",
                    _task_data(task),
                    roles=(MemberRole.OWNER,),
                )

    def _remind(self, garden: Garden, task: CareTask, assignee: User) -> None:
        if task.due_at - self.now > timedelta(hours=self.parameters.task_reminder_h):
            return
        is_overdue = task.due_at < self.now
        kind = NotificationType.TASK_OVERDUE if is_overdue else NotificationType.TASK_REMINDER
        # The due time is a part of the key: a postponed task is reminded about again.
        key = f"{kind.value}:{task.id}:{task.due_at.isoformat()}"
        self.result.notifications_sent += self.notifications.notify(
            assignee, garden, kind, key, _task_data(task)
        )

    # ------------------------------------------------------------ helpers
    def _notify(self, garden: Garden, kind: NotificationType, dedup_key: str, /, **data: str | float) -> None:
        """Positional parameters do not limit the names of the data that go into the text."""
        self.result.notifications_sent += self.notifications.notify_members(garden, kind, dedup_key, data)

    def _local_day(self, garden: Garden) -> date:
        return self.now.astimezone(ZoneInfo(garden.timezone)).date()


def _task_data(task: CareTask) -> dict[str, str]:
    return {"task": task.title, "due": task.due_at.isoformat()}


def run_automation_cycle(session: Session) -> CycleResult:
    """Run one cycle; the lock guarantees that two cycles never work at the same time."""
    with maintenance_lock(session.get_bind()):
        result = AutomationService(session).run_cycle()
    runtime.last_cycle = result
    return result
