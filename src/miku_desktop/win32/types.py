"""Platform-independent protocols for Win32 window tracking and Z-order control."""

from __future__ import annotations

from typing import Protocol

from miku_desktop.core.geometry import Rect, WindowSnapshot


class WindowProvider(Protocol):
    """Protocol for querying desktop work area, visible windows, and fullscreen status."""

    def get_work_area(self) -> Rect: ...

    def get_screen_rect(self) -> Rect: ...

    def list_visible_windows(self, exclude_hwnds: set[int] | None = None) -> list[WindowSnapshot]: ...

    def get_window_snapshot(self, hwnd: int) -> WindowSnapshot | None: ...

    def is_fullscreen_app_active(self, exclude_hwnds: set[int] | None = None) -> bool: ...


class ZOrderBackend(Protocol):
    """Protocol for adjusting Miku's window Z-order."""

    def set_topmost(self, miku_hwnd: int) -> None: ...

    def place_above_window(self, miku_hwnd: int, target_hwnd: int) -> None: ...

    def is_immediately_above(self, miku_hwnd: int, target_hwnd: int) -> bool: ...

    def is_above_taskbar(self, miku_hwnd: int) -> bool: ...
