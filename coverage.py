"""Check that the configured map square contains the required places."""
import argparse
import json
import math
from pathlib import Path

METRES_PER_DEGREE = 111320.0


def bounds(settings):
    """Return the WGS84 bounds of the square described by map-settings.json."""
    latitude = settings["centre"]["latitude"]
    longitude = settings["centre"]["longitude"]
    half = settings["extentMetres"] / 2
    dlat = half / METRES_PER_DEGREE
    dlon = half / (METRES_PER_DEGREE * math.cos(math.radians(latitude)))
    return {"west": longitude - dlon, "east": longitude + dlon,
            "south": latitude - dlat, "north": latitude + dlat}


def edge_margin_m(bounds_, latitude, longitude):
    """Return the shortest distance from a point to the square's edge."""
    north = (bounds_["north"] - latitude) * METRES_PER_DEGREE
    south = (latitude - bounds_["south"]) * METRES_PER_DEGREE
    east = (bounds_["east"] - longitude) * METRES_PER_DEGREE * math.cos(math.radians(latitude))
    west = (longitude - bounds_["west"]) * METRES_PER_DEGREE * math.cos(math.radians(latitude))
    return min(north, south, east, west)


def check(settings, places):
    """Return a row per place with its edge margin and pass state."""
    box = bounds(settings)
    margin = places.get("required_margin_m", 0)
    required = set(places.get("required", []))
    rows = []
    for place in places["places"]:
        distance = edge_margin_m(box, place["latitude"], place["longitude"])
        rows.append({"name": place["name"], "required": place["name"] in required,
                     "edge_margin_m": round(distance, 1),
                     "inside": distance > 0,
                     "pass": place["name"] not in required or distance >= margin})
    return box, rows


def verify(settings, places):
    """Raise if a required place lies outside the square or its margin."""
    box, rows = check(settings, places)
    failures = [row for row in rows if not row["pass"]]
    if failures:
        detail = ", ".join(f"{row['name']} ({row['edge_margin_m']} m)" for row in failures)
        raise ValueError(f"Map square misses required places: {detail}")
    return box, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("settings", type=Path)
    parser.add_argument("places", type=Path)
    args = parser.parse_args()
    settings = json.loads(args.settings.read_text())
    places = json.loads(args.places.read_text())
    box, rows = verify(settings, places)
    print(f"square: {box['west']:.4f} to {box['east']:.4f}, "
          f"{box['south']:.4f} to {box['north']:.4f}")
    for row in rows:
        mark = "ok" if row["pass"] else "FAIL"
        print(f"{mark:4} {row['name']}: {row['edge_margin_m']} m to edge")


if __name__ == "__main__":
    main()
