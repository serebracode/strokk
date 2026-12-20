# encoding: utf-8
"""Read-only stroke-thickness reporter for Glyphs."""
from concurrent.futures import ThreadPoolExecutor
from math import hypot, isfinite
from threading import Event
from time import monotonic
import unicodedata

import objc
from Foundation import NSUserDefaults, NSAttributedString
import GlyphsApp
from AppKit import (
    NSBezierPath, NSColor, NSEvent, NSMakeRect, NSPanel, NSProgressIndicator,
    NSTextField, NSBackingStoreBuffered, NSWindowAbove,
    NSAlert, NSAlertFirstButtonReturn, NSFont, NSFontWeightRegular,
    NSFontAttributeName, NSForegroundColorAttributeName,
    NSWindowStyleMaskBorderless, NSWindowStyleMaskNonactivatingPanel,
    NSRoundLineCapStyle, NSRoundLineJoinStyle,
    NSEventMaskFlagsChanged, NSEventModifierFlagOption, NSEventModifierFlagShift,
    NSEventModifierFlagControl, NSEventModifierFlagCommand, NSEventTypeMouseMoved,
)
from GlyphsApp import Glyphs, MOUSEMOVED
from GlyphsApp.plugins import ReporterPlugin
from PyObjCTools import AppHelper

from strokk_geometry import (analyze_glyph, calibrate_master, classify, valid_italic_angle,
                             valid_tolerance, DEFAULT_TOLERANCE)
from strokk_overlay import gauge_lines, highlight_paths
from strokk_structure import annotate, choose_identity, CORE


def space_pressed():
    """Use Glyphs' own momentary Space state without touching the event queue."""
    doc = Glyphs.currentDocument
    if doc is None:
        return False
    controller = doc.windowController()
    if controller is None:
        return False
    for name in ("SpaceKey", "spaceKey"):
        getter = getattr(controller, name, None)
        if getter is not None:
            return bool(getter() if callable(getter) else getter)
    return False


GAUGE_MODIFIERS = (NSEventModifierFlagOption | NSEventModifierFlagShift |
                   NSEventModifierFlagControl | NSEventModifierFlagCommand)


def gauge_enabled(flags=None):
    """Option alone; leave native modifier combinations to the editor."""
    if flags is None:
        flags = NSEvent.modifierFlags()
    return (flags & GAUGE_MODIFIERS) == NSEventModifierFlagOption


def pointer_in_glyph(view):
    """Read the actual pointer; a modifier event need not contain mouse coordinates.

    The synthetic local event is used only as a coordinate-conversion argument.
    It is never posted or sent to the editor.
    """
    window = view.window()
    if window is None or not window.isKeyWindow():
        return None
    location = window.mouseLocationOutsideOfEventStream()
    p = view.convertPoint_fromView_(location, None)
    if not view.mouse_inRect_(p, view.visibleRect()):
        return None
    event = NSEvent.mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_(
        NSEventTypeMouseMoved, location, NSEvent.modifierFlags(), 0.0,
        window.windowNumber(), None, 0, 0, 0.0)
    return tuple(view.getActiveLocation_(event))


class StrokkProgressPanel(NSPanel):
    def canBecomeKeyWindow(self):
        return False

    def canBecomeMainWindow(self):
        return False


DIMENSIONS_FIELDS = {
    ("V", "straight"): ("HV", "nV"),
    ("H", "straight"): ("HH", "tH"),
    ("V", "curve"): ("OV", "oV"),
    ("H", "curve"): ("OH", "oH"),
}


def read_dimensions(font, master_id, case=None):
    """These read-only hints are never a substitute for outline measurements."""
    try:
        table = font.userData["GSDimensionPlugin.Dimensions"][master_id]
    except (AttributeError, IndexError, KeyError, TypeError):
        return {}
    result = {}
    for kind, keys in DIMENSIONS_FIELDS.items():
        if case in ("upper", "lower"):
            keys = keys[:1] if case == "upper" else keys[1:]
        values = []
        for key in keys:
            try:
                value = float(table[key])
            except (KeyError, TypeError, ValueError):
                continue
            if 0 < value < 10000:
                values.append(value)
        if values:
            result[kind] = values
    return result


def glyph_characters(glyph):
    codes = getattr(glyph, "unicodes", None) or (getattr(glyph, "unicode", None),)
    chars = []
    for code in codes:
        try:
            chars.append(chr(int(code, 16)))
        except (ValueError, TypeError):
            continue
    return chars


def glyph_case(glyph):
    # Unicode is authoritative for encoded letters; Glyphs' glyph-info case
    # covers unencoded alternates. Small caps do not inherit lowercase norms.
    if glyph is None:
        return None
    cases = {"upper" if c.isupper() else "lower" for c in glyph_characters(glyph)
             if c.isupper() or c.islower()}
    if len(cases) == 1:
        return next(iter(cases))
    if cases:
        return None
    case = getattr(glyph, "case", None)
    if case is None:
        return None
    if case == getattr(GlyphsApp, "GSUppercase", object()):
        return "upper"
    if case == getattr(GlyphsApp, "GSLowercase", object()):
        return "lower"
    return None


def calibration_candidates(glyphs):
    base = [g for g in glyphs if g.export and "." not in g.name]
    letters, preferred = [], []
    for glyph in base:
        chars = glyph_characters(glyph)
        is_letter = getattr(glyph, "category", None) == "Letter" or any(c.isalpha() for c in chars)
        if not is_letter:
            continue
        letters.append(glyph)
        if (getattr(glyph, "script", None) in ("latin", "cyrillic", "greek")
                or any(any(script in unicodedata.name(c, "") for script in ("LATIN", "CYRILLIC", "GREEK"))
                       for c in chars)):
            preferred.append(glyph)
    # The corpus evaluation favours cased letter forms; very small and
    # uncased/icon fonts keep their master-wide fallback.
    ordered = preferred if len(preferred) >= 20 else letters if len(letters) >= 20 else base
    # Include one representative of each known construction when present.
    # Otherwise even sampling of a large character set can miss W, K, etc.
    if len(ordered) <= 160:
        return ordered
    core = {}
    for glyph in ordered:
        chars = glyph_characters(glyph)
        identity = choose_identity(chars)
        if identity in CORE:
            rank = (identity not in chars, len(glyph.name), glyph.name)
            if identity not in core or rank < core[identity][0]:
                core[identity] = (rank, glyph)
    priority = [item[1] for _,item in sorted(core.items())]
    ids = {id(g) for g in priority}
    rest = [g for g in ordered if id(g) not in ids]
    count = min(160-len(priority),len(rest))
    return priority + [rest[i * len(rest) // count] for i in range(count)]


def font_upm(font):
    value = float(getattr(font, "upm", 1000))
    return value if isfinite(value) and value > 0 else 1000.


def outline(layer, units_per_em=1000):
    # The complete path includes transformed components. Work on an AppKit
    # copy; flattening must never touch a Glyphs path or the document.
    path = layer.completeBezierPath
    if path is None:
        return ()
    flat = path.copy()
    flat.setFlatness_(0.65 * units_per_em / 1000.)
    flat = flat.bezierPathByFlatteningPath()
    contours = []
    current = []
    for index in range(flat.elementCount()):
        try:
            kind, points = flat.elementAtIndex_associatedPoints_(index)
        except TypeError:
            kind, points = flat.elementAtIndex_associatedPoints_(index, None)
        if kind == 0:  # moveTo
            current = []
        if kind in (0, 1):  # moveTo / lineTo
            x, y = points[0]
            current.append((float(x), float(y)))
        elif kind == 3:  # closePath (NSBezierPathElementClosePath)
            if len(current) >= 3:
                contours.append(tuple(current))
            current = []
    return tuple(contours)


def safe_outline(layer, units_per_em=1000):
    try:
        return outline(layer, units_per_em)
    except (AttributeError, IndexError, TypeError, ValueError, objc.error):
        return ()


def build_profile(snapshots, hints, job=None, units_per_em=1000, cases=None, case_hints=None, italic_angle=0., characters=None):
    rows = []
    for index,path in enumerate(snapshots):
        if job is not None and job.cancelled.is_set():
            return {}
        samples = analyze_glyph(path, units_per_em=units_per_em, italic_angle=italic_angle,
                                cancelled=job.cancelled if job is not None else None)
        rows.append(annotate(samples, characters[index] if characters is not None else (), units_per_em))
        if job is not None:
            job.measured = len(rows)
    if job is not None and job.cancelled.is_set():
        return {}
    return calibrate_master(rows, hints, cases=cases, case_dimensions=case_hints,
                            units_per_em=units_per_em, italic_angle=italic_angle)


def build_overlay(contours, profile, units_per_em, cancelled, italic_angle=0., characters=(),
                  tolerance=DEFAULT_TOLERANCE):
    # Pure Python: neither the worker nor its result owns a Glyphs/AppKit object.
    if cancelled.is_set() or sum(map(len, contours)) > 900:
        return [], []
    samples = analyze_glyph(contours, units_per_em=units_per_em, cancelled=cancelled, italic_angle=italic_angle)
    samples = annotate(samples, characters, units_per_em, contours=contours)
    return ([], []) if cancelled.is_set() else (samples, highlight_paths(samples, profile, tolerance))


class AnalysisJob:
    def __init__(self, key, view, contours, profile, master_profile, units_per_em, characters=(), tolerance=DEFAULT_TOLERANCE):
        self.tolerance = tolerance
        self.key = key
        self.view = view
        self.contours = contours
        self.profile = profile
        self.master_profile = master_profile
        self.characters = characters
        self.units_per_em = units_per_em
        self.future = None
        self.cancelled = Event()

    def cancel(self):
        self.cancelled.set()
        if self.future is not None:
            self.future.cancel()



def progress_frame(window, width=300, height=44):
    """Center in the owning display's usable area, even at negative origins."""
    screen = window.screen()
    frame = screen.visibleFrame() if screen is not None else window.frame()
    return NSMakeRect(frame.origin.x + (frame.size.width - width) / 2,
                      frame.origin.y + (frame.size.height - height) / 2,
                      width, height)


class ScanJob:
    """Only snapshots, progress, and cancellation are shared with the worker."""

    def __init__(self, view):
        self.view = view
        self.window = view.window()
        self.candidates = None
        self.read = 0
        self.measured = 0
        self.paths = []
        self.cases = []
        self.characters = []
        self.future = None
        self.cancelled = Event()
        self.panel = None
        self.label = None
        self.bar = None

    def show(self):
        if self.window is None:
            return
        rect = progress_frame(self.window)
        width = rect.size.width
        self.panel = StrokkProgressPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            rect, NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False,
        )
        self.panel.setReleasedWhenClosed_(False)
        self.panel.setIgnoresMouseEvents_(True)
        self.panel.setBecomesKeyOnlyIfNeeded_(True)
        self.panel.setHasShadow_(True)
        self.label = NSTextField.labelWithString_("Strokk · Reading outlines")
        self.label.setFrame_(NSMakeRect(10, 23, width - 20, 17))
        self.bar = NSProgressIndicator.alloc().initWithFrame_(
            NSMakeRect(10, 7, width - 20, 12))
        self.bar.setIndeterminate_(False)
        self.bar.setMinValue_(0)
        self.bar.setMaxValue_(1)
        self.bar.setDoubleValue_(0)
        self.panel.contentView().addSubview_(self.label)
        self.panel.contentView().addSubview_(self.bar)
        self.window.addChildWindow_ordered_(self.panel, NSWindowAbove)
        self.panel.orderFront_(None)

    def update(self, phase, completed, total):
        if self.panel is not None:
            self.label.setStringValue_(f"Strokk · {phase} {completed}/{total}")
            fraction = min(1.0, completed / max(1, total))
            # The stages have separate work counts but share one progress bar.
            self.bar.setDoubleValue_(0.5 * (fraction + (phase == "Measuring")))

    def close(self):
        if self.panel is not None:
            self.window.removeChildWindow_(self.panel)
            self.panel.orderOut_(None)
            self.panel.close()
            self.panel = self.label = self.bar = None


def nearest_sample(samples, x, y, scale, units_per_em=1000):
    choices = []
    for sample in samples:
        cx, cy = sample["center"]
        (ax, ay), (bx, by) = sample["edges"]
        width = hypot(bx - ax, by - ay)
        if not width:
            continue
        dx, dy = x - cx, y - cy
        radial = abs((dx * (bx - ax) + dy * (by - ay)) / width)
        along = abs((dx * (by - ay) - dy * (bx - ax)) / width)
        if radial <= width * 0.5 and along <= max(5.0 * units_per_em / 1000., 7.0 / scale):
            choices.append((hypot(dx, dy), sample))
    return min(choices, key=lambda pair: pair[0])[1] if choices else None


TOLERANCE_KEY = "com.serebryakov.StrokkReporter.tolerance"


def load_tolerance():
    raw = NSUserDefaults.standardUserDefaults().objectForKey_(TOLERANCE_KEY)
    try:
        return valid_tolerance(raw)
    except ValueError:
        return DEFAULT_TOLERANCE


class StrokkReporter(ReporterPlugin):
    @objc.python_method
    def settings(self):
        self.menuName = "Strokk"
        self.tolerance = load_tolerance()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="strokk")
        self.profiles = {}
        self.pending = {}
        self.cached_paths = {}
        self.analysis_job = None
        self.last_hover = 0.0
        self.option_down = False
        self.flags_monitor = None
        self.callbacks_started = False
        self.generalContextMenus = [
            {"name": "Strokk Tolerance…", "action": self.tolerance_},
            {"name": "Recalibrate Strokk", "action": self.recalibrate_}
        ]

    @objc.python_method
    def start(self):
        if not self.callbacks_started:
            Glyphs.addCallback(self.mouse_moved, MOUSEMOVED)
            self.callbacks_started = True
        if self.flags_monitor is None:
            # One passive app-local monitor for the lifetime of the reporter.
            # It always returns the original event, even when inactive.
            self.flags_monitor = NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
                NSEventMaskFlagsChanged, self.modifier_changed)

    @objc.python_method
    def modifier_changed(self, event):
        try:
            down = gauge_enabled(event.modifierFlags())
            changed = down != self.option_down
            self.option_down = down
            if changed and not self.gesture_active():
                self.editable_redraw()
        except Exception as error:
            print(f"strokk modifier redraw: {error}")
        return event

    @objc.python_method
    def mouse_moved(self, notification):
        # No hover inspection or redraws during ordinary pointer movement.
        # The host receives its original event normally.
        if self.gesture_active() or not gauge_enabled():
            return
        font = Glyphs.font
        if not font or self not in Glyphs.activeReporters or not font.currentTab:
            return
        now = monotonic()
        if now - self.last_hover < 1 / 35:
            return
        self.last_hover = now
        font.currentTab.graphicView().setNeedsDisplay_(True)

    @objc.python_method
    def gesture_active(self):
        return bool(space_pressed() or NSEvent.pressedMouseButtons() & 1)

    @objc.python_method
    def editable_redraw(self):
        # Never drive editor painting during the host's Space/drag state.
        if self.gesture_active() or self not in Glyphs.activeReporters:
            return
        font = Glyphs.font
        if font and font.currentTab:
            font.currentTab.graphicView().setNeedsDisplay_(True)

    @objc.python_method
    def profile_key(self, font, layer):
        doc = Glyphs.currentDocument
        return (objc.pyobjc_id(doc) if doc else id(font), layer.associatedMasterId, font_upm(font),
                valid_italic_angle(getattr(layer, "italicAngle", 0.)))

    @objc.python_method
    def start_profile(self, font, key):
        job = ScanJob(font.currentTab.graphicView())
        self.pending[key] = job
        # The panel and first scan batch are scheduled separately from drawing.
        AppHelper.callLater(0, self.show_scan, key, job)

    @objc.python_method
    def scan_font(self, key, job):
        font = Glyphs.font
        if not font or self not in Glyphs.activeReporters or not font.currentTab:
            return None
        view = font.currentTab.graphicView()
        layer = view.activeLayer()
        if (view == job.view and layer and layer.layerId == key[1]
                and self.profile_key(font, layer) == key):
            return font
        return None

    @objc.python_method
    def cancel_scan(self, key, job):
        if self.pending.get(key) is job:
            del self.pending[key]
        job.cancelled.set()
        if job.future is not None:
            job.future.cancel()
        job.close()

    @objc.python_method
    def show_scan(self, key, job):
        if self.pending.get(key) is not job:
            return
        if self.scan_font(key, job) is None:
            self.cancel_scan(key, job)
            return
        if self.gesture_active():
            AppHelper.callLater(0.06, self.show_scan, key, job)
            return
        try:
            job.show()
        except Exception as error:
            print(f"strokk progress panel: {error}")
            job.close()
        AppHelper.callLater(0.03, self.scan_step, key, job)

    @objc.python_method
    def scan_step(self, key, job):
        if self.pending.get(key) is not job:
            return
        try:
            font = self.scan_font(key, job)
            if font is None:
                self.cancel_scan(key, job)
                return
            if job.future is not None:
                job.update("Measuring", job.measured, len(job.paths))
                if job.future.done():
                    self.profiles[key] = job.future.result()
                    if len(self.profiles) > 16:
                        old_key = next(iter(self.profiles))
                        del self.profiles[old_key]
                        self.cached_paths.pop(old_key, None)
                    self.cancel_scan(key, job)
                    self.editable_redraw()
                    return
            else:
                if self.gesture_active():
                    AppHelper.callLater(0.05, self.scan_step, key, job)
                    return
                if job.candidates is None:
                    # Bound the snapshot scan and sample across the whole font.
                    job.candidates = calibration_candidates(font.glyphs)
                stop = monotonic() + 0.006
                for _ in range(6):
                    if job.read >= len(job.candidates):
                        break
                    glyph = job.candidates[job.read]
                    layer = glyph.layers[key[1]]
                    job.read += 1
                    if layer is not None:
                        contours = safe_outline(layer, key[2])
                        if contours and sum(map(len, contours)) <= 900:
                            job.paths.append(contours)
                            job.cases.append(glyph_case(glyph))
                            job.characters.append(tuple(glyph_characters(glyph)))
                    if monotonic() >= stop:
                        break
                job.update("Reading", job.read, len(job.candidates))
                if job.read == len(job.candidates):
                    job.future = self.worker.submit(
                        build_profile, tuple(job.paths), read_dimensions(font, key[1]), job, key[2],
                        tuple(job.cases), {case: read_dimensions(font, key[1], case)
                                           for case in ("upper", "lower")}, key[3], tuple(job.characters))
            AppHelper.callLater(0.035 if job.future is not None else 0.01,
                                self.scan_step, key, job)
        except Exception as error:
            self.profiles[key] = {}
            self.cancel_scan(key, job)
            print(f"strokk calibration: {error}")
            self.editable_redraw()

    @objc.python_method
    def set_tolerance(self, value):
        value = valid_tolerance(value)
        NSUserDefaults.standardUserDefaults().setDouble_forKey_(value, TOLERANCE_KEY)
        if value == self.tolerance:
            return
        self.tolerance = value
        # The geometry and calibrated references are unchanged. Reclassify
        # cached samples; reject an in-flight result with the old threshold.
        if self.analysis_job is not None:
            self.cancel_analysis(self.analysis_job)
        for key, (contours, samples, _, profile, characters) in list(self.cached_paths.items()):
            self.cached_paths[key] = (contours, samples,
                highlight_paths(samples, profile, value), profile, characters)
        self.editable_redraw()

    def tolerance_(self, sender):
        alert = NSAlert.alloc().init()
        alert.setMessageText_("Strokk Tolerance")
        alert.setInformativeText_("Maximum deviation in font units. Zero shows every deviation.")
        field = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 200, 24))
        field.setStringValue_(str(self.tolerance))
        alert.setAccessoryView_(field)
        alert.addButtonWithTitle_("Apply")
        alert.addButtonWithTitle_("Cancel")
        alert.layout()
        alert.window().setInitialFirstResponder_(field)
        if alert.runModal() == NSAlertFirstButtonReturn:
            try:
                self.set_tolerance(field.stringValue())
            except ValueError:
                error = NSAlert.alloc().init()
                error.setMessageText_("Invalid tolerance")
                error.setInformativeText_("Enter a finite number of zero or greater.")
                error.addButtonWithTitle_("OK")
                error.runModal()

    def recalibrate_(self, sender):
        font = Glyphs.font
        if font and font.selectedLayers:
            key = self.profile_key(font, font.selectedLayers[0])
            self.profiles.pop(key, None)
            if key in self.pending:
                self.cancel_scan(key, self.pending[key])
            self.cached_paths.pop(key, None)
            if self.analysis_job is not None and self.analysis_job.key == key:
                self.cancel_analysis(self.analysis_job)
            self.editable_redraw()

    @objc.python_method
    def request_analysis(self, key, view, contours, profile, master_profile, characters=()):
        current = self.analysis_job
        if current is not None:
            if (current.key == key and current.view == view and
                    current.contours == contours and current.characters == characters and current.profile is profile and
                    current.master_profile is master_profile):
                return
            self.cancel_analysis(current)
        job = AnalysisJob(key, view, contours, profile, master_profile, key[2], characters, self.tolerance)
        self.analysis_job = job
        # Coalesce repeated draws and schedule worker submission off the paint stack.
        AppHelper.callLater(0, self.analysis_step, job)

    @objc.python_method
    def cancel_analysis(self, job):
        job.cancel()
        if self.analysis_job is job:
            self.analysis_job = None

    @objc.python_method
    def analysis_step(self, job):
        if self.analysis_job is not job:
            return
        try:
            font = self.scan_font(job.key, job)
            if font is None or self.profiles.get(job.key) is not job.master_profile:
                self.cancel_analysis(job)
                return
            if job.future is None:
                if self.gesture_active():
                    AppHelper.callLater(0.05, self.analysis_step, job)
                    return
                job.future = self.worker.submit(
                    build_overlay, job.contours, job.profile, job.units_per_em, job.cancelled, job.key[3], job.characters, job.tolerance)
            elif job.future.done():
                samples, lines = job.future.result()
                self.cached_paths[job.key] = (job.contours, samples, lines, job.profile, job.characters)
                if len(self.cached_paths) > 16:
                    del self.cached_paths[next(iter(self.cached_paths))]
                self.analysis_job = None
                self.editable_redraw()
                return
            AppHelper.callLater(0.025, self.analysis_step, job)
        except Exception as error:
            self.cancel_analysis(job)
            # Do not retry a failing snapshot on every pointer movement.
            self.cached_paths[job.key] = (job.contours, [], [], job.profile, job.characters)
            print(f"strokk glyph analysis: {error}")

    @objc.python_method
    def foreground(self, layer):
        font = Glyphs.font
        if not font or not font.currentTab or self.gesture_active():
            return
        key = self.profile_key(font, layer)
        view = font.currentTab.graphicView()
        if not key[1] or layer.layerId != key[1] or layer != view.activeLayer():
            return
        master_profile = self.profiles.get(key)
        if master_profile is None:
            if key not in self.pending:
                self.start_profile(font, key)
            return
        if not master_profile:
            return
        glyph = getattr(layer, "parent", None)
        case = glyph_case(glyph)
        characters = tuple(glyph_characters(glyph))
        profile = getattr(master_profile, "by_case", {}).get(case, master_profile)
        contours = safe_outline(layer, key[2])
        cached = self.cached_paths.get(key)
        if cached is None or cached[0] != contours or cached[3] is not profile or cached[4] != characters:
            self.request_analysis(key, view, contours, profile, master_profile, characters)
            return
        # A previous glyph may still be measuring when the user returns to
        # a cached glyph. Do not let its result evict the current cache entry.
        if self.analysis_job is not None:
            self.cancel_analysis(self.analysis_job)
        _, samples, lines, _, _ = cached
        scale = max(float(self.getScale()), 0.01)
        paths = {name: NSBezierPath.bezierPath() for name in ("thin", "thick")}
        for status, points in lines:
            if len(points) > 1:
                path = paths[status]
                path.moveToPoint_(points[0])
                for point in points[1:]:
                    path.lineToPoint_(point)
        for status, color in (("thin", (0.14, 0.57, 1, 0.83)),
                              ("thick", (1, 0.42, 0.08, 0.87))):
            path = paths[status]
            NSColor.colorWithSRGBRed_green_blue_alpha_(*color).setStroke()
            path.setLineWidth_(2.0 / scale)
            path.setLineCapStyle_(NSRoundLineCapStyle)
            path.setLineJoinStyle_(NSRoundLineJoinStyle)
            path.stroke()
        # Highlights retain their existing behavior. The diagnostic gauge
        # only appears while Option alone is held, never while a tool drags.
        if gauge_enabled() and not NSEvent.pressedMouseButtons():
            location = pointer_in_glyph(view)
            sample = nearest_sample(samples, *location, scale, key[2]) if location is not None else None
            if sample is not None:
                self.draw_gauge(sample, profile, scale)

    @objc.python_method
    def draw_gauge(self, sample, profile, scale):
        _, target, _ = classify(sample, profile, self.tolerance)
        x, y = sample["center"]
        # When a category has no trustworthy baseline, show the measured
        # diameter and explicitly label the lack of reference.
        diameter = target if target is not None else sample["width"]
        radius = diameter / 2
        rect = NSMakeRect(x - radius, y - radius, diameter, diameter)
        path = NSBezierPath.bezierPathWithOvalInRect_(rect)
        NSColor.controlAccentColor().colorWithAlphaComponent_(0.78).setStroke()
        path.setLineWidth_(1.0 / scale)
        path.stroke()
        rows = gauge_lines(sample, profile, self.tolerance)
        row_height = 10.0 / scale
        left = x + radius + 7.0 / scale
        attributes = {NSFontAttributeName: NSFont.monospacedSystemFontOfSize_weight_(8.0 / scale, NSFontWeightRegular),
                      NSForegroundColorAttributeName: NSColor.labelColor()}
        for index, row in enumerate(rows):
            top = y + ((len(rows)-1)/2 - index) * row_height
            label = NSAttributedString.alloc().initWithString_attributes_(row, attributes)
            label.drawAtPoint_((left, top - label.size().height / 2))

    @objc.python_method
    def __file__(self):
        return __file__
