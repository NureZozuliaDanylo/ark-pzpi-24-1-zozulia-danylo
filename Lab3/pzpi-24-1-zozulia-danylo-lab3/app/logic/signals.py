"""Filtering of sensor signals: removal of outliers and smoothing."""

from collections.abc import Sequence
from statistics import median


def median_filter(values: Sequence[float], window: int) -> list[float]:
    """Replace every value with the median of its neighbourhood, which removes single outliers.

    The window is centred and is cut at the edges, so the length of the series does not change.
    """
    half = window // 2
    return [median(values[max(0, index - half) : index + half + 1]) for index in range(len(values))]


def exponential_moving_average(values: Sequence[float], alpha: float) -> float:
    """Smoothed last value of the series: S(i) = alpha * x(i) + (1 - alpha) * S(i-1)."""
    if not values:
        raise ValueError("the series is empty")
    smoothed = values[0]
    for value in values[1:]:
        smoothed = alpha * value + (1 - alpha) * smoothed
    return smoothed
