import unittest
import numpy as np
from build import street_name
from road_surface import profile, double, sample

class RoadProfileTests(unittest.TestCase):
    def test_smoothing_preserves_steady_hill(self):
        raw=100+np.arange(100)*.14
        np.testing.assert_allclose(profile(raw),raw,atol=1e-7)
        rough=raw.copy();rough[40]+=1.6
        self.assertLess(abs(profile(rough)[40]-raw[40]),.11)
    def test_upsampling_keeps_original_elevations(self):
        source=np.arange(36,dtype=float).reshape(6,6)
        res=double(source)
        np.testing.assert_array_equal(res[::2,::2],source)
        self.assertAlmostEqual(res[3,3],(source[1,1]+source[2,2])/2)
    def test_sign_names(self):
        for bad in ("Bus C67: College → Bussage → Stroud","40: Wotton-under-Edge - Stroud","A46 Road (England)","Stratford Park parkrun","Walk Around Stroud (The WAS Way)"):
            self.assertIsNone(street_name(bad))
        for good in ("The W","The Hawthorns","High Street","Wotton-under-Edge Road"):
            self.assertEqual(street_name(good),good)
