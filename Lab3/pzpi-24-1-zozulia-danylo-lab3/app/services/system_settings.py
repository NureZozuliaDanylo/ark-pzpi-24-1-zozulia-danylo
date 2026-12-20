"""System parameters that administrators change without restarting the server."""

from collections.abc import Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.core.errors import InvalidValueError, NotFoundError
from app.models import SystemSetting, User
from app.repositories import SystemSettingRepository
from app.schemas.admin import SettingRead
from app.services.base import BaseService


def parameter(default: float, low: float, high: float, uk: str, en: str) -> Any:
    """Parameter with the allowed range and a description in two languages."""
    return Field(default=default, ge=low, le=high, json_schema_extra={"uk": uk, "en": en})


class SystemParameters(BaseModel):
    """Default values, allowed ranges and descriptions of all system parameters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    max_single_volume_l: float = parameter(
        50, 1, 1000, "Найбільший об'єм одного поливу, л", "Maximum volume of one watering, L"
    )
    min_dose_l: float = parameter(
        0.5, 0, 10, "Найменша доза, заради якої вмикається насос, л", "Minimum dose that starts the pump, L"
    )
    median_window: int = parameter(
        5, 1, 25, "Вікно медіанного фільтра, показників", "Window of the median filter, readings"
    )
    ema_alpha: float = parameter(
        0.4, 0.05, 1, "Коефіцієнт експоненційного згладжування", "Exponential smoothing factor"
    )
    forecast_window_h: int = parameter(
        48, 6, 168, "Період даних для прогнозу пересихання, год", "Data period for the drying forecast, h"
    )
    forecast_min_points: int = parameter(
        6, 3, 100, "Найменша кількість показників для прогнозу", "Minimum number of readings for the forecast"
    )
    forecast_horizon_h: int = parameter(
        12, 1, 72, "За скільки годин попереджати про пересихання", "Hours of advance warning about dry soil"
    )
    measurement_max_age_h: int = parameter(
        3, 1, 48, "Показник вважається застарілим через, год", "A reading becomes stale after, h"
    )
    light_threshold_lux: int = parameter(
        10_000, 100, 100_000, "Поріг яскравого світла, лк", "Threshold of bright light, lux"
    )
    watering_check_delay_min: int = parameter(
        60, 5, 720, "Затримка перевірки результату поливу, хв", "Delay of the watering result check, min"
    )
    command_ttl_h: int = parameter(
        6, 1, 72, "Термін очікування виконання команди, год", "Time to wait for a command to complete, h"
    )
    device_offline_min: int = parameter(
        60, 5, 1440, "Пристрій поза мережею через, хв", "A device is offline after, min"
    )
    task_reminder_h: int = parameter(
        2, 1, 48, "Нагадувати про задачу за, год", "Remind about a task in advance, h"
    )
    task_escalation_h: int = parameter(
        12,
        1,
        168,
        "Повідомляти власника про прострочення через, год",
        "Report an overdue task to owners after, h",
    )
    scheduler_interval_s: int = parameter(
        300, 10, 3600, "Інтервал роботи планувальника, с", "Interval of the scheduler, s"
    )
    backup_interval_h: int = parameter(
        24,
        0,
        720,
        "Інтервал автоматичних резервних копій, год (0 – вимкнено)",
        "Backup interval, h (0 is off)",
    )
    backup_keep_count: int = parameter(
        10, 1, 100, "Скільки резервних копій зберігати", "Number of backups to keep"
    )


class SystemSettingsService(BaseService):
    def __init__(self, session: Session) -> None:
        super().__init__(session)
        self.settings = SystemSettingRepository(session)

    def current(self) -> SystemParameters:
        """Defaults from the code overridden by the values from the database."""
        overrides = {item.key: item.value for item in self.settings.list_all()}
        # A parameter removed from the code must not break the server.
        known = {key: value for key, value in overrides.items() if key in SystemParameters.model_fields}
        return SystemParameters(**known)

    def list_settings(self, locale: str) -> list[SettingRead]:
        changed = {item.key: item for item in self.settings.list_all()}
        values = self.current().model_dump()
        return [
            SettingRead(
                key=key,
                value=values[key],
                default=field.default,
                minimum=next(item.ge for item in field.metadata if hasattr(item, "ge")),
                maximum=next(item.le for item in field.metadata if hasattr(item, "le")),
                description=field.json_schema_extra[locale],
                updated_at=changed[key].updated_at if key in changed else None,
            )
            for key, field in SystemParameters.model_fields.items()
        ]

    def change(self, actor: User, values: Mapping[str, Any]) -> None:
        """Validate and save the given parameters; either all of them are saved or none."""
        unknown = set(values) - set(SystemParameters.model_fields)
        if unknown:
            raise InvalidValueError(", ".join(sorted(unknown)))
        before = self.current()
        try:
            after = SystemParameters(**{**before.model_dump(), **values})
        except ValidationError as error:
            raise InvalidValueError(", ".join(str(item["loc"][0]) for item in error.errors())) from error
        for key in values:
            old_value, new_value = getattr(before, key), getattr(after, key)
            if old_value != new_value:
                self.settings.save(key, new_value, actor.id)
                self.audit(actor, "setting.change", "system_setting", key, old=old_value, new=new_value)
        self.commit()

    def reset(self, actor: User, key: str) -> None:
        """Return the parameter to its default value."""
        if key not in SystemParameters.model_fields:
            raise NotFoundError("system_setting")
        stored: SystemSetting | None = self.settings.find(key)
        if stored is not None:
            self.settings.delete(stored)
            self.audit(actor, "setting.reset", "system_setting", key, old=stored.value)
        self.commit()
