"""Analytic contour fixtures: independent topology must not invent widths."""
from math import tan, radians
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"strokk.glyphsReporter/Contents/Resources"))
from strokk_geometry import analyze_glyph, calibrate_master, classify
from strokk_structure import annotate
from strokk_overlay import gauge_lines
from strokk_topology import intervals, trace, roles_for_lanes


def stem(x0,x1,y0,y1,w):
    return ((x0-w/2,y0),(x0+w/2,y0),(x1+w/2,y1),(x1-w/2,y1))


class TopologyTests(unittest.TestCase):
    def test_nonzero_fill_resolves_hole_and_union(self):
        outer=stem(50,50,0,100,100)
        hole=stem(50,50,20,80,40)[::-1]
        self.assertEqual(intervals([outer,hole],50),[(0,30),(70,100)])
        self.assertEqual(intervals([outer,stem(100,100,0,100,100)],50),[(0,150)])
        self.assertEqual(intervals([outer],100),[])

    def test_hairline_corroborates_thick_arm_without_becoming_a_measurement(self):
        c=[stem(100,300,0,700,1),stem(500,300,0,700,80)]
        raw=analyze_glyph(c)
        old=annotate(raw,'A')
        original=[dict(s) for s in old]
        new=annotate(raw,'A',contours=c)
        added=[s for s in new if s.get('role_evidence')]
        self.assertTrue(added)
        self.assertFalse(any(s.get('role') for s in old))
        self.assertEqual(old,original)
        self.assertEqual(len(old),len(new))
        self.assertEqual(old,[{k:v for k,v in s.items() if k not in ('role','role_evidence')} for s in new])
        self.assertEqual({s['bucket'] for s in new},{'D-'})
        profile=calibrate_master([old]*4)
        self.assertIsNone(profile.structural)
        self.assertEqual([classify(s,profile) for s in old],[classify(s,profile) for s in new])
        self.assertEqual(gauge_lines(added[0],profile), gauge_lines({k:v for k,v in added[0].items() if k not in ('role','role_evidence')},profile))

    def test_same_construction_after_slant_normalization(self):
        c=[stem(100,300,0,700,1),stem(500,300,0,700,80)]
        for angle in (-12,0,12):
            slanted=[tuple((x+tan(radians(angle))*y,y) for x,y in ring) for ring in c]
            lanes=roles_for_lanes(*trace(slanted,1000,angle),'A')
            self.assertEqual(len(lanes),2)
            self.assertEqual({round(l['angle']) for l,_ in lanes},{74,106})
            if angle==12:
                new=annotate(analyze_glyph(slanted,italic_angle=angle),'A',contours=slanted)
                self.assertTrue(any(s.get('role_evidence') for s in new))

    def test_no_role_for_lone_diagonal_or_wrong_construction(self):
        c=[stem(500,300,0,700,80)]
        raw=analyze_glyph(c)
        self.assertFalse(any(s.get('role') for s in annotate(raw,'A',contours=c)))
        c.append(stem(100,300,0,700,1))
        raw=analyze_glyph(c)
        for label in ('a','O','', 'NV'):
            self.assertFalse(any(s.get('role') for s in annotate(raw,label,contours=c)))


if __name__=='__main__':unittest.main()
