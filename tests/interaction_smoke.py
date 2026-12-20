"""Regression for momentary Option gauge and native Space/drag gestures."""
from types import SimpleNamespace
from unittest.mock import patch

# Bootstrap the same host stubs used by the macOS bridge smoke.
import appkit_smoke  # noqa: F401
import plugin

reporter = plugin.StrokkReporter()
reporter.settings()
reporter.worker.shutdown()
event_reads = []
redraws = []
callbacks = []
monitors = []
keys = SimpleNamespace(held=True, mouse=0, flags=0)
option = plugin.NSEventModifierFlagOption
shift = plugin.NSEventModifierFlagShift
command = plugin.NSEventModifierFlagCommand


class View:
    def window(self):
        return None

    def setNeedsDisplay_(self, flag):
        redraws.append(flag)


view = View()
controller = SimpleNamespace(SpaceKey=lambda: keys.held)
host = SimpleNamespace(
    font=SimpleNamespace(currentTab=SimpleNamespace(graphicView=lambda: view)),
    currentDocument=SimpleNamespace(windowController=lambda: controller),
    activeReporters=[reporter],
    addCallback=lambda fn, name: callbacks.append((fn, name)),
    currentEvent=lambda: event_reads.append(True),
)
event = SimpleNamespace(
    pressedMouseButtons=lambda: keys.mouse,
    modifierFlags=lambda: keys.flags,
    addLocalMonitorForEventsMatchingMask_handler_=lambda mask, fn: monitors.append((mask, fn)) or object(),
)


def set_flags(flags):
    keys.flags = flags
    notification = SimpleNamespace(modifierFlags=lambda: flags)
    assert monitors[0][1](notification) is notification


with patch.object(plugin, "Glyphs", host), patch.object(plugin, "NSEvent", event):
    reporter.start()
    reporter.start()  # A repeated start must not accumulate monitors.
    assert [name for _, name in callbacks] == [plugin.MOUSEMOVED]
    assert len(monitors) == 1 and monitors[0][0] == plugin.NSEventMaskFlagsChanged
    with patch.object(reporter, "profile_key", side_effect=AssertionError("drawing during preview")):
        set_flags(option)
        reporter.mouse_moved(None)
        reporter.foreground(None)
        reporter.editable_redraw()
    assert not event_reads and not redraws
    keys.mouse = 1  # Space+drag.
    reporter.mouse_moved(None)
    reporter.editable_redraw()
    assert not event_reads and not redraws

    keys.held = False  # Normal drag also leaves editor in control.
    set_flags(0)
    set_flags(option)
    reporter.mouse_moved(None)
    assert not event_reads and not redraws
    keys.mouse = 0

    set_flags(0)
    redraws.clear()
    reporter.mouse_moved(None)
    assert not redraws and not plugin.gauge_enabled()
    set_flags(option)  # Stationary pointer: redraw even with no mouse event.
    assert redraws == [True] and plugin.gauge_enabled()
    reporter.last_hover = 0
    reporter.mouse_moved(None)
    assert redraws == [True, True] and not event_reads
    set_flags(option | shift)
    assert redraws == [True, True, True] and not plugin.gauge_enabled()
    set_flags(option | command)
    assert len(redraws) == 3 and not plugin.gauge_enabled()
    set_flags(option)
    set_flags(0)  # Release erases the circle without moving the mouse.
    assert len(redraws) == 5 and not plugin.gauge_enabled()
    host.activeReporters.clear()
    set_flags(option)
    reporter.mouse_moved(None)
    assert len(redraws) == 5

# Coordinate conversion must use the current screen pointer, not a keyboard
# event's potentially stale location, and must avoid any event posting.
window = SimpleNamespace(isKeyWindow=lambda: True, mouseLocationOutsideOfEventStream=lambda: (45, 70),
                         windowNumber=lambda: 17)
pointer_view = SimpleNamespace(window=lambda: window, convertPoint_fromView_=lambda p, v: p,
                               mouse_inRect_=lambda p, r: p == (45, 70), visibleRect=lambda: None,
                               getActiveLocation_=lambda e: (e[1][0] - 25, e[1][1] - 30))
native = SimpleNamespace(modifierFlags=lambda: option,
                         mouseEventWithType_location_modifierFlags_timestamp_windowNumber_context_eventNumber_clickCount_pressure_=lambda *args: args)
with patch.object(plugin, "NSEvent", native):
    assert plugin.pointer_in_glyph(pointer_view) == (20, 40)
    pointer_view.mouse_inRect_ = lambda p, r: False
    assert plugin.pointer_in_glyph(pointer_view) is None
    window.isKeyWindow = lambda: False
    assert plugin.pointer_in_glyph(pointer_view) is None

panel = plugin.StrokkProgressPanel.alloc()
assert panel.canBecomeKeyWindow() is False
assert panel.canBecomeMainWindow() is False
print("Option-only gauge: stationary press/release, no normal hover redraw, original events preserved, native gesture gates and cursor conversion OK")
