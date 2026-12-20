"""Run with the Glyphs Python environment; no Glyphs process is needed."""
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
import objc
from AppKit import NSBezierPath, NSMakeRect

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "strokk.glyphsReporter" / "Contents" / "Resources"))
glyphs = ModuleType("GlyphsApp")
glyphs.Glyphs = SimpleNamespace()
glyphs.MOUSEMOVED = "mouseMovedNotification"
glyphs.MOUSEUP = "mouseUpNotification"
plugins = ModuleType("GlyphsApp.plugins")
plugins.ReporterPlugin = object
sys.modules[glyphs.__name__] = glyphs
sys.modules[plugins.__name__] = plugins
from plugin import read_dimensions, outline, build_profile, nearest_sample, glyph_case, calibration_candidates
from strokk_geometry import analyze_glyph

rect = NSBezierPath.bezierPathWithRect_(NSMakeRect(0, 0, 80, 500))
rect.moveToPoint_((900, 0))
rect.lineToPoint_((900, 500))
assert len(outline(SimpleNamespace(completeBezierPath=rect))) == 1
geometry = outline(SimpleNamespace(completeBezierPath=rect))
samples = analyze_glyph(geometry)
assert samples and all(abs(s["width"] - 80) < 1 for s in samples)
source = {"HV": 83, "nV": None, "tH": "invalid", "OV": 81}
font = SimpleNamespace(userData={"GSDimensionPlugin.Dimensions": {"M": source}})
hints = read_dimensions(font, "M")
assert hints == {("V", "straight"): [83], ("V", "curve"): [81]}
assert not read_dimensions(font, "other")
assert read_dimensions(font, "M", "upper") == {("V", "straight"): [83], ("V", "curve"): [81]}
assert not read_dimensions(font, "M", "lower")
assert glyph_case(SimpleNamespace(unicode="0048")) == "upper"
assert glyph_case(SimpleNamespace(unicode="006E")) == "lower"
assert glyph_case(SimpleNamespace(unicode="0031")) is None
letter_glyphs = [SimpleNamespace(export=True,name=f"letter{i}",category="Letter",script="latin") for i in range(25)]
symbol_glyphs = [SimpleNamespace(export=True,name=f"symbol{i}",category="Symbol") for i in range(15)]
assert calibration_candidates(letter_glyphs + symbol_glyphs) == letter_glyphs
assert calibration_candidates(symbol_glyphs) == symbol_glyphs
large=[SimpleNamespace(export=True,name=f"letter{i}",category="Letter",script="latin") for i in range(220)]
core=[SimpleNamespace(export=True,name=n,unicode=u,category="Letter",script="latin")
      for n,u in [("W","0057"),("K","004B"),("Zhe-cy","0416")]]
selected=calibration_candidates(large[:115]+core+large[115:])
assert len(selected)==160 and all(g in selected for g in core)
assert len({id(g) for g in selected})==160

assert source["HV"] == 83
profile = build_profile([geometry] * 8, hints)
assert profile["V", "straight"]["modes"] == (80.0,)
x, y = samples[len(samples) // 2]["center"]
assert nearest_sample(samples, x, y, 1)
assert nearest_sample(samples, x + 250, y, 1) is None
print("AppKit outline, joined analysis, dimensions, and hover: OK")
