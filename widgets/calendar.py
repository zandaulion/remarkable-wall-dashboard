"""Upcoming events from one or more calendars via their secret iCal (ICS) addresses.

The addresses are credentials, so they come from the environment, never from
config.yaml:  CALENDAR_ICS_URLS="Label|https://...ics Label2|https://...ics"
(the "Label|" part is optional). In Google Calendar: Settings → the calendar →
Integrate calendar → "Secret address in iCal format".
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import icalendar
import recurring_ical_events

from core import sources
from core.i18n import weekday_full
from core.widget import BaseWidget, register_widget


@register_widget
class CalendarWidget(BaseWidget):
    widget_type = "calendar"
    template = "widgets/wall_calendar.html"

    def fetch(self) -> dict[str, Any]:
        cals = sources.calendar_urls()
        if not cals:
            return {"groups": [], "show_labels": False, "days": 0, "not_configured": True}
        tz = ZoneInfo(self.global_config.get("display", {}).get("timezone", "Europe/Bucharest"))
        now = datetime.now(tz)
        days = int(self.options.get("days", 2))
        max_events = int(self.options.get("max_events", 5))
        start = datetime.combine(now.date(), datetime.min.time(), tz)
        end = start + timedelta(days=days)

        events: list[dict[str, Any]] = []
        for label, url in cals:
            cal = icalendar.Calendar.from_ical(sources.ics(url))
            for ev in recurring_ical_events.of(cal).between(start, end):
                if str(ev.get("STATUS", "")).upper() == "CANCELLED":
                    continue
                dtstart = ev["DTSTART"].dt
                dtend = ev["DTEND"].dt if ev.get("DTEND") else None
                all_day = not isinstance(dtstart, datetime)
                if all_day:
                    s_local = datetime.combine(dtstart, datetime.min.time(), tz)
                else:
                    s_local = (dtstart if dtstart.tzinfo else dtstart.replace(tzinfo=tz)).astimezone(tz)
                    e_local = None
                    if isinstance(dtend, datetime):
                        e_local = (dtend if dtend.tzinfo else dtend.replace(tzinfo=tz)).astimezone(tz)
                    if e_local and e_local <= now:
                        continue  # already over today
                private = str(ev.get("CLASS", "")).upper() in ("PRIVATE", "CONFIDENTIAL")
                title = "Ocupat" if private else str(ev.get("SUMMARY", "")).strip() or "(fără titlu)"
                events.append({
                    "day": max(s_local.date(), now.date()),  # multi-day events show from today
                    "sort": (0 if all_day else 1, s_local),
                    "time": "toată ziua" if all_day else s_local.strftime("%H:%M"),
                    "title": title,
                    "label": label,
                    "all_day": all_day,
                })

        events.sort(key=lambda e: (e["day"], e["sort"]))
        events = events[:max_events]
        groups: list[dict[str, Any]] = []
        for d in sorted({e["day"] for e in events}):
            delta = (d - now.date()).days
            name = "Azi" if delta == 0 else "Mâine" if delta == 1 else weekday_full(datetime.combine(d, datetime.min.time()))
            groups.append({
                "name": name,
                "events": [{k: e[k] for k in ("time", "title", "label", "all_day")} for e in events if e["day"] == d],
            })
        return {"groups": groups, "show_labels": len(cals) > 1, "days": days}
