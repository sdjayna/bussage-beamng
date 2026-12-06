import json
from pathlib import Path
import unittest
from habitats import GROUND, counts, drift, grid_rings, local_rings

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = {"west": -2.2365, "south": 51.6943, "east": -2.1177, "north": 51.7679}
SAMPLE = {"features": [
    {"properties": {"HabCodes": "DWOOD", "MainHabs": "Deciduous woodland"},
     "geometry": {"type": "Polygon", "coordinates": [[
         [-2.1781, 51.7301], [-2.1761, 51.7301], [-2.1761, 51.7321],
         [-2.1781, 51.7321], [-2.1781, 51.7301]]]}},
    {"properties": {"HabCodes": "LCGRA", "MainHabs": "Lowland calcareous grassland"},
     "geometry": {"type": "Polygon", "coordinates": [[
         [-2.2000, 51.7000], [-2.1900, 51.7000], [-2.1900, 51.7100],
         [-2.2000, 51.7100], [-2.2000, 51.7000]]]}},
]}


class HabitatsTest(unittest.TestCase):
    def test_counts_and_drift(self):
        self.assertEqual(counts(SAMPLE), {"DWOOD": 1, "LCGRA": 1})
        self.assertEqual(drift({"DWOOD": 1, "LCGRA": 1}, counts(SAMPLE)), {})
        self.assertEqual(drift({"DWOOD": 10, "LCGRA": 1}, counts(SAMPLE))["DWOOD"],
                         {"stored": 10, "live": 1})

    def test_local_rings_are_centred_on_the_square(self):
        rings = local_rings(SAMPLE, BOUNDS, {"DWOOD"})
        code, ring = rings[0]
        self.assertEqual(code, "DWOOD")
        xs = [x for x, y in ring]
        ys = [y for x, y in ring]
        self.assertAlmostEqual(min(xs), -69, delta=2)
        self.assertAlmostEqual(max(xs), 69, delta=2)
        self.assertAlmostEqual(min(ys), -112, delta=2)
        self.assertAlmostEqual(max(ys), 112, delta=2)

    def test_grid_rings_use_2048_cells(self):
        code, ring = grid_rings(SAMPLE, BOUNDS, 2048, {"DWOOD"})[0]
        self.assertAlmostEqual(min(x for x, y in ring), 1006.8, delta=1.5)
        self.assertAlmostEqual(max(y for x, y in ring), 1052, delta=1.5)

    def test_stored_inventory_covers_the_square(self):
        source = ROOT / "sources" / "natural-england-habitats.geojson"
        meta = ROOT / "sources" / "natural-england-habitats.meta.json"
        self.assertTrue(source.is_file())
        self.assertTrue(meta.is_file())
        collection = json.loads(source.read_text())
        observed = counts(collection)
        self.assertGreater(observed.get("DWOOD", 0), 400)
        self.assertGreater(observed.get("LCGRA", 0), 200)
        for code in GROUND:
            self.assertIn(code, observed)
        for feature in collection["features"]:
            ring = feature["geometry"]["coordinates"][0]
            self.assertEqual(ring[0], ring[-1])
            self.assertTrue(all(-2.5 < p[0] < -2.0 and 51.6 < p[1] < 51.8 for p in ring))
        recorded = json.loads(meta.read_text())
        self.assertEqual(recorded["counts"], observed)
        self.assertEqual(recorded["licence"], "Open Government Licence v3.0")


if __name__ == "__main__":
    unittest.main()
