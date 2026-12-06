import json
from pathlib import Path
import unittest
from coverage import bounds, check, verify

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = json.loads((ROOT / "map-settings.json").read_text())
PLACES = json.loads((ROOT / "places.json").read_text())


class CoverageTest(unittest.TestCase):
    def test_square_contains_every_required_place(self):
        box, rows = verify(SETTINGS, PLACES)
        self.assertLess(box["west"], -2.236)
        self.assertGreater(box["east"], -2.118)
        by_name = {row["name"]: row for row in rows}
        for name in PLACES["required"]:
            self.assertTrue(by_name[name]["inside"], name)
            self.assertGreaterEqual(by_name[name]["edge_margin_m"], 100, name)

    def test_previous_centre_missed_stroud_high_school(self):
        old = json.loads(json.dumps(SETTINGS))
        old["centre"]["longitude"] = -2.1682
        box, rows = check(old, PLACES)
        stroud = next(row for row in rows if row["name"] == "Stroud High School")
        self.assertFalse(stroud["inside"])
        self.assertGreater(box["west"], -2.232581)

    def test_hawthorns_keeps_east_margin(self):
        box = bounds(SETTINGS)
        self.assertGreater(box["east"], -2.12)
        hawthorns = next(p for p in PLACES["places"] if p["name"] == "The Hawthorns")
        self.assertGreater(hawthorns["longitude"], box["west"])


if __name__ == "__main__":
    unittest.main()
