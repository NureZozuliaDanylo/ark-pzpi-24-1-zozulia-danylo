"""Planning of watering: dose of every bed and distribution of the daily water budget."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.timeutils import utc_now
from app.logic.budget import WaterDemand, available_water_l, distribute_water
from app.logic.dosing import PulsePlan, split_into_pulses, water_dose_l
from app.models import (
    Bed,
    DeviceStatus,
    Garden,
    MemberRole,
    User,
    WateringAnomaly,
    WateringCommand,
    WateringTrigger,
)
from app.repositories import (
    BedRepository,
    CareTaskRepository,
    GardenRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.schemas.irrigation import (
    BedDecision,
    BedLightRead,
    BedPlanRead,
    DailyLightRead,
    ForecastRead,
    GardenPlanRead,
)
from app.services.base import BaseService
from app.services.garden_state import BedState, GardenStateReader
from app.services.system_settings import SystemParameters, SystemSettingsService

# A slower drying is not a reason for a forecast years ahead.
MAX_FORECAST = timedelta(days=365)
# With these faults water would be wasted, so automatic watering waits for a person.
LINE_FAULTS = (WateringAnomaly.LEAK, WateringAnomaly.CLOGGED_LINE)


@dataclass(frozen=True)
class BedPlan:
    """Decision about one bed with the calculated volumes."""

    state: BedState
    decision: BedDecision
    need_l: float = 0.0
    allocated_l: float = 0.0
    pulses: PulsePlan | None = None


@dataclass(frozen=True)
class GardenPlan:
    garden: Garden
    calculated_at: datetime
    tank_level_l: float | None
    used_today_l: float
    available_l: float
    beds: Sequence[BedPlan]


class IrrigationService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.gardens = GardenRepository(session)
        self.beds = BedRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)
        self.tasks = CareTaskRepository(session)

    # ------------------------------------------------------------ API operations
    def preview_plan(self, user: User, garden_id: int) -> GardenPlanRead:
        """Calculate the plan without creating commands."""
        garden = self.access.garden(garden_id, user, MemberRole.VIEWER)
        return _plan_read(self.build_plan(garden, utc_now()))

    def apply_plan(self, user: User, garden_id: int) -> Sequence[WateringCommand]:
        """Calculate the plan and send it to the devices at the request of a person."""
        garden = self.access.garden(garden_id, user, MemberRole.CARETAKER)
        commands, _ = self.create_commands(garden, user, utc_now())
        self.commit()
        return commands

    def bed_forecast(self, user: User, bed_id: int) -> ForecastRead:
        bed = self.access.bed(bed_id, user, MemberRole.VIEWER)
        now = utc_now()
        state = self._reader(now).bed_state(bed)
        forecast = state.forecast
        return ForecastRead(
            bed_id=bed.id,
            moisture=_rounded(state.moisture),
            moisture_min=state.lower_limit,
            rate_per_hour=_rounded(forecast.rate_per_hour, 4) if forecast else None,
            light_factor=round(state.light_factor, 3),
            r_squared=_rounded(forecast.r_squared, 3) if forecast else None,
            hours_to_limit=_rounded(forecast.hours_to_limit, 1) if forecast else None,
            dry_at=drying_moment(state, now),
        )

    def bed_light(self, user: User, bed_id: int, days: int) -> BedLightRead:
        """Daily light sums and hours of bright light."""
        bed = self.access.bed(bed_id, user, MemberRole.VIEWER)
        return BedLightRead(
            bed_id=bed.id,
            required_hours=bed.crop_profile.light_hours_min if bed.crop_profile else None,
            days=[
                DailyLightRead(
                    day=item.day,
                    sum_lux_h=round(item.sum_lux_h, 1),
                    bright_hours=round(item.bright_hours, 2),
                    covered_hours=round(item.covered_hours, 2),
                )
                for item in self._reader(utc_now()).daily_light(bed, days)
            ],
        )

    # ------------------------------------------------------------ planning
    def create_commands(
        self, garden: Garden, actor: User | None, now: datetime
    ) -> tuple[list[WateringCommand], GardenPlan]:
        """Turn the plan into commands; the caller commits the transaction."""
        self.gardens.lock(garden.id)
        plan = self.build_plan(garden, now)
        commands = [
            self._create_command(item, actor) for item in plan.beds if item.decision == BedDecision.WATER
        ]
        return commands, plan

    def build_plan(self, garden: Garden, now: datetime) -> GardenPlan:
        """Find dry beds, calculate their doses and divide the available water between them."""
        parameters = SystemSettingsService(self.session).current()
        reader = GardenStateReader(self.session, parameters, now)
        tank_level, used_today = reader.tank_level(garden), reader.used_today(garden)
        # Water of open commands is still in the tank but is already promised.
        free_level = tank_level - reader.reserved_by_commands(garden) if tank_level is not None else None
        available = available_water_l(
            daily_limit_l=garden.daily_limit_l,
            used_today_l=used_today,
            tank_level_l=free_level,
            reserve_l=garden.reserve_l,
        )
        busy_beds = {command.bed_id for command in self.commands.list_open_for_garden(garden.id)}
        states = [reader.bed_state(bed) for bed in self.beds.list_for_garden(garden.id)]
        suspended_beds = self._suspended_beds(garden)
        decisions = [decide(state, reader, busy_beds, suspended_beds) for state in states]
        demands = {
            state.bed.id: water_demand(state, parameters)
            for state, decision in zip(states, decisions, strict=True)
            if decision == BedDecision.WATER
        }
        allocation = distribute_water(list(demands.values()), available)
        beds = [
            plan_bed(state, demands[state.bed.id], allocation[state.bed.id], parameters)
            if decision == BedDecision.WATER
            else BedPlan(state, decision)
            for state, decision in zip(states, decisions, strict=True)
        ]
        return GardenPlan(garden, now, tank_level, used_today, available, beds)

    def _suspended_beds(self, garden: Garden) -> set[int]:
        """Beds whose last watering did not reach the soil, until the inspection is confirmed."""
        return {
            bed_id
            for bed_id in self.tasks.list_beds_to_inspect(garden.id)
            if (event := self.events.find_last_for_bed(bed_id)) and event.anomaly in LINE_FAULTS
        }

    def _create_command(self, item: BedPlan, actor: User | None) -> WateringCommand:
        bed = item.state.bed
        command = new_command(
            bed,
            device_id=item.state.sensor.device_id,
            volume_l=item.allocated_l,
            pulses=item.pulses,
            trigger=WateringTrigger.AUTO,
            actor=actor,
        )
        self.commands.add(command)
        self.audit(
            actor,
            "watering.plan",
            "watering_command",
            command.id,
            garden_id=bed.garden_id,
            bed_id=bed.id,
            volume_l=command.volume_l,
        )
        return command

    def _reader(self, now: datetime) -> GardenStateReader:
        return GardenStateReader(self.session, SystemSettingsService(self.session).current(), now)


def decide(
    state: BedState, reader: GardenStateReader, busy_beds: set[int], suspended_beds: set[int]
) -> BedDecision:
    """Watering starts only below the lower limit and only on fresh data."""
    if state.lower_limit is None or state.upper_limit is None:
        return BedDecision.NO_TARGET
    if state.sensor is None or state.sensor.device.status != DeviceStatus.ACTIVE:
        return BedDecision.NO_DEVICE
    if state.bed.id in busy_beds:
        return BedDecision.COMMAND_OPEN
    if state.bed.id in suspended_beds:
        return BedDecision.SUSPENDED
    if state.moisture is None or state.measured_at is None:
        return BedDecision.NO_DATA
    if reader.is_stale(state.measured_at):
        return BedDecision.STALE_DATA
    return BedDecision.WATER if state.moisture <= state.lower_limit else BedDecision.IN_RANGE


def water_demand(state: BedState, parameters: SystemParameters) -> WaterDemand:
    """Dose up to the upper moisture limit, not bigger than one watering may be."""
    dose = water_dose_l(state.moisture, state.upper_limit, state.root_depth_m, state.bed.area_m2)
    return WaterDemand(
        bed_id=state.bed.id,
        need_l=min(dose, parameters.max_single_volume_l),
        deficit=state.upper_limit - state.moisture,
        priority=state.priority,
    )


def plan_bed(
    state: BedState, demand: WaterDemand, allocated_l: float, parameters: SystemParameters
) -> BedPlan:
    """Turn the allocated volume into pump pulses; a negligible volume is not worth a pump start."""
    volume = round(allocated_l, 2)
    if volume <= 0 or volume < parameters.min_dose_l:
        return BedPlan(state, BedDecision.NO_WATER, need_l=demand.need_l)
    pump_flow = state.sensor.device.pump_flow_lpm
    pulses = split_into_pulses(volume, state.bed.area_m2, state.bed.soil_type, pump_flow)
    return BedPlan(state, BedDecision.WATER, demand.need_l, volume, pulses)


def new_command(
    bed: Bed,
    *,
    device_id: int,
    volume_l: float,
    pulses: PulsePlan,
    trigger: WateringTrigger,
    actor: User | None,
) -> WateringCommand:
    return WateringCommand(
        bed_id=bed.id,
        device_id=device_id,
        created_by_id=actor.id if actor else None,
        volume_l=volume_l,
        trigger=trigger,
        pulse_count=pulses.count,
        pulse_s=pulses.pulse_s,
        pause_s=pulses.pause_s,
    )


def drying_moment(state: BedState, now: datetime) -> datetime | None:
    """Predicted time when the bed reaches the lower moisture limit."""
    if state.forecast is None or state.forecast.hours_to_limit is None:
        return None
    if state.forecast.hours_to_limit > MAX_FORECAST.total_seconds() / 3600:
        return None
    return now + timedelta(hours=state.forecast.hours_to_limit)


def _plan_read(plan: GardenPlan) -> GardenPlanRead:
    return GardenPlanRead(
        garden_id=plan.garden.id,
        calculated_at=plan.calculated_at,
        tank_level_l=_rounded(plan.tank_level_l),
        used_today_l=round(plan.used_today_l, 2),
        available_l=round(plan.available_l, 2),
        beds=[_bed_plan_read(item, plan.calculated_at) for item in plan.beds],
    )


def _bed_plan_read(item: BedPlan, now: datetime) -> BedPlanRead:
    pulses = item.pulses or PulsePlan(count=0, pulse_s=0, pause_s=0)
    return BedPlanRead(
        bed_id=item.state.bed.id,
        bed_name=item.state.bed.name,
        decision=item.decision,
        moisture=_rounded(item.state.moisture),
        moisture_min=item.state.lower_limit,
        moisture_max=item.state.upper_limit,
        need_l=round(item.need_l, 2),
        allocated_l=item.allocated_l,
        pump_s=pulses.pump_s,
        pulse_count=pulses.count,
        pulse_s=pulses.pulse_s,
        pause_s=pulses.pause_s,
        dry_at=drying_moment(item.state, now),
    )


def _rounded(value: float | None, digits: int = 2) -> float | None:
    return round(value, digits) if value is not None else None
