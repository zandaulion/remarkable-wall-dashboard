"""10-day weather forecast widget per location via Open-Meteo (free, no API key)."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from core import sources
from core.i18n import location_display_name, weekday_short
from core.svg_charts import weather_icon_svg, wmo_info
from core.widget import BaseWidget, register_widget



def _fetch_open_meteo(lat: float, lon: float, days: int, tz_name: str) -> dict[str, Any]:
    return sources.open_meteo(
        {
            "latitude": f"{lat:.4f}",
            "longitude": f"{lon:.4f}",
            "current": "temperature_2m,weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,precipitation_sum",
            "forecast_days": days,
            "timezone": tz_name,
        }
    )


@register_widget
class Weather10dWidget(BaseWidget):
    widget_type = "weather_10d"
    template = "widgets/weather_10d.html"

    def fetch(self) -> dict[str, Any]:
        days = int(self.options.get("days", 10))
        tz_name = self.global_config.get("display", {}).get("timezone", "Europe/Bucharest")

        loc_catalog = {loc["name"]: loc for loc in self.global_config.get("locations", [])}
        req_names = self.options.get("locations") or list(loc_catalog.keys())

        forecasts: list[dict[str, Any]] = []
        for name in req_names:
            loc_meta = loc_catalog.get(name)
            if not loc_meta:
                continue
            raw = _fetch_open_meteo(
                lat=float(loc_meta["lat"]),
                lon=float(loc_meta["lon"]),
                days=days,
                tz_name=tz_name,
            )

            current = raw.get("current", {})
            cur_code = current.get("weather_code")
            cur_desc, cur_icon = wmo_info(cur_code)
            cur_temp = current.get("temperature_2m")
            cur_wind = current.get("wind_speed_10m")

            daily = raw.get("daily", {})
            dates = daily.get("time", [])[:days]
            codes = daily.get("weather_code", [])[:days]
            t_maxs = daily.get("temperature_2m_max", [])[:days]
            t_mins = daily.get("temperature_2m_min", [])[:days]
            p_probs = daily.get("precipitation_probability_max", [])[:days]
            p_sums = daily.get("precipitation_sum", [])[:days]

            valid_lows = [float(x) for x in t_mins if x is not None]
            valid_highs = [float(x) for x in t_maxs if x is not None]
            global_min = min(valid_lows) if valid_lows else 0.0
            global_max = max(valid_highs) if valid_highs else 20.0
            temp_span = max(global_max - global_min, 4.0)

            day_rows: list[dict[str, Any]] = []
            for idx, d_str in enumerate(dates):
                dt = datetime.strptime(d_str, "%Y-%m-%d")
                hi = float(t_maxs[idx]) if idx < len(t_maxs) and t_maxs[idx] is not None else 0.0
                lo = float(t_mins[idx]) if idx < len(t_mins) and t_mins[idx] is not None else 0.0
                code = codes[idx] if idx < len(codes) else None
                desc, icon_name = wmo_info(code)
                p_prob = p_probs[idx] if idx < len(p_probs) and p_probs[idx] is not None else 0
                p_mm = p_sums[idx] if idx < len(p_sums) and p_sums[idx] is not None else 0.0

                # Compute vertical bar offsets (0% = top = global_max, 100% = bottom = global_min)
                top_pct = max(0.0, min(100.0, (global_max - hi) / temp_span * 100.0))
                bot_pct = max(0.0, min(100.0, (global_max - lo) / temp_span * 100.0))
                bar_height_pct = max(14.0, bot_pct - top_pct)
                if top_pct + bar_height_pct > 100.0:
                    top_pct = max(0.0, 100.0 - bar_height_pct)

                day_rows.append(
                    {
                        "is_today": idx == 0,
                        "dow": "Azi" if idx == 0 else weekday_short(dt),
                        "day_num": str(dt.day),
                        "icon": icon_name,
                        "icon_svg": weather_icon_svg(icon_name, size=32),
                        "desc": desc,
                        "hi": int(round(hi)),
                        "lo": int(round(lo)),
                        "bar_top_pct": round(top_pct, 1),
                        "bar_height_pct": round(bar_height_pct, 1),
                        "precip_prob": int(round(float(p_prob))),
                        "precip_mm": round(float(p_mm), 1),
                    }
                )

            forecasts.append(
                {
                    "name": location_display_name(name, self.global_config),
                    "subtitle": loc_meta.get("subtitle", ""),
                    "current_temp": f"{float(cur_temp):.1f}°" if cur_temp is not None else "—",
                    "current_desc": cur_desc,
                    "current_icon_svg": weather_icon_svg(cur_icon, size=26),
                    "current_wind": f"{int(round(float(cur_wind)))} km/h" if cur_wind is not None else "",
                    "days": day_rows,
                }
            )

        return {
            "days_count": days,
            "forecasts": forecasts,
        }
