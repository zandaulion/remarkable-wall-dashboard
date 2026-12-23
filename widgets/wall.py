"""Large-type "wall" variants of the dashboard widgets, readable from a few metres.

They reuse the data code of the detailed widgets and only change the templates
(and a few sizes). Enable them in config.yaml with the `wall_*` types.
"""
from __future__ import annotations

from typing import Any

from core.svg_charts import weather_icon_svg
from core.widget import register_widget
from widgets.header import HeaderWidget
from widgets.outfit_advice import OutfitAdviceWidget
from widgets.thermostat_7d import Thermostat7dWidget
from widgets.weather_10d import Weather10dWidget


@register_widget
class WallHeader(HeaderWidget):
    widget_type = "wall_header"
    template = "widgets/wall_header.html"

    def fetch(self) -> dict[str, Any]:
        import time

        from core import sources

        # Alerts are shown on the house tiles instead
        self.options = {**self.options, "show_thermostat_alerts": False}
        data = super().fetch()
        # The tablet's own battery: a badge only when it needs charging soon
        tab = sources.tablet_status()
        fresh = time.time() - float(tab.get("reported_at", 0)) < 24 * 3600
        low = int(self.options.get("battery_warn_pct", 20))
        if fresh and tab.get("battery") is not None and tab["battery"] < low and tab.get("status") != "Charging":
            data["tablet_battery"] = int(tab["battery"])
        return data


@register_widget
class WallOutside(OutfitAdviceWidget):
    widget_type = "wall_outside"
    template = "widgets/wall_outside.html"

    def fetch(self) -> dict[str, Any]:
        data = super().fetch()
        data["chips"] = data["chips"][: int(self.options.get("max_chips", 3))]
        return data


@register_widget
class WallHouses(Thermostat7dWidget):
    widget_type = "wall_houses"
    template = "widgets/wall_houses.html"

    def fetch(self) -> dict[str, Any]:
        self.options = {"days": 2, "chart": "spark", **self.options, "mode": "grid"}
        
        return super().fetch()


@register_widget
class WallForecast(Weather10dWidget):
    widget_type = "wall_forecast"
    template = "widgets/wall_forecast.html"

    def fetch(self) -> dict[str, Any]:
        days = int(self.options.get("days", 5))
        self.options = {**self.options, "days": days}
        data = super().fetch()
        for i, loc in enumerate(data["forecasts"]):
            size = int(self.options.get("icon_size", 96)) if i == 0 else 56
            for d in loc["days"]:
                d["icon_svg"] = weather_icon_svg(d.get("icon", "cloud"), size=size)
        data["main"] = data["forecasts"][0] if data["forecasts"] else None
        if data["main"] and self.options.get("style") == "bars":
            _add_bars(data["main"])
        # Other places: today and tomorrow only
        data["others"] = [{**f, "days": f["days"][:2]} for f in data["forecasts"][1:]]
        return data


@register_widget
class WallOutsideCompact(OutfitAdviceWidget):
    """Outside now (icon, temperature, feels-like) without the advice text."""

    widget_type = "wall_outside_compact"
    template = "widgets/wall_outside_compact.html"

    def fetch(self) -> dict[str, Any]:
        data = super().fetch()
        data["cur_icon_svg"] = weather_icon_svg(data.get("cur_icon", "cloud"), size=int(self.options.get("icon_size", 110)))
        return data


def _add_bars(loc: dict[str, Any]) -> None:
    """Position each day's low-high bar on one scale shared by all days.

    Today's row also gets a dot at the current temperature.
    """
    days = loc["days"]
    try:
        now = float(str(loc.get("current_temp", "")).rstrip("°"))
    except ValueError:
        now = None
    lows = [d["lo"] for d in days] + ([now] if now is not None else [])
    highs = [d["hi"] for d in days] + ([now] if now is not None else [])
    lo, hi = min(lows), max(highs)
    span = max(hi - lo, 1)
    for i, d in enumerate(days):
        d["bar_left"] = round((d["lo"] - lo) / span * 100, 1)
        d["bar_width"] = round(max((d["hi"] - d["lo"]) / span * 100, 3), 1)
        if i == 0 and now is not None:
            d["now_pos"] = round((now - lo) / span * 100, 1)


# Wall pictograms: 48x48 grid, 3-unit strokes in currentColor (works on dark chips).
_PICTO = {
    "coat": (  # zipped winter jacket with collar
        '<path d="M17 6 L9 10 L4 24 L10 26 L13 19 V42 H35 V19 L38 26 L44 24 L39 10 L31 6 '
        'C29 10 19 10 17 6 Z"/><path d="M24 10 V42"/><path d="M17 6 L24 14 L31 6"/>'
        '<path d="M16 30 H20 M28 30 H32"/>'
    ),
    "boots": (  # boot with fur cuff and sole
        '<path d="M14 11 V38 H43 V36 C43 32 40 30 36 29 L27 26 V11"/>'
        '<path d="M12 5 H29 V11 H12 Z"/><path d="M14 42 H43"/><path d="M27 31 L31 32"/>'
    ),
    "hat": (  # beanie with pom-pom
        '<circle cx="24" cy="8" r="4"/><path d="M9 32 C9 19 15 12 24 12 C33 12 39 19 39 32"/>'
        '<rect x="7" y="32" width="34" height="9" rx="2"/><path d="M15 32 V41 M24 32 V41 M33 32 V41"/>'
    ),
    "scarf": (  # wrapped around the neck, two wide ends with fringe
        '<path d="M7 13 C7 5 41 5 41 13 C41 20 7 20 7 13 Z"/>'
        '<path d="M21 19 L19 39 H28 L29 19"/><path d="M30 18 L35 38 H43 L37 16"/>'
        '<path d="M20 43 V39 M23.5 43 V39 M27 43 V39 M36 42 V38 M39.5 42 V38"/>'
    ),
    "umbrella": (
        '<path d="M5 24 C5 13 14 6 24 6 C34 6 43 13 43 24 C40 21 36 21 33 24 '
        'C30 21 27 21 24 24 C21 21 18 21 15 24 C12 21 8 21 5 24 Z"/>'
        '<path d="M24 24 V38 C24 43 17 43 17 38"/><path d="M24 3 V6"/>'
    ),
    "wind": (
        '<path d="M5 17 H29 C34 17 35 10 31 9 C28 8 26 10 27 12"/>'
        '<path d="M5 25 H38 C43 25 44 32 40 33 C37 34 35 32 36 30"/>'
        '<path d="M5 33 H22 C27 33 28 40 24 41 C21 42 19 40 20 38"/>'
    ),
    "sun": (
        '<circle cx="24" cy="24" r="8"/><path d="M24 5 V10 M24 38 V43 M5 24 H10 M38 24 H43 '
        'M10.6 10.6 L14 14 M34 34 L37.4 37.4 M37.4 10.6 L34 14 M14 34 L10.6 37.4"/>'
    ),
    "glasses": (
        '<path d="M4 20 H44"/><path d="M6 20 C6 30 9 33 14 33 C19 33 21 29 21 20"/>'
        '<path d="M27 20 C27 29 29 33 34 33 C39 33 42 30 42 20"/><path d="M21 22 C23 20 25 20 27 22"/>'
    ),
    "layers": (  # sweater
        '<path d="M17 7 L8 12 L4 31 L10 32 L13 21 V41 H35 V21 L38 32 L44 31 L40 12 L31 7 '
        'C29 11 19 11 17 7 Z"/><path d="M13 36 H35"/><path d="M19 7 C21 9 27 9 29 7"/>'
    ),
}


_PICTO["sweater"] = _PICTO["layers"]  # the "layers" drawing is a sweater


def wall_picto(kind: str, size: int = 80) -> str:
    body = _PICTO.get(kind, _PICTO["coat"])
    return (
        f'<svg viewBox="0 0 48 48" width="{size}" height="{size}" fill="none" stroke="currentColor" '
        f'stroke-width="3" stroke-linecap="round" stroke-linejoin="round" '
        f'xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    )


@register_widget
class WallAdvice(OutfitAdviceWidget):
    """The dressing advice line with a row of large pictograms."""

    widget_type = "wall_advice"
    template = "widgets/wall_advice.html"

    def fetch(self) -> dict[str, Any]:
        data = super().fetch()
        # Tiles come most-important first; 5 is what fits one line at wall-readable size
        data["chips"] = data["chips"][: int(self.options.get("max_tiles", 5))]
        size = int(self.options.get("icon_size", 80))
        for chip in data["chips"]:
            kind = chip.get("kind", "coat")
            if kind == "sun" and "chelari" in chip["label"]:
                kind = "glasses"
            chip["big_icon"] = wall_picto(kind, size=size)
        return data


@register_widget
class WallPlaces(Thermostat7dWidget):
    """Small cards for the other places: indoor temperature, badges, today's weather there."""

    widget_type = "wall_places"
    template = "widgets/wall_places.html"

    def fetch(self) -> dict[str, Any]:
        from widgets.weather_10d import _fetch_open_meteo
        from core.svg_charts import wmo_info

        self.options = {"days": 1, **self.options, "chart": "spark", "mode": "grid", "spark_height": 10}
        data = super().fetch()
        tz_name = self.global_config.get("display", {}).get("timezone", "Europe/Bucharest")
        by_display = {
            (loc.get("display_name") or loc["name"]): loc for loc in self.global_config.get("locations", [])
        }
        for card in data["cards"]:
            loc = by_display.get(card["location"])
            card["today"] = None
            if not loc:
                continue
            try:
                raw = _fetch_open_meteo(float(loc["lat"]), float(loc["lon"]), 1, tz_name)
                d = raw.get("daily", {})
                _, icon = wmo_info((d.get("weather_code") or [None])[0])
                card["today"] = {
                    "icon_svg": weather_icon_svg(icon, size=44),
                    "hi": int(round((d.get("temperature_2m_max") or [0])[0])),
                    "lo": int(round((d.get("temperature_2m_min") or [0])[0])),
                }
            except Exception:
                pass  # indoor data still shows; outdoor line is simply left out
        return data

