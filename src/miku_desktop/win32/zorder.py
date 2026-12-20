"""Z-order management so Miku stays topmost freely, or naturally occluded when sitting on a window."""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from miku_desktop.win32.types import ZOrderBackend

user32 = ctypes.windll.user32
user32.SetWindowPos.argtypes = [
    wintypes.HWND,
    ctypes.c_void_p,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    ctypes.c_int,
    wintypes.UINT,
]
user32.SetWindowPos.restype = wintypes.BOOL
user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetWindow.restype = wintypes.HWND
user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowW.restype = wintypes.HWND

HWND_TOP = ctypes.c_void_p(0)
HWND_TOPMOST = ctypes.c_void_p(-1)
HWND_NOTOPMOST = ctypes.c_void_p(-2)
GW_HWNDPREV = 3
GWL_EXSTYLE = -20
WS_EX_TOPMOST = 0x00000008

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOACTIVATE = 0x0010
SWP_FLAGS = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE


class Win32ZOrderBackend:
    """Pure-ctypes implementation of ZOrderBackend."""

    def __init__(self) -> None:
        self._cached_taskbar_hwnd: int = 0

    def _get_taskbar_hwnd(self) -> int:
        if not self._cached_taskbar_hwnd or not user32.IsWindow(wintypes.HWND(self._cached_taskbar_hwnd)):
            self._cached_taskbar_hwnd = int(user32.FindWindowW("Shell_TrayWnd", None) or 0)
        return self._cached_taskbar_hwnd

    def set_topmost(self, miku_hwnd: int) -> None:
        if not miku_hwnd:
            return
        # On Windows 10/11, calling HWND_TOPMOST alone on an already-topmost window does NOT
        # re-raise it above Shell_TrayWnd (which is also TOPMOST). Toggling NOTOPMOST -> TOPMOST
        # followed by HWND_TOP guarantees Miku cleanly re-enters the very top of the TOPMOST band.
        if not self.is_above_taskbar(miku_hwnd):
            user32.SetWindowPos(
                wintypes.HWND(miku_hwnd),
                HWND_NOTOPMOST,
                0,
                0,
                0,
                0,
                SWP_FLAGS,
            )
        user32.SetWindowPos(
            wintypes.HWND(miku_hwnd),
            HWND_TOPMOST,
            0,
            0,
            0,
            0,
            SWP_FLAGS,
        )
        user32.SetWindowPos(
            wintypes.HWND(miku_hwnd),
            HWND_TOP,
            0,
            0,
            0,
            0,
            SWP_FLAGS,
        )

    def is_above_taskbar(self, miku_hwnd: int) -> bool:
        """Return False if the Windows Taskbar (Shell_TrayWnd) is currently above miku_hwnd in Z-order."""
        if not miku_hwnd:
            return True
        taskbar_hwnd = self._get_taskbar_hwnd()
        if not taskbar_hwnd:
            return True
        # Walk windows above miku_hwnd (GW_HWNDPREV goes toward top of Z-order).
        cur = user32.GetWindow(wintypes.HWND(miku_hwnd), GW_HWNDPREV)
        steps = 0
        while cur and steps < 512:
            if cur == taskbar_hwnd:
                return False
            cur = user32.GetWindow(wintypes.HWND(cur), GW_HWNDPREV)
            steps += 1
        return True

    def is_immediately_above(self, miku_hwnd: int, target_hwnd: int) -> bool:
        """Return True if miku_hwnd is already the window directly above target_hwnd in Z-order."""
        if not miku_hwnd or not target_hwnd:
            return False
        prev_hwnd = user32.GetWindow(wintypes.HWND(target_hwnd), GW_HWNDPREV)
        return prev_hwnd == miku_hwnd

    def place_above_window(self, miku_hwnd: int, target_hwnd: int) -> None:
        """Place Miku directly above target_hwnd in Z-order so windows above target naturally cover her."""
        if not miku_hwnd or not target_hwnd:
            return
        # Ensure Miku is no longer TOPMOST
        user32.SetWindowPos(
            wintypes.HWND(miku_hwnd),
            HWND_NOTOPMOST,
            0,
            0,
            0,
            0,
            SWP_FLAGS,
        )
        # Find the window immediately above target_hwnd in Z-order.
        # IMPORTANT: if prev_hwnd is in the TOPMOST band (e.g. Shell_TrayWnd when target_hwnd
        # is the top normal window), passing prev_hwnd to SetWindowPos would silently promote
        # miku_hwnd back into the TOPMOST band! Use HWND_TOP (top of normal band) instead.
        prev_hwnd = user32.GetWindow(wintypes.HWND(target_hwnd), GW_HWNDPREV)
        if prev_hwnd == miku_hwnd:
            return
        if prev_hwnd:
            prev_ex = user32.GetWindowLongW(wintypes.HWND(prev_hwnd), GWL_EXSTYLE)
            insert_after = HWND_TOP if (prev_ex & WS_EX_TOPMOST) else ctypes.c_void_p(prev_hwnd)
        else:
            insert_after = HWND_TOP
        user32.SetWindowPos(
            wintypes.HWND(miku_hwnd),
            insert_after,
            0,
            0,
            0,
            0,
            SWP_FLAGS,
        )


class ZOrderManager:
    """Tracks desired Z-order state to avoid redundant Win32 SetWindowPos calls."""

    def __init__(self, backend: ZOrderBackend | None = None) -> None:
        self._backend: ZOrderBackend = backend or Win32ZOrderBackend()
        self._last_mode: str | None = None
        self._last_target: int | None = None

    def sync(
        self,
        miku_hwnd: int,
        needs_topmost: bool,
        target_hwnd: int | None,
        force: bool = False,
    ) -> None:
        if not miku_hwnd:
            return
        if needs_topmost or target_hwnd is None:
            behind_taskbar = not self._backend.is_above_taskbar(miku_hwnd)
            if force or behind_taskbar or self._last_mode != "topmost":
                self._backend.set_topmost(miku_hwnd)
                self._last_mode = "topmost"
                self._last_target = None
        else:
            needs_repair = not self._backend.is_immediately_above(miku_hwnd, target_hwnd)
            if force or needs_repair or self._last_mode != "above" or self._last_target != target_hwnd:
                self._backend.place_above_window(miku_hwnd, target_hwnd)
                self._last_mode = "above"
                self._last_target = target_hwnd
