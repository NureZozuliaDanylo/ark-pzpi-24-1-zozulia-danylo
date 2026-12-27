"""Texts of notifications and automatic tasks in the supported languages."""

from app.models import NotificationType, TaskType, WateringAnomaly

NOTIFICATION_TEXTS: dict[NotificationType, dict[str, str]] = {
    NotificationType.DRY_SOIL: {
        "uk": "Грядка «{bed}» пересихає: вологість {moisture} %, нижня межа {limit} %.",
        "en": "Bed '{bed}' is too dry: moisture is {moisture}%, the lower limit is {limit}%.",
    },
    NotificationType.LOW_TANK: {
        "uk": "Город «{garden}»: у баку залишилося {level}, резерв {reserve}. Поповніть бак.",
        "en": "Garden '{garden}': {level} left in the tank, the reserve is {reserve}. Refill the tank.",
    },
    NotificationType.LOW_LIGHT: {
        "uk": "Грядка «{bed}»: {day} було {hours} год яскравого світла, потрібно щонайменше {required} год.",
        "en": "Bed '{bed}': {hours} h of bright light on {day}, at least {required} h are required.",
    },
    NotificationType.STALE_DATA: {
        "uk": "Грядка «{bed}»: немає свіжих показників вологості. Перевірте датчик.",
        "en": "Bed '{bed}': there are no recent moisture readings. Check the sensor.",
    },
    NotificationType.DEVICE_OFFLINE: {
        "uk": "Пристрій «{device}» не виходить на зв'язок з {since}.",
        "en": "Device '{device}' has been offline since {since}.",
    },
    NotificationType.WATERING_ANOMALY: {
        "uk": "Грядка «{bed}», полив {volume} о {started}: {anomaly}.",
        "en": "Bed '{bed}', watering of {volume} at {started}: {anomaly}.",
    },
    NotificationType.TASK_REMINDER: {
        "uk": "Нагадування: задачу «{task}» потрібно виконати до {due}.",
        "en": "Reminder: the task '{task}' is due by {due}.",
    },
    NotificationType.TASK_OVERDUE: {
        "uk": "Задачу «{task}» не виконано вчасно, термін сплив {due}.",
        "en": "The task '{task}' is overdue since {due}.",
    },
}

ANOMALY_TEXTS: dict[WateringAnomaly, dict[str, str]] = {
    WateringAnomaly.LEAK: {
        "uk": "можливий витік, вода не дійшла до грядки",
        "en": "possible leak, water did not reach the bed",
    },
    WateringAnomaly.CLOGGED_LINE: {
        "uk": "вологість не зросла, можливе засмічення лінії або несправність насоса",
        "en": "moisture did not rise, the line may be clogged or the pump may be faulty",
    },
    WateringAnomaly.SENSOR_FAULT: {
        "uk": "рівень води в баку не змінився, перевірте датчик рівня",
        "en": "the tank level did not change, check the level sensor",
    },
}

# Titles of tasks that the system creates itself.
TASK_TITLES: dict[TaskType, dict[str, str]] = {
    TaskType.INSPECT_BED: {"uk": "Оглянути грядку «{name}»", "en": "Inspect the bed '{name}'"},
    TaskType.REFILL_TANK: {"uk": "Поповнити бак: {name}", "en": "Refill the tank: {name}"},
    TaskType.CHECK_SENSOR: {"uk": "Перевірити датчик: {name}", "en": "Check the sensor: {name}"},
}
