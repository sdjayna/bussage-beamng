"""Measure deck mouths, two-metre faceting and crossfall on a shipped level."""
import argparse
import json
import math
import struct
from pathlib import Path
from zipfile import ZipFile
import numpy as np
from road_surface import DECK_CLEAR_M, GROUND_TOL_M, REASSERT_END_M, is_carriageway, lines, mouth_blend, path_samples, sample, terrain_materials, terrain_world

ORIGIN = 4096
# Regression gates, set just beyond the 9 Dec 2026 measured surface. A mouth
# must sit at the designed clearance, never above the deck and never deeper
# than 80 mm. The crossfall gate covers hillside footways as well as
# carriageways; the crown gate enforces the restored crown.
GATES = {
    "mouths_above_deck": 0,
    "mouths_deeper_than_80mm": 0,
    "mouths_at_clearance": "all",
    "facet_p95_deg": 1.0,
    "facet_p99_deg": 2.0,
    "crossfall_p99_pct": 35.0,
    "crown_p95_min_pct": 2.0,
    "crown_p99_max_pct": 4.0,
    "bump_angle_p95_deg": 0.6,
    "bump_angle_p99_deg": 2.0,
    "bump_chord_p95_mm": 15.0,
    "bump_chord_p99_mm": 50.0,
    "carriageway_crossfall_p95_pct": 4.0,
    "carriageway_crossfall_p99_pct": 8.0,
    "asphalt_cover_pct": 98.0,
}


def level(archive):
    paths = archive.namelist()
    root = next(p[:-9] for p in paths
                if p.startswith("levels/") and p.count("/") == 2
                and p.endswith("/info.json"))
    terrain_path = root + "art/terrains/terrain.ter"
    terrain = archive.read(terrain_path)
    n = struct.unpack_from("<I", terrain, 1)[0]
    if terrain[0] != 9:
        raise ValueError("Unexpected terrain header")
    block = next((o for o in lines(archive.read(
        root + "main/MissionGroup/level_objects/items.level.json"))
        if o.get("class") == "TerrainBlock"), None)
    if block is None:
        raise ValueError("Missing TerrainBlock")
    field = terrain_world(
        np.frombuffer(terrain, "<u2", n * n, 5).reshape(n, n).astype(np.float32),
        float(block["position"][2]), float(block["maxHeight"]))
    roads = []
    for name in paths:
        if "/Decal_Roads/" not in name or not name.endswith("items.level.json"):
            continue
        for o in lines(archive.read(name)):
            if (o.get("class") == "DecalRoad" and o.get("drivability", 0) > 0
                    and len(o.get("nodes", [])) >= 2):
                roads.append((o["__parent"], o["nodes"],
                              bool(o.get("overObjects", False))
                              or o["__parent"] == "London_Road_38"))
    return root, n, field, roads


def terrain_layers(archive, root, n):
    """The terrain layer map and its material names from the shipped ZIP."""
    terrain = archive.read(root + "art/terrains/terrain.ter")
    classes = np.frombuffer(terrain, np.uint8, n * n, 5 + 2 * n * n).reshape(n, n)
    return classes, terrain_materials(terrain, n)


def deck_mouths(roads):
    """Outer ends of deck chains with their names, matching road_surface."""
    sections = [(name, nodes) for name, nodes, deck in roads
                if deck and len(nodes) >= 2]
    endpoints = [(index, nodes[0]) for index, (_, nodes) in enumerate(sections)]
    endpoints += [(index, nodes[-1]) for index, (_, nodes) in enumerate(sections)]
    mouths = []
    for index, (name, nodes) in enumerate(sections):
        for order in (nodes, nodes[::-1]):
            a, b = np.array(order[0]), np.array(order[1])
            interior = any(
                math.hypot(a[0] - point[0], a[1] - point[1]) < 3
                for other, point in endpoints if other != index)
            if interior:
                continue
            dist = math.hypot(*(a[:2] - b[:2]))
            if dist > .15:
                mouths.append((name, a, (a[2] - b[2]) / dist))
    return mouths


def percentiles(values):
    if not values:
        return []
    return [round(float(v), 2) for v in np.percentile(values, [50, 95, 99, 100])]


def mouth_zones(field, roads):
    """Deck-mouth pads as centre, radius; pads ramp the ground by design."""
    zones = []
    for _, end, _ in deck_mouths(roads):
        delta = float(sample(field, end[0], end[1], 2)) - end[2]
        zones.append((end[0], end[1], mouth_blend(-(delta + DECK_CLEAR_M))))
    return zones


def node_bumps(field, roads):
    """Measure the exported node spline the car drives on.

    The field audit samples the terrain grid; a DecalRoad node can sit off
    that field because MapNG's own coarse elevation was preserved. This
    metric reads the nodes themselves. Three kinds of node are excluded so
    the gate covers ordinary ground carriageways: service roads and unnamed
    `road_*` stubs, nodes standing off the field (embankments and deck
    approaches), and nodes inside a deck-mouth pad, where the pad ramps the
    ground to the designed clearance by design.
    """
    zones = mouth_zones(field, roads)
    angles = []
    chords = []
    elevated = 0
    near_mouth = 0
    excluded = 0
    for name, nodes, deck in roads:
        if deck or len(nodes) < 3 or name.startswith(("service_", "road_")):
            continue
        v = np.array(nodes, dtype=float)
        d = np.hypot(*np.diff(v[:, :2], axis=0).T)
        good = d > 0.05
        if good.sum() < 2:
            continue
        ground = np.abs(v[:, 2]
                        - sample(field, v[:, 0], v[:, 1], 2)) <= GROUND_TOL_M
        near = np.zeros(len(v), dtype=bool)
        for ex, ey, radius in zones:
            near |= np.hypot(v[:, 0] - ex, v[:, 1] - ey) <= radius
        elevated += int((~ground).sum())
        near_mouth += int(near.sum())
        excluded += int((~(ground & ~near)).sum())
        keep = ground & ~near
        slope = np.diff(v[:, 2]) / d
        pairs = good[:-1] & good[1:] & keep[:-2] & keep[1:-1] & keep[2:]
        angle = np.abs(np.degrees(np.arctan(slope[1:])
                                  - np.arctan(slope[:-1])))[pairs]
        chord = np.abs(v[1:-1, 2] - (v[:-2, 2] + v[2:, 2]) * .5) * 1000
        angles.extend(angle.tolist())
        chords.extend(chord[pairs].tolist())
    return {
        "samples": len(angles),
        "excluded_nodes": {"total": excluded, "elevated": elevated,
                            "deck_mouth": near_mouth},
        "angle_deg": percentiles(angles),
        "chord_mm": percentiles(chords),
    }


def sample_spans(nodes, step=2):
    points = path_samples(nodes)
    if points is None:
        return None
    x, y, dx, dy, width = points
    index = np.arange(0, len(x) - step, step)
    if len(index) < 3:
        return None
    return x[index], y[index], dx[index], dy[index], width[index]


def carriageway_crossfall(field, roads):
    """Left-right bank on ordinary carriageways away from deck mouths.

    The across-way solve diffused a hillside through the shoulder fade and
    tilted narrow lanes up to 44% across, spending tyre grip before the car
    can turn. This metric gates the reasserted carriageway plane. Samples
    inside the end taper are excluded: a junction keeps the blended surface
    by design, and the node-bump gate still covers the nodes there.
    """
    zones = mouth_zones(field, roads)
    values = []
    for name, nodes, deck in roads:
        if deck or not is_carriageway(name):
            continue
        spans = sample_spans(nodes)
        if spans is None:
            continue
        x, y, dx, dy, width = spans
        near = np.zeros(len(x), dtype=bool)
        for ex, ey, radius in zones:
            near |= np.hypot(x - ex, y - ey) <= radius
        dist = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        near |= np.minimum(dist, dist[-1] - dist) < REASSERT_END_M
        span = np.minimum(np.clip(width / 2, 1.3, 10.) * .55, 2.)
        left = sample(field, x - dy * span, y + dx * span, 2)
        right = sample(field, x + dy * span, y - dx * span, 2)
        cross = np.abs((left - right) / (2 * span)) * 100
        values.extend(cross[~near].tolist())
    return {"samples": len(values), "percent": percentiles(values)}


def ground_cover(classes, names, roads):
    """Asphalt ground-model share of the outer tyre line.

    A DecalRoad is a decal; BeamNG reads grip from the terrain material's
    groundmodel beneath it. Sample the line the outer tyre takes in a bend
    (1.5 m from the centre) and a shoulder margin (2 m), skipping tunnel
    holes.
    """
    asphalt = {index for index, name in enumerate(names)
               if name in ("asphalt", "Concrete")}
    if not asphalt:
        return {"samples": 0, "asphalt_pct_at_1_5_m": 0.,
                "asphalt_pct_at_2_m": 0., "materials": names}
    n = len(classes)
    hits = {1.5: 0, 2.0: 0}
    total = {1.5: 0, 2.0: 0}
    for name, nodes, deck in roads:
        if deck or not is_carriageway(name):
            continue
        spans = sample_spans(nodes)
        if spans is None:
            continue
        x, y, dx, dy, width = spans
        for offset in (1.5, 2.0):
            for side in (-1, 1):
                i = np.clip((x + side * dy * offset + 4096) / 2, 0, n - 1).astype(int)
                j = np.clip((y - side * dx * offset + 4096) / 2, 0, n - 1).astype(int)
                layer = classes[j, i]
                keep = layer != 255
                total[offset] += int(keep.sum())
                hits[offset] += int(np.isin(layer[keep], list(asphalt)).sum())

    def share(offset):
        return round(100. * hits[offset] / max(1, total[offset]), 1)

    return {"samples": total[1.5],
            "asphalt_pct_at_1_5_m": share(1.5),
            "asphalt_pct_at_2_m": share(2.0),
            "materials": names}


def measure(field, roads, classes=None, names=None):
    mouths = deck_mouths(roads)
    mouth_deltas = []
    above = []
    below = []
    for name, end, slope in mouths:
        delta = (float(sample(field, end[0], end[1], 2)) - end[2]) * 1000
        mouth_deltas.append(delta)
        if delta > 0:
            above.append({"road": name, "x": round(float(end[0]), 1),
                          "y": round(float(end[1]), 1),
                          "above_mm": round(delta, 1)})
        if delta < -80:
            below.append({"road": name, "x": round(float(end[0]), 1),
                          "y": round(float(end[1]), 1),
                          "below_mm": round(delta, 1)})
    facets = []
    crossfalls = []
    crowns = []
    worst_facets = []
    worst_cross = []
    per_road = {}
    for name, nodes, deck in roads:
        if deck:
            continue
        spans = sample_spans(nodes)
        if spans is None:
            continue
        x, y, dx, dy, width = spans
        h = sample(field, x, y, 2)
        slope = np.diff(h) / 2
        angle = np.abs(np.degrees(np.arctan(slope[1:]) - np.arctan(slope[:-1])))
        span = np.minimum(np.clip(width / 2, 1.3, 10.) * .55, 2.)
        left = sample(field, x - dy * span, y + dx * span, 2)
        right = sample(field, x + dy * span, y - dx * span, 2)
        centre = sample(field, x, y, 2)
        cross = np.abs((left - right) / (2 * span)) * 100
        crown = np.abs((centre - (left + right) * .5) / span) * 100
        facets.extend(angle.tolist())
        crossfalls.extend(cross.tolist())
        crowns.extend(crown.tolist())
        for i, value in enumerate(angle):
            if value >= 1.:
                worst_facets.append({"road": name, "x": round(float(x[i]), 1),
                                     "y": round(float(y[i]), 1),
                                     "angle_deg": round(float(value), 2),
                                     "grade_pct": round(float(slope[i]) * 100, 1)})
        for i, value in enumerate(cross):
            if value >= 4.:
                worst_cross.append({"road": name, "x": round(float(x[i]), 1),
                                    "y": round(float(y[i]), 1),
                                    "crossfall_pct": round(float(value), 1)})
        entry = per_road.setdefault(name, {"facets": [], "cross": [], "crown": [],
                                           "widths": [], "length_m": 0.})
        entry["facets"].extend(angle.tolist())
        entry["cross"].extend(cross.tolist())
        entry["crown"].extend(crown.tolist())
        entry["widths"].extend(width.tolist())
        entry["length_m"] = round(float(np.sum(np.hypot(*np.diff(
            np.array(nodes, dtype=float)[:, :2], axis=0).T))), 1)
    worst_facets.sort(key=lambda row: -row["angle_deg"])
    worst_cross.sort(key=lambda row: -row["crossfall_pct"])
    ranked = sorted(
        ({"road": name, "length_m": values["length_m"],
          "width_min_m": round(float(min(values["widths"])), 1),
          "width_mean_m": round(float(np.mean(values["widths"])), 1),
          "samples": len(values["facets"]),
          "facet_p95_deg": percentiles(values["facets"])[1],
          "facet_max_deg": percentiles(values["facets"])[3],
          "crossfall_p95_pct": percentiles(values["cross"])[1],
          "crown_p95_pct": percentiles(values["crown"])[1]}
         for name, values in per_road.items() if values["facets"]),
        key=lambda row: -row["facet_p95_deg"])
    return {
        "mouths": {
            "count": len(mouths),
            "above_deck": len(above),
            "at_clearance_mm": sum(1 for d in mouth_deltas
                                   if abs(d + DECK_CLEAR_M * 1000) <= 5),
            "deeper_than_80mm": len(below),
            "delta_mm": percentiles(mouth_deltas),
            "worst_above": sorted(above, key=lambda row: -row["above_mm"]),
            "worst_below": sorted(below, key=lambda row: row["below_mm"]),
        },
        "facets": {
            "samples": len(facets),
            "degrees": percentiles(facets),
            "worst": worst_facets[:25],
            "per_road": ranked,
        },
        "crossfall": {
            "samples": len(crossfalls),
            "percent": percentiles(crossfalls),
            "worst": worst_cross[:25],
            # Crossfall is left-right bank in percent. A symmetric crown
            # reads zero here, so the crown block measures centre against
            # both edges.
        },
        "crown": {
            "samples": len(crowns),
            "percent": percentiles(crowns),
            "typical_uk_percent": 2.5,
            "p95_percent": percentiles(crowns)[1],
            "p99_percent": percentiles(crowns)[2],
            "status": "crowned" if percentiles(crowns)[1] >= 2.0 else "flat",
        },
        "bumps": node_bumps(field, roads),
        "carriageway": carriageway_crossfall(field, roads),
        "ground_cover": ground_cover(classes, names, roads) if classes is not None else {},
    }


def gate(report):
    """Name every regression the shipped surface fails."""
    failures = []
    mouths = report["mouths"]
    if mouths["above_deck"] > GATES["mouths_above_deck"]:
        failures.append(f"{mouths['above_deck']} mouths above the deck")
    if mouths["deeper_than_80mm"] > GATES["mouths_deeper_than_80mm"]:
        failures.append(f"{mouths['deeper_than_80mm']} mouths deeper than 80 mm")
    if mouths["at_clearance_mm"] != mouths["count"]:
        failures.append(f"{mouths['count'] - mouths['at_clearance_mm']} mouths off "
                        f"the {DECK_CLEAR_M * 1000:.0f} mm clearance")
    facets = report["facets"]["degrees"]
    if facets and facets[1] > GATES["facet_p95_deg"]:
        failures.append(f"facet p95 {facets[1]:.2f} deg above "
                        f"{GATES['facet_p95_deg']:.1f}")
    if facets and facets[2] > GATES["facet_p99_deg"]:
        failures.append(f"facet p99 {facets[2]:.2f} deg above "
                        f"{GATES['facet_p99_deg']:.1f}")
    cross = report["crossfall"]["percent"]
    if cross and cross[2] > GATES["crossfall_p99_pct"]:
        failures.append(f"crossfall p99 {cross[2]:.1f}% above "
                        f"{GATES['crossfall_p99_pct']:.1f}%")
    crown = report["crown"]["percent"]
    if crown and crown[1] < GATES["crown_p95_min_pct"]:
        failures.append(f"crown p95 {crown[1]:.1f}% below "
                        f"{GATES['crown_p95_min_pct']:.1f}%")
    if crown and crown[2] > GATES["crown_p99_max_pct"]:
        failures.append(f"crown p99 {crown[2]:.1f}% above "
                        f"{GATES['crown_p99_max_pct']:.1f}%")
    bumps = report.get("bumps", {})
    angle = bumps.get("angle_deg", [])
    chord = bumps.get("chord_mm", [])
    if angle and angle[1] > GATES["bump_angle_p95_deg"]:
        failures.append(f"node angle p95 {angle[1]:.2f} deg above "
                        f"{GATES['bump_angle_p95_deg']:.1f}")
    if angle and angle[2] > GATES["bump_angle_p99_deg"]:
        failures.append(f"node angle p99 {angle[2]:.2f} deg above "
                        f"{GATES['bump_angle_p99_deg']:.1f}")
    if chord and chord[1] > GATES["bump_chord_p95_mm"]:
        failures.append(f"node chord p95 {chord[1]:.1f} mm above "
                        f"{GATES['bump_chord_p95_mm']:.1f}")
    if chord and chord[2] > GATES["bump_chord_p99_mm"]:
        failures.append(f"node chord p99 {chord[2]:.1f} mm above "
                        f"{GATES['bump_chord_p99_mm']:.1f}")
    carriage = report.get("carriageway", {}).get("percent", [])
    if carriage and carriage[1] > GATES["carriageway_crossfall_p95_pct"]:
        failures.append(f"carriageway crossfall p95 {carriage[1]:.1f}% above "
                        f"{GATES['carriageway_crossfall_p95_pct']:.1f}%")
    if carriage and carriage[2] > GATES["carriageway_crossfall_p99_pct"]:
        failures.append(f"carriageway crossfall p99 {carriage[2]:.1f}% above "
                        f"{GATES['carriageway_crossfall_p99_pct']:.1f}%")
    cover = report.get("ground_cover", {})
    if cover.get("samples"):
        for offset in ("1_5", "2"):
            value = cover[f"asphalt_pct_at_{offset}_m"]
            if value < GATES["asphalt_cover_pct"]:
                failures.append(f"asphalt ground model {value:.1f}% at "
                                f"{offset.replace('_', '.')} m below "
                                f"{GATES['asphalt_cover_pct']:.0f}%")
    return failures


def audit(source):
    with ZipFile(source) as archive:
        root, n, field, roads = level(archive)
        classes, names = terrain_layers(archive, root, n)
        report = {"level": root.strip("/"), "terrain_samples": n,
                  "roads": len(roads),
                  "deck_sections": sum(deck for _, _, deck in roads)}
        report.update(measure(field, roads, classes, names))
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--gate", action="store_true",
                        help="fail on a mouth lip, drop, facet or crossfall regression")
    parser.add_argument("--datasheet", type=Path,
                        help="write one row per ordinary road")
    arguments = parser.parse_args()
    data = audit(arguments.source)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    if arguments.out:
        arguments.out.parent.mkdir(parents=True, exist_ok=True)
        arguments.out.write_text(text + "\n", encoding="utf-8")
        print(arguments.out)
    else:
        print(text)
    if arguments.datasheet:
        arguments.datasheet.parent.mkdir(parents=True, exist_ok=True)
        fields = ("road", "length_m", "width_min_m", "width_mean_m", "samples",
                  "facet_p95_deg", "facet_max_deg", "crossfall_p95_pct",
                  "crown_p95_pct")
        lines = [",".join(fields)]
        lines += [",".join(str(row[field]) for field in fields)
                  for row in data["facets"]["per_road"]]
        arguments.datasheet.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(arguments.datasheet)
    if arguments.gate:
        failures = gate(data)
        if failures:
            print("Surface gate failed:")
            for failure in failures:
                print(" -", failure)
            raise SystemExit(1)
        print("Surface gate passed.")
