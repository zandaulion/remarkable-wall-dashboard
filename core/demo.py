"""Invented data for demo mode (DASHBOARD_DEMO=1): no network, nothing personal.

Used for the README screenshot and by the tests. Everything is generated
relative to "now" and seeded, so a render is repeatable within the same hour.
"""
from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta, timezone
from typing import Any

# --- thermostat -------------------------------------------------------------
# location -> (base temp, swing, has thermostat, setpoint, humidity, battery)
_PLACES = {
    "Home": (21.0, 0.8, True, 21.5, None, None),
    "Flat": (19.5, 0.6, False, None, 41, 80),
    "Cabin": (4.2, 0.6, True, 7.0, None, None),
    "Seaside": (12.5, 1.5, False, None, 63, 12),
}
_THRESHOLDS = {"cold_c": 5.0, "hot_c": 30.0, "stuck_hours": 6.0, "silent_minutes": 90, "battery_pct": 15.0}


def _series(location: str, hours: int, step_min: int = 10) -> list[dict[str, Any]]:
    base, swing, has_tstat, sp, hum, bat = _PLACES[location]
    rnd = random.Random(f"{location}-{date.today()}")
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    now -= timedelta(minutes=now.minute % step_min)
    out = []
    for i in range(hours * 60 // step_min, -1, -1):
        ts = now - timedelta(minutes=i * step_min)
        local_h = (ts.hour + 2) % 24
        daily = math.sin((local_h - 9) / 24 * 2 * math.pi)
        temp = base + swing * daily + rnd.uniform(-0.15, 0.15)
        heating = bool(has_tstat and sp is not None and temp < sp - 0.2)
        out.append({
            "ts": ts.isoformat(),
            "location": location,
            "temperature": round(temp, 1),
            "humidity": hum,
            "setpoint": sp,
            "status": ("On" if heating else "Off") if has_tstat else "Online",
            "battery": bat,
        })
    return out


def thermo_history(location: str, hours: int) -> list[dict[str, Any]]:
    return _series(location, hours) if location in _PLACES else []


def thermo_now() -> dict[str, Any]:
    rows = []
    for loc in _PLACES:
        last = dict(_series(loc, 1)[-1])
        last.update({"room": "Living Room", "device": "demo", "age_minutes": 4,
                     "offline": False, "stale": False})
        rows.append(last)
    return {"readings": rows, "default_location": "Home", "thresholds": _THRESHOLDS}


# --- weather ----------------------------------------------------------------
_CODES = [1, 2, 3, 3, 61, 71, 2, 0, 3, 80]


def open_meteo(params: dict[str, Any]) -> dict[str, Any]:
    lat = float(params.get("latitude", 44.4))
    rnd = random.Random(f"{lat:.2f}-{date.today()}")
    base = 2.0 - (lat - 44.0) * 4  # colder further north / in the mountains
    out: dict[str, Any] = {}
    if "current" in params:
        out["current"] = {"temperature_2m": round(base, 1), "apparent_temperature": round(base - 4, 1),
                          "wind_speed_10m": 9.0, "weather_code": 2}
    if "hourly" in params:
        start = datetime.now().replace(minute=0, second=0, microsecond=0)
        hours = [start + timedelta(hours=h) for h in range(48)]
        def f(h: datetime) -> float:
            return base + 3 * math.sin((h.hour - 9) / 24 * 2 * math.pi)
        out["hourly"] = {
            "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
            "temperature_2m": [round(f(h), 1) for h in hours],
            "apparent_temperature": [round(f(h) - 4, 1) for h in hours],
            "precipitation_probability": [45 if 14 <= h.hour <= 18 else 10 for h in hours],
            "precipitation": [0.0] * 48,
            "rain": [0.4 if 15 <= h.hour <= 17 else 0.0 for h in hours],
            "snowfall": [0.0] * 48,
            "wind_speed_10m": [12.0] * 48,
            "wind_gusts_10m": [25.0] * 48,
            "uv_index": [1.0] * 48,
            "weather_code": [3] * 48,
        }
    if "daily" in params:
        n = int(params.get("forecast_days", 5))
        days = [date.today() + timedelta(days=d) for d in range(n)]
        out["daily"] = {
            "time": [d.isoformat() for d in days],
            "weather_code": [_CODES[i % len(_CODES)] for i in range(n)],
            "temperature_2m_max": [round(base + 3 + rnd.uniform(-2, 2)) for _ in days],
            "temperature_2m_min": [round(base - 4 + rnd.uniform(-2, 2)) for _ in days],
            "precipitation_probability_max": [rnd.choice([5, 10, 40, 70]) for _ in days],
            "precipitation_sum": [0.0] * n,
        }
    return out


# --- calendar -----------------------------------------------------------------
_EVENTS = [  # (day offset, "HH:MM" or None for all-day, title)
    (0, None, "Ziua bunicii"),
    (0, "18:30", "Ședința cu părinții"),
    (1, "08:30", "Dentist"),
    (1, "17:00", "Înot"),
    (2, "10:00", "Piață"),
    (2, "19:00", "Cină la prieteni"),
    (3, "09:00", "Mecanic"),
    (3, "12:30", "Prânz cu colegii"),
    (3, "18:00", "Concert"),
]


def ics(_url: str) -> bytes:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//remarkable-wall-dashboard//demo//EN"]
    today = date.today()
    for i, (off, hhmm, title) in enumerate(_EVENTS):
        d = today + timedelta(days=off)
        lines += ["BEGIN:VEVENT", f"UID:demo-{i}@example.com", f"SUMMARY:{title}"]
        if hhmm is None:
            lines += [f"DTSTART;VALUE=DATE:{d:%Y%m%d}", f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}"]
        else:
            # far enough ahead that "today" events are not filtered out as past
            start = f"{d:%Y%m%d}T{hhmm.replace(':', '')}00"
            lines += [f"DTSTART;TZID=Europe/Bucharest:{start}",
                      f"DTEND;TZID=Europe/Bucharest:{d:%Y%m%d}T235900" if off == 0 else
                      f"DTEND;TZID=Europe/Bucharest:{start[:-6]}{int(hhmm[:2]) + 1:02d}{hhmm[3:]}00"]
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines).encode()


# --- tablet ---------------------------------------------------------------------
def tablet_status() -> dict[str, Any]:
    import os
    import time

    level = int(os.environ.get("DASHBOARD_DEMO_BATTERY", "64"))
    return {"battery": level, "status": "Discharging", "reported_at": int(time.time()) - 600}
