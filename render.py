#!/usr/bin/env python3
"""Render the reMarkable 2 E-Ink dashboard from config.yaml."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.renderer import html_to_png, render_html  # noqa: E402
from core.widget import discover_widgets, get_widget_class  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
)
log = logging.getLogger("dashboard")


def build_dashboard(
    config_path: Path,
    output_dir: Path,
    html_only: bool = False,
    cache_dir: Path | None = None,
) -> tuple[Path, Path | None]:
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
    display_cfg = cfg.get("display", {})
    widget_specs = cfg.get("widgets", [])

    discover_widgets()

    # A second view (e.g. another house) needs its own cache: keys are per widget position
    import os
    cache_dir = cache_dir or Path(os.environ.get("DASHBOARD_CACHE_DIR") or ROOT / "cache")
    rendered_widgets = []
    for idx, spec in enumerate(widget_specs):
        w_type = spec["type"]
        col_span = int(spec.get("col_span", 12))
        options = spec.get("options", {}) or {}
        cls = get_widget_class(w_type)
        widget = cls(
            options=options,
            global_config=cfg,
            cache_dir=cache_dir,
            instance_index=idx,
        )
        log.info("Running widget[%d]: %s", idx, w_type)
        result = widget.run()
        rendered_widgets.append(
            {
                "type": w_type,
                "template": widget.template,
                "col_span": col_span,
                "options": options,
                "result": result,
            }
        )

    output_html = output_dir / "dashboard.html"
    render_html(
        templates_dir=ROOT / "templates",
        rendered_widgets=rendered_widgets,
        display_cfg=display_cfg,
        output_html=output_html,
    )
    log.info("HTML written: %s", output_html)

    if html_only:
        return output_html, None

    output_png = output_dir / "dashboard.png"
    html_to_png(
        html_path=output_html,
        output_png=output_png,
        width=int(display_cfg.get("width", 1404)),
        height=int(display_cfg.get("height", 1872)),
        grayscale=bool(display_cfg.get("grayscale", True)),
    )
    log.info("PNG written:  %s", output_png)
    return output_html, output_png


def main() -> int:
    parser = argparse.ArgumentParser(description="Render reMarkable 2 E-Ink dashboard")
    parser.add_argument(
        "-c", "--config", type=Path, default=ROOT / "config.yaml", help="Path to config.yaml"
    )
    parser.add_argument(
        "-o", "--output-dir", type=Path, default=ROOT / "output", help="Output directory"
    )
    parser.add_argument(
        "--html-only", action="store_true", help="Only render HTML (skip Chromium PNG capture)"
    )
    parser.add_argument(
        "--demo", action="store_true",
        help="Invented data, demo/config.yaml, output to demo/out (no network, nothing personal)",
    )
    parser.add_argument(
        "--list-widgets", action="store_true", help="List all discovered widget plugins and exit"
    )
    args = parser.parse_args()

    if args.list_widgets:
        for name, cls in sorted(discover_widgets().items()):
            print(f"  {name:<20} -> {cls.__module__}.{cls.__name__} ({cls.template})")
        return 0

    if args.demo:
        import os
        import tempfile

        os.environ["DASHBOARD_DEMO"] = "1"
        with tempfile.TemporaryDirectory(prefix="dashboard_demo_cache_") as tmp:
            build_dashboard(ROOT / "demo" / "config.yaml", ROOT / "demo" / "out",
                            html_only=args.html_only, cache_dir=Path(tmp))
        return 0

    build_dashboard(args.config, args.output_dir, html_only=args.html_only)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
