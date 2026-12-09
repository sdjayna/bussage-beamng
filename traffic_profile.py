"""Encode measured DfT traffic profiles into the Bussage level. Python 3.10+."""
import argparse
import json
import re
from collections import defaultdict
from math import floor, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).parent
PROFILE = HERE / "traffic_profile.json"
HOOK = HERE / "traffic_hook.lua"
SCHEMA = 2
PROFILE_COUNT = 34
HOST_GROUP_COUNT = 30
HOST_MAX_OFFSET_M = 10.0
SEGMENT_M = 40.0
BASE_OBJECT = re.compile(r"_(b\d*|l\d+)$")
EXCLUDED_PARENTS = ("footway", "cycleway", "bridleway", "path", "steps", "track",
                    "byway", "service_driveway", "service_road", "road_")


def target(vph):
    """Active cars for a measured hourly flow: one per minute, at least one above 1 vph."""
    if vph < 1:
        return 0
    return max(1, floor(vph / WINDOW_S + 0.5))


WINDOW_S = 60


def base_parent(name):
    """The named road without its OSM way suffix, so Bath_Road_22 joins Bath_Road."""
    return re.sub(r"_\d+$", "", str(name))


def read_roads(archive):
    """Carriageway DecalRoads, one base or lane section per OSM way, from the source ZIP."""
    by_parent = defaultdict(list)
    for member in archive.namelist():
        if not member.startswith("levels/") or not member.endswith("items.level.json"):
            continue
        for line in archive.read(member).decode().splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            name = str(obj.get("name", ""))
            parent = str(obj.get("__parent", ""))
            if (obj.get("class") != "DecalRoad" or not name.startswith("dr_")
                    or not parent or len(obj.get("nodes") or []) < 2):
                continue
            if base_parent(parent).startswith(EXCLUDED_PARENTS):
                continue
            if float(obj.get("drivability", 1)) <= 0:
                continue
            by_parent[parent].append(obj)
    roads = []
    for parent, objects in sorted(by_parent.items()):
        chosen = [o for o in objects if BASE_OBJECT.search(str(o.get("name")))]
        if not chosen:
            chosen = [o for o in objects if str(o.get("name")).endswith("_ai")]
        for obj in chosen:
            roads.append({
                "parent": base_parent(parent),
                "name": str(obj.get("name")),
                "nodes": [(float(n[0]), float(n[1])) for n in obj["nodes"]],
            })
    if not roads:
        raise ValueError("no carriageway DecalRoads in the source ZIP")
    return roads


def segment_distance(a, b, x, y):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    if length2 == 0:
        return hypot(x - a[0], y - a[1])
    t = ((x - a[0]) * dx + (y - a[1]) * dy) / length2
    t = max(0.0, min(1.0, t))
    return hypot(x - (a[0] + t * dx), y - (a[1] + t * dy))


def road_distance(road, x, y):
    return min(segment_distance(a, b, x, y)
               for a, b in zip(road["nodes"], road["nodes"][1:]))


def host_for(profile, roads):
    """The nearest named carriageway to a count point, and its offset in metres."""
    road = min(roads, key=lambda r: road_distance(r, profile["x"], profile["y"]))
    return road, road_distance(road, profile["x"], profile["y"])


def groups(profile):
    """The named road groups, sorted; a profile belongs to its count point's host."""
    return sorted({p["host"] for p in profile["profiles"]})


def decimate(nodes):
    """Polyline points at least SEGMENT_M apart, keeping both ends."""
    points = [nodes[0]]
    last = nodes[0]
    distance = 0.0
    for node in nodes[1:]:
        distance += hypot(node[0] - last[0], node[1] - last[1])
        last = node
        if distance >= SEGMENT_M:
            points.append(node)
            distance = 0.0
    if points[-1] != nodes[-1]:
        points.append(nodes[-1])
    return points


def road_segments(roads, hosts):
    """Flat segments with a group index, decimated for the embedded Lua table."""
    segments = []
    for group, host in enumerate(hosts, 1):
        for road in roads:
            if road["parent"] != host:
                continue
            points = decimate(road["nodes"])
            for a, b in zip(points, points[1:]):
                row = (round(a[0], 1), round(a[1], 1), round(b[0], 1), round(b[1], 1), group)
                if hypot(row[2] - row[0], row[3] - row[1]) >= 0.1:
                    segments.append(row)
    return segments


def road_stats(roads, hosts):
    """Provenance for the road layer: groups, objects, object length and segments."""
    objects = [r for r in roads if r["parent"] in hosts]
    length = sum(hypot(b[0] - a[0], b[1] - a[1])
                 for road in objects for a, b in zip(road["nodes"], road["nodes"][1:]))
    return {"count": len(hosts), "objects": len(objects), "length_m": round(length, 1),
            "segment_m": SEGMENT_M, "segments": len(road_segments(roads, hosts))}


def lua_table(profiles, hosts):
    """The embedded profile table. BeamNG loads mainLevel.lua, so no runtime file read."""
    rows = []
    for p in profiles:
        values = ",".join(str(round(v, 1)) for v in p["hours"])
        group = hosts.index(p["host"]) + 1
        rows.append(f"{{cp={p['cp']},x={round(p['x'], 1)},y={round(p['y'], 1)},"
                    f"g={group},yr={p['aadf_year']},v={{{values}}}}}")
    return "local P = {\n" + ",\n".join(rows) + "\n}\n"


def road_table(segments):
    rows = [f"{{{a},{b},{c},{d},{group}}}" for a, b, c, d, group in segments]
    return "local R = {\n" + ",\n".join(rows) + "\n}\n"


def main_level(profile, roads, hook):
    """The level Lua: embedded profiles and road segments, then the guarded hook."""
    hosts = groups(profile)
    return (lua_table(profile["profiles"], hosts)
            + road_table(road_segments(roads, hosts)) + hook).encode()


def validate(profile, roads=None):
    if profile.get("schema") != SCHEMA:
        raise ValueError("traffic_profile.json schema")
    profiles = profile.get("profiles")
    if not isinstance(profiles, list) or len(profiles) != PROFILE_COUNT:
        raise ValueError(f"expected {PROFILE_COUNT} profiles")
    cps = set()
    for p in profiles:
        if p["cp"] in cps:
            raise ValueError(f"duplicate count point {p['cp']}")
        cps.add(p["cp"])
        if len(p["hours"]) != 24:
            raise ValueError(f"profile {p['cp']} needs 24 hours")
        if abs(hypot(p["x"], p["y"])) > hypot(4096, 4096):
            raise ValueError(f"profile {p['cp']} outside the level")
        if abs(sum(p["hours"]) - p["aadf"]) > 2:
            raise ValueError(f"profile {p['cp']} does not sum to AADF")
        if [target(v) for v in p["hours"]] != p["targets"]:
            raise ValueError(f"profile {p['cp']} target rule")
        if not isinstance(p.get("host"), str) or not p["host"]:
            raise ValueError(f"profile {p['cp']} host")
        offset = p.get("host_offset_m")
        if not isinstance(offset, (int, float)) or not 0 <= offset <= HOST_MAX_OFFSET_M:
            raise ValueError(f"profile {p['cp']} host offset")
    hosts = groups(profile)
    if len(hosts) != HOST_GROUP_COUNT:
        raise ValueError(f"expected {HOST_GROUP_COUNT} road groups")
    if roads is not None:
        for p in profiles:
            road, distance = host_for(p, roads)
            if road["parent"] != p["host"]:
                raise ValueError(f"profile {p['cp']} host mismatch")
            if abs(round(distance, 1) - p["host_offset_m"]) > 0.2:
                raise ValueError(f"profile {p['cp']} host offset drift")
        if profile.get("road_groups") != road_stats(roads, hosts):
            raise ValueError("road_groups stats")
        if not road_segments(roads, hosts):
            raise ValueError("empty road table")


def annotate(profile, roads):
    """Attach the nearest named carriageway and its group stats to measured profiles."""
    for p in profile["profiles"]:
        road, distance = host_for(p, roads)
        p["host"] = road["parent"]
        p["host_offset_m"] = round(distance, 1)
    profile["schema"] = SCHEMA
    hosts = groups(profile)
    profile["road_groups"] = road_stats(roads, hosts)
    validate(profile, roads)


def annotate_file(source, profile_path):
    with ZipFile(source) as archive:
        roads = read_roads(archive)
    profile = json.loads(profile_path.read_text())
    annotate(profile, roads)
    profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=1) + "\n")
    print(f"{profile_path} {len(profile['profiles'])} profiles "
          f"{profile['road_groups']['count']} groups "
          f"{profile['road_groups']['segments']} segments")


def build(source, destination):
    if destination.exists():
        raise ValueError("Choose a new destination")
    profile = json.loads(PROFILE.read_text())
    hook = HOOK.read_text()
    with TemporaryDirectory(dir=destination.parent) as tmp, ZipFile(source) as archive:
        roads = read_roads(archive)
        validate(profile, roads)
        root = next(n[:-9] for n in archive.namelist()
                    if n.startswith("levels/") and n.count("/") == 2 and n.endswith("/info.json"))
        changes = {
            root + "traffic_profile.json": json.dumps(profile, ensure_ascii=False, indent=1).encode(),
            root + "mainLevel.lua": main_level(profile, roads, hook),
        }
        packed = Path(tmp) / "traffic.zip"
        with ZipFile(packed, "w", ZIP_DEFLATED, compresslevel=4) as out:
            for member in archive.infolist():
                out.writestr(member, changes.pop(member.filename, archive.read(member)))
            for name, data in changes.items():
                out.writestr(name, data)
        with ZipFile(packed) as check:
            if check.testzip():
                raise ValueError("Bad archive")
        packed.rename(destination)
    print(f"{destination} {len(profile['profiles'])} profiles "
          f"{profile['road_groups']['count']} groups "
          f"{profile['road_groups']['segments']} segments {destination.stat().st_size}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--annotate", action="store_true",
                        help="write host road fields into the profile JSON")
    args = parser.parse_args()
    if args.annotate:
        annotate_file(args.source, args.destination)
    else:
        build(args.source, args.destination)
