"""State of the running server process that is shown in the monitoring."""

from dataclasses import dataclass, field
from datetime import datetime

from app.core.timeutils import utc_now
from app.schemas.admin import CycleResult


@dataclass
class RuntimeState:
    started_at: datetime = field(default_factory=utc_now)
    last_cycle: CycleResult | None = None


runtime = RuntimeState()
