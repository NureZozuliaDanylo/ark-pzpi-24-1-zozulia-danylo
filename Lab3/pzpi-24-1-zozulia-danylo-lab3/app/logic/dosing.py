"""Water dose of a bed and its division into pump pulses."""

import math
from collections.abc import Mapping
from dataclasses import dataclass

from app.models import SoilType

LITERS_PER_M3 = 1000
PERCENT = 100
SECONDS_PER_MINUTE = 60


@dataclass(frozen=True)
class SoilAbsorption:
    """How much water the soil takes at once without runoff and how long it soaks."""

    layer_mm: float  # 1 mm of water on 1 m2 equals 1 liter
    pause_s: int


SOIL_ABSORPTION: Mapping[SoilType, SoilAbsorption] = {
    SoilType.SAND: SoilAbsorption(layer_mm=10, pause_s=300),
    SoilType.LOAM: SoilAbsorption(layer_mm=5, pause_s=900),
    SoilType.CLAY: SoilAbsorption(layer_mm=3, pause_s=1800),
}


@dataclass(frozen=True)
class PulsePlan:
    """Cycle-and-soak watering: several short pulses with pauses between them."""

    count: int
    pulse_s: int
    pause_s: int

    @property
    def pump_s(self) -> int:
        return self.count * self.pulse_s


def water_dose_l(moisture: float, target: float, root_depth_m: float, area_m2: float) -> float:
    """Volume that raises soil moisture to the target: V = (target - moisture) * depth * area * 1000.

    Moisture is volumetric and is given in percent; a bed that is wet enough needs no water.
    """
    deficit = max(target - moisture, 0) / PERCENT
    return deficit * root_depth_m * area_m2 * LITERS_PER_M3


def expected_moisture_gain(volume_l: float, root_depth_m: float, area_m2: float) -> float:
    """Inverse task: by how many percent the given volume raises the moisture of the bed."""
    return volume_l / (root_depth_m * area_m2 * LITERS_PER_M3) * PERCENT


def split_into_pulses(volume_l: float, area_m2: float, soil: SoilType, pump_flow_lpm: float) -> PulsePlan:
    """Divide the volume into equal pulses that the soil absorbs without runoff."""
    absorption = SOIL_ABSORPTION[soil]
    count = max(math.ceil(round(volume_l / (absorption.layer_mm * area_m2), 6)), 1)
    pump_s = volume_l / pump_flow_lpm * SECONDS_PER_MINUTE
    return PulsePlan(
        count=count,
        pulse_s=max(round(pump_s / count), 1),
        pause_s=absorption.pause_s if count > 1 else 0,
    )
