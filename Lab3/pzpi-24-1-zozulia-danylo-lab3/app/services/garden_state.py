"""Current state of a garden calculated from raw measurements."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.logic.forecast import DryingForecast, forecast_drying, light_factor
from app.logic.light import DailyLight, daily_light
from app.logic.signals import exponential_moving_average, median_filter
from app.models import Bed, Garden, Sensor, WaterSource
from app.repositories import (
    MeasurementRepository,
    SensorRepository,
    WateringCommandRepository,
    WateringEventRepository,
)
from app.services.system_settings import SystemParameters

# Root zone depth and priority that are used when no crop is chosen for the bed.
DEFAULT_ROOT_DEPTH_M = 0.25
DEFAULT_PRIORITY = 2
LIGHT_HISTORY_DAYS = 7
LEVEL_READINGS = 3
SECONDS_PER_HOUR = 3600


@dataclass(frozen=True)
class BedState:
    """Everything the planner needs to know about a bed."""

    bed: Bed
    sensor: Sensor | None
    moisture: float | None
    measured_at: datetime | None
    lower_limit: float | None
    upper_limit: float | None
    forecast: DryingForecast | None
    light_factor: float

    @property
    def root_depth_m(self) -> float:
        return root_depth_m(self.bed)

    @property
    def priority(self) -> int:
        return self.bed.crop_profile.priority if self.bed.crop_profile else DEFAULT_PRIORITY


def root_depth_m(bed: Bed) -> float:
    return bed.crop_profile.root_depth_m if bed.crop_profile else DEFAULT_ROOT_DEPTH_M


def moisture_range(bed: Bed | None) -> tuple[float | None, float | None]:
    """Target moisture range of a bed: user overrides first, then the crop profile."""
    if bed is None:
        return None, None
    profile = bed.crop_profile
    low = bed.moisture_min if bed.moisture_min is not None else (profile.moisture_min if profile else None)
    high = bed.moisture_max if bed.moisture_max is not None else (profile.moisture_max if profile else None)
    return low, high


def local_midnight(moment: datetime, timezone: str) -> datetime:
    """Beginning of the local day that contains the moment."""
    zone = ZoneInfo(timezone)
    return datetime.combine(moment.astimezone(zone).date(), time.min, tzinfo=zone)


class GardenStateReader:
    """Reads measurements and turns them into the state of beds and of the tank."""

    def __init__(self, session: Session, parameters: SystemParameters, now: datetime) -> None:
        self.sensors = SensorRepository(session)
        self.measurements = MeasurementRepository(session)
        self.commands = WateringCommandRepository(session)
        self.events = WateringEventRepository(session)
        self.parameters = parameters
        self.now = now

    # ------------------------------------------------------------ water
    def tank_level(self, garden: Garden) -> float | None:
        """Filtered level of the tank; None for a tap, without a sensor or without recent data."""
        if garden.water_source != WaterSource.TANK:
            return None
        sensor = self.sensors.find_level_sensor(garden.id)
        if sensor is None:
            return None
        start = self.now - timedelta(hours=self.parameters.measurement_max_age_h)
        values = [value for _, value in self.measurements.series(sensor.id, start, self.now)]
        # The median of the last readings removes splashes but follows the level quickly.
        return median_filter(values[-LEVEL_READINGS:], LEVEL_READINGS)[-1] if values else None

    def used_today(self, garden: Garden) -> float:
        """Water spent since local midnight together with the water promised to open commands."""
        start = local_midnight(self.now, garden.timezone)
        return self.events.volume_between(garden.id, start, self.now) + self.reserved_by_commands(garden)

    def reserved_by_commands(self, garden: Garden) -> float:
        return sum(command.volume_l for command in self.commands.list_open_for_garden(garden.id))

    # ------------------------------------------------------------ beds
    def bed_state(self, bed: Bed) -> BedState:
        """Filter the moisture signal of the bed and forecast its drying."""
        lower, upper = moisture_range(bed)
        sensor = self.sensors.find_soil_sensor_of_bed(bed.id)
        factor = self.light_factor(bed)
        series = self._moisture_series(bed, sensor) if sensor else []
        if not series:
            return BedState(bed, sensor, None, None, lower, upper, None, factor)
        filtered = median_filter([value for _, value in series], self.parameters.median_window)
        moisture = exponential_moving_average(filtered, self.parameters.ema_alpha)
        forecast = self._forecast(series, filtered, moisture, lower, factor)
        return BedState(bed, sensor, moisture, series[-1][0], lower, upper, forecast, factor)

    def _forecast(
        self,
        series: list[tuple[datetime, float]],
        filtered: list[float],
        moisture: float,
        lower_limit: float | None,
        factor: float,
    ) -> DryingForecast | None:
        """Approximate the filtered readings with a line.

        At the edges of the series the window of the median filter is cut to one side, which shifts
        the values of a falling signal, so these points do not take part in the approximation.
        """
        edge = self.parameters.median_window // 2
        points = [
            ((measured_at - self.now).total_seconds() / SECONDS_PER_HOUR, value)
            for (measured_at, _), value in zip(series, filtered, strict=True)
        ][edge : len(series) - edge]
        if lower_limit is None or len(points) < self.parameters.forecast_min_points:
            return None
        return forecast_drying(points, moisture, lower_limit, factor)

    def is_stale(self, measured_at: datetime) -> bool:
        return self.now - measured_at > timedelta(hours=self.parameters.measurement_max_age_h)

    def _moisture_series(self, bed: Bed, sensor: Sensor) -> list[tuple[datetime, float]]:
        """Readings after the last watering: older ones would distort the drying trend."""
        start = self.now - timedelta(hours=self.parameters.forecast_window_h)
        last_event = self.events.find_last_for_bed(bed.id)
        if last_event is not None:
            watering_end = last_event.started_at + timedelta(seconds=last_event.duration_s)
            if watering_end > start:
                return self.measurements.series(sensor.id, watering_end, self.now, include_start=False)
        return self.measurements.series(sensor.id, start, self.now)

    # ------------------------------------------------------------ light
    def daily_light(self, bed: Bed, days: int) -> list[DailyLight]:
        """Light of the last local days including the current one."""
        sensor = self.sensors.find_light_sensor(bed.garden_id, bed.id)
        if sensor is None:
            return []
        timezone = bed.garden.timezone
        start = local_midnight(self.now, timezone) - timedelta(days=days - 1)
        readings = self.measurements.series(sensor.id, start, self.now)
        return daily_light(readings, self.parameters.light_threshold_lux, ZoneInfo(timezone))

    def light_factor(self, bed: Bed) -> float:
        """Compare yesterday with the average of the previous days; the current day is not complete."""
        today = self.now.astimezone(ZoneInfo(bed.garden.timezone)).date()
        complete = [item for item in self.daily_light(bed, LIGHT_HISTORY_DAYS + 1) if item.day < today]
        if len(complete) < 2 or complete[-1].day != today - timedelta(days=1):
            return 1.0
        previous = [item.sum_lux_h for item in complete[:-1]]
        return light_factor(complete[-1].sum_lux_h, sum(previous) / len(previous))
