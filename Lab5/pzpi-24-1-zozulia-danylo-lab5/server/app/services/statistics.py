"""Statistics of water consumption and soil moisture."""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.core.csv_tools import write_csv
from app.core.errors import InvalidValueError
from app.core.i18n import LOCALES, Units
from app.core.timeutils import utc_now
from app.logic.periods import Period, period_start
from app.models import Bed, Garden, MemberRole, SensorType, User
from app.repositories import BedRepository, MeasurementRepository, WateringEventRepository
from app.schemas.irrigation import StatisticsRead, StatisticsRow
from app.services.base import BaseService

DEFAULT_PERIOD_DAYS = 30
MAX_PERIOD_DAYS = 366
MAX_EXPORT_DAYS = 92


@dataclass
class _Totals:
    """Accumulated values of one bed for one period."""

    watering_count: int = 0
    volume_l: float = 0.0
    moisture: list[float] = field(default_factory=list)


class StatisticsService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.beds = BedRepository(session)
        self.events = WateringEventRepository(session)
        self.measurements = MeasurementRepository(session)

    def garden_statistics(
        self, user: User, garden_id: int, group_by: Period, date_from: date | None, date_to: date | None
    ) -> StatisticsRead:
        """Aggregates by beds and periods; days are local days of the garden, units are the user's."""
        garden = self.access.garden(garden_id, user, MemberRole.VIEWER)
        date_from, date_to = _resolve_period(garden, date_from, date_to, MAX_PERIOD_DAYS)
        beds = {bed.id: bed for bed in self.beds.list_for_garden(garden.id)}
        units = Units(user.unit_system)
        totals = self._collect(garden, group_by, date_from, date_to, LOCALES[user.locale].first_weekday)
        rows = [
            _statistics_row(start, beds[bed_id], item, units)
            for (start, bed_id), item in sorted(totals.items())
            if bed_id in beds
        ]
        return StatisticsRead(
            garden_id=garden.id,
            group_by=group_by,
            date_from=date_from,
            date_to=date_to,
            volume_unit=units.volume,
            area_unit=units.area,
            total_volume=units.volume_value(sum(item.volume_l for item in totals.values())),
            rows=rows,
        )

    def statistics_csv(
        self, user: User, garden_id: int, group_by: Period, date_from: date | None, date_to: date | None
    ) -> str:
        statistics = self.garden_statistics(user, garden_id, group_by, date_from, date_to)
        volume, area = statistics.volume_unit, statistics.area_unit
        header = [
            "period_start",
            "bed",
            "watering_count",
            f"volume_{volume}",
            f"volume_{volume}_per_{area}",
            "moisture_avg",
            "moisture_min",
            "moisture_max",
        ]
        rows = (
            [
                row.period_start.isoformat(),
                row.bed_name,
                row.watering_count,
                row.volume,
                row.volume_per_area,
                row.moisture_avg,
                row.moisture_min,
                row.moisture_max,
            ]
            for row in statistics.rows
        )
        return write_csv(header, rows)

    def measurements_csv(
        self, user: User, garden_id: int, date_from: date | None, date_to: date | None
    ) -> str:
        """Raw readings of all sensors of the garden for analysis in other programs."""
        garden = self.access.garden(garden_id, user, MemberRole.VIEWER)
        start, end = _utc_bounds(garden, *_resolve_period(garden, date_from, date_to, MAX_EXPORT_DAYS))
        rows = (
            [sensor_id, bed_id, sensor_type.value, measured_at.isoformat(), raw_value, value]
            for sensor_id, bed_id, sensor_type, measured_at, raw_value, value in (
                self.measurements.iterate_for_garden(garden.id, start, end)
            )
        )
        return write_csv(["sensor_id", "bed_id", "type", "measured_at_utc", "raw_value", "value"], rows)

    def _collect(
        self, garden: Garden, group_by: Period, date_from: date, date_to: date, first_weekday: int
    ) -> dict[tuple[date, int], _Totals]:
        """Sort waterings and moisture readings into periods of every bed."""
        zone = ZoneInfo(garden.timezone)
        start, end = _utc_bounds(garden, date_from, date_to)
        totals: dict[tuple[date, int], _Totals] = defaultdict(_Totals)

        def totals_of(bed_id: int, moment: datetime) -> _Totals:
            return totals[period_start(moment.astimezone(zone).date(), group_by, first_weekday), bed_id]

        for event in self.events.list_for_garden(garden.id, start, end):
            item = totals_of(event.bed_id, event.started_at)
            item.watering_count += 1
            item.volume_l += event.volume_l
        for _, bed_id, sensor_type, measured_at, _, value in self.measurements.iterate_for_garden(
            garden.id, start, end
        ):
            if bed_id is not None and sensor_type == SensorType.SOIL_MOISTURE:
                totals_of(bed_id, measured_at).moisture.append(value)
        return totals


def _resolve_period(
    garden: Garden, date_from: date | None, date_to: date | None, max_days: int
) -> tuple[date, date]:
    """Fill in missing dates and check the length of the period; both dates are included."""
    last = date_to or utc_now().astimezone(ZoneInfo(garden.timezone)).date()
    first = date_from or last - timedelta(days=DEFAULT_PERIOD_DAYS - 1)
    if not 0 <= (last - first).days < max_days:
        raise InvalidValueError("date_from")
    return first, last


def _utc_bounds(garden: Garden, first: date, last: date) -> tuple[datetime, datetime]:
    """Local midnights; their distance in hours is right even on days of the clock change."""
    zone = ZoneInfo(garden.timezone)
    return (
        datetime.combine(first, time.min, tzinfo=zone),
        datetime.combine(last + timedelta(days=1), time.min, tzinfo=zone),
    )


def _statistics_row(start: date, bed: Bed, item: _Totals, units: Units) -> StatisticsRow:
    moisture = item.moisture
    return StatisticsRow(
        period_start=start,
        bed_id=bed.id,
        bed_name=bed.name,
        watering_count=item.watering_count,
        volume=units.volume_value(item.volume_l),
        volume_per_area=units.volume_per_area(item.volume_l / bed.area_m2),
        moisture_avg=round(sum(moisture) / len(moisture), 1) if moisture else None,
        moisture_min=round(min(moisture), 1) if moisture else None,
        moisture_max=round(max(moisture), 1) if moisture else None,
    )
