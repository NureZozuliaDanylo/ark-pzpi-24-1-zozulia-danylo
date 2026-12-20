"""Distribution of a limited water volume between beds."""

from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class WaterDemand:
    """Need of one bed: required volume and the weight of its claim for water."""

    bed_id: int
    need_l: float
    deficit: float  # percent of moisture missing to the target
    priority: int

    @property
    def weight(self) -> float:
        return self.deficit * self.priority


def available_water_l(
    *, daily_limit_l: float, used_today_l: float, tank_level_l: float | None, reserve_l: float
) -> float:
    """Water that may be spent now: the smaller of the daily remainder and the tank without the reserve.

    tank_level_l is None when water comes from a tap or the level is unknown.
    """
    daily_remainder = daily_limit_l - used_today_l
    if tank_level_l is None:
        return max(daily_remainder, 0)
    return max(min(daily_remainder, tank_level_l - reserve_l), 0)


def distribute_water(demands: Sequence[WaterDemand], available_l: float) -> dict[int, float]:
    """Divide water in proportion to the weighted deficit (deficit * crop priority).

    A bed never receives more than it needs. Water that such beds do not take is
    divided again between the others, until every remaining share is below the need.
    """
    allocation = {demand.bed_id: 0.0 for demand in demands}
    active = [demand for demand in demands if demand.need_l > 0 and demand.weight > 0]
    remaining = available_l
    while active and remaining > 0:
        total_weight = sum(demand.weight for demand in active)
        share_per_weight = remaining / total_weight
        satisfied = [demand for demand in active if demand.need_l <= share_per_weight * demand.weight]
        if not satisfied:
            for demand in active:
                allocation[demand.bed_id] = share_per_weight * demand.weight
            break
        for demand in satisfied:
            allocation[demand.bed_id] = demand.need_l
            remaining -= demand.need_l
        active = [demand for demand in active if demand not in satisfied]
    return allocation
