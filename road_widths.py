"""Measure transverse distances to generated kerbs along a named BeamNG road section."""
import argparse
from functools import lru_cache
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
from zipfile import ZipFile

import numpy as np


def kerb_tiles(archive, level):
    """The MapNG export stores these tiles in world metres with identity transforms."""
    placements = [json.loads(line) for line in archive.read(
        level + "main/MissionGroup/level_objects/items.level.json").splitlines()]
    for obj in placements:
        if "/sidewalks/" not in obj.get("shapeName", ""):
            continue
        if (obj.get("position", [0, 0, 0]) != [0, 0, 0] or
                obj.get("scale", [1, 1, 1]) != [1, 1, 1] or
                obj.get("rotationMatrix", [1,0,0,0,1,0,0,0,1]) != [1,0,0,0,1,0,0,0,1]):
            raise ValueError("A sidewalk placement uses a non-identity transform")

    @lru_cache(maxsize=32)
    def tile(i, j):
        key = "_".join(str(n).replace("-", "m") for n in (i, j))
        name = level + f"map_assets/custom_assets/sidewalks/sidewalks_{key}.dae"
        if name not in archive.NameToInfo:
            return np.empty((0, 3, 2))
        root = ET.fromstring(archive.read(name))
        materials = {m.get("id"): m.get("name") for m in root.findall(".//{*}library_materials/{*}material")}
        result = []
        for node in root.findall(".//{*}visual_scene//{*}node"):
            transform = node.find("{*}matrix")
            if transform is not None and not np.allclose(np.fromstring(transform.text, sep=" "), np.eye(4).ravel()):
                raise ValueError("A sidewalk mesh uses a non-identity transform")
            inst = node.find("{*}instance_geometry")
            if inst is None or node.get("name", "").lower().startswith("col"):
                continue
            kerbs = {m.get("symbol") for m in inst.findall(".//{*}instance_material")
                     if materials.get(m.get("target")[1:]) == "mapng_curbs"}
            geom_id = inst.get("url")[1:]
            mesh = root.find(f'.//{{*}}geometry[@id="{geom_id}"]/{{*}}mesh')
            for triangles in mesh.findall("{*}triangles"):
                if triangles.get("material") not in kerbs:
                    continue
                inputs = triangles.findall("{*}input")
                stride = 1 + max(int(a.get("offset", 0)) for a in inputs)
                vertex = next(a for a in inputs if a.get("semantic") == "VERTEX")
                vid = vertex.get("source")[1:]
                pid = mesh.find(f'{{*}}vertices[@id="{vid}"]/{{*}}input[@semantic="POSITION"]').get("source")[1:]
                xyz = np.fromstring(mesh.find(f'{{*}}source[@id="{pid}"]/{{*}}float_array').text, sep=" ").reshape(-1, 3)
                indices = np.fromstring(triangles.find("{*}p").text, sep=" ", dtype=int).reshape(-1, stride)
                result.append(xyz[indices[:, int(vertex.get("offset", 0))].reshape(-1, 3), :2])
        return np.concatenate(result) if result else np.empty((0, 3, 2))
    return tile


def intersections(triangles, point, tangent, reach):
    nearby = ((triangles.min(axis=1) < point + reach) & (triangles.max(axis=1) > point - reach)).all(axis=1)
    delta = triangles[nearby] - point
    along = delta @ tangent
    across = delta @ np.array([tangent[1], -tangent[0]])
    hits = []
    for first, second in ((0, 1), (1, 2), (2, 0)):
        a, b = along[:, first], along[:, second]
        keep = (a * b <= 0) & (abs(a - b) > 1e-8)
        x, y = across[keep, first], across[keep, second]
        hits.extend(x + (y - x) * a[keep] / (a[keep] - b[keep]))
    return hits


def measure(nodes, tile):
    points = nodes[:, :2]
    distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    def position(t):
        return np.array([np.interp(t, distance, points[:, axis]) for axis in (0, 1)])

    samples = np.arange(4, distance[-1] - 4, 4)
    widths = []
    for at in samples:
        point = position(at)
        tangent = position(at + 1) - position(at - 1)
        length = np.linalg.norm(tangent)
        if length < 1e-6:
            continue
        tangent /= length
        hits = []
        cols, rows = [range(math.floor((q - 9) / 256), math.floor((q + 9) / 256) + 1) for q in point]
        for col in cols:
            for row in rows:
                hits.extend(intersections(tile(col, row), point, tangent, 9))
        left = max((x for x in hits if -8 < x < 0), default=None)
        right = min((x for x in hits if 0 < x < 8), default=None)
        if left is not None and right is not None:
            widths.append(right - left)
    return {"min_road_node_m": float(nodes[:, 3].min()), "max_road_node_m": float(nodes[:, 3].max()),
            "cross_sections": len(samples), "two_kerbs": len(widths),
            "median_kerb_gap_m": round(float(np.median(widths)), 3) if widths else None}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("sections", nargs="+", help="Decal_Roads group names, e.g. The_Hawthorns_2")
    args = parser.parse_args()
    with ZipFile(args.archive) as archive:
        level = next(k[:-len("info.json")] for k in archive.namelist()
                     if k.startswith("levels/") and k.count("/") == 2 and k.endswith("/info.json"))
        tile = kerb_tiles(archive, level)
        for section in args.sections:
            path = level + f"main/MissionGroup/Decal_Roads/{section}/items.level.json"
            records = [json.loads(line) for line in archive.read(path).splitlines()]
            for road in records:
                if road.get("drivability", 0) > 0 and len(road.get("nodes", [])) > 1:
                    print(section, road.get("name", ""), json.dumps(measure(np.asarray(road["nodes"]), tile)))
