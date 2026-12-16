"""Renders the demo layout to HTML (no browser, no network) and checks the content."""
import os
import tempfile
import unittest
from pathlib import Path

import render

ROOT = Path(__file__).resolve().parent.parent


class DemoRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["DASHBOARD_DEMO"] = "1"
        cls.tmp = tempfile.TemporaryDirectory()
        out = Path(cls.tmp.name)
        html, _ = render.build_dashboard(ROOT / "demo" / "config.yaml", out, html_only=True,
                                         cache_dir=out / "cache")
        cls.html = html.read_text(encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()
        os.environ.pop("DASHBOARD_DEMO", None)

    def test_no_widget_failed(self):
        self.assertNotIn("indisponibil", self.html)

    def test_home_card_and_places(self):
        for text in ("Acasă", "Garsoniera", "Cabana", "La mare"):
            self.assertIn(text, self.html)

    def test_alert_badges_from_thermostat_thresholds(self):
        self.assertIn("Frig", self.html)      # the cabin is below cold_c
        self.assertIn("Bat 12%", self.html)   # the seaside sensor is at 12%

    def test_agenda_shows_six_events_over_three_days(self):
        for text in ("Azi", "Mâine", "toată ziua", "Dentist", "Înot", "Cină la prieteni"):
            self.assertIn(text, self.html)

    def test_home_card_shows_target_next_to_temperature(self):
        self.assertIn('class="w-house-set">→ 21.5°', self.html)

    def test_forecast_as_bars_with_now_dot(self):
        self.assertEqual(self.html.count('class="w-fb-row"'), 5)
        self.assertEqual(self.html.count('class="w-fb-now"'), 1)

    def test_chart_has_labelled_axes(self):
        self.assertIn("°</text>", self.html)


if __name__ == "__main__":
    unittest.main()
