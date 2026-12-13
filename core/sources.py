"""Every external data source in one place.

Widgets never open a URL themselves; they call these functions. That keeps
credentials out of widget code and lets demo mode (and the tests) swap all of
them for generated data with one switch: DASHBOARD_DEMO=1.
"""
from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "remarkable-wall-dashboard/1.0"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"


def demo_mode() -> bool:
    return os.environ.get("DASHBOARD_DEMO", "").strip() not in ("", "0", "false")


def _get(url: str, headers: dict[str, str] | None = None, timeout: int = 15) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


# --- weather (Open-Meteo, no key) ------------------------------------------
def open_meteo(params: dict[str, Any]) -> dict[str, Any]:
    if demo_mode():
        from core import demo
        return demo.open_meteo(params)
    return json.loads(_get(f"{OPEN_METEO_URL}?{urllib.parse.urlencode(params)}"))


# --- calendars (secret iCal addresses) --------------------------------------
def ics(url: str) -> bytes:
    if demo_mode():
        from core import demo
        return demo.ics(url)
    return _get(url, timeout=20)


def calendar_urls() -> list[tuple[str, str]]:
    """CALENDAR_ICS_URLS="Label|https://... Label2|https://..." (labels optional)."""
    if demo_mode():
        return [("", "demo:")]
    out = []
    for item in os.environ.get("CALENDAR_ICS_URLS", "").split():
        label, _, url = item.rpartition("|")
        out.append((label, url))
    return out


# --- thermostat (https://github.com/zandaulion/thermostat API) --------------
def _thermo(path: str) -> Any:
    api = os.environ.get("THERMO_API", "").rstrip("/")
    token = os.environ.get("THERMO_DEVICE_TOKEN", "").strip()
    if not api or not token:
        raise RuntimeError("THERMO_API / THERMO_DEVICE_TOKEN not set (run deploy/thermo-pair.sh)")
    return json.loads(_get(api + path, headers={"Cookie": f"th_device={token}"}))


def thermo_now() -> dict[str, Any]:
    """{"readings": [...with offline/stale/age_minutes], "thresholds": {...}}"""
    if demo_mode():
        from core import demo
        return demo.thermo_now()
    return _thermo("/api/now")


def thermo_history(location: str, hours: int) -> list[dict[str, Any]]:
    if demo_mode():
        from core import demo
        return demo.thermo_history(location, hours)
    q = urllib.parse.urlencode({"location": location, "hours": hours})
    return _thermo(f"/api/history?{q}")["points"]


# --- the tablet's own status (battery), as last reported to serve.py --------
def tablet_status() -> dict[str, Any]:
    """{"battery": int, "status": "Discharging", "reported_at": epoch} or {}."""
    if demo_mode():
        from core import demo
        return demo.tablet_status()
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    out = Path(os.environ.get("DASHBOARD_OUTPUT_DIR") or root / "output")
    try:
        return json.loads((out / "tablet.json").read_text())
    except (OSError, ValueError):
        return {}
