"""Pure-ctypes Windows API window tracker with DWM bounds and fullscreen detection."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from miku_desktop.core.geometry import Rect, WindowSnapshot

user32 = ctypes.windll.user32
dwmapi = ctypes.windll.dwmapi

# Win32 constants
SPI_GETWORKAREA = 0x0030
SM_CXSCREEN = 0
SM_CYSCREEN = 1
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_NOACTIVATE = 0x08000000
DWMWA_EXTENDED_FRAME_BOUNDS = 9
DWMWA_CLOAKED = 14

IGNORED_CLASSES = frozenset(
    {
        "Progman",
        "WorkerW",
        "Shell_TrayWnd",
        "Shell_SecondaryTrayWnd",
        "Windows.UI.Core.CoreWindow",
        "ApplicationFrameWindow",  # handled carefully below only if cloaked
    }
)
SHELL_DESKTOP_CLASSES = frozenset({"Progman", "WorkerW", "Shell_TrayWnd"})

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


class RECT(ctypes.Structure):
    _fields_ = [
        ("left", wintypes.LONG),
        ("top", wintypes.LONG),
        ("right", wintypes.LONG),
        ("bottom", wintypes.LONG),
    ]


def _get_class_name(hwnd: int) -> str:
    buf = ctypes.create_unicode_buffer(256)
    length = user32.GetClassNameW(hwnd, buf, 256)
    return buf.value[:length] if length > 0 else ""


def _get_window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


def _is_cloaked(hwnd: int) -> bool:
    cloaked = wintypes.DWORD(0)
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        wintypes.DWORD(DWMWA_CLOAKED),
        ctypes.byref(cloaked),
        ctypes.sizeof(cloaked),
    )
    return hr == 0 and cloaked.value != 0


def _get_accurate_rect(hwnd: int) -> Rect | None:
    """Return DWM extended frame bounds (excludes invisible Win10/11 drop shadows)."""
    rc = RECT()
    hr = dwmapi.DwmGetWindowAttribute(
        wintypes.HWND(hwnd),
        wintypes.DWORD(DWMWA_EXTENDED_FRAME_BOUNDS),
        ctypes.byref(rc),
        ctypes.sizeof(rc),
    )
    if hr != 0:
        if not user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rc)):
            return None
    return Rect(int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))


class Win32WindowTracker:
    """Lightweight Windows API window tracker for single-monitor primary display."""

    def get_work_area(self) -> Rect:
        rc = RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
            return Rect(int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))
        return self.get_screen_rect()

    def get_screen_rect(self) -> Rect:
        w = int(user32.GetSystemMetrics(SM_CXSCREEN))
        h = int(user32.GetSystemMetrics(SM_CYSCREEN))
        return Rect(0, 0, w, h)

    def get_window_snapshot(self, hwnd: int) -> WindowSnapshot | None:
        if not hwnd or not user32.IsWindow(wintypes.HWND(hwnd)):
            return None
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)) or _is_cloaked(hwnd):
            return None
        rect = _get_accurate_rect(hwnd)
        if rect is None or rect.width <= 0 or rect.height <= 0:
            return None
        is_min = bool(user32.IsIconic(wintypes.HWND(hwnd)))
        is_max = bool(user32.IsZoomed(wintypes.HWND(hwnd)))
        screen = self.get_screen_rect()
        is_fs = (
            rect.left <= screen.left
            and rect.top <= screen.top
            and rect.right >= screen.right
            and rect.bottom >= screen.bottom
        )
        return WindowSnapshot(
            hwnd=int(hwnd),
            rect=rect,
            title=_get_window_title(hwnd),
            is_visible=True,
            is_minimized=is_min,
            is_maximized=is_max,
            is_fullscreen=is_fs,
        )

    def list_visible_windows(self, exclude_hwnds: set[int] | None = None) -> list[WindowSnapshot]:
        excluded = exclude_hwnds or set()
        results: list[WindowSnapshot] = []
        screen = self.get_screen_rect()

        @WNDENUMPROC
        def _callback(hwnd: int, _lparam: int) -> bool:
            if hwnd in excluded:
                return True
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if ex_style & WS_EX_TOOLWINDOW:
                return True
            cls_name = _get_class_name(hwnd)
            if cls_name in SHELL_DESKTOP_CLASSES or cls_name == "Windows.UI.Core.CoreWindow":
                return True
            if _is_cloaked(hwnd):
                return True

            rect = _get_accurate_rect(hwnd)
            if rect is None or rect.width < 80 or rect.height < 40:
                return True

            title = _get_window_title(hwnd)
            if not title:
                return True

            is_max = bool(user32.IsZoomed(hwnd))
            is_fs = (
                rect.left <= screen.left
                and rect.top <= screen.top
                and rect.right >= screen.right
                and rect.bottom >= screen.bottom
            )
            results.append(
                WindowSnapshot(
                    hwnd=int(hwnd),
                    rect=rect,
                    title=title,
                    is_visible=True,
                    is_minimized=False,
                    is_maximized=is_max,
                    is_fullscreen=is_fs,
                )
            )
            return True

        user32.EnumWindows(_callback, 0)
        return results

    def is_fullscreen_app_active(self, exclude_hwnds: set[int] | None = None) -> bool:
        """Detect whether the current foreground window covers the full primary screen."""
        fg = int(user32.GetForegroundWindow())
        if not fg or (exclude_hwnds and fg in exclude_hwnds):
            return False
        cls_name = _get_class_name(fg)
        if cls_name in SHELL_DESKTOP_CLASSES:
            return False
        if not user32.IsWindowVisible(fg) or user32.IsIconic(fg):
            return False
        rect = _get_accurate_rect(fg)
        if rect is None:
            return False
        screen = self.get_screen_rect()
        # Fullscreen window covers entire screen (including taskbar area)
        return (
            rect.left <= screen.left
            and rect.top <= screen.top
            and rect.right >= screen.right
            and rect.bottom >= screen.bottom
        )
