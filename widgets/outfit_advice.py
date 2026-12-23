"""Dressing recommendations for going out at a chosen location (default: Home).

Uses Open-Meteo current + upcoming hourly forecast (temperature, feels-like,
wind, gusts, precipitation, snow, UV) so advice accounts for both stepping out
now and temperature drops or rain/snow over the next several hours.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from core import sources
from core.i18n import location_display_name
from core.svg_charts import weather_icon_svg, wmo_info
from core.widget import BaseWidget, register_widget



def _fetch_hourly(lat: float, lon: float, tz_name: str) -> dict[str, Any]:
    return sources.open_meteo(
        {
            "latitude": f"{lat:.4f}",
            "longitude": f"{lon:.4f}",
            "current": "temperature_2m,apparent_temperature,wind_speed_10m,weather_code",
            "hourly": (
                "temperature_2m,apparent_temperature,precipitation_probability,"
                "precipitation,rain,snowfall,wind_speed_10m,wind_gusts_10m,uv_index,weather_code"
            ),
            "forecast_days": 2,
            "timezone": tz_name,
        }
    )


def _chip_icon(kind: str, size: int = 15) -> str:
    """Monochrome SVG icons for outfit chips (18x18 grid, scales cleanly)."""
    s = f'<svg viewBox="0 0 18 18" width="{size}" height="{size}" style="flex-shrink:0;" xmlns="http://www.w3.org/2000/svg">'
    icons = {
        "coat": (
            '<path d="M6 2.5L3 5v9.5h3.5V9h5v5.5H15V5l-3-2.5L9 5 6 2.5z" '
            'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
        ),
        "hat": (
            '<path d="M4 11.5a5 5 0 0 1 10 0v2H4v-2z" fill="none" stroke="currentColor" stroke-width="1.7"/>'
            '<circle cx="9" cy="4.2" r="1.5" fill="currentColor"/>'
            '<line x1="3" y1="13.5" x2="15" y2="13.5" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>'
        ),
        "scarf": (
            '<rect x="3.5" y="4.5" width="11" height="4" rx="1.8" fill="none" stroke="currentColor" stroke-width="1.7"/>'
            '<path d="M10.5 8.5v6.5h3V8.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
        ),
        "boots": (
            '<path d="M5 3v8.5H3.5v3h11v-2.2l-3.8-1.3V3H5z" '
            'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
        ),
        "umbrella": (
            '<path d="M2.5 9.5a6.5 6.5 0 0 1 13 0H2.5z" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linejoin="round"/>'
            '<path d="M9 9.5v4.8a1.6 1.6 0 0 1-3.2 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
        ),
        "wind": (
            '<path d="M2.5 7h8.5a2 2 0 1 0-2-2M2.5 10.5h11a2 2 0 1 1-2 2M2.5 14h5.5" '
            'fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>'
        ),
        "sun": (
            '<circle cx="9" cy="9" r="3.4" fill="none" stroke="currentColor" stroke-width="1.7"/>'
            '<g stroke="currentColor" stroke-width="1.6" stroke-linecap="round">'
            '<line x1="9" y1="2" x2="9" y2="3.8"/><line x1="9" y1="14.2" x2="9" y2="16"/>'
            '<line x1="2" y1="9" x2="3.8" y2="9"/><line x1="14.2" y1="9" x2="16" y2="9"/>'
            "</g>"
        ),
        "layers": (
            '<polygon points="9,3 15.5,6.8 9,10.5 2.5,6.8" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"/>'
            '<polyline points="2.5,10.5 9,14.2 15.5,10.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        ),
    }
    icons["sweater"] = icons["layers"]
    return s + icons.get(kind, icons["coat"]) + "</svg>"


def _chip_priority(chip: dict[str, Any]) -> int:
    """Which tiles survive when there are more than fit (6): most important first."""
    label = chip["label"]
    if label.startswith(("Seara", "Mai târziu")):
        return 5
    if label.startswith("Ninsoare"):
        return 3
    return {"coat": 0, "sweater": 1, "hat": 2, "umbrella": 3, "wind": 4, "scarf": 6, "boots": 7}.get(chip["kind"], 8)


def _build_recommendation(
    cur_temp: float,
    cur_feels: float,
    cur_wind: float,
    window: list[dict[str, float]],
    near_hours: float = 4.0,
) -> dict[str, Any]:
    """What to wear for going out now.

    The clothes and the cold accessories are chosen for the next `near_hours`
    (a typical outing). The rest of the window only adds a reminder when it gets
    clearly colder later ("Seara 1° · căciulă"), so a cold night does not put a
    winter coat on a mild afternoon. Rain is judged over the whole window: an
    umbrella is cheap to carry.
    """
    near_idx = [i for i, h in enumerate(window) if h.get("h", i + 1) <= near_hours] or list(range(min(len(window), int(near_hours))))
    near = [window[i] for i in near_idx]
    later = [h for i, h in enumerate(window) if i not in set(near_idx)]
    min_feels_near = min([cur_feels] + [h["feels"] for h in near])
    max_wind_near = max([cur_wind] + [h["wind"] for h in near])
    max_gust_near = max([cur_wind] + [h["gust"] for h in near])

    feels_vals = [cur_feels] + [h["feels"] for h in window]
    temp_vals = [cur_temp] + [h["temp"] for h in window]
    min_feels = min(feels_vals)
    max_feels = max(feels_vals)
    min_temp = min(temp_vals)
    max_temp = max(temp_vals)

    max_wind = max([cur_wind] + [h["wind"] for h in window])
    max_gust = max([cur_wind] + [h["gust"] for h in window])
    max_pprob = max([0.0] + [h["pprob"] for h in window])
    total_rain = sum(h["rain"] for h in window)
    total_snow = sum(h["snow"] for h in window)
    max_uv = max([0.0] + [h["uv"] for h in window])

    # Dress for the colder end of the next few hours (weighted toward now)
    dress_temp = min(cur_feels, (cur_feels + min_feels_near) / 2.0)

    chips: list[dict[str, Any]] = []

    # 1. Core thermal layer
    if dress_temp < -5.0:
        headline = "Geacă groasă de iarnă, strat termic, pulover și ghete îmblănite"
        chips.append({"label": "Geacă groasă de iarnă", "kind": "coat", "icon": _chip_icon("coat"), "emphasis": True})
        chips.append({"label": "Strat termic + pulover", "kind": "sweater", "icon": _chip_icon("sweater"), "emphasis": False})
        chips.append({"label": "Ghete îmblănite", "kind": "boots", "icon": _chip_icon("boots"), "emphasis": False})
    elif dress_temp < 2.0:
        headline = "Geacă groasă de iarnă, pulover cald și ghete călduroase"
        chips.append({"label": "Geacă de iarnă", "kind": "coat", "icon": _chip_icon("coat"), "emphasis": True})
        chips.append({"label": "Pulover cald", "kind": "sweater", "icon": _chip_icon("sweater"), "emphasis": False})
        chips.append({"label": "Ghete calde", "kind": "boots", "icon": _chip_icon("boots"), "emphasis": False})
    elif dress_temp < 8.0:
        headline = "Palton sau geacă matlasată peste pulover ori hanorac"
        chips.append({"label": "Palton sau geacă matlasată", "kind": "coat", "icon": _chip_icon("coat"), "emphasis": True})
        chips.append({"label": "Pulover sau hanorac", "kind": "sweater", "icon": _chip_icon("sweater"), "emphasis": False})
    elif dress_temp < 14.0:
        headline = "Geacă subțire sau trenci cu pulover ori bluză"
        chips.append({"label": "Geacă subțire", "kind": "coat", "icon": _chip_icon("coat"), "emphasis": False})
        chips.append({"label": "Pulover sau bluză", "kind": "sweater", "icon": _chip_icon("sweater"), "emphasis": False})
    elif dress_temp < 19.0:
        headline = "Bluză cu mânecă lungă sau cardigan ușor"
        chips.append({"label": "Strat ușor", "kind": "layers", "icon": _chip_icon("layers"), "emphasis": False})
    elif dress_temp < 24.0:
        headline = "Tricou sau cămașă lejeră — plăcut afară"
        chips.append({"label": "Tricou", "kind": "sun", "icon": _chip_icon("sun"), "emphasis": False})
    else:
        headline = "Haine subțiri și aerisite de vară"
        chips.append({"label": "Haine de vară", "kind": "sun", "icon": _chip_icon("sun"), "emphasis": False})

    # 2. Cold accessories
    if min_feels_near <= 2.0:
        chips.append({"label": "Căciulă și mănuși", "kind": "hat", "icon": _chip_icon("hat"), "emphasis": True})
    if min_feels_near <= 5.0 or (min_feels_near <= 9.0 and max_wind_near >= 20.0):
        chips.append({"label": "Fular", "kind": "scarf", "icon": _chip_icon("scarf"), "emphasis": False})

    # 3. Precipitation / snow / ice
    if total_snow >= 0.2:
        chips.append({"label": "Ninsoare · ghete impermeabile", "kind": "boots", "icon": _chip_icon("boots"), "emphasis": True})
    elif total_rain >= 0.5 or max_pprob >= 40.0:
        chips.append({"label": f"Umbrelă ({int(round(max_pprob))}%)", "kind": "umbrella", "icon": _chip_icon("umbrella"), "emphasis": True})
    elif max_pprob >= 25.0:
        chips.append({"label": f"Ia o umbrelă ({int(round(max_pprob))}%)", "kind": "umbrella", "icon": _chip_icon("umbrella"), "emphasis": False})

    # 4. Wind
    if max_wind_near >= 25.0 or max_gust_near >= 40.0:
        chips.append({"label": f"Anti-vânt ({int(round(max_wind_near))} km/h)", "kind": "wind", "icon": _chip_icon("wind"), "emphasis": True})

    # 5. Clearly colder later than during the outing: a reminder, not a heavier coat
    coldest_later = min(later, key=lambda h: h["feels"]) if later else None
    hat_later = coldest_later is not None and coldest_later["feels"] <= 2.0 < min_feels_near
    if coldest_later is not None and (hat_later or coldest_later["feels"] <= min_feels_near - 3.0):
        hour = coldest_later.get("hour")
        when = "Seara" if hour is not None and (hour >= 17 or hour < 5) else "Mai târziu"
        deg = int(round(coldest_later["feels"]))
        if coldest_later["feels"] <= 2.0 and min_feels_near > 2.0:
            chips.append({"label": f"{when} {deg}° · căciulă", "kind": "hat", "icon": _chip_icon("hat"), "emphasis": False})
        else:
            chips.append({"label": f"{when} {deg}° · strat în plus", "kind": "layers", "icon": _chip_icon("layers"), "emphasis": False})
    elif (max_feels - cur_feels) >= 6.0:
        chips.append({"label": f"Se încălzește la {int(round(max_feels))}°", "kind": "layers", "icon": _chip_icon("layers"), "emphasis": False})

    # 6. Sun / UV
    if max_uv >= 5.0:
        chips.append({"label": f"Ochelari și SPF (UV {int(round(max_uv))})", "kind": "sun", "icon": _chip_icon("sun"), "emphasis": False})
    elif max_uv >= 3.0:
        chips.append({"label": "Ochelari de soare", "kind": "sun", "icon": _chip_icon("sun"), "emphasis": False})

    precip_note = "Fără precipitații"
    if total_snow >= 0.2:
        precip_note = f"Ninsoare {total_snow:.1f} cm"
    elif total_rain >= 0.3:
        precip_note = f"Ploaie {total_rain:.1f} mm"
    elif max_pprob >= 20.0:
        precip_note = f"Precip. {int(round(max_pprob))}%"

    return {
        "headline": headline,
        "chips": sorted(chips, key=_chip_priority)[:6],
        "cur_temp": f"{cur_temp:.1f}°",
        "cur_feels": f"{cur_feels:.0f}°",
        "range_str": f"{int(round(min_temp))}°..{int(round(max_temp))}°",
        "feels_range_str": f"{int(round(min_feels))}°..{int(round(max_feels))}°",
        "wind_str": f"{int(round(max_wind))} km/h",
        "precip_note": precip_note,
    }


@register_widget
class OutfitAdviceWidget(BaseWidget):
    widget_type = "outfit_advice"
    template = "widgets/outfit_advice.html"

    def fetch(self) -> dict[str, Any]:
        tz_name = self.global_config.get("display", {}).get("timezone", "Europe/Bucharest")
        tz = ZoneInfo(tz_name)
        now_local = datetime.now(tz)

        loc_name = self.options.get("location", "Home")
        horizon_hours = int(self.options.get("horizon_hours", 10))
        loc_catalog = {loc["name"]: loc for loc in self.global_config.get("locations", [])}
        loc_meta = loc_catalog.get(loc_name)
        if not loc_meta:
            raise ValueError(f"Location '{loc_name}' not found in config.yaml locations")

        raw = _fetch_hourly(float(loc_meta["lat"]), float(loc_meta["lon"]), tz_name)
        cur = raw.get("current", {})
        cur_temp = float(cur.get("temperature_2m", 0.0))
        cur_feels = float(cur.get("apparent_temperature", cur_temp))
        cur_wind = float(cur.get("wind_speed_10m", 0.0))

        hourly = raw.get("hourly", {})
        times = hourly.get("time", [])
        temps = hourly.get("temperature_2m", [])
        feels = hourly.get("apparent_temperature", [])
        pprobs = hourly.get("precipitation_probability", [])
        rains = hourly.get("rain", [])
        snows = hourly.get("snowfall", [])
        winds = hourly.get("wind_speed_10m", [])
        gusts = hourly.get("wind_gusts_10m", [])
        uvs = hourly.get("uv_index", [])

        window: list[dict[str, float]] = []
        now_naive = now_local.replace(tzinfo=None)
        for i, t_str in enumerate(times):
            dt = datetime.strptime(t_str, "%Y-%m-%dT%H:%M")
            diff_h = (dt - now_naive).total_seconds() / 3600.0
            if 0.0 <= diff_h <= horizon_hours:
                window.append(
                    {
                        "h": diff_h,
                        "hour": dt.hour,
                        "temp": float(temps[i]) if i < len(temps) and temps[i] is not None else cur_temp,
                        "feels": float(feels[i]) if i < len(feels) and feels[i] is not None else cur_feels,
                        "pprob": float(pprobs[i]) if i < len(pprobs) and pprobs[i] is not None else 0.0,
                        "rain": float(rains[i]) if i < len(rains) and rains[i] is not None else 0.0,
                        "snow": float(snows[i]) if i < len(snows) and snows[i] is not None else 0.0,
                        "wind": float(winds[i]) if i < len(winds) and winds[i] is not None else cur_wind,
                        "gust": float(gusts[i]) if i < len(gusts) and gusts[i] is not None else cur_wind,
                        "uv": float(uvs[i]) if i < len(uvs) and uvs[i] is not None else 0.0,
                    }
                )

        rec = _build_recommendation(cur_temp, cur_feels, cur_wind, window)
        rec["location"] = location_display_name(loc_name, self.global_config)
        rec["subtitle"] = loc_meta.get("subtitle", "")
        rec["horizon_hours"] = horizon_hours
        rec["cur_desc"], icon = wmo_info(cur.get("weather_code"))
        rec["cur_icon"] = icon
        rec["cur_icon_svg"] = weather_icon_svg(icon, size=150)
        rec["cur_temp_round"] = f"{int(round(cur_temp))}°"
        rec["cur_feels_round"] = f"{int(round(cur_feels))}°"
        return rec
