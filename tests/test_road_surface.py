import struct
import unittest
import numpy as np
from build import street_name
from road_surface import profile, double, sample, smooth, roughness, deck_ends, deck_ramp_start, DECK_CLEAR_M, mesh_end_weight, open_end_weight, ramp_length, mouth_blend, mouth_pads, terrain_world, terrain_raw, terrain_materials, crown, road_smoothing, node_heights, ROAD_SMOOTH_SIGMA_M, GROUND_TOL_M, ASPHALT_SHOULDER_M, is_carriageway, asphalt_band, fit


def node_chords(nodes):
    v = np.array(nodes, dtype=float)
    chord = np.abs(v[1:-1, 2] - (v[:-2, 2] + v[2:, 2]) * .5) * 1000
    return chord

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
    def test_smoothing_keeps_a_steady_hill(self):
        yy,xx=np.mgrid[0:64,0:64]
        plane=100+xx*.14+yy*.07
        result=smooth(plane,8.,4.)
        np.testing.assert_allclose(result[8:-8,8:-8],plane[8:-8,8:-8],atol=1e-4)
    def test_smoothing_removes_a_one_sample_spike(self):
        plane=np.full((64,64),100.)
        plane[32,32]=101.
        result=smooth(plane,8.,4.)
        self.assertLess(abs(result[32,32]-100.),.08)
        self.assertGreater(roughness(result)[2],roughness(plane)[2])
    def test_crown_restores_a_two_and_a_half_percent_centre(self):
        # A straight 5.5 m road on flat ground, sampled across arbitrary
        # offsets from the 2 m grid. Bilinear sampling smooths the crest, so
        # the audit sees a distribution near the design rather than the exact
        # triangle. The verge beyond half-width plus the edge blend stays put.
        x=np.arange(-4088.,-4036.,1.)
        values=[]
        for k in range(81):
            yc=-4076.+k*.025
            y=np.full(len(x),yc)
            profiles=[np.stack((x,y,np.ones(len(x)),np.zeros(len(x)),
                                np.full(len(x),2.75),np.full(len(x),100.),
                                np.zeros(len(x)),np.zeros(len(x))))]
            field=np.full((64,64),100.,np.float32)
            res=crown(field,profiles)
            span=min(2.75*.55,2.)
            centre=float(sample(res,-4062.,yc,2))
            left=float(sample(res,-4062.,yc+span,2))
            right=float(sample(res,-4062.,yc-span,2))
            values.append(abs((centre-(left+right)*.5)/span)*100)
            if k==0:
                self.assertAlmostEqual(float(sample(res,-4062.,yc+6.,2)),
                                       100.,places=4)
                self.assertGreater(centre,100.04)
                self.assertLess(centre,100.07)
        self.assertGreater(float(np.percentile(values,50)),1.0)
        self.assertGreater(float(np.percentile(values,95)),2.2)
        self.assertLess(float(np.percentile(values,99)),2.6)
    def test_ground_node_heights_sit_on_the_fitted_field(self):
        # A ground road must not carry MapNG's own elevation error. The old
        # delta shift preserved it, so the driven node sat off the fitted
        # field and the car rode that residual.
        old = np.full((64, 64), 100., np.float32)
        fine = np.full((64, 64), 100.06, np.float32)
        nodes = [[-4076., -4076., 100., 5.5, 2, 0, 0, 1],
                 [-4073.4, -4076., 100., 5.5, 2, 0, 0, 1]]
        heights = node_heights(fine, old, nodes)
        np.testing.assert_allclose(heights, [100.06, 100.06], atol=5e-4)

    def test_elevated_node_heights_keep_their_source(self):
        # An embankment or deck approach stays above the terrain it crosses.
        old = np.full((64, 64), 100., np.float32)
        fine = np.full((64, 64), 100.06, np.float32)
        nodes = [[-4076., -4076., 102., 5.5, 2, 0, 0, 1],
                 [-4073.4, -4076., 102., 5.5, 2, 0, 0, 1]]
        heights = node_heights(fine, old, nodes)
        np.testing.assert_allclose(heights, [102.06, 102.06], atol=5e-4)
        self.assertGreater(abs(heights[0] - float(sample(fine, -4076., -4076., 2))),
                           1.9)

    def test_node_heights_switch_at_the_ground_tolerance(self):
        old = np.full((64, 64), 100., np.float32)
        fine = np.full((64, 64), 100.06, np.float32)
        near = [[-4076., -4076., 100. + GROUND_TOL_M * .5, 5.5, 2, 0, 0, 1]]
        far = [[-4076., -4076., 100. + GROUND_TOL_M * 2, 5.5, 2, 0, 0, 1]]
        self.assertAlmostEqual(float(node_heights(fine, old, near)[0]), 100.06,
                               places=4)
        self.assertAlmostEqual(float(node_heights(fine, old, far)[0]),
                               100. + GROUND_TOL_M * 2 + .06, places=4)

    def test_road_smoothing_reduces_a_rough_carriageway(self):
        # A 5.2 m sine bump sampled at 2.6 m nodes makes a kinked spline.
        # The 8 m corridor low-pass must flatten it without touching ground
        # away from the carriageway.
        yy, xx = np.mgrid[0:64, 0:64]
        field = (100. + .02 * np.sin(2 * np.pi * (xx * 2 - 4096) / 5.2)
                 ).astype(np.float32)
        x = -4070. + np.arange(20) * 2.6
        y = np.full(len(x), -4076.)
        nodes = [[float(a), float(b), float(sample(field, a, b, 2)),
                  5.5, 2, 0, 0, 1] for a, b in zip(x, y)]
        before = float(np.percentile(node_chords(nodes), 95))
        self.assertGreater(before, 15.)
        result = road_smoothing(field.copy(), [("smooth", nodes, False)])
        after_nodes = [[a, b, float(sample(result, a, b, 2)), 5.5, 2, 0, 0, 1]
                       for a, b in zip(x, y)]
        after = float(np.percentile(node_chords(after_nodes), 95))
        self.assertLess(after, 10.)
        self.assertAlmostEqual(float(sample(result, -4062., -4069., 2)),
                               float(sample(field, -4062., -4069., 2)),
                               places=4)

    def test_road_smoothing_keeps_a_steady_hill(self):
        yy, xx = np.mgrid[0:64, 0:64]
        field = (100. + xx * .14 + yy * .07).astype(np.float32)
        x = -4070. + np.arange(20) * 2.6
        y = np.full(len(x), -4076.)
        nodes = [[float(a), float(b), float(sample(field, a, b, 2)),
                  5.5, 2, 0, 0, 1] for a, b in zip(x, y)]
        result = road_smoothing(field.copy(), [("hill", nodes, False)])
        np.testing.assert_allclose(result, field, atol=1e-3)

    def test_deck_chain_ramps_only_at_outer_ends(self):
        section=lambda points:[[x,y,z,5,2,0,0,1] for x,y,z in points]
        roads=[("a",section([(0,0,10),(10,0,10)]),True),("b",section([(10,0,10),(20,0,10)]),True)]
        ends=deck_ends(roads)
        self.assertEqual(len(ends),2)
        self.assertEqual(sorted(round(float(p[0]),1) for p,_ in ends),[0.,20.])
        single=deck_ends([("one",section([(0,0,10),(10,0,10)]),True)])
        self.assertEqual(len(single),2)
    def test_deck_chain_join_survives_centimetre_offset(self):
        section=lambda points:[[x,y,z,5,2,0,0,1] for x,y,z in points]
        roads=[("a",section([(0,0,10),(10,0,10)]),True),("b",section([(10.04,0,10.04),(20,0,10)]),True)]
        ends=deck_ends(roads)
        self.assertEqual(sorted(round(float(p[0]),1) for p,_ in ends),[0.,20.])
    def test_terrain_frame_uses_the_level_block(self):
        raw=np.array([0,32767,65474],dtype=np.float32)
        world=terrain_world(raw,-1.165,234)
        self.assertAlmostEqual(float(world[0]),-1.165)
        self.assertAlmostEqual(float(world[-1]),232.613,places=2)
        np.testing.assert_allclose(terrain_raw(world,-1.165,234),raw,atol=1e-3)
    def test_deck_ramp_leaves_terrain_below_the_deck_surface(self):
        self.assertEqual(deck_ramp_start(59.493),59.493-DECK_CLEAR_M)
        self.assertLess(deck_ramp_start(59.493),59.493)
        self.assertGreaterEqual(DECK_CLEAR_M,0.03)
    def test_meshroad_end_shift_fades_inward(self):
        self.assertEqual(mesh_end_weight(0,20),1.)
        self.assertEqual(mesh_end_weight(19,20),1.)
        self.assertEqual(mesh_end_weight(4,20),0.)
        self.assertEqual(mesh_end_weight(15,20),0.)
        self.assertEqual(mesh_end_weight(10,20),0.)
    def test_open_end_shift_fades_only_from_the_last_node(self):
        self.assertEqual(open_end_weight(19,20),1.)
        self.assertEqual(open_end_weight(18,20),.75)
        self.assertEqual(open_end_weight(15,20),0.)
        self.assertEqual(open_end_weight(0,20),0.)
    def test_ramp_length_scales_with_the_mouth_gap(self):
        self.assertEqual(ramp_length(.05,54),28)
        self.assertEqual(ramp_length(3.892,54),49)
        self.assertEqual(ramp_length(3.892,40),38)
        self.assertEqual(ramp_length(6.57,52),50)
        self.assertEqual(ramp_length(.05,10),8)
    def test_mouth_blend_scales_with_the_mouth_gap(self):
        self.assertEqual(mouth_blend(.05),6.)
        self.assertAlmostEqual(mouth_blend(1.186),12.216,places=3)
        self.assertEqual(mouth_blend(3.892),20.)
        self.assertEqual(mouth_blend(0.),6.)
    def test_mouth_pads_let_the_nearest_end_win_a_shared_cell(self):
        # Two deck ends six metres apart, 200 mm different in height, share
        # pad cells. Applied in sequence the lower end overwrote the higher
        # end's hard zone and opened a lip; the nearest end must win.
        y=-4075.6
        section=lambda points:[[x,y,z,5,2,0,0,1] for x,y,z in points]
        field=np.full((64,64),10.05,np.float32)
        roads=[("lip",section([(-4075.2,y,10.05),(-4069.2,y,10.25)]),True)]
        mouth_pads(field,roads)
        self.assertAlmostEqual(float(sample(field,-4075.2,y,2)),10.0,places=4)
        self.assertAlmostEqual(float(sample(field,-4069.2,y,2)),10.2,places=4)
    def test_hard_mouth_pads_reassert_the_clamp_after_a_lowering(self):
        # The tunnel cut lowers ground under its approach ribbons after fit.
        # The hard clamp must survive that lowering, and touch nothing beyond
        # 2.5 m.
        y=-4075.6
        section=lambda points:[[x,y,z,5,2,0,0,1] for x,y,z in points]
        field=np.full((64,64),10.05,np.float32)
        roads=[("lip",section([(-4075.2,y,10.05),(-4069.2,y,10.25)]),True)]
        mouth_pads(field,roads)
        for dj in (0,1):
            for di in (0,1):
                field[10+dj,10+di]-=.036
        field[20,20]=5.
        mouth_pads(field,roads,hard_only=True)
        self.assertAlmostEqual(float(sample(field,-4075.2,y,2)),10.0,places=4)
        self.assertEqual(float(field[20,20]),5.)
    def test_sign_names(self):
        for bad in ("Bus C67: College → Bussage → Stroud","40: Wotton-under-Edge - Stroud","A46 Road (England)","Stratford Park parkrun","Walk Around Stroud (The WAS Way)"):
            self.assertIsNone(street_name(bad))
        for good in ("The W","The Hawthorns","High Street","Wotton-under-Edge Road"):
            self.assertEqual(street_name(good),good)


class CarriagewaySurfaceTests(unittest.TestCase):
    names = ['DefaultMaterial', 'Grass', 'Dirt', 'BeachSand', 'ROCK',
             'asphalt', 'GRAVEL', 'Concrete', 'DirtGrass', 'Lawn']

    @staticmethod
    def lane(name="High_Street_1", y=-4000.):
        return (name, [[-4060., y, 100., 5.5, 2, 0, 0, 1],
                       [-4000., y, 100., 5.5, 2, 0, 0, 1],
                       [-3940., y, 100., 5.5, 2, 0, 0, 1]], False)

    @staticmethod
    def hillside():
        # The synthetic 64-cell field covers 256 m of world after double();
        # a 40% fall across y is the hillside that tilted a narrow lane.
        yy, _ = np.mgrid[0:64, 0:64]
        return (100. + .4 * (yy * 4)).astype(np.float32)

    @staticmethod
    def across(field, x, y):
        span = min(5.5 / 2 * .55, 2.)
        left = float(sample(field, x, y + span, 2))
        right = float(sample(field, x, y - span, 2))
        return abs(left - right) / (2 * span) * 100

    def test_a_carriageway_is_a_driving_lane_not_a_footway(self):
        for name in ("High_Street_1", "The_Street_6", "Skaiteshil_2",
                     "Knapp_Lane_3"):
            self.assertTrue(is_carriageway(name))
        for name in ("service_1", "road_7", "footway_1", "path_2",
                     "cycleway_3", "bridleway_4"):
            self.assertFalse(is_carriageway(name))

    def test_a_hillside_carriageway_holds_a_flat_across_plane(self):
        # The across-way solve diffused the hillside through the shoulder
        # fade and tilted this lane 32% across; the reasserted plane must
        # hold within the crown's own 2.5%.
        fine = fit(self.hillside(), [self.lane()])
        self.assertLess(self.across(fine, -3995., -4000.), 3.)

    def test_a_hillside_footway_keeps_its_across_bank(self):
        fine = fit(self.hillside(), [self.lane("footway_hill")])
        self.assertGreater(self.across(fine, -3995., -4000.), 20.)

    def test_the_plane_reassert_fades_at_road_ends(self):
        # Junction ends keep their blended surface, so the reassert fades
        # over REASSERT_END_M at both ends; mid-road still holds the plane.
        road = ("High_Street_1", [[-4000., -4000., 100., 5.5, 2, 0, 0, 1],
                                  [-3980., -4000., 100., 5.5, 2, 0, 0, 1]],
                False)
        fine = fit(self.hillside(), [road])
        self.assertGreater(self.across(fine, -3998., -4000.), 10.)
        self.assertLess(self.across(fine, -3990., -4000.), 3.)

    def test_the_asphalt_band_covers_the_lane_and_the_shoulder(self):
        classes = np.full((128, 128), 1, np.uint8)
        band = asphalt_band(classes, [self.lane()], self.names)
        asphalt = self.names.index("asphalt")
        i = int(round((-3995. + 4096) / 2))
        # The 2 m grid has cells at the centreline, 2 m and 4 m across;
        # the margin extends to half-width plus ASPHALT_SHOULDER_M = 4.25 m.
        self.assertEqual(int(band[int(round((-4000. + 4096) / 2)), i]),
                         asphalt)
        self.assertEqual(int(band[int(round((-3998. + 4096) / 2)), i]),
                         asphalt)
        self.assertEqual(int(band[int(round((-3996. + 4096) / 2)), i]),
                         asphalt)
        self.assertEqual(int(band[int(round((-3994. + 4096) / 2)), i]), 1)
        self.assertGreater(ASPHALT_SHOULDER_M, 1.)

    def test_a_footway_gets_no_asphalt_band(self):
        classes = np.full((128, 128), 1, np.uint8)
        band = asphalt_band(classes, [self.lane("footway_hill")], self.names)
        self.assertTrue(np.all(band == 1))

    def test_the_asphalt_band_leaves_a_tunnel_hole_open(self):
        classes = np.full((128, 128), 1, np.uint8)
        classes[30, 30] = 255
        road = ("High_Street_1", [[-4060., -4036., 100., 5.5, 2, 0, 0, 1],
                                  [-4010., -4036., 100., 5.5, 2, 0, 0, 1]],
                False)
        band = asphalt_band(classes, [road], self.names)
        self.assertEqual(int(band[30, 30]), 255)

    def test_terrain_materials_reads_the_layer_names(self):
        # Layout: version byte, width, heightmap, layer map, then a count
        # and length-prefixed names.
        n = 4
        tail = struct.pack("<I", 2) + bytes([5]) + b"Grass" + bytes([7]) + b"asphalt"
        terrain = (bytes([9]) + struct.pack("<I", n) + np.zeros(n * n, "<u2").tobytes()
                   + np.zeros(n * n, np.uint8).tobytes() + tail)
        self.assertEqual(terrain_materials(terrain, n), ["Grass", "asphalt"])
