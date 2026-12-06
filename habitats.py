"""Read Natural England's Priority Habitats Inventory and convert it to level coordinates.

The inventory is published under the Open Government Licence v3.0 and served keyless by
Natural England's ArcGIS REST endpoint. Woodland polygons fill canopy gaps in the
vegetation pass; grassland and orchard polygons colour open ground in the open edition.
"""
import argparse
import json
import math
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date
from pathlib import Path

SERVICE = ("https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/"
           "Priority_Habitats_Inventory_England/FeatureServer/0/query")
LICENCE = "Open Government Licence v3.0"
ATTRIBUTION = "© Natural England copyright and database right, Priority Habitats Inventory"
GROUND = {"DWOOD": 3, "LCGRA": 4, "GQSIG": 6, "TORCH": 6, "LMEAD": 6}
METRES_PER_DEGREE = 111320.0


def fetch(bounds, timeout=60):
    """Return the habitat FeatureCollection that intersects a WGS84 bounds box."""
    envelope = ",".join(str(bounds[key]) for key in ("west", "south", "east", "north"))
    query = urllib.parse.urlencode({
        "where": "1=1", "geometry": envelope, "geometryType": "esriGeometryEnvelope",
        "inSR": "4326", "outSR": "4326", "outFields": "HabCodes,MainHabs",
        "returnGeometry": "true", "f": "geojson"})
    with urllib.request.urlopen(SERVICE + "?" + query, timeout=timeout) as response:
        return json.load(response)


def counts(collection):
    """Return a count per habitat code, ordered by code."""
    return dict(sorted(Counter(f["properties"].get("HabCodes", "")
                              for f in collection["features"]).items()))


def rings(features, codes=None):
    """Yield (code, exterior ring) pairs, optionally filtered to chosen codes."""
    for feature in features:
        code = feature["properties"].get("HabCodes", "")
        if codes is not None and code not in codes:
            continue
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            continue
        coordinates = geometry.get("coordinates") or []
        if not coordinates:
            continue
        yield code, [(float(point[0]), float(point[1])) for point in coordinates[0]]


def local_rings(collection, bounds, codes=None):
    """Return rings as (code, [(x, y)...]) in level metres for an 8192 m square."""
    width = bounds["east"] - bounds["west"]
    height = bounds["north"] - bounds["south"]
    return [(code, [((lon - bounds["west"]) / width * 8192 - 4096,
                     (lat - bounds["south"]) / height * 8192 - 4096)
                    for lon, lat in ring])
            for code, ring in rings(collection["features"], codes)]


def grid_rings(collection, bounds, samples, codes=None):
    """Return rings as (code, [(x, y)...]) in raster cells for an n-sample terrain."""
    width = bounds["east"] - bounds["west"]
    height = bounds["north"] - bounds["south"]
    return [(code, [((lon - bounds["west"]) / width * samples,
                     (lat - bounds["south"]) / height * samples)
                    for lon, lat in ring])
            for code, ring in rings(collection["features"], codes)]


def write(collection, path, bounds):
    """Write the collection and a metadata sidecar beside it."""
    path.write_text(json.dumps(collection, separators=(",", ":")))
    meta = {"dataset": "Priority Habitats Inventory England",
            "licence": LICENCE, "attribution": ATTRIBUTION,
            "endpoint": SERVICE, "observed": date.today().isoformat(),
            "bounds": {key: round(bounds[key], 6) for key in ("west", "south", "east", "north")},
            "counts": counts(collection)}
    path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def drift(stored, live):
    """Return codes whose live count differs from the stored count by more than 20%."""
    changed = {}
    for code, count in live.items():
        old = stored.get(code, 0)
        if old == 0 or abs(count - old) > old * 0.2:
            changed[code] = {"stored": old, "live": count}
    return changed


def square(bounds):
    """Return the eight-character box used for coverage checks."""
    return (bounds["west"], bounds["south"], bounds["east"], bounds["north"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("fetch", "check"))
    parser.add_argument("--settings", type=Path, default=Path("map-settings.json"))
    parser.add_argument("--source", type=Path, default=Path("sources/natural-england-habitats.geojson"))
    args = parser.parse_args()
    settings = json.loads(args.settings.read_text())
    from coverage import bounds as square_bounds
    bounds = square_bounds(settings)
    if args.command == "fetch":
        collection = fetch(bounds)
        meta = write(collection, args.source, bounds)
        print(f"observed {meta['observed']}: {meta['counts']}")
        return
    stored = json.loads(args.source.read_text())
    live = fetch(bounds)
    changed = drift(counts(stored), counts(live))
    print(f"stored {counts(stored)}")
    print(f"live   {counts(live)}")
    if "DWOOD" not in counts(live) or not counts(live)["DWOOD"]:
        raise SystemExit("Live inventory has no deciduous woodland in the square")
    if changed:
        raise SystemExit(f"Source drift: {changed}")


if __name__ == "__main__":
    main()
