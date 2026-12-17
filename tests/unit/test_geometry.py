"""Unit tests for window suitability, headroom, and boundary checks."""

from __future__ import annotations

from miku_desktop.core.geometry import (
    Rect,
    WindowSnapshot,
    clamp_x_on_window,
    has_sufficient_headroom,
    is_miku_within_window_bounds,
    is_window_suitable_for_sitting,
)


def test_headroom_check() -> None:
    assert has_sufficient_headroom(Rect(100, 200, 800, 700), miku_height=160, screen_top=0, top_margin=8) is True
    assert has_sufficient_headroom(Rect(100, 168, 800, 700), miku_height=160, screen_top=0, top_margin=8) is True
    assert has_sufficient_headroom(Rect(100, 167, 800, 700), miku_height=160, screen_top=0, top_margin=8) is False


def test_window_suitable_valid_case(work_area: Rect) -> None:
    win = WindowSnapshot(hwnd=1, rect=Rect(200, 300, 1000, 800), title="Notepad")
    assert is_window_suitable_for_sitting(win, 160, 160, work_area) is True


def test_window_rejected_when_maximized_or_minimized_or_fullscreen(work_area: Rect) -> None:
    rect = Rect(200, 300, 1000, 800)
    assert is_window_suitable_for_sitting(WindowSnapshot(1, rect, is_maximized=True), 160, 160, work_area) is False
    assert is_window_suitable_for_sitting(WindowSnapshot(1, rect, is_minimized=True), 160, 160, work_area) is False
    assert is_window_suitable_for_sitting(WindowSnapshot(1, rect, is_fullscreen=True), 160, 160, work_area) is False
    assert is_window_suitable_for_sitting(WindowSnapshot(1, rect, is_visible=False), 160, 160, work_area) is False


def test_window_rejected_when_too_high_for_animations(work_area: Rect) -> None:
    # Window top at y=100, Miku height 160 -> not enough room above window
    win = WindowSnapshot(hwnd=2, rect=Rect(200, 100, 1000, 700))
    assert is_window_suitable_for_sitting(win, 160, 160, work_area) is False


def test_window_rejected_when_too_narrow_or_offscreen(work_area: Rect) -> None:
    narrow = WindowSnapshot(hwnd=3, rect=Rect(200, 300, 280, 600))
    assert is_window_suitable_for_sitting(narrow, 160, 160, work_area) is False

    mostly_offscreen = WindowSnapshot(hwnd=4, rect=Rect(1850, 300, 2400, 700))
    assert is_window_suitable_for_sitting(mostly_offscreen, 160, 160, work_area) is False


def test_clamp_x_and_within_bounds(work_area: Rect) -> None:
    win_rect = Rect(300, 400, 700, 800)
    assert clamp_x_on_window(100.0, 160, win_rect, work_area) == 304.0
    assert clamp_x_on_window(900.0, 160, win_rect, work_area) == 536.0
    assert is_miku_within_window_bounds(400.0, 160, win_rect, work_area) is True
    assert is_miku_within_window_bounds(100.0, 160, win_rect, work_area) is False
