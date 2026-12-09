"""Encode measured DfT traffic profiles into the Bussage level. Python 3.10+."""
import argparse
import json
from math import floor, hypot
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

HERE = Path(__file__).parent
PROFILE = HERE / "traffic_profile.json"
HOOK = HERE / "traffic_hook.lua"
WINDOW_S = 60
PROFILE_COUNT = 34


def target(vph):
    """Active cars for a measured hourly flow: one per minute, at least one above 1 vph."""
    if vph < 1:
        return 0
    return max(1, floor(vph / WINDOW_S + 0.5))


def lua_table(profiles):
    """The embedded profile table. BeamNG loads mainLevel.lua, so no runtime file read."""
    rows = []
    for p in profiles:
        values = ",".join(str(round(v, 1)) for v in p["hours"])
        rows.append(f"{{cp={p['cp']},x={p['x']},y={p['y']},v={{{values}}}}}")
    return "local P = {\n" + ",\n".join(rows) + "\n}\n"


def main_level(profile, hook):
    """The level Lua: embedded data followed by the guarded traffic hook."""
    return (lua_table(profile["profiles"]) + hook).encode()


def validate(profile):
    if profile.get("schema") != 1:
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


def build(source, destination):
    if destination.exists():
        raise ValueError("Choose a new destination")
    profile = json.loads(PROFILE.read_text())
    validate(profile)
    hook = HOOK.read_text()
    with TemporaryDirectory(dir=destination.parent) as tmp, ZipFile(source) as archive:
        root = next(n[:-9] for n in archive.namelist()
                    if n.startswith("levels/") and n.count("/") == 2 and n.endswith("/info.json"))
        changes = {
            root + "traffic_profile.json": json.dumps(profile, ensure_ascii=False, indent=1).encode(),
            root + "mainLevel.lua": main_level(profile, hook),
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
    print(f"{destination} {len(profile['profiles'])} profiles {destination.stat().st_size}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    build(args.source, args.destination)
