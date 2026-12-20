"""Initial reference data: crop profiles with recommended soil moisture."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CropProfile

# code, name_uk, name_en, moisture_min %, moisture_max %, root depth m, priority, light hours per day
DEFAULT_CROP_PROFILES: tuple[tuple[str, str, str, float, float, float, int, float], ...] = (
    ("tomato", "Томат", "Tomato", 60, 80, 0.30, 3, 8),
    ("cucumber", "Огірок", "Cucumber", 70, 85, 0.25, 3, 7),
    ("pepper", "Перець", "Pepper", 60, 80, 0.30, 3, 8),
    ("potato", "Картопля", "Potato", 60, 75, 0.35, 2, 6),
    ("carrot", "Морква", "Carrot", 55, 75, 0.30, 2, 6),
    ("cabbage", "Капуста", "Cabbage", 70, 85, 0.30, 2, 6),
    ("strawberry", "Полуниця", "Strawberry", 60, 80, 0.20, 2, 7),
    ("lettuce", "Салат", "Lettuce", 65, 85, 0.15, 1, 4),
    ("herbs", "Пряні трави", "Herbs", 45, 65, 0.15, 1, 5),
)


def seed_crop_profiles(session: Session) -> int:
    """Insert default crop profiles that are not in the database yet."""
    existing_codes = set(session.scalars(select(CropProfile.code)).all())
    new_profiles = [
        CropProfile(
            code=code,
            name_uk=name_uk,
            name_en=name_en,
            moisture_min=low,
            moisture_max=high,
            root_depth_m=depth,
            priority=priority,
            light_hours_min=light_hours,
        )
        for code, name_uk, name_en, low, high, depth, priority, light_hours in DEFAULT_CROP_PROFILES
        if code not in existing_codes
    ]
    session.add_all(new_profiles)
    session.commit()
    return len(new_profiles)
