"""Clothes for the next few hours; colder evenings only add a reminder."""
import unittest

from widgets.outfit_advice import _build_recommendation


def hours(feels_by_hour, start_hour=14):
    return [{"h": i + 1, "hour": (start_hour + i) % 24, "temp": f + 2, "feels": f, "pprob": 0, "rain": 0,
             "snow": 0, "wind": 3, "gust": 8, "uv": 1} for i, f in enumerate(feels_by_hour)]


def labels(rec):
    return [c["label"] for c in rec["chips"]]


class OutfitAdvice(unittest.TestCase):
    def test_mild_afternoon_cold_night(self):
        # A real day: 6° and feels 3.6° at 13:35, feels 0.6° by 23:00
        rec = _build_recommendation(6.0, 3.6, 4.6, hours([3.9, 4.3, 4.1, 3.4, 2.8, 2.1, 1.4, 1.0, 0.8, 0.6]))
        self.assertTrue(rec["headline"].startswith("Palton"))
        # The tile names the same garment as the headline
        self.assertEqual(labels(rec)[:2], ["Palton sau geacă matlasată", "Pulover sau hanorac"])
        self.assertNotIn("Căciulă și mănuși", labels(rec))
        self.assertIn("Fular", labels(rec))
        self.assertIn("Seara 1° · căciulă", labels(rec))

    def test_cold_now_means_hat_now(self):
        rec = _build_recommendation(1.0, -2.0, 5.0, hours([-2.5] * 10))
        self.assertTrue(rec["headline"].startswith("Geacă groasă de iarnă"))
        self.assertIn("Căciulă și mănuși", labels(rec))
        self.assertFalse(any(l.startswith(("Seara", "Mai târziu")) for l in labels(rec)))

    def test_at_most_six_tiles_most_important_kept(self):
        win = hours([-8.0] * 10)
        for w in win:
            w.update(pprob=80, wind=30, gust=50)
        got = labels(_build_recommendation(-4.0, -9.0, 30.0, win))
        self.assertEqual(len(got), 6)
        self.assertEqual(got[:3], ["Geacă groasă de iarnă", "Strat termic + pulover", "Căciulă și mănuși"])
        self.assertNotIn("Ghete îmblănite", got)  # least important, dropped first

    def test_rain_later_still_means_umbrella(self):
        win = hours([10.0] * 10)
        win[8]["pprob"] = 70
        self.assertTrue(any(l.startswith("Umbrelă") for l in labels(_build_recommendation(12.0, 10.0, 5.0, win))))


if __name__ == "__main__":
    unittest.main()
