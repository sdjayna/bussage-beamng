import math
import unittest
import numpy as np
from road_widths import measure
from sign_inventory import face_rotation, bridge_warning

class GeometryTest(unittest.TestCase):
    def test_sign_front_faces_osm_bearing(self):
        for degrees in (0,65,90,180,240):
            east=math.sin(math.radians(degrees))
            north=math.cos(math.radians(degrees))
            basis=np.array(face_rotation(east,north)).reshape(3,3)
            np.testing.assert_allclose(-basis[1], [east,north,0], atol=1e-6)
            self.assertAlmostEqual(np.linalg.det(basis),1,places=6)

    def test_cross_section_finds_kerbs_on_both_sides(self):
        surfaces=np.array([[[x,10],[x+.1,10],[x,40]] for x in (17.25,22.75)])
        nodes=np.array([[20,10,0,5.5],[20,40,0,5.5]])
        result=measure(nodes,lambda i,j:surfaces)
        self.assertEqual(result["cross_sections"],result["two_kerbs"])
        self.assertAlmostEqual(result["median_kerb_gap_m"],5.5,delta=.1)
        empty=measure(nodes,lambda i,j:np.empty((0,3,2)))
        self.assertIsNone(empty["median_kerb_gap_m"])

    def test_warning_has_clear_background(self):
        self.assertEqual(bridge_warning().getpixel((0,0))[3],0)
