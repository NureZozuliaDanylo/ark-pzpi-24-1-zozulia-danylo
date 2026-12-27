"""Division of dates into periods for statistics."""

from datetime import date, timedelta
from typing import Literal

Period = Literal["day", "week", "month", "season"]
DAYS_IN_WEEK = 7
MONTHS_IN_SEASON = 3


def period_start(day: date, period: Period, first_weekday: int = 1) -> date:
    """First day of the period that contains the given day.

    first_weekday is the ISO number of the day that begins a week in the user's region.
    A season begins on the first of March, June, September or December.
    """
    if period == "day":
        return day
    if period == "week":
        return day - timedelta(days=(day.isoweekday() - first_weekday) % DAYS_IN_WEEK)
    if period == "month":
        return day.replace(day=1)
    months_passed = day.month % MONTHS_IN_SEASON
    month = day.month - months_passed
    # January and February belong to the winter that began in December of the previous year.
    return date(day.year, month, 1) if month > 0 else date(day.year - 1, 12, 1)
