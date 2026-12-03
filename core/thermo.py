"""Thermostat data via the thermostat app's API (see core/sources.py).

Sensor state (offline, stale, age) is computed by the thermostat itself, with
the same rules as its alerts, so the wall and the phone never disagree.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from core import sources


def parse_iso_utc(ts_str: str | None) -> datetime | None:
    if not ts_str:
        return None
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def latest() -> tuple[list[dict[str, Any]], dict[str, float]]:
    now = sources.thermo_now()
    return now.get("readings", []), now.get("thresholds", {})


def history(hours: int, locations: list[str]) -> dict[str, list[dict[str, Any]]]:
    return {loc: sources.thermo_history(loc, hours) for loc in locations}


def age_label(minutes: float | None) -> str:
    m = float(minutes or 0)
    return f"{int(m // 60)}h" if m >= 120 else f"{int(m)}m"


def evaluate_alerts(
    rows: list[dict[str, Any]],
    thresholds: dict[str, float],
    display_names: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Short Romanian alert pills: cold, low battery, silent sensor."""
    names = display_names or {}
    cold_c = float(thresholds.get("cold_c", 5.0))
    battery_pct = float(thresholds.get("battery_pct", 15.0))
    alerts: list[dict[str, Any]] = []
    for r in rows:
        loc = names.get(r["location"], r["location"])
        temp, bat = r.get("temperature"), r.get("battery")
        if temp is not None and temp < cold_c:
            alerts.append({"level": "critical", "kind": "COLD", "location": loc,
                           "label": f"FRIG · {loc} {temp:.1f}°"})
        if bat is not None and bat <= battery_pct:
            alerts.append({"level": "warning", "kind": "BATTERY", "location": loc,
                           "label": f"BAT · {loc} {int(round(bat))}%"})
        if r.get("stale"):
            alerts.append({"level": "warning", "kind": "STALE", "location": loc,
                           "label": f"INACTIV · {loc} {age_label(r.get('age_minutes'))}"})
    alerts.sort(key=lambda a: (0 if a["level"] == "critical" else 1, a["location"]))
    return alerts
