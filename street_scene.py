"""Sequence every signalised junction and give the level a running day."""
from collections import defaultdict
import math
import numpy as np

MAIN_GREEN_S = 18
SIDE_GREEN_S = 10
PEDESTRIAN_GREEN_S = 7
JUNCTION_RADIUS_M = 15


def light_states(green):
    """A European vehicle controller whose cycle lasts green plus seven seconds."""
    return [
        {"state": "redYellowTrafficLight", "duration": 1.5},
        {"state": "greenTrafficLight", "duration": green},
        {"state": "yellowTrafficLight", "duration": 4},
        {"state": "redTrafficLight", "duration": 1.5},
    ]


def cycle(green):
    return green + 7


def _find(parent, item):
    while parent[item] != item:
        parent[item] = parent[parent[item]]
        item = parent[item]
    return item


def _union(parent, a, b):
    a, b = _find(parent, a), _find(parent, b)
    if a != b:
        parent[a] = b


def junctions(signal_data):
    """Group light controllers by shared group name or a 15 m centre distance."""
    controllers = {c["id"] for c in signal_data["controllers"] if c.get("type") != "signStop"}
    instances = defaultdict(list)
    for item in signal_data["instances"]:
        if item.get("controllerId") in controllers:
            instances[item["controllerId"]].append(item)
    parent = {cid: cid for cid in instances}
    owner = {}
    for cid, items in instances.items():
        for group in {item.get("group") for item in items if item.get("group")}:
            if group in owner:
                _union(parent, cid, owner[group])
            else:
                owner[group] = cid
    centre = {
        cid: (sum(item["pos"][0] for item in items) / len(items),
              sum(item["pos"][1] for item in items) / len(items))
        for cid, items in instances.items()
    }
    ids = sorted(centre)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if math.hypot(centre[a][0] - centre[b][0], centre[a][1] - centre[b][1]) <= JUNCTION_RADIUS_M:
                _union(parent, a, b)
    clusters = defaultdict(list)
    for cid in instances:
        clusters[_find(parent, cid)].append(cid)
    return instances, sorted((sorted(v) for v in clusters.values()), key=lambda v: v[0])


def axis_of(instances, name=""):
    """The generator names each controller's axis; direction is the fallback."""
    if name.endswith("_ns"):
        return "ns"
    if name.endswith("_ew"):
        return "ew"
    ns = sum(1 for item in instances if abs(item["dir"][1]) >= abs(item["dir"][0]))
    return "ns" if ns * 2 >= len(instances) else "ew"


def road_widths(roads):
    points, widths = [], []
    for _, nodes, _ in roads:
        for node in nodes:
            points.append(node[:2])
            widths.append(node[3] if len(node) > 3 else 5.5)
    return np.asarray(points, dtype=np.float64), np.asarray(widths, dtype=np.float64)


def controller_width(cid, instances, points, widths):
    found = []
    for item in instances[cid]:
        distance = np.hypot(points[:, 0] - item["pos"][0], points[:, 1] - item["pos"][1])
        nearest = int(np.argmin(distance))
        if distance[nearest] <= 25:
            found.append(float(widths[nearest]))
    return max(found) if found else 5.5


def junction_plan(cluster, instances, points, widths, controllers):
    """One main phase and one side phase, ordered by approach width."""
    axes = defaultdict(list)
    for cid in cluster:
        axes[axis_of(instances[cid], controllers[cid]["name"])].append(cid)
    width = {cid: controller_width(cid, instances, points, widths) for cid in cluster}
    ranked = sorted(
        axes.items(),
        key=lambda item: (-max(width[cid] for cid in item[1]),
                          -sum(len(instances[cid]) for cid in item[1]),
                          item[0]),
    )
    if len(ranked) == 1:
        return [(MAIN_GREEN_S, ranked[0][1])]
    return [(MAIN_GREEN_S, ranked[0][1]), (SIDE_GREEN_S, ranked[1][1])]


def sequence_signals(signal_data, roads):
    """Give every junction one sequence, UK timings and a pedestrian gap."""
    instances, clusters = junctions(signal_data)
    points, widths = road_widths(roads)
    used = {item["id"] for item in signal_data["instances"]}
    used |= {item["id"] for item in signal_data["controllers"]}
    used |= {item["id"] for item in signal_data["sequences"]}
    next_id = max(used) + 1
    controllers = {c["id"]: c for c in signal_data["controllers"]}
    by_id = {item["id"]: item for item in signal_data["instances"]}
    sequences = []
    for number, cluster in enumerate(clusters, 1):
        plan = junction_plan(cluster, instances, points, widths, controllers)
        sequence_id = next_id
        next_id += 1
        phases = []
        for green, cids in plan:
            for cid in cids:
                controllers[cid]["states"] = light_states(green)
                controllers[cid]["defaultIndex"] = 4
            phases.append({"controllerIds": cids, "totalDuration": cycle(green)})
            # A controller may appear once in a sequence, so every pedestrian
            # gap has its own red-only controller and no vehicle conflict.
            pedestrian_id = next_id
            next_id += 1
            controllers[pedestrian_id] = {
                "id": pedestrian_id,
                "name": f"pedestrian_{sequence_id}_{len(phases)}",
                "type": "lightsBasicEU",
                "isSimple": False,
                "defaultIndex": 0,
                "states": [{"state": "redTrafficLight", "duration": PEDESTRIAN_GREEN_S}],
            }
            phases.append({"controllerIds": [pedestrian_id], "totalDuration": PEDESTRIAN_GREEN_S})
        sequences.append({
            "id": sequence_id,
            "name": f"trafficLights_junction_{sequence_id}",
            "startTime": 0,
            "startDisabled": False,
            "ignoreTimer": False,
            "phases": phases,
        })
        for cid in cluster:
            for item in instances[cid]:
                by_id[item["id"]]["sequenceId"] = sequence_id
                by_id[item["id"]]["group"] = f"junction_{sequence_id}"
    signal_data["controllers"] = list(controllers.values())
    signal_data["sequences"] = sequences
    return signal_data, {
        "signal_junctions": len(clusters),
        "signal_sequences": len(sequences),
        "signal_controllers_sequenced": sum(len(cluster) for cluster in clusters),
        "pedestrian_phases": sum(len(junction_plan(cluster, instances, points, widths, controllers)) for cluster in clusters),
        "main_green_s": MAIN_GREEN_S,
        "side_green_s": SIDE_GREEN_S,
        "pedestrian_green_s": PEDESTRIAN_GREEN_S,
    }


def day_cycle(objects):
    """Start at 08:24 local and run a one-hour day so night lighting appears."""
    for obj in objects:
        if obj.get("class") == "TimeOfDay":
            obj.update(startTime=0.84, time=0.84, play=True, dayLength=3600, axisTilt=23.44, dstRule="none")
