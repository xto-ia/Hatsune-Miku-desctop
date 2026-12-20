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
WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
LWA_ALPHA = 0x00000002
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


def _is_invisible_or_clickthrough(hwnd: int, ex_style: int) -> bool:
    """Return True if window is click-through, non-activating, or a near-transparent layered overlay."""
    if ex_style & (WS_EX_TOOLWINDOW | WS_EX_TRANSPARENT | WS_EX_NOACTIVATE):
        return True
    if ex_style & WS_EX_LAYERED:
        alpha = wintypes.BYTE(255)
        flags = wintypes.DWORD(0)
        ok = user32.GetLayeredWindowAttributes(
            wintypes.HWND(hwnd),
            None,
            ctypes.byref(alpha),
            ctypes.byref(flags),
        )
        if ok and (flags.value & LWA_ALPHA) and alpha.value < 20:
            return True
    return False


def is_top_edge_occluded(
    rect: Rect,
    higher_rects: list[Rect],
    min_visible_width: int = 60,
) -> bool:
    """Return True if a window's top edge is completely (or almost completely) covered by higher windows."""
    if not higher_rects or rect.width <= 0:
        return False

    probe_y = rect.top + 4
    # Start with a single uncovered interval [rect.left, rect.right]
    uncovered: list[tuple[int, int]] = [(rect.left, rect.right)]

    for hi in higher_rects:
        if hi.top <= probe_y <= hi.bottom and hi.right > rect.left and hi.left < rect.right:
            next_uncovered: list[tuple[int, int]] = []
            for seg_l, seg_r in uncovered:
                if hi.right <= seg_l or hi.left >= seg_r:
                    next_uncovered.append((seg_l, seg_r))
                else:
                    if hi.left > seg_l:
                        next_uncovered.append((seg_l, hi.left))
                    if hi.right < seg_r:
                        next_uncovered.append((hi.right, seg_r))
            uncovered = next_uncovered
            if not uncovered:
                return True

    max_visible = max((r - l) for l, r in uncovered)
    return max_visible < min_visible_width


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


def _detect_dpi_scale() -> float:
    """Return system DPI scale factor (e.g. 1.25 for 125% Windows display scaling)."""
    try:
        dpi = int(user32.GetDpiForSystem())
        if dpi > 0:
            return dpi / 96.0
    except Exception:
        pass
    return 1.0


def _scale_rect(rect: Rect, dpi_scale: float) -> Rect:
    """Convert physical Win32 pixels into Qt logical (DIP) coordinates."""
    if abs(dpi_scale - 1.0) < 1e-3:
        return rect
    return Rect(
        left=int(round(rect.left / dpi_scale)),
        top=int(round(rect.top / dpi_scale)),
        right=int(round(rect.right / dpi_scale)),
        bottom=int(round(rect.bottom / dpi_scale)),
    )


class Win32WindowTracker:
    """Lightweight Windows API window tracker for single-monitor primary display."""

    def __init__(self, dpi_scale: float | None = None) -> None:
        self._dpi_scale = float(dpi_scale) if dpi_scale is not None else _detect_dpi_scale()

    @property
    def dpi_scale(self) -> float:
        return self._dpi_scale

    def _get_physical_screen_rect(self) -> Rect:
        w = int(user32.GetSystemMetrics(SM_CXSCREEN))
        h = int(user32.GetSystemMetrics(SM_CYSCREEN))
        return Rect(0, 0, w, h)

    def get_work_area(self) -> Rect:
        rc = RECT()
        if user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rc), 0):
            phys = Rect(int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))
            return _scale_rect(phys, self._dpi_scale)
        return self.get_screen_rect()

    def get_screen_rect(self) -> Rect:
        return _scale_rect(self._get_physical_screen_rect(), self._dpi_scale)

    def get_window_snapshot(self, hwnd: int) -> WindowSnapshot | None:
        if not hwnd or not user32.IsWindow(wintypes.HWND(hwnd)):
            return None
        if not user32.IsWindowVisible(wintypes.HWND(hwnd)) or _is_cloaked(hwnd):
            return None
        ex_style = user32.GetWindowLongW(wintypes.HWND(hwnd), GWL_EXSTYLE)
        if _is_invisible_or_clickthrough(hwnd, ex_style):
            return None
        phys_rect = _get_accurate_rect(hwnd)
        if phys_rect is None or phys_rect.width <= 0 or phys_rect.height <= 0:
            return None
        is_min = bool(user32.IsIconic(wintypes.HWND(hwnd)))
        is_max = bool(user32.IsZoomed(wintypes.HWND(hwnd)))
        phys_screen = self._get_physical_screen_rect()
        is_fs = (
            phys_rect.left <= phys_screen.left
            and phys_rect.top <= phys_screen.top
            and phys_rect.right >= phys_screen.right
            and phys_rect.bottom >= phys_screen.bottom
        )
        return WindowSnapshot(
            hwnd=int(hwnd),
            rect=_scale_rect(phys_rect, self._dpi_scale),
            title=_get_window_title(hwnd),
            is_visible=True,
            is_minimized=is_min,
            is_maximized=is_max,
            is_fullscreen=is_fs,
        )

    def list_visible_windows(self, exclude_hwnds: set[int] | None = None) -> list[WindowSnapshot]:
        excluded = exclude_hwnds or set()
        results: list[WindowSnapshot] = []
        higher_rects: list[Rect] = []
        phys_screen = self._get_physical_screen_rect()

        @WNDENUMPROC
        def _callback(hwnd: int, _lparam: int) -> bool:
            if hwnd in excluded:
                return True
            if not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd):
                return True
            ex_style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if _is_invisible_or_clickthrough(hwnd, ex_style):
                return True
            # Cheap title-length check BEFORE slower GetClassNameW / DWM IPC calls
            if user32.GetWindowTextLengthW(hwnd) <= 0:
                return True
            cls_name = _get_class_name(hwnd)
            if cls_name in SHELL_DESKTOP_CLASSES or cls_name == "Windows.UI.Core.CoreWindow":
                return True
            if _is_cloaked(hwnd):
                return True

            phys_rect = _get_accurate_rect(hwnd)
            if phys_rect is None or phys_rect.width < 80 or phys_rect.height < 40:
                return True

            title = _get_window_title(hwnd)
            if not title:
                return True

            # Record this visible opaque window as an occluder for windows below it in Z-order
            occluded = is_top_edge_occluded(phys_rect, higher_rects, min_visible_width=60)
            higher_rects.append(phys_rect)
            if occluded:
                return True

            is_max = bool(user32.IsZoomed(hwnd))
            is_fs = (
                phys_rect.left <= phys_screen.left
                and phys_rect.top <= phys_screen.top
                and phys_rect.right >= phys_screen.right
                and phys_rect.bottom >= phys_screen.bottom
            )
            results.append(
                WindowSnapshot(
                    hwnd=int(hwnd),
                    rect=_scale_rect(phys_rect, self._dpi_scale),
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
        phys_rect = _get_accurate_rect(fg)
        if phys_rect is None:
            return False
        phys_screen = self._get_physical_screen_rect()
        return (
            phys_rect.left <= phys_screen.left
            and phys_rect.top <= phys_screen.top
            and phys_rect.right >= phys_screen.right
            and phys_rect.bottom >= phys_screen.bottom
        )
