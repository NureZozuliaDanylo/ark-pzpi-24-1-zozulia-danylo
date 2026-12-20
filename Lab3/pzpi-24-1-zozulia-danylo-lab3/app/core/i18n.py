"""Internationalization: locales, date formats, measurement units and alphabetical order."""

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from app.models import UnitSystem

LITERS_PER_GALLON = 3.785411784
SQUARE_FEET_PER_M2 = 10.7639104167


@dataclass(frozen=True)
class LocaleInfo:
    """Regional conventions that clients need to display data and to set up input fields."""

    code: str
    name: str
    text_direction: str  # ltr or rtl; input fields must follow it
    date_format: str
    datetime_format: str
    first_weekday: int  # ISO number: 1 is Monday, 7 is Sunday


LOCALES: dict[str, LocaleInfo] = {
    "uk": LocaleInfo("uk", "Українська", "ltr", "%d.%m.%Y", "%d.%m.%Y %H:%M", 1),
    "en": LocaleInfo("en", "English", "ltr", "%m/%d/%Y", "%m/%d/%Y %I:%M %p", 7),
}

UKRAINIAN_ALPHABET = "абвгґдеєжзиіїйклмнопрстуфхцчшщьюя"
# Ukrainian letters go in the order of the alphabet: by code points "ґ", "є", "і", "ї" would be last.
_UKRAINIAN_ORDER = {letter: chr(0x0430 + index) for index, letter in enumerate(UKRAINIAN_ALPHABET)}


def collation_key(text: str, locale: str) -> str:
    """Key for sorting strings by the rules of the language, ignoring the case."""
    folded = text.casefold()
    if locale == "uk":
        return "".join(_UKRAINIAN_ORDER.get(char, char) for char in folded)
    return folded


def format_datetime(value: datetime, locale: str, timezone: str) -> str:
    """Local date and time in the format of the language."""
    return value.astimezone(ZoneInfo(timezone)).strftime(LOCALES[locale].datetime_format)


def format_date(value: date, locale: str) -> str:
    return value.strftime(LOCALES[locale].date_format)


def format_number(value: float, locale: str) -> str:
    """Number with the decimal separator of the language."""
    number = f"{value:g}"
    return number.replace(".", ",") if locale == "uk" else number


@dataclass(frozen=True)
class Units:
    """Conversion of stored metric values to the units of the user."""

    system: UnitSystem

    @property
    def volume(self) -> str:
        return "l" if self.system == UnitSystem.METRIC else "gal"

    @property
    def area(self) -> str:
        return "m2" if self.system == UnitSystem.METRIC else "ft2"

    def volume_value(self, liters: float) -> float:
        return round(liters if self.system == UnitSystem.METRIC else liters / LITERS_PER_GALLON, 2)

    def volume_per_area(self, liters_per_m2: float) -> float:
        if self.system == UnitSystem.METRIC:
            return round(liters_per_m2, 2)
        return round(liters_per_m2 / LITERS_PER_GALLON / SQUARE_FEET_PER_M2, 4)

    def format_volume(self, liters: float, locale: str) -> str:
        """Volume with the unit name and the decimal separator of the language."""
        labels = {"uk": {"l": "л", "gal": "гал"}, "en": {"l": "L", "gal": "gal"}}
        return f"{format_number(self.volume_value(liters), locale)} {labels[locale][self.volume]}"
