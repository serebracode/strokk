"""Deterministic Reporter scan lifecycle using AppKit from Glyphs Python."""
from concurrent.futures import Future
from types import SimpleNamespace
from unittest.mock import patch

from appkit_smoke import geometry
import plugin


class View:
    def window(self):
        return None

    def activeLayer(self):
        return layer

    def setNeedsDisplay_(self, flag):
        assert flag


class ImmediateWorker:
    def submit(self, func, *args):
        f = Future()
        f.set_result(func(*args))
        return f


layer = SimpleNamespace(layerId="M", associatedMasterId="M")
view = View()
glyphs = [SimpleNamespace(export=True, name=f"g{i}", layers={"M": layer})
          for i in range(12)]
font = SimpleNamespace(currentTab=SimpleNamespace(graphicView=lambda: view),
                       glyphs=glyphs, userData={}, upm=1000)
reporter = plugin.StrokkReporter()
reporter.settings()
reporter.worker.shutdown()
reporter.worker = ImmediateWorker()
host = SimpleNamespace(font=font, activeReporters=[reporter], currentDocument=None,
                       redraw=lambda: None)
queue = []
events = []


def later(delay, fn, *args):
    queue.append((fn, args))


def tick():
    fn, args = queue.pop(0)
    fn(*args)


# AppKit global coordinates: a display to the left/below the primary
# display has a negative origin, and the menu bar/Dock change visibleFrame.
secondary = SimpleNamespace(visibleFrame=lambda: plugin.NSMakeRect(-1600, -180, 1600, 900))
owner = SimpleNamespace(screen=lambda: secondary,
                        frame=lambda: plugin.NSMakeRect(100, 40, 1000, 600))
rect = plugin.progress_frame(owner)
assert tuple(rect.origin) == (-950.0, 248.0)
assert tuple(rect.size) == (300.0, 44.0)
owner.screen = lambda: None
assert tuple(plugin.progress_frame(owner).origin) == (450.0, 318.0)


with patch.object(plugin, "Glyphs", host), \
        patch.object(plugin.AppHelper, "callLater", later), \
        patch.object(plugin.ScanJob, "show", lambda job: events.append(("show",))), \
        patch.object(plugin.ScanJob, "close", lambda job: events.append(("close",))), \
        patch.object(plugin.ScanJob, "update",
                     lambda job, phase, done, total: events.append((phase, done, total))), \
        patch.object(plugin, "safe_outline", lambda layer, units_per_em=1000: geometry):
    key = reporter.profile_key(font, layer)
    reporter.start_profile(font, key)
    assert not events, "AppKit UI must not run inside foreground drawing"
    tick()
    assert events == [("show",)], "Show precedes all snapshot processing"
    tick()
    assert 0 < reporter.pending[key].read <= 6, "Capture yields in small batches"
    while queue:
        tick()
    assert ("Reading", 12, 12) in events and ("Measuring", 12, 12) in events
    assert events[-1] == ("close",)
    assert reporter.profiles[key]["V", "straight"]["modes"] == (80.0,)
    assert key not in reporter.pending

    reporter.start_profile(font, key)
    tick()
    tick()
    job = reporter.pending[key]
    host.activeReporters = []
    tick()
    assert job.cancelled.is_set() and key not in reporter.pending
    assert not queue and events[-1] == ("close",)

    host.activeReporters = [reporter]
    reporter.start_profile(font, key)
    tick()
    font.currentTab = SimpleNamespace(graphicView=lambda: View())
    tick()
    assert key not in reporter.pending and events[-1] == ("close",)
    assert not queue

job = plugin.ScanJob(view)
values = []
job.panel = object()
job.label = SimpleNamespace(setStringValue_=lambda text: None)
job.bar = SimpleNamespace(setDoubleValue_=values.append)
job.update("Reading", 6, 12)
job.update("Reading", 12, 12)
job.update("Measuring", 0, 9)
job.update("Measuring", 9, 9)
assert values == [0.25, 0.5, 0.5, 1.0], values
print("Reporter progress: show before capture, batch yielding, true counts, complete/cancel/owner switch OK")
