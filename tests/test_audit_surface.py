import unittest
from audit_surface import gate


def report(above=0, deep=0, clear=76, count=76,
           facet_p95=.47, facet_p99=1.02, cross_p99=30.,
           crown_p95=2.3, crown_p99=2.5):
    return {
        "mouths": {"count": count, "above_deck": above,
                   "at_clearance_mm": clear, "deeper_than_80mm": deep},
        "facets": {"degrees": [.08, facet_p95, facet_p99, 61.]},
        "crossfall": {"percent": [5., 20., cross_p99, 144.]},
        "crown": {"percent": [1., crown_p95, crown_p99, 2.6]},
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


if __name__ == "__main__":
    unittest.main()
