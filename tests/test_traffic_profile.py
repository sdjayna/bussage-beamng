import json
import unittest
from pathlib import Path
import traffic_profile as tp

PROFILE = Path(__file__).parent.parent / "traffic_profile.json"


class TrafficProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(PROFILE.read_text())

    def test_schema_and_coverage(self):
        self.assertEqual(self.profile["schema"], 1)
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

    def test_lua_table_embeds_every_profile(self):
        text = tp.lua_table(self.profile["profiles"])
        self.assertTrue(text.startswith("local P = {"))
        self.assertEqual(text.count("{cp="), tp.PROFILE_COUNT)
        self.assertIn("cp=801923", text)


if __name__ == "__main__":
    unittest.main()
