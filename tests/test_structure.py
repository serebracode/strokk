"""Structural labeling and reference regression (no Glyphs host required)."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"strokk.glyphsReporter/Contents/Resources"))
from strokk_structure import annotate, design_identity
from strokk_geometry import calibrate_master, classify, reference_row
from strokk_overlay import gauge_lines


def run(stroke,theta,width,x,y,length=240,count=12,slant=0):
    """Test fixture emulates physical measured centers, with known direction."""
    theta_rad=math.radians(theta)
    dx,dy=math.cos(theta_rad),math.sin(theta_rad)
    from strokk_geometry import bucket,axis_angle
    axis=axis_angle(theta,slant)
    return [dict(stroke=stroke,kind="straight",angle=theta,axis_angle=axis,
                 italic_angle=slant,bucket=bucket(axis),width=width,
                 center=(x+(i/(count-1)-.5)*length*dx,
                         y+(i/(count-1)-.5)*length*dy))
            for i in range(count)]


class StructureTests(unittest.TestCase):
    def test_branch_distinguishes_same_slope_upper_and_lower(self):
        samples=run(0,90,90,300,330,600)
        samples+=run(1,55,50,440,487,235)+run(2,125,90,440,170,235)
        samples+=run(3,125,52,160,487,235)+run(4,55,92,160,170,235)
        result=annotate(samples,"Ж")
        roles={s["stroke"]:s.get("role") for s in result}
        self.assertEqual(roles,{0:None,1:"ARM UP",2:"ARM DOWN",3:"ARM UP",4:"ARM DOWN"})
        self.assertFalse(any("role" in s for s in samples))
        self.assertNotEqual(roles[1],roles[4])
        first=next(s for s in result if s["stroke"]==1)
        self.assertAlmostEqual(first["peer_arm_width"],52)
        self.assertEqual(gauge_lines(first,{})[0],"NO REFERENCE")
        self.assertIn("A: 55°",gauge_lines(first,{}))
        self.assertTrue(all(s["bucket"]=="D+" for s in result if s["stroke"] in (1,4)))

    def test_contrasted_short_arm_fragments_still_get_diagnostic_roles(self):
        samples=run(0,90,90,300,330,600)
        samples+=run(1,70,55,440,530,75)+run(2,110,100,440,140,110)
        samples+=run(3,110,58,160,530,75)+run(4,70,100,160,140,110)
        result=annotate(samples,"Ж")
        roles={s["stroke"]:s.get("role") for s in result}
        self.assertEqual(roles,{0:None,1:"ARM UP",2:"ARM DOWN",3:"ARM UP",4:"ARM DOWN"})
        self.assertFalse(any(s.get("structural_direction") for s in result))
        self.assertEqual([s["bucket"] for s in result],[s["bucket"] for s in samples])

    def test_steep_paired_strokes_are_diagonal_not_vertical(self):
        samples=run(0,80,60,130,320,500)+run(1,100,85,270,320,500)
        result=annotate(samples,"W")
        self.assertEqual({s["bucket"] for s in result},{"D+","D-"})
        self.assertTrue(all(s["role"]=="PAIR" for s in result))
        self.assertTrue(all(s["structural_direction"] for s in result))
        self.assertEqual([s["width"] for s in result],[s["width"] for s in samples])

    def test_steep_reference_remains_angle_specific_and_flags_real_width_error(self):
        samples=annotate(run(0,80,60,130,320,500)+run(1,100,85,270,320,500),"W")
        profile=calibrate_master([samples]*4)
        hit=next(s for s in samples if s["bucket"]=="D+")
        self.assertEqual(classify(hit,profile)[:2],("ok",60))
        self.assertEqual(classify(dict(hit,width=78),profile)[0],"thick")
        self.assertIn("A: 80°",gauge_lines(hit,profile))
        self.assertIsNone(profile.structural)

    def test_missing_opposing_leg_does_not_invent_construction(self):
        samples=run(0,80,60,130,320,500)
        result=annotate(samples,"W")
        self.assertFalse(any(s.get("role") for s in result))
        self.assertTrue(all(s["bucket"]=="V" for s in result))

    def test_true_vertical_in_pair_is_not_relabelled(self):
        samples=run(0,90,65,130,320,500)+run(1,100,85,270,320,500)
        result=annotate(samples,"A")
        self.assertFalse(any(s.get("structural_direction") for s in result))

    def test_bridge_needs_two_distinct_upright_lanes(self):
        samples=run(0,90,80,100,300,500)+run(1,90,80,450,300,500)
        samples+=run(2,120,70,275,300,460)
        result=annotate(samples,"N")
        self.assertTrue(all(s.get("role")=="BRIDGE" for s in result if s["stroke"]==2))
        one=annotate(samples[12:],"N")
        self.assertFalse(any(s.get("role") for s in one))

    def test_accent_and_script_lookalikes_are_single_identity(self):
        for ch in ("A","Á","Α","А"):
            self.assertEqual(design_identity(ch),"A")
        self.assertEqual(design_identity("К"),"K")
        self.assertIsNone(design_identity("1"))

    def test_role_reference_requires_three_independent_designs(self):
        def samples(identity,width,role="ARM UP"):
            return [dict(s,role=role,design_identity=identity) for s in run(0,55,width,200,300)]
        weak=calibrate_master([samples("K",60)]*5+[samples("Ж",60)],structural=True)
        s=samples("K",60)[0]
        self.assertFalse(reference_row(s,weak).get("role"))
        full=calibrate_master([samples(k,60) for k in ("K","Ж","k")]+
                              [samples(k,90,"ARM DOWN") for k in ("K","Ж","k")],
                              structural=True)
        self.assertEqual(classify(s,full)[:2],("ok",60))
        self.assertEqual(classify(dict(s,role="ARM DOWN",width=90),full)[:2],("ok",90))
        self.assertEqual(classify(dict(s,width=90),full)[0],"thick")
        self.assertEqual(reference_row(s,full)["support"],(3,))

if __name__=="__main__":
    unittest.main()
