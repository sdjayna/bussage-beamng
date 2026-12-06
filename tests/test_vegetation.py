import json
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BOUNDS = {"west": -2.2365, "south": 51.6943, "east": -2.1177, "north": 51.7679}
POLYGON = [[-2.1781, 51.7301], [-2.1761, 51.7301], [-2.1761, 51.7321],
           [-2.1781, 51.7321], [-2.1781, 51.7301]]


def fixture(root):
    report = {"terrain": {"bounds": BOUNDS}, "mapData": {"features": []}}
    (root / "mapng_source").mkdir(parents=True)
    (root / "mapng_source" / "export_report.json").write_text(json.dumps(report))
    (root / "art" / "terrains").mkdir(parents=True)
    n = 2048
    (root / "art" / "terrains" / "terrain.ter").write_bytes(
        struct.pack("<BI", 9, n) + bytes(3 * n * n))
    (root / "forest").mkdir()
    (root / "forest" / "mapng_tree_tree_oak_forest_a.forest4.json").write_text("")
    road = {"class": "DecalRoad", "drivability": 1,
            "nodes": [[-3000 + 200 * i, -2000, 0, 6] for i in range(30)]}
    roads = root / "main" / "MissionGroup" / "Decal_Roads" / "The_Hawthorns_2"
    roads.mkdir(parents=True)
    (roads / "items.level.json").write_text(json.dumps(road) + "\n")
    spawn = {"name": "spawn_default", "position": [0, 0, 0],
             "rotationMatrix": [1, 0, 0, 0, 1, 0, 0, 0, 1], "radius": 1}
    drops = root / "main" / "MissionGroup" / "PlayerDropPoints"
    drops.mkdir(parents=True)
    (drops / "items.level.json").write_text(json.dumps(spawn) + "\n")
    habitat = {"features": [{"properties": {"HabCodes": "DWOOD"},
                             "geometry": {"type": "Polygon", "coordinates": [POLYGON]}}]}
    (root / "habitats.json").write_text(json.dumps(habitat))


def run(root, out, habitats=True):
    command = ["node", str(ROOT / "vegetation.cjs"), str(root), str(out)]
    if habitats:
        command.append(str(root / "habitats.json"))
    return subprocess.run(command, check=True, capture_output=True, text=True)


def planted(out):
    path = out / "forest" / "mapng_tree_tree_oak_forest_a.forest4.json"
    return [json.loads(line) for line in path.read_text().strip().splitlines()]


class VegetationTest(unittest.TestCase):
    def test_woodland_fill_only_inside_habitat_polygon(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory) / "base"
            out = Path(directory) / "out"
            fixture(root)
            run(root, out)
            trees = planted(out)
            self.assertGreater(len(trees), 50)
            self.assertLess(len(trees), 400)
            for tree in trees:
                x, y, z = tree["pos"]
                self.assertLessEqual(abs(x), 4085)
                self.assertLessEqual(abs(y), 4085)
                self.assertGreater(x, -75)
                self.assertLess(x, 75)
                self.assertGreater(y, -115)
                self.assertLess(y, 115)
                self.assertAlmostEqual(z, -1.2, delta=0.01)
                self.assertEqual(tree["type"], "mapng_tree_tree_oak_forest_a")

    def test_without_source_the_fill_is_skipped(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory) / "base"
            out = Path(directory) / "out"
            fixture(root)
            run(root, out, habitats=False)
            self.assertEqual(planted(out), [])

    def test_fill_keeps_nine_metres_from_existing_trees(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            root = Path(directory) / "base"
            out = Path(directory) / "out"
            fixture(root)
            existing = {"ctxid": 0, "pos": [0, 0, -1.2],
                        "rotationMatrix": [1, 0, 0, 0, 1, 0, 0, 0, 1],
                        "scale": 1, "type": "mapng_tree_tree_oak_forest_a"}
            (root / "forest" / "mapng_tree_tree_oak_forest_a.forest4.json").write_text(
                json.dumps(existing) + "\n")
            run(root, out)
            trees = planted(out)
            self.assertGreater(len(trees), 100)
            for added in trees[1:]:
                distance = (added["pos"][0] ** 2 + added["pos"][1] ** 2) ** 0.5
                self.assertGreater(distance, 8.9)


if __name__ == "__main__":
    unittest.main()
