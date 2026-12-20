"""Regression for asynchronous active-glyph analysis and stale-result handling."""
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
        redraws.append(flag)


class DeferredWorker:
    def submit(self, func, *args):
        f = Future()
        assert f.set_running_or_notify_cancel()
        submissions.append((f, func, args))
        return f


layer = SimpleNamespace(layerId="M", associatedMasterId="M")
view = View()
font = SimpleNamespace(currentTab=SimpleNamespace(graphicView=lambda: view), upm=1000)
reporter = plugin.StrokkReporter()
reporter.settings()
reporter.worker.shutdown()
reporter.worker = DeferredWorker()
host = SimpleNamespace(font=font, activeReporters=[reporter], currentDocument=None)
profile = plugin.build_profile([geometry]*8, {})
queue, submissions, redraws = [], [], []
current = [geometry]


def later(delay, fn, *args):
    queue.append((fn, args))


def tick():
    fn, args = queue.pop(0)
    fn(*args)


event = SimpleNamespace(pressedMouseButtons=lambda: 0)
with patch.object(plugin, "Glyphs", host), \
        patch.object(plugin, "NSEvent", event), \
        patch.object(plugin.AppHelper, "callLater", later), \
        patch.object(plugin, "safe_outline", lambda layer, upm=1000: current[0]):
    key = reporter.profile_key(font, layer)
    reporter.profiles[key] = profile
    # Drawing only queues work. Repeated redraws coalesce.
    reporter.foreground(layer)
    job = reporter.analysis_job
    reporter.foreground(layer)
    assert job is reporter.analysis_job and len(queue) == 1 and not submissions
    tick()
    assert len(submissions) == 1 and not redraws and key not in reporter.cached_paths
    old_future, old_func, old_args = submissions[-1]

    # Another outline is requested before the first worker publishes.
    current[0] = tuple(tuple((x*1.5,y) for x,y in ring) for ring in geometry)
    reporter.foreground(layer)
    new_job = reporter.analysis_job
    assert job.cancelled.is_set() and job is not new_job
    old_future.set_result(old_func(*old_args))  # Running stale result must be ignored.
    tick()
    assert key not in reporter.cached_paths
    tick()
    f, fn, args = submissions[-1]
    f.set_result(fn(*args))
    tick()
    cached = reporter.cached_paths[key]
    assert cached[0] == current[0] and cached[3] is profile
    assert cached[1] and cached[2] and all(s["width"] == 120 for s in cached[1])
    assert reporter.analysis_job is None and redraws == [True]

    # Identical outlines with another semantic construction must be recomputed.
    layer.parent = SimpleNamespace(unicode="0057")
    reporter.foreground(layer)
    char_job = reporter.analysis_job
    assert char_job.characters == ("W",) and char_job is not None
    tick()
    f, fn, args = submissions[-1]
    f.set_result(fn(*args))
    tick()
    cached = reporter.cached_paths[key]
    assert cached[4] == ("W",)

    # Recalibration must not show cached classifications from the old reference.
    reporter.profiles[key] = dict(profile)
    reporter.foreground(layer)
    assert reporter.analysis_job is not None
    tick()
    host.activeReporters = []
    tick()
    assert reporter.analysis_job is None and reporter.cached_paths[key] is cached
    assert not queue

print("Active glyph worker: deferred/coalesced, stale result rejected, new marks published, cancel on deactivation OK")
