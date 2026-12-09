import json
import unittest
from pathlib import Path
import traffic_profile as tp

PROFILE = Path(__file__).parent.parent / "traffic_profile.json"


class TrafficProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(PROFILE.read_text())

    def test_schema_and_coverage(self):
        self.assertEqual(self.profile["schema"], 2)
        profiles = self.profile["profiles"]
        self.assertEqual(len(profiles), tp.PROFILE_COUNT)
        self.assertEqual(len({p["cp"] for p in profiles}), len(profiles))
        for p in profiles:
            self.assertEqual(len(p["hours"]), 24)
            self.assertLessEqual(abs(p["x"]), 4096)
            self.assertLessEqual(abs(p["y"]), 4096)
            self.assertGreater(p["aadf"], 0)
            self.assertIn(p["measured_day"], (True, False))

    def test_every_curve_sums_to_aadf(self):
        for p in self.profile["profiles"]:
            self.assertAlmostEqual(sum(p["hours"]), p["aadf"], delta=2)

    def test_targets_follow_the_rule(self):
        for p in self.profile["profiles"]:
            self.assertEqual([tp.target(v) for v in p["hours"]], p["targets"])

    def test_target_examples(self):
        self.assertEqual(tp.target(0.2), 0)
        self.assertEqual(tp.target(1.3), 1)
        self.assertEqual(tp.target(8.2), 1)
        self.assertEqual(tp.target(570.9), 10)
        self.assertEqual(tp.target(1675.1), 28)

    def test_day_and_night_shares_are_measured_and_explicit(self):
        model = self.profile["model"]
        self.assertAlmostEqual(model["day_share"] + model["night_share"], 1, places=5)
        self.assertEqual(sorted(int(h) for h in model["night_props"]),
                         [0, 1, 2, 3, 4, 5, 6, 19, 20, 21, 22, 23])
        self.assertEqual(sorted(self.profile["day_of_week"]),
                         ["Friday", "Monday", "Saturday", "Sunday", "Thursday", "Tuesday", "Wednesday"])

    def test_road_groups_match_the_profiles(self):
        hosts = tp.groups(self.profile)
        self.assertEqual(len(hosts), tp.HOST_GROUP_COUNT)
        self.assertEqual(self.profile["road_groups"]["count"], tp.HOST_GROUP_COUNT)
        self.assertEqual(self.profile["road_groups"]["segment_m"], 40.0)
        self.assertGreater(self.profile["road_groups"]["objects"], 400)
        self.assertGreater(self.profile["road_groups"]["segments"], 1000)
        for p in self.profile["profiles"]:
            self.assertIn(p["host"], hosts)
            self.assertLessEqual(p["host_offset_m"], tp.HOST_MAX_OFFSET_M)

    def test_lua_table_embeds_every_profile_and_road_group(self):
        hosts = tp.groups(self.profile)
        text = tp.lua_table(self.profile["profiles"], hosts)
        self.assertTrue(text.startswith("local P = {"))
        self.assertEqual(text.count("{cp="), tp.PROFILE_COUNT)
        self.assertEqual(text.count("g="), tp.PROFILE_COUNT)
        self.assertEqual(text.count("yr="), tp.PROFILE_COUNT)
        self.assertIn("cp=801923", text)

    def test_base_parent_strips_only_the_way_suffix(self):
        self.assertEqual(tp.base_parent("Bath_Road_22"), "Bath_Road")
        self.assertEqual(tp.base_parent("London_Road_23"), "London_Road")
        self.assertEqual(tp.base_parent("Claypits_Lane_5"), "Claypits_Lane")
        self.assertEqual(tp.base_parent("A46_18"), "A46")
        self.assertEqual(tp.base_parent("Folly_Lane"), "Folly_Lane")

    def test_host_for_and_road_segments(self):
        nodes = [(0.0, 0.0), (50.0, 0.0), (100.0, 0.0)]
        roads = [{"parent": "Test_Road", "name": "dr_Test_Road_1_s1_b", "nodes": nodes}]
        road, distance = tp.host_for({"x": 50.0, "y": 1.0}, roads)
        self.assertEqual(road["parent"], "Test_Road")
        self.assertAlmostEqual(distance, 1.0)
        segments = tp.road_segments(roads, ["Test_Road"])
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0], (0.0, 0.0, 50.0, 0.0, 1))
        self.assertEqual(segments[1], (50.0, 0.0, 100.0, 0.0, 1))
        stats = tp.road_stats(roads, ["Test_Road"])
        self.assertEqual(stats, {"count": 1, "objects": 1, "length_m": 100.0,
                                 "segment_m": 40.0, "segments": 2})

    def test_validate_reads_the_committed_profile(self):
        tp.validate(self.profile)


if __name__ == "__main__":
    unittest.main()
