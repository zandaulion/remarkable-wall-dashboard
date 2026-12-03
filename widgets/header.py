"""Header widget: date, update timestamp, and active thermostat alert pills."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from core.i18n import format_date_ro, weekday_full
from core import thermo
from core.widget import BaseWidget, register_widget


@register_widget
class HeaderWidget(BaseWidget):
    widget_type = "header"
    template = "widgets/header.html"

    def fetch(self) -> dict[str, Any]:
        tz_name = self.global_config.get("display", {}).get("timezone", "Europe/Bucharest")
        tz = ZoneInfo(tz_name)
        now_local = datetime.now(tz)

        display_names = {
            loc["name"]: loc.get("display_name") or loc["name"]
            for loc in self.global_config.get("locations", [])
        }

        alerts: list[dict[str, Any]] = []
        if self.options.get("show_thermostat_alerts", True) and "thermostat" in self.global_config:
            try:
                rows, thresholds = thermo.latest()
                alerts = thermo.evaluate_alerts(rows, thresholds, display_names)
            except Exception:
                alerts = []

        return {
            "title": self.options.get("title", "Panou Acasă"),
            "weekday": weekday_full(now_local),
            "date_str": format_date_ro(now_local),
            "time_str": now_local.strftime("%H:%M"),
            "timezone": tz_name,
            "alerts": alerts,
        }
