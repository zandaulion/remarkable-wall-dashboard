"""Romanian localization helpers (dates, location labels, room names)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

WEEKDAYS_FULL = [
    "Luni",
    "Marți",
    "Miercuri",
    "Joi",
    "Vineri",
    "Sâmbătă",
    "Duminică",
]

WEEKDAYS_SHORT = [
    "Lun",
    "Mar",
    "Mie",
    "Joi",
    "Vin",
    "Sâm",
    "Dum",
]

MONTHS_SHORT = [
    "ian",
    "feb",
    "mar",
    "apr",
    "mai",
    "iun",
    "iul",
    "aug",
    "sep",
    "oct",
    "nov",
    "dec",
]

ROOM_LABELS = {
    "Living Room": "Sufragerie",
    "Bedroom": "Dormitor",
    "Kitchen": "Bucătărie",
    "Bathroom": "Baie",
    "Hallway": "Hol",
    "Office": "Birou",
}


def weekday_full(dt: datetime) -> str:
    return WEEKDAYS_FULL[dt.weekday()]


def weekday_short(dt: datetime) -> str:
    return WEEKDAYS_SHORT[dt.weekday()]


def format_date_ro(dt: datetime) -> str:
    return f"{dt.day} {MONTHS_SHORT[dt.month - 1]} {dt.year}"


def location_display_name(name: str, global_config: dict[str, Any]) -> str:
    for loc in global_config.get("locations", []):
        if loc.get("name") == name:
            return loc.get("display_name") or name
    return name


def room_display_name(room: str | None) -> str:
    if not room:
        return ""
    return ROOM_LABELS.get(room, room)
