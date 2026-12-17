"""Event-driven Win32 SetWinEventHook listener to avoid heavy window polling."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Callable

user32 = ctypes.windll.user32

EVENT_SYSTEM_FOREGROUND = 0x0003
EVENT_SYSTEM_MINIMIZESTART = 0x0016
EVENT_SYSTEM_MINIMIZEEND = 0x0017
EVENT_OBJECT_DESTROY = 0x8001
EVENT_OBJECT_LOCATIONCHANGE = 0x800B
OBJID_WINDOW = 0
WINEVENT_OUTOFCONTEXT = 0x0000
WINEVENT_SKIPOWNPROCESS = 0x0002

WINEVENTPROC = ctypes.WINFUNCTYPE(
    None,
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.HWND,
    wintypes.LONG,
    wintypes.LONG,
    wintypes.DWORD,
    wintypes.DWORD,
)


class WinEventHookManager:
    """Registers lightweight out-of-context WinEvent hooks for window changes."""

    def __init__(
        self,
        on_foreground_change: Callable[[int], None] | None = None,
        on_window_moved: Callable[[int], None] | None = None,
        on_window_closed: Callable[[int], None] | None = None,
    ) -> None:
        self._on_foreground = on_foreground_change
        self._on_moved = on_window_moved
        self._on_closed = on_window_closed
        self._hooks: list[int] = []
        self._callback_ref: object | None = None

    def start(self) -> None:
        if self._hooks:
            return

        @WINEVENTPROC
        def _proc(
            _hook: int,
            event: int,
            hwnd: int,
            id_object: int,
            _id_child: int,
            _thread: int,
            _time: int,
        ) -> None:
            if not hwnd or id_object != OBJID_WINDOW:
                return
            if event == EVENT_SYSTEM_FOREGROUND and self._on_foreground:
                self._on_foreground(int(hwnd))
            elif event == EVENT_OBJECT_LOCATIONCHANGE and self._on_moved:
                self._on_moved(int(hwnd))
            elif event in (EVENT_OBJECT_DESTROY, EVENT_SYSTEM_MINIMIZESTART) and self._on_closed:
                self._on_closed(int(hwnd))

        # Keep strong reference to prevent GC of ctypes callback
        self._callback_ref = _proc
        flags = WINEVENT_OUTOFCONTEXT | WINEVENT_SKIPOWNPROCESS

        ranges = [
            (EVENT_SYSTEM_FOREGROUND, EVENT_SYSTEM_FOREGROUND),
            (EVENT_SYSTEM_MINIMIZESTART, EVENT_SYSTEM_MINIMIZEEND),
            (EVENT_OBJECT_DESTROY, EVENT_OBJECT_DESTROY),
            (EVENT_OBJECT_LOCATIONCHANGE, EVENT_OBJECT_LOCATIONCHANGE),
        ]
        for ev_min, ev_max in ranges:
            handle = user32.SetWinEventHook(ev_min, ev_max, 0, _proc, 0, 0, flags)
            if handle:
                self._hooks.append(int(handle))

    def stop(self) -> None:
        for handle in self._hooks:
            user32.UnhookWinEvent(wintypes.HANDLE(handle))
        self._hooks.clear()
        self._callback_ref = None
