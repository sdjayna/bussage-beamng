import unittest
from street_scene import sequence_signals, day_cycle, MAIN_GREEN_S, SIDE_GREEN_S, PEDESTRIAN_GREEN_S


def fixture():
    controllers = [
        {"id": 1, "name": "stop", "type": "signStop", "isSimple": True,
         "states": [{"state": "basicStop", "duration": -1}]},
        {"id": 5, "name": "cluster_1_ns", "type": "lightsBasicEU", "isSimple": False, "defaultIndex": 4,
         "states": [{"state": "redYellowTrafficLight", "duration": 1.5},
                    {"state": "greenTrafficLight", "duration": 12},
                    {"state": "yellowTrafficLight", "duration": 4},
                    {"state": "redTrafficLight", "duration": 1.5}]},
        {"id": 6, "name": "cluster_1_ew", "type": "lightsBasicEU", "isSimple": False, "defaultIndex": 4,
         "states": [{"state": "redYellowTrafficLight", "duration": 1.5},
                    {"state": "greenTrafficLight", "duration": 12},
                    {"state": "yellowTrafficLight", "duration": 4},
                    {"state": "redTrafficLight", "duration": 1.5}]},
        {"id": 18, "name": "cluster_3_ns", "type": "lightsBasicEU", "isSimple": False, "defaultIndex": 4,
         "states": [{"state": "redYellowTrafficLight", "duration": 1.5},
                    {"state": "greenTrafficLight", "duration": 12},
                    {"state": "yellowTrafficLight", "duration": 4},
                    {"state": "redTrafficLight", "duration": 1.5}]},
        {"id": 26, "name": "cluster_5_ns", "type": "lightsBasicEU", "isSimple": False, "defaultIndex": 4,
         "states": [{"state": "redYellowTrafficLight", "duration": 1.5},
                    {"state": "greenTrafficLight", "duration": 12},
                    {"state": "yellowTrafficLight", "duration": 4},
                    {"state": "redTrafficLight", "duration": 1.5}]},
        {"id": 83, "name": "cluster_17_ns", "type": "lightsBasicEU", "isSimple": False, "defaultIndex": 4,
         "states": [{"state": "redYellowTrafficLight", "duration": 1.5},
                    {"state": "greenTrafficLight", "duration": 12},
                    {"state": "yellowTrafficLight", "duration": 4},
                    {"state": "redTrafficLight", "duration": 1.5}]},
    ]
    instances = [
        {"id": 2, "name": "stop 2", "controllerId": 1, "sequenceId": 0, "pos": [50, 0, 10],
         "dir": [0, 1, 0], "group": "group_stop_1"},
        {"id": 8, "name": "trafficLight 8", "controllerId": 5, "sequenceId": 0, "pos": [0, 0, 10],
         "dir": [0, 1, 0], "group": "group_8_9"},
        {"id": 9, "name": "trafficLight 9", "controllerId": 6, "sequenceId": 0, "pos": [2, 0, 10],
         "dir": [0, 1, 0], "group": "group_8_9"},
        {"id": 19, "name": "trafficLight 19", "controllerId": 18, "sequenceId": 0, "pos": [100, 0, 10],
         "dir": [0, 1, 0], "group": "group_19"},
        {"id": 27, "name": "trafficLight 27", "controllerId": 26, "sequenceId": 0, "pos": [200, 0, 10],
         "dir": [0, 1, 0], "group": "group_27"},
        {"id": 84, "name": "trafficLight 84", "controllerId": 83, "sequenceId": 0, "pos": [203, 0, 10],
         "dir": [0, 1, 0], "group": "group_84"},
    ]
    roads = [
        ("main", [[0, 0, 10, 7.3], [10, 0, 10, 7.3]], False),
        ("side", [[2, -10, 10, 5.5], [2, 0, 10, 5.5], [2, 10, 10, 5.5]], False),
        ("lane18", [[100, 0, 10, 5.5]], False),
        ("lane26", [[200, 0, 10, 5.5], [203, 0, 10, 5.5]], False),
    ]
    return {"instances": instances, "controllers": controllers, "sequences": []}, roads


class SignalSequenceTests(unittest.TestCase):
    def test_every_junction_gets_one_sequence(self):
        signal, roads = fixture()
        result, stats = sequence_signals(signal, roads)
        self.assertEqual(stats["signal_junctions"], 3)
        self.assertEqual(len(result["sequences"]), 3)
        controllers = {c["id"]: c for c in result["controllers"]}
        lights = [cid for cid, c in controllers.items() if c["type"] == "lightsBasicEU" and not c["name"].startswith("pedestrian_")]
        used = [cid for sequence in result["sequences"] for phase in sequence["phases"] for cid in phase["controllerIds"]]
        self.assertEqual(sorted(cid for cid in used if cid in lights), sorted(lights))
        for sequence in result["sequences"]:
            seen = set()
            for phase in sequence["phases"]:
                for cid in phase["controllerIds"]:
                    self.assertNotIn(cid, seen)
                    seen.add(cid)
    def test_names_split_the_axes_even_when_directions_agree(self):
        signal, roads = fixture()
        result, _ = sequence_signals(signal, roads)
        controllers = {c["id"]: c for c in result["controllers"]}
        self.assertEqual(controllers[5]["states"][1]["duration"], MAIN_GREEN_S)
        self.assertEqual(controllers[6]["states"][1]["duration"], SIDE_GREEN_S)
        main = next(sequence for sequence in result["sequences"] if 5 in [cid for phase in sequence["phases"] for cid in phase["controllerIds"]])
        durations = [phase["totalDuration"] for phase in main["phases"]]
        self.assertEqual(durations, [MAIN_GREEN_S + 7, PEDESTRIAN_GREEN_S, SIDE_GREEN_S + 7, PEDESTRIAN_GREEN_S])
    def test_every_light_instance_is_sequenced_and_ids_are_unique(self):
        signal, roads = fixture()
        result, _ = sequence_signals(signal, roads)
        stop = next(item for item in result["instances"] if item["controllerId"] == 1)
        self.assertEqual(stop["sequenceId"], 0)
        for item in result["instances"]:
            if item["controllerId"] != 1:
                self.assertGreater(item["sequenceId"], 0)
                self.assertTrue(item["group"].startswith("junction_"))
        ids = [item["id"] for item in result["instances"]] + [c["id"] for c in result["controllers"]] + [s["id"] for s in result["sequences"]]
        self.assertEqual(len(ids), len(set(ids)))
    def test_pedestrian_phase_is_red(self):
        signal, roads = fixture()
        result, _ = sequence_signals(signal, roads)
        controllers = {c["id"]: c for c in result["controllers"]}
        pedestrian = [c for c in result["controllers"] if c["name"].startswith("pedestrian_")]
        self.assertEqual(len(pedestrian), 4)
        for controller in pedestrian:
            self.assertEqual(controller["states"], [{"state": "redTrafficLight", "duration": PEDESTRIAN_GREEN_S}])


class DayCycleTests(unittest.TestCase):
    def test_time_of_day_plays(self):
        objects = [{"class": "LevelInfo"}, {"class": "TimeOfDay", "play": False, "time": 0.15}]
        day_cycle(objects)
        self.assertFalse(objects[0].get("play", False))
        self.assertTrue(objects[1]["play"])
        self.assertEqual(objects[1]["dayLength"], 3600)
        self.assertEqual(objects[1]["startTime"], 0.84)
