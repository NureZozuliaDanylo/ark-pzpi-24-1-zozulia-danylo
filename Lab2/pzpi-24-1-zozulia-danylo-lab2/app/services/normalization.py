"""Conversion of raw sensor values into physical quantities."""

from app.models import Sensor, SensorType

PERCENT_MIN = 0.0
PERCENT_MAX = 100.0


def moisture_percent(raw_value: float, calib_dry: float, calib_wet: float) -> float:
    """Convert a raw capacitive sensor value into soil moisture in percent.

    Two-point linear calibration: calib_dry is the reading in dry air (0 %),
    calib_wet is the reading in water (100 %). Capacitive sensors give a lower
    value in wet soil, so the formula works for either order of the points.
    The result is limited to the 0..100 range.
    """
    percent = (calib_dry - raw_value) / (calib_dry - calib_wet) * PERCENT_MAX
    return round(min(max(percent, PERCENT_MIN), PERCENT_MAX), 2)


def normalize_reading(sensor: Sensor, raw_value: float) -> float:
    """Return the normalized value of a reading according to the sensor type."""
    dry, wet = sensor.calib_dry, sensor.calib_wet
    if sensor.type == SensorType.SOIL_MOISTURE and dry is not None and wet is not None and dry != wet:
        return moisture_percent(raw_value, dry, wet)
    # Light (lux) and water level (liters) are already converted by the device.
    return raw_value
