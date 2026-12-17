"""Unit tests for Z-order manager logic and Win32 tracker smoke checks."""

from __future__ import annotations

import sys

from miku_desktop.win32.zorder import ZOrderManager


class FakeZOrderBackend:
    def __init__(self) -> None:
        self.calls: list[tuple[str, int, int | None]] = []
        self.above_target: int | None = None
        self.above_taskbar: bool = True

    def set_topmost(self, miku_hwnd: int) -> None:
        self.calls.append(("topmost", miku_hwnd, None))
        self.above_target = None
        self.above_taskbar = True

    def place_above_window(self, miku_hwnd: int, target_hwnd: int) -> None:
        self.calls.append(("above", miku_hwnd, target_hwnd))
        self.above_target = target_hwnd

    def is_immediately_above(self, miku_hwnd: int, target_hwnd: int) -> bool:
        return self.above_target == target_hwnd

    def is_above_taskbar(self, miku_hwnd: int) -> bool:
        return self.above_taskbar


def test_zorder_manager_deduplicates_and_switches_modes() -> None:
    backend = FakeZOrderBackend()
    mgr = ZOrderManager(backend=backend)

    # First sync -> topmost
    mgr.sync(miku_hwnd=100, needs_topmost=True, target_hwnd=None)
    # Repeated identical sync -> skipped (no redundant Win32 call)
    mgr.sync(miku_hwnd=100, needs_topmost=True, target_hwnd=None)
    assert backend.calls == [("topmost", 100, None)]

    # Simulate user clicking the Windows taskbar so Shell_TrayWnd rose above Miku -> auto-repairs!
    backend.above_taskbar = False
    mgr.sync(miku_hwnd=100, needs_topmost=True, target_hwnd=None)
    assert len(backend.calls) == 2
    assert backend.calls[-1] == ("topmost", 100, None)

    # Sitting on window 55 -> place_above_window
    mgr.sync(miku_hwnd=100, needs_topmost=False, target_hwnd=55)
    mgr.sync(miku_hwnd=100, needs_topmost=False, target_hwnd=55)
    assert len(backend.calls) == 3

    # Simulate user clicking/dragging window 55 so it jumped in front of Miku -> auto-repairs!
    backend.above_target = None
    mgr.sync(miku_hwnd=100, needs_topmost=False, target_hwnd=55)
    assert len(backend.calls) == 4

    # Back to topmost
    mgr.sync(miku_hwnd=100, needs_topmost=True, target_hwnd=None)
    assert backend.calls[-1] == ("topmost", 100, None)


def test_win32_window_tracker_smoke() -> None:
    if sys.platform != "win32":
        return
    from miku_desktop.win32.window_tracker import Win32WindowTracker

    tracker = Win32WindowTracker()
    screen = tracker.get_screen_rect()
    work = tracker.get_work_area()
    assert screen.width > 0 and screen.height > 0
    assert work.width > 0 and work.height > 0
    windows = tracker.list_visible_windows()
    assert isinstance(windows, list)


def test_dpi_scale_rect_conversion() -> None:
    from miku_desktop.core.geometry import Rect
    from miku_desktop.win32.window_tracker import _scale_rect

    phys = Rect(0, 0, 1920, 1020)
    logical = _scale_rect(phys, 1.25)
    assert logical == Rect(0, 0, 1536, 816)
    assert _scale_rect(phys, 1.0) == phys
