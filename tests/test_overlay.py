import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] /
    'strokk.glyphsReporter/Contents/Resources'))

from strokk_geometry import _Ring, analyze_glyph, calibrate_master
from strokk_overlay import gauge_lines, highlight_paths


class OverlayTests(unittest.TestCase):
    def test_long_straight_stem_two_contour_paths(self):
        points = [(0, 0), (80, 0), (80, 400), (0, 400)]
        samples = analyze_glyph([points])
        paths = highlight_paths(samples, {('V', 'straight'): {'modes': (60,)}})
        self.assertEqual(len(paths), 2)
        for status, path in paths:
            self.assertEqual(status, 'thick')
            self.assertEqual(len({p[0] for p in path}), 1)
            self.assertIn(path[0][0], (0, 80))
            self.assertGreater(abs(path[-1][1] - path[0][1]), 250)
            self.assertTrue(all(0 < y < 400 for _, y in path))

    def test_round_contour_keeps_polyline_vertices(self):
        def loop(r):
            return [(r*math.cos(i*math.tau/180),r*math.sin(i*math.tau/180))
                    for i in range(180)]
        samples = analyze_glyph([loop(300), loop(240)[::-1]])
        paths = highlight_paths(samples, {(d,'curve'): {'modes': (40,)}
                                         for d in ('H','V','D+','D-')})
        self.assertTrue(paths)
        self.assertTrue(any(len(points)>3 for _,points in paths))
        for status, points in paths:
            radius = math.hypot(*points[0])
            self.assertEqual(status, 'thick')
            for point in points:
                self.assertAlmostEqual(math.hypot(*point), radius, delta=.06)

    def test_gaps_junctions_corners_and_other_statuses_break_runs(self):
        ring = _Ring([(0,0), (100,0), (100,100), (0,100)])
        def mark(d, stroke=0, width=80):
            return dict(edge_ref=(ring,d,10), width=width, stroke=stroke,
                        bucket='H', kind='straight')
        samples = [mark(10), mark(20), mark(30,width=60), mark(40), mark(50),
                   mark(60,stroke=1), mark(70,stroke=1), mark(90), mark(110),
                   mark(120), mark(130,width=40), mark(140,width=40)]
        paths = highlight_paths(samples, {('H','straight'): {'modes': (60,)}})
        self.assertEqual(len(paths), 5)
        self.assertEqual([status for status,_ in paths], ['thick']*4 + ['thin'])
        self.assertTrue(all(math.dist(*path)==10 for _,path in paths))

    def test_contiguous_run_can_wrap_around_contour_start(self):
        ring = _Ring([(10,0), (100,0), (100,100), (0,100), (0,0)])
        def mark(d):
            return dict(edge_ref=(ring,d,10), width=80, stroke=0,
                        bucket='H',kind='straight')
        paths = highlight_paths([mark(395),mark(5)], {('H','straight'): {'modes':(60,)}})
        self.assertEqual(paths, [('thick', [(5,0), (10,0), (15,0)])])


    def test_overlap_marks_follow_only_external_contours(self):
        shapes = [[(0,0),(80,0),(80,500),(0,500)],
                  [(40,0),(120,0),(120,500),(40,500)]]
        paths = highlight_paths(analyze_glyph(shapes), {('V','straight'):{'modes':(80,)}})
        self.assertEqual(len(paths), 2)
        for status, points in paths:
            self.assertEqual(status, 'thick')
            self.assertTrue(all(abs(x)<1e-6 or abs(x-120)<1e-6 for x,y in points))

    def test_gauge_compact_readout(self):
        sample = dict(bucket='V',kind='straight',angle=89.2,width=120)
        profile = {('V','straight'):{'modes':(100,), 'support':(8,),
                   'dimensions':(80,90), 'disagreement':True}}
        self.assertEqual(gauge_lines(sample, profile), [
            'THICKER', 'W: 120 (100)', 'Δ: +20', 'A: 89.2°'])
        self.assertEqual(gauge_lines(sample, {}), [
            'NO REFERENCE', 'W: 120', 'A: 89.2°'])

    def test_gauge_shows_actual_and_upright_italic_angles(self):
        s=dict(bucket="D+",kind="straight",angle=40,axis_angle=50,
               italic_angle=20,width=80,stroke=0)
        profile=calibrate_master([[s]]*4)
        self.assertEqual(gauge_lines(s,profile), [
            'OK', 'W: 80 (80)', 'Δ: 0', 'A: 40° (50°)'])
        missing=gauge_lines(dict(s,axis_angle=20),profile)
        self.assertEqual(missing, [
            'NO REFERENCE', 'W: 80', 'A: 40° (20°)'])

    def test_gauge_tolerance_still_determines_status(self):
        sample=dict(bucket='H',kind='curve',angle=179.6,width=97)
        row={'modes':(100,), 'support':(7,), 'scope':'LOWERCASE',
             'dimensions':(100,), 'dimension_unverified':True}
        profile={('H','curve'):row}
        result=gauge_lines(sample,profile)
        self.assertEqual(result, ['OK','W: 97 (100)', 'Δ: -3','A: 179.6°'])
        self.assertEqual(gauge_lines(dict(sample,width=85),profile)[0],'THINNER')
        self.assertEqual(gauge_lines(dict(sample,width=103),profile)[0],'OK')
        self.assertEqual(gauge_lines(dict(sample,width=103.01),profile)[0],'THICKER')

    def test_same_threshold_controls_highlights_and_readout(self):
        outline=[(0,0),(83,0),(83,400),(0,400)]
        samples=analyze_glyph([outline])
        profile={('V','straight'):{'modes':(80,)}}
        self.assertEqual(highlight_paths(samples,profile,3),[])
        self.assertEqual(gauge_lines(samples[0],profile,3)[0],'OK')
        for tolerance in (0,2):
            self.assertEqual(len(highlight_paths(samples,profile,tolerance)),2)
            self.assertEqual(gauge_lines(samples[0],profile,tolerance)[0],'THICKER')
        self.assertEqual(gauge_lines(dict(samples[0],width=80),profile,0)[0],'OK')

    def test_gauge_wraps_long_rows_without_splitting_values(self):
        sample=dict(bucket='V',kind='straight',angle=90,width=12345.67)
        profile={('V','straight'):{'modes':(8765.43,),'support':(100,)}}
        rows=gauge_lines(sample,profile)
        self.assertTrue(all(len(line)<=30 for line in rows))
        self.assertIn('12345.67 (8765.43)',' '.join(rows))
        self.assertTrue(all(row==row.upper() for row in rows))


if __name__ == '__main__':
    unittest.main()
