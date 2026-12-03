import unittest

from core import thermo


class EvaluateAlerts(unittest.TestCase):
    thresholds = {"cold_c": 5.0, "battery_pct": 15.0}

    def labels(self, rows):
        return [a["kind"] for a in thermo.evaluate_alerts(rows, self.thresholds)]

    def test_healthy_sensor_has_no_alerts(self):
        self.assertEqual(self.labels([{"location": "A", "temperature": 20.0, "battery": 80, "stale": False}]), [])

    def test_cold_uses_thermostat_threshold(self):
        self.assertEqual(self.labels([{"location": "A", "temperature": 4.9}]), ["COLD"])
        self.assertEqual(self.labels([{"location": "A", "temperature": 5.0}]), [])

    def test_battery_at_threshold_alerts(self):
        self.assertEqual(self.labels([{"location": "A", "temperature": 20, "battery": 15}]), ["BATTERY"])

    def test_stale_comes_from_the_api_not_reported_at(self):
        # A thermostat whose reported_at is days old but which the API calls healthy
        row = {"location": "A", "temperature": 21, "reported_at": "2020-01-01T00:00:00+00:00", "stale": False}
        self.assertEqual(self.labels([row]), [])
        row["stale"], row["age_minutes"] = True, 180
        alerts = thermo.evaluate_alerts([row], self.thresholds, {"A": "Acasă"})
        self.assertEqual(alerts[0]["label"], "INACTIV · Acasă 3h")

    def test_critical_sorted_first(self):
        rows = [{"location": "B", "temperature": 20, "battery": 5}, {"location": "C", "temperature": 2}]
        self.assertEqual(self.labels(rows), ["COLD", "BATTERY"])


if __name__ == "__main__":
    unittest.main()
