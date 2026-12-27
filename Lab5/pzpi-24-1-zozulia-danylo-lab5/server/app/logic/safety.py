"""Safety rules that are checked before every watering."""

from enum import StrEnum

# Reject reason of a command that the device did not complete in time.
EXPIRED = "expired"


class SafetyViolation(StrEnum):
    VOLUME_TOO_BIG = "volume_too_big"
    BED_IS_WET = "bed_is_wet"
    TANK_LOW = "tank_low"
    DAILY_LIMIT = "daily_limit"


def find_violation(
    *,
    volume_l: float,
    max_single_volume_l: float,
    moisture: float | None,
    upper_limit: float | None,
    tank_level_l: float | None,
    reserve_l: float,
    daily_remainder_l: float,
) -> SafetyViolation | None:
    """Return the first broken rule or None if the watering is safe; unknown values are not checked."""
    if volume_l > max_single_volume_l:
        return SafetyViolation.VOLUME_TOO_BIG
    if moisture is not None and upper_limit is not None and moisture >= upper_limit:
        return SafetyViolation.BED_IS_WET
    if tank_level_l is not None and tank_level_l - volume_l < reserve_l:
        return SafetyViolation.TANK_LOW
    if volume_l > daily_remainder_l:
        return SafetyViolation.DAILY_LIMIT
    return None
