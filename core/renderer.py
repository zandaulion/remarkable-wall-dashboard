"""HTML template rendering (Jinja2) and headless Chromium -> E-Ink PNG conversion."""
from __future__ import annotations

import glob
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image

log = logging.getLogger("dashboard.renderer")


def find_chromium_binary() -> str:
    """Locate an installed Chromium/Chrome binary (system or Playwright cache)."""
    env_bin = os.environ.get("CHROME_BIN")
    if env_bin and Path(env_bin).is_file():
        return env_bin

    for candidate in ("chromium", "chromium-browser", "google-chrome", "chrome"):
        found = shutil.which(candidate)
        if found:
            return found

    # Search Playwright browser cache (supports ARM64 & x86_64)
    cache_roots = [Path.home() / ".cache" / "ms-playwright"]
    if os.environ.get("PLAYWRIGHT_BROWSERS_PATH"):
        cache_roots.insert(0, Path(os.environ["PLAYWRIGHT_BROWSERS_PATH"]))
    patterns = [
        "chromium-*/chrome-linux-arm64/chrome",
        "chromium-*/chrome-linux/chrome",
        "chromium_headless_shell-*/chrome-headless-shell-linux-arm64/chrome-headless-shell",
        "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell",
    ]
    matches: list[str] = []
    for root in cache_roots:
        if not root.exists():
            continue
        for pat in patterns:
            matches.extend(glob.glob(str(root / pat)))
    if matches:
        # Pick the newest revision
        matches.sort(reverse=True)
        return matches[0]

    raise FileNotFoundError(
        "No Chromium binary found. Set CHROME_BIN or install chromium."
    )


def render_html(
    templates_dir: Path,
    rendered_widgets: list[dict[str, Any]],
    display_cfg: dict[str, Any],
    output_html: Path,
) -> Path:
    env = Environment(
        loader=FileSystemLoader(str(templates_dir)),
        autoescape=select_autoescape(["html", "xml"]),
    )

    fragments: list[dict[str, Any]] = []
    for item in rendered_widgets:
        tpl = env.get_template(item["template"])
        html_body = tpl.render(
            data=item["result"]["data"],
            stale=item["result"]["stale"],
            cached_at=item["result"]["cached_at"],
            error=item["result"]["error"],
            options=item["options"],
        )
        fragments.append(
            {
                "type": item["type"],
                "col_span": item["col_span"],
                "html": html_body,
                "stale": item["result"]["stale"],
                "error": item["result"]["error"],
            }
        )

    base_tpl = env.get_template("base.html")
    full_html = base_tpl.render(
        width=int(display_cfg.get("width", 1404)),
        height=int(display_cfg.get("height", 1872)),
        widgets=fragments,
    )
    output_html.parent.mkdir(parents=True, exist_ok=True)
    output_html.write_text(full_html, encoding="utf-8")
    return output_html


def html_to_png(
    html_path: Path,
    output_png: Path,
    width: int = 1404,
    height: int = 1872,
    grayscale: bool = True,
) -> Path:
    """Capture an exact-dimension screenshot using headless Chromium."""
    chrome = find_chromium_binary()
    output_png.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="rm_chrome_") as tmpdir:
        raw_png = Path(tmpdir) / "raw.png"
        user_data_dir = Path(tmpdir) / "profile"
        cmd = [
            chrome,
            "--headless=new",
            "--no-sandbox",
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--disable-software-rasterizer",
            "--hide-scrollbars",
            "--force-device-scale-factor=1",
            f"--user-data-dir={user_data_dir}",
            f"--window-size={width},{height}",
            f"--screenshot={raw_png}",
            f"file://{html_path.resolve()}",
        ]
        log.info("Rendering PNG via %s (%dx%d)", chrome, width, height)
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if proc.returncode != 0 or not raw_png.exists():
            raise RuntimeError(
                f"Chromium screenshot failed (rc={proc.returncode}): {proc.stderr.strip()}"
            )

        with Image.open(raw_png) as img:
            if img.size != (width, height):
                # Crop or pad cleanly to exact target dimensions
                canvas = Image.new("RGB", (width, height), (255, 255, 255))
                canvas.paste(img.crop((0, 0, min(img.width, width), min(img.height, height))), (0, 0))
                img = canvas
            if grayscale:
                img = img.convert("L")
            else:
                img = img.convert("RGB")
            # Write then rename so a client never downloads a half-written PNG.
            tmp_png = output_png.with_suffix(".png.tmp")
            img.save(tmp_png, format="PNG", optimize=True)
            os.replace(tmp_png, output_png)

    return output_png
