"""Forecast of soil drying by linear regression (least squares)."""

from collections.abc import Sequence
from dataclasses import dataclass

# The effect of light on the drying rate is moderate and limited in both directions.
LIGHT_SENSITIVITY = 0.5
LIGHT_FACTOR_MIN = 0.75
LIGHT_FACTOR_MAX = 1.25


@dataclass(frozen=True)
class LinearTrend:
    """Line y = slope * x + intercept and the quality of the approximation."""

    slope: float
    intercept: float
    r_squared: float


@dataclass(frozen=True)
class DryingForecast:
    """Rate of moisture loss in percent per hour and the time left to the lower limit."""

    rate_per_hour: float
    hours_to_limit: float | None  # None: the soil is not drying
    r_squared: float


def fit_line(points: Sequence[tuple[float, float]]) -> LinearTrend | None:
    """Least squares line through the points; None if it is not defined."""
    count = len(points)
    if count < 2:
        return None
    mean_x = sum(x for x, _ in points) / count
    mean_y = sum(y for _, y in points) / count
    variance_x = sum((x - mean_x) ** 2 for x, _ in points)
    if variance_x == 0:
        return None
    covariance = sum((x - mean_x) * (y - mean_y) for x, y in points)
    slope = covariance / variance_x
    intercept = mean_y - slope * mean_x
    total = sum((y - mean_y) ** 2 for _, y in points)
    residual = sum((y - (slope * x + intercept)) ** 2 for x, y in points)
    return LinearTrend(slope, intercept, r_squared=1 - residual / total if total > 0 else 0.0)


def light_factor(last_day_sum: float | None, average_daily_sum: float | None) -> float:
    """Correction of the drying rate: the soil dries faster after days brighter than usual."""
    if last_day_sum is None or not average_daily_sum:
        return 1.0
    factor = 1 + LIGHT_SENSITIVITY * (last_day_sum / average_daily_sum - 1)
    return min(max(factor, LIGHT_FACTOR_MIN), LIGHT_FACTOR_MAX)


def forecast_drying(
    points: Sequence[tuple[float, float]], moisture: float, lower_limit: float, factor: float = 1.0
) -> DryingForecast | None:
    """Predict when moisture reaches the lower limit.

    points are pairs (hours relative to now, moisture in percent), so the intercept of the line is
    the moisture expected now. Unlike the smoothed value, it does not lag behind a falling signal.
    The smoothed moisture only tells whether the limit has been reached already.
    """
    trend = fit_line(points)
    if trend is None:
        return None
    rate = -trend.slope * factor
    if moisture <= lower_limit:
        hours_to_limit: float | None = 0.0
    elif rate <= 0:
        hours_to_limit = None
    else:
        hours_to_limit = max(trend.intercept - lower_limit, 0) / rate
    return DryingForecast(rate_per_hour=rate, hours_to_limit=hours_to_limit, r_squared=trend.r_squared)
