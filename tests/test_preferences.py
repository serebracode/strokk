"""Portable host-adapter tests; native drawing is covered by macOS smoke tests."""
import importlib.util
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch, Mock

resources = Path(__file__).resolve().parents[1] / "strokk.glyphsReporter/Contents/Resources"
sys.path.insert(0, str(resources))


class Defaults:
    def __init__(self):
        self.values = {}

    def objectForKey_(self, key):
        return self.values.get(key)

    def setDouble_forKey_(self, value, key):
        self.values[key] = value


def load_adapter():
    defaults = Defaults()
    appkit = ModuleType("AppKit")
    for name in ("NSBezierPath NSColor NSEvent NSMakeRect NSPanel NSProgressIndicator "
                 "NSTextField NSBackingStoreBuffered NSWindowAbove NSAlert "
                 "NSAlertFirstButtonReturn NSFont NSFontWeightRegular NSFontAttributeName "
                 "NSForegroundColorAttributeName NSWindowStyleMaskBorderless "
                 "NSWindowStyleMaskNonactivatingPanel NSRoundLineCapStyle NSRoundLineJoinStyle "
                 "NSEventMaskFlagsChanged NSEventModifierFlagOption NSEventModifierFlagShift "
                 "NSEventModifierFlagControl NSEventModifierFlagCommand NSEventTypeMouseMoved").split():
        setattr(appkit, name, 1)
    appkit.NSPanel = object
    objc = ModuleType("objc")
    objc.python_method = lambda method: method
    glyphs = ModuleType("GlyphsApp")
    glyphs.Glyphs = SimpleNamespace()
    glyphs.MOUSEMOVED = "mouseMoved"
    plugins = ModuleType("GlyphsApp.plugins")
    plugins.ReporterPlugin = object
    foundation = ModuleType("Foundation")
    foundation.NSUserDefaults = SimpleNamespace(standardUserDefaults=lambda: defaults)
    foundation.NSAttributedString = Mock()
    helpers = ModuleType("PyObjCTools")
    helpers.AppHelper = SimpleNamespace()
    spec = importlib.util.spec_from_file_location("strokk_host_test", resources / "plugin.py")
    adapter = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"AppKit": appkit, "objc": objc, "GlyphsApp": glyphs,
                                 "GlyphsApp.plugins": plugins, "Foundation": foundation,
                                 "PyObjCTools": helpers}):
        spec.loader.exec_module(adapter)
    return adapter, defaults


class PreferenceTests(unittest.TestCase):
    def test_persistence_validation_and_cached_reclassification(self):
        adapter, defaults = load_adapter()
        reporter = adapter.StrokkReporter()
        reporter.settings()
        reporter.worker.shutdown()
        self.assertEqual(reporter.menuName, "Strokk")
        self.assertEqual(reporter.tolerance, 3)
        profile = {("V", "straight"): {"modes": (80,)}}
        contours = [[(0, 0), (83, 0), (83, 400), (0, 400)]]
        samples = adapter.analyze_glyph(contours)
        reporter.profiles["master"] = profile
        reporter.cached_paths["master"] = (contours, samples, [], profile, ())
        reporter.editable_redraw = Mock()
        active = Mock()
        reporter.analysis_job = active

        reporter.set_tolerance(0)
        self.assertEqual(defaults.values[adapter.TOLERANCE_KEY], 0)
        self.assertEqual(adapter.load_tolerance(), 0)
        self.assertIs(reporter.profiles["master"], profile)
        self.assertIs(reporter.cached_paths["master"][1], samples)
        self.assertTrue(reporter.cached_paths["master"][2])
        self.assertIsNone(reporter.analysis_job)
        active.cancel.assert_called_once()
        reporter.editable_redraw.assert_called_once()

        reporter.set_tolerance(3)
        self.assertFalse(reporter.cached_paths["master"][2])
        with self.assertRaises(ValueError):
            reporter.set_tolerance(-1)
        self.assertEqual(adapter.load_tolerance(), 3)
        defaults.values[adapter.TOLERANCE_KEY] = "invalid"
        self.assertEqual(adapter.load_tolerance(), 3)

    def test_gauge_requests_monospaced_font_at_screen_size(self):
        adapter, _ = load_adapter()
        reporter = adapter.StrokkReporter()
        reporter.tolerance = 0
        adapter.NSMakeRect = Mock(return_value=(0, 0, 100, 100))
        adapter.NSBezierPath = Mock()
        adapter.NSColor = Mock()
        adapter.NSFont = Mock()
        label = adapter.NSAttributedString.alloc.return_value.initWithString_attributes_.return_value
        label.size.return_value = SimpleNamespace(height=4)
        sample = dict(bucket="V", kind="straight", width=120, angle=89.2, center=(100, 100))
        reporter.draw_gauge(sample, {("V","straight"):{"modes":(100,)}}, 2)
        adapter.NSFont.monospacedSystemFontOfSize_weight_.assert_called_once_with(4, adapter.NSFontWeightRegular)
        self.assertEqual([c.args[0] for c in adapter.NSAttributedString.alloc.return_value.initWithString_attributes_.call_args_list],
                         ["THICKER", "W: 120 (100)", "Δ: +20", "A: 89.2°"])
        self.assertEqual(label.drawAtPoint_.call_count, 4)


if __name__ == "__main__":
    unittest.main()
