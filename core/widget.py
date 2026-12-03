"""Plugin base class, auto-discovery registry, and resilient JSON caching."""
from __future__ import annotations

import importlib
import json
import logging
import pkgutil
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

log = logging.getLogger("dashboard.widget")

_REGISTRY: dict[str, type[BaseWidget]] = {}


def register_widget(cls: type[BaseWidget]) -> type[BaseWidget]:
    """Class decorator to register a widget plugin by its `widget_type`."""
    if not cls.widget_type:
        raise ValueError(f"{cls.__name__} must define widget_type")
    _REGISTRY[cls.widget_type] = cls
    return cls


def discover_widgets() -> dict[str, type[BaseWidget]]:
    """Auto-import all modules inside the `widgets` package."""
    import widgets as widgets_pkg

    for module_info in pkgutil.iter_modules(widgets_pkg.__path__):
        if module_info.name.startswith("_"):
            continue
        importlib.import_module(f"widgets.{module_info.name}")
    return dict(_REGISTRY)


def get_widget_class(widget_type: str) -> type[BaseWidget]:
    if not _REGISTRY:
        discover_widgets()
    if widget_type not in _REGISTRY:
        available = ", ".join(sorted(_REGISTRY))
        raise KeyError(f"Unknown widget '{widget_type}'. Available: {available}")
    return _REGISTRY[widget_type]


class BaseWidget:
    """Base class for all dashboard widgets.

    Subclasses only need to define:
      - `widget_type`: unique string matching `config.yaml`
      - `template`: path relative to `templates/` (e.g. "widgets/my_widget.html")
      - `fetch(self) -> dict`: return template context dictionary
    """

    widget_type: str = ""
    template: str = ""

    def __init__(
        self,
        options: dict[str, Any],
        global_config: dict[str, Any],
        cache_dir: Path,
        instance_index: int = 0,
    ) -> None:
        self.options = options or {}
        self.global_config = global_config
        self.cache_dir = cache_dir
        self.instance_index = instance_index

    def cache_key(self) -> str:
        return f"{self.widget_type}_{self.instance_index}"

    def _cache_path(self) -> Path:
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        return self.cache_dir / f"{self.cache_key()}.json"

    def fetch(self) -> dict[str, Any]:
        """Fetch and prepare widget context. Override in subclasses."""
        raise NotImplementedError

    def run(self) -> dict[str, Any]:
        """Execute `fetch()` with automatic cache fallback on errors."""
        cache_file = self._cache_path()
        try:
            data = self.fetch()
            envelope = {
                "cached_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "data": data,
            }
            try:
                cache_file.write_text(json.dumps(envelope, default=str), encoding="utf-8")
            except Exception as cache_err:
                log.warning("Could not write cache for %s: %s", self.widget_type, cache_err)
            return {
                "data": data,
                "stale": False,
                "cached_at": envelope["cached_at"],
                "error": None,
            }
        except Exception as exc:
            log.error("Widget '%s' failed: %s\n%s", self.widget_type, exc, traceback.format_exc())
            if cache_file.exists():
                try:
                    cached = json.loads(cache_file.read_text(encoding="utf-8"))
                    log.warning("Using cached data for '%s' from %s", self.widget_type, cached.get("cached_at"))
                    return {
                        "data": cached.get("data", {}),
                        "stale": True,
                        "cached_at": cached.get("cached_at"),
                        "error": str(exc),
                    }
                except Exception:
                    pass
            return {
                "data": {},
                "stale": True,
                "cached_at": None,
                "error": str(exc),
            }
