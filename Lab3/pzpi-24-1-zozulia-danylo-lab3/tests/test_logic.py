"""Unit tests of the mathematical core (pure functions, no database)."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.logic.anomalies import classify_watering
from app.logic.budget import WaterDemand, available_water_l, distribute_water
from app.logic.dosing import expected_moisture_gain, split_into_pulses, water_dose_l
from app.logic.forecast import fit_line, forecast_drying, light_factor
from app.logic.light import daily_light
from app.logic.periods import period_start
from app.logic.safety import SafetyViolation, find_violation
from app.logic.signals import exponential_moving_average, median_filter
from app.models import SoilType, WateringAnomaly


# ------------------------------------------------------------------ signals
def test_median_filter_removes_single_outlier() -> None:
    assert median_filter([50, 51, 99, 50, 49], window=3) == [50.5, 51, 51, 50, 49.5]


def test_exponential_moving_average() -> None:
    assert exponential_moving_average([10, 20, 20], alpha=0.5) == 17.5
    with pytest.raises(ValueError):
        exponential_moving_average([], alpha=0.5)


# ------------------------------------------------------------------ dose and pulses
def test_water_dose_formula() -> None:
    # (80 % - 60 %) * 0.3 m * 2 m2 * 1000 = 120 L
    assert water_dose_l(60, 80, root_depth_m=0.3, area_m2=2) == pytest.approx(120)
    assert water_dose_l(85, 80, root_depth_m=0.3, area_m2=2) == 0


def test_expected_gain_is_inverse_to_dose() -> None:
    dose = water_dose_l(55, 75, root_depth_m=0.25, area_m2=1.5)
    assert expected_moisture_gain(dose, root_depth_m=0.25, area_m2=1.5) == pytest.approx(20)


def test_pulses_depend_on_soil() -> None:
    clay = split_into_pulses(12, area_m2=1, soil=SoilType.CLAY, pump_flow_lpm=1.5)
    assert (clay.count, clay.pulse_s, clay.pause_s) == (4, 120, 1800)
    assert clay.pump_s == 480  # 12 L at 1.5 L/min
    sand = split_into_pulses(10, area_m2=1, soil=SoilType.SAND, pump_flow_lpm=1.5)
    assert (sand.count, sand.pause_s) == (1, 0)


# ------------------------------------------------------------------ water budget
def test_available_water_is_limited_by_day_and_tank() -> None:
    limits = {"daily_limit_l": 50, "used_today_l": 20, "reserve_l": 10}
    assert available_water_l(**limits, tank_level_l=100) == 30
    assert available_water_l(**limits, tank_level_l=25) == 15
    assert available_water_l(**limits, tank_level_l=5) == 0
    assert available_water_l(**limits, tank_level_l=None) == 30


def test_water_is_divided_by_weighted_deficit() -> None:
    demands = [WaterDemand(1, 40, deficit=20, priority=3), WaterDemand(2, 40, deficit=20, priority=1)]
    assert distribute_water(demands, 20) == pytest.approx({1: 15, 2: 5})


def test_surplus_of_satisfied_bed_goes_to_others() -> None:
    demands = [WaterDemand(1, 5, deficit=30, priority=3), WaterDemand(2, 50, deficit=10, priority=1)]
    allocation = distribute_water(demands, 30)
    assert allocation == pytest.approx({1: 5, 2: 25})
    assert distribute_water(demands, 100) == pytest.approx({1: 5, 2: 50})
    assert distribute_water(demands, 0) == {1: 0, 2: 0}


# ------------------------------------------------------------------ forecast
def test_least_squares_line() -> None:
    trend = fit_line([(0, 1), (1, 3), (2, 5)])
    assert (trend.slope, trend.intercept, trend.r_squared) == pytest.approx((2, 1, 1))
    assert fit_line([(1, 1), (1, 2)]) is None


def test_drying_forecast() -> None:
    points = [(hour, 70 - 0.5 * hour) for hour in range(-9, 1)]  # 70 % now
    forecast = forecast_drying(points, moisture=70, lower_limit=60)
    assert forecast.rate_per_hour == pytest.approx(0.5)
    assert forecast.hours_to_limit == pytest.approx(20)
    assert forecast_drying(points, 70, 60, factor=1.25).hours_to_limit == pytest.approx(16)
    assert forecast_drying(points, 55, 60).hours_to_limit == 0
    rising = [(hour, 70 + hour) for hour in range(-4, 1)]
    assert forecast_drying(rising, 70, 60).hours_to_limit is None


def test_light_factor_is_limited() -> None:
    assert light_factor(120, 100) == pytest.approx(1.1)
    assert light_factor(1000, 100) == 1.25
    assert light_factor(0, 100) == 0.75
    assert light_factor(None, 100) == 1


# ------------------------------------------------------------------ light
def test_daily_light_uses_local_days() -> None:
    start = datetime(2026, 6, 1, 20, 0, tzinfo=UTC)  # 23:00 in Kyiv
    readings = [(start + timedelta(hours=hour), 12_000.0) for hour in range(4)]
    days = daily_light(readings, 10_000, ZoneInfo("Europe/Kyiv"))
    assert [(item.day, item.sum_lux_h, item.bright_hours) for item in days] == [
        (date(2026, 6, 1), 12_000, 1),
        (date(2026, 6, 2), 24_000, 2),
    ]


def test_daily_light_skips_gaps() -> None:
    start = datetime(2026, 6, 1, 8, 0, tzinfo=UTC)
    readings = [(start, 20_000.0), (start + timedelta(hours=5), 20_000.0)]
    assert daily_light(readings, 10_000, ZoneInfo("UTC")) == []


# ------------------------------------------------------------------ safety and anomalies
@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, None),
        ({"volume_l": 60}, SafetyViolation.VOLUME_TOO_BIG),
        ({"moisture": 80}, SafetyViolation.BED_IS_WET),
        ({"tank_level_l": 19}, SafetyViolation.TANK_LOW),
        ({"daily_remainder_l": 9}, SafetyViolation.DAILY_LIMIT),
        ({"moisture": None, "tank_level_l": None}, None),
    ],
)
def test_safety_rules(changes: dict, expected: SafetyViolation | None) -> None:
    safe = {
        "volume_l": 10,
        "max_single_volume_l": 50,
        "moisture": 60,
        "upper_limit": 80,
        "tank_level_l": 100,
        "reserve_l": 10,
        "daily_remainder_l": 30,
    }
    assert find_violation(**{**safe, **changes}) == expected


@pytest.mark.parametrize(
    ("actual_gain", "tank_drop", "expected"),
    [
        (9, 10, None),
        (0, 10, WateringAnomaly.LEAK),
        (0, 0, WateringAnomaly.CLOGGED_LINE),
        (0, None, WateringAnomaly.CLOGGED_LINE),
        (9, 0, WateringAnomaly.SENSOR_FAULT),
        (9, 40, WateringAnomaly.LEAK),
        (None, 10, None),
    ],
)
def test_watering_result(
    actual_gain: float | None, tank_drop: float | None, expected: WateringAnomaly | None
) -> None:
    result = classify_watering(volume_l=10, expected_gain=10, actual_gain=actual_gain, tank_drop_l=tank_drop)
    assert result == expected


# ------------------------------------------------------------------ periods
@pytest.mark.parametrize(
    ("period", "first_weekday", "expected"),
    [
        ("day", 1, date(2026, 1, 14)),
        ("week", 1, date(2026, 1, 12)),
        ("week", 7, date(2026, 1, 11)),
        ("month", 1, date(2026, 1, 1)),
        ("season", 1, date(2025, 12, 1)),
    ],
)
def test_period_start(period: str, first_weekday: int, expected: date) -> None:
    assert period_start(date(2026, 1, 14), period, first_weekday) == expected


def test_seasons() -> None:
    assert period_start(date(2026, 5, 31), "season") == date(2026, 3, 1)
    assert period_start(date(2026, 12, 1), "season") == date(2026, 12, 1)
