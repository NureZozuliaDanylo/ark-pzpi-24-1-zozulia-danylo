"""Daily light sums and the duration of sufficient illuminance."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

# A longer gap between readings means lost data and is not integrated.
MAX_GAP = timedelta(hours=2)
SECONDS_PER_HOUR = 3600


@dataclass
class DailyLight:
    """Light received during one local day."""

    day: date
    sum_lux_h: float = 0.0
    bright_hours: float = 0.0
    covered_hours: float = 0.0


def daily_light(
    readings: Iterable[tuple[datetime, float]], threshold_lux: float, timezone: ZoneInfo
) -> list[DailyLight]:
    """Integrate illuminance over time by the trapezoidal rule, separately for every local day."""
    days: dict[date, DailyLight] = {}
    for (start, first), (end, second) in pairwise(readings):
        if not timedelta(0) < end - start <= MAX_GAP:
            continue
        hours = (end - start).total_seconds() / SECONDS_PER_HOUR
        average = (first + second) / 2
        local_day = start.astimezone(timezone).date()
        total = days.setdefault(local_day, DailyLight(local_day))
        total.sum_lux_h += average * hours
        total.covered_hours += hours
        if average >= threshold_lux:
            total.bright_hours += hours
    return [days[day] for day in sorted(days)]
