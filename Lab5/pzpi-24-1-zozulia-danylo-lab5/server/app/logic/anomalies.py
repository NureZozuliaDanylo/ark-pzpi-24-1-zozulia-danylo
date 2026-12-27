"""Check of the watering result: did water leave the tank and did it reach the bed."""

from app.models import WateringAnomaly

# Moisture must rise by at least this part of the calculated gain.
MIN_GAIN_SHARE = 0.3
# A smaller calculated gain is comparable to the noise of the sensor and is not judged.
MIN_JUDGED_GAIN = 2.0
# The tank must lose between these parts of the watering volume.
MIN_DROP_SHARE = 0.5
MAX_DROP_SHARE = 1.5
# Error of the level sensor, liters.
LEVEL_TOLERANCE_L = 2.0


def classify_watering(
    *, volume_l: float, expected_gain: float, actual_gain: float | None, tank_drop_l: float | None
) -> WateringAnomaly | None:
    """Compare the actual effect of watering with the expected one.

    moisture rose | tank dropped | conclusion
    yes           | yes          | no anomaly
    no            | yes          | leak: water did not reach the bed
    no            | no or unknown| clogged line or a pump failure
    yes           | no           | fault of the level sensor
    any           | too much     | leak
    """
    if tank_drop_l is not None and tank_drop_l > volume_l * MAX_DROP_SHARE + LEVEL_TOLERANCE_L:
        return WateringAnomaly.LEAK
    if actual_gain is None or expected_gain < MIN_JUDGED_GAIN:
        return None
    moisture_rose = actual_gain >= expected_gain * MIN_GAIN_SHARE
    if tank_drop_l is None:
        return None if moisture_rose else WateringAnomaly.CLOGGED_LINE
    tank_dropped = tank_drop_l + LEVEL_TOLERANCE_L >= volume_l * MIN_DROP_SHARE and tank_drop_l > 0
    if moisture_rose:
        return None if tank_dropped else WateringAnomaly.SENSOR_FAULT
    return WateringAnomaly.LEAK if tank_dropped else WateringAnomaly.CLOGGED_LINE
