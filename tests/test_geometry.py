import math
from pathlib import Path
import sys
import unittest
from threading import Event

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
    "strokk.glyphsReporter/Contents/Resources"))
import strokk_geometry as geometry


def rect(x,y,w,h,angle=0):
    c,s = math.cos(angle),math.sin(angle)
    return [(x+u*c-v*s,y+u*s+v*c) for u,v in [(0,0),(w,0),(w,h),(0,h)]]


def vertical(width):
    return [s for s in geometry.analyze_glyph([rect(0,0,width,400)]) if s['bucket']=='V']


class GeometryTests(unittest.TestCase):
    def test_vertical_width_independent_of_winding(self):
        for points in [rect(0,0,80,400), rect(0,0,80,400)[::-1]]:
            hits = [s for s in geometry.analyze_glyph([points]) if s['bucket']=='V']
            self.assertGreater(len(hits), 10)
            self.assertEqual(len({s['stroke'] for s in hits}), 1)
            for s in hits:
                self.assertAlmostEqual(s['width'], 80)
                self.assertAlmostEqual(s['center'][0], 40)

    def test_does_not_measure_full_length_between_caps(self):
        hits = geometry.analyze_glyph([rect(0,0,80,400)])
        self.assertTrue(hits)
        self.assertTrue(all(s['bucket']=='V' for s in hits))

    def test_large_radius_round_does_not_vote_for_straight_stem(self):
        def ring(radius):
            return [(radius*math.cos(i*math.tau/180),
                     radius*math.sin(i*math.tau/180)) for i in range(180)]
        samples = geometry.analyze_glyph([ring(325), ring(245)[::-1]])
        self.assertGreater(len(samples), 10)
        self.assertTrue(all(s['kind']=='curve' for s in samples))

    def test_sides_of_diagonals_not_mixed(self):
        for angle,label in [(math.pi/4,'D+'),(-math.pi/4,'D-')]:
            hits = [s for s in geometry.analyze_glyph([rect(0,0,400,55,angle)])
                    if s['bucket']==label and abs(s['width']-55)<1e-4]
            self.assertGreater(len(hits),10)

    def test_counter_not_included_in_width(self):
        shapes = [rect(0,0,300,400), rect(40,40,220,320)[::-1]]
        sides = [s for s in geometry.analyze_glyph(shapes)
                 if s['bucket']=='V' and 100 < s['center'][1] < 300]
        self.assertGreater(len(sides), 10)
        self.assertTrue(all(abs(s['width']-40)<1e-4 for s in sides))

    def test_dimensions_signal_but_do_not_override(self):
        profile = geometry.calibrate([vertical(w) for w in [86,86,86,86,101]],
                                     {('V','straight'):80})
        self.assertTrue(profile['V','straight']['disagreement'])
        self.assertEqual(geometry.classify(vertical(86)[0],profile)[:2], ('ok',86))
        self.assertEqual(geometry.classify(vertical(101)[0],profile)[0], 'thick')
        self.assertEqual(geometry.classify(vertical(70)[0],profile)[0], 'thin')

    def test_dimensions_can_refine_close_target(self):
        profile = geometry.calibrate([vertical(w) for w in [79,79,80,80]],
                                     {('V','straight'):80})
        self.assertEqual(profile['V','straight']['modes'], (80,))

    def test_two_modes_and_low_confidence(self):
        profile = geometry.calibrate([vertical(w) for w in [80,80,80,96,96,96,120]])
        self.assertEqual(profile['V','straight']['modes'], (80,96))
        profile = geometry.calibrate([vertical(80)])
        self.assertEqual(geometry.classify(vertical(80)[0],profile)[0], 'unknown')


    def test_overlap_measures_the_union_and_never_its_internal_edges(self):
        for shapes in ([rect(0,0,80,500), rect(40,0,80,500)],
                       [rect(0,0,80,500)[::-1], rect(40,0,80,500)[::-1]],
                       [rect(0,0,80,500), rect(80,0,40,500)],
                       [rect(0,0,120,500), rect(40,40,20,400)]):
            hits = [s for s in geometry.analyze_glyph(shapes) if s['bucket']=='V']
            self.assertGreater(len(hits), 10)
            self.assertTrue(all(abs(s['width']-120)<1e-4 for s in hits))
            self.assertTrue(all(abs(s['center'][0]-60)<1e-4 for s in hits))
            self.assertTrue(all(abs(s['edges'][0][0])<1e-4 or abs(s['edges'][0][0]-120)<1e-4 for s in hits))

    def test_opposite_winding_overlap_and_coincident_edges(self):
        a = rect(0,0,80,500)
        self.assertFalse(geometry.analyze_glyph([a, a[::-1]]))
        for shapes, expected in (([a,a],80), ([a,rect(40,0,80,500)[::-1]],40)):
            hits = [s for s in geometry.analyze_glyph(shapes) if s['bucket']=='V']
            self.assertGreater(len(hits),10)
            self.assertTrue(all(abs(s['width']-expected)<1e-4 for s in hits))

    def test_weak_second_mode_requires_independent_evidence(self):
        glyphs = [vertical(w) for w in [80]*8+[110]*3]
        p = geometry.calibrate(glyphs)
        self.assertEqual(p['V','straight']['modes'], (80,))
        self.assertEqual(p['V','straight']['support'], (8,))
        self.assertEqual(geometry.classify(vertical(110)[0],p)[0], 'thick')
        p = geometry.calibrate(glyphs, {('V','straight'):[80,110]})
        self.assertEqual(p['V','straight']['modes'], (80,110))

    def test_many_strokes_of_one_glyph_do_not_establish_a_mode(self):
        samples = []
        for i in range(10):
            samples.extend(dict(s, stroke=i) for s in vertical(80))
        p = geometry.calibrate([samples])
        self.assertFalse(p['V','straight']['modes'])

    def test_upm_scaling_is_equivalent(self):
        for upm in (500,1000,2000):
            scale=upm/1000
            samples=geometry.analyze_glyph([rect(0,0,20*scale,400*scale)], units_per_em=upm)
            verticals=[s for s in samples if s['bucket']=='V']
            self.assertGreater(len(verticals),10)
            self.assertTrue(all(abs(s['width']/scale-20)<1e-5 for s in verticals))
            p=geometry.calibrate([verticals]*3, units_per_em=upm)
            status,target,tol=geometry.classify(dict(verticals[0],width=23*scale),p,tolerance=3*scale)
            self.assertEqual(status,'ok')
            self.assertAlmostEqual(target/scale,20)
            self.assertAlmostEqual(tol/scale,3)

    def test_absolute_tolerance_is_independent_of_reference_and_upm(self):
        for target in (20, 100, 200):
            p={('V','straight'):{'modes':(target,), 'min_tolerance':99}}
            sample=dict(bucket='V',kind='straight',width=target+3)
            self.assertEqual(geometry.classify(sample,p),('ok',target,3))
            self.assertEqual(geometry.classify(dict(sample,width=target+3.01),p)[0],'thick')
            self.assertEqual(geometry.classify(dict(sample,width=target-3.01),p)[0],'thin')
            self.assertEqual(geometry.classify(sample,p,0),('thick',target,0))
            self.assertEqual(geometry.classify(dict(sample,width=target),p,0),('ok',target,0))
            self.assertEqual(geometry.classify(sample,p,4),('ok',target,4))
        for bad in (-1,float('nan'),float('inf'),None,'bad'):
            with self.assertRaises(ValueError):
                geometry.valid_tolerance(bad)
        self.assertEqual(geometry.valid_tolerance('0'),0)
        self.assertEqual(geometry.valid_tolerance('1.5'),1.5)

    def test_cancelled_analysis_returns_no_partial_measurement(self):
        cancelled = Event()
        cancelled.set()
        self.assertEqual(geometry.analyze_glyph([rect(0,0,80,500)], cancelled=cancelled), [])


    def test_case_profiles_keep_distinct_stem_standards_and_fallback(self):
        groups = [vertical(80)]*8+[vertical(110)]*3
        labels = ["lower"]*8+["upper"]*3
        master = geometry.calibrate_master(groups, cases=labels)
        self.assertEqual(master['V','straight']['modes'], (80,))
        self.assertEqual(master.by_case['upper']['V','straight']['modes'], (110,))
        self.assertEqual(master.by_case['upper']['V','straight']['scope'], 'UPPERCASE')
        self.assertEqual(master.by_case['lower']['V','straight']['scope'], 'LOWERCASE')
        self.assertEqual(geometry.classify(vertical(110)[0],master.by_case['upper'])[0], 'ok')
        self.assertEqual(geometry.classify(vertical(110)[0],master.by_case['lower'])[0], 'thick')
        sparse = geometry.calibrate_master(groups, cases=["lower"]*9+["upper"]*2)
        self.assertEqual(sparse.by_case['upper']['V','straight']['scope'], 'MASTER')

    def test_distinct_case_dimensions_refine_only_their_own_reference(self):
        groups = [vertical(80)]*3+[vertical(110)]*3
        labels = ["lower"]*3+["upper"]*3
        master = geometry.calibrate_master(groups, cases=labels,
            case_dimensions={'lower':{('V','straight'):[81]}, 'upper':{('V','straight'):[112]}})
        self.assertEqual(master.by_case['lower']['V','straight']['modes'], (81,))
        self.assertEqual(master.by_case['upper']['V','straight']['modes'], (112,))


    def test_italic_master_uses_unsheared_direction_but_physical_width(self):
        for slant in (-30, -20, 0, 20, 30):
            k = math.tan(math.radians(slant))
            points = [(x+k*y,y) for x,y in rect(0,0,80,500)]
            hits = geometry.analyze_glyph([points], italic_angle=slant)
            stems = [s for s in hits if s["bucket"] == "V"]
            self.assertGreater(len(stems), 20)
            for s in stems:
                self.assertAlmostEqual(s["axis_angle"],90,places=5)
                self.assertAlmostEqual(s["width"],80*math.cos(math.radians(slant)),places=5)
                self.assertAlmostEqual(s["angle"],90-slant,places=5)
        self.assertAlmostEqual(geometry.axis_angle(0,30),0)
        self.assertEqual(geometry.valid_italic_angle(float("nan")),0)

    def test_slanted_diagonals_do_not_become_verticals(self):
        for slant in (-25,25):
            k = math.tan(math.radians(slant))
            for theta, label in ((55,"D+"),(125,"D-")):
                shape = rect(0,0,500,70,math.radians(theta))
                shape = [(x+k*y,y) for x,y in shape]
                hits = geometry.analyze_glyph([shape],italic_angle=slant)
                group = [s for s in hits if s["bucket"]==label]
                self.assertGreater(len(group),20)
                self.assertTrue(all(abs(s["axis_angle"]-theta)<1e-5 for s in group))

    def test_diagonal_references_depend_on_slope_and_do_not_guess(self):
        def samples(angle,width):
            return geometry.analyze_glyph([rect(0,0,500,width,math.radians(angle))])
        first, second = samples(25,60), samples(55,100)
        profile = geometry.calibrate_master([first]*5+[second]*5)
        a = next(s for s in first if s["bucket"]=="D+")
        b = next(s for s in second if s["bucket"]=="D+")
        self.assertAlmostEqual(geometry.classify(a,profile)[1],60)
        self.assertAlmostEqual(geometry.classify(b,profile)[1],100)
        self.assertEqual(geometry.classify(dict(a,width=100),profile)[0],"thick")
        self.assertEqual(geometry.classify(dict(a,axis_angle=40,angle=40),profile)[0],"unknown")
        low = geometry.calibrate_master([first,second,second])
        self.assertEqual(geometry.classify(a,low)[0],"unknown")
        sparse = geometry.calibrate_master([first]*5+[second]*5,
            cases=["upper"]*2+["lower"]*8)
        row = geometry.reference_row(a,sparse.by_case["upper"])
        self.assertEqual(row["scope"],"MASTER")

    def test_italic_dimensions_not_mixed_with_perpendicular_widths(self):
        points = [(x+math.tan(math.radians(30))*y,y) for x,y in rect(0,0,80,500)]
        samples = geometry.analyze_glyph([points],italic_angle=30)
        profile = geometry.calibrate_master([samples]*5,{("V","straight"):80},italic_angle=30)
        row = profile["V","straight"]
        self.assertAlmostEqual(row["modes"][0],80*math.cos(math.radians(30)))
        self.assertEqual(row["dimensions"],(80,))
        self.assertTrue(row["dimension_unverified"])
        self.assertFalse(row.get("disagreement"))

    def test_ring_roundoff_at_wrapped_endpoint(self):
        ring = geometry._Ring(rect(0,0,80,400))
        self.assertEqual(ring.at(-1e-16),ring.at(0))
        self.assertEqual(ring.at(ring.total),ring.at(0))
        self.assertEqual(ring.at(-ring.total),ring.at(0))


if __name__ == '__main__':
    unittest.main()
