import unittest
import numpy as np
from audit_surface import gate, node_bumps


def report(above=0, deep=0, clear=76, count=76,
           facet_p95=.47, facet_p99=1.02, cross_p99=30.,
           crown_p95=2.3, crown_p99=2.5,
           bump_angle_p95=.45, bump_angle_p99=1.2,
           bump_chord_p95=10., bump_chord_p99=40.):
    return {
        "mouths": {"count": count, "above_deck": above,
                   "at_clearance_mm": clear, "deeper_than_80mm": deep},
        "facets": {"degrees": [.08, facet_p95, facet_p99, 61.]},
        "crossfall": {"percent": [5., 20., cross_p99, 144.]},
        "crown": {"percent": [1., crown_p95, crown_p99, 2.6]},
        "bumps": {"angle_deg": [.08, bump_angle_p95, bump_angle_p99, 3.],
                  "chord_mm": [1., bump_chord_p95, bump_chord_p99, 80.]},
    }


class SurfaceGateTests(unittest.TestCase):
    def test_measured_surface_passes(self):
        self.assertEqual(gate(report()), [])
    def test_a_lip_fails(self):
        self.assertIn("1 mouths above the deck", gate(report(above=1)))
    def test_a_deep_mouth_fails(self):
        self.assertIn("3 mouths deeper than 80 mm", gate(report(deep=3)))
    def test_a_mouth_off_clearance_fails(self):
        failures = gate(report(clear=69))
        self.assertIn("7 mouths off the 50 mm clearance", failures)
    def test_facet_tails_fail(self):
        self.assertIn("facet p95 1.20 deg above 1.0", gate(report(facet_p95=1.2)))
        self.assertIn("facet p99 2.50 deg above 2.0", gate(report(facet_p99=2.5)))
    def test_crossfall_tail_fails(self):
        self.assertIn("crossfall p99 40.0% above 35.0%", gate(report(cross_p99=40.)))
    def test_crown_floor_fails(self):
        self.assertIn("crown p95 1.4% below 2.0%", gate(report(crown_p95=1.4)))
    def test_crown_ceiling_fails(self):
        self.assertIn("crown p99 4.5% above 4.0%", gate(report(crown_p99=4.5)))
    def test_node_angle_tails_fail(self):
        self.assertIn("node angle p95 0.70 deg above 0.6",
                      gate(report(bump_angle_p95=.7)))
        self.assertIn("node angle p99 2.10 deg above 2.0",
                      gate(report(bump_angle_p99=2.1)))
    def test_node_chord_tails_fail(self):
        self.assertIn("node chord p95 16.0 mm above 15.0",
                      gate(report(bump_chord_p95=16.)))
        self.assertIn("node chord p99 55.0 mm above 50.0",
                      gate(report(bump_chord_p99=55.)))


class NodeBumpTests(unittest.TestCase):
    @staticmethod
    def field():
        return np.full((64, 64), 100., np.float32)
    @staticmethod
    def deck():
        # A deck at the clearance target: its pad blends 6 m back.
        return ("deck", [[-4076., -4076., 100.05],
                         [-4073.4, -4076., 100.05]], True)
    @staticmethod
    def kinked(x):
        # Ground nodes with a 0.2 m crest; all stay within the ground
        # tolerance of the flat field, so only position can exclude them.
        return ("kinked", [[x, -4076., 100.],
                           [x + 2.6, -4076., 100.2],
                           [x + 5.2, -4076., 100.]], False)

    def test_a_kinked_ground_road_far_from_a_mouth_is_measured(self):
        bumps = node_bumps(self.field(), [self.kinked(-4000.)])
        self.assertEqual(bumps["samples"], 1)
        self.assertGreater(bumps["chord_mm"][1], 150.)

    def test_nodes_inside_a_deck_mouth_pad_are_excluded(self):
        bumps = node_bumps(self.field(), [self.deck(), self.kinked(-4073.)])
        self.assertEqual(bumps["samples"], 0)
        self.assertGreaterEqual(bumps["excluded_nodes"]["deck_mouth"], 2)

    def test_elevated_nodes_are_excluded(self):
        road = ("embankment", [[-4000., -4076., 102.],
                               [-3997.4, -4076., 102.2],
                               [-3994.8, -4076., 102.]], False)
        bumps = node_bumps(self.field(), [road])
        self.assertEqual(bumps["samples"], 0)
        self.assertEqual(bumps["excluded_nodes"]["elevated"], 3)

    def test_a_far_kink_still_gates_after_exclusions(self):
        bumps = node_bumps(self.field(), [self.deck(), self.kinked(-4073.),
                                          self.kinked(-4000.)])
        measured = report()
        measured["bumps"] = bumps
        self.assertIn("node chord p95 200.0 mm above 15.0", gate(measured))


if __name__ == "__main__":
    unittest.main()
