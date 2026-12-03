"""Pure-Python SVG chart & E-Ink monochrome weather icon generators."""
from __future__ import annotations

import math
from datetime import datetime, timedelta
from html import escape
from typing import Any

from core.i18n import weekday_short


def _nice_ticks(vmin: float, vmax: float, target_ticks: int = 4) -> list[float]:
    """Compute clean integer/half-integer Y-axis ticks."""
    span = max(vmax - vmin, 1.0)
    raw_step = span / max(target_ticks - 1, 1)
    candidates = [0.5, 1.0, 2.0, 2.5, 4.0, 5.0, 10.0]
    step = candidates[-1]
    for c in candidates:
        if c >= raw_step:
            step = c
            break
    start = math.floor(vmin / step) * step
    end = math.ceil(vmax / step) * step
    ticks: list[float] = []
    cur = start
    while cur <= end + 1e-6:
        ticks.append(round(cur, 2))
        cur += step
    return ticks


def _smooth_series(values: list[float], window: int) -> list[float]:
    if window <= 1 or len(values) < 3:
        return values
    half = window // 2
    out: list[float] = []
    n = len(values)
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        chunk = values[lo:hi]
        out.append(sum(chunk) / len(chunk))
    return out


def _downsample(points: list[dict[str, Any]], max_points: int = 240) -> list[dict[str, Any]]:
    if len(points) <= max_points:
        return points
    step = (len(points) - 1) / (max_points - 1)
    return [points[int(round(i * step))] for i in range(max_points)]


def render_single_temp_chart(
    points: list[dict[str, Any]],
    start_dt: datetime,
    end_dt: datetime,
    width: int = 604,
    height: int = 162,
    smooth_window: int = 3,
    cold_threshold: float | None = 8.0,
) -> dict[str, Any]:
    """Render a crisp 7-day monochrome SVG chart for one thermostat location.

    Each item in `points` has:
      - `dt`: timezone-aware local datetime
      - `temp`: float
      - `setpoint`: float | None
      - `heating`: bool
    """
    pad_l, pad_r, pad_t, pad_b = 40, 14, 12, 26
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    valid = [p for p in points if p.get("temp") is not None]
    if not valid:
        svg = (
            f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" '
            f'xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{width // 2}" y="{height // 2}" text-anchor="middle" '
            f'font-size="15" fill="#555">Fără citiri în perioada selectată</text></svg>'
        )
        return {"svg": svg, "setpoint_plotted": False}

    sampled = _downsample(valid, max_points=220)
    raw_temps = [p["temp"] for p in sampled]
    temps = _smooth_series(raw_temps, smooth_window)

    t_min = min(raw_temps)
    t_max = max(raw_temps)

    # Include setpoint in Y-range only if it is reasonably near the actual temperature
    # (prevents e.g. a 22°C setpoint on an unheated 7°C cabin from squishing the curve).
    setpoints = [p["setpoint"] for p in sampled if p.get("setpoint") is not None]
    plot_setpoint = False
    if setpoints:
        sp_min, sp_max = min(setpoints), max(setpoints)
        if sp_min >= t_min - 4.0 and sp_max <= t_max + 5.0:
            plot_setpoint = True

    y_low_raw = min(t_min, min(setpoints) if plot_setpoint else t_min) - 0.3
    y_high_raw = max(t_max, max(setpoints) if plot_setpoint else t_max) + 0.3
    ticks = _nice_ticks(y_low_raw, y_high_raw, target_ticks=4)
    y_min, y_max = ticks[0], ticks[-1]
    if y_max - y_min < 1.0:
        y_min -= 0.5
        y_max += 0.5

    total_sec = max((end_dt - start_dt).total_seconds(), 1.0)

    def x_of(dt: datetime) -> float:
        frac = (dt - start_dt).total_seconds() / total_sec
        return pad_l + max(0.0, min(1.0, frac)) * plot_w

    def y_of(val: float) -> float:
        frac = (val - y_min) / (y_max - y_min)
        return pad_t + plot_h - max(0.0, min(1.0, frac)) * plot_h

    parts: list[str] = [
        f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">',
        "<defs>",
        # Subtle diagonal hatch pattern for "Heating Active" bands (reads crisply on E-Ink)
        '<pattern id="heatHatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="6" stroke="#888888" stroke-width="1.4" />'
        "</pattern>",
        "</defs>",
    ]

    # 1. Heating-active bands (computed from full un-downsampled valid series for accuracy)
    band_start: datetime | None = None
    prev_dt: datetime | None = None
    for p in valid:
        dt = p["dt"]
        is_on = bool(p.get("heating"))
        if is_on and band_start is None:
            band_start = dt
        elif not is_on and band_start is not None:
            x1 = x_of(band_start)
            x2 = max(x1 + 2.5, x_of(prev_dt or dt))
            parts.append(
                f'<rect x="{x1:.1f}" y="{pad_t}" width="{x2 - x1:.1f}" height="{plot_h}" '
                f'fill="url(#heatHatch)" opacity="0.55" />'
            )
            band_start = None
        prev_dt = dt
    if band_start is not None:
        x1 = x_of(band_start)
        x2 = max(x1 + 2.5, x_of(valid[-1]["dt"]))
        parts.append(
            f'<rect x="{x1:.1f}" y="{pad_t}" width="{x2 - x1:.1f}" height="{plot_h}" '
            f'fill="url(#heatHatch)" opacity="0.55" />'
        )

    # 2. Horizontal Y-axis gridlines & labels
    for tv in ticks:
        yy = y_of(tv)
        parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" '
            f'stroke="#cccccc" stroke-width="1" stroke-dasharray="3 3" />'
        )
        lbl = f"{int(tv)}°" if abs(tv - round(tv)) < 1e-6 else f"{tv:.1f}°"
        parts.append(
            f'<text x="{pad_l - 7}" y="{yy + 4:.1f}" text-anchor="end" '
            f'font-family="Source Code Pro, monospace" font-size="12" fill="#333333">{lbl}</text>'
        )

    # Optional cold threshold marker line if it falls within chart bounds
    if cold_threshold is not None and y_min < cold_threshold < y_max:
        cy = y_of(cold_threshold)
        parts.append(
            f'<line x1="{pad_l}" y1="{cy:.1f}" x2="{width - pad_r}" y2="{cy:.1f}" '
            f'stroke="#444444" stroke-width="1.2" stroke-dasharray="2 3" />'
        )

    # 3. Vertical daily gridlines at local midnight + weekday labels
    day_cursor = (start_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    while day_cursor <= end_dt:
        xx = x_of(day_cursor)
        parts.append(
            f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{pad_t + plot_h}" '
            f'stroke="#dddddd" stroke-width="1" />'
        )
        # Put label centered in the day span if there's room
        label_dt = day_cursor + timedelta(hours=12)
        if label_dt <= end_dt:
            lx = x_of(label_dt)
            if lx < width - pad_r - 12:
                parts.append(
                    f'<text x="{lx:.1f}" y="{height - 6}" text-anchor="middle" '
                    f'font-family="Cantarell, DejaVu Sans, sans-serif" font-size="12" '
                    f'font-weight="600" fill="#333333">{weekday_short(day_cursor)}</text>'
                )
        day_cursor += timedelta(days=1)

    # Also label the first partial day if it has >= 10 hours visible
    first_mid = (start_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    if (first_mid - start_dt).total_seconds() >= 10 * 3600:
        lx = (pad_l + x_of(first_mid)) / 2.0
        parts.append(
            f'<text x="{lx:.1f}" y="{height - 6}" text-anchor="middle" '
            f'font-family="Cantarell, DejaVu Sans, sans-serif" font-size="12" '
            f'font-weight="600" fill="#333333">{weekday_short(start_dt)}</text>'
        )

    # Bottom baseline axis
    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" '
        f'stroke="#000000" stroke-width="1.4" />'
    )

    # 4. Area fill + Temperature polyline (split segments on gaps > 4 hours)
    segments: list[list[tuple[float, float]]] = []
    cur_seg: list[tuple[float, float]] = []
    last_dt: datetime | None = None
    for p, tv in zip(sampled, temps):
        dt = p["dt"]
        if last_dt is not None and (dt - last_dt).total_seconds() > 4 * 3600:
            if cur_seg:
                segments.append(cur_seg)
                cur_seg = []
        cur_seg.append((x_of(dt), y_of(tv)))
        last_dt = dt
    if cur_seg:
        segments.append(cur_seg)

    base_y = pad_t + plot_h
    for seg in segments:
        if len(seg) < 2:
            continue
        pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
        area_pts = f"{seg[0][0]:.1f},{base_y:.1f} {pts_str} {seg[-1][0]:.1f},{base_y:.1f}"
        parts.append(f'<polygon points="{area_pts}" fill="#e6e6e6" opacity="0.65" />')

    # 5. Setpoint dashed line (if in scale)
    if plot_setpoint:
        sp_pts = [
            f"{x_of(p['dt']):.1f},{y_of(p['setpoint']):.1f}"
            for p in sampled
            if p.get("setpoint") is not None
        ]
        if len(sp_pts) >= 2:
            parts.append(
                f'<polyline points="{" ".join(sp_pts)}" fill="none" '
                f'stroke="#444444" stroke-width="1.6" stroke-dasharray="6 4" />'
            )

    # 6. Main temperature curve
    for seg in segments:
        if len(seg) >= 2:
            pts_str = " ".join(f"{x:.1f},{y:.1f}" for x, y in seg)
            parts.append(
                f'<polyline points="{pts_str}" fill="none" stroke="#000000" '
                f'stroke-width="2.6" stroke-linejoin="round" stroke-linecap="round" />'
            )

    # 7. Crisp dot at latest reading
    if segments and segments[-1]:
        lx, ly = segments[-1][-1]
        parts.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.2" fill="#000000" stroke="#ffffff" stroke-width="1.5" />')

    parts.append("</svg>")
    return {"svg": "".join(parts), "setpoint_plotted": plot_setpoint}


def render_combined_temp_chart(
    series_list: list[dict[str, Any]],
    start_dt: datetime,
    end_dt: datetime,
    width: int = 1280,
    height: int = 310,
    smooth_window: int = 3,
) -> str:
    """Render all locations on a single compact 7-day monochrome chart with distinct line styles."""
    pad_l, pad_r, pad_t, pad_b = 46, 130, 16, 30
    plot_w = width - pad_l - pad_r
    plot_h = height - pad_t - pad_b

    all_temps = [
        p["temp"]
        for s in series_list
        for p in s["points"]
        if p.get("temp") is not None
    ]
    if not all_temps:
        return (
            f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">'
            f'<text x="{width // 2}" y="{height // 2}" text-anchor="middle" font-size="18" fill="#555">No data</text></svg>'
        )

    ticks = _nice_ticks(min(all_temps) - 0.8, max(all_temps) + 0.8, target_ticks=5)
    y_min, y_max = ticks[0], ticks[-1]
    total_sec = max((end_dt - start_dt).total_seconds(), 1.0)

    def x_of(dt: datetime) -> float:
        return pad_l + max(0.0, min(1.0, (dt - start_dt).total_seconds() / total_sec)) * plot_w

    def y_of(val: float) -> float:
        return pad_t + plot_h - max(0.0, min(1.0, (val - y_min) / (y_max - y_min))) * plot_h

    # Distinct high-contrast monochrome styles
    styles = [
        {"dash": "", "width": "3.0", "stroke": "#000000"},
        {"dash": "10 5", "width": "2.6", "stroke": "#000000"},
        {"dash": "3 4", "width": "2.8", "stroke": "#111111"},
        {"dash": "12 4 3 4", "width": "2.4", "stroke": "#333333"},
    ]

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">']

    for tv in ticks:
        yy = y_of(tv)
        parts.append(
            f'<line x1="{pad_l}" y1="{yy:.1f}" x2="{width - pad_r}" y2="{yy:.1f}" '
            f'stroke="#cccccc" stroke-width="1" stroke-dasharray="3 3" />'
        )
        lbl = f"{int(tv)}°" if abs(tv - round(tv)) < 1e-6 else f"{tv:.1f}°"
        parts.append(
            f'<text x="{pad_l - 8}" y="{yy + 5:.1f}" text-anchor="end" '
            f'font-family="Source Code Pro, monospace" font-size="13" fill="#222">{lbl}</text>'
        )

    day_cursor = (start_dt + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    while day_cursor <= end_dt:
        xx = x_of(day_cursor)
        parts.append(
            f'<line x1="{xx:.1f}" y1="{pad_t}" x2="{xx:.1f}" y2="{pad_t + plot_h}" stroke="#dddddd" stroke-width="1" />'
        )
        label_dt = day_cursor + timedelta(hours=12)
        if label_dt <= end_dt:
            lx = x_of(label_dt)
            if lx < width - pad_r - 12:
                parts.append(
                    f'<text x="{lx:.1f}" y="{height - 8}" text-anchor="middle" '
                    f'font-family="Cantarell, DejaVu Sans, sans-serif" font-size="13" font-weight="600" fill="#222">'
                    f'{weekday_short(day_cursor)} {day_cursor.day}</text>'
                )
        day_cursor += timedelta(days=1)

    parts.append(
        f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" '
        f'stroke="#000" stroke-width="1.5" />'
    )

    end_labels: list[dict[str, Any]] = []
    for idx, s in enumerate(series_list):
        valid = [p for p in s["points"] if p.get("temp") is not None]
        if not valid:
            continue
        sampled = _downsample(valid, max_points=260)
        temps = _smooth_series([p["temp"] for p in sampled], smooth_window)
        st = styles[idx % len(styles)]
        pts = [f"{x_of(p['dt']):.1f},{y_of(tv):.1f}" for p, tv in zip(sampled, temps)]
        dash_attr = f'stroke-dasharray="{st["dash"]}"' if st["dash"] else ""
        parts.append(
            f'<polyline points="{" ".join(pts)}" fill="none" stroke="{st["stroke"]}" '
            f'stroke-width="{st["width"]}" {dash_attr} stroke-linejoin="round" stroke-linecap="round" />'
        )
        last_x = x_of(sampled[-1]["dt"])
        last_y = y_of(temps[-1])
        parts.append(f'<circle cx="{last_x:.1f}" cy="{last_y:.1f}" r="4" fill="#000" />')
        end_labels.append({"y": last_y, "name": s["location"], "temp": valid[-1]["temp"], "style": st})

    # De-overlap direct end labels vertically
    end_labels.sort(key=lambda item: item["y"])
    min_gap = 20.0
    for i in range(1, len(end_labels)):
        if end_labels[i]["y"] - end_labels[i - 1]["y"] < min_gap:
            end_labels[i]["y"] = end_labels[i - 1]["y"] + min_gap

    lx = width - pad_r + 10
    for lbl in end_labels:
        parts.append(
            f'<text x="{lx:.1f}" y="{lbl["y"] + 4:.1f}" font-family="Cantarell, DejaVu Sans, sans-serif" '
            f'font-size="14" font-weight="700" fill="#000">{escape(lbl["name"])} '
            f'<tspan font-family="Source Code Pro, monospace">{lbl["temp"]:.1f}°</tspan></text>'
        )

    parts.append("</svg>")
    return "".join(parts)


# ---------------------------------------------------------------------------
# Crisp monochrome E-Ink weather icons (WMO weather interpretation codes)
# ---------------------------------------------------------------------------

WMO_DESCRIPTIONS: dict[int, tuple[str, str]] = {
    0: ("Senin", "sun"),
    1: ("Predominant senin", "sun"),
    2: ("Parțial noros", "partly_cloudy"),
    3: ("Înnorat", "cloud"),
    45: ("Ceață", "fog"),
    48: ("Ceață cu chiciură", "fog"),
    51: ("Burniță slabă", "drizzle"),
    53: ("Burniță", "drizzle"),
    55: ("Burniță densă", "drizzle"),
    56: ("Burniță înghețată", "sleet"),
    57: ("Burniță înghețată", "sleet"),
    61: ("Ploaie slabă", "rain"),
    63: ("Ploaie", "rain"),
    65: ("Ploaie torențială", "rain_heavy"),
    66: ("Ploaie înghețată", "sleet"),
    67: ("Ploaie înghețată", "sleet"),
    71: ("Ninsoare slabă", "snow"),
    73: ("Ninsoare", "snow"),
    75: ("Ninsoare abundentă", "snow"),
    77: ("Grăunți de zăpadă", "snow"),
    80: ("Averse slabe", "rain"),
    81: ("Averse", "rain"),
    82: ("Averse puternice", "rain_heavy"),
    85: ("Averse de ninsoare", "snow"),
    86: ("Ninsoare viscolită", "snow"),
    95: ("Furtună", "storm"),
    96: ("Furtună cu grindină", "storm"),
    99: ("Furtună cu grindină", "storm"),
}


def wmo_info(code: int | None) -> tuple[str, str]:
    if code is None:
        return ("Necunoscut", "cloud")
    return WMO_DESCRIPTIONS.get(int(code), ("Înnorat", "cloud"))


def weather_icon_svg(icon_name: str, size: int = 34) -> str:
    """Return a clean monochrome SVG icon optimized for high-DPI E-Ink."""
    s = f'<svg viewBox="0 0 36 36" width="{size}" height="{size}" xmlns="http://www.w3.org/2000/svg">'
    cloud_path = (
        '<path d="M10.5 24.5h15.2a4.8 4.8 0 0 0 .6-9.5A6.8 6.8 0 0 0 13.2 13a5.5 5.5 0 0 0-2.7 11.5z" '
        'fill="#ffffff" stroke="#000000" stroke-width="2.1" stroke-linejoin="round"/>'
    )
    cloud_high = (
        '<path d="M10.5 21.5h15.2a4.6 4.6 0 0 0 .6-9.1A6.5 6.5 0 0 0 13.4 10.5a5.3 5.3 0 0 0-2.9 11z" '
        'fill="#ffffff" stroke="#000000" stroke-width="2.1" stroke-linejoin="round"/>'
    )
    if icon_name == "sun":
        body = (
            '<circle cx="18" cy="18" r="6.5" fill="#ffffff" stroke="#000000" stroke-width="2.2"/>'
            '<g stroke="#000000" stroke-width="2.1" stroke-linecap="round">'
            '<line x1="18" y1="4.5" x2="18" y2="8"/>'
            '<line x1="18" y1="28" x2="18" y2="31.5"/>'
            '<line x1="4.5" y1="18" x2="8" y2="18"/>'
            '<line x1="28" y1="18" x2="31.5" y2="18"/>'
            '<line x1="8.5" y1="8.5" x2="11" y2="11"/>'
            '<line x1="25" y1="25" x2="27.5" y2="27.5"/>'
            '<line x1="27.5" y1="8.5" x2="25" y2="11"/>'
            '<line x1="11" y1="25" x2="8.5" y2="27.5"/>'
            "</g>"
        )
    elif icon_name == "partly_cloudy":
        body = (
            '<circle cx="13.5" cy="13.5" r="4.8" fill="#ffffff" stroke="#000000" stroke-width="2"/>'
            '<g stroke="#000000" stroke-width="1.8" stroke-linecap="round">'
            '<line x1="13.5" y1="5.2" x2="13.5" y2="7.2"/>'
            '<line x1="5.2" y1="13.5" x2="7.2" y2="13.5"/>'
            '<line x1="7.7" y1="7.7" x2="9.2" y2="9.2"/>'
            '<line x1="19.3" y1="7.7" x2="17.8" y2="9.2"/>'
            "</g>"
            + cloud_path
        )
    elif icon_name == "cloud":
        body = (
            '<path d="M9.5 24.5h17a5.2 5.2 0 0 0 .7-10.3A7.3 7.3 0 0 0 13 12.2a6 6 0 0 0-3.5 12.3z" '
            'fill="#e8e8e8" stroke="#000000" stroke-width="2.1" stroke-linejoin="round"/>'
        )
    elif icon_name == "fog":
        body = (
            '<path d="M10.5 18.5h15.2a4.4 4.4 0 0 0 .6-8.7A6.2 6.2 0 0 0 13.6 8a5.1 5.1 0 0 0-3.1 10.5z" '
            'fill="#f0f0f0" stroke="#000000" stroke-width="2" stroke-linejoin="round"/>'
            '<g stroke="#000000" stroke-width="2" stroke-linecap="round">'
            '<line x1="7" y1="23" x2="29" y2="23"/>'
            '<line x1="10" y1="27" x2="26" y2="27"/>'
            '<line x1="13" y1="31" x2="23" y2="31"/>'
            "</g>"
        )
    elif icon_name == "drizzle":
        body = (
            cloud_high
            + '<g stroke="#000000" stroke-width="2" stroke-linecap="round">'
            '<line x1="13" y1="25.5" x2="11.8" y2="28.5"/>'
            '<line x1="19" y1="25.5" x2="17.8" y2="28.5"/>'
            '<line x1="25" y1="25.5" x2="23.8" y2="28.5"/>'
            "</g>"
        )
    elif icon_name in ("rain", "rain_heavy"):
        extra = (
            '<line x1="16" y1="25.5" x2="14" y2="31.5"/>'
            '<line x1="22" y1="25.5" x2="20" y2="31.5"/>'
            if icon_name == "rain_heavy"
            else ""
        )
        body = (
            cloud_high
            + '<g stroke="#000000" stroke-width="2.1" stroke-linecap="round">'
            '<line x1="12.5" y1="25" x2="10.2" y2="31.5"/>'
            '<line x1="19" y1="25" x2="16.7" y2="31.5"/>'
            '<line x1="25.5" y1="25" x2="23.2" y2="31.5"/>'
            + extra
            + "</g>"
        )
    elif icon_name == "sleet":
        body = (
            cloud_high
            + '<line x1="13" y1="25" x2="11" y2="30.5" stroke="#000" stroke-width="2" stroke-linecap="round"/>'
            '<line x1="24" y1="25" x2="22" y2="30.5" stroke="#000" stroke-width="2" stroke-linecap="round"/>'
            '<circle cx="18" cy="28.5" r="2.1" fill="#000000"/>'
        )
    elif icon_name == "snow":
        body = (
            cloud_high
            + '<g fill="#000000">'
            '<circle cx="12.5" cy="26.5" r="1.9"/>'
            '<circle cx="18.5" cy="29.5" r="1.9"/>'
            '<circle cx="24.5" cy="26.5" r="1.9"/>'
            '<circle cx="15" cy="32" r="1.5"/>'
            '<circle cx="22" cy="32" r="1.5"/>'
            "</g>"
        )
    elif icon_name == "storm":
        body = (
            cloud_high
            + '<polygon points="19,21.5 14,28.5 18,28.5 16.5,34 23,26.5 19,26.5" fill="#000000"/>'
        )
    else:
        body = cloud_path

    return s + body + "</svg>"


def render_sparkline(
    points: list[dict[str, Any]],
    start_dt: datetime,
    end_dt: datetime,
    width: int = 600,
    height: int = 80,
    smooth_window: int = 3,
) -> str:
    """Bold, label-free temperature line for wall reading (heating as grey bands)."""
    valid = [p for p in points if p.get("temp") is not None]
    if len(valid) < 2:
        return f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}"></svg>'
    sampled = _downsample(valid, max_points=160)
    temps = _smooth_series([p["temp"] for p in sampled], smooth_window)
    lo, hi = min(temps), max(temps)
    if hi - lo < 2.0:
        mid = (hi + lo) / 2
        lo, hi = mid - 1.0, mid + 1.0
    pad = 5
    total = max((end_dt - start_dt).total_seconds(), 1.0)

    def x_of(dt: datetime) -> float:
        return max(0.0, min(1.0, (dt - start_dt).total_seconds() / total)) * width

    def y_of(v: float) -> float:
        return pad + (hi - v) / (hi - lo) * (height - 2 * pad)

    parts = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">']
    band_start = None
    for p in valid + [{"dt": end_dt, "heating": False}]:
        if p.get("heating") and band_start is None:
            band_start = p["dt"]
        elif not p.get("heating") and band_start is not None:
            x0, x1 = x_of(band_start), x_of(p["dt"])
            parts.append(f'<rect x="{x0:.1f}" y="0" width="{max(x1 - x0, 2):.1f}" height="{height}" fill="#d9d9d9"/>')
            band_start = None
    pts = " ".join(f"{x_of(p['dt']):.1f},{y_of(t):.1f}" for p, t in zip(sampled, temps))
    parts.append(f'<polyline points="{pts}" fill="none" stroke="#000" stroke-width="4.5" '
                 'stroke-linejoin="round" stroke-linecap="round"/>')
    last = sampled[-1]
    parts.append(f'<circle cx="{x_of(last["dt"]):.1f}" cy="{y_of(temps[-1]):.1f}" r="7" fill="#000"/>')
    parts.append("</svg>")
    return "".join(parts)


def render_axis_chart(
    points: list[dict[str, Any]],
    start_dt: datetime,
    end_dt: datetime,
    width: int = 600,
    height: int = 190,
    smooth_window: int = 3,
    font_size: int = 28,
) -> str:
    """Wall-readable temperature chart with labelled axes.

    Y: 3-4 temperature ticks. X: day name at each local midnight, "12" at noon.
    Heating periods are grey bands; the setpoint is a dashed line when it is
    close enough to the readings to be useful.
    """
    valid = [p for p in points if p.get("temp") is not None]
    if len(valid) < 2:
        return f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}"></svg>'
    pad_l, pad_r, pad_t, pad_b = 66, 12, 14, font_size + 14
    plot_w, plot_h = width - pad_l - pad_r, height - pad_t - pad_b

    sampled = _downsample(valid, max_points=200)
    temps = _smooth_series([p["temp"] for p in sampled], smooth_window)
    t_min, t_max = min(temps), max(temps)
    setpoints = [p["setpoint"] for p in sampled if p.get("setpoint") is not None]
    # The axis follows the readings. The current setpoint widens it only when
    # it is near them; short setpoint spikes are clipped, not plotted to scale.
    show_sp = bool(setpoints)
    lo, hi = t_min, t_max
    if setpoints and t_min - 2 <= setpoints[-1] <= t_max + 2:
        lo, hi = min(lo, setpoints[-1]), max(hi, setpoints[-1])
    ticks = _nice_ticks(lo - 0.2, hi + 0.2, target_ticks=3)
    y_min, y_max = ticks[0], ticks[-1]
    if y_max - y_min < 1.0:
        y_min, y_max = y_min - 0.5, y_max + 0.5
    total = max((end_dt - start_dt).total_seconds(), 1.0)

    def x_of(dt: datetime) -> float:
        return pad_l + max(0.0, min(1.0, (dt - start_dt).total_seconds() / total)) * plot_w

    def y_of(v: float) -> float:
        return pad_t + (y_max - v) / (y_max - y_min) * plot_h

    font = f'font-family="Cantarell, DejaVu Sans, sans-serif" font-size="{font_size}"'
    out = [f'<svg viewBox="0 0 {width} {height}" width="100%" height="{height}" xmlns="http://www.w3.org/2000/svg">']

    # heating bands
    band = None
    for p in valid + [{"dt": end_dt, "heating": False}]:
        if p.get("heating") and band is None:
            band = p["dt"]
        elif not p.get("heating") and band is not None:
            x0, x1 = x_of(band), x_of(p["dt"])
            out.append(f'<rect x="{x0:.1f}" y="{pad_t}" width="{max(x1 - x0, 2):.1f}" height="{plot_h}" fill="#dddddd"/>')
            band = None

    # y grid + labels
    for t in ticks:
        if t < y_min - 1e-6 or t > y_max + 1e-6:
            continue
        y = y_of(t)
        out.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{width - pad_r}" y2="{y:.1f}" stroke="#aaaaaa" stroke-width="1.5" stroke-dasharray="4 5"/>')
        label = f"{t:.0f}°" if abs(t - round(t)) < 1e-6 else f"{t:.1f}°"
        out.append(f'<text x="{pad_l - 8}" y="{y + font_size * 0.35:.1f}" text-anchor="end" {font} fill="#222">{label}</text>')

    # x ticks: local midnights (weekday) and noons ("12")
    tick = start_dt.replace(minute=0, second=0, microsecond=0)
    tick += timedelta(hours=(12 - tick.hour % 12) % 12 or 12) if tick.hour % 12 else timedelta(0)
    while tick <= end_dt:
        if tick > start_dt:
            x = x_of(tick)
            midnight = tick.hour == 0
            style = 'stroke="#666" stroke-width="2"' if midnight else 'stroke="#aaaaaa" stroke-width="1.5" stroke-dasharray="4 5"'
            out.append(f'<line x1="{x:.1f}" y1="{pad_t}" x2="{x:.1f}" y2="{pad_t + plot_h}" {style}/>')
            label = escape(weekday_short(tick)) if midnight else "12"
            weight = 'font-weight="700"' if midnight else ""
            if pad_l + 20 < x < width - pad_r - 20:
                out.append(f'<text x="{x:.1f}" y="{height - 6}" text-anchor="middle" {font} {weight} fill="#222">{label}</text>')
        tick += timedelta(hours=12)

    # setpoint
    if show_sp:
        sp_pts = " ".join(
            f"{x_of(p['dt']):.1f},{y_of(max(y_min, min(y_max, p['setpoint']))):.1f}"
            for p in sampled if p.get("setpoint") is not None
        )
        out.append(f'<polyline points="{sp_pts}" fill="none" stroke="#555" stroke-width="2.5" stroke-dasharray="9 7"/>')

    # axis frame
    out.append(f'<line x1="{pad_l}" y1="{pad_t + plot_h}" x2="{width - pad_r}" y2="{pad_t + plot_h}" stroke="#000" stroke-width="2.5"/>')
    out.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + plot_h}" stroke="#000" stroke-width="2.5"/>')

    pts = " ".join(f"{x_of(p['dt']):.1f},{y_of(t):.1f}" for p, t in zip(sampled, temps))
    out.append(f'<polyline points="{pts}" fill="none" stroke="#000" stroke-width="4.5" stroke-linejoin="round" stroke-linecap="round"/>')
    out.append(f'<circle cx="{x_of(sampled[-1]["dt"]):.1f}" cy="{y_of(temps[-1]):.1f}" r="7" fill="#000"/>')
    out.append("</svg>")
    return "".join(out)
