"""Minimal example widget to copy when adding new dashboard cards."""
from __future__ import annotations

from typing import Any

from core.widget import BaseWidget, register_widget


@register_widget
class ExampleNotesWidget(BaseWidget):
    widget_type = "example_notes"
    template = "widgets/example_notes.html"

    def fetch(self) -> dict[str, Any]:
        return {
            "heading": self.options.get("heading", "Notes"),
            "items": self.options.get("items", []),
        }
