"""The header shows the tablet's battery only when it is low and not charging."""
import os
import unittest

from widgets.wall import WallHeader


def header(level):
    os.environ["DASHBOARD_DEMO"] = "1"
    os.environ["DASHBOARD_DEMO_BATTERY"] = str(level)
    try:
        return WallHeader(options={}, global_config={"display": {}}, cache_dir=None).fetch()
    finally:
        os.environ.pop("DASHBOARD_DEMO_BATTERY", None)
        os.environ.pop("DASHBOARD_DEMO", None)


class TabletBadge(unittest.TestCase):
    def test_low_battery_shows(self):
        self.assertEqual(header(15)["tablet_battery"], 15)

    def test_normal_battery_hidden(self):
        self.assertNotIn("tablet_battery", header(64))


if __name__ == "__main__":
    unittest.main()
