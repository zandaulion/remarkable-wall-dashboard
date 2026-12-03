"""7-day indoor temperature widget powered by the local thermostat SQLite DB."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from core.i18n import location_display_name, room_display_name
from core.svg_charts import render_combined_temp_chart, render_axis_chart, render_single_temp_chart, render_sparkline
from core import thermo
from core.thermo import parse_iso_utc
from core.widget import BaseWidget, register_widget


@register_widget
class Thermostat7dWidget(BaseWidget):
    widget_type = "thermostat_7d"
    template = "widgets/thermostat_7d.html"

    def fetch(self) -> dict[str, Any]:

        days = int(self.options.get("days", 7))
        mode = str(self.options.get("mode", "grid")).lower()
        smooth_window = int(self.options.get("smooth_window", 3))
        req_locations = self.options.get("locations") or [
            loc["name"] for loc in self.global_config.get("locations", [])
        ]

        tz_name = self.global_config.get("display", {}).get("timezone", "Europe/Bucharest")
        tz = ZoneInfo(tz_name)
        now_utc = datetime.now(timezone.utc)
        end_local = now_utc.astimezone(tz)
        start_local = end_local - timedelta(days=days)

        # Thresholds come from the thermostat app, so the wall matches its alerts
        latest_rows, thresholds = thermo.latest()
        cold_c = float(thresholds.get("cold_c", 5.0))
        battery_pct = float(thresholds.get("battery_pct", 15.0))
        latest_by_loc = {r["location"]: r for r in latest_rows}
        if not req_locations:
            req_locations = sorted(latest_by_loc)
        history_by_loc = thermo.history(days * 24, req_locations)

        # Preserve configured location order, appending any extra DB locations if req_locations empty
        ordered_locs = req_locations if req_locations else sorted(history_by_loc.keys())

        cards: list[dict[str, Any]] = []
        combined_series: list[dict[str, Any]] = []

        for loc in ordered_locs:
            rows = history_by_loc.get(loc, [])
            latest = latest_by_loc.get(loc, {})

            points: list[dict[str, Any]] = []
            temps: list[float] = []
            on_count = 0
            for r in rows:
                dt_utc = parse_iso_utc(r.get("ts"))
                if not dt_utc:
                    continue
                t = r.get("temperature")
                sp = r.get("setpoint")
                heating = (r.get("status") or "").lower() == "on"
                if heating:
                    on_count += 1
                if t is not None:
                    temps.append(float(t))
                points.append(
                    {
                        "dt": dt_utc.astimezone(tz),
                        "temp": float(t) if t is not None else None,
                        "setpoint": float(sp) if sp is not None else None,
                        "heating": heating,
                    }
                )

            cur_temp = latest.get("temperature")
            cur_humidity = latest.get("humidity")
            cur_setpoint = latest.get("setpoint")
            cur_status = latest.get("status") or ""
            cur_battery = latest.get("battery")

            is_stale = bool(latest.get("stale"))
            stale_label = f"Inactiv {thermo.age_label(latest.get('age_minutes'))}" if is_stale else None

            is_cold = cur_temp is not None and float(cur_temp) < cold_c
            is_low_bat = cur_battery is not None and float(cur_battery) <= battery_pct
            heating_pct = round(100.0 * on_count / len(rows)) if rows else 0

            if self.options.get("chart") == "axes":
                chart = {
                    "svg": render_axis_chart(points, start_local, end_local, height=int(self.options.get("chart_height", 190)), smooth_window=smooth_window),
                    "setpoint_plotted": True,
                }
            elif self.options.get("chart") == "spark":
                chart = {
                    "svg": render_sparkline(points, start_local, end_local, height=int(self.options.get("spark_height", 80)), smooth_window=smooth_window),
                    "setpoint_plotted": True,
                }
            else:
                chart = render_single_temp_chart(
                    points=points,
                    start_dt=start_local,
                    end_dt=end_local,
                    smooth_window=smooth_window,
                    cold_threshold=cold_c,
                )

            disp_loc = location_display_name(loc, self.global_config)
            cards.append(
                {
                    "location": disp_loc,
                    "room": room_display_name(latest.get("room")),
                    "temp": f"{float(cur_temp):.1f}" if cur_temp is not None else "—",
                    "humidity": int(round(float(cur_humidity))) if cur_humidity is not None else None,
                    "setpoint": f"{float(cur_setpoint):.1f}" if cur_setpoint is not None else None,
                    "heating_now": cur_status.lower() == "on",
                    "has_thermostat": cur_setpoint is not None,
                    "battery": int(round(float(cur_battery))) if cur_battery is not None else None,
                    "is_cold": is_cold,
                    "is_low_bat": is_low_bat,
                    "is_stale": is_stale,
                    "stale_label": stale_label,
                    "t_min": f"{min(temps):.1f}" if temps else "—",
                    "t_avg": f"{sum(temps) / len(temps):.1f}" if temps else "—",
                    "t_max": f"{max(temps):.1f}" if temps else "—",
                    "heating_pct": heating_pct,
                    "chart_svg": chart["svg"],
                    "setpoint_plotted": chart["setpoint_plotted"],
                }
            )
            combined_series.append({"location": disp_loc, "points": points})

        combined_svg = (
            render_combined_temp_chart(
                series_list=combined_series,
                start_dt=start_local,
                end_dt=end_local,
                smooth_window=smooth_window,
            )
            if mode == "combined"
            else ""
        )

        return {
            "days": days,
            "mode": mode,
            "cards": cards,
            "combined_svg": combined_svg,
        }
